from sqlalchemy.orm import Session

from app.db.seed import seed_dev_data
from app.models.equipment import Equipment
from app.models.exercise import Exercise, WarmupTemplate
from app.models.limitation import InjuryTag
from app.models.user import User


def test_seed_dev_data_is_idempotent_and_populates_evolution(
    client,
    db_session: Session,
) -> None:
    seed_dev_data(db_session)
    seed_dev_data(db_session)

    users = db_session.query(User).all()
    assert len(users) == 4
    matias = db_session.query(User).filter(User.email == "matiasg002@outlook.com").one()
    assert matias.role.value == "admin"

    equipment = db_session.query(Equipment).all()
    injuries = db_session.query(InjuryTag).all()
    chest_exercises = db_session.query(Exercise).filter(Exercise.muscle_group == "pecho").all()
    assert len(equipment) >= 23
    assert len(injuries) == 9
    assert len(chest_exercises) >= 105
    assert all(ex.home_friendly for ex in chest_exercises)
    assert sum(1 for ex in chest_exercises if ex.is_technical_variant) == 12

    # Unificación sin duplicados: puente-gluteos pertenece a múltiples library_categories
    bridge = db_session.query(Exercise).filter(Exercise.slug == "puente-gluteos").one()
    assert "lower_body" in (bridge.library_categories or [])
    assert "rehab_hip" in (bridge.library_categories or [])

    # Escaleras de progresión enlazadas para múltiples familias (no solo clamshell)
    for fam in ("clamshell", "pushup", "glute-bridge", "calf-raise", "squat-ladder"):
        members = (
            db_session.query(Exercise)
            .filter(Exercise.family_slug == fam, Exercise.is_technical_variant.is_(False))
            .order_by(Exercise.progression_level)
            .all()
        )
        assert len(members) >= 2, f"Familia {fam} debe tener >=2 niveles"
        assert members[0].progression_exercise_id is not None
        assert members[-1].regression_exercise_id is not None

    warmups = db_session.query(WarmupTemplate).all()
    assert len(warmups) == 5

    exercises_with_media = (
        db_session.query(Exercise).filter(Exercise.media_path.is_not(None)).all()
    )
    all_ex = db_session.query(Exercise).all()
    assert all(
        (ex.description or "").strip() and not (ex.description or "").startswith("Controla escápulas y alinea codos")
        for ex in all_ex
    )
    assert len(all_ex) == 310
    assert len(exercises_with_media) == 310
    assert all(ex.sport_tags for ex in all_ex)
    assert all(ex.family_slug for ex in all_ex)
    assert any("sports_general" in (ex.library_categories or []) for ex in all_ex)
    missing_media = [ex.slug for ex in all_ex if ex.media_path is None]
    assert missing_media == []
    media_slugs = {ex.slug for ex in exercises_with_media}
    assert {
        "band-biceps-curl",
        "dumbbell-biceps-curl",
        "dumbbell-hammer-curl",
        "towel-isometric-biceps-curl",
        "chin-up-supino",
        "bench-tricep-dips",
        "band-tricep-pushdown",
        "band-seated-row",
        "band-face-pull",
        "band-lat-pulldown",
        "pike-pushup",
        "dumbbell-overhead-shoulder-press",
        "banded-good-morning",
        "hip-thrust-home",
        "hollow-body-hold",
        "clamshell-base",
        "puente-gluteos",
        "elevacion-pantorrillas",
        "step-up",
        "single-leg-balance",
        "sentadilla-libre-caja",
        "chest-pushup-flexion-clasica",
        "chest-diamond-pushup",
        "dead-bug",
        "plancha-frontal",
        "pallof-press-band",
        "wall-slides-scapular",
        "band-external-rotation",
        "curtsy-squat",
        "lateral-hip-drop",
        "side-lying-hip-abduction",
        "standing-banded-hip-abduction",
        "monster-walk-banda",
        "tibialis-raises-wall",
        "tibialis-kettlebell-raise",
        "atg-split-squat",
        "heel-elevated-squat",
        "wall-isometric-push",
        "copenhagen-plank",
        "side-plank-hip-adduction",
        "peso-muerto-rumano",
        "single-leg-rdl",
        "nordic-hamstring-curl",
        "remo-mancuerna-banda",
        "pull-up-bar-home",
        "brazos-biceps-triceps",
        "terminal-knee-extension",
        "rodilla-a-pared-ramp",
        "worlds-greatest-stretch",
        "band-pull-apart",
        "progresion-correr-caminar",
        "rodaje-facil-z2",
        "bear-crawl",
        "inchworm-pushup",
        "wrist-forearm-rehab-pack",
        "itb-standing-stretch",
        "tfl-side-lying-stretch",
        "standing-quad-stretch",
        "supine-hamstring-band-stretch",
        "shin-anterior-tibialis-stretch",
        "adductor-butterfly-frog-stretch",
        "supine-lumbar-twist-stretch",
        "childs-pose-lat-reach",
        "cross-body-posterior-shoulder-stretch",
        "upper-trap-levator-neck-stretch",
        "tricep-lat-overhead-stretch",
        "forearm-wrist-flexor-extensor-stretch",
        "banded-rdl",
        "lateral-hip-drop",
        "lateral-hip-drop-band",
        "curtsy-squat-band",
        "single-leg-glute-bridge-band",
        "hip-thrust-band",
        "sliding-hamstring-curl-towel",
        "goblet-squat-home",
        "banded-squat",
        "bulgarian-split-squat-band",
        "towel-isometric-row-door",
        "superman-back-extension",
        "band-overhead-tricep-extension",
        "bodyweight-tricep-extension",
        "side-plank-knee",
        "frog-rockers-mobility",
        "shin-box-hip-extension",
        "lizard-pose-elbow-instep",
        "cossack-squat-flow",
        "crab-reach-thoracic-bridge",
        "shoulder-cars-360",
        "hip-cars-standing",
        "banded-ankle-distraction",
        "banded-hip-distraction",
        "jefferson-curl-light",
        "beast-to-crab-flow",
        "jump-rope-basic-bounce",
        "jump-rope-boxer-step",
        "jump-rope-high-knees",
        "jump-rope-double-unders",
    }.issubset(media_slugs)

    login_res = client.post(
        "/auth/login",
        json={"email": "atleta@kallpatrain.com", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    rehab_res = client.get(
        "/catalogs/exercises?library_category=rehab_knee",
        headers=headers,
    )
    assert rehab_res.status_code == 200
    rehab_slugs = {item["slug"] for item in rehab_res.json()}
    assert "terminal-knee-extension" in rehab_slugs

    warmups_res = client.get("/catalogs/warmups", headers=headers)
    assert warmups_res.status_code == 200
    assert len(warmups_res.json()) == 5

    evo_res = client.get("/users/me/evolution", headers=headers)
    assert evo_res.status_code == 200
    evo = evo_res.json()
    assert evo["profile"]["onboarding_completed"] is True
    assert evo["profile"]["terms_accepted_at"] is not None
    assert evo["profile"]["strength_weekdays"] == ["mon", "wed", "fri", "sat"]

    from app.models.ai_agent import AiAgent

    agent_keys = {a.key for a in db_session.query(AiAgent).all()}
    assert {
        "onboarding_plan_architect",
        "readiness_triage",
        "clinical_safety_gate",
        "run_return_gate",
        "strength_progression",
        "weekly_reviewer",
        "coach_chat",
    }.issubset(agent_keys)
    assert evo["weekly_total_sessions"] == 7
    assert len(evo["limitations"]) == 2
    assert len(evo["metric_series"]) == 5
    assert len(evo["race_events"]) == 2
