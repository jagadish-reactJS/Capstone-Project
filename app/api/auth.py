from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import ActorType, User
from app.schemas.api_schema import LoginRequest, TokenResponse, UserResponse
from app.security.authentication import authenticate_user, create_access_token, get_current_user
from app.services.audit_service import record_audit

router = APIRouter(prefix="/auth", tags=["authentication"])


def user_response(user) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={401: {"description": "Invalid credentials"}},
)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    user = authenticate_user(db, payload.username, payload.password)
    if user is None:
        record_audit(
            db,
            action="login_failed",
            entity_type="user",
            entity_id=None,
            actor_type=ActorType.SYSTEM,
            details={"username_supplied": bool(payload.username)},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token, expires_seconds = create_access_token(user)
    record_audit(
        db,
        action="login_succeeded",
        entity_type="user",
        entity_id=str(user.id),
        actor_type=ActorType.USER,
        actor_user=user,
        details={"authentication_method": "password"},
    )
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in_seconds=expires_seconds,
        user=user_response(user),
    )


@router.get("/me", response_model=UserResponse)
def current_user_endpoint(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    return user_response(current_user)
