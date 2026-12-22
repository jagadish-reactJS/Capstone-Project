from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import CaseStatus, User
from app.schemas.api_schema import CaseCreateRequest, CaseListResponse, CaseResponse
from app.security.authorization import require_analyst_or_admin
from app.services.case_service import (
    CaseConflictError,
    CaseNotFoundError,
    case_to_response,
    create_case,
    get_case_or_raise,
    list_cases,
)

router = APIRouter(prefix="/cases", tags=["cases"])
AnalystOrAdmin = Annotated[User, Depends(require_analyst_or_admin)]


@router.post(
    "",
    response_model=CaseResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Case number already exists"}},
)
def create_case_endpoint(
    payload: CaseCreateRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOrAdmin,
) -> CaseResponse:
    try:
        return create_case(db, payload, actor=current_user)
    except CaseConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("", response_model=CaseListResponse)
def list_cases_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOrAdmin,
    case_status: CaseStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> CaseListResponse:
    return list_cases(db, status_filter=case_status, limit=limit, offset=offset)


@router.get(
    "/{case_id}",
    response_model=CaseResponse,
    responses={404: {"description": "Case not found"}},
)
def get_case_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOrAdmin,
    case_id: int = Path(ge=1),
) -> CaseResponse:
    try:
        return case_to_response(get_case_or_raise(db, case_id))
    except CaseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
