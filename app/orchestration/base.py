import enum
import logging
import re
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.human_review_agent import HumanReviewComplianceControl
from app.config import Settings, get_settings
from app.database.connection import SessionLocal
from app.database.models import AgentRun, AgentRunStatus, Case
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    ComplaintIntakeResult,
    EvidenceRetrievalResult,
    HumanReviewInput,
    HumanReviewResult,
    NormalizedInvestigationReport,
    PolicyRetrievalResult,
    ReportingResult,
    RiskAssessmentResult,
)
from app.schemas.report_schema import PolicyCitation

logger = logging.getLogger(__name__)


class OrchestrationFramework(str, enum.Enum):
    LANGGRAPH = "langgraph"
    ADK = "adk"


class OrchestrationExecutionStatus(str, enum.Enum):
    AWAITING_HUMAN_REVIEW = "awaiting_human_review"
    COMPLETED = "completed"
    FAILED = "failed"


class OrchestrationInput(BaseModel):
    """Common case input accepted independently by both orchestration frameworks."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    case_number: str = Field(min_length=1, max_length=64)
    customer_id: str = Field(min_length=1, max_length=64)
    transaction_reference: str | None = Field(default=None, max_length=64)
    complaint_text: str = Field(min_length=1, max_length=10000)
    policy_question: str = Field(
        default=(
            "How should an unrecognized device with authentication not confirmed "
            "be reviewed in this fictional policy?"
        ),
        min_length=1,
        max_length=5000,
    )
    thread_id: str | None = Field(default=None, min_length=1, max_length=128)
    top_k: int = Field(default=3, ge=1, le=20)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("thread_id")
    @classmethod
    def validate_thread_id(cls, value: str | None) -> str | None:
        if value is None:
            return value
        if not re.fullmatch(r"[A-Za-z0-9_.:-]+", value):
            raise ValueError("thread_id may contain only letters, numbers, underscore, dot, colon, and hyphen")
        return value

    @model_validator(mode="after")
    def assign_stable_thread_id(self) -> "OrchestrationInput":
        if self.thread_id is None:
            self.thread_id = f"case-{self.case_number}"
        return self


class OrchestrationTraceEvent(BaseModel):
    """Small serializable trace event persisted for orchestration auditing."""

    model_config = ConfigDict(extra="ignore")

    framework: OrchestrationFramework
    step: str
    agent_name: str
    status: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    details: dict[str, Any] = Field(default_factory=dict)
    evidence_references: list[str] = Field(default_factory=list)


class OrchestrationResponse(BaseModel):
    """Common Pydantic response returned by both independent orchestration implementations."""

    model_config = ConfigDict(extra="ignore")

    framework: OrchestrationFramework
    case_number: str
    thread_id: str
    status: OrchestrationExecutionStatus
    run_reference: str
    complaint_result: ComplaintIntakeResult | None = None
    evidence_result: EvidenceRetrievalResult | None = None
    risk_result: RiskAssessmentResult | None = None
    policy_result: PolicyRetrievalResult | None = None
    reporting_result: ReportingResult | None = None
    normalized_report: NormalizedInvestigationReport | None = None
    human_review: HumanReviewResult | None = None
    human_review_required: bool = True
    autonomous_decision_made: bool = False
    evidence_references: list[str] = Field(default_factory=list)
    policy_citations: list[PolicyCitation] = Field(default_factory=list)
    trace: list[OrchestrationTraceEvent] = Field(default_factory=list)
    execution_details: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def parse_orchestration_framework(value: str | OrchestrationFramework) -> OrchestrationFramework:
    """Validate the public runtime framework selector."""
    if isinstance(value, OrchestrationFramework):
        return value
    try:
        return OrchestrationFramework(str(value).strip().lower())
    except ValueError as exc:
        raise ValueError("framework must be either 'langgraph' or 'adk'") from exc


def new_run_reference(framework: OrchestrationFramework, case_number: str) -> str:
    clean_case = re.sub(r"[^A-Z0-9]+", "-", case_number.upper()).strip("-")[:24]
    return f"ORCH-{framework.value.upper()}-{clean_case}-{uuid.uuid4().hex[:12]}"[:64]


def model_json(model: BaseModel | None) -> dict[str, Any] | None:
    return model.model_dump(mode="json") if model is not None else None


def evidence_references_from_report(report: NormalizedInvestigationReport | None) -> list[str]:
    if report is None:
        return []
    return sorted(dict.fromkeys(report.observed_evidence_references))


def policy_citations_from_report(report: NormalizedInvestigationReport | None) -> list[PolicyCitation]:
    if report is None or report.policy_answer is None:
        return []
    return list(report.policy_answer.citations)


class HumanApprovalApplicationService:
    """
    Application-layer human review boundary used by both orchestrators.

    The orchestrators call this service instead of making approval decisions themselves.
    In this capstone, authorization means the validated active analyst/investigator role
    implemented by HumanReviewComplianceControl. Production deployment still requires
    authentication, IAM, segregation-of-duties, and signed user actions.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.control = HumanReviewComplianceControl(settings=self.settings)

    def validate_action(
        self,
        session: Session,
        review_input: HumanReviewInput,
    ) -> HumanReviewResult:
        return self.control.validate_decision(session, review_input)

    def authorize_action(
        self,
        session: Session,
        review_input: HumanReviewInput,
        *,
        record_decision: bool = True,
    ) -> HumanReviewResult:
        validation = self.validate_action(session, review_input)
        if validation.errors:
            return validation
        if not record_decision:
            return validation
        return self.control.record_decision(session, review_input)


class BaseInvestigationOrchestrator(ABC):
    """Common synchronous interface implemented independently by each framework."""

    framework: ClassVar[OrchestrationFramework]

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @abstractmethod
    def run(self, request: OrchestrationInput) -> OrchestrationResponse:
        """Start an investigation and stop before consequential human action."""

    @abstractmethod
    def resume_after_human_review(
        self,
        request: OrchestrationInput,
        review_input: HumanReviewInput,
        *,
        record_decision: bool = True,
        prior_response: OrchestrationResponse | None = None,
    ) -> OrchestrationResponse:
        """Resume only after the application-layer human review validation succeeds."""

    def trace_event(
        self,
        *,
        step: str,
        agent_name: str,
        status: str,
        details: dict[str, Any] | None = None,
        evidence_references: list[str] | None = None,
    ) -> OrchestrationTraceEvent:
        return OrchestrationTraceEvent(
            framework=self.framework,
            step=step,
            agent_name=agent_name,
            status=status,
            details=details or {},
            evidence_references=evidence_references or [],
        )


def persist_orchestration_execution(
    *,
    request: OrchestrationInput,
    response: OrchestrationResponse,
) -> None:
    """Persist one execution trace row in the existing agent_runs table."""
    with SessionLocal() as session:
        case = session.scalar(select(Case).where(Case.case_number == request.case_number))
        if case is None:
            raise ValueError(f"Cannot persist orchestration run for unknown case {request.case_number}")

        agent_status = {
            OrchestrationExecutionStatus.COMPLETED: AgentRunStatus.COMPLETED,
            OrchestrationExecutionStatus.FAILED: AgentRunStatus.FAILED,
            OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW: AgentRunStatus.RUNNING,
        }[response.status]
        output_payload = response.model_dump(mode="json")
        row = AgentRun(
            run_reference=response.run_reference,
            case=case,
            agent_name=f"{response.framework.value}_orchestrator",
            status=agent_status,
            input_payload={
                "request": request.model_dump(mode="json"),
                "framework": response.framework.value,
                "thread_id": request.thread_id,
            },
            output_payload={
                "response": output_payload,
                "evidence_references": response.evidence_references,
                "trace": [event.model_dump(mode="json") for event in response.trace],
            },
            error_message="; ".join(response.errors) if response.errors else None,
            started_at=datetime.now(timezone.utc).replace(tzinfo=None),
            completed_at=(
                None
                if agent_status == AgentRunStatus.RUNNING
                else datetime.now(timezone.utc).replace(tzinfo=None)
            ),
        )
        session.add(row)
        session.commit()


def try_persist_orchestration_execution(
    *,
    request: OrchestrationInput,
    response: OrchestrationResponse,
) -> str | None:
    """Persist execution details without hiding the investigation result."""
    try:
        persist_orchestration_execution(request=request, response=response)
        return None
    except Exception as exc:
        logger.exception(
            "Orchestration execution persistence failed",
            extra={"framework": response.framework.value, "case_number": request.case_number},
        )
        return f"orchestration execution persistence failed: {type(exc).__name__}"


def human_review_validation_failure(
    review_input: HumanReviewInput,
    error: str,
) -> HumanReviewResult:
    """Build a non-recording human-review failure used before authorization is attempted."""
    return HumanReviewResult(
        agent_name="human_review_compliance_control",
        case_number=review_input.case_number,
        status=AgentExecutionStatus.FAILED,
        errors=[error],
        decision_recorded=False,
        decision_reference=review_input.decision_reference,
        decision=review_input.decision.value,
        analyst_username=review_input.analyst_username,
        report_reference=review_input.report_reference,
        rationale_recorded=False,
        validation_only=True,
        autonomous_decision_made=False,
    )


def load_latest_orchestration_response(
    *,
    framework: OrchestrationFramework,
    request: OrchestrationInput,
) -> OrchestrationResponse | None:
    """Load the newest persisted response for a stable framework/case/thread key."""
    with SessionLocal() as session:
        case = session.scalar(select(Case).where(Case.case_number == request.case_number))
        if case is None:
            return None
        rows = session.scalars(
            select(AgentRun)
            .where(
                AgentRun.case_id == case.id,
                AgentRun.agent_name == f"{framework.value}_orchestrator",
            )
            .order_by(AgentRun.id.desc())
        ).all()
    candidates: list[OrchestrationResponse] = []
    for row in rows:
        input_payload = row.input_payload or {}
        output_payload = row.output_payload or {}
        if input_payload.get("thread_id") != request.thread_id:
            continue
        response_payload = output_payload.get("response")
        if isinstance(response_payload, dict):
            try:
                candidates.append(OrchestrationResponse.model_validate(response_payload))
            except Exception:
                logger.warning(
                    "Persisted orchestration response could not be validated",
                    extra={"run_reference": row.run_reference},
                )
    for candidate in candidates:
        if candidate.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW:
            return candidate
        if candidate.status == OrchestrationExecutionStatus.COMPLETED:
            return candidate
        if candidate.status == OrchestrationExecutionStatus.FAILED and candidate.execution_details.get(
            "resume_attempt_rejected"
        ):
            continue
        return candidate
    return None


def get_orchestrator(
    framework: str | OrchestrationFramework,
    *,
    settings: Settings | None = None,
) -> BaseInvestigationOrchestrator:
    """Build the requested framework without either implementation invoking the other."""
    selected = parse_orchestration_framework(framework)
    if selected == OrchestrationFramework.LANGGRAPH:
        from app.orchestration.langgraph_flow import LangGraphInvestigationOrchestrator

        return LangGraphInvestigationOrchestrator(settings=settings)
    from app.orchestration.adk_flow import ADKInvestigationOrchestrator

    return ADKInvestigationOrchestrator(settings=settings)


def run_orchestration(
    request: OrchestrationInput,
    framework: str | OrchestrationFramework,
    *,
    settings: Settings | None = None,
) -> OrchestrationResponse:
    """Run one independent framework through the common orchestration interface."""
    return get_orchestrator(framework, settings=settings).run(request)


def resume_orchestration_after_human_review(
    request: OrchestrationInput,
    review_input: HumanReviewInput,
    framework: str | OrchestrationFramework,
    *,
    settings: Settings | None = None,
    record_decision: bool = True,
    prior_response: OrchestrationResponse | None = None,
) -> OrchestrationResponse:
    """Resume one independent framework through the common human-review interface."""
    return get_orchestrator(framework, settings=settings).resume_after_human_review(
        request,
        review_input,
        record_decision=record_decision,
        prior_response=prior_response,
    )
