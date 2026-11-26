import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.user_profile import (
    BiologicalSex,
    ExperienceLevel,
    RaceDistance,
    TrainingGoal,
    TrainingLocation,
    UnitSystem,
)
from app.schemas.catalog import EquipmentPublic
from app.schemas.limitation import UserLimitationPublic
from app.schemas.metric import AthleteMetricPublic


class UserProfileUpdate(BaseModel):
    """Actualización parcial del perfil híbrido y progreso de onboarding."""

    birth_date: date | None = None
    biological_sex: BiologicalSex | None = None
    height_cm: Decimal | None = Field(default=None, ge=Decimal("50"), le=Decimal("260"))
    weight_kg: Decimal | None = Field(default=None, ge=Decimal("20"), le=Decimal("350"))

    primary_goal: TrainingGoal | None = None
    target_race_distance: RaceDistance | None = None
    target_race_date: date | None = None

    strength_experience: ExperienceLevel | None = None
    running_experience: ExperienceLevel | None = None
    strength_days_per_week: int | None = Field(default=None, ge=0, le=7)
    running_days_per_week: int | None = Field(default=None, ge=0, le=7)
    session_duration_minutes: int | None = Field(default=None, ge=10, le=240)
    training_location: TrainingLocation | None = None

    city_altitude_meters: int | None = Field(default=None, ge=-500, le=6000)
    preferred_units: UnitSystem | None = None
    notes_for_ai: str | None = Field(default=None, max_length=2000)

    onboarding_step: int | None = Field(default=None, ge=0, le=20)
    onboarding_completed: bool | None = None

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: date | None) -> date | None:
        if value is not None and value >= date.today():
            raise ValueError("birth_date must be in the past")
        return value


class UserProfilePublic(BaseModel):
    """Representación pública del perfil de usuario."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    birth_date: date | None
    biological_sex: BiologicalSex | None
    height_cm: Decimal | None
    weight_kg: Decimal | None
    primary_goal: TrainingGoal | None
    target_race_distance: RaceDistance | None
    target_race_date: date | None
    strength_experience: ExperienceLevel | None
    running_experience: ExperienceLevel | None
    strength_days_per_week: int | None
    running_days_per_week: int | None
    session_duration_minutes: int | None
    training_location: TrainingLocation | None
    city_altitude_meters: int | None
    preferred_units: UnitSystem
    notes_for_ai: str | None
    onboarding_step: int
    onboarding_completed: bool
    created_at: datetime
    updated_at: datetime


class OnboardingSummary(BaseModel):
    """Vista consolidada del onboarding para el cliente móvil."""

    profile: UserProfilePublic
    equipment: list[EquipmentPublic]
    limitations: list[UserLimitationPublic]
    metrics: list[AthleteMetricPublic]
