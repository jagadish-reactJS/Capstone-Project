from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User, UserRole
from app.schemas.api_schema import AuditLogListResponse
from app.security.authorization import require_audit_viewer
from app.services.audit_service import AuditCaseNotFoundError, list_case_audit
from app.services.case_service import CaseNotFoundError, get_case_or_raise

router = APIRouter(tags=["audit"])
AuditViewer = Annotated[User, Depends(require_audit_viewer)]


@router.get(
    "/cases/{case_id}/audit",
    response_model=AuditLogListResponse,
    responses={
        403: {"description": "Audit access denied"},
        404: {"description": "Case not found"},
    },
)
def get_case_audit_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: AuditViewer,
    case_id: int = Path(ge=1),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> AuditLogListResponse:
    try:
        case = get_case_or_raise(db, case_id)
        if current_user.role == UserRole.ANALYST and case.assigned_analyst_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Analysts may view audit records only for cases assigned to them",
            )
        return list_case_audit(db, case_id=case_id, limit=limit, offset=offset)
    except (AuditCaseNotFoundError, CaseNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
