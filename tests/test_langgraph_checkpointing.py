import json
import uuid

from sqlalchemy import text

from app.database.connection import SessionLocal
from app.orchestration.base import OrchestrationExecutionStatus, OrchestrationInput
from app.orchestration.langgraph_flow import LangGraphInvestigationOrchestrator
from app.schemas.agent_schema import HumanDecisionType, HumanReviewInput
from tests.conftest import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE


def orchestration_request(complaint_text: str, thread_id: str) -> OrchestrationInput:
    return OrchestrationInput(
        case_number=CASE_NUMBER,
        customer_id=CUSTOMER_ID,
        transaction_reference=TRANSACTION_REFERENCE,
        complaint_text=complaint_text,
        thread_id=thread_id,
    )


def checkpoint_rows(db_session, thread_id: str):
    with SessionLocal() as session:
        return session.execute(
            text(
                """
                SELECT thread_id, checkpoint_ns, checkpoint_id, parent_checkpoint_id, metadata
                FROM checkpoints
                WHERE thread_id = :thread_id
                ORDER BY checkpoint_id
                """
            ),
            {"thread_id": thread_id},
        ).mappings().all()


def table_count(db_session, table_name: str, thread_id: str) -> int:
    with SessionLocal() as session:
        return session.scalar(
            text(f"SELECT COUNT(*) FROM {table_name} WHERE thread_id = :thread_id"),
            {"thread_id": thread_id},
        ) or 0


def test_langgraph_mysql_checkpoint_persists_interrupt_and_advances_after_human_resume(
    settings,
    db_session,
    complaint_text,
    active_mock_policy,
):
    thread_id = f"pytest-checkpoint-{uuid.uuid4().hex[:12]}"
    request = orchestration_request(complaint_text, thread_id)
    orchestrator = LangGraphInvestigationOrchestrator(settings=settings)

    initial = orchestrator.run(request)

    assert initial.status == OrchestrationExecutionStatus.AWAITING_HUMAN_REVIEW
    assert initial.execution_details["checkpoint_backend"].startswith("langgraph-checkpoint-mysql")
    assert initial.execution_details["next_nodes"] == ["human_review_gate"]
    assert initial.execution_details["interrupt_count"] == 1
    initial_checkpoint_id = initial.execution_details["checkpoint_id"]
    assert initial_checkpoint_id

    rows_before = checkpoint_rows(db_session, thread_id)
    assert rows_before
    assert initial_checkpoint_id in {row["checkpoint_id"] for row in rows_before}
    assert table_count(db_session, "checkpoint_blobs", thread_id) > 0
    assert table_count(db_session, "checkpoint_writes", thread_id) > 0
    for row in rows_before:
        metadata = json.loads(row["metadata"]) if isinstance(row["metadata"], str) else row["metadata"]
        assert isinstance(metadata, dict)
        serialized_metadata = json.dumps(metadata).lower()
        assert "password" not in serialized_metadata
        assert "api_key" not in serialized_metadata
        assert "secret" not in serialized_metadata

    review = HumanReviewInput(
        case_number=CASE_NUMBER,
        analyst_username="demo.fraud.analyst",
        decision=HumanDecisionType.MORE_INFORMATION_REQUIRED,
        rationale=(
            "Checkpoint test analyst review requires additional information before any final conclusion."
        ),
        confidence=72,
        report_reference="RPT-BFS-FRD-1001-001",
        decision_reference=f"DEC-CHECKPOINT-{uuid.uuid4().hex[:10].upper()}",
        human_decision_confirmed=True,
    )
    completed = orchestrator.resume_after_human_review(
        request,
        review,
        record_decision=True,
        prior_response=initial,
    )

    assert completed.status == OrchestrationExecutionStatus.COMPLETED
    assert completed.errors == []
    assert completed.autonomous_decision_made is False
    assert completed.human_review is not None
    assert completed.human_review.decision_recorded or completed.human_review.already_recorded
    assert completed.normalized_report is not None
    assert completed.normalized_report.final_fraud_verdict is None

    final_checkpoint_id = completed.execution_details["checkpoint_id"]
    rows_after = checkpoint_rows(db_session, thread_id)
    assert final_checkpoint_id
    assert final_checkpoint_id != initial_checkpoint_id
    assert len(rows_after) > len(rows_before)
    assert final_checkpoint_id in {row["checkpoint_id"] for row in rows_after}
    assert completed.execution_details["next_nodes"] == []
    assert completed.execution_details["interrupt_count"] == 0


def test_langgraph_checkpoint_precheck_rejects_missing_thread_before_approval_validation(
    settings,
    complaint_text,
):
    thread_id = f"pytest-missing-checkpoint-{uuid.uuid4().hex[:12]}"
    request = orchestration_request(complaint_text, thread_id)
    orchestrator = LangGraphInvestigationOrchestrator(settings=settings)
    review = HumanReviewInput(
        case_number=CASE_NUMBER,
        analyst_username="demo.fraud.analyst",
        decision=HumanDecisionType.MORE_INFORMATION_REQUIRED,
        rationale="This review should never be accepted because no pending checkpoint exists.",
        confidence=70,
        report_reference="RPT-BFS-FRD-1001-001",
        decision_reference=f"DEC-NO-CHECKPOINT-{uuid.uuid4().hex[:8].upper()}",
        human_decision_confirmed=True,
    )

    result = orchestrator.resume_after_human_review(
        request,
        review,
        record_decision=True,
    )

    assert result.status == OrchestrationExecutionStatus.FAILED
    assert any("no pending LangGraph human-review interrupt" in error for error in result.errors)
    assert result.execution_details["resume_precheck_failed"] is True
    assert result.autonomous_decision_made is False
