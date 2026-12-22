import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.agents.complaint_agent import ComplaintIntakeAgent
from app.agents.human_review_agent import HumanReviewComplianceControl
from app.agents.policy_agent import BankingPolicyRetrievalAgent
from app.agents.reporting_agent import ReportingRecommendationAgent
from app.agents.risk_agent import RiskIndicatorCustomerHistoryAgent
from app.agents.transaction_agent import TransactionDeviceEvidenceAgent
from app.config import get_settings
from app.database.connection import SessionLocal, initialize_database
from app.database.models import Policy
from app.database.seed import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE, seed_database
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    EvidenceRetrievalInput,
    HumanDecisionType,
    HumanReviewInput,
    PolicyRetrievalInput,
    ReportingInput,
    RiskAssessmentInput,
)
from app.schemas.case_schema import ComplaintExtractionRequest
from app.services.embedding_service import EmbeddingService
from scripts.ingest_policy import DEFAULT_POLICY_FILE, load_policy_file, upsert_policy_and_chunks

DEMO_POLICY_VERSION = "MOCK-DEMO-2026.1"
POLICY_QUESTION = (
    "How should an unrecognized device with authentication not confirmed "
    "be reviewed in this fictional policy?"
)
DEMO_COMPLAINT = (
    "Customer CUST-1024 says they never made transaction TXN-98765 for INR 45000. "
    "The customer-reported location is Bengaluru, while the transaction-associated "
    "location is Mumbai. The device is unrecognized and authentication is not confirmed."
)


def prepare_mock_policy(settings) -> dict:
    """Create and activate deterministic mock embeddings for an offline demonstration."""
    policy_data = dict(load_policy_file(DEFAULT_POLICY_FILE))
    policy_data["version"] = DEMO_POLICY_VERSION
    upsert_policy_and_chunks(policy_data)
    embedding_service = EmbeddingService(settings)
    with SessionLocal() as session:
        with session.begin():
            embedding_service.embed_policy_chunks(
                session,
                document_name=policy_data["document_name"],
                version=policy_data["version"],
                force=True,
            )
    return policy_data


def deactivate_mock_policy(policy_data: dict) -> None:
    with SessionLocal() as session:
        with session.begin():
            policy = session.scalar(
                select(Policy).where(
                    Policy.document_name == policy_data["document_name"],
                    Policy.version == policy_data["version"],
                )
            )
            if policy is not None:
                policy.is_active = False


def compact_output(
    *,
    mode: str,
    complaint_result,
    evidence_result,
    risk_result,
    policy_result,
    reporting_result,
    human_review_result,
) -> dict:
    extraction = complaint_result.extraction
    bundle = evidence_result.evidence_bundle
    transaction = bundle.transaction if bundle is not None else None
    device = bundle.device if bundle is not None else None
    answer = policy_result.rag_answer
    report = reporting_result.report

    citations = []
    if answer is not None:
        citations = [
            {
                "chunk_id": citation.chunk_id,
                "document_name": citation.document_name,
                "version": citation.version,
                "section": citation.section,
                "similarity": citation.similarity,
            }
            for citation in answer.citations
        ]

    return {
        "demonstration_case": CASE_NUMBER,
        "mode": mode,
        "complaint_intake": {
            "status": complaint_result.status.value,
            "allegation_category": extraction.allegation_category.value if extraction else None,
            "customer_reported_location": (
                extraction.customer_reported_facts.reported_location if extraction else None
            ),
            "transaction_location": (
                extraction.transaction_facts.transaction_location if extraction else None
            ),
            "amount": str(extraction.transaction_facts.amount) if extraction else None,
            "authentication_status": (
                extraction.transaction_facts.authentication_status if extraction else None
            ),
            "contradictions": [item.topic for item in extraction.contradictions] if extraction else [],
            "missing_information": extraction.missing_information if extraction else [],
        },
        "transaction_device_evidence": {
            "status": evidence_result.status.value,
            "transaction_id": transaction.transaction_id if transaction else None,
            "transaction_reference": transaction.transaction_reference if transaction else None,
            "amount": str(transaction.amount) if transaction else None,
            "currency": transaction.currency if transaction else None,
            "transaction_location": transaction.transaction_location if transaction else None,
            "authentication_status": transaction.authentication_status if transaction else None,
            "occurred_at": transaction.occurred_at.isoformat() if transaction else None,
            "device_id": device.device_id if device else None,
            "device_is_recognized": device.is_recognized if device else None,
            "evidence_records": [
                {
                    "evidence_record_id": record.evidence_record_id,
                    "evidence_reference": record.evidence_reference,
                    "evidence_type": record.evidence_type,
                    "collected_at": record.collected_at.isoformat(),
                }
                for record in (bundle.evidence_records if bundle is not None else [])
            ],
            "missing_evidence": bundle.missing_evidence if bundle is not None else [],
        },
        "risk_assessment": {
            "status": risk_result.status.value,
            "indicators": [
                {
                    "code": indicator.code,
                    "severity": indicator.severity.value,
                    "source_evidence_references": indicator.source_evidence_references,
                    "supporting_facts": indicator.supporting_facts,
                }
                for indicator in risk_result.indicators
            ],
            "dispute_history_summary": risk_result.dispute_history_summary,
            "final_fraud_verdict": risk_result.final_fraud_verdict,
            "no_final_fraud_verdict": risk_result.no_final_fraud_verdict,
        },
        "policy_retrieval": {
            "status": policy_result.status.value,
            "abstained": policy_result.abstained,
            "citations": citations,
            "grounding_warnings": answer.grounding_warnings if answer else [],
        },
        "normalized_report": {
            "status": reporting_result.status.value,
            "recommended_review_route": (
                report.recommended_review_route.value if report is not None else None
            ),
            "human_review_required": report.human_review_required if report is not None else None,
            "final_fraud_verdict": report.final_fraud_verdict if report is not None else None,
            "recommendations": report.recommendations if report is not None else [],
            "missing_information_count": (
                len(report.missing_information) if report is not None else None
            ),
        },
        "human_review_control": human_review_result.model_dump(mode="json"),
        "no_evidence_invented_checks": {
            "transaction_ids_preserved": bool(transaction and transaction.transaction_id > 0),
            "evidence_ids_preserved": bool(
                bundle and all(record.evidence_record_id > 0 for record in bundle.evidence_records)
            ),
            "policy_citations_limited_to_retrieved_chunks": bool(
                answer is None
                or all(citation.chunk_id in answer.retrieved_chunk_ids for citation in answer.citations)
            ),
            "final_fraud_verdict_absent": bool(report is not None and report.final_fraud_verdict is None),
            "human_review_required": bool(report is not None and report.human_review_required),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Demonstrate the six FinTrust agents using synthetic case BFS-FRD-1001"
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use live Gemini extraction/embeddings instead of deterministic mock mode",
    )
    parser.add_argument(
        "--record-human-review",
        action="store_true",
        help="Actually insert the optional deterministic demo human decision after validation",
    )
    args = parser.parse_args()

    settings = get_settings().model_copy(update={"gemini_mock_mode": not args.live})
    initialize_database()
    seed_database()

    policy_data = None if args.live else prepare_mock_policy(settings)
    try:
        complaint_result = ComplaintIntakeAgent(settings=settings).run(
            ComplaintExtractionRequest(
                complaint_text=DEMO_COMPLAINT,
                case_number=CASE_NUMBER,
                customer_id=CUSTOMER_ID,
                transaction_reference=TRANSACTION_REFERENCE,
            )
        )
        with SessionLocal() as session:
            evidence_result = TransactionDeviceEvidenceAgent(settings=settings).run(
                session,
                EvidenceRetrievalInput(
                    case_number=CASE_NUMBER,
                    transaction_reference=TRANSACTION_REFERENCE,
                ),
            )
            risk_result = RiskIndicatorCustomerHistoryAgent(settings=settings).run(
                RiskAssessmentInput(
                    case_number=CASE_NUMBER,
                    customer_id=CUSTOMER_ID,
                    extraction=complaint_result.extraction,
                    evidence_bundle=evidence_result.evidence_bundle,
                ),
                session=session,
            )
            policy_result = BankingPolicyRetrievalAgent(settings=settings).run(
                session,
                PolicyRetrievalInput(
                    case_number=CASE_NUMBER,
                    question=POLICY_QUESTION,
                    top_k=3,
                ),
            )
            reporting_result = ReportingRecommendationAgent(settings=settings).run(
                ReportingInput(
                    case_number=CASE_NUMBER,
                    customer_id=CUSTOMER_ID,
                    complaint_result=complaint_result,
                    evidence_result=evidence_result,
                    risk_result=risk_result,
                    policy_result=policy_result,
                )
            )
            review_input = HumanReviewInput(
                case_number=CASE_NUMBER,
                analyst_username="demo.fraud.analyst",
                decision=HumanDecisionType.MORE_INFORMATION_REQUIRED,
                rationale=(
                    "The observed location, device, and authentication indicators require "
                    "additional human review before any final conclusion."
                ),
                confidence=70,
                report_reference="RPT-BFS-FRD-1001-001",
                decision_reference="DEC-BFS-FRD-1001-HUMAN-REVIEW-DEMO",
                human_decision_confirmed=True,
            )
            review_control = HumanReviewComplianceControl(settings=settings)
            if args.record_human_review:
                human_review_result = review_control.record_decision(session, review_input)
            else:
                human_review_result = review_control.validate_decision(session, review_input)

        output = compact_output(
            mode="live" if args.live else "mock",
            complaint_result=complaint_result,
            evidence_result=evidence_result,
            risk_result=risk_result,
            policy_result=policy_result,
            reporting_result=reporting_result,
            human_review_result=human_review_result,
        )
        print(json.dumps(output, indent=2, default=str))
        failed = any(
            result.status == AgentExecutionStatus.FAILED
            for result in (
                complaint_result,
                evidence_result,
                risk_result,
                policy_result,
                reporting_result,
                human_review_result,
            )
        )
        return 1 if failed else 0
    finally:
        if policy_data is not None:
            deactivate_mock_policy(policy_data)


if __name__ == "__main__":
    sys.exit(main())
