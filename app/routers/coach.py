from fastapi import APIRouter

from app.dependencies import CurrentUser, SessionDep
from app.schemas.coach import CoachChatRequest, CoachChatResponse, WeeklyReviewResponse
from app.services import coach_service

router = APIRouter(prefix="/users/me/coach", tags=["coach ai"])


@router.post("/chat", response_model=CoachChatResponse)
def chat_with_coach(
    payload: CoachChatRequest,
    db: SessionDep,
    current_user: CurrentUser,
) -> CoachChatResponse:
    """Conversación contextual con el agente coach_chat."""
    return coach_service.chat_with_coach(db, current_user, payload.message)


@router.get("/weekly-review", response_model=WeeklyReviewResponse)
def read_weekly_review(
    db: SessionDep,
    current_user: CurrentUser,
) -> WeeklyReviewResponse:
    """Resumen semanal de adherencia y balance muscular generado por weekly_reviewer."""
    return coach_service.generate_weekly_review(db, current_user)
