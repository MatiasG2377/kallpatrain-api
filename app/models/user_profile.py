import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.user import User


def _enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    return [member.value for member in enum_cls]


class BiologicalSex(str, enum.Enum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class TrainingGoal(str, enum.Enum):
    HYBRID_PERFORMANCE = "hybrid_performance"
    RACE_PREP = "race_prep"
    REHAB_RETURN = "rehab_return"
    MUSCLE_GAIN = "muscle_gain"
    FAT_LOSS = "fat_loss"
    GENERAL_FITNESS = "general_fitness"


class RaceDistance(str, enum.Enum):
    NONE = "none"
    FIVE_K = "5k"
    TEN_K = "10k"
    HALF_MARATHON = "21k"
    MARATHON = "42k"
    HYROX = "hyrox"
    OTHER = "other"


class ExperienceLevel(str, enum.Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class TrainingLocation(str, enum.Enum):
    HOME = "home"
    GYM = "gym"
    OUTDOORS = "outdoors"
    MIXED = "mixed"


class UnitSystem(str, enum.Enum):
    METRIC = "metric"
    IMPERIAL = "imperial"


class UserProfile(Base):
    """Perfil físico, objetivos híbridos y estado de onboarding del usuario."""

    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    biological_sex: Mapped[BiologicalSex | None] = mapped_column(
        Enum(BiologicalSex, name="biological_sex", values_callable=_enum_values),
        nullable=True,
    )
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    primary_goal: Mapped[TrainingGoal | None] = mapped_column(
        Enum(TrainingGoal, name="training_goal", values_callable=_enum_values),
        nullable=True,
    )
    target_race_distance: Mapped[RaceDistance | None] = mapped_column(
        Enum(RaceDistance, name="race_distance", values_callable=_enum_values),
        nullable=True,
    )
    target_race_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    strength_experience: Mapped[ExperienceLevel | None] = mapped_column(
        Enum(ExperienceLevel, name="experience_level", values_callable=_enum_values),
        nullable=True,
    )
    running_experience: Mapped[ExperienceLevel | None] = mapped_column(
        Enum(ExperienceLevel, name="experience_level", values_callable=_enum_values),
        nullable=True,
    )
    strength_days_per_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    running_days_per_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    session_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    training_location: Mapped[TrainingLocation | None] = mapped_column(
        Enum(TrainingLocation, name="training_location", values_callable=_enum_values),
        nullable=True,
    )

    city_altitude_meters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_units: Mapped[UnitSystem] = mapped_column(
        Enum(UnitSystem, name="unit_system", values_callable=_enum_values),
        default=UnitSystem.METRIC,
        nullable=False,
    )
    notes_for_ai: Mapped[str | None] = mapped_column(Text, nullable=True)

    onboarding_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="profile")
