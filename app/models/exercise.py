import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.user_profile import ExperienceLevel, _enum_values


class ExerciseCategory(str, enum.Enum):
    STRENGTH = "strength"
    RUNNING = "running"
    RAMP = "ramp"
    REHAB = "rehab"
    CORE = "core"


class MovementPattern(str, enum.Enum):
    SQUAT = "squat"
    HINGE = "hinge"
    PUSH = "push"
    PULL = "pull"
    UNILATERAL = "unilateral"
    LOCOMOTION = "locomotion"
    MOBILITY = "mobility"
    CORE = "core"
    CARRY = "carry"


class ExerciseTrackingType(str, enum.Enum):
    REPS = "reps"
    TIME_SECONDS = "time_seconds"
    DISTANCE_METERS = "distance_meters"
    REPS_AND_LOAD = "reps_and_load"


class Exercise(Base):
    """Catálogo maestro de ejercicios gestionado desde backoffice y usado por IA."""

    __tablename__ = "exercises"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[ExerciseCategory] = mapped_column(
        Enum(ExerciseCategory, name="exercise_category", values_callable=_enum_values),
        nullable=False,
    )
    movement_pattern: Mapped[MovementPattern] = mapped_column(
        Enum(MovementPattern, name="movement_pattern", values_callable=_enum_values),
        nullable=False,
    )
    difficulty: Mapped[ExperienceLevel] = mapped_column(
        Enum(ExperienceLevel, name="experience_level", values_callable=_enum_values),
        default=ExperienceLevel.BEGINNER,
        nullable=False,
    )
    family_slug: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    variant_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    progression_level: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    regression_exercise_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("exercises.id", ondelete="SET NULL"),
        nullable=True,
    )
    progression_exercise_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("exercises.id", ondelete="SET NULL"),
        nullable=True,
    )
    tracking_type: Mapped[ExerciseTrackingType] = mapped_column(
        Enum(
            ExerciseTrackingType,
            name="exercise_tracking_type",
            values_callable=_enum_values,
        ),
        default=ExerciseTrackingType.REPS,
        nullable=False,
    )
    is_unilateral: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pain_threshold_max: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    muscle_group: Mapped[str | None] = mapped_column(String(48), index=True, nullable=True)
    body_region: Mapped[str | None] = mapped_column(String(48), index=True, nullable=True)
    subgroups: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    library_categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    primary_muscles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    secondary_muscles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    emphasis_region: Mapped[str | None] = mapped_column(String(80), nullable=True)
    difficulty_score: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    impact_level: Mapped[str] = mapped_column(String(16), default="low", nullable=False)
    rehabilitation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rehabilitation_phase: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rehabilitation_goals: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    injury_conditions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    home_friendly: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_anchor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_bench: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_supervision: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_technical_variant: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sport_tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    ramp_phase: Mapped[str | None] = mapped_column(String(8), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    equipment_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    contraindicated_injury_ids: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    cues: Mapped[str | None] = mapped_column(Text, nullable=True)
    common_mistakes: Mapped[str | None] = mapped_column(Text, nullable=True)
    symptom_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    safety_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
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


class WarmupTemplate(Base):
    """Plantilla estructurada RAMP lista para usar antes de correr, fuerza o deportes."""

    __tablename__ = "warmup_templates"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    target_activity: Mapped[str] = mapped_column(String(48), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    blocks: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    safety_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
