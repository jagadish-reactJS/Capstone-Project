from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User
from app.schemas.api_schema import UserCreateRequest, UserListResponse, UserResponse, UserUpdateRequest
from app.security.authorization import require_admin
from app.services.user_service import (
    UserConflictError,
    UserNotFoundError,
    create_user,
    list_users,
    update_user,
)

router = APIRouter(prefix="/users", tags=["administration"])
AdminOnly = Annotated[User, Depends(require_admin)]


@router.get("", response_model=UserListResponse)
def list_users_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: AdminOnly,
) -> UserListResponse:
    return list_users(db)


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Username or email already exists"}},
)
def create_user_endpoint(
    payload: UserCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: AdminOnly,
) -> UserResponse:
    try:
        return create_user(db, payload, actor=current_user)
    except UserConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    responses={
        404: {"description": "User not found"},
        409: {"description": "User update conflict"},
    },
)
def update_user_endpoint(
    payload: UserUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: AdminOnly,
    user_id: int = Path(ge=1),
) -> UserResponse:
    try:
        return update_user(db, user_id, payload, actor=current_user)
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except UserConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
