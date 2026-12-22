"""Google ADK coordinator and specialized deterministic investigation agents."""

from typing import Any, Callable

from google.adk.workflow import START, Workflow

from app.agents.complaint_agent import ComplaintIntakeAgent
from app.agents.policy_agent import BankingPolicyRetrievalAgent
from app.agents.reporting_agent import ReportingRecommendationAgent
from app.agents.risk_agent import RiskIndicatorCustomerHistoryAgent
from app.agents.transaction_agent import TransactionDeviceEvidenceAgent
from app.config import Settings
from app.database.connection import SessionLocal
from app.orchestration.adk.agents import InvestigationStepAgent
from app.orchestration.base import OrchestrationInput, model_json
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    ComplaintIntakeResult,
    EvidenceRetrievalInput,
    EvidenceRetrievalResult,
    PolicyRetrievalInput,
    PolicyRetrievalResult,
    ReportingInput,
    ReportingResult,
    RiskAssessmentInput,
    RiskAssessmentResult,
)
from app.schemas.case_schema import ComplaintExtractionRequest

StepHandler = Callable[[dict[str, Any]], dict[str, Any]]


def _request(state: dict[str, Any]) -> OrchestrationInput:
    return OrchestrationInput.model_validate(state["investigation_request"])


def _payload(result, details: dict[str, Any] | None = None, references: list[str] | None = None):
    return {
        "result": model_json(result),
        "trace_details": details or {},
        "evidence_references": references or [],
    }


def _dependency_failure(agent_name: str, case_number: str, dependency: str):
    return {
        "result": {
            "agent_name": agent_name,
            "case_number": case_number,
            "status": AgentExecutionStatus.FAILED.value,
            "warnings": [],
            "errors": [f"required upstream ADK step was unavailable or failed: {dependency}"],
        },
        "trace_details": {"missing_dependency": dependency},
        "evidence_references": [],
    }


def _result_failed(state: dict[str, Any], key: str) -> bool:
    result = state.get(key)
    return not isinstance(result, dict) or result.get("status") == AgentExecutionStatus.FAILED.value


def make_complaint_handler(settings: Settings) -> StepHandler:
    def handle(state: dict[str, Any]):
        request = _request(state)
        result = ComplaintIntakeAgent(settings=settings).run(
            ComplaintExtractionRequest(
                complaint_text=request.complaint_text,
                case_number=request.case_number,
                customer_id=request.customer_id,
                transaction_reference=request.transaction_reference,
            )
        )
        extraction = result.extraction
        return _payload(
            result,
            {
                "allegation_category": extraction.allegation_category.value if extraction else None,
                "missing_information_count": len(extraction.missing_information) if extraction else 0,
            },
        )

    return handle


def make_evidence_handler(settings: Settings) -> StepHandler:
    def handle(state: dict[str, Any]):
        request = _request(state)
        with SessionLocal() as session:
            result = TransactionDeviceEvidenceAgent(settings=settings).run(
                session,
                EvidenceRetrievalInput(
                    case_number=request.case_number,
                    transaction_reference=request.transaction_reference,
                ),
            )
        bundle = result.evidence_bundle
        return _payload(
            result,
            {
                "transaction_present": bundle.transaction is not None if bundle else False,
                "device_present": bundle.device is not None if bundle else False,
                "missing_evidence": bundle.missing_evidence if bundle else [],
            },
            [record.evidence_reference for record in bundle.evidence_records] if bundle else [],
        )

    return handle


def make_risk_handler(settings: Settings) -> StepHandler:
    def handle(state: dict[str, Any]):
        request = _request(state)
        if _result_failed(state, "complaint_result"):
            return _dependency_failure(
                "risk_indicator_customer_history_agent",
                request.case_number,
                "complaint_result",
            )
        if _result_failed(state, "evidence_result"):
            return _dependency_failure(
                "risk_indicator_customer_history_agent",
                request.case_number,
                "evidence_result",
            )
        complaint_result = ComplaintIntakeResult.model_validate(state["complaint_result"])
        evidence_result = EvidenceRetrievalResult.model_validate(state["evidence_result"])
        with SessionLocal() as session:
            result = RiskIndicatorCustomerHistoryAgent(settings=settings).run(
                RiskAssessmentInput(
                    case_number=request.case_number,
                    customer_id=request.customer_id,
                    extraction=complaint_result.extraction,
                    evidence_bundle=evidence_result.evidence_bundle,
                ),
                session=session,
            )
        return _payload(
            result,
            {
                "indicator_codes": [indicator.code for indicator in result.indicators],
                "final_fraud_verdict": result.final_fraud_verdict,
            },
            sorted(
                {
                    reference
                    for indicator in result.indicators
                    for reference in indicator.source_evidence_references
                }
            ),
        )

    return handle


def make_policy_handler(settings: Settings) -> StepHandler:
    def handle(state: dict[str, Any]):
        request = _request(state)
        with SessionLocal() as session:
            result = BankingPolicyRetrievalAgent(settings=settings).run(
                session,
                PolicyRetrievalInput(
                    case_number=request.case_number,
                    question=request.policy_question,
                    top_k=request.top_k,
                    min_similarity=request.min_similarity,
                ),
            )
        citations = result.rag_answer.citations if result.rag_answer else []
        return _payload(
            result,
            {
                "abstained": result.abstained,
                "citation_count": len(citations),
                "citation_chunk_ids": [citation.chunk_id for citation in citations],
            },
        )

    return handle


def make_reporting_handler(settings: Settings) -> StepHandler:
    def handle(state: dict[str, Any]):
        request = _request(state)
        for dependency in ("complaint_result", "evidence_result", "risk_result", "policy_result"):
            if _result_failed(state, dependency):
                return _dependency_failure(
                    "reporting_recommendation_agent",
                    request.case_number,
                    dependency,
                )
        result = ReportingRecommendationAgent(settings=settings).run(
            ReportingInput(
                case_number=request.case_number,
                customer_id=request.customer_id,
                complaint_result=ComplaintIntakeResult.model_validate(state["complaint_result"]),
                evidence_result=EvidenceRetrievalResult.model_validate(state["evidence_result"]),
                risk_result=RiskAssessmentResult.model_validate(state["risk_result"]),
                policy_result=PolicyRetrievalResult.model_validate(state["policy_result"]),
            )
        )
        report = result.report
        return _payload(
            result,
            {
                "recommended_review_route": report.recommended_review_route.value if report else None,
                "review_priority": report.review_priority.value if report else None,
                "human_review_required": report.human_review_required if report else None,
                "final_fraud_verdict": report.final_fraud_verdict if report else None,
            },
            report.observed_evidence_references if report else [],
        )

    return handle


def make_human_boundary_handler() -> StepHandler:
    def handle(state: dict[str, Any]):
        request = _request(state)
        if _result_failed(state, "reporting_result"):
            return _dependency_failure(
                "human_review_boundary_agent",
                request.case_number,
                "reporting_result",
            )
        reporting = ReportingResult.model_validate(state["reporting_result"])
        report = reporting.report
        return {
            "result": {
                "agent_name": "human_review_boundary_agent",
                "case_number": request.case_number,
                "status": "awaiting_human_review",
                "human_review_required": True,
                "autonomous_decision_made": False,
                "recommended_review_route": (
                    report.recommended_review_route.value if report else None
                ),
                "review_priority": report.review_priority.value if report else None,
                "message": (
                    "ADK orchestration stops here. Only the secured application layer may "
                    "validate and record an authorized analyst action."
                ),
            },
            "trace_details": {
                "human_review_required": True,
                "autonomous_decision_made": False,
                "application_layer_required": "HumanApprovalApplicationService",
            },
            "evidence_references": [],
        }

    return handle


def build_fintrust_adk_coordinator(settings: Settings) -> Workflow:
    """Build the independent sequential Google ADK Workflow coordinator."""
    safety_instruction = (
        "Process only the approved structured evidence for this fictional fraud-investigation "
        "capstone. Never invent evidence, never fabricate citations, never issue a final fraud "
        "verdict, and never autonomously approve a consequential decision."
    )
    agents = [
        InvestigationStepAgent(
            name="complaint_intake_adk_agent",
            description="Extract explicit complaint facts and validation flags.",
            model=settings.gemini_generation_model,
            instruction=safety_instruction,
            step_key="complaint_result",
            step_handler=make_complaint_handler(settings),
        ),
        InvestigationStepAgent(
            name="transaction_device_evidence_adk_agent",
            description="Retrieve transaction, device, authentication, and stored evidence read-only.",
            model=settings.gemini_generation_model,
            instruction=safety_instruction,
            step_key="evidence_result",
            step_handler=make_evidence_handler(settings),
        ),
        InvestigationStepAgent(
            name="risk_customer_history_adk_agent",
            description="Identify observed evidence-backed indicators without a final fraud verdict.",
            model=settings.gemini_generation_model,
            instruction=safety_instruction,
            step_key="risk_result",
            step_handler=make_risk_handler(settings),
        ),
        InvestigationStepAgent(
            name="banking_policy_adk_agent",
            description="Retrieve grounded fictional policy passages or abstain.",
            model=settings.gemini_generation_model,
            instruction=safety_instruction,
            step_key="policy_result",
            step_handler=make_policy_handler(settings),
        ),
        InvestigationStepAgent(
            name="reporting_recommendation_adk_agent",
            description="Normalize evidence and recommend a human review route.",
            model=settings.gemini_generation_model,
            instruction=safety_instruction,
            step_key="reporting_result",
            step_handler=make_reporting_handler(settings),
        ),
        InvestigationStepAgent(
            name="human_review_boundary_adk_agent",
            description="Stop before consequential action until application-layer human approval.",
            model=settings.gemini_generation_model,
            instruction=safety_instruction,
            step_key="human_review_boundary",
            step_handler=make_human_boundary_handler(),
        ),
    ]
    return Workflow(
        name="fintrust_investigation_adk_coordinator",
        description="Sequential Google ADK fraud-investigation coordinator.",
        edges=[(START, *agents)],
        max_concurrency=1,
    )
