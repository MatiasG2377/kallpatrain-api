from fastapi.testclient import TestClient

from app import main as main_module

client = TestClient(main_module.app)


def test_read_root() -> None:
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "kallpaTrain API"


def test_health_check_connected(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "check_db_connection", lambda: True)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_check_disconnected(monkeypatch) -> None:
    monkeypatch.setattr(main_module, "check_db_connection", lambda: False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "database": "disconnected"}
