import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.dependencies import CurrentUser, SessionDep
from app.schemas.readiness import (
    AthleteCheckinCreate,
    AthleteCheckinPublic,
    CheckinResultPublic,
    ReadinessTodayPublic,
    SessionReadinessRequest,
    SessionReadinessResultPublic,
)
from app.services import readiness_service

router = APIRouter(prefix="/users/me", tags=["readiness & check-ins"])


@router.post(
    "/checkins",
    response_model=CheckinResultPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_checkin(
    payload: AthleteCheckinCreate,
    db: SessionDep,
    current_user: CurrentUser,
) -> CheckinResultPublic:
    """Registra el check-in del día y devuelve la decisión de readiness."""
    try:
        checkin, decision, affected, blocked = readiness_service.record_checkin(
            db, current_user, payload
        )
    except readiness_service.SessionNotInPlanError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return CheckinResultPublic(
        checkin=checkin,
        decision=decision,
        affected_session_ids=affected,
        blocked_session_ids=blocked,
    )


@router.get("/checkins", response_model=list[AthleteCheckinPublic])
def list_checkins(
    db: SessionDep,
    current_user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[AthleteCheckinPublic]:
    """Historial reciente de check-ins del atleta."""
    return readiness_service.list_checkins(db, current_user, limit=limit)


@router.get("/readiness/today", response_model=ReadinessTodayPublic)
def read_today(db: SessionDep, current_user: CurrentUser) -> ReadinessTodayPublic:
    """Estado de Hoy: último check-in, decisión vigente y próxima sesión."""
    return readiness_service.get_today(db, current_user)


@router.post(
    "/plan/sessions/{session_id}/readiness",
    response_model=SessionReadinessResultPublic,
)
def gate_session(
    session_id: uuid.UUID,
    db: SessionDep,
    current_user: CurrentUser,
    payload: SessionReadinessRequest | None = None,
) -> SessionReadinessResultPublic:
    """Gate previo a una sesión: decide si puede iniciarse y ofrece alternativa."""
    try:
        session, assessment, alternative = readiness_service.evaluate_session(
            db, current_user, session_id, payload
        )
    except readiness_service.SessionNotInPlanError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return SessionReadinessResultPublic(
        session_id=session.id,
        decision=assessment.decision,
        reason=assessment.reason,
        recheck_after_hours=assessment.recheck_after_hours,
        blocked=session.readiness_blocked,
        alternative_session=alternative,
    )
