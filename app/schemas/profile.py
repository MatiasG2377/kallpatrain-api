import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.user_profile import (
    BiologicalSex,
    CoachingTone,
    ExperienceLevel,
    IntensityPreference,
    NutritionFocus,
    OccupationActivityLevel,
    PreferredTrainingWindow,
    RaceDistance,
    TrainingGoal,
    TrainingLocation,
    UnitSystem,
)
from app.schemas.catalog import EquipmentPublic
from app.schemas.limitation import UserLimitationPublic
from app.schemas.metric import AthleteMetricPublic
from app.schemas.race_event import RaceEventPublic

WEEKDAY_ORDER = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
WEEKDAY_FOCUS_OPTIONS = (
    "auto",
    "lower_body",
    "upper_body",
    "full_body",
    "core_rehab",
    "run_easy",
    "run_long",
    "hybrid",
)
CUSTOM_RUN_TYPES = (
    "auto",
    "none",
    "caco",
    "easy_run",
    "intervals",
    "tempo",
    "long_run",
)
CUSTOM_MUSCLE_GROUPS = (
    "full_body",
    "legs",
    "glutes",
    "arms",
    "chest",
    "back",
    "shoulders",
    "core",
    "rehab",
)
DAILY_ADDON_TYPES = ("legs_rehab", "core", "mobility")


class WeeklyDayCustomConfig(BaseModel):
    """Configuración combinada de fuerza (múltiples grupos) + running para un día concreto."""

    run_type: str = "auto"
    muscle_groups: list[str] = Field(default_factory=list)
    notes: str | None = Field(default=None, max_length=250)

    @field_validator("run_type")
    @classmethod
    def validate_run_type(cls, value: str) -> str:
        clean = value.strip().lower()
        if clean not in CUSTOM_RUN_TYPES:
            raise ValueError(f"Tipo de running inválido: {clean}")
        return clean

    @field_validator("muscle_groups")
    @classmethod
    def validate_muscle_groups(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            norm = item.strip().lower()
            if norm not in CUSTOM_MUSCLE_GROUPS:
                raise ValueError(f"Grupo muscular inválido: {norm}")
            if norm not in cleaned:
                cleaned.append(norm)
        return cleaned


class WeeklyCustomConfig(BaseModel):
    """Reglas avanzadas de semana: refuerzos diarios, nota libre para IA y splits combinados L-D."""

    daily_addons: list[str] = Field(default_factory=list)
    custom_rules_note: str | None = Field(default=None, max_length=1000)
    days: dict[str, WeeklyDayCustomConfig] = Field(default_factory=dict)

    @field_validator("daily_addons")
    @classmethod
    def validate_daily_addons(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            norm = item.strip().lower()
            if norm not in DAILY_ADDON_TYPES:
                raise ValueError(f"Refuerzo diario inválido: {norm}")
            if norm not in cleaned:
                cleaned.append(norm)
        return cleaned

    @field_validator("custom_rules_note")
    @classmethod
    def validate_custom_rules_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("days")
    @classmethod
    def validate_days(
        cls, value: dict[str, WeeklyDayCustomConfig]
    ) -> dict[str, WeeklyDayCustomConfig]:
        normalized: dict[str, WeeklyDayCustomConfig] = {}
        for day, cfg in value.items():
            clean_day = day.strip().lower()
            if clean_day not in WEEKDAY_ORDER:
                raise ValueError("Usa días válidos de la semana (mon..sun).")
            if cfg.run_type != "auto" or cfg.muscle_groups or (cfg.notes and cfg.notes.strip()):
                normalized[clean_day] = cfg
        return normalized


def _normalize_weekdays(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    cleaned = [item.strip().lower() for item in values]
    invalid = [item for item in cleaned if item not in WEEKDAY_ORDER]
    if invalid:
        raise ValueError("Selecciona días válidos de la semana.")
    unique = set(cleaned)
    return [day for day in WEEKDAY_ORDER if day in unique]


class UserProfileUpdate(BaseModel):
    """Actualización parcial del perfil híbrido, seguridad, agenda y consentimiento."""

    birth_date: date | None = None
    biological_sex: BiologicalSex | None = None
    height_cm: Decimal | None = Field(default=None, ge=Decimal("50"), le=Decimal("260"))
    weight_kg: Decimal | None = Field(default=None, ge=Decimal("20"), le=Decimal("350"))

    primary_goal: TrainingGoal | None = None
    training_why: str | None = Field(default=None, max_length=1000)
    coaching_tone: CoachingTone | None = None
    intensity_preference: IntensityPreference | None = None

    years_training: int | None = Field(default=None, ge=0, le=80)
    strength_experience: ExperienceLevel | None = None
    running_experience: ExperienceLevel | None = None
    strength_days_per_week: int | None = Field(default=None, ge=0, le=7)
    running_days_per_week: int | None = Field(default=None, ge=0, le=7)
    strength_weekdays: list[str] | None = None
    running_weekdays: list[str] | None = None
    weekday_focus_map: dict[str, str] | None = None
    weekly_custom_config: WeeklyCustomConfig | None = None
    session_duration_minutes: int | None = Field(default=None, ge=10, le=240)
    preferred_training_window: PreferredTrainingWindow | None = None
    timezone: str | None = Field(default=None, max_length=64)
    training_location: TrainingLocation | None = None

    avg_sleep_hours: Decimal | None = Field(
        default=None, ge=Decimal("2"), le=Decimal("16")
    )
    sleep_quality: int | None = Field(default=None, ge=1, le=5)
    occupation_activity_level: OccupationActivityLevel | None = None
    nutrition_focus: NutritionFocus | None = None
    dietary_restrictions: str | None = Field(default=None, max_length=255)

    city_altitude_meters: int | None = Field(default=None, ge=-500, le=6000)
    preferred_units: UnitSystem | None = None
    notes_for_ai: str | None = Field(default=None, max_length=2000)

    parq_chest_pain: bool | None = None
    parq_dizziness: bool | None = None
    parq_heart_condition: bool | None = None
    parq_bone_joint_issue: bool | None = None
    parq_medical_advice: bool | None = None

    accept_terms: bool | None = None
    accept_ai_data: bool | None = None

    menstrual_tracking_enabled: bool | None = None
    menstrual_cycle_length_days: int | None = Field(default=None, ge=15, le=60)
    menstrual_cycle_notes: str | None = Field(default=None, max_length=255)

    onboarding_step: int | None = Field(default=None, ge=0, le=20)
    onboarding_completed: bool | None = None

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: date | None) -> date | None:
        if value is not None and value >= date.today():
            raise ValueError("La fecha de nacimiento debe ser anterior a hoy.")
        return value

    @field_validator("strength_weekdays", "running_weekdays")
    @classmethod
    def validate_weekdays(cls, value: list[str] | None) -> list[str] | None:
        return _normalize_weekdays(value)

    @field_validator("weekday_focus_map")
    @classmethod
    def validate_weekday_focus_map(
        cls, value: dict[str, str] | None
    ) -> dict[str, str] | None:
        if value is None:
            return None
        normalized: dict[str, str] = {}
        for day, focus in value.items():
            clean_day = day.strip().lower()
            clean_focus = focus.strip().lower()
            if clean_day not in WEEKDAY_ORDER:
                raise ValueError("Usa días válidos de la semana para el foco diario.")
            if clean_focus not in WEEKDAY_FOCUS_OPTIONS:
                raise ValueError(f"Foco diario inválido: {clean_focus}")
            if clean_focus != "auto":
                normalized[clean_day] = clean_focus
        return normalized


class UserProfilePublic(BaseModel):
    """Representación pública del perfil de usuario."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    birth_date: date | None
    biological_sex: BiologicalSex | None
    height_cm: Decimal | None
    weight_kg: Decimal | None
    primary_goal: TrainingGoal | None
    training_why: str | None
    coaching_tone: CoachingTone | None
    intensity_preference: IntensityPreference
    target_race_distance: RaceDistance | None
    target_race_date: date | None
    years_training: int | None
    strength_experience: ExperienceLevel | None
    running_experience: ExperienceLevel | None
    strength_days_per_week: int | None
    running_days_per_week: int | None
    strength_weekdays: list[str] | None
    running_weekdays: list[str] | None
    weekday_focus_map: dict[str, str]
    weekly_custom_config: WeeklyCustomConfig
    session_duration_minutes: int | None
    preferred_training_window: PreferredTrainingWindow | None
    timezone: str | None
    training_location: TrainingLocation | None
    avg_sleep_hours: Decimal | None
    sleep_quality: int | None
    occupation_activity_level: OccupationActivityLevel | None
    nutrition_focus: NutritionFocus | None
    dietary_restrictions: str | None
    city_altitude_meters: int | None
    preferred_units: UnitSystem
    notes_for_ai: str | None
    parq_chest_pain: bool | None
    parq_dizziness: bool | None
    parq_heart_condition: bool | None
    parq_bone_joint_issue: bool | None
    parq_medical_advice: bool | None
    medical_clearance_required: bool
    parq_completed_at: datetime | None
    terms_accepted_at: datetime | None
    ai_data_consent_at: datetime | None
    menstrual_tracking_enabled: bool
    menstrual_cycle_length_days: int | None
    menstrual_cycle_notes: str | None
    onboarding_step: int
    onboarding_completed: bool
    created_at: datetime
    updated_at: datetime


class OnboardingSummary(BaseModel):
    """Vista consolidada del onboarding para el cliente móvil."""

    profile: UserProfilePublic
    equipment: list[EquipmentPublic]
    limitations: list[UserLimitationPublic]
    metrics: list[AthleteMetricPublic]
    race_events: list[RaceEventPublic]
