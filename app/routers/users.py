import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.dependencies import AdminUser, CurrentUser, SessionDep
from app.schemas.user import UserPublic, UserStatusUpdate, UserUpdate
from app.services import user_service
from app.services.user_service import SelfDeactivationError, UserNotFoundError

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserPublic)
def read_me(current_user: CurrentUser) -> UserPublic:
    return current_user


@router.patch("/me", response_model=UserPublic)
def update_me(
    payload: UserUpdate,
    db: SessionDep,
    current_user: CurrentUser,
) -> UserPublic:
    return user_service.update_own_profile(db, current_user, payload)


@router.get("", response_model=list[UserPublic])
def list_users(
    db: SessionDep,
    _admin: AdminUser,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[UserPublic]:
    return user_service.list_users(db, offset=offset, limit=limit)


@router.patch("/{user_id}/status", response_model=UserPublic)
def update_user_status(
    user_id: uuid.UUID,
    payload: UserStatusUpdate,
    db: SessionDep,
    admin: AdminUser,
) -> UserPublic:
    try:
        return user_service.update_user_status(
            db,
            target_user_id=user_id,
            is_active=payload.is_active,
            actor=admin,
        )
    except SelfDeactivationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc