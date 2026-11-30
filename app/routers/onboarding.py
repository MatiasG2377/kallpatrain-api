import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.dependencies import CurrentUser, SessionDep
from app.schemas.catalog import EquipmentPublic
from app.schemas.evolution import AthleteEvolutionSummary
from app.schemas.limitation import (
    EquipmentSelectionUpdate,
    UserLimitationCreate,
    UserLimitationPublic,
    UserLimitationUpdate,
)
from app.schemas.metric import AthleteMetricCreate, AthleteMetricPublic
from app.schemas.profile import OnboardingSummary, UserProfilePublic, UserProfileUpdate
from app.schemas.race_event import RaceEventCreate, RaceEventPublic, RaceEventUpdate
from app.schemas.training_plan import BodyProgressSummaryPublic
from app.services import (
    evolution_service,
    limitation_service,
    metric_service,
    muscle_progress_service,
    profile_service,
    race_event_service,
)
from app.services.limitation_service import (
    InjuryTagNotFoundError,
    InvalidEquipmentSelectionError,
    LimitationNotFoundError,
)
from app.services.metric_service import MetricNotFoundError
from app.services.profile_service import ConsentRequiredError
from app.services.race_event_service import RaceEventNotFoundError

router = APIRouter(prefix="/users/me", tags=["onboarding & profile"])


@router.get("/profile", response_model=UserProfilePublic)
def read_own_profile(db: SessionDep, current_user: CurrentUser) -> UserProfilePublic:
    """Obtiene o inicializa el perfil híbrido del usuario autenticado."""
    return profile_service.get_or_create_profile(db, current_user)


@router.patch("/profile", response_model=UserProfilePublic)
def update_own_profile(
    payload: UserProfileUpdate,
    db: SessionDep,
    current_user: CurrentUser,
) -> UserProfilePublic:
    """Actualiza parcialmente los datos de perfil, seguridad y paso de onboarding."""
    try:
        return profile_service.update_profile(db, current_user, payload)
    except ConsentRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get("/onboarding", response_model=OnboardingSummary)
def read_onboarding_summary(
    db: SessionDep,
    current_user: CurrentUser,
) -> OnboardingSummary:
    """Devuelve el estado consolidado del onboarding (perfil, equipo, lesiones y métricas)."""
    return profile_service.get_onboarding_summary(db, current_user)


@router.get("/evolution", response_model=AthleteEvolutionSummary)
def read_athlete_evolution(
    db: SessionDep,
    current_user: CurrentUser,
) -> AthleteEvolutionSummary:
    """Devuelve el historial evolutivo del atleta para seguimiento y futuro análisis de rutinas."""
    return evolution_service.get_athlete_evolution(db, current_user)


@router.get("/body-progress", response_model=BodyProgressSummaryPublic)
def read_body_muscle_progress(
    db: SessionDep,
    current_user: CurrentUser,
) -> BodyProgressSummaryPublic:
    """Devuelve el mapa corporal gamificado (%) por grupo muscular con progresión y decaimiento."""
    return muscle_progress_service.get_body_progress(db, current_user)


@router.get("/equipment", response_model=list[EquipmentPublic])
def read_own_equipment(
    db: SessionDep,
    current_user: CurrentUser,
) -> list[EquipmentPublic]:
    """Lista el equipamiento disponible seleccionado por el usuario."""
    return limitation_service.list_user_equipment(db, current_user)


@router.put("/equipment", response_model=list[EquipmentPublic])
def replace_own_equipment(
    payload: EquipmentSelectionUpdate,
    db: SessionDep,
    current_user: CurrentUser,
) -> list[EquipmentPublic]:
    """Reemplaza la selección de equipamiento del usuario."""
    try:
        return limitation_service.replace_user_equipment(db, current_user, payload.equipment_ids)
    except InvalidEquipmentSelectionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/limitations", response_model=list[UserLimitationPublic])
def read_own_limitations(
    db: SessionDep,
    current_user: CurrentUser,
    active_only: Annotated[bool, Query()] = True,
) -> list[UserLimitationPublic]:
    """Lista las limitaciones físicas reportadas por el usuario."""
    return limitation_service.list_user_limitations(db, current_user, active_only=active_only)


@router.post(
    "/limitations",
    response_model=UserLimitationPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_own_limitation(
    payload: UserLimitationCreate,
    db: SessionDep,
    current_user: CurrentUser,
) -> UserLimitationPublic:
    """Registra una limitación física o lesión para el usuario."""
    try:
        return limitation_service.create_user_limitation(db, current_user, payload)
    except InjuryTagNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/limitations/{limitation_id}", response_model=UserLimitationPublic)
def update_own_limitation(
    limitation_id: uuid.UUID,
    payload: UserLimitationUpdate,
    db: SessionDep,
    current_user: CurrentUser,
) -> UserLimitationPublic:
    """Actualiza severidad, dolor 0-10, notas o estado de una limitación."""
    try:
        return limitation_service.update_user_limitation(db, current_user, limitation_id, payload)
    except LimitationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/limitations/{limitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_own_limitation(
    limitation_id: uuid.UUID,
    db: SessionDep,
    current_user: CurrentUser,
) -> Response:
    """Elimina una limitación propia del usuario."""
    try:
        limitation_service.delete_user_limitation(db, current_user, limitation_id)
    except LimitationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/metrics", response_model=list[AthleteMetricPublic])
def read_own_metrics(
    db: SessionDep,
    current_user: CurrentUser,
) -> list[AthleteMetricPublic]:
    """Lista las métricas de rendimiento del usuario."""
    return metric_service.list_user_metrics(db, current_user)


@router.post(
    "/metrics",
    response_model=AthleteMetricPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_own_metric(
    payload: AthleteMetricCreate,
    db: SessionDep,
    current_user: CurrentUser,
) -> AthleteMetricPublic:
    """Registra una nueva métrica base o de progreso del usuario."""
    return metric_service.create_user_metric(db, current_user, payload)


@router.delete("/metrics/{metric_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_own_metric(
    metric_id: uuid.UUID,
    db: SessionDep,
    current_user: CurrentUser,
) -> Response:
    """Elimina una métrica perteneciente al usuario."""
    try:
        metric_service.delete_user_metric(db, current_user, metric_id)
    except MetricNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/races", response_model=list[RaceEventPublic])
def read_own_races(
    db: SessionDep,
    current_user: CurrentUser,
) -> list[RaceEventPublic]:
    """Lista las carreras o eventos de temporada del usuario."""
    return race_event_service.list_user_race_events(db, current_user)


@router.post(
    "/races",
    response_model=RaceEventPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_own_race(
    payload: RaceEventCreate,
    db: SessionDep,
    current_user: CurrentUser,
) -> RaceEventPublic:
    """Registra una carrera de temporada (prioridad A/B/C)."""
    return race_event_service.create_user_race_event(db, current_user, payload)


@router.patch("/races/{race_id}", response_model=RaceEventPublic)
def update_own_race(
    race_id: uuid.UUID,
    payload: RaceEventUpdate,
    db: SessionDep,
    current_user: CurrentUser,
) -> RaceEventPublic:
    """Actualiza una carrera propia de temporada."""
    try:
        return race_event_service.update_user_race_event(db, current_user, race_id, payload)
    except RaceEventNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/races/{race_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_own_race(
    race_id: uuid.UUID,
    db: SessionDep,
    current_user: CurrentUser,
) -> Response:
    """Elimina una carrera de temporada perteneciente al usuario."""
    try:
        race_event_service.delete_user_race_event(db, current_user, race_id)
    except RaceEventNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
