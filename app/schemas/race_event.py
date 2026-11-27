import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.race_event import RacePriority
from app.models.user_profile import RaceDistance


class RaceEventCreate(BaseModel):
    """Entrada para registrar una carrera o evento objetivo de temporada."""

    event_name: str | None = Field(default=None, max_length=120)
    distance: RaceDistance
    event_date: date | None = None
    priority: RacePriority = RacePriority.A
    notes: str | None = Field(default=None, max_length=1000)


class RaceEventUpdate(BaseModel):
    """Actualización parcial de un evento de temporada."""

    event_name: str | None = Field(default=None, max_length=120)
    distance: RaceDistance | None = None
    event_date: date | None = None
    priority: RacePriority | None = None
    notes: str | None = Field(default=None, max_length=1000)


class RaceEventPublic(BaseModel):
    """Representación pública de una carrera objetivo del atleta."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    event_name: str | None
    distance: RaceDistance
    event_date: date | None
    priority: RacePriority
    notes: str | None
    created_at: datetime
    updated_at: datetime
