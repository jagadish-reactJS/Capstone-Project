import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.agents.human_review_agent import HumanReviewComplianceControl
from app.database.models import AnalystDecision, AuditLog, DecisionType
from app.schemas.agent_schema import AgentExecutionStatus, HumanDecisionType, HumanReviewInput
from tests.conftest import CASE_NUMBER

DECISION_REFERENCE = "DEC-BFS-FRD-1001-PYTEST"
RATIONALE = (
    "The observed location, device, and authentication indicators require additional "
    "human review before any final conclusion."
)


def valid_input(**overrides) -> HumanReviewInput:
    values = {
        "case_number": CASE_NUMBER,
        "analyst_username": "demo.fraud.analyst",
        "decision": HumanDecisionType.MORE_INFORMATION_REQUIRED,
        "rationale": RATIONALE,
        "confidence": 70,
        "report_reference": "RPT-BFS-FRD-1001-001",
        "decision_reference": DECISION_REFERENCE,
        "human_decision_confirmed": True,
    }
    values.update(overrides)
    return HumanReviewInput(**values)


def decision_count(db_session) -> int:
    return db_session.scalar(select(func.count()).select_from(AnalystDecision)) or 0


def test_validate_authorized_human_decision(db_session):
    result = HumanReviewComplianceControl().validate_decision(db_session, valid_input())

    assert result.status == AgentExecutionStatus.SUCCESS
    assert result.errors == []
    assert result.validation_only is True
    assert result.decision_recorded is False
    assert result.autonomous_decision_made is False


def test_record_human_decision_rationale_audit_and_idempotency(db_session):
    existing_before = db_session.scalar(
        select(AnalystDecision).where(AnalystDecision.decision_reference == DECISION_REFERENCE)
    )
    count_before = decision_count(db_session)

    result = HumanReviewComplianceControl().record_decision(db_session, valid_input())

    assert result.status == AgentExecutionStatus.SUCCESS
    assert result.errors == []
    assert result.decision_reference == DECISION_REFERENCE
    assert result.autonomous_decision_made is False
    if existing_before is None:
        assert result.decision_recorded is True
        assert result.already_recorded is False
        assert decision_count(db_session) == count_before + 1
    else:
        assert result.decision_recorded is False
        assert result.already_recorded is True
        assert decision_count(db_session) == count_before

    stored = db_session.scalar(
        select(AnalystDecision).where(AnalystDecision.decision_reference == DECISION_REFERENCE)
    )
    assert stored is not None
    assert stored.rationale == RATIONALE
    assert stored.decision.value == "more_information_required"

    repeat = HumanReviewComplianceControl().record_decision(db_session, valid_input())
    assert repeat.status == AgentExecutionStatus.SUCCESS
    assert repeat.decision_recorded is False
    assert repeat.already_recorded is True
    assert decision_count(db_session) == count_before + (0 if existing_before else 1)

    if result.decision_recorded:
        audit = db_session.scalar(
            select(AuditLog).where(AuditLog.audit_reference == result.audit_reference)
        )
        assert audit is not None
        assert audit.details["autonomous_decision_made"] is False


def test_missing_or_unauthorized_analyst_is_rejected_without_write(db_session):
    count_before = decision_count(db_session)
    bad_input = valid_input(
        analyst_username="missing.user",
        decision_reference="DEC-BFS-FRD-1001-MISSING-ANALYST",
    )
    control = HumanReviewComplianceControl()

    validation = control.validate_decision(db_session, bad_input)
    assert validation.status == AgentExecutionStatus.FAILED
    assert "analyst was not found" in validation.errors

    recording = control.record_decision(db_session, bad_input)
    assert recording.status == AgentExecutionStatus.FAILED
    assert recording.decision_recorded is False
    assert recording.autonomous_decision_made is False
    assert decision_count(db_session) == count_before


def test_human_confirmation_is_required_by_schema():
    with pytest.raises(ValidationError):
        valid_input(human_decision_confirmed=False)


def test_consequential_decision_requires_report_reference(db_session):
    result = HumanReviewComplianceControl().validate_decision(
        db_session,
        valid_input(
            decision=HumanDecisionType.FRAUD_CONFIRMED,
            report_reference=None,
            decision_reference="DEC-BFS-FRD-1001-CONSEQUENTIAL-NO-REPORT",
        ),
    )

    assert result.status == AgentExecutionStatus.FAILED
    assert "consequential decisions must reference an investigation report" in result.errors
    assert result.autonomous_decision_made is False


def test_control_exposes_no_autonomous_approval_method(db_session):
    control = HumanReviewComplianceControl()
    result = control.validate_decision(db_session, valid_input())

    assert not hasattr(control, "approve")
    assert not hasattr(control, "approve_fraud")
    assert result.autonomous_decision_made is False


def test_decision_reference_conflict_is_rejected_without_overwrite(db_session):
    control = HumanReviewComplianceControl()
    first = control.record_decision(db_session, valid_input())
    assert first.status == AgentExecutionStatus.SUCCESS
    count_before = decision_count(db_session)

    conflict_input = valid_input(decision=HumanDecisionType.FRAUD_CONFIRMED)
    conflict_validation = control.validate_decision(db_session, conflict_input)
    assert conflict_validation.status == AgentExecutionStatus.FAILED
    assert "decision reference already exists with different decision content" in conflict_validation.errors

    conflict = control.record_decision(db_session, conflict_input)

    assert conflict.status == AgentExecutionStatus.FAILED
    assert "decision reference already exists with different decision content" in conflict.errors
    assert conflict.decision_recorded is False
    assert decision_count(db_session) == count_before
    stored = db_session.scalar(
        select(AnalystDecision).where(AnalystDecision.decision_reference == DECISION_REFERENCE)
    )
    assert stored.decision == DecisionType.MORE_INFORMATION_REQUIRED
