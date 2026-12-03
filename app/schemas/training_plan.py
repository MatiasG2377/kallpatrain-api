import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.exercise import ExerciseTrackingType
from app.models.readiness import ReadinessDecision
from app.models.training_plan import (
    NextIntensityPreference,
    PlanStatus,
    SessionBlockType,
    SessionStatus,
    SessionType,
)

WeekdayCode = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class MacroPhaseSchema(BaseModel):
    """Bloque macro de progresión del plan inicial."""

    phase_number: int = Field(ge=1, le=12)
    name: str = Field(min_length=2, max_length=100)
    weeks: str = Field(min_length=2, max_length=40)
    focus: str = Field(min_length=4, max_length=300)


class GeneratedSessionItemPayload(BaseModel):
    """Prescripción estructurada de un ejercicio generada por IA o fallback."""

    exercise_slug: str = Field(min_length=2, max_length=80)
    block_type: SessionBlockType = SessionBlockType.MAIN
    sets: int = Field(default=3, ge=1, le=10)
    prescription: str = Field(min_length=1, max_length=120)
    rest_seconds: int = Field(default=60, ge=0, le=600)
    coach_note: str | None = Field(default=None, max_length=400)
    safety_guardrail: str | None = Field(default=None, max_length=400)


class GeneratedSessionPayload(BaseModel):
    """Sesión diaria estructurada generada por IA o fallback."""

    weekday: WeekdayCode
    session_type: SessionType
    title: str = Field(min_length=2, max_length=140)
    objective: str = Field(min_length=4, max_length=500)
    estimated_minutes: int = Field(default=45, ge=10, le=180)
    target_rpe: int = Field(default=6, ge=1, le=10)
    items: list[GeneratedSessionItemPayload] = Field(default_factory=list)


class GeneratedPlanPayload(BaseModel):
    """Esquema JSON estricto esperado desde Gemini y validado antes de persistir."""

    title: str = Field(min_length=3, max_length=160)
    coach_summary: str = Field(min_length=10, max_length=2000)
    safety_banner: str | None = Field(default=None, max_length=600)
    macro_phases: list[MacroPhaseSchema] = Field(default_factory=list)
    weekly_focus: str = Field(min_length=4, max_length=600)
    sessions: list[GeneratedSessionPayload] = Field(min_length=1, max_length=14)


class PlanExerciseRef(BaseModel):
    """Resumen del ejercicio maestro incluyendo músculos trabajados y clip animado."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    description: str | None = None
    family_slug: str | None
    variant_label: str | None
    progression_level: int
    tracking_type: ExerciseTrackingType
    is_unilateral: bool
    muscle_group: str | None = None
    body_region: str | None = None
    library_categories: list[str] = Field(default_factory=list)
    primary_muscles: list[str] = Field(default_factory=list)
    secondary_muscles: list[str] = Field(default_factory=list)
    emphasis_region: str | None = None
    impact_level: str = "low"
    rehabilitation: bool = False
    rehabilitation_phase: int | None = None
    home_friendly: bool = True
    is_technical_variant: bool = False
    media_path: str | None
    cues: str | None
    common_mistakes: str | None = None
    symptom_response: str | None = None
    safety_notes: str | None


class BodyMuscleZonePublic(BaseModel):
    """Estado de progreso gamificado para una zona corporal del atleta."""

    zone_key: str
    label: str
    score_pct: float
    sessions_count: int
    total_effective_sets: int
    days_since_trained: int | None
    trend: str  # growing | active | decaying | untrained
    last_trained_at: datetime | None


class BodyProgressSummaryPublic(BaseModel):
    """Resumen corporal gamificado para mapa anatómico post-sesión y Home."""

    overall_score_pct: float
    level_number: int
    level_label: str
    total_completed_sessions: int
    decay_grace_days: int
    zones: list[BodyMuscleZonePublic]


class WorkoutSetLogCreate(BaseModel):
    """Registro por serie enviada al completar una sesión."""

    session_item_id: uuid.UUID
    set_number: int = Field(ge=1, le=30)
    reps_completed: int | None = Field(default=None, ge=0, le=500)
    weight_kg: float | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = Field(default=None, ge=0, le=7200)
    notes: str | None = Field(default=None, max_length=200)


class WorkoutSetLogPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_item_id: uuid.UUID
    set_number: int
    reps_completed: int | None
    weight_kg: float | None
    duration_seconds: int | None
    notes: str | None
    created_at: datetime


class TrainingSessionItemPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exercise_id: uuid.UUID | None
    order_index: int
    block_type: SessionBlockType
    sets: int
    prescription: str
    rest_seconds: int
    coach_note: str | None
    safety_guardrail: str | None
    exercise: PlanExerciseRef | None
    set_logs: list[WorkoutSetLogPublic] = []


class TrainingSessionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plan_id: uuid.UUID
    week_number: int
    weekday: str
    day_order: int
    session_type: SessionType
    title: str
    objective: str
    estimated_minutes: int
    target_rpe: int
    status: SessionStatus
    completed_at: datetime | None
    athlete_rpe: int | None
    athlete_pain_level: int | None
    athlete_next_intensity: NextIntensityPreference | None
    athlete_notes: str | None
    readiness_decision: ReadinessDecision | None = None
    readiness_reason: str | None = None
    readiness_blocked: bool = False
    items: list[TrainingSessionItemPublic]


class TrainingPlanPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    version: int
    status: PlanStatus
    title: str
    coach_summary: str
    safety_banner: str | None
    macro_phases: list[MacroPhaseSchema]
    weekly_focus: str
    source_agent_key: str
    source_agent_version: int
    generation_mode: str
    is_current: bool
    created_at: datetime
    sessions: list[TrainingSessionPublic]


class SessionFeedbackCreate(BaseModel):
    """Check-in del atleta tras completar u omitir una sesión del plan."""

    status: SessionStatus = SessionStatus.COMPLETED
    athlete_rpe: int | None = Field(default=None, ge=1, le=10)
    athlete_pain_level: int | None = Field(default=None, ge=0, le=10)
    athlete_next_intensity: NextIntensityPreference | None = None
    athlete_notes: str | None = Field(default=None, max_length=1000)
    set_logs: list[WorkoutSetLogCreate] = Field(default_factory=list, max_length=100)

    @field_validator("status")
    @classmethod
    def validate_feedback_status(cls, value: SessionStatus) -> SessionStatus:
        if value not in (SessionStatus.COMPLETED, SessionStatus.SKIPPED, SessionStatus.ADAPTED):
            raise ValueError("El estado del check-in debe ser completed, skipped o adapted.")
        return value


class GeneratePlanRequest(BaseModel):
    """Opciones explícitas al solicitar generación de plan inicial."""

    force_regenerate: bool = True


class SubstituteExerciseRequest(BaseModel):
    """Solicitud para sustituir un ejercicio de una sesión por otra alternativa segura."""

    exercise_id: uuid.UUID
