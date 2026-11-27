from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.seed import seed_dev_data
from tests.conftest import create_admin_and_login, register_and_login


def test_admin_routes_require_admin_role(client: TestClient) -> None:
    _, user_headers = register_and_login(client, email="normal@example.com")

    assert client.get("/admin/overview", headers=user_headers).status_code == 403
    assert client.get("/admin/exercises", headers=user_headers).status_code == 403
    assert client.get("/admin/races", headers=user_headers).status_code == 403
    assert client.get("/admin/ai-agents", headers=user_headers).status_code == 403


def test_admin_exercises_races_and_ai_agents_crud(
    client: TestClient,
    db_session: Session,
) -> None:
    seed_dev_data(db_session)
    _, admin_headers = create_admin_and_login(
        client, db_session, email="backoffice-admin@kallpatrain.com"
    )

    # Overview stats reflect seeded entities
    overview = client.get("/admin/overview", headers=admin_headers)
    assert overview.status_code == 200
    assert overview.json()["active_exercises"] >= 12
    assert overview.json()["upcoming_races_count"] >= 4
    assert overview.json()["active_ai_agents_count"] >= 4

    # Create + update + delete Exercise with catalog references
    eq = client.get("/admin/catalogs/equipment", headers=admin_headers).json()
    inj = client.get("/admin/catalogs/injuries", headers=admin_headers).json()

    created_ex = client.post(
        "/admin/exercises",
        headers=admin_headers,
        json={
            "slug": "step-up-lateral",
            "name": "Step-up lateral en cajón",
            "category": "rehab",
            "movement_pattern": "unilateral",
            "difficulty": "beginner",
            "primary_muscles": ["glúteo medio", "cuádriceps"],
            "equipment_ids": [eq[0]["id"]],
            "contraindicated_injury_ids": [inj[0]["id"]],
            "cues": "Alineación estable de rodilla sobre segundo dedo.",
        },
    )
    assert created_ex.status_code == 201
    ex_id = created_ex.json()["id"]

    # Invalid equipment ID rejected cleanly
    bad_ex = client.post(
        "/admin/exercises",
        headers=admin_headers,
        json={
            "slug": "bad-ex",
            "name": "Bad",
            "category": "strength",
            "movement_pattern": "squat",
            "equipment_ids": [999999],
        },
    )
    assert bad_ex.status_code == 400

    # Create upcoming race
    created_race = client.post(
        "/admin/races",
        headers=admin_headers,
        json={
            "slug": "cusco-21k-2027",
            "name": "Media Maratón Cusco 21K",
            "city": "Cusco",
            "country": "Perú",
            "altitude_meters": 3399,
            "distance": "21k",
        },
    )
    assert created_race.status_code == 201
    race_id = created_race.json()["id"]
    assert len(client.get("/catalogs/races", headers=admin_headers).json()) >= 5

    # AI Agent create + prompt update bumps version + preview renders athlete context
    created_agent = client.post(
        "/admin/ai-agents",
        headers=admin_headers,
        json={
            "key": "pace_calibrator",
            "name": "Calibrador de Ritmos",
            "role_description": "Ajusta zonas aeróbicas por altitud.",
            "trigger_action": "manual",
            "system_prompt": "Usa tono {coaching_tone} para {athlete_name}.",
            "prompt_template": "Meta {primary_goal} con equipo {available_equipment}.",
            "allowed_tools": ["read_user_profile"],
        },
    )
    assert created_agent.status_code == 201
    agent_id = created_agent.json()["id"]
    assert created_agent.json()["version"] == 1

    updated_agent = client.patch(
        f"/admin/ai-agents/{agent_id}",
        headers=admin_headers,
        json={"prompt_template": "Meta {primary_goal}, alerta: {medical_clearance}."},
    )
    assert updated_agent.status_code == 200
    assert updated_agent.json()["version"] == 2

    preview = client.post(
        f"/admin/ai-agents/{agent_id}/preview",
        headers=admin_headers,
        json={},
    )
    assert preview.status_code == 200
    assert "hybrid_performance" in preview.json()["rendered_user_prompt"]

    # Cleanup CRUD
    assert client.delete(f"/admin/exercises/{ex_id}", headers=admin_headers).status_code == 204
    assert client.delete(f"/admin/races/{race_id}", headers=admin_headers).status_code == 204
    assert client.delete(f"/admin/ai-agents/{agent_id}", headers=admin_headers).status_code == 204
