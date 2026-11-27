import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.ai_agent import AgentTriggerAction
from app.models.equipment import EquipmentCategory
from app.models.exercise import ExerciseCategory, MovementPattern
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


# --- Ejercicios ---
class ExerciseCreate(BaseModel):
    slug: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category: ExerciseCategory
    movement_pattern: MovementPattern
    difficulty: ExperienceLevel = ExperienceLevel.BEGINNER
    primary_muscles: list[str] = Field(default_factory=list)
    equipment_ids: list[int] = Field(default_factory=list)
    contraindicated_injury_ids: list[int] = Field(default_factory=list)
    cues: str | None = Field(default=None, max_length=2000)
    video_url: str | None = Field(default=None, max_length=255)
    is_active: bool = True


class ExerciseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    category: ExerciseCategory | None = None
    movement_pattern: MovementPattern | None = None
    difficulty: ExperienceLevel | None = None
    primary_muscles: list[str] | None = None
    equipment_ids: list[int] | None = None
    contraindicated_injury_ids: list[int] | None = None
    cues: str | None = Field(default=None, max_length=2000)
    video_url: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class ExercisePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    description: str | None
    category: ExerciseCategory
    movement_pattern: MovementPattern
    difficulty: ExperienceLevel
    primary_muscles: list[str]
    equipment_ids: list[int]
    contraindicated_injury_ids: list[int]
    cues: str | None
    video_url: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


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
