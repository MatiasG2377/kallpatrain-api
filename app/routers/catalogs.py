from fastapi import APIRouter

from app.dependencies import CurrentUser, SessionDep
from app.schemas.catalog import EquipmentPublic, InjuryTagPublic
from app.services import catalog_service

router = APIRouter(prefix="/catalogs", tags=["catalogs"])


@router.get("/equipment", response_model=list[EquipmentPublic])
def list_equipment(
    db: SessionDep,
    _current_user: CurrentUser,
) -> list[EquipmentPublic]:
    """Lista los ítems activos del catálogo de equipamiento."""
    return catalog_service.list_active_equipment(db)


@router.get("/injuries", response_model=list[InjuryTagPublic])
def list_injuries(
    db: SessionDep,
    _current_user: CurrentUser,
) -> list[InjuryTagPublic]:
    """Lista las etiquetas activas de lesiones o zonas sensibles."""
    return catalog_service.list_active_injuries(db)
