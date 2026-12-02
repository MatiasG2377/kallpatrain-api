import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.readiness import ReadinessDecision
from app.models.user_profile import _enum_values


class PlanStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    NEEDS_CLEARANCE = "needs_clearance"


class SessionType(str, enum.Enum):
    STRENGTH = "strength"
    RUNNING = "running"
    REHAB = "rehab"
    RECOVERY = "recovery"
    HYBRID = "hybrid"
    REST = "rest"


class SessionStatus(str, enum.Enum):
    PLANNED = "planned"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    ADAPTED = "adapted"


class NextIntensityPreference(str, enum.Enum):
    REDUCE = "reduce"
    MAINTAIN = "maintain"
    INCREASE = "increase"


class SessionBlockType(str, enum.Enum):
    RAMP = "ramp"
    MAIN = "main"
    ACCESSORY = "accessory"
    REHAB = "rehab"
    CARDIO = "cardio"
    CORE = "core"


class TrainingPlan(Base):
    """Plan estructurado generado por IA al finalizar onboarding o en re-evaluación semanal."""

    __tablename__ = "training_plans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[PlanStatus] = mapped_column(
        Enum(PlanStatus, name="plan_status", values_callable=_enum_values),
        default=PlanStatus.ACTIVE,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    coach_summary: Mapped[str] = mapped_column(Text, nullable=False)
    safety_banner: Mapped[str | None] = mapped_column(Text, nullable=True)
    macro_phases: Mapped[list[dict]] = mapped_column(JSON, default=list, nullable=False)
    weekly_focus: Mapped[str] = mapped_column(Text, nullable=False)
    source_agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    source_agent_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    generation_mode: Mapped[str] = mapped_column(String(32), default="fallback", nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    sessions: Mapped[list["TrainingSession"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="TrainingSession.day_order",
    )


class TrainingSession(Base):
    """Sesión planificada dentro de la semana de entrenamiento."""

    __tablename__ = "training_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("training_plans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    week_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    weekday: Mapped[str] = mapped_column(String(8), nullable=False)
    day_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    session_type: Mapped[SessionType] = mapped_column(
        Enum(SessionType, name="session_type", values_callable=_enum_values),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    objective: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    target_rpe: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    status: Mapped[SessionStatus] = mapped_column(
        Enum(SessionStatus, name="session_status", values_callable=_enum_values),
        default=SessionStatus.PLANNED,
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    athlete_rpe: Mapped[int | None] = mapped_column(Integer, nullable=True)
    athlete_pain_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    athlete_next_intensity: Mapped[NextIntensityPreference | None] = mapped_column(
        Enum(
            NextIntensityPreference,
            name="next_intensity_preference",
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    athlete_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    muscle_progress_applied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    readiness_decision: Mapped[ReadinessDecision | None] = mapped_column(
        Enum(ReadinessDecision, name="readiness_decision", values_callable=_enum_values),
        nullable=True,
    )
    readiness_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    @property
    def readiness_blocked(self) -> bool:
        """True si la decisión vigente impide iniciar esta sesión tal cual."""
        if self.readiness_decision is None:
            return False
        if self.readiness_decision in (
            ReadinessDecision.HOLD_ALL,
            ReadinessDecision.SEEK_MEDICAL,
        ):
            return True
        return (
            self.readiness_decision == ReadinessDecision.HOLD_RUNNING
            and self.session_type in (SessionType.RUNNING, SessionType.HYBRID)
        )

    plan: Mapped[TrainingPlan] = relationship(back_populates="sessions")
    items: Mapped[list["TrainingSessionItem"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="TrainingSessionItem.order_index",
    )


class TrainingSessionItem(Base):
    """Ejercicio prescrito dentro de una sesión referenciando el catálogo maestro."""

    __tablename__ = "training_session_items"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("training_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    exercise_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("exercises.id", ondelete="SET NULL"),
        nullable=True,
    )
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    block_type: Mapped[SessionBlockType] = mapped_column(
        Enum(SessionBlockType, name="session_block_type", values_callable=_enum_values),
        default=SessionBlockType.MAIN,
        nullable=False,
    )
    sets: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    prescription: Mapped[str] = mapped_column(String(120), nullable=False)
    rest_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    coach_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    safety_guardrail: Mapped[str | None] = mapped_column(Text, nullable=True)

    session: Mapped[TrainingSession] = relationship(back_populates="items")
    exercise = relationship("Exercise")
    set_logs: Mapped[list["WorkoutSetLog"]] = relationship(
        back_populates="session_item",
        cascade="all, delete-orphan",
        order_by="WorkoutSetLog.set_number",
    )


class WorkoutSetLog(Base):
    """Registro real de carga/repeticiones/duración por serie completada."""

    __tablename__ = "workout_set_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("training_session_items.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    set_number: Mapped[int] = mapped_column(Integer, nullable=False)
    reps_completed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    session_item: Mapped[TrainingSessionItem] = relationship(back_populates="set_logs")
