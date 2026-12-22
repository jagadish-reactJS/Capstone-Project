import ast
from pathlib import Path

import pytest
from sqlalchemy import select

from app.database.models import AppendOnlyAuditError, AuditLog
from app.main import app
from app.schemas.agent_schema import NormalizedInvestigationReport, ReviewRoute
from app.schemas.report_schema import GeneratedGroundedResponse, RAGAnswer

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def first_audit_row(db_session) -> AuditLog:
    row = db_session.scalar(select(AuditLog).order_by(AuditLog.id).limit(1))
    assert row is not None
    return row


def test_audit_log_update_is_blocked_at_orm_level(db_session):
    row = first_audit_row(db_session)
    row.action = "tampered_audit_action"

    with pytest.raises(AppendOnlyAuditError):
        db_session.flush()
    db_session.rollback()


def test_audit_log_delete_is_blocked_at_orm_level(db_session):
    row = first_audit_row(db_session)
    db_session.delete(row)

    with pytest.raises(AppendOnlyAuditError):
        db_session.flush()
    db_session.rollback()


def test_no_refund_or_account_freeze_actions_are_exposed_in_application_code():
    forbidden_terms = ("refund", "freeze_account", "account_freeze")
    offenders = []

    for path in (PROJECT_ROOT / "app").rglob("*.py"):
        tree = ast.parse(path.read_text(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                lowered = node.name.casefold()
                if any(term in lowered for term in forbidden_terms):
                    offenders.append(f"{path}:{node.lineno}:{node.name}")

    assert offenders == []


def test_no_refund_or_freeze_routes_are_registered():
    route_paths = {getattr(route, "path", "") for route in app.routes}

    assert route_paths
    assert not any("refund" in path.casefold() for path in route_paths)
    assert not any("freeze" in path.casefold() for path in route_paths)


def test_decision_support_schemas_do_not_contain_autonomous_action_fields():
    forbidden_fields = {
        "authorization_decision",
        "refund_approved",
        "freeze_account",
        "account_freeze",
        "shell_command",
        "executable",
    }

    for model in (NormalizedInvestigationReport, RAGAnswer, GeneratedGroundedResponse):
        assert not (set(model.model_fields) & forbidden_fields)


def test_normalized_report_defaults_to_human_review_and_no_ai_final_verdict():
    report = NormalizedInvestigationReport(
        case_number="BFS-FRD-TEST",
        customer_id="CUST-TEST",
        title="test",
        summary="test summary",
        recommended_review_route=ReviewRoute.STANDARD_HUMAN_REVIEW,
    )

    assert report.human_review_required is True
    assert report.final_fraud_verdict is None
    assert "not a final fraud verdict" in report.fictional_data_notice


def test_frontend_does_not_connect_directly_to_database_or_expose_secret_values():
    forbidden_fragments = (
        "sqlalchemy",
        "pymysql",
        "mysql+pymysql",
        "create_engine",
        "GEMINI_API_KEY",
        "JWT_SECRET_KEY",
        "MYSQL_PASSWORD",
        "password_hash",
    )
    offenders = []

    for path in (PROJECT_ROOT / "frontend").rglob("*.py"):
        text = path.read_text()
        for fragment in forbidden_fragments:
            if fragment in text:
                offenders.append(f"{path}:{fragment}")

    assert offenders == []
