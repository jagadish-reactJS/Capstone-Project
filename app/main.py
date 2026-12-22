import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api import audit as audit_api
from app.api import auth as auth_api
from app.api import cases as cases_api
from app.api import dashboard as dashboard_api
from app.api import investigation as investigation_api
from app.api import monitoring as monitoring_api
from app.api import review as review_api
from app.api import users as users_api
from app.config import get_settings
from app.database.connection import SessionLocal, check_database_health, dispose_engine, initialize_database
from app.logging_config import configure_logging
from app.security.authentication import provision_bootstrap_users
from app.security.rate_limit import rate_limit_middleware

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


def _provision_development_users() -> None:
    """Provision explicitly configured local bootstrap users without logging passwords."""
    with SessionLocal() as session:
        provision_bootstrap_users(session, settings=settings)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info(
        "Application startup begun",
        extra={"environment": settings.app_env, "version": settings.app_version},
    )
    if settings.auto_create_tables:
        try:
            await asyncio.to_thread(initialize_database)
            logger.info("Database schema initialization completed")
        except Exception:
            logger.exception(
                "Database schema initialization failed; application will report degraded readiness"
            )

    try:
        await asyncio.to_thread(_provision_development_users)
    except Exception:
        logger.exception("Development bootstrap user provisioning failed")

    try:
        yield
    finally:
        await asyncio.to_thread(dispose_engine)
        logger.info("Application shutdown completed")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_url="/openapi.json" if not settings.is_production else None,
)
app.middleware("http")(rate_limit_middleware)
app.include_router(auth_api.router)
app.include_router(cases_api.router)
app.include_router(investigation_api.router)
app.include_router(review_api.router)
app.include_router(audit_api.router)
app.include_router(dashboard_api.router)
app.include_router(monitoring_api.router)
app.include_router(users_api.router)


@app.middleware("http")
async def request_logging_and_error_boundary(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    started_at = time.perf_counter()

    try:
        response = await call_next(request)
    except SQLAlchemyError:
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        logger.exception(
            "Database request failure",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "duration_ms": duration_ms,
            },
        )
        response = JSONResponse(
            status_code=503,
            content={
                "detail": "The database is temporarily unavailable",
                "request_id": request_id,
            },
        )
    except Exception:
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        logger.exception(
            "Unhandled request failure",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "duration_ms": duration_ms,
            },
        )
        response = JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "request_id": request_id},
        )

    response.headers["X-Request-ID"] = request_id
    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    logger.info(
        "Request completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "documentation": "/docs" if not settings.is_production else "disabled",
    }


@app.get("/health/live", tags=["system"])
async def liveness() -> dict[str, str]:
    return {
        "status": "alive",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


async def readiness_payload() -> tuple[dict[str, Any], int]:
    database = await asyncio.to_thread(check_database_health)
    is_ready = database["status"] == "healthy"
    payload: dict[str, Any] = {
        "status": "healthy" if is_ready else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database": database,
    }
    return payload, 200 if is_ready else 503


@app.get("/health", tags=["system"])
async def health() -> JSONResponse:
    payload, status_code = await readiness_payload()
    return JSONResponse(content=payload, status_code=status_code)


@app.get("/health/ready", tags=["system"])
async def readiness() -> JSONResponse:
    payload, status_code = await readiness_payload()
    return JSONResponse(content=payload, status_code=status_code)


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )
