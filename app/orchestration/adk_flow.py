import asyncio
import logging
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agents.base_agent import safe_error_message
from app.agents.human_review_agent import HumanReviewComplianceControl
from app.database.connection import SessionLocal
from app.orchestration.adk import build_fintrust_adk_coordinator
from app.orchestration.base import (
    BaseInvestigationOrchestrator,
    HumanApprovalApplicationService,
    OrchestrationExecutionStatus,
    OrchestrationFramework,
    OrchestrationInput,
    OrchestrationResponse,
    OrchestrationTraceEvent,
    evidence_references_from_report,
    human_review_validation_failure,
    load_latest_orchestration_response,
    new_run_reference,
    policy_citations_from_report,
    try_persist_orchestration_execution,
)
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    ComplaintIntakeResult,
    EvidenceRetrievalResult,
    HumanReviewInput,
    HumanReviewResult,
    PolicyRetrievalResult,
    ReportingResult,
    RiskAssessmentResult,
)

logger = logging.getLogger(__name__)


class ADKInvestigationOrchestrator(BaseInvestigationOrchestrator):
    """
    Independent Google ADK implementation using a sequential coordinator.

    ADK stops after the normalized report and human-review boundary. It has no approval
    action and no consequential decision node. Completion is only marked after the
    application-layer HumanApprovalApplicationService validates the analyst action.
    """

    framework = OrchestrationFramework.ADK
    app_name = "fintrust_fraud_investigation"
    user_id = "fintrust_investigation_system"

    def __init__(self, settings=None, *, session_service: InMemorySessionService | None = None) -> None:
        super().__init__(settings=settings)
        self.session_service = session_service or InMemorySessionService()
        self.approval_service = HumanApprovalApplicationService(settings=self.settings)

    def run(self, request: OrchestrationInput) -> OrchestrationResponse:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.arun(request))
        raise RuntimeError("ADKInvestigationOrchestrator.run() cannot be nested inside an active event loop; use arun()")

    async def arun(self, request: OrchestrationInput) -> OrchestrationResponse:
        request = OrchestrationInput.model_validate(request)
        run_reference = new_run_reference(self.framework, request.case_number)
        session_id = request.thread_id or f"case-{request.case_number}"
        events = []
        try:
            existing = await self.session_service.get_session(
                app_name=self.app_name,
                user_id=self.user_id,
                session_id=session_id,
            )
            if existing is not None:
                await self.session_service.delete_session(
                    app_name=self.app_name,
                    user_id=self.user_id,
                    session_id=session_id,
                )
            await self.session_service.create_session(
                app_name=self.app_name,
                user_id=self.user_id,
                session_id=session_id,
                state={
                    "investigation_request": request.model_dump(mode="json"),
                    "trace": [],
                },
            )
            coordinator = build_fintrust_adk_coordinator(self.settings)
            runner = Runner(
                agent=coordinator,
                app_name=self.app_name,
                session_service=self.session_service,
            )
            async for event in runner.run_async(
                user_id=self.user_id,
                session_id=session_id,
                new_message=types.Content(
                    role="user",
                    parts=[types.Part(text="Start the structured fraud investigation workflow.")],
                ),
            ):
                events.append(event)

            session = await self.session_service.get_session(
                app_name=self.app_name,
                user_id=self.user_id,
                session_id=session_id,
            )
            state = dict(session.state) if session is not None else {}
            response = self._response_from_state(
                request=request,
                state=state,
                events=events,
                run_reference=run_reference,
            )
        except Exception as exc:
            logger.exception("Google ADK investigation execution failed")
            response = self._exception_response(
                request=request,
                run_reference=run_reference,
                exc=exc,
            )

        persistence_error = try_persist_orchestration_execution(request=request, response=response)
        if persistence_error:
            response.errors.append(persistence_error)
            response.execution_details["persistence_error"] = persistence_error
        return response

    def resume_after_human_review(
        self,
        request: OrchestrationInput,
        review_input: HumanReviewInput,
        *,
        record_decision: bool = True,
        prior_response: OrchestrationResponse | None = None,
    ) -> OrchestrationResponse:
        request = OrchestrationInput.model_validate(request)
        run_reference = new_run_reference(self.framework, request.case_number)
        previous = load_latest_orchestration_response(
            framework=self.framework,
            request=request,
        )

        precheck_error = None
        if review_input.case_number != request.case_number:
            precheck_error = "human review case number does not match the orchestration case"
        elif (
            review_input.decision in HumanReviewComplianceControl.CONSEQUENTIAL_DECISIONS
            and not record_decision
        ):
            precheck_error = "consequential human decisions require durable recording before workflow completion"
        elif previous is None:
            precheck_error = "no persisted ADK human-review boundary exists for this thread"
        elif previous.status != OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW:
            precheck_error = "the persisted ADK investigation is not awaiting human review"

        if precheck_error is not None:
            approval = human_review_validation_failure(review_input, precheck_error)
            response = self._approval_failure_response(
                request=request,
                previous=previous,
                approval=approval,
                run_reference=run_reference,
            )
            response.execution_details["resume_precheck_failed"] = True
            persistence_error = try_persist_orchestration_execution(request=request, response=response)
            if persistence_error:
                response.errors.append(persistence_error)
                response.execution_details["persistence_error"] = persistence_error
            return response

        try:
            with SessionLocal() as session:
                approval = self.approval_service.authorize_action(
                    session,
                    review_input,
                    record_decision=record_decision,
                )
        except Exception as exc:
            logger.exception("ADK human approval application-layer validation failed")
            approval = HumanReviewResult(
                agent_name="human_review_compliance_control",
                case_number=review_input.case_number,
                status=AgentExecutionStatus.FAILED,
                errors=[safe_error_message(exc, self.settings)],
                decision_recorded=False,
                decision_reference=review_input.decision_reference,
                decision=review_input.decision.value,
                analyst_username=review_input.analyst_username,
                report_reference=review_input.report_reference,
                rationale_recorded=False,
                validation_only=False,
                autonomous_decision_made=False,
            )

        if not approval.errors and (
            approval.case_number != review_input.case_number
            or approval.decision != review_input.decision.value
            or approval.analyst_username != review_input.analyst_username
        ):
            approval = human_review_validation_failure(
                review_input,
                "human review validation result does not match the submitted analyst action",
            )

        if approval.status == AgentExecutionStatus.FAILED or approval.errors:
            response = self._approval_failure_response(
                request=request,
                previous=previous,
                approval=approval,
                run_reference=run_reference,
            )
        else:
            response = self._completed_response(
                request=request,
                previous=previous,
                approval=approval,
                run_reference=run_reference,
                record_decision=record_decision,
            )

        persistence_error = try_persist_orchestration_execution(request=request, response=response)
        if persistence_error:
            response.errors.append(persistence_error)
            response.execution_details["persistence_error"] = persistence_error
        return response

    def _response_from_state(
        self,
        *,
        request: OrchestrationInput,
        state: dict[str, Any],
        events: list[Any],
        run_reference: str,
    ) -> OrchestrationResponse:
        complaint = self._validate_optional(ComplaintIntakeResult, state.get("complaint_result"))
        evidence = self._validate_optional(EvidenceRetrievalResult, state.get("evidence_result"))
        risk = self._validate_optional(RiskAssessmentResult, state.get("risk_result"))
        policy = self._validate_optional(PolicyRetrievalResult, state.get("policy_result"))
        reporting = self._validate_optional(ReportingResult, state.get("reporting_result"))
        boundary = state.get("human_review_boundary") or {}
        report = reporting.report if reporting is not None else None

        errors = []
        for result in (complaint, evidence, risk, policy, reporting):
            if result is not None:
                errors.extend(result.errors)
        failed = any(
            result is not None and result.status == AgentExecutionStatus.FAILED
            for result in (complaint, evidence, risk, policy, reporting)
        )
        if failed or boundary.get("status") == AgentExecutionStatus.FAILED.value:
            status = OrchestrationExecutionStatus.FAILED
        elif boundary.get("status") == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW.value:
            status = OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW
        else:
            status = OrchestrationExecutionStatus.FAILED
            errors.append("ADK coordinator did not reach the human-review boundary")

        return OrchestrationResponse(
            framework=self.framework,
            case_number=request.case_number,
            thread_id=request.thread_id or f"case-{request.case_number}",
            status=status,
            run_reference=run_reference,
            complaint_result=complaint,
            evidence_result=evidence,
            risk_result=risk,
            policy_result=policy,
            reporting_result=reporting,
            normalized_report=report,
            human_review=None,
            human_review_required=True,
            autonomous_decision_made=False,
            evidence_references=evidence_references_from_report(report),
            policy_citations=policy_citations_from_report(report),
            trace=[
                OrchestrationTraceEvent.model_validate(item)
                for item in state.get("trace", [])
            ],
            execution_details={
                "adk_version_package": "google-adk",
                "coordinator": "fintrust_investigation_adk_coordinator",
                "orchestration_pattern": "sequential",
                "configured_gemini_model": self.settings.gemini_generation_model,
                "session_id": request.thread_id,
                "shared_context_keys": sorted(state.keys()),
                "adk_event_count": len(events),
                "adk_event_steps": [
                    {
                        "author": getattr(event, "author", None),
                        "output": getattr(event, "output", None),
                    }
                    for event in events
                ],
                "human_review_enforcement": "application_layer_only_no_adk_approval_tool",
                "session_store": "in-memory ADK runtime session; durable execution traces are in agent_runs",
            },
            errors=list(dict.fromkeys(errors)),
        )

    @staticmethod
    def _validate_optional(model_type, payload):
        if payload is None:
            return None
        return model_type.model_validate(payload)

    def _completed_response(
        self,
        *,
        request: OrchestrationInput,
        previous: OrchestrationResponse | None,
        approval: HumanReviewResult,
        run_reference: str,
        record_decision: bool,
    ) -> OrchestrationResponse:
        trace = list(previous.trace) if previous is not None else []
        trace.extend(
            [
                self.trace_event(
                    step="human_review_validation",
                    agent_name="human_review_compliance_control",
                    status=approval.status.value,
                    details={
                        "decision_reference": approval.decision_reference,
                        "decision_recorded": approval.decision_recorded,
                        "already_recorded": approval.already_recorded,
                        "validation_source": "HumanApprovalApplicationService",
                    },
                ),
                self.trace_event(
                    step="application_layer_completion",
                    agent_name="google_adk_orchestrator",
                    status=OrchestrationExecutionStatus.COMPLETED.value,
                    details={
                        "human_review_gate_passed": True,
                        "autonomous_decision_made": False,
                        "resume_mode": "application_layer_completion_after_adk_boundary",
                    },
                ),
            ]
        )
        return OrchestrationResponse(
            framework=self.framework,
            case_number=request.case_number,
            thread_id=request.thread_id or f"case-{request.case_number}",
            status=OrchestrationExecutionStatus.COMPLETED,
            run_reference=run_reference,
            complaint_result=previous.complaint_result if previous else None,
            evidence_result=previous.evidence_result if previous else None,
            risk_result=previous.risk_result if previous else None,
            policy_result=previous.policy_result if previous else None,
            reporting_result=previous.reporting_result if previous else None,
            normalized_report=previous.normalized_report if previous else None,
            human_review=approval,
            human_review_required=True,
            autonomous_decision_made=False,
            evidence_references=previous.evidence_references if previous else [],
            policy_citations=previous.policy_citations if previous else [],
            trace=trace,
            execution_details={
                **(previous.execution_details if previous else {}),
                "resume_mode": "application_layer_completion_after_adk_boundary",
                "record_decision_requested": record_decision,
                "adk_agent_bypassed_review_api": False,
            },
            errors=[],
        )

    def _approval_failure_response(
        self,
        *,
        request: OrchestrationInput,
        previous: OrchestrationResponse | None,
        approval: HumanReviewResult,
        run_reference: str,
    ) -> OrchestrationResponse:
        trace = list(previous.trace) if previous is not None else []
        trace.append(
            self.trace_event(
                step="human_review_validation",
                agent_name="human_review_compliance_control",
                status=AgentExecutionStatus.FAILED.value,
                details={"errors": approval.errors, "resume_attempt_rejected": True},
            )
        )
        return OrchestrationResponse(
            framework=self.framework,
            case_number=request.case_number,
            thread_id=request.thread_id or f"case-{request.case_number}",
            status=OrchestrationExecutionStatus.FAILED,
            run_reference=run_reference,
            complaint_result=previous.complaint_result if previous else None,
            evidence_result=previous.evidence_result if previous else None,
            risk_result=previous.risk_result if previous else None,
            policy_result=previous.policy_result if previous else None,
            reporting_result=previous.reporting_result if previous else None,
            normalized_report=previous.normalized_report if previous else None,
            human_review=approval,
            human_review_required=True,
            autonomous_decision_made=False,
            evidence_references=previous.evidence_references if previous else [],
            policy_citations=previous.policy_citations if previous else [],
            trace=trace,
            execution_details={
                **(previous.execution_details if previous else {}),
                "resume_attempt_rejected": True,
                "rejection_reason": "authorized analyst validation failed",
                "adk_agent_bypassed_review_api": False,
            },
            errors=list(dict.fromkeys([*(previous.errors if previous else []), *approval.errors])),
        )

    def _exception_response(
        self,
        *,
        request: OrchestrationInput,
        run_reference: str,
        exc: Exception,
    ) -> OrchestrationResponse:
        return OrchestrationResponse(
            framework=self.framework,
            case_number=request.case_number,
            thread_id=request.thread_id or f"case-{request.case_number}",
            status=OrchestrationExecutionStatus.FAILED,
            run_reference=run_reference,
            human_review_required=True,
            autonomous_decision_made=False,
            trace=[
                self.trace_event(
                    step="orchestration_exception",
                    agent_name="google_adk_orchestrator",
                    status=OrchestrationExecutionStatus.FAILED.value,
                    details={"error_type": type(exc).__name__},
                )
            ],
            execution_details={
                "coordinator": "fintrust_investigation_adk_coordinator",
                "exception_type": type(exc).__name__,
                "adk_agent_bypassed_review_api": False,
            },
            errors=[safe_error_message(exc, self.settings)],
        )
