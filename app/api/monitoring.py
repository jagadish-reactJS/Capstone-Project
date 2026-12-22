from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User
from app.schemas.api_schema import AgentRunListResponse, OrchestrationComparisonResponse
from app.security.authorization import require_analyst_or_admin
from app.services.case_service import CaseNotFoundError
from app.services.monitoring_service import compare_case_orchestrations, list_case_agent_runs

router = APIRouter(tags=["monitoring"])
AnalystOrAdmin = Annotated[User, Depends(require_analyst_or_admin)]


@router.get(
    "/cases/{case_id}/agent-runs",
    response_model=AgentRunListResponse,
    responses={404: {"description": "Case not found"}},
)
def list_agent_runs_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOrAdmin,
    case_id: int = Path(ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> AgentRunListResponse:
    try:
        return list_case_agent_runs(db, case_id=case_id, limit=limit, offset=offset)
    except CaseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/cases/{case_id}/orchestration-comparison",
    response_model=OrchestrationComparisonResponse,
    responses={404: {"description": "Case not found"}},
)
def compare_orchestrations_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOrAdmin,
    case_id: int = Path(ge=1),
) -> OrchestrationComparisonResponse:
    try:
        return compare_case_orchestrations(db, case_id=case_id)
    except CaseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
