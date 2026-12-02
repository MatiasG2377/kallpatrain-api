"""Tests del piso de seguridad clínica determinista (Sprint 0).

Regla central: la restricción depende de la lesión activa y de su severidad,
no únicamente del dolor autoreportado. Una lesión activa con dolor 0/10 no
puede desbloquear carrera ni impacto alto.
"""

from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from app.models.exercise import ExerciseCategory
from app.services.clinical_rules import (
    build_safety_verdict,
    evaluate_exercise,
    exercise_allowed,
)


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


def _verdict(*limitations: FakeLimitation, parq: bool = False):
    return build_safety_verdict(
        FakeSummary(limitations=list(limitations), profile=FakeProfile(parq))
    )


def _exercise(
    slug: str,
    *,
    category: ExerciseCategory = ExerciseCategory.STRENGTH,
    impact: str = "low",
    pain_max: int = 2,
    contraindications: list[int] | None = None,
    technical: bool = False,
):
    return SimpleNamespace(
        slug=slug,
        category=category,
        impact_level=impact,
        pain_threshold_max=pain_max,
        contraindicated_injury_ids=contraindications or [],
        is_technical_variant=technical,
    )


# --------------------------------------------------------------------------
# Veredicto agregado
# --------------------------------------------------------------------------


def test_active_knee_with_zero_pain_still_caps_impact_and_blocks_hard_running():
    verdict = _verdict(
        FakeLimitation(FakeTag("knee_anterior", "Rodilla anterior"), severity="mild")
    )

    assert verdict.max_pain == 0
    assert verdict.impact_cap == "low"
    assert verdict.easy_run_only is True
    assert verdict.running_allowed is True  # trote suave permitido
    assert verdict.max_rpe == 8

    easy = _exercise(
        "rodaje-facil-z2",
        category=ExerciseCategory.RUNNING,
        impact="moderate",
        pain_max=2,
    )
    intervals = _exercise(
        "intervalos-ritmo-run",
        category=ExerciseCategory.RUNNING,
        impact="high",
        pain_max=1,
    )
    burpee = _exercise("burpees-controlled", impact="high", pain_max=0)

    assert exercise_allowed(easy, verdict) is True
    assert exercise_allowed(intervals, verdict) is False
    assert exercise_allowed(burpee, verdict) is False


def test_knee_moderate_severity_blocks_running_even_without_pain():
    verdict = _verdict(
        FakeLimitation(FakeTag("knee_anterior", "Rodilla anterior"), severity="moderate")
    )

    assert verdict.run_clearance == "blocked"
    assert verdict.running_allowed is False
    assert exercise_allowed(
        _exercise("rodaje-facil-z2", category=ExerciseCategory.RUNNING, impact="moderate"),
        verdict,
    ) is False


def test_pain_three_forces_low_impact_and_rpe_six():
    verdict = _verdict(
        FakeLimitation(
            FakeTag("knee_anterior", "Rodilla anterior"),
            severity="mild",
            current_pain_level=3,
        )
    )

    assert verdict.max_pain == 3
    assert verdict.impact_cap == "low"
    assert verdict.max_rpe == 6
    assert verdict.run_clearance == "blocked"


def test_contraindicated_exercise_is_blocked_regardless_of_impact():
    verdict = _verdict(
        FakeLimitation(FakeTag("shoulder_impingement", "Hombro"), injury_tag_id=4)
    )
    pressing = _exercise("press-militar", impact="low", contraindications=[4])

    allowed, reason = evaluate_exercise(pressing, verdict)
    assert allowed is False
    assert "contraindicado" in reason


def test_technical_variants_are_never_prescribed():
    verdict = _verdict()
    variant = _exercise("sentadilla-barra-tecnica", technical=True)

    allowed, reason = evaluate_exercise(variant, verdict)
    assert allowed is False
    assert "variante técnica" in reason


def test_parq_positive_caps_rpe_and_running():
    verdict = _verdict(parq=True)

    assert verdict.medical_clearance_required is True
    assert verdict.impact_cap == "low"
    assert verdict.run_clearance == "easy_only"
    assert verdict.max_rpe == 6


def test_pain_threshold_is_respected():
    verdict = _verdict(
        FakeLimitation(
            FakeTag("lower_back", "Espalda baja"),
            severity="mild",
            current_pain_level=2,
        )
    )
    strict = _exercise("peso-muerto", impact="low", pain_max=1)

    allowed, reason = evaluate_exercise(strict, verdict)
    assert allowed is False
    assert "umbral de dolor" in reason


def test_non_running_injury_with_high_pain_still_blocks_running_via_impact_cap():
    verdict = _verdict(
        FakeLimitation(
            FakeTag("lower_back", "Espalda baja"),
            severity="mild",
            current_pain_level=3,
        )
    )

    # No es una lesión de carrera, pero el tope de impacto global impide correr.
    assert verdict.run_clearance == "full"
    assert verdict.running_allowed is False
    assert "Espalda baja" in verdict.run_hold_reason
    assert exercise_allowed(
        _exercise("rodaje-facil-z2", category=ExerciseCategory.RUNNING, impact="moderate"),
        verdict,
    ) is False


# --------------------------------------------------------------------------
# Integración con la generación de plan
# --------------------------------------------------------------------------


def test_generated_plan_with_knee_injury_has_no_running_or_high_impact(
    client, db_session, monkeypatch
):
    from app.core.config import get_settings
    from app.db.seed import seed_dev_data
    from tests.conftest import register_and_login
    from tests.test_training_plans import _complete_onboarding

    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="knee-zero-pain@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight", "dumbbells", "resistance_bands"],
        limitation_pain=0,
        injury_slug="knee_anterior",
    )
    # El helper marca PAR-Q positivo por tener una limitación; aquí aislamos la
    # regla de lesión, así que desactivamos el flag médico.
    clear = client.patch(
        "/users/me/profile", headers=headers, json={"parq_bone_joint_issue": False}
    )
    assert clear.status_code == 200, clear.text

    res = client.post("/users/me/plan/generate", headers=headers)
    assert res.status_code == 201, res.text
    plan = res.json()

    # La lesión está activa aunque el dolor sea 0/10: el plan debe protegerla.
    assert "pausa" in (plan["safety_banner"] or "").lower()

    items = [item for session in plan["sessions"] for item in session["items"]]
    assert items, "el plan no puede quedar vacío"

    from app.models.exercise import Exercise

    category_by_slug = {
        ex.slug: ex.category for ex in db_session.query(Exercise).all()
    }
    for item in items:
        ex = item["exercise"]
        assert category_by_slug[ex["slug"]] != ExerciseCategory.RUNNING, ex["slug"]
        assert (ex["impact_level"] or "low") != "high", ex["slug"]


def test_jump_rope_respects_clinical_impact_and_injury_guardrails(db_session):
    from app.db.seed import seed_dev_data
    from app.models.exercise import Exercise
    from app.models.limitation import InjuryTag

    seed_dev_data(db_session)
    tags_by_slug = {t.slug: t for t in db_session.query(InjuryTag).all()}
    jump_slugs = (
        "jump-rope-basic-bounce",
        "jump-rope-boxer-step",
        "jump-rope-high-knees",
        "jump-rope-double-unders",
    )
    exercises = {
        ex.slug: ex
        for ex in db_session.query(Exercise).filter(Exercise.slug.in_(jump_slugs)).all()
    }
    assert set(exercises.keys()) == set(jump_slugs)

    # Atleta sano: todos permitidos
    healthy_verdict = build_safety_verdict(FakeSummary())
    assert all(exercise_allowed(exercises[s], healthy_verdict) for s in jump_slugs)

    # Lesión activa de miembro inferior (incluso con dolor 0/10): bloquea todo salto de cuerda
    knee_tag = tags_by_slug["knee_anterior"]
    knee_verdict = build_safety_verdict(
        FakeSummary(
            limitations=[
                FakeLimitation(
                    injury_tag=FakeTag(slug=knee_tag.slug, name=knee_tag.name),
                    injury_tag_id=knee_tag.id,
                    severity="mild",
                    current_pain_level=0,
                )
            ]
        )
    )
    assert all(not exercise_allowed(exercises[s], knee_verdict) for s in jump_slugs)

    # Lesión leve de cadera sin dolor (impact_cap="moderate"): permite básico/boxer, bloquea HIIT/double-unders
    hip_tag = tags_by_slug["hip_glute"]
    hip_verdict = build_safety_verdict(
        FakeSummary(
            limitations=[
                FakeLimitation(
                    injury_tag=FakeTag(slug=hip_tag.slug, name=hip_tag.name),
                    injury_tag_id=hip_tag.id,
                    severity="mild",
                    current_pain_level=0,
                )
            ]
        )
    )
    assert exercise_allowed(exercises["jump-rope-basic-bounce"], hip_verdict)
    assert exercise_allowed(exercises["jump-rope-boxer-step"], hip_verdict)
    assert not exercise_allowed(exercises["jump-rope-high-knees"], hip_verdict)
    assert not exercise_allowed(exercises["jump-rope-double-unders"], hip_verdict)
