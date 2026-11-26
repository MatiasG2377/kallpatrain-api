import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import create_admin_and_login, register_and_login


def test_me_requires_auth_and_updates_name(client: TestClient) -> None:
    unauth = client.get("/users/me")
    assert unauth.status_code == 401

    user_data, headers = register_and_login(client)
    me_res = client.get("/users/me", headers=headers)
    assert me_res.status_code == 200
    assert me_res.json()["id"] == user_data["id"]

    patch_res = client.patch(
        "/users/me",
        headers=headers,
        json={"full_name": "Ana Torres Gómez"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["full_name"] == "Ana Torres Gómez"


def test_admin_endpoints_and_status_toggle(
    client: TestClient,
    db_session: Session,
) -> None:
    user_data, user_headers = register_and_login(client)
    assert client.get("/users", headers=user_headers).status_code == 403

    admin, admin_headers = create_admin_and_login(client, db_session)
    list_res = client.get("/users", headers=admin_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 2

    # Admin cannot deactivate themselves
    self_deact = client.patch(
        f"/users/{admin.id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert self_deact.status_code == 400

    # Unknown UUID
    missing = client.patch(
        f"/users/{uuid.uuid4()}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert missing.status_code == 404

    # Deactivate target user blocks previously issued JWT immediately
    deact = client.patch(
        f"/users/{user_data['id']}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    blocked_me = client.get("/users/me", headers=user_headers)
    assert blocked_me.status_code == 403
