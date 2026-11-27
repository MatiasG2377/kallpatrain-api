import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.limitation import LimitationSeverity
from app.schemas.catalog import InjuryTagPublic


class EquipmentSelectionUpdate(BaseModel):
    """Lista declarativa de IDs de equipamiento disponible del usuario."""

    equipment_ids: list[int]


class UserLimitationCreate(BaseModel):
    """Entrada para registrar una limitación física o lesión."""

    injury_tag_id: int
    severity: LimitationSeverity
    current_pain_level: int = Field(default=0, ge=0, le=10)
    triggers_notes: str | None = Field(default=None, max_length=1000)
    is_active: bool = True


class UserLimitationUpdate(BaseModel):
    """Actualización parcial de una limitación existente."""

    severity: LimitationSeverity | None = None
    current_pain_level: int | None = Field(default=None, ge=0, le=10)
    triggers_notes: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None


class UserLimitationPublic(BaseModel):
    """Representación pública de una limitación del usuario."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    injury_tag_id: int
    injury_tag: InjuryTagPublic
    severity: LimitationSeverity
    current_pain_level: int
    triggers_notes: str | None
    is_active: bool
    reported_at: datetime
    resolved_at: datetime | None
