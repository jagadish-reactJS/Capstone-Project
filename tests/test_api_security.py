import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

import app.main as main_module
from app.config import get_settings
from app.database.models import UserRole
from app.main import app
from app.security.authentication import create_access_token, decode_access_token
from app.security.rate_limit import rate_limiter
from tests.conftest import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE


@pytest.fixture(scope="module")
def client(database_ready):
    rate_limiter._counters.clear()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def analyst_token(client):
    settings = get_settings()
    response = client.post(
        "/auth/login",
        json={
            "username": "demo.fraud.analyst",
            "password": settings.auth_bootstrap_analyst_password.get_secret_value(),
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture(scope="module")
def admin_token(client):
    settings = get_settings()
    response = client.post(
        "/auth/login",
        json={
            "username": "demo.admin",
            "password": settings.auth_bootstrap_admin_password.get_secret_value(),
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_jwt_rejects_wrong_signature_expired_token_and_wrong_issuer(settings):
    subject = SimpleNamespace(username="demo.fraud.analyst", id=2, role=UserRole.ANALYST)
    valid_token, _ = create_access_token(subject, settings=settings)
    payload = jwt.decode(valid_token, options={"verify_signature": False})

    wrong_signature = jwt.encode(
        payload,
        "wrong-secret-with-at-least-32-bytes",
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(HTTPException) as wrong_signature_error:
        decode_access_token(wrong_signature, settings=settings)
    assert wrong_signature_error.value.status_code == 401

    expired_payload = {
        **payload,
        "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
    }
    expired = jwt.encode(
        expired_payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(HTTPException) as expired_error:
        decode_access_token(expired, settings=settings)
    assert expired_error.value.status_code == 401

    wrong_issuer_payload = {**payload, "iss": " attacker-issuer "}
    wrong_issuer = jwt.encode(
        wrong_issuer_payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(HTTPException) as issuer_error:
        decode_access_token(wrong_issuer, settings=settings)
    assert issuer_error.value.status_code == 401


def test_jwt_role_claim_is_not_trusted_over_database_role(client, settings, analyst_token):
    forged_role_subject = SimpleNamespace(
        username="demo.fraud.analyst",
        id=2,
        role=UserRole.ADMIN,
    )
    forged_admin_token, _ = create_access_token(forged_role_subject, settings=settings)

    response = client.get("/users", headers=bearer(forged_admin_token))

    assert response.status_code == 403
    assert "analyst" in response.json()["detail"].lower() or "permission" in response.json()["detail"].lower()


def test_role_based_authorization_matrix(client, analyst_token, admin_token):
    assert client.get("/users", headers=bearer(analyst_token)).status_code == 403
    assert client.get("/users", headers=bearer(admin_token)).status_code == 200
    assert client.get("/users").status_code == 401
    assert client.get("/dashboard/summary", headers=bearer(analyst_token)).status_code == 200
    assert client.get("/dashboard/summary", headers=bearer(admin_token)).status_code == 200


def test_sql_injection_like_case_number_is_rejected_before_database_access(client, analyst_token):
    payload = {
        "case_number": "BAD-';DROP TABLE cases;--",
        "customer_id": CUSTOMER_ID,
        "title": "Injection validation synthetic case",
        "description": "This request must be rejected before persistence.",
        "complaint_text": "Injection validation test complaint.",
        "primary_transaction_reference": TRANSACTION_REFERENCE,
    }

    response = client.post("/cases", headers=bearer(analyst_token), json=payload)

    assert response.status_code == 422
    assert "password" not in response.text.lower()
    assert "sql" not in response.json()["detail"][0].get("type", "").lower()


def test_sql_injection_like_free_text_is_parameterized_and_stored_as_data(client, analyst_token):
    marker = uuid.uuid4().hex[:8].upper()
    malicious_text = "Customer text includes ' OR '1'='1' and UNION SELECT as inert complaint data."
    payload = {
        "case_number": f"SQLI-TEST-{marker}",
        "customer_id": CUSTOMER_ID,
        "title": "Parameterized SQL handling synthetic case",
        "description": malicious_text,
        "complaint_text": malicious_text,
        "primary_transaction_reference": TRANSACTION_REFERENCE,
    }

    created = client.post("/cases", headers=bearer(analyst_token), json=payload)

    assert created.status_code == 201, created.text
    assert created.json()["description"] == malicious_text
    assert created.json()["complaint_text"] == malicious_text
    listed = client.get("/cases?limit=10", headers=bearer(analyst_token))
    assert listed.status_code == 200
    assert any(item["case_number"] == CASE_NUMBER for item in client.get("/cases?limit=500", headers=bearer(analyst_token)).json()["items"])


def test_xss_like_input_is_inert_json_data_and_frontend_escapes_unsafe_html_helpers(client, analyst_token):
    marker = uuid.uuid4().hex[:8].upper()
    xss_text = "<script>alert('xss')</script><img src=x onerror=alert(1)>"
    payload = {
        "case_number": f"XSS-TEST-{marker}",
        "customer_id": CUSTOMER_ID,
        "title": xss_text,
        "description": xss_text,
        "complaint_text": xss_text,
    }

    created = client.post("/cases", headers=bearer(analyst_token), json=payload)

    assert created.status_code == 201, created.text
    assert created.headers["content-type"].startswith("application/json")
    assert created.json()["title"] == xss_text
    assert "<script" not in created.headers.get("content-type", "").lower()

    components_source = (Path(__file__).resolve().parents[1] / "frontend" / "components.py").read_text(encoding="utf-8")
    assert "html.escape(title)" in components_source
    assert "html.escape(subtitle)" in components_source
    assert "html.escape(str(value))" in components_source
    assert "html.escape(normalized.replace" in components_source


def test_readiness_reports_degraded_without_secret_or_connection_details(client, monkeypatch):
    monkeypatch.setattr(
        main_module,
        "check_database_health",
        lambda: {
            "status": "unhealthy",
            "database": "test_database",
            "latency_ms": 1.0,
            "error_type": "OperationalError",
        },
    )

    response = client.get("/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"]["status"] == "unhealthy"
    serialized = response.text.lower()
    assert "password" not in serialized
    assert "mysql+pymysql" not in serialized
    assert "secret" not in serialized


def test_database_failure_returns_generic_503_without_internal_details(client, analyst_token):
    with patch(
        "app.api.cases.list_cases",
        side_effect=SQLAlchemyError("simulated database outage with sensitive internal detail"),
    ):
        response = client.get("/cases", headers=bearer(analyst_token))

    assert response.status_code == 503
    assert response.json()["detail"] == "The database is temporarily unavailable"
    assert response.json()["request_id"]
    assert "sensitive internal detail" not in response.text
    assert "password" not in response.text.lower()
    assert "traceback" not in response.text.lower()


def test_numeric_path_and_query_boundaries_are_enforced(client, analyst_token):
    assert client.get("/cases/not-an-integer", headers=bearer(analyst_token)).status_code == 422
    assert client.get("/cases/0", headers=bearer(analyst_token)).status_code == 422
    assert client.get("/cases?limit=0", headers=bearer(analyst_token)).status_code == 422
    assert client.get("/cases?limit=501", headers=bearer(analyst_token)).status_code == 422
    assert client.get("/cases?offset=-1", headers=bearer(analyst_token)).status_code == 422
