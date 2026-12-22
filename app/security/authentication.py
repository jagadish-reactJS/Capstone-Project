import base64
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.connection import get_db
from app.database.models import User, UserRole

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)

PASSWORD_ALGORITHM = "pbkdf2_sha256"
DEMO_ANALYST_USERNAME = "demo.fraud.analyst"


class AuthenticationConfigurationError(RuntimeError):
    pass


def hash_password(password: str, *, iterations: int | None = None, salt: bytes | None = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    if not password:
        raise ValueError("password cannot be empty")
    settings = get_settings()
    iteration_count = iterations or settings.auth_password_iterations
    salt_bytes = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        iteration_count,
    )
    encoded_salt = base64.urlsafe_b64encode(salt_bytes).decode("ascii")
    encoded_digest = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"{PASSWORD_ALGORITHM}${iteration_count}${encoded_salt}${encoded_digest}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    """Verify a password in constant time without exposing hash details."""
    if not password or not stored_hash:
        return False
    try:
        algorithm, iterations_text, encoded_salt, encoded_digest = stored_hash.split("$", 3)
        if algorithm != PASSWORD_ALGORITHM:
            return False
        iterations = int(iterations_text)
        if iterations < 100_000:
            return False
        salt = base64.urlsafe_b64decode(encoded_salt.encode("ascii"))
        expected = base64.urlsafe_b64decode(encoded_digest.encode("ascii"))
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            iterations,
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def authenticate_user(session: Session, username: str, password: str) -> User | None:
    user = session.scalar(select(User).where(User.username == username.strip()))
    if user is None or not user.is_active:
        hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            b"fintrust-login-timing-equalizer",
            get_settings().auth_password_iterations,
        )
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def _jwt_secret(settings: Settings) -> str:
    if settings.jwt_secret_key is None or not settings.jwt_secret_key.get_secret_value():
        raise AuthenticationConfigurationError("JWT_SECRET_KEY is not configured")
    return settings.jwt_secret_key.get_secret_value()


def create_access_token(user: User, *, settings: Settings | None = None) -> tuple[str, int]:
    settings = settings or get_settings()
    expires_seconds = settings.jwt_access_token_expire_minutes * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.username,
        "user_id": user.id,
        "role": user.role.value,
        "token_type": "access",
        "iss": settings.jwt_issuer,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_seconds)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, _jwt_secret(settings), algorithm=settings.jwt_algorithm)
    return token, expires_seconds


def decode_access_token(token: str, *, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            _jwt_secret(settings),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "exp", "iat", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    if payload.get("token_type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token type",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    username = payload.get("sub")
    if not isinstance(username, str) or not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token subject",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = db.scalar(select(User).where(User.username == username))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User is inactive or no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def provision_bootstrap_users(session: Session, *, settings: Settings | None = None) -> dict[str, bool]:
    """
    Configure local development login users only when bootstrap passwords are explicitly set.

    Passwords come from private environment variables, never source code. In production,
    Settings validation rejects bootstrap passwords entirely.
    """
    settings = settings or get_settings()
    changed = {"admin": False, "analyst": False}

    if settings.auth_bootstrap_analyst_password is not None:
        password = settings.auth_bootstrap_analyst_password.get_secret_value()
        analyst = session.scalar(select(User).where(User.username == DEMO_ANALYST_USERNAME))
        if analyst is not None and not verify_password(password, analyst.password_hash):
            analyst.password_hash = hash_password(
                password,
                iterations=settings.auth_password_iterations,
            )
            analyst.is_active = True
            analyst.role = UserRole.ANALYST
            changed["analyst"] = True

    if settings.auth_bootstrap_admin_password is not None:
        password = settings.auth_bootstrap_admin_password.get_secret_value()
        username = settings.auth_bootstrap_admin_username
        admin = session.scalar(select(User).where(User.username == username))
        if admin is None:
            admin = User(
                username=username,
                email=settings.auth_bootstrap_admin_email,
                full_name="Demo Administrator",
                role=UserRole.ADMIN,
                password_hash=hash_password(
                    password,
                    iterations=settings.auth_password_iterations,
                ),
                is_active=True,
            )
            session.add(admin)
            changed["admin"] = True
        elif not verify_password(password, admin.password_hash):
            admin.password_hash = hash_password(
                password,
                iterations=settings.auth_password_iterations,
            )
            admin.role = UserRole.ADMIN
            admin.is_active = True
            changed["admin"] = True

    if any(changed.values()):
        session.commit()
        logger.info(
            "Bootstrap development users provisioned",
            extra={"admin_changed": changed["admin"], "analyst_changed": changed["analyst"]},
        )
    return changed
