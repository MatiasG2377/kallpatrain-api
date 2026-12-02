"""Schemas de check-in diario y decisiones de readiness."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.readiness import CheckinSource, ReadinessDecision
from app.schemas.training_plan import GeneratedSessionPayload


class AthleteCheckinCreate(BaseModel):
    """Check-in subjetivo previo o posterior a la sesión."""

    pain_now: int = Field(ge=0, le=10)
    pain_24h: int | None = Field(default=None, ge=0, le=10)
    injury_tag_id: int | None = None
    sleep_hours: float | None = Field(default=None, ge=0, le=16)
    fatigue: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=1000)
    session_id: uuid.UUID | None = None
    source: CheckinSource = CheckinSource.DAILY


class AthleteCheckinPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    plan_id: uuid.UUID | None
    session_id: uuid.UUID | None
    injury_tag_id: int | None
    source: CheckinSource
    pain_now: int
    pain_24h: int | None
    sleep_hours: float | None
    fatigue: int | None
    note: str | None
    recorded_at: datetime


class PlanDecisionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    plan_id: uuid.UUID | None
    session_id: uuid.UUID | None
    decision: ReadinessDecision
    reason: str
    evidence: dict
    agent_key: str
    agent_version: int
    valid_until: datetime | None
    recheck_after_hours: int | None
    is_active: bool
    created_at: datetime


class CheckinResultPublic(BaseModel):
    """Resultado de un check-in: decisión y sesiones afectadas."""

    checkin: AthleteCheckinPublic
    decision: PlanDecisionPublic | None
    affected_session_ids: list[uuid.UUID] = Field(default_factory=list)
    blocked_session_ids: list[uuid.UUID] = Field(default_factory=list)


class SessionReadinessRequest(BaseModel):
    """Check-in opcional en el gate previo a una sesión concreta."""

    pain_now: int | None = Field(default=None, ge=0, le=10)
    pain_24h: int | None = Field(default=None, ge=0, le=10)
    injury_tag_id: int | None = None
    sleep_hours: float | None = Field(default=None, ge=0, le=16)
    fatigue: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=1000)


class SessionReadinessResultPublic(BaseModel):
    session_id: uuid.UUID
    decision: ReadinessDecision
    reason: str
    recheck_after_hours: int | None
    blocked: bool
    alternative_session: GeneratedSessionPayload | None = None


class ReadinessTodayPublic(BaseModel):
    """Vista de Hoy: último check-in, decisión vigente y próxima sesión."""

    checkin: AthleteCheckinPublic | None
    decision: PlanDecisionPublic | None
    next_session_id: uuid.UUID | None
    next_session_title: str | None
    next_session_weekday: str | None
