from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User
from app.schemas.api_schema import (
    InvestigationReportResponse,
    InvestigationStartRequest,
    InvestigationStartResponse,
)
from app.security.authorization import require_analyst_or_admin
from app.services.case_service import CaseNotFoundError
from app.services.investigation_service import (
    InvestigationConflictError,
    get_latest_investigation_report,
    start_investigation,
)

router = APIRouter(tags=["investigation"])
AnalystOrAdmin = Annotated[User, Depends(require_analyst_or_admin)]


@router.post(
    "/cases/{case_id}/investigate",
    response_model=InvestigationStartResponse,
    responses={
        404: {"description": "Case not found"},
        409: {"description": "Case state does not permit investigation"},
    },
)
def investigate_case_endpoint(
    payload: InvestigationStartRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOrAdmin,
    case_id: int = Path(ge=1),
) -> InvestigationStartResponse:
    try:
        return start_investigation(db, case_id=case_id, payload=payload, actor=current_user)
    except CaseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvestigationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/cases/{case_id}/report",
    response_model=InvestigationReportResponse,
    responses={404: {"description": "Report not found"}},
)
def get_case_report_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOrAdmin,
    case_id: int = Path(ge=1),
) -> InvestigationReportResponse:
    try:
        return get_latest_investigation_report(db, case_id=case_id)
    except CaseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
