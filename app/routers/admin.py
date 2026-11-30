import uuid

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status

from app.dependencies import AdminUser, SessionDep
from app.models.exercise import ExerciseCategory
from app.models.user_profile import ExperienceLevel
from app.schemas.admin import (
    AdminOverviewStats,
    AdminUserDetail,
    AdminUserListItem,
    AdminUserRoleUpdate,
    AiAgentCreate,
    AiAgentPreviewRequest,
    AiAgentPreviewResponse,
    AiAgentPublic,
    AiAgentUpdate,
    AiExecutionLogPublic,
    EquipmentCreate,
    EquipmentUpdate,
    ExerciseCreate,
    ExerciseMediaUploadResponse,
    ExercisePublic,
    ExerciseUpdate,
    InjuryTagCreate,
    InjuryTagUpdate,
    UpcomingRaceCreate,
    UpcomingRacePublic,
    UpcomingRaceUpdate,
    WarmupTemplatePublic,
)
from app.schemas.catalog import EquipmentPublic, InjuryTagPublic
from app.schemas.training_plan import TrainingPlanPublic
from app.schemas.user import UserPublic
from app.services import admin_service
from app.services.ai_orchestrator import AiGenerationError
from app.services.training_plan_service import PlanNotFoundError
from app.services.admin_service import (
    InvalidReferenceError,
    ResourceConflictError,
    ResourceNotFoundError,
    SelfRoleChangeError,
)

router = APIRouter(prefix="/admin", tags=["admin backoffice"])


@router.get("/overview", response_model=AdminOverviewStats)
def read_admin_overview(db: SessionDep, _admin: AdminUser) -> AdminOverviewStats:
    return admin_service.get_overview_stats(db)


# --- Usuarios ---
@router.get("/users", response_model=list[AdminUserListItem])
def list_users_admin(
    db: SessionDep,
    _admin: AdminUser,
    search: str | None = Query(default=None),
) -> list[AdminUserListItem]:
    return admin_service.list_admin_users(db, search=search)


@router.get("/users/{user_id}", response_model=AdminUserDetail)
def read_user_detail_admin(
    user_id: uuid.UUID,
    db: SessionDep,
    _admin: AdminUser,
) -> AdminUserDetail:
    try:
        return admin_service.get_admin_user_detail(db, user_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/users/{user_id}/role", response_model=UserPublic)
def update_user_role_admin(
    user_id: uuid.UUID,
    payload: AdminUserRoleUpdate,
    db: SessionDep,
    admin: AdminUser,
) -> UserPublic:
    try:
        return admin_service.update_user_role(
            db,
            target_user_id=user_id,
            role=payload.role,
            actor=admin,
        )
    except SelfRoleChangeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# --- Catálogos ---
@router.get("/catalogs/equipment", response_model=list[EquipmentPublic])
def list_equipment_admin(db: SessionDep, _admin: AdminUser) -> list[EquipmentPublic]:
    return admin_service.list_all_equipment(db)


@router.post(
    "/catalogs/equipment",
    response_model=EquipmentPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_equipment_admin(
    payload: EquipmentCreate,
    db: SessionDep,
    _admin: AdminUser,
) -> EquipmentPublic:
    try:
        return admin_service.create_equipment(db, payload)
    except ResourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/catalogs/equipment/{eq_id}", response_model=EquipmentPublic)
def update_equipment_admin(
    eq_id: int,
    payload: EquipmentUpdate,
    db: SessionDep,
    _admin: AdminUser,
) -> EquipmentPublic:
    try:
        return admin_service.update_equipment(db, eq_id, payload)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/catalogs/injuries", response_model=list[InjuryTagPublic])
def list_injuries_admin(db: SessionDep, _admin: AdminUser) -> list[InjuryTagPublic]:
    return admin_service.list_all_injuries(db)


@router.post(
    "/catalogs/injuries",
    response_model=InjuryTagPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_injury_admin(
    payload: InjuryTagCreate,
    db: SessionDep,
    _admin: AdminUser,
) -> InjuryTagPublic:
    try:
        return admin_service.create_injury_tag(db, payload)
    except ResourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/catalogs/injuries/{tag_id}", response_model=InjuryTagPublic)
def update_injury_admin(
    tag_id: int,
    payload: InjuryTagUpdate,
    db: SessionDep,
    _admin: AdminUser,
) -> InjuryTagPublic:
    try:
        return admin_service.update_injury_tag(db, tag_id, payload)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# --- Ejercicios ---
@router.get("/exercises", response_model=list[ExercisePublic])
def list_exercises_admin(
    db: SessionDep,
    _admin: AdminUser,
    category: ExerciseCategory | None = Query(default=None),
    difficulty: ExperienceLevel | None = Query(default=None),
    family_slug: str | None = Query(default=None),
    library_category: str | None = Query(default=None),
    muscle_group: str | None = Query(default=None),
    search: str | None = Query(default=None),
    active_only: bool = Query(default=False),
) -> list[ExercisePublic]:
    return admin_service.list_exercises(
        db,
        category=category,
        difficulty=difficulty,
        family_slug=family_slug,
        library_category=library_category,
        muscle_group=muscle_group,
        search=search,
        active_only=active_only,
    )


@router.get("/warmups", response_model=list[WarmupTemplatePublic])
def list_warmups_admin(
    db: SessionDep,
    _admin: AdminUser,
    target_activity: str | None = Query(default=None),
    active_only: bool = Query(default=False),
) -> list[WarmupTemplatePublic]:
    return admin_service.list_warmup_templates(
        db,
        target_activity=target_activity,
        active_only=active_only,
    )


@router.post("/exercises/media", response_model=ExerciseMediaUploadResponse)
async def upload_exercise_media_admin(
    _admin: AdminUser,
    file: UploadFile = File(...),
    slug_hint: str | None = Form(default=None),
) -> ExerciseMediaUploadResponse:
    content = await file.read()
    try:
        media_path = admin_service.save_exercise_webp_media(
            content=content,
            filename=file.filename,
            slug_hint=slug_hint,
        )
    except InvalidReferenceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ExerciseMediaUploadResponse(media_path=media_path)


@router.post(
    "/exercises",
    response_model=ExercisePublic,
    status_code=status.HTTP_201_CREATED,
)
def create_exercise_admin(
    payload: ExerciseCreate,
    db: SessionDep,
    _admin: AdminUser,
) -> ExercisePublic:
    try:
        return admin_service.create_exercise(db, payload)
    except ResourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvalidReferenceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.patch("/exercises/{exercise_id}", response_model=ExercisePublic)
def update_exercise_admin(
    exercise_id: uuid.UUID,
    payload: ExerciseUpdate,
    db: SessionDep,
    _admin: AdminUser,
) -> ExercisePublic:
    try:
        return admin_service.update_exercise(db, exercise_id, payload)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidReferenceError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/exercises/{exercise_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exercise_admin(
    exercise_id: uuid.UUID,
    db: SessionDep,
    _admin: AdminUser,
) -> Response:
    try:
        admin_service.delete_exercise(db, exercise_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Carreras próximas ---
@router.get("/races", response_model=list[UpcomingRacePublic])
def list_upcoming_races_admin(
    db: SessionDep,
    _admin: AdminUser,
    active_only: bool = Query(default=False),
) -> list[UpcomingRacePublic]:
    return admin_service.list_upcoming_races(db, active_only=active_only)


@router.post(
    "/races",
    response_model=UpcomingRacePublic,
    status_code=status.HTTP_201_CREATED,
)
def create_upcoming_race_admin(
    payload: UpcomingRaceCreate,
    db: SessionDep,
    _admin: AdminUser,
) -> UpcomingRacePublic:
    try:
        return admin_service.create_upcoming_race(db, payload)
    except ResourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/races/{race_id}", response_model=UpcomingRacePublic)
def update_upcoming_race_admin(
    race_id: uuid.UUID,
    payload: UpcomingRaceUpdate,
    db: SessionDep,
    _admin: AdminUser,
) -> UpcomingRacePublic:
    try:
        return admin_service.update_upcoming_race(db, race_id, payload)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/races/{race_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_upcoming_race_admin(
    race_id: uuid.UUID,
    db: SessionDep,
    _admin: AdminUser,
) -> Response:
    try:
        admin_service.delete_upcoming_race(db, race_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Agentes de IA ---
@router.get("/ai-agents", response_model=list[AiAgentPublic])
def list_ai_agents_admin(db: SessionDep, _admin: AdminUser) -> list[AiAgentPublic]:
    return admin_service.list_ai_agents(db)


@router.post(
    "/ai-agents",
    response_model=AiAgentPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_ai_agent_admin(
    payload: AiAgentCreate,
    db: SessionDep,
    _admin: AdminUser,
) -> AiAgentPublic:
    try:
        return admin_service.create_ai_agent(db, payload)
    except ResourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch("/ai-agents/{agent_id}", response_model=AiAgentPublic)
def update_ai_agent_admin(
    agent_id: uuid.UUID,
    payload: AiAgentUpdate,
    db: SessionDep,
    _admin: AdminUser,
) -> AiAgentPublic:
    try:
        return admin_service.update_ai_agent(db, agent_id, payload)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/ai-agents/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ai_agent_admin(
    agent_id: uuid.UUID,
    db: SessionDep,
    _admin: AdminUser,
) -> Response:
    try:
        admin_service.delete_ai_agent(db, agent_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/ai-agents/{agent_id}/preview", response_model=AiAgentPreviewResponse)
def preview_ai_agent_admin(
    agent_id: uuid.UUID,
    payload: AiAgentPreviewRequest,
    db: SessionDep,
    admin: AdminUser,
) -> AiAgentPreviewResponse:
    try:
        return admin_service.preview_ai_agent_prompt(
            db,
            agent_id,
            user_id=payload.user_id,
            fallback_user=admin,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/ai-logs", response_model=list[AiExecutionLogPublic])
def list_ai_logs_admin(
    db: SessionDep,
    _admin: AdminUser,
    limit: int = Query(default=40, ge=1, le=100),
    agent_key: str | None = Query(default=None),
) -> list[AiExecutionLogPublic]:
    return admin_service.list_ai_execution_logs(db, limit=limit, agent_key=agent_key)


@router.post(
    "/users/{user_id}/generate-plan",
    response_model=TrainingPlanPublic,
    status_code=status.HTTP_201_CREATED,
)
def generate_plan_for_user_admin(
    user_id: uuid.UUID,
    db: SessionDep,
    _admin: AdminUser,
) -> TrainingPlanPublic:
    try:
        return admin_service.generate_plan_for_user(db, user_id)
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AiGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/users/{user_id}/plan", response_model=TrainingPlanPublic)
def read_user_plan_admin(
    user_id: uuid.UUID,
    db: SessionDep,
    _admin: AdminUser,
) -> TrainingPlanPublic:
    try:
        return admin_service.get_user_current_plan(db, user_id)
    except (ResourceNotFoundError, PlanNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
