"""Registro central de modelos ORM para SQLAlchemy y Alembic."""

from app.db.session import Base
from app.models.user import User
__all__ = ["Base"]
