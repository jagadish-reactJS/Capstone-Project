from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.models import User
from app.schemas.api_schema import DashboardSummaryResponse
from app.security.authorization import require_analyst_or_admin
from app.services.dashboard_service import get_dashboard_summary

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def dashboard_summary_endpoint(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_analyst_or_admin)],
) -> DashboardSummaryResponse:
    return get_dashboard_summary(db)
