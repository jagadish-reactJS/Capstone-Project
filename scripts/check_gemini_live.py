import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.schemas.case_schema import ComplaintExtractionRequest
from app.services.embedding_service import EmbeddingService
from app.services.gemini_service import GeminiService


def safe_error_details(exc: BaseException) -> dict[str, Any]:
    current: BaseException | None = exc
    deepest_with_code: BaseException | None = None
    while current is not None:
        if hasattr(current, "code"):
            deepest_with_code = current
        current = current.__cause__
    details: dict[str, Any] = {"error_type": type(exc).__name__}
    if deepest_with_code is not None:
        details["api_error_code"] = getattr(deepest_with_code, "code", None)
        details["api_error_status"] = getattr(deepest_with_code, "status", None)
    return details


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check live Gemini generation and embedding connectivity without printing secrets"
    )
    parser.add_argument("--embedding-only", action="store_true")
    parser.add_argument("--generation-only", action="store_true")
    args = parser.parse_args()
    if args.embedding_only and args.generation_only:
        print("Choose at most one of --embedding-only and --generation-only", file=sys.stderr)
        return 2

    settings = get_settings().model_copy(update={"gemini_mock_mode": False})
    result: dict[str, Any] = {
        "generation_model": settings.gemini_generation_model,
        "embedding_model": settings.gemini_embedding_model,
        "mock_mode": False,
        "api_key_configured": settings.gemini_api_key is not None,
    }

    try:
        if not args.embedding_only:
            gemini = GeminiService(settings)
            extraction = gemini.extract_complaint(
                ComplaintExtractionRequest(
                    complaint_text=(
                        "Customer CUST-1024 says they never made transaction TXN-98765 "
                        "for INR 45000. The customer-reported location is Bengaluru, while "
                        "the transaction-associated location is Mumbai. The device is "
                        "unrecognized and authentication is not confirmed."
                    ),
                    case_number="BFS-FRD-1001",
                    customer_id="CUST-1024",
                    transaction_reference="TXN-98765",
                )
            )
            generation_checks = {
                "allegation_category": extraction.allegation_category.value == "unauthorized_transaction",
                "customer_id": extraction.customer_reported_facts.customer_id == "CUST-1024",
                "reported_location": extraction.customer_reported_facts.reported_location == "Bengaluru",
                "transaction_reference": extraction.transaction_facts.transaction_reference == "TXN-98765",
                "amount": extraction.transaction_facts.amount == Decimal("45000"),
                "currency": extraction.transaction_facts.currency == "INR",
                "transaction_location": extraction.transaction_facts.transaction_location == "Mumbai",
                "device_status": extraction.transaction_facts.device_status == "unrecognized",
                "authentication_status": extraction.transaction_facts.authentication_status == "not_confirmed",
                "location_contradiction": any(
                    contradiction.topic == "location" for contradiction in extraction.contradictions
                ),
            }
            result["generation_check"] = {
                "passed": all(generation_checks.values()),
                "allegation_category": extraction.allegation_category.value,
                "transaction_reference": extraction.transaction_facts.transaction_reference,
                "fact_checks": generation_checks,
                "missing_information_count": len(extraction.missing_information),
                "validation_warning_count": len(extraction.validation_warnings),
            }
            if not result["generation_check"]["passed"]:
                result["live_checks_passed"] = False
                print(json.dumps(result, indent=2))
                return 1

        if not args.generation_only:
            embedding = EmbeddingService(settings)
            vector = embedding.embed_texts(
                ["Fictional policy passage about unrecognized devices."],
                task_type="RETRIEVAL_DOCUMENT",
            )[0]
            result["embedding_check"] = {
                "passed": True,
                "dimensions": len(vector),
                "first_value_is_finite": isinstance(vector[0], float),
            }

        result["live_checks_passed"] = True
        print(json.dumps(result, indent=2))
        return 0
    except Exception as exc:
        result["live_checks_passed"] = False
        result["error"] = safe_error_details(exc)
        print(json.dumps(result, indent=2))
        return 1


if __name__ == "__main__":
    sys.exit(main())
