from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import seed_dev_data
from app.models.ai_execution_log import AiExecutionLog
from app.models.exercise import Exercise
from tests.test_training_plans import _complete_onboarding, register_and_login


def test_auth_refresh_and_safe_item_substitution(
    client, db_session: Session, monkeypatch
) -> None:
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="swap@kallpatrain.com")
    _complete_onboarding(
        client,
        headers,
        equipment_slugs=["bodyweight", "dumbbells", "jump_rope"],
        limitation_pain=0,
        injury_slug="knee_anterior",
    )

    refresh_res = client.post("/auth/refresh", headers=headers)
    assert refresh_res.status_code == 200, refresh_res.text
    fresh_headers = {"Authorization": f"Bearer {refresh_res.json()['access_token']}"}

    plan = client.post("/users/me/plan/generate", headers=fresh_headers).json()
    mon = next(s for s in plan["sessions"] if s["weekday"] == "mon")
    target_item = mon["items"][0]

    alt_res = client.get(
        f"/users/me/plan/items/{target_item['id']}/alternatives",
        headers=fresh_headers,
    )
    assert alt_res.status_code == 200, alt_res.text
    alternatives = alt_res.json()
    assert len(alternatives) >= 1
    assert all(ex["id"] != target_item["exercise"]["id"] for ex in alternatives)

    # Sustituir por una alternativa segura funciona
    safe_choice = alternatives[0]
    sub_res = client.post(
        f"/users/me/plan/items/{target_item['id']}/substitute",
        headers=fresh_headers,
        json={"exercise_id": safe_choice["id"]},
    )
    assert sub_res.status_code == 200, sub_res.text
    assert sub_res.json()["exercise"]["id"] == safe_choice["id"]

    # Intentar sustituir por jump-rope-double-unders (alto impacto contraindicado) -> 422
    unsafe_ex = (
        db_session.query(Exercise)
        .filter(Exercise.slug == "jump-rope-double-unders")
        .one()
    )
    bad_sub = client.post(
        f"/users/me/plan/items/{target_item['id']}/substitute",
        headers=fresh_headers,
        json={"exercise_id": str(unsafe_ex.id)},
    )
    assert bad_sub.status_code == 422


def test_coach_chat_and_weekly_review(
    client, db_session: Session, monkeypatch
) -> None:
    seed_dev_data(db_session)
    monkeypatch.setattr(get_settings(), "gemini_api_key", None)

    _, headers = register_and_login(client, email="coach@kallpatrain.com")
    _complete_onboarding(client, headers, equipment_slugs=["bodyweight", "dumbbells"])
    client.post("/users/me/plan/generate", headers=headers)

    chat_res = client.post(
        "/users/me/coach/chat",
        headers=headers,
        json={"message": "¿Puedo cambiar un ejercicio si me molesta la rodilla?"},
    )
    assert chat_res.status_code == 200, chat_res.text
    chat_body = chat_res.json()
    assert chat_body["agent_key"] == "coach_chat"
    assert chat_body["reply"]

    review_res = client.get("/users/me/coach/weekly-review", headers=headers)
    assert review_res.status_code == 200, review_res.text
    review_body = review_res.json()
    assert review_body["agent_key"] == "weekly_reviewer"
    assert review_body["summary"]
    assert len(review_body["highlights"]) >= 1

    logs = db_session.query(AiExecutionLog).all()
    logged_keys = {log.agent_key for log in logs}
    assert {"coach_chat", "weekly_reviewer"}.issubset(logged_keys)
