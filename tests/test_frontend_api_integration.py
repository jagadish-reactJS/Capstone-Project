import uuid
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.security.rate_limit import rate_limiter
from frontend.api_client import APIClientError, FinTrustAPIClient
from tests.conftest import CUSTOMER_ID, TRANSACTION_REFERENCE


@pytest.fixture(scope="module")
def backend_client(database_ready):
    rate_limiter._counters.clear()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture()
def frontend_backend_bridge(backend_client, monkeypatch):
    """Route the frontend's requests-based client through the FastAPI test application."""

    def transport(method, url, headers=None, json=None, params=None, timeout=None):
        path = urlsplit(url).path
        return backend_client.request(
            method,
            path,
            headers=headers or {},
            json=json,
            params=params,
        )

    monkeypatch.setattr("requests.request", transport)


def test_frontend_api_client_login_case_listing_and_detail_round_trip(frontend_backend_bridge):
    settings = get_settings()
    unauthenticated = FinTrustAPIClient(base_url="http://testserver")
    with pytest.raises(APIClientError) as auth_error:
        unauthenticated.list_cases()
    assert auth_error.value.status_code == 401

    login_client = FinTrustAPIClient(base_url="http://testserver")
    login = login_client.login(
        "demo.fraud.analyst",
        settings.auth_bootstrap_analyst_password.get_secret_value(),
    )
    token = login["access_token"]
    api = FinTrustAPIClient(base_url="http://testserver", token=token)

    assert api.me()["username"] == "demo.fraud.analyst"
    health = api.health()
    assert health["status"] == "healthy"
    assert health["database"]["status"] == "healthy"

    case_number = f"UIAPI-{uuid.uuid4().hex[:10].upper()}"
    payload = {
        "case_number": case_number,
        "customer_id": CUSTOMER_ID,
        "title": "UI to API integration synthetic case",
        "description": "Created through the actual frontend API client against the FastAPI application.",
        "complaint_text": (
            "Customer CUST-1024 says they never made transaction TXN-98765 for INR 45000. "
            "The device is unrecognized and authentication is not confirmed."
        ),
        "primary_transaction_reference": TRANSACTION_REFERENCE,
        "customer_reported_location": "Bengaluru",
        "priority": "medium",
    }
    created = api.create_case(payload)
    assert created["case_number"] == case_number

    listed = api.list_cases(limit=500)
    assert any(item["case_number"] == case_number for item in listed["items"])
    detail = api.get_case(created["id"])
    assert detail["case_number"] == case_number
    assert detail["primary_transaction_reference"] == TRANSACTION_REFERENCE


def test_frontend_api_client_surfaces_backend_validation_and_not_found(frontend_backend_bridge):
    settings = get_settings()
    login_client = FinTrustAPIClient(base_url="http://testserver")
    token = login_client.login(
        "demo.fraud.analyst",
        settings.auth_bootstrap_analyst_password.get_secret_value(),
    )["access_token"]
    api = FinTrustAPIClient(base_url="http://testserver", token=token)

    with pytest.raises(APIClientError) as validation_error:
        api.create_case(
            {
                "case_number": "bad case number with spaces",
                "customer_id": CUSTOMER_ID,
                "title": "Invalid UI API test",
            }
        )
    assert validation_error.value.status_code == 422

    with pytest.raises(APIClientError) as not_found_error:
        api.get_case(999999999)
    assert not_found_error.value.status_code == 404
