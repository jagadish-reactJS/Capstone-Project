"""Opt-in live Gemini smoke tests.

These tests are excluded from normal automated execution. They call the real Gemini API,
may incur provider cost/quota usage, and require a valid GEMINI_API_KEY. Run explicitly with:

    FINTRUST_RUN_LIVE_GEMINI_TESTS=1 .venv/bin/python -m pytest tests/live -q
"""

import os

import pytest

from app.config import get_settings
from app.schemas.case_schema import ComplaintExtractionRequest
from app.services.gemini_service import GeminiService

pytestmark = pytest.mark.skipif(
    os.environ.get("FINTRUST_RUN_LIVE_GEMINI_TESTS") != "1",
    reason="live Gemini API tests are opt-in; set FINTRUST_RUN_LIVE_GEMINI_TESTS=1",
)


def test_live_gemini_complaint_extraction_smoke():
    settings = get_settings().model_copy(update={"gemini_mock_mode": False})
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value():
        pytest.skip("GEMINI_API_KEY is not configured")

    service = GeminiService(settings, mock_mode=False)
    extraction = service.extract_complaint(
        ComplaintExtractionRequest(
            complaint_text=(
                "Customer CUST-1024 says they never made transaction TXN-98765 for INR 45000. "
                "The customer-reported location is Bengaluru, while the transaction-associated "
                "location is Mumbai. The device is unrecognized and authentication is not confirmed."
            ),
            case_number="BFS-FRD-1001",
            customer_id="CUST-1024",
            transaction_reference="TXN-98765",
        )
    )

    assert extraction.transaction_facts.transaction_reference == "TXN-98765"
    assert extraction.transaction_facts.amount is not None
    assert extraction.validation_warnings is not None
