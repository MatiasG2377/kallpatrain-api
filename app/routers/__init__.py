"""Routers HTTP de FastAPI."""

from app.routers import auth, catalogs, onboarding, users

__all__ = ["auth", "catalogs", "onboarding", "users"]
