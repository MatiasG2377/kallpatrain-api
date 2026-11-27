from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.user import UserCreate


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InactiveAccountError(Exception):
    pass


def normalize_email(email: str) -> str:
    return email.strip().lower()


def register_user(db: Session, user_in: UserCreate) -> User:
    email = normalize_email(user_in.email)
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise EmailAlreadyRegisteredError("Ya existe una cuenta registrada con este correo.")

    full_name = user_in.full_name.strip() if user_in.full_name else None
    user = User(
        email=email,
        hashed_password=hash_password(user_in.password),
        full_name=full_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> tuple[User, str]:
    normalized = normalize_email(email)
    user = db.scalar(select(User).where(User.email == normalized))

    if user is None or user.hashed_password is None:
        verify_password(password, DUMMY_HASH)
        raise InvalidCredentialsError("Correo o contraseña incorrectos.")

    if not verify_password(password, user.hashed_password):
        raise InvalidCredentialsError("Correo o contraseña incorrectos.")

    if not user.is_active:
        raise InactiveAccountError("Tu cuenta está desactivada. Contacta con el administrador.")

    token = create_access_token(subject=str(user.id))
    return user, token