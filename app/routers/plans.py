import uuid

from fastapi import APIRouter, HTTPException, status

from app.dependencies import CurrentUser, SessionDep
from app.schemas.training_plan import (
    GeneratePlanRequest,
    PlanExerciseRef,
    SessionFeedbackCreate,
    SubstituteExerciseRequest,
    TrainingPlanPublic,
    TrainingSessionItemPublic,
    TrainingSessionPublic,
)
from app.services import training_plan_service
from app.services.ai_orchestrator import AiGenerationError
from app.services.training_plan_service import (
    PlanNotFoundError,
    SessionItemNotFoundError,
    SessionNotFoundError,
    UnsafeExerciseError,
)

router = APIRouter(prefix="/users/me/plan", tags=["training plans & ai"])


@router.post("/generate", response_model=TrainingPlanPublic, status_code=status.HTTP_201_CREATED)
def generate_initial_plan(
    db: SessionDep,
    current_user: CurrentUser,
    payload: GeneratePlanRequest | None = None,
) -> TrainingPlanPublic:
    """Genera o regenera el plan inicial estructurado con el agente IA y guardrails."""
    force_regenerate = payload.force_regenerate if payload else True
    try:
        return training_plan_service.generate_initial_plan(
            db,
            current_user,
            force_regenerate=force_regenerate,
        )
    except AiGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/next-week", response_model=TrainingPlanPublic, status_code=status.HTTP_201_CREATED)
def advance_next_week(
    db: SessionDep,
    current_user: CurrentUser,
) -> TrainingPlanPublic:
    """Genera la siguiente semana (Semana N+1) ajustando volumen/RPE según el feedback previo."""
    try:
        return training_plan_service.advance_to_next_week(db, current_user)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AiGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get("/current", response_model=TrainingPlanPublic)
def read_current_plan(
    db: SessionDep,
    current_user: CurrentUser,
) -> TrainingPlanPublic:
    """Devuelve el plan vigente del atleta con sesiones y ejercicios del catálogo."""
    try:
        return training_plan_service.get_current_plan(db, current_user)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/feedback", response_model=TrainingSessionPublic)
def submit_session_feedback(
    session_id: uuid.UUID,
    payload: SessionFeedbackCreate,
    db: SessionDep,
    current_user: CurrentUser,
) -> TrainingSessionPublic:
    """Registra RPE, nivel de dolor 0-10 y notas del atleta al completar u omitir una sesión."""
    try:
        return training_plan_service.record_session_feedback(
            db,
            current_user,
            session_id,
            payload,
        )
    except SessionNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/items/{item_id}/alternatives", response_model=list[PlanExerciseRef])
def list_item_alternatives(
    item_id: uuid.UUID,
    db: SessionDep,
    current_user: CurrentUser,
) -> list[PlanExerciseRef]:
    """Lista alternativas seguras para sustituir un ejercicio de una sesión."""
    try:
        return training_plan_service.get_item_alternatives(db, current_user, item_id)
    except SessionItemNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/items/{item_id}/substitute", response_model=TrainingSessionItemPublic)
def substitute_item_exercise(
    item_id: uuid.UUID,
    payload: SubstituteExerciseRequest,
    db: SessionDep,
    current_user: CurrentUser,
) -> TrainingSessionItemPublic:
    """Sustituye el ejercicio de un ítem de la sesión tras validar seguridad clínica."""
    try:
        return training_plan_service.substitute_session_item(
            db,
            current_user,
            item_id,
            payload.exercise_id,
        )
    except SessionItemNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UnsafeExerciseError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
