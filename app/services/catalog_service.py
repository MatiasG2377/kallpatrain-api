from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.equipment import Equipment
from app.models.limitation import InjuryTag


def list_active_equipment(db: Session) -> list[Equipment]:
    """Lista el equipamiento activo ordenado por categoría y nombre."""
    stmt = (
        select(Equipment)
        .where(Equipment.is_active.is_(True))
        .order_by(Equipment.category, Equipment.name)
    )
    return list(db.scalars(stmt).all())


def list_active_injuries(db: Session) -> list[InjuryTag]:
    """Lista las etiquetas de lesión activas ordenadas por región corporal y nombre."""
    stmt = (
        select(InjuryTag)
        .where(InjuryTag.is_active.is_(True))
        .order_by(InjuryTag.body_region, InjuryTag.name)
    )
    return list(db.scalars(stmt).all())
