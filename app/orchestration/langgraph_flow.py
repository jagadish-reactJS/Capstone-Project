import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, TypedDict

import pymysql
from sqlalchemy import select
from langgraph.checkpoint.mysql.pymysql import PyMySQLSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy.engine.url import make_url

from app.agents.base_agent import safe_error_message
from app.agents.complaint_agent import ComplaintIntakeAgent
from app.agents.human_review_agent import HumanReviewComplianceControl
from app.agents.policy_agent import BankingPolicyRetrievalAgent
from app.agents.reporting_agent import ReportingRecommendationAgent
from app.agents.risk_agent import RiskIndicatorCustomerHistoryAgent
from app.agents.transaction_agent import TransactionDeviceEvidenceAgent
from app.database.connection import SessionLocal
from app.database.models import AnalystDecision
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
    model_json,
    new_run_reference,
    policy_citations_from_report,
    try_persist_orchestration_execution,
)
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    ComplaintIntakeResult,
    EvidenceRetrievalInput,
    EvidenceRetrievalResult,
    HumanReviewInput,
    HumanReviewResult,
    PolicyRetrievalInput,
    PolicyRetrievalResult,
    ReportingInput,
    ReportingResult,
    RiskAssessmentInput,
    RiskAssessmentResult,
)
from app.schemas.case_schema import ComplaintExtractionRequest

logger = logging.getLogger(__name__)


class CollationCompatiblePyMySQLSaver(PyMySQLSaver):
    """PyMySQLSaver with an explicit collation for MySQL 8 JSON_TABLE channel joins."""

    @staticmethod
    def _select_sql(where: str) -> str:
        return PyMySQLSaver._select_sql(where).replace(
            "channel VARCHAR(150) CHARACTER SET utf8mb4 PATH",
            "channel VARCHAR(150) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci PATH",
        )


class InvestigationState(TypedDict, total=False):
    """Typed LangGraph state for one fraud-investigation workflow execution."""

    case_number: str
    customer_id: str
    transaction_reference: str | None
    complaint_text: str
    policy_question: str
    top_k: int
    min_similarity: float | None
    complaint_result: dict[str, Any] | None
    evidence_result: dict[str, Any] | None
    risk_result: dict[str, Any] | None
    policy_result: dict[str, Any] | None
    reporting_result: dict[str, Any] | None
    human_review_result: dict[str, Any] | None
    execution_status: str
    failure_reason: str | None
    trace: list[dict[str, Any]]


class LangGraphInvestigationOrchestrator(BaseInvestigationOrchestrator):
    """
    Independent LangGraph implementation of the investigation workflow.

    The graph uses MySQL-backed checkpoints, a stable thread identifier, explicit
    transitions, conditional failure routing, and a framework interrupt before the
    workflow can complete after human review.
    """

    framework = OrchestrationFramework.LANGGRAPH
    checkpoint_namespace = ""

    def __init__(self, settings=None) -> None:
        super().__init__(settings=settings)
        self.approval_service = HumanApprovalApplicationService(settings=self.settings)

    def run(self, request: OrchestrationInput) -> OrchestrationResponse:
        request = OrchestrationInput.model_validate(request)
        run_reference = new_run_reference(self.framework, request.case_number)
        state = self._initial_state(request)
        config = self._config(request)
        try:
            with self._mysql_checkpointer() as checkpointer:
                graph = self._build_graph().compile(checkpointer=checkpointer)
                graph.invoke(state, config)
                snapshot = graph.get_state(config)
            response = self._response_from_snapshot(
                request=request,
                snapshot=snapshot,
                run_reference=run_reference,
            )
        except Exception as exc:
            logger.exception("LangGraph investigation execution failed")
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
        config = self._config(request)
        previous = prior_response or load_latest_orchestration_response(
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
        else:
            try:
                with self._mysql_checkpointer() as checkpointer:
                    graph = self._build_graph().compile(checkpointer=checkpointer)
                    pending_snapshot = graph.get_state(config)
                pending_interrupt = "human_review_gate" in list(pending_snapshot.next or []) or bool(
                    getattr(pending_snapshot, "interrupts", [])
                )
                if not pending_interrupt:
                    precheck_error = "no pending LangGraph human-review interrupt exists for this thread"
                elif (pending_snapshot.values or {}).get("case_number") != request.case_number:
                    precheck_error = "pending LangGraph checkpoint belongs to a different case"
            except Exception as exc:
                logger.exception("LangGraph human-review checkpoint precheck failed")
                precheck_error = f"human-review checkpoint precheck failed: {type(exc).__name__}"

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
            return response

        try:
            with SessionLocal() as session:
                approval = self.approval_service.authorize_action(
                    session,
                    review_input,
                    record_decision=record_decision,
                )
        except Exception as exc:
            logger.exception("Human approval application-layer validation failed")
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

        if approval.status == AgentExecutionStatus.FAILED or approval.errors:
            response = self._approval_failure_response(
                request=request,
                previous=previous,
                approval=approval,
                run_reference=run_reference,
            )
            persistence_error = try_persist_orchestration_execution(request=request, response=response)
            if persistence_error:
                response.errors.append(persistence_error)
            return response

        resume_payload = {
            "application_layer_validated": True,
            "application_layer": "HumanApprovalApplicationService",
            "validated_at": datetime.now(timezone.utc).isoformat(),
            "review_input": review_input.model_dump(mode="json"),
            "human_review_result": approval.model_dump(mode="json"),
        }
        try:
            with self._mysql_checkpointer() as checkpointer:
                graph = self._build_graph().compile(checkpointer=checkpointer)
                graph.invoke(Command(resume=resume_payload), config)
                snapshot = graph.get_state(config)
            response = self._response_from_snapshot(
                request=request,
                snapshot=snapshot,
                run_reference=run_reference,
            )
        except Exception as exc:
            logger.exception("LangGraph human-review resume failed")
            response = self._exception_response(
                request=request,
                run_reference=run_reference,
                exc=exc,
                previous=previous,
                approval=approval,
            )

        persistence_error = try_persist_orchestration_execution(request=request, response=response)
        if persistence_error:
            response.errors.append(persistence_error)
            response.execution_details["persistence_error"] = persistence_error
        return response

    @staticmethod
    def _initial_state(request: OrchestrationInput) -> InvestigationState:
        return {
            "case_number": request.case_number,
            "customer_id": request.customer_id,
            "transaction_reference": request.transaction_reference,
            "complaint_text": request.complaint_text,
            "policy_question": request.policy_question,
            "top_k": request.top_k,
            "min_similarity": request.min_similarity,
            "complaint_result": None,
            "evidence_result": None,
            "risk_result": None,
            "policy_result": None,
            "reporting_result": None,
            "human_review_result": None,
            "execution_status": "running",
            "failure_reason": None,
            "trace": [],
        }

    def _config(self, request: OrchestrationInput) -> dict[str, dict[str, str]]:
        return {
            "configurable": {
                "thread_id": request.thread_id or f"case-{request.case_number}",
            }
        }

    @contextmanager
    def _mysql_checkpointer(self):
        """Open a supported PyMySQLSaver using the configured application database."""
        url = make_url(self.settings.sqlalchemy_database_uri)
        connection = pymysql.connect(
            host=url.host or self.settings.mysql_host,
            port=url.port or self.settings.mysql_port,
            user=url.username or self.settings.mysql_user,
            password=url.password or "",
            database=url.database or self.settings.mysql_database,
            autocommit=True,
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
            connect_timeout=self.settings.database_connect_timeout,
        )
        try:
            saver = CollationCompatiblePyMySQLSaver(connection)
            saver.setup()
            yield saver
        finally:
            connection.close()

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(InvestigationState)
        graph.add_node("complaint_intake", self._complaint_node)
        graph.add_node("transaction_device_evidence", self._evidence_node)
        graph.add_node("risk_customer_history", self._risk_node)
        graph.add_node("banking_policy_retrieval", self._policy_node)
        graph.add_node("reporting_recommendation", self._reporting_node)
        graph.add_node("human_review_gate", self._human_review_gate_node)
        graph.add_node("finalize_investigation", self._finalize_node)
        graph.add_node("failure", self._failure_node)

        graph.add_edge(START, "complaint_intake")
        self._add_stage_transition(graph, "complaint_intake", "complaint_result", "transaction_device_evidence")
        self._add_stage_transition(graph, "transaction_device_evidence", "evidence_result", "risk_customer_history")
        self._add_stage_transition(graph, "risk_customer_history", "risk_result", "banking_policy_retrieval")
        self._add_stage_transition(graph, "banking_policy_retrieval", "policy_result", "reporting_recommendation")
        self._add_stage_transition(graph, "reporting_recommendation", "reporting_result", "human_review_gate")
        graph.add_conditional_edges(
            "human_review_gate",
            self._route_after_human_gate,
            {"continue": "finalize_investigation", "failure": "failure"},
        )
        graph.add_edge("finalize_investigation", END)
        graph.add_edge("failure", END)
        return graph

    @staticmethod
    def _add_stage_transition(graph: StateGraph, source: str, result_key: str, destination: str) -> None:
        def route(state: InvestigationState) -> str:
            result = state.get(result_key) or {}
            if result.get("status") == AgentExecutionStatus.FAILED.value or not result:
                return "failure"
            return "continue"

        graph.add_conditional_edges(source, route, {"continue": destination, "failure": "failure"})

    @staticmethod
    def _route_after_human_gate(state: InvestigationState) -> str:
        if state.get("execution_status") == OrchestrationExecutionStatus.FAILED.value:
            return "failure"
        return "continue"

    def _append_trace(
        self,
        state: InvestigationState,
        *,
        step: str,
        agent_name: str,
        status: str,
        details: dict[str, Any] | None = None,
        evidence_references: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        event = self.trace_event(
            step=step,
            agent_name=agent_name,
            status=status,
            details=details,
            evidence_references=evidence_references,
        )
        return [*list(state.get("trace") or []), event.model_dump(mode="json")]

    def _complaint_node(self, state: InvestigationState) -> dict[str, Any]:
        result = ComplaintIntakeAgent(settings=self.settings).run(
            ComplaintExtractionRequest(
                complaint_text=state["complaint_text"],
                case_number=state["case_number"],
                customer_id=state["customer_id"],
                transaction_reference=state.get("transaction_reference"),
            )
        )
        extraction = result.extraction
        return {
            "complaint_result": model_json(result),
            "trace": self._append_trace(
                state,
                step="complaint_intake",
                agent_name=result.agent_name,
                status=result.status.value,
                details={
                    "allegation_category": extraction.allegation_category.value if extraction else None,
                    "missing_information_count": len(extraction.missing_information) if extraction else 0,
                },
            ),
        }

    def _evidence_node(self, state: InvestigationState) -> dict[str, Any]:
        with SessionLocal() as session:
            result = TransactionDeviceEvidenceAgent(settings=self.settings).run(
                session,
                EvidenceRetrievalInput(
                    case_number=state["case_number"],
                    transaction_reference=state.get("transaction_reference"),
                ),
            )
        bundle = result.evidence_bundle
        references = [record.evidence_reference for record in bundle.evidence_records] if bundle else []
        return {
            "evidence_result": model_json(result),
            "trace": self._append_trace(
                state,
                step="transaction_device_evidence",
                agent_name=result.agent_name,
                status=result.status.value,
                details={
                    "transaction_present": bundle.transaction is not None if bundle else False,
                    "device_present": bundle.device is not None if bundle else False,
                    "missing_evidence": bundle.missing_evidence if bundle else [],
                },
                evidence_references=references,
            ),
        }

    def _risk_node(self, state: InvestigationState) -> dict[str, Any]:
        complaint_result = ComplaintIntakeResult.model_validate(state["complaint_result"])
        evidence_result = EvidenceRetrievalResult.model_validate(state["evidence_result"])
        with SessionLocal() as session:
            result = RiskIndicatorCustomerHistoryAgent(settings=self.settings).run(
                RiskAssessmentInput(
                    case_number=state["case_number"],
                    customer_id=state["customer_id"],
                    extraction=complaint_result.extraction,
                    evidence_bundle=evidence_result.evidence_bundle,
                ),
                session=session,
            )
        return {
            "risk_result": model_json(result),
            "trace": self._append_trace(
                state,
                step="risk_customer_history",
                agent_name=result.agent_name,
                status=result.status.value,
                details={
                    "indicator_codes": [indicator.code for indicator in result.indicators],
                    "final_fraud_verdict": result.final_fraud_verdict,
                },
                evidence_references=sorted(
                    {
                        reference
                        for indicator in result.indicators
                        for reference in indicator.source_evidence_references
                    }
                ),
            ),
        }

    def _policy_node(self, state: InvestigationState) -> dict[str, Any]:
        with SessionLocal() as session:
            result = BankingPolicyRetrievalAgent(settings=self.settings).run(
                session,
                PolicyRetrievalInput(
                    case_number=state["case_number"],
                    question=state["policy_question"],
                    top_k=state.get("top_k") or 3,
                    min_similarity=state.get("min_similarity"),
                ),
            )
        citations = result.rag_answer.citations if result.rag_answer else []
        return {
            "policy_result": model_json(result),
            "trace": self._append_trace(
                state,
                step="banking_policy_retrieval",
                agent_name=result.agent_name,
                status=result.status.value,
                details={
                    "abstained": result.abstained,
                    "citation_count": len(citations),
                    "citation_chunk_ids": [citation.chunk_id for citation in citations],
                },
            ),
        }

    def _reporting_node(self, state: InvestigationState) -> dict[str, Any]:
        result = ReportingRecommendationAgent(settings=self.settings).run(
            ReportingInput(
                case_number=state["case_number"],
                customer_id=state["customer_id"],
                complaint_result=ComplaintIntakeResult.model_validate(state["complaint_result"]),
                evidence_result=EvidenceRetrievalResult.model_validate(state["evidence_result"]),
                risk_result=RiskAssessmentResult.model_validate(state["risk_result"]),
                policy_result=PolicyRetrievalResult.model_validate(state["policy_result"]),
            )
        )
        report = result.report
        return {
            "reporting_result": model_json(result),
            "trace": self._append_trace(
                state,
                step="reporting_recommendation",
                agent_name=result.agent_name,
                status=result.status.value,
                details={
                    "recommended_review_route": report.recommended_review_route.value if report else None,
                    "review_priority": report.review_priority.value if report else None,
                    "human_review_required": report.human_review_required if report else None,
                    "final_fraud_verdict": report.final_fraud_verdict if report else None,
                },
                evidence_references=report.observed_evidence_references if report else [],
            ),
        }

    def _human_review_gate_node(self, state: InvestigationState) -> dict[str, Any]:
        reporting = ReportingResult.model_validate(state["reporting_result"])
        report = reporting.report
        approval = interrupt(
            {
                "type": "human_review_required_before_completion",
                "case_number": state["case_number"],
                "recommended_review_route": (
                    report.recommended_review_route.value if report else None
                ),
                "review_priority": report.review_priority.value if report else None,
                "message": (
                    "The workflow cannot complete any consequential review path until "
                    "the application layer validates an authorized analyst action."
                ),
            }
        )

        failure_reason = self._validate_resume_payload(approval, expected_case_number=state["case_number"])
        if failure_reason:
            return {
                "execution_status": OrchestrationExecutionStatus.FAILED.value,
                "failure_reason": failure_reason,
                "trace": self._append_trace(
                    state,
                    step="human_review_gate",
                    agent_name="human_review_compliance_control",
                    status=AgentExecutionStatus.FAILED.value,
                    details={"failure_reason": failure_reason},
                ),
            }

        human_review_result = approval["human_review_result"]
        return {
            "human_review_result": human_review_result,
            "trace": self._append_trace(
                state,
                step="human_review_gate",
                agent_name="human_review_compliance_control",
                status=AgentExecutionStatus.SUCCESS.value,
                details={
                    "decision_reference": human_review_result.get("decision_reference"),
                    "validation_source": approval.get("application_layer"),
                    "autonomous_decision_made": False,
                },
            ),
        }

    def _validate_resume_payload(self, approval: Any, *, expected_case_number: str) -> str | None:
        if not isinstance(approval, dict):
            return "human review resume payload was not a structured object"
        if approval.get("application_layer_validated") is not True:
            return "human review resume was not validated by the application layer"
        if approval.get("application_layer") != "HumanApprovalApplicationService":
            return "human review resume used an unrecognized validation source"
        review_result = approval.get("human_review_result")
        review_input_payload = approval.get("review_input")
        if not isinstance(review_result, dict) or not isinstance(review_input_payload, dict):
            return "human review resume omitted validation evidence"
        if review_result.get("status") != AgentExecutionStatus.SUCCESS.value:
            return "human review validation did not succeed"
        if review_result.get("autonomous_decision_made") is not False:
            return "human review validation did not explicitly exclude autonomous decisions"
        try:
            review_input = HumanReviewInput.model_validate(review_input_payload)
        except Exception:
            return "human review input inside the resume payload failed schema validation"
        if review_input.case_number != expected_case_number:
            return "human review input case number does not match the checkpoint case"
        if (
            review_result.get("case_number") != review_input.case_number
            or review_result.get("decision") != review_input.decision.value
            or review_result.get("analyst_username") != review_input.analyst_username
        ):
            return "human review validation result does not match the submitted analyst action"
        if review_input.decision in HumanReviewComplianceControl.CONSEQUENTIAL_DECISIONS and not (
            review_result.get("decision_recorded") or review_result.get("already_recorded")
        ):
            return "consequential human decisions require a durable recorded decision"
        with SessionLocal() as session:
            validation = HumanReviewComplianceControl(settings=self.settings).validate_decision(
                session,
                review_input,
            )
            if validation.status == AgentExecutionStatus.FAILED or validation.errors:
                return "human review input failed defense-in-depth revalidation inside the gate"
            if review_input.decision in HumanReviewComplianceControl.CONSEQUENTIAL_DECISIONS:
                decision_reference = review_result.get("decision_reference") or review_input.decision_reference
                stored = session.scalar(
                    select(AnalystDecision).where(
                        AnalystDecision.decision_reference == decision_reference
                    )
                )
                if stored is None or (
                    stored.case.case_number != review_input.case_number
                    or stored.analyst.username != review_input.analyst_username
                    or stored.decision.value != review_input.decision.value
                    or stored.rationale != review_input.rationale
                    or (stored.report.report_reference if stored.report else None) != review_input.report_reference
                ):
                    return "consequential human decision was not durably recorded with matching content"
        return None

    def _finalize_node(self, state: InvestigationState) -> dict[str, Any]:
        return {
            "execution_status": OrchestrationExecutionStatus.COMPLETED.value,
            "trace": self._append_trace(
                state,
                step="finalize_investigation",
                agent_name="langgraph_orchestrator",
                status=OrchestrationExecutionStatus.COMPLETED.value,
                details={
                    "human_review_gate_passed": state.get("human_review_result") is not None,
                    "autonomous_decision_made": False,
                },
            ),
        }

    def _failure_node(self, state: InvestigationState) -> dict[str, Any]:
        reason = state.get("failure_reason") or "an upstream investigation stage failed"
        return {
            "execution_status": OrchestrationExecutionStatus.FAILED.value,
            "failure_reason": reason,
            "trace": self._append_trace(
                state,
                step="failure",
                agent_name="langgraph_orchestrator",
                status=OrchestrationExecutionStatus.FAILED.value,
                details={"failure_reason": reason},
            ),
        }

    def _response_from_snapshot(
        self,
        *,
        request: OrchestrationInput,
        snapshot,
        run_reference: str,
    ) -> OrchestrationResponse:
        values = dict(snapshot.values or {})
        complaint = self._validate_optional(ComplaintIntakeResult, values.get("complaint_result"))
        evidence = self._validate_optional(EvidenceRetrievalResult, values.get("evidence_result"))
        risk = self._validate_optional(RiskAssessmentResult, values.get("risk_result"))
        policy = self._validate_optional(PolicyRetrievalResult, values.get("policy_result"))
        reporting = self._validate_optional(ReportingResult, values.get("reporting_result"))
        human_review = self._validate_optional(HumanReviewResult, values.get("human_review_result"))
        report = reporting.report if reporting is not None else None

        state_status = values.get("execution_status")
        if state_status == OrchestrationExecutionStatus.COMPLETED.value:
            status = OrchestrationExecutionStatus.COMPLETED
        elif state_status == OrchestrationExecutionStatus.FAILED.value:
            status = OrchestrationExecutionStatus.FAILED
        elif snapshot.next or snapshot.interrupts:
            status = OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW
        else:
            status = OrchestrationExecutionStatus.FAILED

        errors = []
        for result in (complaint, evidence, risk, policy, reporting, human_review):
            if result is not None:
                errors.extend(result.errors)
        if values.get("failure_reason"):
            errors.append(values["failure_reason"])

        interrupt_values = [str(item.value) for item in getattr(snapshot, "interrupts", [])]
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
            human_review=human_review,
            human_review_required=report.human_review_required if report else True,
            autonomous_decision_made=False,
            evidence_references=evidence_references_from_report(report),
            policy_citations=policy_citations_from_report(report),
            trace=[
                OrchestrationTraceEvent.model_validate(item)
                for item in values.get("trace", [])
            ],
            execution_details={
                "checkpoint_backend": "langgraph-checkpoint-mysql/CollationCompatiblePyMySQLSaver",
                "checkpoint_namespace": self.checkpoint_namespace,
                "checkpoint_id": snapshot.config.get("configurable", {}).get("checkpoint_id"),
                "next_nodes": list(snapshot.next or []),
                "interrupt_count": len(getattr(snapshot, "interrupts", []) or []),
                "interrupts": interrupt_values,
                "stable_thread_id": request.thread_id,
            },
            errors=list(dict.fromkeys(errors)),
        )

    @staticmethod
    def _validate_optional(model_type, payload):
        if payload is None:
            return None
        return model_type.model_validate(payload)

    def _exception_response(
        self,
        *,
        request: OrchestrationInput,
        run_reference: str,
        exc: Exception,
        previous: OrchestrationResponse | None = None,
        approval: HumanReviewResult | None = None,
    ) -> OrchestrationResponse:
        base = previous
        trace = list(base.trace) if base is not None else []
        trace.append(
            self.trace_event(
                step="orchestration_exception",
                agent_name="langgraph_orchestrator",
                status=OrchestrationExecutionStatus.FAILED.value,
                details={"error_type": type(exc).__name__},
            )
        )
        return OrchestrationResponse(
            framework=self.framework,
            case_number=request.case_number,
            thread_id=request.thread_id or f"case-{request.case_number}",
            status=OrchestrationExecutionStatus.FAILED,
            run_reference=run_reference,
            complaint_result=base.complaint_result if base else None,
            evidence_result=base.evidence_result if base else None,
            risk_result=base.risk_result if base else None,
            policy_result=base.policy_result if base else None,
            reporting_result=base.reporting_result if base else None,
            normalized_report=base.normalized_report if base else None,
            human_review=approval or (base.human_review if base else None),
            human_review_required=True,
            autonomous_decision_made=False,
            evidence_references=base.evidence_references if base else [],
            policy_citations=base.policy_citations if base else [],
            trace=trace,
            execution_details={
                **(base.execution_details if base else {}),
                "checkpoint_backend": "langgraph-checkpoint-mysql/CollationCompatiblePyMySQLSaver",
                "exception_type": type(exc).__name__,
            },
            errors=[*(base.errors if base else []), safe_error_message(exc, self.settings)],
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
            },
            errors=list(dict.fromkeys([*(previous.errors if previous else []), *approval.errors])),
        )
