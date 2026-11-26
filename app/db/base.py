"""Registro central de modelos ORM para SQLAlchemy y Alembic."""

import app.models  # noqa: F401
from app.db.session import Base

__all__ = ["Base"]
