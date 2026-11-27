import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Enum, String, Text, func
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
    primary_muscles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    equipment_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    contraindicated_injury_ids: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    cues: Mapped[str | None] = mapped_column(Text, nullable=True)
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
