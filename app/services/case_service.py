import logging

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import ActorType, Case, CaseStatus, User, UserRole
from app.schemas.api_schema import CaseCreateRequest, CaseListResponse, CaseResponse
from app.services.audit_service import record_audit

logger = logging.getLogger(__name__)


class CaseServiceError(RuntimeError):
    pass


class CaseNotFoundError(CaseServiceError):
    pass


class CaseConflictError(CaseServiceError):
    pass


def case_to_response(case: Case) -> CaseResponse:
    return CaseResponse(
        id=case.id,
        case_number=case.case_number,
        customer_id=case.customer_id,
        assigned_analyst_id=case.assigned_analyst_id,
        status=case.status,
        priority=case.priority,
        title=case.title,
        description=case.description,
        complaint_text=case.complaint_text,
        primary_transaction_reference=case.primary_transaction_reference,
        customer_reported_location=case.customer_reported_location,
        risk_score=case.risk_score,
        opened_at=case.opened_at,
        closed_at=case.closed_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def create_case(
    session: Session,
    request: CaseCreateRequest,
    *,
    actor: User,
) -> CaseResponse:
    existing = session.scalar(select(Case).where(Case.case_number == request.case_number))
    if existing is not None:
        raise CaseConflictError("A case with this case_number already exists")

    case = Case(
        case_number=request.case_number,
        customer_id=request.customer_id,
        title=request.title,
        description=request.description,
        complaint_text=request.complaint_text,
        primary_transaction_reference=request.primary_transaction_reference,
        customer_reported_location=request.customer_reported_location,
        priority=request.priority,
        status=CaseStatus.OPEN,
        assigned_analyst=actor if actor.role == UserRole.ANALYST else None,
    )
    try:
        session.add(case)
        session.flush()
        record_audit(
            session,
            action="case_created",
            entity_type="case",
            entity_id=case.case_number,
            actor_type=ActorType.USER,
            actor_user=actor,
            case=case,
            details={
                "priority": case.priority.value,
                "customer_id_present": bool(case.customer_id),
            },
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        logger.info("Case creation conflict", extra={"case_number": request.case_number})
        raise CaseConflictError("A case with this case_number already exists") from exc
    except Exception:
        session.rollback()
        raise
    return case_to_response(case)


def list_cases(
    session: Session,
    *,
    status_filter: CaseStatus | None,
    limit: int,
    offset: int,
) -> CaseListResponse:
    base = select(Case)
    if status_filter is not None:
        base = base.where(Case.status == status_filter)
    total = session.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = session.scalars(
        base.order_by(Case.opened_at.desc(), Case.id.desc()).limit(limit).offset(offset)
    ).all()
    return CaseListResponse(
        items=[case_to_response(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_case_or_raise(session: Session, case_id: int) -> Case:
    case = session.get(Case, case_id)
    if case is None:
        raise CaseNotFoundError("Case was not found")
    return case
