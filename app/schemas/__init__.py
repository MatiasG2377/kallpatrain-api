"""Esquemas Pydantic de entrada y salida."""

from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.catalog import EquipmentPublic, InjuryTagPublic
from app.schemas.limitation import (
    EquipmentSelectionUpdate,
    UserLimitationCreate,
    UserLimitationPublic,
    UserLimitationUpdate,
)
from app.schemas.metric import AthleteMetricCreate, AthleteMetricPublic
from app.schemas.profile import OnboardingSummary, UserProfilePublic, UserProfileUpdate
from app.schemas.user import UserCreate, UserPublic, UserStatusUpdate, UserUpdate

__all__ = [
    "AthleteMetricCreate",
    "AthleteMetricPublic",
    "EquipmentPublic",
    "EquipmentSelectionUpdate",
    "InjuryTagPublic",
    "LoginRequest",
    "OnboardingSummary",
    "TokenResponse",
    "UserCreate",
    "UserLimitationCreate",
    "UserLimitationPublic",
    "UserLimitationUpdate",
    "UserProfilePublic",
    "UserProfileUpdate",
    "UserPublic",
    "UserStatusUpdate",
    "UserUpdate",
]
