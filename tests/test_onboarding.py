import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

from tests.conftest import register_and_login


def test_catalogs_return_seeded_items(client: TestClient) -> None:
    assert client.get("/catalogs/equipment").status_code == 401
    _, headers = register_and_login(client)

    eq_res = client.get("/catalogs/equipment", headers=headers)
    assert eq_res.status_code == 200
    eq_items = eq_res.json()
    assert len(eq_items) >= 5
    assert any(item["slug"] == "resistance_bands" for item in eq_items)

    inj_res = client.get("/catalogs/injuries", headers=headers)
    assert inj_res.status_code == 200
    inj_items = inj_res.json()
    assert len(inj_items) >= 5
    assert any(item["slug"] == "knee_lateral" for item in inj_items)


def test_progressive_profile_onboarding_flow(client: TestClient) -> None:
    _, headers = register_and_login(client)

    # Auto-creates profile on first read
    initial = client.get("/users/me/profile", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["onboarding_step"] == 0
    assert initial.json()["onboarding_completed"] is False
    assert initial.json()["preferred_units"] == "metric"

    # Step 1: Anthropometry & altitude
    step1 = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "birth_date": "1998-05-15",
            "biological_sex": "male",
            "height_cm": "175.50",
            "weight_kg": "72.30",
            "city_altitude_meters": 2850,
            "onboarding_step": 1,
        },
    )
    assert step1.status_code == 200
    assert step1.json()["city_altitude_meters"] == 2850
    assert step1.json()["onboarding_step"] == 1

    # Intentar finalizar sin aceptar términos/datos debe fallar con 422
    no_consent = client.patch(
        "/users/me/profile",
        headers=headers,
        json={"onboarding_completed": True},
    )
    assert no_consent.status_code == 422

    # Step 2..6: Metas, agenda real lun-dom, PAR-Q y consentimientos explícitos
    step2 = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "primary_goal": "hybrid_performance",
            "training_why": "Correr 21K fuerte y sin dolor",
            "coaching_tone": "direct",
            "years_training": 2,
            "strength_experience": "intermediate",
            "running_experience": "beginner",
            "strength_weekdays": ["mon", "wed", "fri", "sat"],
            "running_weekdays": ["tue", "thu", "sun"],
            "session_duration_minutes": 60,
            "preferred_training_window": "morning",
            "timezone": "America/Lima",
            "training_location": "home",
            "avg_sleep_hours": "7.5",
            "sleep_quality": 4,
            "occupation_activity_level": "sedentary",
            "nutrition_focus": "performance",
            "parq_chest_pain": False,
            "parq_dizziness": False,
            "parq_heart_condition": False,
            "parq_bone_joint_issue": True,
            "parq_medical_advice": False,
            "accept_terms": True,
            "accept_ai_data": True,
            "notes_for_ai": "Mantener búlgara y flexiones Tyson",
            "onboarding_step": 6,
            "onboarding_completed": True,
        },
    )
    assert step2.status_code == 200
    body = step2.json()
    assert body["city_altitude_meters"] == 2850
    assert body["strength_days_per_week"] == 4
    assert body["running_days_per_week"] == 3
    assert body["strength_weekdays"] == ["mon", "wed", "fri", "sat"]
    assert body["medical_clearance_required"] is True
    assert body["parq_completed_at"] is not None
    assert body["terms_accepted_at"] is not None
    assert body["ai_data_consent_at"] is not None
    assert body["onboarding_completed"] is True

    # Revocación de consentimiento limpia timestamp y revierte onboarding_completed
    revoked = client.patch(
        "/users/me/profile",
        headers=headers,
        json={"accept_ai_data": False},
    )
    assert revoked.status_code == 200
    assert revoked.json()["ai_data_consent_at"] is None
    assert revoked.json()["onboarding_completed"] is False

    # Invalid validations
    future_dob = (date.today() + timedelta(days=1)).isoformat()
    assert (
        client.patch(
            "/users/me/profile",
            headers=headers,
            json={"birth_date": future_dob},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/users/me/profile",
            headers=headers,
            json={"strength_days_per_week": 9},
        ).status_code
        == 422
    )


def test_equipment_limitations_metrics_and_isolation(client: TestClient) -> None:
    _, headers_a = register_and_login(client, email="usera@example.com")
    _, headers_b = register_and_login(client, email="userb@example.com")

    eq_items = client.get("/catalogs/equipment", headers=headers_a).json()
    inj_items = client.get("/catalogs/injuries", headers=headers_a).json()
    selected_eq_ids = [eq_items[0]["id"], eq_items[1]["id"]]

    # Equipment replacement with duplicates and invalid ID rejection
    put_eq = client.put(
        "/users/me/equipment",
        headers=headers_a,
        json={"equipment_ids": [selected_eq_ids[0], selected_eq_ids[1], selected_eq_ids[0]]},
    )
    assert put_eq.status_code == 200
    assert len(put_eq.json()) == 2

    bad_eq = client.put(
        "/users/me/equipment",
        headers=headers_a,
        json={"equipment_ids": [999999]},
    )
    assert bad_eq.status_code == 400

    # Limitations CRUD + isolation
    lim_res = client.post(
        "/users/me/limitations",
        headers=headers_a,
        json={
            "injury_tag_id": inj_items[0]["id"],
            "severity": "moderate",
            "current_pain_level": 3,
            "triggers_notes": "Molesta al bajar escaleras",
        },
    )
    assert lim_res.status_code == 201
    lim_id = lim_res.json()["id"]
    assert lim_res.json()["is_active"] is True

    # User B cannot update or delete User A's limitation
    assert (
        client.patch(
            f"/users/me/limitations/{lim_id}",
            headers=headers_b,
            json={"current_pain_level": 1},
        ).status_code
        == 404
    )
    assert client.delete(f"/users/me/limitations/{lim_id}", headers=headers_b).status_code == 404

    # Resolve limitation
    resolved = client.patch(
        f"/users/me/limitations/{lim_id}",
        headers=headers_a,
        json={"is_active": False, "current_pain_level": 0},
    )
    assert resolved.status_code == 200
    assert resolved.json()["is_active"] is False
    assert resolved.json()["resolved_at"] is not None
    assert client.get("/users/me/limitations", headers=headers_a).json() == []
    assert len(client.get("/users/me/limitations?active_only=false", headers=headers_a).json()) == 1

    # Metrics CRUD + isolation
    metric_res = client.post(
        "/users/me/metrics",
        headers=headers_a,
        json={
            "metric_type": "best_5k_seconds",
            "value": "1530",
            "unit": "seconds",
            "notes": "Marca previa en Quito",
        },
    )
    assert metric_res.status_code == 201
    metric_id = metric_res.json()["id"]

    assert client.delete(f"/users/me/metrics/{metric_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/users/me/metrics/{uuid.uuid4()}", headers=headers_a).status_code == 404

    # Consolidated onboarding summary
    summary = client.get("/users/me/onboarding", headers=headers_a)
    assert summary.status_code == 200
    summary_data = summary.json()
    assert len(summary_data["equipment"]) == 2
    assert len(summary_data["limitations"]) == 1
    assert len(summary_data["metrics"]) == 1

    assert client.delete(f"/users/me/metrics/{metric_id}", headers=headers_a).status_code == 204
    assert client.delete(f"/users/me/limitations/{lim_id}", headers=headers_a).status_code == 204


def test_weight_snapshot_and_athlete_evolution_series(client: TestClient) -> None:
    _, headers = register_and_login(client, email="evol@example.com")

    # Peso inicial en onboarding genera punto automático en athlete_metrics
    res_p1 = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "weight_kg": "74.50",
            "strength_days_per_week": 3,
            "running_days_per_week": 3,
            "onboarding_step": 1,
        },
    )
    assert res_p1.status_code == 200

    # Actualización de peso posterior agrega segundo punto para trazar evolución
    res_p2 = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "weight_kg": "72.00",
            "accept_terms": True,
            "accept_ai_data": True,
            "onboarding_completed": True,
        },
    )
    assert res_p2.status_code == 200

    # Dos marcas de 5K con fechas distintas para validar baseline, latest y delta
    assert (
        client.post(
            "/users/me/metrics",
            headers=headers,
            json={
                "metric_type": "best_5k_seconds",
                "value": "1680",
                "unit": "seconds",
                "recorded_at": "2026-11-01T08:00:00Z",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/users/me/metrics",
            headers=headers,
            json={
                "metric_type": "best_5k_seconds",
                "value": "1590",
                "unit": "seconds",
                "recorded_at": "2026-11-20T08:00:00Z",
            },
        ).status_code
        == 201
    )

    evo_res = client.get("/users/me/evolution", headers=headers)
    assert evo_res.status_code == 200
    evo = evo_res.json()
    assert evo["weekly_total_sessions"] == 6

    series_by_type = {s["metric_type"]: s for s in evo["metric_series"]}
    assert series_by_type["weight_kg"]["count"] == 2
    assert float(series_by_type["weight_kg"]["baseline_value"]) == 74.5
    assert float(series_by_type["weight_kg"]["latest_value"]) == 72.0
    assert float(series_by_type["weight_kg"]["delta"]) == -2.5

    assert series_by_type["best_5k_seconds"]["count"] == 2
    assert float(series_by_type["best_5k_seconds"]["delta"]) == -90.0


def test_season_race_events_crud_and_isolation(client: TestClient) -> None:
    _, headers_a = register_and_login(client, email="racesa@example.com")
    _, headers_b = register_and_login(client, email="racesb@example.com")

    race_b = client.post(
        "/users/me/races",
        headers=headers_a,
        json={
            "event_name": "10K Nocturna",
            "distance": "10k",
            "priority": "B",
        },
    )
    assert race_b.status_code == 201

    race_a = client.post(
        "/users/me/races",
        headers=headers_a,
        json={
            "event_name": "Media Maratón",
            "distance": "21k",
            "event_date": (date.today() + timedelta(days=90)).isoformat(),
            "priority": "A",
        },
    )
    assert race_a.status_code == 201
    race_a_id = race_a.json()["id"]

    # Carrera A sincroniza el objetivo principal del perfil
    prof = client.get("/users/me/profile", headers=headers_a).json()
    assert prof["target_race_distance"] == "21k"

    # Usuario B no puede modificar ni eliminar la carrera de Usuario A
    assert client.delete(f"/users/me/races/{race_a_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/users/me/races/{race_a_id}",
            headers=headers_b,
            json={"priority": "C"},
        ).status_code
        == 404
    )

    races = client.get("/users/me/races", headers=headers_a).json()
    assert [r["priority"] for r in races] == ["A", "B"]

    # Crear una segunda carrera A degrada automáticamente la anterior a B
    second_a = client.post(
        "/users/me/races",
        headers=headers_a,
        json={"event_name": "Maratón", "distance": "42k", "priority": "A"},
    )
    assert second_a.status_code == 201
    races_after = client.get("/users/me/races", headers=headers_a).json()
    assert sum(1 for r in races_after if r["priority"] == "A") == 1
    assert any(r["id"] == race_a_id and r["priority"] == "B" for r in races_after)

    assert client.delete(f"/users/me/races/{race_a_id}", headers=headers_a).status_code == 204
    assert client.delete(f"/users/me/races/{second_a.json()['id']}", headers=headers_a).status_code == 204

    # Crear limitación inactiva (lesión pasada) en un único POST
    past_lim = client.post(
        "/users/me/limitations",
        headers=headers_a,
        json={
            "injury_tag_id": client.get("/catalogs/injuries", headers=headers_a).json()[0]["id"],
            "severity": "mild",
            "current_pain_level": 4,
            "triggers_notes": "Esguince de hace 1 año",
            "is_active": False,
        },
    )
    assert past_lim.status_code == 201
    assert past_lim.json()["is_active"] is False
    assert past_lim.json()["current_pain_level"] == 0
    assert past_lim.json()["resolved_at"] is not None
