from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.user import User


def test_register_success(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={
            "email": "  Ana@Example.COM ",
            "password": "Password123!",
            "full_name": "  Ana Torres ",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "ana@example.com"
    assert data["full_name"] == "Ana Torres"
    assert data["role"] == "user"
    assert data["is_active"] is True
    assert "hashed_password" not in data


def test_register_duplicate_case_insensitive_returns_409(client: TestClient) -> None:
    first = client.post(
        "/auth/register",
        json={"email": "ana@example.com", "password": "Password123!"},
    )
    assert first.status_code == 201

    second = client.post(
        "/auth/register",
        json={"email": "ANA@example.com", "password": "Password123!"},
    )
    assert second.status_code == 409


def test_login_success_and_wrong_password(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"email": "luis@example.com", "password": "Password123!"},
    )

    ok = client.post(
        "/auth/login",
        json={"email": "LUIS@example.com", "password": "Password123!"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]

    bad = client.post(
        "/auth/login",
        json={"email": "luis@example.com", "password": "WrongPassword1!"},
    )
    assert bad.status_code == 401


def test_login_oauth_user_without_local_password_returns_401(
    client: TestClient,
    db_session: Session,
) -> None:
    oauth_user = User(email="oauth@example.com", hashed_password=None, full_name="OAuth User")
    db_session.add(oauth_user)
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={"email": "oauth@example.com", "password": "AnyPassword123!"},
    )
    assert response.status_code == 401


def test_login_inactive_user_returns_403(
    client: TestClient,
    db_session: Session,
) -> None:
    client.post(
        "/auth/register",
        json={"email": "inactive@example.com", "password": "Password123!"},
    )
    user = db_session.query(User).filter(User.email == "inactive@example.com").one()
    user.is_active = False
    db_session.commit()

    response = client.post(
        "/auth/login",
        json={"email": "inactive@example.com", "password": "Password123!"},
    )
    assert response.status_code == 403
