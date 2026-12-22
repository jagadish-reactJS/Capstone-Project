import logging

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import ActorType, User, UserRole
from app.schemas.api_schema import UserCreateRequest, UserListResponse, UserResponse, UserUpdateRequest
from app.security.authentication import hash_password
from app.services.audit_service import record_audit

logger = logging.getLogger(__name__)


class UserServiceError(RuntimeError):
    pass


class UserNotFoundError(UserServiceError):
    pass


class UserConflictError(UserServiceError):
    pass


def user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
    )


def list_users(session: Session) -> UserListResponse:
    rows = session.scalars(select(User).order_by(User.username.asc())).all()
    return UserListResponse(items=[user_to_response(row) for row in rows], total=len(rows))


def create_user(
    session: Session,
    payload: UserCreateRequest,
    *,
    actor: User,
) -> UserResponse:
    existing = session.scalar(
        select(User).where(or_(User.username == payload.username, User.email == payload.email))
    )
    if existing is not None:
        raise UserConflictError("A user with this username or email already exists")
    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=payload.is_active,
    )
    try:
        session.add(user)
        session.flush()
        record_audit(
            session,
            action="user_created",
            entity_type="user",
            entity_id=str(user.id),
            actor_type=ActorType.USER,
            actor_user=actor,
            details={"role": user.role.value, "is_active": user.is_active},
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise UserConflictError("A user with this username or email already exists") from exc
    except Exception:
        session.rollback()
        raise
    return user_to_response(user)


def _active_admin_count(session: Session) -> int:
    return session.scalar(
        select(func.count(User.id)).where(User.role == UserRole.ADMIN, User.is_active.is_(True))
    ) or 0


def update_user(
    session: Session,
    user_id: int,
    payload: UserUpdateRequest,
    *,
    actor: User,
) -> UserResponse:
    user = session.get(User, user_id)
    if user is None:
        raise UserNotFoundError("User was not found")

    changes = payload.model_dump(exclude_unset=True)
    if actor.id == user.id:
        if changes.get("is_active") is False:
            raise UserConflictError("Administrators cannot deactivate their own account")
        if changes.get("role") is not None and changes["role"] != UserRole.ADMIN:
            raise UserConflictError("Administrators cannot remove their own administrator role")

    would_remove_admin = (
        user.role == UserRole.ADMIN
        and user.is_active
        and (
            changes.get("is_active") is False
            or (changes.get("role") is not None and changes["role"] != UserRole.ADMIN)
        )
    )
    if would_remove_admin and _active_admin_count(session) <= 1:
        raise UserConflictError("At least one active administrator account must remain")

    if "email" in changes and changes["email"] != user.email:
        existing = session.scalar(select(User).where(User.email == changes["email"], User.id != user.id))
        if existing is not None:
            raise UserConflictError("A user with this email already exists")
        user.email = changes["email"]
    if "full_name" in changes:
        user.full_name = changes["full_name"]
    if "role" in changes and changes["role"] is not None:
        user.role = changes["role"]
    if "is_active" in changes and changes["is_active"] is not None:
        user.is_active = changes["is_active"]
    if changes.get("password"):
        user.password_hash = hash_password(changes["password"])

    try:
        record_audit(
            session,
            action="user_updated",
            entity_type="user",
            entity_id=str(user.id),
            actor_type=ActorType.USER,
            actor_user=actor,
            details={
                "changed_fields": sorted(key for key in changes if key != "password"),
                "password_changed": bool(changes.get("password")),
            },
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise UserConflictError("A user with this username or email already exists") from exc
    except Exception:
        session.rollback()
        raise
    return user_to_response(user)
