import pytest
from sqlalchemy import func, select, text

from app.database.models import AgentRun, AnalystDecision
from app.orchestration.adk_flow import ADKInvestigationOrchestrator
from app.orchestration.base import (
    OrchestrationExecutionStatus,
    OrchestrationFramework,
    OrchestrationInput,
    OrchestrationResponse,
    get_orchestrator,
    parse_orchestration_framework,
    run_orchestration,
)
from app.orchestration.langgraph_flow import LangGraphInvestigationOrchestrator
from app.orchestration.parity import compare_orchestration_responses, parity_summary
from app.schemas.agent_schema import HumanDecisionType, HumanReviewInput
from tests.conftest import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE


def orchestration_request(complaint_text: str) -> OrchestrationInput:
    return OrchestrationInput(
        case_number=CASE_NUMBER,
        customer_id=CUSTOMER_ID,
        transaction_reference=TRANSACTION_REFERENCE,
        complaint_text=complaint_text,
    )


def make_orchestrator(framework: str, settings):
    return get_orchestrator(framework, settings=settings)


def review_input(decision_reference: str, **overrides) -> HumanReviewInput:
    values = {
        "case_number": CASE_NUMBER,
        "analyst_username": "demo.fraud.analyst",
        "decision": HumanDecisionType.MORE_INFORMATION_REQUIRED,
        "rationale": (
            "The observed location, device, and authentication indicators require "
            "additional human review before any final conclusion."
        ),
        "confidence": 70,
        "report_reference": "RPT-BFS-FRD-1001-001",
        "decision_reference": decision_reference,
        "human_decision_confirmed": True,
    }
    values.update(overrides)
    return HumanReviewInput(**values)


def test_installed_framework_apis_are_the_verified_versions():
    import importlib.metadata

    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.workflow import START, Workflow
    from langgraph.checkpoint.mysql.pymysql import PyMySQLSaver
    from langgraph.graph import StateGraph
    from langgraph.types import Command, interrupt

    assert importlib.metadata.version("langgraph") == "1.2.25"
    assert importlib.metadata.version("langgraph-checkpoint-mysql") == "3.0.0"
    assert importlib.metadata.version("google-adk") == "2.16.1"
    assert StateGraph is not None
    assert callable(interrupt)
    assert Command is not None
    assert hasattr(PyMySQLSaver, "setup")
    assert Workflow is not None
    assert START is not None
    assert Runner is not None
    assert InMemorySessionService is not None


def test_framework_runtime_values_and_independent_classes(settings):
    assert parse_orchestration_framework("langgraph") == OrchestrationFramework.LANGGRAPH
    assert parse_orchestration_framework("adk") == OrchestrationFramework.ADK
    with pytest.raises(ValueError):
        parse_orchestration_framework("other")

    langgraph = make_orchestrator("langgraph", settings)
    adk = make_orchestrator("adk", settings)
    assert isinstance(langgraph, LangGraphInvestigationOrchestrator)
    assert isinstance(adk, ADKInvestigationOrchestrator)
    assert type(langgraph) is not type(adk)

    import inspect

    langgraph_source = inspect.getsource(type(langgraph)).lower()
    adk_source = inspect.getsource(type(adk)).lower()
    assert "adkinvestigationorchestrator" not in langgraph_source
    assert "langgraphinvestigationorchestrator" not in adk_source


def test_langgraph_adk_deterministic_parity(
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    request = orchestration_request(complaint_text)
    langgraph_response = run_orchestration(request, "langgraph", settings=settings)
    adk_response = run_orchestration(request, "adk", settings=settings)

    assert isinstance(langgraph_response, OrchestrationResponse)
    assert isinstance(adk_response, OrchestrationResponse)
    assert langgraph_response.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW
    assert adk_response.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW
    assert langgraph_response.autonomous_decision_made is False
    assert adk_response.autonomous_decision_made is False

    comparison = compare_orchestration_responses(langgraph_response, adk_response)
    assert comparison.mismatches == {}
    assert comparison.matches is True

    summary = parity_summary(langgraph_response)
    assert summary["case_number"] == CASE_NUMBER
    assert summary["case_id"] > 0
    assert len(summary["indicators"]) == 5
    assert summary["missing_evidence"] == []
    assert summary["evidence_references"] == [
        "EVD-BFS-FRD-1001-001",
        "EVD-BFS-FRD-1001-002",
        "EVD-BFS-FRD-1001-003",
        "EVD-BFS-FRD-1001-004",
    ]
    assert len(summary["policy_citations"]) >= 2
    assert summary["review_priority"] == "critical"
    assert summary["recommended_review_route"] == "enhanced_human_review"
    assert summary["human_review_required"] is True
    assert summary["final_fraud_verdict"] is None

    assert langgraph_response.execution_details["checkpoint_id"]
    assert langgraph_response.execution_details["next_nodes"] == ["human_review_gate"]
    assert adk_response.execution_details["orchestration_pattern"] == "sequential"
    assert adk_response.execution_details["human_review_enforcement"] == (
        "application_layer_only_no_adk_approval_tool"
    )

    persisted_rows = db_session.scalars(
        select(AgentRun).where(
            AgentRun.run_reference.in_(
                [langgraph_response.run_reference, adk_response.run_reference]
            )
        )
    ).all()
    assert len(persisted_rows) == 2
    assert all(row.output_payload["evidence_references"] for row in persisted_rows)
    assert all(row.output_payload["trace"] for row in persisted_rows)

    checkpoint_count = db_session.scalar(
        text("SELECT COUNT(*) FROM checkpoints WHERE thread_id = :thread_id"),
        {"thread_id": request.thread_id},
    )
    assert checkpoint_count and checkpoint_count > 0


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
def test_orchestrator_rejects_unauthorized_resume(
    framework,
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    request = orchestration_request(complaint_text)
    orchestrator = make_orchestrator(framework, settings)
    prior = orchestrator.run(request)
    assert prior.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW

    result = orchestrator.resume_after_human_review(
        request,
        review_input(
            f"DEC-BFS-FRD-1001-{framework.upper()}-BAD",
            analyst_username="missing.user",
        ),
        record_decision=False,
        prior_response=prior,
    )

    assert result.status == OrchestrationExecutionStatus.FAILED
    assert result.human_review is not None
    assert "analyst was not found" in result.errors
    assert result.autonomous_decision_made is False
    assert result.execution_details["resume_attempt_rejected"] is True


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
def test_orchestrator_validated_human_resume_completes(
    framework,
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    request = orchestration_request(complaint_text)
    orchestrator = make_orchestrator(framework, settings)
    prior = orchestrator.run(request)
    assert prior.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW

    result = orchestrator.resume_after_human_review(
        request,
        review_input(f"DEC-BFS-FRD-1001-{framework.upper()}-ORCH-TEST"),
        record_decision=True,
        prior_response=prior,
    )

    assert result.status == OrchestrationExecutionStatus.COMPLETED
    assert result.errors == []
    assert result.human_review is not None
    assert result.human_review.status.value == "success"
    assert result.human_review.decision_recorded or result.human_review.already_recorded
    assert result.human_review.rationale_recorded is True
    assert result.human_review.autonomous_decision_made is False
    assert result.autonomous_decision_made is False
    assert result.normalized_report is not None
    assert result.normalized_report.final_fraud_verdict is None
    assert result.normalized_report.human_review_required is True

    persisted = db_session.scalar(
        select(AgentRun).where(AgentRun.run_reference == result.run_reference)
    )
    assert persisted is not None
    assert persisted.output_payload["response"]["status"] == "completed"
    assert persisted.output_payload["response"]["autonomous_decision_made"] is False


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
def test_orchestrator_rejects_case_mismatched_resume_before_recording(
    framework,
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    request = orchestration_request(complaint_text)
    orchestrator = make_orchestrator(framework, settings)
    prior = orchestrator.run(request)
    assert prior.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW

    decision_reference = f"DEC-BFS-FRD-1001-{framework.upper()}-MISMATCH"
    result = orchestrator.resume_after_human_review(
        request,
        review_input(decision_reference, case_number="BFS-FRD-9999"),
        record_decision=True,
        prior_response=prior,
    )

    assert result.status == OrchestrationExecutionStatus.FAILED
    assert any("case number does not match" in error for error in result.errors)
    assert result.execution_details["resume_precheck_failed"] is True
    assert db_session.scalar(
        select(func.count(AnalystDecision.id)).where(
            AnalystDecision.decision_reference == decision_reference
        )
    ) == 0


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
def test_orchestrator_rejects_second_resume_after_completion_before_recording(
    framework,
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    request = orchestration_request(complaint_text)
    orchestrator = make_orchestrator(framework, settings)
    prior = orchestrator.run(request)
    assert prior.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW

    first_reference = f"DEC-BFS-FRD-1001-{framework.upper()}-FIRST-COMPLETE"
    first = orchestrator.resume_after_human_review(
        request,
        review_input(first_reference),
        record_decision=True,
        prior_response=prior,
    )
    assert first.status == OrchestrationExecutionStatus.COMPLETED

    second_reference = f"DEC-BFS-FRD-1001-{framework.upper()}-SECOND-REJECTED"
    second = orchestrator.resume_after_human_review(
        request,
        review_input(second_reference),
        record_decision=True,
        prior_response=first,
    )

    assert second.status == OrchestrationExecutionStatus.FAILED
    assert second.execution_details["resume_precheck_failed"] is True
    assert db_session.scalar(
        select(func.count(AnalystDecision.id)).where(
            AnalystDecision.decision_reference == second_reference
        )
    ) == 0


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
def test_orchestrator_rejects_unrecorded_consequential_resume(
    framework,
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    request = orchestration_request(complaint_text)
    orchestrator = make_orchestrator(framework, settings)
    prior = orchestrator.run(request)
    assert prior.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW

    decision_reference = f"DEC-BFS-FRD-1001-{framework.upper()}-UNRECORDED-CONSEQUENTIAL"
    result = orchestrator.resume_after_human_review(
        request,
        review_input(decision_reference, decision=HumanDecisionType.FRAUD_CONFIRMED),
        record_decision=False,
        prior_response=prior,
    )

    assert result.status == OrchestrationExecutionStatus.FAILED
    assert any("consequential human decisions require durable recording" in error for error in result.errors)
    assert result.execution_details["resume_precheck_failed"] is True
    assert db_session.scalar(
        select(func.count(AnalystDecision.id)).where(
            AnalystDecision.decision_reference == decision_reference
        )
    ) == 0


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
def test_orchestrator_allows_recorded_consequential_human_resume(
    framework,
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    request = orchestration_request(complaint_text)
    orchestrator = make_orchestrator(framework, settings)
    prior = orchestrator.run(request)
    assert prior.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW

    decision_reference = f"DEC-BFS-FRD-1001-{framework.upper()}-RECORDED-CONSEQUENTIAL"
    result = orchestrator.resume_after_human_review(
        request,
        review_input(decision_reference, decision=HumanDecisionType.FRAUD_CONFIRMED),
        record_decision=True,
        prior_response=prior,
    )

    assert result.status == OrchestrationExecutionStatus.COMPLETED
    assert result.errors == []
    assert result.human_review is not None
    assert result.human_review.decision_recorded or result.human_review.already_recorded
    assert result.human_review.autonomous_decision_made is False
    assert result.autonomous_decision_made is False
    assert result.normalized_report is not None
    assert result.normalized_report.final_fraud_verdict is None
    stored = db_session.scalar(
        select(AnalystDecision).where(AnalystDecision.decision_reference == decision_reference)
    )
    assert stored is not None
    assert stored.decision.value == "fraud_confirmed"
