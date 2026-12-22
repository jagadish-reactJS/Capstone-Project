from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from frontend.api_client import FinTrustAPIClient

APP_PATH = Path(__file__).resolve().parents[1] / "frontend" / "streamlit_app.py"
NOW = "2026-01-01T00:00:00Z"


def analyst_user() -> dict:
    return {
        "id": 2,
        "username": "demo.fraud.analyst",
        "email": "analyst@example.com",
        "full_name": "Demo Fraud Analyst",
        "role": "analyst",
        "is_active": True,
    }


def admin_user() -> dict:
    return {
        "id": 1,
        "username": "demo.admin",
        "email": "admin@example.com",
        "full_name": "Demo Administrator",
        "role": "admin",
        "is_active": True,
    }


def case_row() -> dict:
    return {
        "id": 1,
        "case_number": "BFS-FRD-1001",
        "customer_id": "CUST-1024",
        "assigned_analyst_id": 2,
        "status": "investigating",
        "priority": "critical",
        "title": "Unauthorized transaction complaint",
        "description": "Synthetic capstone complaint fixture",
        "complaint_text": "Customer reports transaction TXN-98765 for INR 45000 was unauthorized.",
        "primary_transaction_reference": "TXN-98765",
        "customer_reported_location": "Bengaluru",
        "risk_score": None,
        "opened_at": NOW,
        "closed_at": None,
        "created_at": NOW,
        "updated_at": NOW,
    }


def report_payload() -> dict:
    citation = {
        "chunk_id": 1,
        "document_name": "FICTIONAL_SAMPLE_BANKING_POLICY",
        "version": "1.0",
        "section": "Unauthorized transaction review",
        "chunk_index": 0,
        "excerpt": "Unrecognized devices require enhanced human review.",
        "similarity": 0.9,
    }
    return {
        "case_id": 1,
        "case_number": "BFS-FRD-1001",
        "report_reference": "RPT-BFS-FRD-1001-001",
        "agent_run_reference": "ORCH-LANGGRAPH-BFS-FRD-1001-ABC",
        "framework": "langgraph",
        "status": "awaiting_human_review",
        "generated_at": NOW,
        "final_fraud_verdict": None,
        "notice": "Decision support only.",
        "report": {
            "case_number": "BFS-FRD-1001",
            "customer_id": "CUST-1024",
            "title": "Unauthorized transaction complaint",
            "summary": "Synthetic investigation summary.",
            "allegation_category": "unauthorized_transaction",
            "complaint_extraction": {
                "allegation_category": "unauthorized_transaction",
                "allegation_summary": "Customer disputes a transaction.",
                "customer_reported_facts": ["Customer was in Bengaluru"],
                "transaction_facts": {"transaction_reference": "TXN-98765", "amount": "45000"},
                "contradictions": ["Customer location differs from transaction location"],
                "missing_information": [],
                "validation_warnings": [],
            },
            "evidence": {
                "case_context": {"case_id": 1},
                "transaction": {
                    "transaction_id": 10,
                    "transaction_reference": "TXN-98765",
                    "transaction_type": "upi",
                    "channel": "mobile",
                    "status": "completed",
                    "amount": "45000",
                    "currency": "INR",
                    "transaction_location": "Mumbai",
                    "authentication_status": "not_confirmed",
                    "occurred_at": NOW,
                },
                "device": {
                    "device_id": 20,
                    "device_fingerprint": "synthetic-device",
                    "is_recognized": False,
                    "platform": "Android",
                    "last_seen_at": NOW,
                },
                "evidence_records": [
                    {
                        "evidence_record_id": 30,
                        "evidence_reference": "EVD-BFS-FRD-1001-001",
                        "evidence_type": "transaction",
                        "title": "Transaction record",
                        "summary": "Synthetic transaction evidence",
                        "source": "transaction_tool",
                        "collected_at": NOW,
                    }
                ],
                "missing_evidence": [],
                "retrieval_warnings": [],
            },
            "risk_assessment": {
                "indicators": [
                    {
                        "code": "unrecognized_device",
                        "severity": "high",
                        "description": "Device is not recognized.",
                        "source_evidence_references": ["EVD-BFS-FRD-1001-001"],
                    }
                ]
            },
            "policy_answer": {
                "question": "How should this be reviewed?",
                "answer": "Use enhanced human review.",
                "abstained": False,
                "abstention_reason": None,
                "citations": [citation],
                "retrieved_chunk_ids": [1],
                "grounding_warnings": [],
                "generation_model": "mock",
                "embedding_model": "mock",
                "mock_mode": True,
            },
            "observed_evidence_references": ["EVD-BFS-FRD-1001-001"],
            "observed_database_ids": {"transaction": 10, "device": 20},
            "missing_information": [],
            "validation_warnings": [],
            "recommendations": ["Complete enhanced human review."],
            "recommended_review_route": "enhanced_human_review",
            "review_priority": "critical",
            "human_review_required": True,
            "final_fraud_verdict": None,
            "generated_at": NOW,
            "fictional_data_notice": "Synthetic capstone data.",
        },
    }


def comparison_payload() -> dict:
    summary = {
        "case_number": "BFS-FRD-1001",
        "case_id": 1,
        "indicators": [{"code": "unrecognized_device"}],
        "missing_evidence": [],
        "missing_information": [],
        "evidence_references": ["EVD-BFS-FRD-1001-001"],
        "policy_citations": [{"chunk_id": 1}],
        "policy_abstained": False,
        "review_priority": "critical",
        "recommended_review_route": "enhanced_human_review",
        "human_review_required": True,
        "final_fraud_verdict": None,
    }
    framework = {
        "available": True,
        "run_reference": "RUN",
        "status": "awaiting_human_review",
        "created_at": NOW,
        "summary": summary,
    }
    return {
        "case_id": 1,
        "case_number": "BFS-FRD-1001",
        "langgraph": dict(framework),
        "adk": dict(framework),
        "comparable": True,
        "matches": True,
        "mismatches": {},
        "message": "Framework outputs match.",
    }


@pytest.fixture()
def mocked_frontend_api(monkeypatch):
    case = case_row()
    report = report_payload()

    monkeypatch.setattr(FinTrustAPIClient, "health", lambda self: {"status": "healthy", "database": "healthy"})
    monkeypatch.setattr(FinTrustAPIClient, "me", lambda self: analyst_user())
    monkeypatch.setattr(
        FinTrustAPIClient,
        "dashboard_summary",
        lambda self: {
            "total_cases": 1,
            "pending_investigations": 1,
            "high_priority_cases": 1,
            "completed_reviews": 0,
            "cases_by_status": {"investigating": 1},
            "cases_by_priority": {"critical": 1},
            "recent_activities": [
                {
                    "audit_reference": "AUD-1",
                    "action": "investigation_started",
                    "entity_type": "agent_run",
                    "entity_id": "RUN",
                    "case_id": 1,
                    "actor_type": "user",
                    "created_at": NOW,
                }
            ],
        },
    )
    monkeypatch.setattr(
        FinTrustAPIClient,
        "list_cases",
        lambda self, **kwargs: {"items": [case], "total": 1, "limit": 200, "offset": 0},
    )
    monkeypatch.setattr(FinTrustAPIClient, "get_case", lambda self, case_id: case)
    monkeypatch.setattr(FinTrustAPIClient, "get_report", lambda self, case_id: report)
    monkeypatch.setattr(
        FinTrustAPIClient,
        "list_audit",
        lambda self, case_id, **kwargs: {
            "items": [
                {
                    "id": 1,
                    "audit_reference": "AUD-1",
                    "case_id": 1,
                    "actor_user_id": 2,
                    "actor_type": "user",
                    "action": "investigation_started",
                    "entity_type": "agent_run",
                    "entity_id": "RUN",
                    "details": {"framework": "langgraph"},
                    "created_at": NOW,
                }
            ],
            "total": 1,
        },
    )
    monkeypatch.setattr(
        FinTrustAPIClient,
        "list_agent_runs",
        lambda self, case_id, **kwargs: {
            "items": [
                {
                    "id": 1,
                    "run_reference": "RUN",
                    "case_id": 1,
                    "agent_name": "langgraph_orchestrator",
                    "status": "running",
                    "framework": "langgraph",
                    "thread_id": "ui-BFS-FRD-1001-langgraph",
                    "error_message": None,
                    "started_at": NOW,
                    "completed_at": None,
                    "created_at": NOW,
                    "evidence_references": ["EVD-BFS-FRD-1001-001"],
                    "trace_event_count": 6,
                }
            ],
            "total": 1,
        },
    )
    monkeypatch.setattr(FinTrustAPIClient, "compare_orchestrations", lambda self, case_id: comparison_payload())
    monkeypatch.setattr(
        FinTrustAPIClient,
        "list_users",
        lambda self: {"items": [admin_user(), analyst_user()], "total": 2},
    )


def run_authenticated_app() -> AppTest:
    app = AppTest.from_file(APP_PATH, default_timeout=15)
    app.session_state["token"] = "test-token"
    app.run()
    return app


def test_login_screen_renders_without_backend_interaction():
    app = AppTest.from_file(APP_PATH, default_timeout=10)
    app.run()
    assert not app.exception
    assert any(element.value == "Analyst sign-in" for element in app.subheader)
    assert len(app.text_input) == 2


@pytest.mark.parametrize(
    "page",
    [
        "Dashboard",
        "Complaint Registration",
        "Case Management",
        "Case Details",
        "Investigation Workspace",
        "Evidence Viewer",
        "Policy RAG",
        "Investigation Report",
        "Human Review",
        "Agent Monitoring",
        "Audit History",
        "Framework Comparison",
    ],
)
def test_authenticated_primary_screens_render(mocked_frontend_api, page):
    app = run_authenticated_app()
    assert not app.exception
    app.sidebar.radio[0].set_value(page)
    app.run()
    assert not app.exception, [str(item.value) for item in app.exception]
    assert not app.error, [item.value for item in app.error]


def test_administration_is_role_restricted_and_renders_for_admin(mocked_frontend_api, monkeypatch):
    app = run_authenticated_app()
    navigation_options = list(app.sidebar.radio[0].options)
    assert "Administration" not in navigation_options

    monkeypatch.setattr(FinTrustAPIClient, "me", lambda self: admin_user())
    app = run_authenticated_app()
    navigation_options = list(app.sidebar.radio[0].options)
    assert "Administration" in navigation_options
    app.sidebar.radio[0].set_value("Administration")
    app.run()
    assert not app.exception, [str(item.value) for item in app.exception]
    assert not app.error, [item.value for item in app.error]
    assert any(element.value == "Users" for element in app.subheader)
