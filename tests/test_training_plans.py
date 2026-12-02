from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import seed_dev_data
from app.models.training_plan import PlanStatus, SessionBlockType, SessionStatus, SessionType
from app.schemas.training_plan import (
    GeneratedPlanPayload,
    GeneratedSessionItemPayload,
    GeneratedSessionPayload,
    MacroPhaseSchema,
)
from app.services import ai_orchestrator
from tests.conftest import create_admin_and_login, register_and_login


def _complete_onboarding(
    client,
    headers: dict[str, str],
    *,
    parq_chest_pain: bool = False,
    equipment_slugs: list[str] | None = None,
    limitation_pain: int | None = None,
    injury_slug: str | None = None,
) -> None:
    if equipment_slugs is not None:
        eq_res = client.get("/catalogs/equipment", headers=headers)
        assert eq_res.status_code == 200
        eq_map = {item["slug"]: item["id"] for item in eq_res.json()}
        selected_ids = [eq_map[s] for s in equipment_slugs if s in eq_map]
        put_eq = client.put(
            "/users/me/equipment",
            headers=headers,
            json={"equipment_ids": selected_ids},
        )
        assert put_eq.status_code == 200, put_eq.text

    if injury_slug is not None and limitation_pain is not None:
        inj_res = client.get("/catalogs/injuries", headers=headers)
        assert inj_res.status_code == 200
        inj_map = {item["slug"]: item["id"] for item in inj_res.json()}
        add_lim = client.post(
            "/users/me/limitations",
            headers=headers,
            json={
                "injury_tag_id": inj_map[injury_slug],
                "severity": "moderate",
                "current_pain_level": limitation_pain,
                "triggers_notes": "Molestia al incrementar carga",
                "is_active": True,
            },
        )
        assert add_lim.status_code == 201, add_lim.text

    patch_res = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "primary_goal": "hybrid_performance",
            "training_why": "Correr 10K sin molestias de rodilla",
            "coaching_tone": "technical",
            "intensity_preference": "challenging",
            "strength_weekdays": ["mon", "wed"],
            "running_weekdays": ["tue", "sat"],
            "weekday_focus_map": {
                "mon": "lower_body",
                "wed": "upper_body",
                "thu": "core_rehab",
                "sat": "run_long",
            },
            "session_duration_minutes": None,
            "parq_chest_pain": parq_chest_pain,
            "parq_dizziness": False,
            "parq_heart_condition": False,
            "parq_bone_joint_issue": limitation_pain is not None,
            "parq_medical_advice": False,
            "accept_terms": True,
            "accept_ai_data": True,
            "notes_for_ai": "Priorizar técnica y estabilidad de cadera.",
            "onboarding_completed": True,
            "onboarding_step": 6,
        },
    )
    assert patch_res.status_code == 200, patch_res.text


def test_generate_plan_fallback_and_session_feedback(client, db_session: Session, monkeypatch):
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="runner@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight", "resistance_bands"],
    )

    gen_res = client.post("/users/me/plan/generate", headers=headers)
    assert gen_res.status_code == 201, gen_res.text
    plan = gen_res.json()
    assert plan["version"] == 1
    assert plan["status"] == PlanStatus.ACTIVE.value
    assert plan["generation_mode"] == "fallback"
    assert plan["is_current"] is True
    assert [s["weekday"] for s in plan["sessions"]] == ["mon", "tue", "wed", "thu", "sat"]
    assert "Piernas y Cadera" in plan["sessions"][0]["title"]
    assert "Tirada Larga" in plan["sessions"][-1]["title"]
    assert len(plan["macro_phases"]) == 3

    cur_res = client.get("/users/me/plan/current", headers=headers)
    assert cur_res.status_code == 200
    assert cur_res.json()["id"] == plan["id"]

    first_session_id = plan["sessions"][0]["id"]
    fb_res = client.post(
        f"/users/me/plan/sessions/{first_session_id}/feedback",
        headers=headers,
        json={
            "status": "completed",
            "athlete_rpe": 6,
            "athlete_pain_level": 1,
            "athlete_next_intensity": "increase",
            "athlete_notes": "Sensaciones sólidas en el bloque principal",
        },
    )
    assert fb_res.status_code == 200, fb_res.text
    fb_data = fb_res.json()
    assert fb_data["status"] == SessionStatus.COMPLETED.value
    assert fb_data["athlete_rpe"] == 6
    assert fb_data["athlete_pain_level"] == 1
    assert fb_data["athlete_next_intensity"] == "increase"
    assert fb_data["completed_at"] is not None

    # Regenerar incrementa versión y archiva v1.
    regen_res = client.post("/users/me/plan/generate", headers=headers)
    assert regen_res.status_code == 201
    assert regen_res.json()["version"] == 2


def test_post_llm_guardrails_regress_unsafe_exercise_and_cap_parq_rpe(
    client, db_session: Session, monkeypatch
):
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", "fake-test-key")

    def fake_gemini(_agent, _sys, _usr):
        payload = GeneratedPlanPayload(
            title="Plan AI Pro",
            coach_summary="Plan generado por el modelo simulado para pruebas de guardrails.",
            macro_phases=[
                MacroPhaseSchema(
                    phase_number=1,
                    name="Base",
                    weeks="Semanas 1-4",
                    focus="Estabilidad y control",
                )
            ],
            weekly_focus="Consolidar técnica sin dolor",
            sessions=[
                GeneratedSessionPayload(
                    weekday="mon",
                    session_type=SessionType.STRENGTH,
                    title="Fuerza Segura",
                    objective="Trabajo de glúteo medio controlado",
                    estimated_minutes=45,
                    target_rpe=9,  # Debe bajar a <= 6 por PAR-Q + dolor
                    items=[
                        GeneratedSessionItemPayload(
                            # pain_threshold_max=0, contraindicado con dolor=2 -> debe regresar a clamshell-con-banda (threshold=2)
                            exercise_slug="clamshell-elevado-con-banda",
                            block_type=SessionBlockType.REHAB,
                            sets=3,
                            prescription="12 reps por lado",
                            rest_seconds=45,
                        ),
                        GeneratedSessionItemPayload(
                            # Contraindicado por knee_anterior y sin mancuernas/banco -> se descarta
                            exercise_slug="sentadilla-bulgara",
                            block_type=SessionBlockType.MAIN,
                            sets=3,
                            prescription="8 reps por lado",
                            rest_seconds=60,
                        ),
                        GeneratedSessionItemPayload(
                            # Inventado por alucinación -> se descarta
                            exercise_slug="ejercicio-inventado-xyz",
                            block_type=SessionBlockType.MAIN,
                            sets=3,
                            prescription="10 reps",
                            rest_seconds=60,
                        ),
                    ],
                )
            ],
        )
        return payload, 320, 180

    monkeypatch.setattr(ai_orchestrator, "_call_gemini_structured", fake_gemini)

    reg_data, headers = register_and_login(client, email="parq@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        parq_chest_pain=True,
        equipment_slugs=["bodyweight", "resistance_bands"],
        injury_slug="knee_anterior",
        limitation_pain=2,
    )

    res = client.post("/users/me/plan/generate", headers=headers)
    assert res.status_code == 201, res.text
    plan = res.json()
    assert plan["status"] == PlanStatus.NEEDS_CLEARANCE.value
    assert plan["generation_mode"] == "gemini"
    assert plan["safety_banner"] is not None
    session = plan["sessions"][0]
    assert session["target_rpe"] <= 6
    slugs = [item["exercise"]["slug"] for item in session["items"] if item["exercise"]]
    assert "clamshell-con-banda" in slugs
    assert "clamshell-elevado-con-banda" not in slugs
    assert "sentadilla-bulgara" not in slugs

    # Verificar auditoría desde Backoffice
    _, admin_headers = create_admin_and_login(
        client, db_session, email="admin-plans@kallpatrain.com"
    )
    logs_res = client.get("/admin/ai-logs", headers=admin_headers)
    assert logs_res.status_code == 200, logs_res.text
    logs = logs_res.json()
    assert len(logs) >= 1
    assert logs[0]["provider"] == "gemini"
    assert logs[0]["input_tokens"] == 320
    assert logs[0]["output_tokens"] == 180
    assert logs[0]["user_email"] == "parq@kallpatrain.com"

    # Admin también puede generar o leer el plan del atleta
    admin_plan_res = client.get(f"/admin/users/{reg_data['id']}/plan", headers=admin_headers)
    assert admin_plan_res.status_code == 200
    assert admin_plan_res.json()["id"] == plan["id"]

    # Usuario regular no accede a /admin/ai-logs
    forbidden = client.get("/admin/ai-logs", headers=headers)
    assert forbidden.status_code == 403


def test_weekly_custom_config_with_daily_rehab_note_and_combined_splits(
    client, db_session: Session, monkeypatch
):
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="custom-week@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight", "dumbbells", "resistance_bands"],
    )

    patch_custom = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "weekly_custom_config": {
                "daily_addons": [],
                "custom_rules_note": "Todos los días un poco de pierna y glúteo como rehabilitación de la rodilla.",
                "days": {
                    "mon": {"run_type": "none", "muscle_groups": ["arms", "chest"]},
                    "tue": {"run_type": "caco", "muscle_groups": []},
                    "thu": {"run_type": "intervals", "muscle_groups": []},
                },
            },
        },
    )
    assert patch_custom.status_code == 200, patch_custom.text

    plan_res = client.post("/users/me/plan/generate", headers=headers)
    assert plan_res.status_code == 201, plan_res.text
    plan = plan_res.json()
    by_day = {s["weekday"]: s for s in plan["sessions"]}

    mon_items = by_day["mon"]["items"]
    mon_slugs = [i["exercise"]["slug"] for i in mon_items if i["exercise"]]
    assert "brazos-biceps-triceps" in mon_slugs
    assert any(
        i["exercise"] and i["exercise"]["muscle_group"] == "pecho"
        for i in mon_items
    )
    # Refuerzo diario de pierna/glúteo inferido de la regla libre en el día de brazos+pecho
    assert any(
        i["block_type"] == "rehab" and "pierna/glúteo" in (i["coach_note"] or "").lower()
        for i in by_day["mon"]["items"]
    )

    tue_slugs = [i["exercise"]["slug"] for i in by_day["tue"]["items"] if i["exercise"]]
    assert "progresion-correr-caminar" in tue_slugs

    thu_slugs = [i["exercise"]["slug"] for i in by_day["thu"]["items"] if i["exercise"]]
    assert "intervalos-ritmo-run" in thu_slugs


def test_muscle_progress_gamification_progression_and_decay(
    client, db_session: Session, monkeypatch
):
    from datetime import UTC, datetime, timedelta
    from app.models.muscle_progress import MuscleProgress

    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="gamify@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight", "dumbbells"],
    )
    client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "weekly_custom_config": {
                "daily_addons": [],
                "days": {"mon": {"run_type": "none", "muscle_groups": ["arms", "chest"]}},
            }
        },
    )

    plan = client.post("/users/me/plan/generate", headers=headers).json()
    mon_session = next(s for s in plan["sessions"] if s["weekday"] == "mon")

    # Completar sesión 1 de brazos + pecho: progreso realista (<10%), no 50% de golpe.
    fb = client.post(
        f"/users/me/plan/sessions/{mon_session['id']}/feedback",
        headers=headers,
        json={
            "status": "completed",
            "athlete_rpe": 7,
            "athlete_pain_level": 0,
            "athlete_next_intensity": "increase",
        },
    )
    assert fb.status_code == 200, fb.text

    # Re-enviar feedback no debe duplicar estímulo en el mismo session_id
    client.post(
        f"/users/me/plan/sessions/{mon_session['id']}/feedback",
        headers=headers,
        json={"status": "completed", "athlete_rpe": 8, "athlete_pain_level": 0},
    )

    progress_res = client.get("/users/me/body-progress", headers=headers)
    assert progress_res.status_code == 200, progress_res.text
    body = progress_res.json()
    zones = {z["zone_key"]: z for z in body["zones"]}

    assert 1.0 <= zones["chest"]["score_pct"] <= 8.0
    assert 1.0 <= zones["arms"]["score_pct"] <= 8.0
    assert zones["chest"]["sessions_count"] == 1
    assert zones["legs"]["score_pct"] == 0.0
    assert zones["legs"]["trend"] == "untrained"

    # Simular 12 días sin entrenar pecho -> decaimiento coherente después de 7 días de gracia
    chest_row = db_session.query(MuscleProgress).filter(MuscleProgress.muscle_group == "chest").first()
    assert chest_row is not None
    before_decay = float(chest_row.score_pct)
    chest_row.last_trained_at = datetime.now(UTC) - timedelta(days=12)
    db_session.add(chest_row)
    db_session.commit()

    decayed_body = client.get("/users/me/body-progress", headers=headers).json()
    decayed_chest = {z["zone_key"]: z for z in decayed_body["zones"]}["chest"]
    assert decayed_chest["score_pct"] < before_decay
    assert decayed_chest["trend"] == "decaying"


def test_filter_safe_exercises_blocks_high_impact_on_active_pain(
    client, db_session: Session
):
    from app.models.limitation import InjuryTag
    from app.models.user import User
    from app.services import admin_service, ai_orchestrator, profile_service

    seed_dev_data(db_session)
    user, headers = register_and_login(client, email="pain-guard@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight"],
    )

    all_ex = admin_service.list_exercises(db_session, active_only=True)
    db_user = db_session.query(User).filter(User.email == "pain-guard@kallpatrain.com").one()
    summary_clean = profile_service.get_onboarding_summary(db_session, db_user)
    safe_clean, _, max_pain_clean, _ = ai_orchestrator.filter_safe_exercises(
        db_session, summary=summary_clean, all_exercises=all_ex
    )
    assert max_pain_clean == 0
    assert any(ex.impact_level == "high" for ex in safe_clean)

    # Registrar dolor activo leve (2/10): alto impacto debe quedar excluido
    ankle_tag = db_session.query(InjuryTag).filter(InjuryTag.slug == "ankle_sprain").first()
    if ankle_tag is None:
        ankle_tag = db_session.query(InjuryTag).first()
    assert ankle_tag is not None
    lim_res = client.post(
        "/users/me/limitations",
        headers=headers,
        json={
            "injury_tag_id": ankle_tag.id,
            "severity": "mild",
            "current_pain_level": 2,
            "is_active": True,
        },
    )
    assert lim_res.status_code in (200, 201), lim_res.text

    db_session.expire_all()
    summary_pain = profile_service.get_onboarding_summary(db_session, db_user)
    safe_pain, _, max_pain_active, _ = ai_orchestrator.filter_safe_exercises(
        db_session, summary=summary_pain, all_exercises=all_ex
    )
    assert max_pain_active == 2
    assert all((ex.impact_level or "low") != "high" for ex in safe_pain)


def test_recovery_return_mode_blocks_10km_and_tracks_stepwise_progression(
    client, db_session: Session, monkeypatch
):
    from app.models.user import User
    from app.schemas.training_plan import (
        GeneratedPlanPayload,
        GeneratedSessionItemPayload,
        GeneratedSessionPayload,
    )
    from app.models.training_plan import SessionBlockType, SessionType
    from app.services import ai_orchestrator

    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="return-run@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight", "dumbbells", "resistance_bands"],
    )
    patch_res = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "primary_goal": "rehab_return",
            "notes_for_ai": "Recuperándome de lesión de rodilla, volver paso a paso a correr",
            "running_weekdays": ["tue", "sat"],
        },
    )
    assert patch_res.status_code == 200, patch_res.text

    db_user = db_session.query(User).filter(User.email == "return-run@kallpatrain.com").one()
    ctx_initial = ai_orchestrator.build_athlete_ai_context(db_session, db_user)
    assert ctx_initial.recovery_return_mode is True
    assert ctx_initial.recovery_stage == "caco_intro"

    # Si un payload intenta mandar 10 km o intervalos en recuperación, el guardrail lo recorta a CACO
    unsafe_10k_payload = GeneratedPlanPayload(
        title="Plan agresivo",
        coach_summary="Resumen largo de prueba suficientemente descriptivo.",
        weekly_focus="Volumen alto no seguro en recuperación inmediata.",
        sessions=[
            GeneratedSessionPayload(
                weekday="tue",
                session_type=SessionType.RUNNING,
                title="Martes 10K",
                objective="Correr 10 km rápido desde la semana 1.",
                estimated_minutes=60,
                target_rpe=8,
                items=[
                    GeneratedSessionItemPayload(
                        exercise_slug="rodaje-facil-z2",
                        block_type=SessionBlockType.CARDIO,
                        sets=1,
                        prescription="10 km ritmo alegre",
                        rest_seconds=0,
                    ),
                    GeneratedSessionItemPayload(
                        exercise_slug="intervalos-ritmo-run",
                        block_type=SessionBlockType.CARDIO,
                        sets=1,
                        prescription="6 x 1 km rápidos",
                        rest_seconds=60,
                    ),
                ],
            )
        ],
    )
    sanitized, _ = ai_orchestrator._enforce_guardrails(unsafe_10k_payload, ctx_initial)
    tue_items = sanitized.sessions[0].items
    assert all("10 km" not in item.prescription.lower() for item in tue_items)
    assert all(item.exercise_slug == "progresion-correr-caminar" for item in tue_items)
    assert "caco" in tue_items[0].prescription.lower()

    # El plan real generado también arranca paso a paso con CACO y macro-fases graduales
    plan = client.post("/users/me/plan/generate", headers=headers).json()
    assert "CACO" in plan["macro_phases"][0]["name"]
    tue_session = next(s for s in plan["sessions"] if s["weekday"] == "tue")
    assert any(
        "caco" in (i["prescription"] or "").lower() for i in tue_session["items"]
    )

    # Completar la sesión con 0 dolor avanza automáticamente de Etapa 1 (CACO) a Etapa 2 (1-2 km)
    fb = client.post(
        f"/users/me/plan/sessions/{tue_session['id']}/feedback",
        headers=headers,
        json={"status": "completed", "athlete_rpe": 5, "athlete_pain_level": 0},
    )
    assert fb.status_code == 200, fb.text

    db_session.expire_all()
    ctx_after_checkin = ai_orchestrator.build_athlete_ai_context(db_session, db_user)
    assert ctx_after_checkin.recent_completed_sessions >= 1
    assert ctx_after_checkin.recovery_stage == "1km_2km_return"


def test_generated_plan_includes_injury_targeted_cooldown_stretches(
    client, db_session: Session, monkeypatch
):
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="itb@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight", "resistance_bands"],
        limitation_pain=2,
        injury_slug="knee_lateral",
    )

    res = client.post("/users/me/plan/generate", headers=headers)
    assert res.status_code == 201, res.text
    sessions = res.json()["sessions"]
    stretch_slugs = {
        item["exercise"]["slug"]
        for s in sessions
        for item in s["items"]
        if item.get("exercise") and "flexibility" in (item["exercise"].get("library_categories") or [])
    }
    assert stretch_slugs & {
        "itb-standing-stretch",
        "tfl-side-lying-stretch",
        "figure-four-piriformis-stretch",
        "adductor-butterfly-frog-stretch",
    }


def test_session_feedback_persists_set_logs_and_advances_next_week(
    client, db_session: Session, monkeypatch
):
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="week2@kallpatrain.com")
    _complete_onboarding(client, headers, equipment_slugs=["bodyweight", "dumbbells"])

    plan_res = client.post("/users/me/plan/generate", headers=headers)
    assert plan_res.status_code == 201, plan_res.text
    plan_v1 = plan_res.json()
    mon = next(s for s in plan_v1["sessions"] if s["weekday"] == "mon")
    main_item = next(
        (i for i in mon["items"] if i["block_type"] == "main"),
        mon["items"][0],
    )

    fb_res = client.post(
        f"/users/me/plan/sessions/{mon['id']}/feedback",
        headers=headers,
        json={
            "status": "completed",
            "athlete_rpe": 6,
            "athlete_pain_level": 0,
            "athlete_next_intensity": "increase",
            "set_logs": [
                {
                    "session_item_id": main_item["id"],
                    "set_number": 1,
                    "reps_completed": 12,
                    "weight_kg": 15.0,
                    "notes": "Fluido",
                },
                {
                    "session_item_id": main_item["id"],
                    "set_number": 2,
                    "reps_completed": 10,
                    "weight_kg": 15.0,
                },
            ],
        },
    )
    assert fb_res.status_code == 200, fb_res.text
    updated_item = next(i for i in fb_res.json()["items"] if i["id"] == main_item["id"])
    assert len(updated_item["set_logs"]) == 2
    assert updated_item["set_logs"][0]["weight_kg"] == 15.0
    assert updated_item["set_logs"][0]["reps_completed"] == 12

    next_res = client.post("/users/me/plan/next-week", headers=headers)
    assert next_res.status_code == 201, next_res.text
    plan_v2 = next_res.json()
    assert plan_v2["version"] == plan_v1["version"] + 1
    assert "Semana 2" in plan_v2["title"]
    assert all(s["week_number"] == 2 for s in plan_v2["sessions"])
    assert plan_v2["source_agent_key"] == "strength_progression"





