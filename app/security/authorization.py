from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.database.models import User, UserRole
from app.security.authentication import get_current_user


def require_roles(*roles: UserRole) -> Callable:
    """Require an authenticated active user with one of the supplied roles."""
    allowed = set(roles)

    async def dependency(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return dependency


require_analyst_or_admin = require_roles(UserRole.ANALYST, UserRole.ADMIN)
require_analyst = require_roles(UserRole.ANALYST)
require_admin = require_roles(UserRole.ADMIN)
require_audit_viewer = require_roles(UserRole.ADMIN, UserRole.AUDITOR, UserRole.ANALYST)
