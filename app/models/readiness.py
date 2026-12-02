"""Modelos de check-in diario y decisiones de readiness (veto de la IA)."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.user_profile import _enum_values


class ReadinessDecision(str, enum.Enum):
    """Decisión estructurada y auditable sobre la sesión de hoy."""

    GO = "go"
    GO_REDUCED = "go_reduced"
    HOLD_RUNNING = "hold_running"
    HOLD_ALL = "hold_all"
    SEEK_MEDICAL = "seek_medical"


# Orden de severidad: la IA solo puede subir, nunca bajar del piso determinista.
DECISION_SEVERITY: dict[ReadinessDecision, int] = {
    ReadinessDecision.GO: 0,
    ReadinessDecision.GO_REDUCED: 1,
    ReadinessDecision.HOLD_RUNNING: 2,
    ReadinessDecision.HOLD_ALL: 3,
    ReadinessDecision.SEEK_MEDICAL: 4,
}


class CheckinSource(str, enum.Enum):
    DAILY = "daily"
    PRE_SESSION = "pre_session"
    POST_SESSION = "post_session"


class AthleteCheckin(Base):
    """Check-in subjetivo del atleta: dolor ahora/24 h, sueño, fatiga y notas."""

    __tablename__ = "athlete_checkins"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("training_plans.id", ondelete="SET NULL"),
        nullable=True,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("training_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    injury_tag_id: Mapped[int | None] = mapped_column(
        ForeignKey("injury_tags.id", ondelete="SET NULL"),
        nullable=True,
    )
    source: Mapped[CheckinSource] = mapped_column(
        Enum(CheckinSource, name="checkin_source", values_callable=_enum_values),
        default=CheckinSource.DAILY,
        nullable=False,
    )
    pain_now: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pain_24h: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    fatigue: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
        nullable=False,
    )


class PlanDecision(Base):
    """Decisión de readiness con evidencia y trazabilidad del agente."""

    __tablename__ = "plan_decisions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("training_plans.id", ondelete="SET NULL"),
        nullable=True,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("training_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision: Mapped[ReadinessDecision] = mapped_column(
        Enum(ReadinessDecision, name="readiness_decision", values_callable=_enum_values),
        nullable=False,
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    agent_key: Mapped[str] = mapped_column(String(64), default="clinical_safety_gate", nullable=False)
    agent_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recheck_after_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plan_decisions.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
        nullable=False,
    )
