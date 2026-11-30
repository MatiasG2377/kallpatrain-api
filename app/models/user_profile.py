import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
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


class CoachingTone(str, enum.Enum):
    MOTIVATIONAL = "motivational"
    TECHNICAL = "technical"
    DIRECT = "direct"


class IntensityPreference(str, enum.Enum):
    CONSERVATIVE = "conservative"
    BALANCED = "balanced"
    CHALLENGING = "challenging"


class PreferredTrainingWindow(str, enum.Enum):
    MORNING = "morning"
    MIDDAY = "midday"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    FLEXIBLE = "flexible"


class OccupationActivityLevel(str, enum.Enum):
    SEDENTARY = "sedentary"
    MIXED_STANDING = "mixed_standing"
    PHYSICAL = "physical"


class NutritionFocus(str, enum.Enum):
    BALANCED = "balanced"
    MUSCLE_GAIN = "muscle_gain"
    FAT_LOSS = "fat_loss"
    PERFORMANCE = "performance"
    UNSPECIFIED = "unspecified"


class UserProfile(Base):
    """Perfil físico, seguridad médica, agenda real y estado de onboarding del atleta."""

    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    # Básicos
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    biological_sex: Mapped[BiologicalSex | None] = mapped_column(
        Enum(BiologicalSex, name="biological_sex", values_callable=_enum_values),
        nullable=True,
    )
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    # Motivación, meta y tono
    primary_goal: Mapped[TrainingGoal | None] = mapped_column(
        Enum(TrainingGoal, name="training_goal", values_callable=_enum_values),
        nullable=True,
    )
    training_why: Mapped[str | None] = mapped_column(Text, nullable=True)
    coaching_tone: Mapped[CoachingTone | None] = mapped_column(
        Enum(CoachingTone, name="coaching_tone", values_callable=_enum_values),
        nullable=True,
    )
    intensity_preference: Mapped[IntensityPreference] = mapped_column(
        Enum(IntensityPreference, name="intensity_preference", values_callable=_enum_values),
        default=IntensityPreference.BALANCED,
        nullable=False,
    )
    target_race_distance: Mapped[RaceDistance | None] = mapped_column(
        Enum(RaceDistance, name="race_distance", values_callable=_enum_values),
        nullable=True,
    )
    target_race_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Historial deportivo y agenda semanal real
    years_training: Mapped[int | None] = mapped_column(Integer, nullable=True)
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
    strength_weekdays: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    running_weekdays: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    weekday_focus_map: Mapped[dict[str, str]] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    weekly_custom_config: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        nullable=False,
    )
    session_duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_training_window: Mapped[PreferredTrainingWindow | None] = mapped_column(
        Enum(
            PreferredTrainingWindow,
            name="preferred_training_window",
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    training_location: Mapped[TrainingLocation | None] = mapped_column(
        Enum(TrainingLocation, name="training_location", values_callable=_enum_values),
        nullable=True,
    )

    # Recuperación, estilo de vida y nutrición básica
    avg_sleep_hours: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    sleep_quality: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occupation_activity_level: Mapped[OccupationActivityLevel | None] = mapped_column(
        Enum(
            OccupationActivityLevel,
            name="occupation_activity_level",
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    nutrition_focus: Mapped[NutritionFocus | None] = mapped_column(
        Enum(NutritionFocus, name="nutrition_focus", values_callable=_enum_values),
        nullable=True,
    )
    dietary_restrictions: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Entorno y unidades
    city_altitude_meters: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_units: Mapped[UnitSystem] = mapped_column(
        Enum(UnitSystem, name="unit_system", values_callable=_enum_values),
        default=UnitSystem.METRIC,
        nullable=False,
    )
    notes_for_ai: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Cribado médico preventivo (PAR-Q)
    parq_chest_pain: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parq_dizziness: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parq_heart_condition: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parq_bone_joint_issue: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    parq_medical_advice: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    medical_clearance_required: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    parq_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Consentimientos explícitos
    terms_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    ai_data_consent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Contexto opcional de ciclo menstrual (P3)
    menstrual_tracking_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )
    menstrual_cycle_length_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    menstrual_cycle_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Estado del asistente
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
