"""Tests del motor de readiness: la IA/reglas pueden vetar la sesión de hoy."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select

from app.core.config import get_settings
from app.db.seed import seed_dev_data
from app.models.exercise import Exercise
from app.models.limitation import InjuryTag, UserLimitation
from app.models.readiness import ReadinessDecision
from app.models.training_plan import SessionType
from app.models.user import User
from app.services.clinical_rules import build_safety_verdict
from app.services.readiness_service import assess_readiness
from tests.conftest import register_and_login
from tests.test_training_plans import _complete_onboarding


# --------------------------------------------------------------------------
# Reglas deterministas
# --------------------------------------------------------------------------


@dataclass
class FakeTag:
    slug: str
    name: str


@dataclass
class FakeLimitation:
    injury_tag: FakeTag
    severity: str = "mild"
    current_pain_level: int = 0
    is_active: bool = True
    injury_tag_id: int = 1


@dataclass
class FakeProfile:
    medical_clearance_required: bool = False


@dataclass
class FakeSummary:
    limitations: list[FakeLimitation] = field(default_factory=list)
    profile: FakeProfile = field(default_factory=FakeProfile)


def test_decisions_follow_clinical_precedence():
    assert assess_readiness(pain_now=6).decision == ReadinessDecision.SEEK_MEDICAL
    assert assess_readiness(pain_now=0, pain_24h=5).decision == ReadinessDecision.SEEK_MEDICAL
    assert assess_readiness(pain_now=4).decision == ReadinessDecision.HOLD_ALL
    assert (
        assess_readiness(pain_now=3, session_type=SessionType.RUNNING).decision
        == ReadinessDecision.HOLD_RUNNING
    )
    assert (
        assess_readiness(pain_now=3, session_type=SessionType.STRENGTH).decision
        == ReadinessDecision.GO_REDUCED
    )
    assert assess_readiness(pain_now=0, sleep_hours=4).decision == ReadinessDecision.GO_REDUCED
    assert assess_readiness(pain_now=0, fatigue=8).decision == ReadinessDecision.GO_REDUCED
    assert assess_readiness(pain_now=0).decision == ReadinessDecision.GO


def test_safety_floor_escalates_to_hold_running_even_without_pain():
    verdict = build_safety_verdict(
        FakeSummary(
            limitations=[
                FakeLimitation(
                    FakeTag("knee_anterior", "Rodilla anterior"),
                    severity="moderate",
                    current_pain_level=0,
                )
            ]
        )
    )
    assessment = assess_readiness(
        pain_now=0,
        session_type=SessionType.STRENGTH,
        safety=verdict,
    )
    assert assessment.decision == ReadinessDecision.HOLD_RUNNING
    assert assessment.blocks_running is True


def test_easy_run_only_still_reduces_load():
    verdict = build_safety_verdict(
        FakeSummary(
            limitations=[
                FakeLimitation(
                    FakeTag("knee_anterior", "Rodilla anterior"),
                    severity="mild",
                    current_pain_level=0,
                )
            ]
        )
    )
    assessment = assess_readiness(
        pain_now=0,
        session_type=SessionType.RUNNING,
        safety=verdict,
    )
    assert assessment.decision == ReadinessDecision.GO_REDUCED


# --------------------------------------------------------------------------
# Integración API
# --------------------------------------------------------------------------


def _setup_athlete(client, db_session, monkeypatch, email: str, *, with_jump_rope: bool = False):
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)
    _, headers = register_and_login(client, email=email)
    equipment = ["bodyweight"]
    if with_jump_rope:
        equipment.append("jump_rope")
    _complete_onboarding(client, headers, equipment_slugs=equipment)
    return headers


def _add_mild_knee_limitation(client, headers) -> int:
    inj_res = client.get("/catalogs/injuries", headers=headers)
    assert inj_res.status_code == 200, inj_res.text
    inj_map = {item["slug"]: item["id"] for item in inj_res.json()}
    res = client.post(
        "/users/me/limitations",
        headers=headers,
        json={
            "injury_tag_id": inj_map["knee_anterior"],
            "severity": "mild",
            "current_pain_level": 0,
            "triggers_notes": "Molestia leve al correr",
            "is_active": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def _running_session(plan: dict) -> dict:
    running = [s for s in plan["sessions"] if s["session_type"] == "running"]
    assert running, "el plan de prueba debe incluir sesiones de running"
    return running[0]


def test_checkin_pain_three_blocks_running_sessions(client, db_session, monkeypatch):
    headers = _setup_athlete(
        client, db_session, monkeypatch, "readiness-knee@kallpatrain.com"
    )
    limitation_id = _add_mild_knee_limitation(client, headers)

    gen = client.post("/users/me/plan/generate", headers=headers)
    assert gen.status_code == 201, gen.text
    plan = gen.json()
    running_session = _running_session(plan)

    inj_res = client.get("/catalogs/injuries", headers=headers)
    inj_map = {item["slug"]: item["id"] for item in inj_res.json()}

    res = client.post(
        "/users/me/checkins",
        headers=headers,
        json={
            "pain_now": 3,
            "pain_24h": 3,
            "injury_tag_id": inj_map["knee_anterior"],
            "sleep_hours": 7,
            "fatigue": 4,
            "session_id": running_session["id"],
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["decision"]["decision"] == "hold_running"
    assert running_session["id"] in body["blocked_session_ids"]

    # El dolor del check-in se refleja en la limitación clínica.
    db_session.expire_all()
    limitation = db_session.get(UserLimitation, uuid.UUID(limitation_id))
    assert limitation is not None
    assert limitation.current_pain_level == 3

    refreshed = client.get("/users/me/plan/current", headers=headers)
    assert refreshed.status_code == 200, refreshed.text
    for session in refreshed.json()["sessions"]:
        if session["session_type"] in ("running", "hybrid"):
            assert session["readiness_decision"] == "hold_running"
            assert session["readiness_blocked"] is True


def test_checkin_high_pain_seeks_medical_and_blocks_everything(client, db_session, monkeypatch):
    headers = _setup_athlete(
        client, db_session, monkeypatch, "readiness-medical@kallpatrain.com"
    )
    assert client.post("/users/me/plan/generate", headers=headers).status_code == 201

    res = client.post(
        "/users/me/checkins",
        headers=headers,
        json={"pain_now": 6, "pain_24h": 5, "sleep_hours": 6, "fatigue": 5},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["decision"]["decision"] == "seek_medical"
    assert body["blocked_session_ids"], "todas las sesiones planificadas deben bloquearse"

    today = client.get("/users/me/readiness/today", headers=headers)
    assert today.status_code == 200, today.text
    assert today.json()["decision"]["decision"] == "seek_medical"


def test_limitation_patch_reevaluates_current_plan(client, db_session, monkeypatch):
    headers = _setup_athlete(
        client, db_session, monkeypatch, "readiness-patch@kallpatrain.com"
    )
    limitation_id = _add_mild_knee_limitation(client, headers)
    assert client.post("/users/me/plan/generate", headers=headers).status_code == 201

    patched = client.patch(
        f"/users/me/limitations/{limitation_id}",
        headers=headers,
        json={"current_pain_level": 4, "severity": "moderate"},
    )
    assert patched.status_code == 200, patched.text

    today = client.get("/users/me/readiness/today", headers=headers)
    assert today.status_code == 200, today.text
    assert today.json()["decision"]["decision"] == "hold_all"

    refreshed = client.get("/users/me/plan/current", headers=headers)
    assert refreshed.status_code == 200, refreshed.text
    blocked = [s for s in refreshed.json()["sessions"] if s["readiness_blocked"]]
    assert blocked, "el plan debe quedar bloqueado tras subir el dolor de la limitación"


def test_pre_session_gate_offers_protective_alternative(client, db_session, monkeypatch):
    headers = _setup_athlete(
        client, db_session, monkeypatch, "readiness-gate@kallpatrain.com"
    )
    _add_mild_knee_limitation(client, headers)
    plan = client.post("/users/me/plan/generate", headers=headers).json()
    running_session = _running_session(plan)

    inj_res = client.get("/catalogs/injuries", headers=headers)
    inj_map = {item["slug"]: item["id"] for item in inj_res.json()}
    client.post(
        "/users/me/checkins",
        headers=headers,
        json={
            "pain_now": 3,
            "pain_24h": 3,
            "injury_tag_id": inj_map["knee_anterior"],
            "session_id": running_session["id"],
        },
    )

    gate = client.post(
        f"/users/me/plan/sessions/{running_session['id']}/readiness",
        headers=headers,
    )
    assert gate.status_code == 200, gate.text
    body = gate.json()
    assert body["decision"] == "hold_running"
    assert body["blocked"] is True
    assert body["alternative_session"] is not None
    assert body["alternative_session"]["items"], "la alternativa no puede quedar vacía"
    assert body["alternative_session"]["session_type"] == "recovery"


# --------------------------------------------------------------------------
# Cuerda: el prompt y el fallback sí la incluyen cuando hay equipo
# --------------------------------------------------------------------------


def test_jump_rope_enters_prompt_when_athlete_has_equipment(client, db_session, monkeypatch):
    from app.services import ai_orchestrator

    headers = _setup_athlete(
        client,
        db_session,
        monkeypatch,
        "jump-rope-prompt@kallpatrain.com",
        with_jump_rope=True,
    )
    user = db_session.scalar(select(User).where(User.email == "jump-rope-prompt@kallpatrain.com"))
    assert user is not None
    ctx = ai_orchestrator.build_athlete_ai_context(db_session, user)
    _system, user_prompt, _vars = ai_orchestrator._render_prompts(None, user, ctx)
    assert "jump-rope-basic-bounce" in user_prompt


def test_jump_rope_appears_in_fallback_plan(client, db_session, monkeypatch):
    headers = _setup_athlete(
        client,
        db_session,
        monkeypatch,
        "jump-rope-fallback@kallpatrain.com",
        with_jump_rope=True,
    )
    res = client.post("/users/me/plan/generate", headers=headers)
    assert res.status_code == 201, res.text
    slugs = [item["exercise"]["slug"] for s in res.json()["sessions"] for item in s["items"]]
    assert any(slug.startswith("jump-rope-") for slug in slugs), slugs

    # Solo se prescriben variantes permitidas por el piso clínico.
    from app.models.exercise import ExerciseCategory

    jump_rope = db_session.scalars(
        select(Exercise).where(Exercise.family_slug == "jump-rope")
    ).all()
    for ex in jump_rope:
        if ex.slug in slugs:
            assert ex.category == ExerciseCategory.RAMP
