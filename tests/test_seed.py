from sqlalchemy.orm import Session

from app.db.seed import seed_dev_data
from app.models.equipment import Equipment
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
    assert len(equipment) == 12
    assert len(injuries) == 9

    login_res = client.post(
        "/auth/login",
        json={"email": "atleta@kallpatrain.com", "password": "Password123!"},
    )
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    evo_res = client.get("/users/me/evolution", headers=headers)
    assert evo_res.status_code == 200
    evo = evo_res.json()
    assert evo["profile"]["onboarding_completed"] is True
    assert evo["profile"]["terms_accepted_at"] is not None
    assert evo["profile"]["strength_weekdays"] == ["mon", "wed", "fri", "sat"]
    assert evo["weekly_total_sessions"] == 7
    assert len(evo["limitations"]) == 2
    assert len(evo["metric_series"]) == 5
    assert len(evo["race_events"]) == 2
