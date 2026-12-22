from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import AnalystDecision, AuditLog, Case, CasePriority, CaseStatus
from app.schemas.api_schema import DashboardActivity, DashboardSummaryResponse


def get_dashboard_summary(session: Session) -> DashboardSummaryResponse:
    total_cases = session.scalar(select(func.count(Case.id))) or 0
    pending_statuses = [CaseStatus.OPEN, CaseStatus.TRIAGE, CaseStatus.INVESTIGATING]
    pending_investigations = session.scalar(
        select(func.count(Case.id)).where(Case.status.in_(pending_statuses))
    ) or 0
    high_priority_cases = session.scalar(
        select(func.count(Case.id)).where(
            Case.priority.in_([CasePriority.HIGH, CasePriority.CRITICAL]),
            Case.status != CaseStatus.CLOSED,
        )
    ) or 0
    completed_reviews = session.scalar(select(func.count(AnalystDecision.id))) or 0

    status_counts = {status.value: 0 for status in CaseStatus}
    for status_value, count in session.execute(
        select(Case.status, func.count(Case.id)).group_by(Case.status)
    ):
        status_counts[status_value.value] = count

    priority_counts = {priority.value: 0 for priority in CasePriority}
    for priority_value, count in session.execute(
        select(Case.priority, func.count(Case.id)).group_by(Case.priority)
    ):
        priority_counts[priority_value.value] = count

    audit_rows = session.scalars(
        select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(10)
    ).all()
    return DashboardSummaryResponse(
        total_cases=total_cases,
        pending_investigations=pending_investigations,
        high_priority_cases=high_priority_cases,
        completed_reviews=completed_reviews,
        cases_by_status=status_counts,
        cases_by_priority=priority_counts,
        recent_activities=[
            DashboardActivity(
                audit_reference=row.audit_reference,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                case_id=row.case_id,
                actor_type=row.actor_type.value,
                created_at=row.created_at,
            )
            for row in audit_rows
        ],
    )
