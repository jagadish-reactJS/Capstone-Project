import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent, safe_error_message
from app.config import Settings, get_settings
from app.database.models import (
    ActorType,
    AnalystDecision,
    AuditLog,
    Case,
    DecisionType,
    InvestigationReport,
    User,
    UserRole,
)
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    HumanDecisionType,
    HumanReviewInput,
    HumanReviewResult,
)


class HumanReviewComplianceControl(BaseAgent):
    """
    Validate and record explicit human analyst decisions.

    This control has no method that autonomously approves, denies, or finalizes a
    consequential fraud outcome. It only records a decision supplied and attested
    by an authorized human analyst, after validation.
    """

    agent_name = "human_review_compliance_control"
    AUTHORIZED_DECISION_ROLES = {UserRole.ANALYST, UserRole.INVESTIGATOR}
    CONSEQUENTIAL_DECISIONS = {
        HumanDecisionType.FRAUD_CONFIRMED,
        HumanDecisionType.FALSE_POSITIVE,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self.settings = settings or get_settings()

    def validate_decision(
        self,
        session: Session,
        request: HumanReviewInput,
    ) -> HumanReviewResult:
        """Validate a proposed human decision without writing anything."""
        case, analyst, report, errors = self._validate(session, request)
        status = AgentExecutionStatus.FAILED if errors else AgentExecutionStatus.SUCCESS
        result = HumanReviewResult(
            agent_name=self.agent_name,
            case_number=request.case_number,
            status=status,
            errors=errors,
            decision_recorded=False,
            decision_reference=request.decision_reference,
            decision=request.decision.value,
            analyst_username=analyst.username if analyst is not None else request.analyst_username,
            report_reference=report.report_reference if report is not None else request.report_reference,
            rationale_recorded=False,
            validation_only=True,
            autonomous_decision_made=False,
        )
        self.log_result(
            status.value,
            validation_only=True,
            error_count=len(errors),
            consequential=request.decision in self.CONSEQUENTIAL_DECISIONS,
        )
        return result

    def record_decision(
        self,
        session: Session,
        request: HumanReviewInput,
    ) -> HumanReviewResult:
        """
        Validate and record an explicit human decision and its rationale.

        The supplied session is committed only after validation succeeds. If an error
        occurs, the transaction is rolled back and a structured failure is returned.
        """
        try:
            case, analyst, report, errors = self._validate(session, request)
            if errors:
                return HumanReviewResult(
                    agent_name=self.agent_name,
                    case_number=request.case_number,
                    status=AgentExecutionStatus.FAILED,
                    errors=errors,
                    decision_recorded=False,
                    decision_reference=request.decision_reference,
                    decision=request.decision.value,
                    analyst_username=request.analyst_username,
                    report_reference=request.report_reference,
                    rationale_recorded=False,
                    validation_only=False,
                    autonomous_decision_made=False,
                )

            assert case is not None and analyst is not None
            decision_reference = request.decision_reference or self._build_decision_reference(request)
            existing = session.scalar(
                select(AnalystDecision).where(
                    AnalystDecision.decision_reference == decision_reference
                )
            )
            if existing is not None:
                mismatched = self._existing_decision_mismatched(
                    existing,
                    case=case,
                    analyst=analyst,
                    report=report,
                    request=request,
                )
                if mismatched:
                    return HumanReviewResult(
                        agent_name=self.agent_name,
                        case_number=request.case_number,
                        status=AgentExecutionStatus.FAILED,
                        errors=["decision reference already exists with different decision content"],
                        decision_recorded=False,
                        decision_reference=decision_reference,
                        decision=request.decision.value,
                        analyst_username=request.analyst_username,
                        report_reference=request.report_reference,
                        rationale_recorded=False,
                        validation_only=False,
                        autonomous_decision_made=False,
                    )
                result = HumanReviewResult(
                    agent_name=self.agent_name,
                    case_number=request.case_number,
                    status=AgentExecutionStatus.SUCCESS,
                    warnings=["decision reference already existed; no duplicate was inserted"],
                    decision_recorded=False,
                    already_recorded=True,
                    decision_reference=existing.decision_reference,
                    decision=existing.decision.value,
                    analyst_username=analyst.username,
                    report_reference=report.report_reference if report is not None else None,
                    rationale_recorded=bool(existing.rationale),
                    validation_only=False,
                    autonomous_decision_made=False,
                    decided_at=existing.decided_at,
                )
                self.log_result(
                    result.status.value,
                    already_recorded=True,
                    decision_reference=existing.decision_reference,
                )
                return result

            decision_time = request.decided_at or datetime.now(timezone.utc).replace(tzinfo=None)
            decision_row = AnalystDecision(
                decision_reference=decision_reference,
                case=case,
                analyst=analyst,
                report=report,
                decision=DecisionType(request.decision.value),
                rationale=request.rationale,
                confidence=request.confidence,
                decided_at=decision_time,
            )
            session.add(decision_row)
            session.flush()

            audit_reference = f"AUD-{decision_reference}"[:64]
            session.add(
                AuditLog(
                    audit_reference=audit_reference,
                    case=case,
                    actor_user=analyst,
                    actor_type=ActorType.USER,
                    action="human_review_decision_recorded",
                    entity_type="analyst_decision",
                    entity_id=decision_reference,
                    details={
                        "decision": request.decision.value,
                        "report_reference": report.report_reference if report is not None else None,
                        "human_decision_confirmed": True,
                        "autonomous_decision_made": False,
                    },
                )
            )
            session.commit()

            result = HumanReviewResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=AgentExecutionStatus.SUCCESS,
                decision_recorded=True,
                decision_reference=decision_reference,
                decision=request.decision.value,
                analyst_username=analyst.username,
                report_reference=report.report_reference if report is not None else None,
                audit_reference=audit_reference,
                rationale_recorded=True,
                validation_only=False,
                autonomous_decision_made=False,
                decided_at=decision_time,
            )
            self.log_result(
                result.status.value,
                decision_recorded=True,
                decision_reference=decision_reference,
                consequential=request.decision in self.CONSEQUENTIAL_DECISIONS,
            )
            return result
        except Exception as exc:
            session.rollback()
            self.log_error(exc, case_number=request.case_number)
            return HumanReviewResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=AgentExecutionStatus.FAILED,
                errors=[safe_error_message(exc, self.settings)],
                decision_recorded=False,
                decision_reference=request.decision_reference,
                decision=request.decision.value,
                analyst_username=request.analyst_username,
                report_reference=request.report_reference,
                rationale_recorded=False,
                validation_only=False,
                autonomous_decision_made=False,
            )

    def _validate(
        self,
        session: Session,
        request: HumanReviewInput,
    ) -> tuple[Case | None, User | None, InvestigationReport | None, list[str]]:
        errors: list[str] = []
        case = session.scalar(select(Case).where(Case.case_number == request.case_number))
        if case is None:
            errors.append("case was not found")

        analyst = session.scalar(select(User).where(User.username == request.analyst_username))
        if analyst is None:
            errors.append("analyst was not found")
        else:
            if not analyst.is_active:
                errors.append("analyst account is inactive")
            if analyst.role not in self.AUTHORIZED_DECISION_ROLES:
                errors.append("user role is not authorized to record analyst decisions")

        report = None
        if request.report_reference:
            report = session.scalar(
                select(InvestigationReport).where(
                    InvestigationReport.report_reference == request.report_reference
                )
            )
            if report is None:
                errors.append("referenced investigation report was not found")
            elif case is not None and report.case_id != case.id:
                errors.append("referenced investigation report belongs to a different case")

        if case is not None and analyst is not None:
            decision_reference = request.decision_reference or self._build_decision_reference(request)
            existing = session.scalar(
                select(AnalystDecision).where(
                    AnalystDecision.decision_reference == decision_reference
                )
            )
            if existing is not None and self._existing_decision_mismatched(
                existing,
                case=case,
                analyst=analyst,
                report=report,
                request=request,
            ):
                errors.append("decision reference already exists with different decision content")

        if request.decision in self.CONSEQUENTIAL_DECISIONS:
            if request.decision_source != "human_analyst" or not request.human_decision_confirmed:
                errors.append(
                    "consequential decisions require explicit authorized human provenance"
                )
            if not request.report_reference:
                errors.append(
                    "consequential decisions must reference an investigation report"
                )

        return case, analyst, report, errors

    @staticmethod
    def _existing_decision_mismatched(
        existing: AnalystDecision,
        *,
        case: Case,
        analyst: User,
        report: InvestigationReport | None,
        request: HumanReviewInput,
    ) -> bool:
        request_report_id = report.id if report is not None else None
        return (
            existing.case_id != case.id
            or existing.analyst_id != analyst.id
            or existing.report_id != request_report_id
            or existing.decision.value != request.decision.value
            or existing.rationale != request.rationale
            or existing.confidence != request.confidence
        )

    @staticmethod
    def _build_decision_reference(request: HumanReviewInput) -> str:
        raw = (
            f"DEC-{request.case_number}-{request.analyst_username}-{request.decision.value}"
        ).upper()
        normalized = re.sub(r"[^A-Z0-9]+", "-", raw).strip("-")
        return normalized[:64]
