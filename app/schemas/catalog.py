from pydantic import BaseModel, ConfigDict

from app.models.equipment import EquipmentCategory


class EquipmentPublic(BaseModel):
    """Esquema público de ítem de equipamiento."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    category: EquipmentCategory


class InjuryTagPublic(BaseModel):
    """Esquema público de etiqueta de lesión o zona sensible."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    body_region: str
