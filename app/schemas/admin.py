import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.ai_agent import AgentTriggerAction
from app.models.equipment import EquipmentCategory
from app.models.exercise import ExerciseCategory, ExerciseTrackingType, MovementPattern
from app.models.user import UserRole
from app.models.user_profile import ExperienceLevel, RaceDistance
from app.schemas.profile import UserProfilePublic
from app.schemas.user import UserPublic


# --- Catálogos base ---
class EquipmentCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=100)
    category: EquipmentCategory
    is_active: bool = True


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    category: EquipmentCategory | None = None
    is_active: bool | None = None


class InjuryTagCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=100)
    body_region: str = Field(min_length=2, max_length=60)
    is_active: bool = True


class InjuryTagUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    body_region: str | None = Field(default=None, min_length=2, max_length=60)
    is_active: bool | None = None


def _normalize_media_path(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if ".." in cleaned or not cleaned.startswith("/media/"):
        raise ValueError("La ruta del clip debe comenzar con /media/.")
    return cleaned


# --- Ejercicios ---
class ExerciseMediaUploadResponse(BaseModel):
    media_path: str


class ExerciseCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category: ExerciseCategory
    movement_pattern: MovementPattern
    difficulty: ExperienceLevel = ExperienceLevel.BEGINNER
    family_slug: str | None = Field(default=None, max_length=80)
    variant_label: str | None = Field(default=None, max_length=80)
    progression_level: int = Field(default=1, ge=1, le=10)
    regression_exercise_id: uuid.UUID | None = None
    progression_exercise_id: uuid.UUID | None = None
    tracking_type: ExerciseTrackingType = ExerciseTrackingType.REPS
    is_unilateral: bool = False
    pain_threshold_max: int = Field(default=2, ge=0, le=10)
    muscle_group: str | None = Field(default=None, max_length=48)
    body_region: str | None = Field(default=None, max_length=48)
    subgroups: list[str] = Field(default_factory=list)
    library_categories: list[str] = Field(default_factory=list)
    primary_muscles: list[str] = Field(default_factory=list)
    secondary_muscles: list[str] = Field(default_factory=list)
    emphasis_region: str | None = Field(default=None, max_length=80)
    difficulty_score: int = Field(default=4, ge=1, le=10)
    impact_level: str = Field(default="low", max_length=16)
    rehabilitation: bool = False
    rehabilitation_phase: int | None = Field(default=None, ge=1, le=5)
    rehabilitation_goals: list[str] = Field(default_factory=list)
    injury_conditions: list[str] = Field(default_factory=list)
    home_friendly: bool = True
    requires_anchor: bool = False
    requires_bench: bool = False
    requires_supervision: bool = False
    is_technical_variant: bool = False
    sport_tags: list[str] = Field(default_factory=list)
    ramp_phase: str | None = Field(default=None, max_length=8)
    tags: list[str] = Field(default_factory=list)
    equipment_ids: list[int] = Field(default_factory=list)
    contraindicated_injury_ids: list[int] = Field(default_factory=list)
    cues: str | None = Field(default=None, max_length=2000)
    common_mistakes: str | None = Field(default=None, max_length=2000)
    symptom_response: str | None = Field(default=None, max_length=2000)
    safety_notes: str | None = Field(default=None, max_length=2000)
    media_path: str | None = Field(default=None, max_length=255)
    video_url: str | None = Field(default=None, max_length=255)
    is_active: bool = True

    @field_validator("media_path")
    @classmethod
    def validate_media_path(cls, value: str | None) -> str | None:
        return _normalize_media_path(value)


class ExerciseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category: ExerciseCategory | None = None
    movement_pattern: MovementPattern | None = None
    difficulty: ExperienceLevel | None = None
    family_slug: str | None = Field(default=None, max_length=80)
    variant_label: str | None = Field(default=None, max_length=80)
    progression_level: int | None = Field(default=None, ge=1, le=10)
    regression_exercise_id: uuid.UUID | None = None
    progression_exercise_id: uuid.UUID | None = None
    tracking_type: ExerciseTrackingType | None = None
    is_unilateral: bool | None = None
    pain_threshold_max: int | None = Field(default=None, ge=0, le=10)
    muscle_group: str | None = Field(default=None, max_length=48)
    body_region: str | None = Field(default=None, max_length=48)
    subgroups: list[str] | None = None
    library_categories: list[str] | None = None
    primary_muscles: list[str] | None = None
    secondary_muscles: list[str] | None = None
    emphasis_region: str | None = Field(default=None, max_length=80)
    difficulty_score: int | None = Field(default=None, ge=1, le=10)
    impact_level: str | None = Field(default=None, max_length=16)
    rehabilitation: bool | None = None
    rehabilitation_phase: int | None = Field(default=None, ge=1, le=5)
    rehabilitation_goals: list[str] | None = None
    injury_conditions: list[str] | None = None
    home_friendly: bool | None = None
    requires_anchor: bool | None = None
    requires_bench: bool | None = None
    requires_supervision: bool | None = None
    is_technical_variant: bool | None = None
    sport_tags: list[str] | None = None
    ramp_phase: str | None = Field(default=None, max_length=8)
    tags: list[str] | None = None
    equipment_ids: list[int] | None = None
    contraindicated_injury_ids: list[int] | None = None
    cues: str | None = Field(default=None, max_length=2000)
    common_mistakes: str | None = Field(default=None, max_length=2000)
    symptom_response: str | None = Field(default=None, max_length=2000)
    safety_notes: str | None = Field(default=None, max_length=2000)
    media_path: str | None = Field(default=None, max_length=255)
    video_url: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None

    @field_validator("media_path")
    @classmethod
    def validate_media_path(cls, value: str | None) -> str | None:
        return _normalize_media_path(value)


class ExercisePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    description: str | None
    category: ExerciseCategory
    movement_pattern: MovementPattern
    difficulty: ExperienceLevel
    family_slug: str | None
    variant_label: str | None
    progression_level: int
    regression_exercise_id: uuid.UUID | None
    progression_exercise_id: uuid.UUID | None
    tracking_type: ExerciseTrackingType
    is_unilateral: bool
    pain_threshold_max: int
    muscle_group: str | None
    body_region: str | None
    subgroups: list[str]
    library_categories: list[str]
    primary_muscles: list[str]
    secondary_muscles: list[str]
    emphasis_region: str | None
    difficulty_score: int
    impact_level: str
    rehabilitation: bool
    rehabilitation_phase: int | None
    rehabilitation_goals: list[str]
    injury_conditions: list[str]
    home_friendly: bool
    requires_anchor: bool
    requires_bench: bool
    requires_supervision: bool
    is_technical_variant: bool
    sport_tags: list[str]
    ramp_phase: str | None
    tags: list[str]
    equipment_ids: list[int]
    contraindicated_injury_ids: list[int]
    cues: str | None
    common_mistakes: str | None
    symptom_response: str | None
    safety_notes: str | None
    media_path: str | None
    video_url: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WarmupTemplatePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    target_activity: str
    duration_minutes: int
    description: str | None
    blocks: list[dict[str, Any]]
    safety_notes: str | None
    is_active: bool


# --- Carreras próximas ---
class UpcomingRaceCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=140)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=80)
    altitude_meters: int | None = Field(default=None, ge=-500, le=6000)
    distance: RaceDistance
    race_date: date | None = None
    registration_url: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool = True


class UpcomingRaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=140)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=80)
    altitude_meters: int | None = Field(default=None, ge=-500, le=6000)
    distance: RaceDistance | None = None
    race_date: date | None = None
    registration_url: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class UpcomingRacePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    city: str | None
    country: str | None
    altitude_meters: int | None
    distance: RaceDistance
    race_date: date | None
    registration_url: str | None
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Agentes de IA ---
class AiAgentCreate(BaseModel):
    key: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    role_description: str = Field(min_length=4, max_length=255)
    trigger_action: AgentTriggerAction
    model_name: str = Field(default="gemini-2.5-flash", min_length=2, max_length=80)
    temperature: Decimal = Field(default=Decimal("0.30"), ge=Decimal("0"), le=Decimal("2"))
    max_tokens: int = Field(default=2048, ge=128, le=32000)
    system_prompt: str = Field(min_length=10, max_length=12000)
    prompt_template: str = Field(min_length=5, max_length=12000)
    allowed_tools: list[str] = Field(default_factory=list)
    is_active: bool = True


class AiAgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    role_description: str | None = Field(default=None, min_length=4, max_length=255)
    trigger_action: AgentTriggerAction | None = None
    model_name: str | None = Field(default=None, min_length=2, max_length=80)
    temperature: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("2"))
    max_tokens: int | None = Field(default=None, ge=128, le=32000)
    system_prompt: str | None = Field(default=None, min_length=10, max_length=12000)
    prompt_template: str | None = Field(default=None, min_length=5, max_length=12000)
    allowed_tools: list[str] | None = None
    is_active: bool | None = None


class AiAgentPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    key: str
    name: str
    role_description: str
    trigger_action: AgentTriggerAction
    model_name: str
    temperature: Decimal
    max_tokens: int
    system_prompt: str
    prompt_template: str
    allowed_tools: list[str]
    version: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class AiAgentPreviewRequest(BaseModel):
    user_id: uuid.UUID | None = None


class AiAgentPreviewResponse(BaseModel):
    agent_key: str
    version: int
    rendered_system_prompt: str
    rendered_user_prompt: str
    context_variables: dict[str, str]


class AiExecutionLogPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    user_email: str | None = None
    agent_id: uuid.UUID | None
    agent_key: str
    agent_version: int
    trigger_action: str
    model_name: str
    provider: str
    status: str
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    prompt_snapshot: dict[str, Any]
    output_snapshot: dict[str, Any] | None
    error_message: str | None
    created_at: datetime


# --- Gestión de usuarios y métricas de backoffice ---
class AdminUserRoleUpdate(BaseModel):
    role: UserRole


class AdminUserListItem(UserPublic):
    onboarding_completed: bool = False
    onboarding_step: int = 0
    medical_clearance_required: bool = False
    primary_goal: str | None = None


class AdminUserDetail(BaseModel):
    user: UserPublic
    profile: UserProfilePublic | None
    equipment_names: list[str]
    active_limitations_count: int
    metrics_count: int


class AdminOverviewStats(BaseModel):
    total_users: int
    active_users: int
    onboarded_users: int
    medical_alerts_users: int
    total_exercises: int
    active_exercises: int
    upcoming_races_count: int
    active_ai_agents_count: int
