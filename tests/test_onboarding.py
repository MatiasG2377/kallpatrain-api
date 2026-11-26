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

    # Step 2: Hybrid goals & schedule (previous fields remain intact)
    step2 = client.patch(
        "/users/me/profile",
        headers=headers,
        json={
            "primary_goal": "hybrid_performance",
            "target_race_distance": "21k",
            "strength_experience": "intermediate",
            "running_experience": "beginner",
            "strength_days_per_week": 4,
            "running_days_per_week": 3,
            "session_duration_minutes": 60,
            "training_location": "home",
            "notes_for_ai": "Mantener búlgara y flexiones Tyson",
            "onboarding_step": 4,
            "onboarding_completed": True,
        },
    )
    assert step2.status_code == 200
    body = step2.json()
    assert body["city_altitude_meters"] == 2850
    assert body["target_race_distance"] == "21k"
    assert body["onboarding_completed"] is True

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
