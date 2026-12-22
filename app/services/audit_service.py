import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import ActorType, AuditLog, Case, User
from app.schemas.api_schema import AuditLogListResponse, AuditLogResponse


class AuditServiceError(RuntimeError):
    pass


class AuditCaseNotFoundError(AuditServiceError):
    pass


def record_audit(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None,
    actor_type: ActorType,
    actor_user: User | None = None,
    case: Case | None = None,
    details: dict[str, Any] | None = None,
    audit_reference: str | None = None,
) -> AuditLog:
    """Append one audit row in the caller's transaction; audit rows are never updated here."""
    row = AuditLog(
        audit_reference=audit_reference or f"AUD-{uuid.uuid4().hex[:40].upper()}",
        case=case,
        actor_user=actor_user,
        actor_type=actor_type,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    session.add(row)
    session.flush()
    return row


def audit_to_response(row: AuditLog) -> AuditLogResponse:
    return AuditLogResponse(
        id=row.id,
        audit_reference=row.audit_reference,
        case_id=row.case_id,
        actor_user_id=row.actor_user_id,
        actor_type=row.actor_type.value,
        action=row.action,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        details=dict(row.details or {}),
        created_at=row.created_at,
    )


def list_case_audit(
    session: Session,
    *,
    case_id: int,
    limit: int,
    offset: int,
) -> AuditLogListResponse:
    case = session.get(Case, case_id)
    if case is None:
        raise AuditCaseNotFoundError("Case was not found")
    base = select(AuditLog).where(AuditLog.case_id == case.id)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(
        base.order_by(AuditLog.created_at.asc(), AuditLog.id.asc()).limit(limit).offset(offset)
    ).all()
    return AuditLogListResponse(
        items=[audit_to_response(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
