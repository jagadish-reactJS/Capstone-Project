from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User
from app.schemas.api_schema import ReviewRequest, ReviewResponse
from app.security.authorization import require_analyst
from app.services.case_service import CaseNotFoundError
from app.services.investigation_service import (
    InvestigationConflictError,
    InvestigationValidationError,
    submit_human_review,
)

router = APIRouter(tags=["human review"])
AnalystOnly = Annotated[User, Depends(require_analyst)]


@router.post(
    "/cases/{case_id}/review",
    response_model=ReviewResponse,
    responses={
        400: {"description": "Review validation failed"},
        403: {"description": "Only an active analyst may record review decisions"},
        404: {"description": "Case not found"},
        409: {"description": "Duplicate decision or unavailable review boundary"},
    },
)
def review_case_endpoint(
    payload: ReviewRequest,
    db: Annotated[Session, Depends(get_db)],
    current_user: AnalystOnly,
    case_id: int = Path(ge=1),
) -> ReviewResponse:
    try:
        return submit_human_review(db, case_id=case_id, payload=payload, actor=current_user)
    except CaseNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvestigationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except InvestigationValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
