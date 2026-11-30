from fastapi import APIRouter, Query

from app.dependencies import CurrentUser, SessionDep
from app.schemas.admin import ExercisePublic, UpcomingRacePublic, WarmupTemplatePublic
from app.schemas.catalog import EquipmentPublic, InjuryTagPublic
from app.services import admin_service, catalog_service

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


@router.get("/exercises", response_model=list[ExercisePublic])
def list_exercises_catalog(
    db: SessionDep,
    _current_user: CurrentUser,
    family_slug: str | None = Query(default=None),
    library_category: str | None = Query(default=None),
    muscle_group: str | None = Query(default=None),
) -> list[ExercisePublic]:
    """Lista los ejercicios activos disponibles para consulta de la app."""
    return admin_service.list_exercises(
        db,
        family_slug=family_slug,
        library_category=library_category,
        muscle_group=muscle_group,
        active_only=True,
    )


@router.get("/warmups", response_model=list[WarmupTemplatePublic])
def list_warmups_catalog(
    db: SessionDep,
    _current_user: CurrentUser,
    target_activity: str | None = Query(default=None),
) -> list[WarmupTemplatePublic]:
    """Lista las plantillas RAMP de calentamiento listas para usar."""
    return admin_service.list_warmup_templates(
        db,
        target_activity=target_activity,
        active_only=True,
    )


@router.get("/races", response_model=list[UpcomingRacePublic])
def list_upcoming_races_catalog(
    db: SessionDep,
    _current_user: CurrentUser,
) -> list[UpcomingRacePublic]:
    """Lista las carreras próximas activas curadas desde el backoffice."""
    return admin_service.list_upcoming_races(db, active_only=True)
