import asyncio
import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import app.orchestration.base as orchestration_base
from app.config import get_settings
from app.main import app
from app.security.authentication import hash_password, verify_password
from app.security.rate_limit import rate_limiter
from tests.conftest import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE


@pytest.fixture(scope="module")
def client(database_ready):
    rate_limiter._counters.clear()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def passwords():
    settings = get_settings()
    return {
        "analyst": settings.auth_bootstrap_analyst_password.get_secret_value(),
        "admin": settings.auth_bootstrap_admin_password.get_secret_value(),
    }


def login(client: TestClient, username: str, password: str) -> str:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture(scope="module")
def analyst_headers(client, passwords):
    token = login(client, "demo.fraud.analyst", passwords["analyst"])
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def admin_headers(client, passwords):
    token = login(client, "demo.admin", passwords["admin"])
    return {"Authorization": f"Bearer {token}"}


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def api_complaint_text() -> str:
    return (
        "Customer CUST-1024 says they never made transaction TXN-98765 for INR 45000. "
        "The customer-reported location is Bengaluru, while the transaction-associated "
        "location is Mumbai. The device is unrecognized and authentication is not confirmed."
    )


def seeded_case_id(client: TestClient, headers: dict[str, str]) -> int:
    response = client.get("/cases", headers=headers)
    assert response.status_code == 200
    return next(item["id"] for item in response.json()["items"] if item["case_number"] == CASE_NUMBER)


def mock_settings(settings):
    return settings


def test_password_hashing_is_salted_and_verified():
    first = hash_password("correct horse battery staple", iterations=100_000)
    second = hash_password("correct horse battery staple", iterations=100_000)
    assert first != second
    assert "correct horse battery staple" not in first
    assert verify_password("correct horse battery staple", first) is True
    assert verify_password("wrong password", first) is False
    assert verify_password("correct horse battery staple", "malformed") is False


def test_in_memory_rate_limiter_denies_after_configured_limit():
    key = f"test-{uuid.uuid4().hex}"

    async def exercise():
        assert (await rate_limiter.allow(key, 2))[0] is True
        assert (await rate_limiter.allow(key, 2))[0] is True
        return await rate_limiter.allow(key, 2)

    allowed, retry_after = asyncio.run(exercise())
    assert allowed is False
    assert retry_after >= 0


def test_login_success_failure_and_authentication_required(client, passwords):
    response = client.post(
        "/auth/login",
        json={"username": "demo.fraud.analyst", "password": passwords["analyst"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["role"] == "analyst"
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]

    bad = client.post(
        "/auth/login",
        json={"username": "demo.fraud.analyst", "password": "definitely-wrong"},
    )
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Invalid username or password"

    assert client.get("/cases").status_code == 401
    invalid = client.get("/cases", headers=auth_headers("not-a-valid-token"))
    assert invalid.status_code == 401


def test_case_create_list_get_duplicate_and_validation(client, analyst_headers):
    case_number = f"API-{uuid.uuid4().hex[:10].upper()}"
    payload = {
        "case_number": case_number,
        "customer_id": CUSTOMER_ID,
        "title": "API integration synthetic case",
        "description": "Synthetic case created by the API test suite.",
        "complaint_text": api_complaint_text(),
        "primary_transaction_reference": TRANSACTION_REFERENCE,
        "customer_reported_location": "Bengaluru",
        "priority": "medium",
    }
    created = client.post("/cases", headers=analyst_headers, json=payload)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["case_number"] == case_number
    assert body["status"] == "open"
    assert body["complaint_text"] == api_complaint_text()
    assert body["primary_transaction_reference"] == TRANSACTION_REFERENCE

    duplicate = client.post("/cases", headers=analyst_headers, json=payload)
    assert duplicate.status_code == 409

    fetched = client.get(f"/cases/{body['id']}", headers=analyst_headers)
    assert fetched.status_code == 200
    assert fetched.json()["case_number"] == case_number
    assert fetched.json()["complaint_text"] == api_complaint_text()
    assert fetched.json()["primary_transaction_reference"] == TRANSACTION_REFERENCE

    listed = client.get("/cases?status=open&limit=10", headers=analyst_headers)
    assert listed.status_code == 200
    assert any(item["case_number"] == case_number for item in listed.json()["items"])

    invalid = client.post("/cases", headers=analyst_headers, json={**payload, "case_number": "bad number with spaces"})
    assert invalid.status_code == 422
    missing = client.get("/cases/999999", headers=analyst_headers)
    assert missing.status_code == 404


@pytest.mark.parametrize("framework", ["langgraph", "adk"])
def test_investigation_runtime_selection_and_report_retrieval(
    framework,
    client,
    analyst_headers,
    settings,
    active_mock_policy,
):
    case_id = seeded_case_id(client, analyst_headers)
    thread_id = f"api-{framework}-{uuid.uuid4().hex[:10]}"
    payload = {
        "framework": framework,
        "complaint_text": api_complaint_text(),
        "transaction_reference": TRANSACTION_REFERENCE,
        "thread_id": thread_id,
    }
    with patch.object(orchestration_base, "get_settings", return_value=settings):
        response = client.post(f"/cases/{case_id}/investigate", headers=analyst_headers, json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["framework"] == framework
    assert body["status"] == "awaiting_human_review"
    assert body["human_review_required"] is True
    assert body["autonomous_decision_made"] is False
    assert body["report_reference"]
    assert body["errors"] == []
    assert len(body["evidence_references"]) == 4
    assert body["orchestration"]["normalized_report"]["final_fraud_verdict"] is None

    report = client.get(f"/cases/{case_id}/report", headers=analyst_headers)
    assert report.status_code == 200, report.text
    report_body = report.json()
    assert report_body["report_reference"] == body["report_reference"]
    assert report_body["framework"] == framework
    assert report_body["report"]["case_number"] == CASE_NUMBER
    assert report_body["final_fraud_verdict"] is None
    assert "not a final fraud verdict" in report_body["notice"]


def test_human_review_completion_duplicate_rejection_and_audit(
    client,
    analyst_headers,
    admin_headers,
    settings,
    active_mock_policy,
):
    case_id = seeded_case_id(client, analyst_headers)
    marker = uuid.uuid4().hex[:8].upper()
    investigate_payload = {
        "framework": "langgraph",
        "complaint_text": api_complaint_text(),
        "transaction_reference": TRANSACTION_REFERENCE,
        "thread_id": f"api-review-{marker}",
    }
    with patch.object(orchestration_base, "get_settings", return_value=settings):
        investigation = client.post(
            f"/cases/{case_id}/investigate",
            headers=analyst_headers,
            json=investigate_payload,
        )
    assert investigation.status_code == 200, investigation.text
    report_reference = investigation.json()["report_reference"]

    review_payload = {
        "decision": "more_information_required",
        "rationale": "A human analyst reviewed the synthetic evidence and requires additional information before any final conclusion.",
        "confidence": 76,
        "report_reference": report_reference,
        "decision_reference": f"DEC-API-{marker}",
        "framework": "langgraph",
        "human_decision_confirmed": True,
    }
    with patch.object(orchestration_base, "get_settings", return_value=settings):
        review = client.post(f"/cases/{case_id}/review", headers=analyst_headers, json=review_payload)
    assert review.status_code == 200, review.text
    review_body = review.json()
    assert review_body["review"]["status"] == "success"
    assert review_body["review"]["decision_recorded"] is True
    assert review_body["review"]["autonomous_decision_made"] is False
    assert review_body["orchestration"]["status"] == "completed"
    assert review_body["orchestration"]["autonomous_decision_made"] is False
    assert review_body["orchestration"]["normalized_report"]["final_fraud_verdict"] is None

    completed_report = client.get(f"/cases/{case_id}/report", headers=analyst_headers)
    assert completed_report.status_code == 200
    assert completed_report.json()["report_reference"] == report_reference
    assert completed_report.json()["final_fraud_verdict"] is None

    duplicate_payload = {**review_payload, "decision_reference": f"DEC-API-DUP-{marker}"}
    with patch.object(orchestration_base, "get_settings", return_value=settings):
        duplicate = client.post(f"/cases/{case_id}/review", headers=analyst_headers, json=duplicate_payload)
    assert duplicate.status_code == 409

    report_after_rejected_duplicate = client.get(f"/cases/{case_id}/report", headers=analyst_headers)
    assert report_after_rejected_duplicate.status_code == 200
    assert report_after_rejected_duplicate.json()["status"] == "completed"
    assert report_after_rejected_duplicate.json()["report_reference"] == report_reference

    audit = client.get(f"/cases/{case_id}/audit", headers=analyst_headers)
    assert audit.status_code == 200
    audit_body = audit.json()
    assert audit_body["total"] > 0
    assert any(item["action"] == "human_review_submitted_through_api" for item in audit_body["items"])
    assert all("password" not in str(item["details"]).lower() for item in audit_body["items"])

    admin_audit = client.get(f"/cases/{case_id}/audit", headers=admin_headers)
    assert admin_audit.status_code == 200
    assert client.delete(f"/cases/{case_id}/audit", headers=admin_headers).status_code == 405
    assert client.patch(f"/cases/{case_id}/audit", headers=admin_headers, json={}).status_code == 405


def test_role_based_authorization_and_review_validation(client, admin_headers, analyst_headers):
    case_id = seeded_case_id(client, analyst_headers)
    review_payload = {
        "decision": "more_information_required",
        "rationale": "A human analyst must provide this decision; administrators cannot use the review endpoint.",
        "framework": "langgraph",
        "human_decision_confirmed": True,
    }
    admin_review = client.post(f"/cases/{case_id}/review", headers=admin_headers, json=review_payload)
    assert admin_review.status_code == 403

    short_rationale = client.post(
        f"/cases/{case_id}/review",
        headers=analyst_headers,
        json={**review_payload, "rationale": "too short"},
    )
    assert short_rationale.status_code == 422

    unauthenticated_review = client.post(f"/cases/{case_id}/review", json=review_payload)
    assert unauthenticated_review.status_code == 401
