import json
import logging
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.database.models import (
    ActorType,
    AgentRun,
    AgentRunStatus,
    Case,
    CaseStatus,
    InvestigationReport,
    ReportStatus,
    ReportType,
    User,
)
from app.orchestration.base import (
    OrchestrationExecutionStatus,
    OrchestrationFramework,
    OrchestrationInput,
    OrchestrationResponse,
    resume_orchestration_after_human_review,
    run_orchestration,
)
from app.schemas.agent_schema import HumanDecisionType, HumanReviewInput, NormalizedInvestigationReport
from app.schemas.api_schema import (
    InvestigationReportResponse,
    InvestigationStartRequest,
    InvestigationStartResponse,
    ReviewRequest,
    ReviewResponse,
)
from app.services.audit_service import record_audit
from app.services.case_service import CaseNotFoundError, get_case_or_raise

logger = logging.getLogger(__name__)


class InvestigationServiceError(RuntimeError):
    pass


class InvestigationConflictError(InvestigationServiceError):
    pass


class InvestigationValidationError(InvestigationServiceError):
    pass


def _orchestrator_names() -> list[str]:
    return [f"{framework.value}_orchestrator" for framework in OrchestrationFramework]


def _clean_reference(value: str, maximum: int = 48) -> str:
    return re.sub(r"[^A-Z0-9]+", "-", value.upper()).strip("-")[:maximum]


def persist_normalized_report(
    session: Session,
    *,
    case: Case,
    actor: User,
    response: OrchestrationResponse,
) -> str | None:
    """Persist a normalized orchestration report as an investigation-report row."""
    if response.normalized_report is None:
        return None
    with SessionLocal() as lookup_session:
        agent_run_id = lookup_session.scalar(
            select(AgentRun.id).where(AgentRun.run_reference == response.run_reference)
        )
    report_reference = (
        f"RPT-{_clean_reference(case.case_number, 24)}-{uuid.uuid4().hex[:12].upper()}"
    )[:64]
    normalized_json = response.normalized_report.model_dump(mode="json")
    row = InvestigationReport(
        report_reference=report_reference,
        case=case,
        agent_run_id=agent_run_id,
        created_by_user=actor,
        report_type=ReportType.INTERIM,
        status=ReportStatus.UNDER_REVIEW,
        title=response.normalized_report.title[:255],
        summary=response.normalized_report.summary,
        content=json.dumps(normalized_json, sort_keys=True),
        recommendations=list(response.normalized_report.recommendations),
        confidence=None,
    )
    session.add(row)
    session.flush()
    return report_reference


def start_investigation(
    session: Session,
    *,
    case_id: int,
    payload: InvestigationStartRequest,
    actor: User,
) -> InvestigationStartResponse:
    case = get_case_or_raise(session, case_id)
    if case.status == CaseStatus.CLOSED:
        raise InvestigationConflictError("A closed case cannot be investigated again")

    orchestration_input = OrchestrationInput(
        case_number=case.case_number,
        customer_id=case.customer_id,
        transaction_reference=payload.transaction_reference,
        complaint_text=payload.complaint_text,
        policy_question=payload.policy_question,
        thread_id=payload.thread_id,
        top_k=payload.top_k,
        min_similarity=payload.min_similarity,
        metadata={"api_case_id": case.id, "initiated_by": actor.username},
    )
    response = run_orchestration(orchestration_input, payload.framework)

    report_reference = persist_normalized_report(
        session,
        case=case,
        actor=actor,
        response=response,
    )
    if response.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW:
        case.status = CaseStatus.INVESTIGATING
    record_audit(
        session,
        action="investigation_started",
        entity_type="agent_run",
        entity_id=response.run_reference,
        actor_type=ActorType.USER,
        actor_user=actor,
        case=case,
        details={
            "framework": response.framework.value,
            "orchestration_status": response.status.value,
            "report_reference": report_reference,
            "human_review_required": response.human_review_required,
            "autonomous_decision_made": False,
        },
    )
    session.commit()

    return InvestigationStartResponse(
        case_id=case.id,
        case_number=case.case_number,
        framework=response.framework,
        status=response.status.value,
        run_reference=response.run_reference,
        report_reference=report_reference,
        human_review_required=response.human_review_required,
        autonomous_decision_made=response.autonomous_decision_made,
        errors=response.errors,
        evidence_references=response.evidence_references,
        orchestration=response,
    )


def _latest_orchestration_runs(session: Session, case: Case) -> list[AgentRun]:
    return session.scalars(
        select(AgentRun)
        .where(
            AgentRun.case_id == case.id,
            AgentRun.agent_name.in_(_orchestrator_names()),
        )
        .order_by(AgentRun.id.desc())
    ).all()


def get_latest_investigation_report(
    session: Session,
    *,
    case_id: int,
) -> InvestigationReportResponse:
    case = get_case_or_raise(session, case_id)
    for run in _latest_orchestration_runs(session, case):
        output_payload = run.output_payload or {}
        response_payload = output_payload.get("response")
        if not isinstance(response_payload, dict):
            continue
        execution_details = response_payload.get("execution_details") or {}
        if execution_details.get("resume_attempt_rejected") or execution_details.get("resume_precheck_failed"):
            continue
        normalized_payload = response_payload.get("normalized_report")
        if not isinstance(normalized_payload, dict):
            continue
        try:
            normalized = NormalizedInvestigationReport.model_validate(normalized_payload)
        except Exception:
            logger.warning(
                "Persisted normalized report failed validation",
                extra={"run_reference": run.run_reference},
            )
            continue
        report_row = session.scalar(
            select(InvestigationReport)
            .where(InvestigationReport.agent_run_id == run.id)
            .order_by(InvestigationReport.id.desc())
        )
        if report_row is None:
            report_row = session.scalar(
                select(InvestigationReport)
                .where(InvestigationReport.case_id == case.id)
                .order_by(InvestigationReport.id.desc())
            )
        framework = (run.input_payload or {}).get("framework")
        return InvestigationReportResponse(
            case_id=case.id,
            case_number=case.case_number,
            report_reference=report_row.report_reference if report_row is not None else None,
            agent_run_reference=run.run_reference,
            framework=framework if isinstance(framework, str) else None,
            status=response_payload.get("status") if isinstance(response_payload.get("status"), str) else None,
            report=normalized,
            generated_at=normalized.generated_at,
            final_fraud_verdict=normalized.final_fraud_verdict,
        )
    raise CaseNotFoundError("No orchestration investigation report exists for this case")


def _latest_orchestration_request(
    session: Session,
    *,
    case: Case,
    framework: OrchestrationFramework | None,
) -> tuple[OrchestrationFramework, OrchestrationInput, AgentRun] | None:
    for run in _latest_orchestration_runs(session, case):
        input_payload = run.input_payload or {}
        request_payload = input_payload.get("request")
        run_framework_text = input_payload.get("framework")
        try:
            run_framework = OrchestrationFramework(str(run_framework_text))
        except ValueError:
            continue
        if framework is not None and run_framework != framework:
            continue
        if run.status == AgentRunStatus.FAILED:
            response_payload = (run.output_payload or {}).get("response") or {}
            execution_details = response_payload.get("execution_details") or {}
            if execution_details.get("resume_attempt_rejected") or execution_details.get("resume_precheck_failed"):
                continue
            return None
        if run.status != AgentRunStatus.RUNNING:
            if framework is not None:
                return None
            continue
        if not isinstance(request_payload, dict):
            return None
        try:
            request = OrchestrationInput.model_validate(request_payload)
        except Exception:
            return None
        return run_framework, request, run
    return None


def _latest_report_reference(session: Session, case: Case) -> str | None:
    report = session.scalar(
        select(InvestigationReport)
        .where(InvestigationReport.case_id == case.id)
        .order_by(InvestigationReport.id.desc())
    )
    return report.report_reference if report is not None else None


def submit_human_review(
    session: Session,
    *,
    case_id: int,
    payload: ReviewRequest,
    actor: User,
) -> ReviewResponse:
    case = get_case_or_raise(session, case_id)
    if case.status == CaseStatus.CLOSED:
        raise InvestigationConflictError("A closed case cannot accept another review decision")
    if case.status not in {
        CaseStatus.OPEN,
        CaseStatus.TRIAGE,
        CaseStatus.INVESTIGATING,
        CaseStatus.ESCALATED,
    }:
        raise InvestigationConflictError("The case status does not permit human review")

    pending = _latest_orchestration_request(session, case=case, framework=payload.framework)
    if pending is None:
        raise InvestigationConflictError(
            "No pending orchestration human-review boundary exists for the requested framework"
        )
    framework, orchestration_input, _pending_run = pending

    report_reference = payload.report_reference or _latest_report_reference(session, case)
    review_input = HumanReviewInput(
        case_number=case.case_number,
        analyst_username=actor.username,
        decision=payload.decision,
        rationale=payload.rationale,
        confidence=payload.confidence,
        report_reference=report_reference,
        decision_reference=payload.decision_reference,
        human_decision_confirmed=payload.human_decision_confirmed,
    )
    response = resume_orchestration_after_human_review(
        orchestration_input,
        review_input,
        framework,
        record_decision=True,
    )

    if response.status == OrchestrationExecutionStatus.FAILED or response.errors:
        detail = "; ".join(response.errors[:3]) or "Human review validation failed"
        record_audit(
            session,
            action="human_review_rejected",
            entity_type="case",
            entity_id=case.case_number,
            actor_type=ActorType.USER,
            actor_user=actor,
            case=case,
            details={
                "framework": framework.value,
                "decision": payload.decision.value,
                "error_count": len(response.errors),
                "autonomous_decision_made": False,
            },
        )
        session.commit()
        lowered = detail.lower()
        if any(term in lowered for term in ("already", "no pending", "repeat", "different decision content")):
            raise InvestigationConflictError(detail)
        raise InvestigationValidationError(detail)

    review = response.human_review
    if review is None:
        raise InvestigationValidationError("The orchestration response did not include human-review validation")

    if payload.decision == HumanDecisionType.ESCALATED:
        case.status = CaseStatus.ESCALATED
    record_audit(
        session,
        action="human_review_submitted_through_api",
        entity_type="analyst_decision",
        entity_id=review.decision_reference,
        actor_type=ActorType.USER,
        actor_user=actor,
        case=case,
        details={
            "framework": framework.value,
            "decision": payload.decision.value,
            "decision_recorded": review.decision_recorded,
            "already_recorded": review.already_recorded,
            "autonomous_decision_made": False,
        },
    )
    session.commit()
    return ReviewResponse(
        case_id=case.id,
        case_number=case.case_number,
        review=review,
        orchestration=response,
        autonomous_decision_made=False,
    )
