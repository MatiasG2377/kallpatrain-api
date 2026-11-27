import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserUpdate


class UserNotFoundError(Exception):
    pass


class SelfDeactivationError(Exception):
    pass


def get_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def update_own_profile(db: Session, user: User, data: UserUpdate) -> User:
    if "full_name" in data.model_fields_set:
        user.full_name = data.full_name.strip() if data.full_name else None
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def list_users(db: Session, offset: int = 0, limit: int = 20) -> list[User]:
    stmt = select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


def update_user_status(
    db: Session,
    target_user_id: uuid.UUID,
    is_active: bool,
    actor: User,
) -> User:
    if target_user_id == actor.id and not is_active:
        raise SelfDeactivationError("No puedes desactivar tu propia cuenta.")

    user = db.get(User, target_user_id)
    if user is None:
        raise UserNotFoundError("No encontramos el usuario solicitado.")

    user.is_active = is_active
    db.add(user)
    db.commit()
    db.refresh(user)
    return user