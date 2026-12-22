import json
import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal, initialize_database
from app.database.models import (
    ActorType,
    AgentRun,
    AgentRunStatus,
    AnalystDecision,
    AuditLog,
    AuthenticationStatus,
    Case,
    CasePriority,
    CaseStatus,
    CustomerHistory,
    DecisionType,
    Device,
    EvidenceRecord,
    EvidenceType,
    InvestigationReport,
    Policy,
    PolicyChunk,
    ReportStatus,
    ReportType,
    Transaction,
    TransactionChannel,
    TransactionStatus,
    TransactionType,
    User,
    UserRole,
)

logger = logging.getLogger(__name__)
ModelT = TypeVar("ModelT")

CASE_NUMBER = "BFS-FRD-1001"
CUSTOMER_ID = "CUST-1024"
TRANSACTION_REFERENCE = "TXN-98765"
POLICY_DOCUMENT_NAME = "FICTIONAL_FRAUD_INVESTIGATION_TRAINING_POLICY.md"
POLICY_VERSION = "TRAINING-0.1"


def upsert_row(
    session: Session,
    model: type[ModelT],
    lookup: dict[str, Any],
    values: dict[str, Any],
) -> tuple[ModelT, bool]:
    instance = session.scalar(select(model).filter_by(**lookup))
    if instance is None:
        instance = model(**lookup, **values)
        session.add(instance)
        session.flush()
        return instance, True

    for key, value in values.items():
        setattr(instance, key, value)
    return instance, False


def ensure_audit_log(
    session: Session,
    *,
    audit_reference: str,
    case: Case,
    actor_type: ActorType,
    action: str,
    entity_type: str,
    entity_id: str,
    details: dict[str, Any],
    actor_user: User | None = None,
) -> bool:
    existing = session.scalar(select(AuditLog).filter_by(audit_reference=audit_reference))
    if existing is not None:
        return False

    session.add(
        AuditLog(
            audit_reference=audit_reference,
            case=case,
            actor_user=actor_user,
            actor_type=actor_type,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )
    )
    session.flush()
    return True


def seed_database() -> dict[str, Any]:
    """Insert deterministic fictional training data and commit it atomically."""
    created: list[str] = []
    occurred_at = datetime(2026, 12, 1, 14, 35, 0)

    try:
        with SessionLocal() as session:
            with session.begin():
                analyst, was_created = upsert_row(
                    session,
                    User,
                    {"username": "demo.fraud.analyst"},
                    {
                        "email": "demo.fraud.analyst@example.test",
                        "full_name": "Demo Fraud Analyst",
                        "role": UserRole.ANALYST,
                        "is_active": True,
                    },
                )
                if was_created:
                    created.append("users")

                policy, was_created = upsert_row(
                    session,
                    Policy,
                    {
                        "document_name": POLICY_DOCUMENT_NAME,
                        "version": POLICY_VERSION,
                    },
                    {
                        "title": "FICTIONAL Fraud Investigation Training Policy - Not a Real Bank Policy",
                        "description": (
                            "Synthetic training material created only for the FinTrust capstone. "
                            "It is not an actual FinTrust policy, not a real bank policy, and must "
                            "not be used for operational decisions."
                        ),
                        "document_type": "fictional_training_policy",
                        "effective_date": None,
                        "is_active": True,
                        "document_metadata": {
                            "fictional": True,
                            "training_only": True,
                            "not_a_real_bank_policy": True,
                            "owner": "Synthetic capstone training dataset",
                            "document_name": POLICY_DOCUMENT_NAME,
                            "version": POLICY_VERSION,
                        },
                    },
                )
                if was_created:
                    created.append("policies")

                customer_history, was_created = upsert_row(
                    session,
                    CustomerHistory,
                    {"customer_id": CUSTOMER_ID},
                    {
                        "total_transactions": 128,
                        "average_transaction_amount": Decimal("8500.0000"),
                        "typical_currency": "INR",
                        "home_location": "Bengaluru",
                        "frequent_locations": ["Bengaluru", "Chennai", "Hyderabad"],
                        "known_device_count": 3,
                        "prior_fraud_cases": 0,
                        "account_age_days": 1450,
                        "last_transaction_at": occurred_at,
                    },
                )
                if was_created:
                    created.append("customer_history")

                case, was_created = upsert_row(
                    session,
                    Case,
                    {"case_number": CASE_NUMBER},
                    {
                        "customer_id": CUSTOMER_ID,
                        "assigned_analyst": analyst,
                        "status": CaseStatus.INVESTIGATING,
                        "priority": CasePriority.HIGH,
                        "title": "Synthetic location, device, and authentication mismatch",
                        "description": (
                            "Fictional training case involving a Bengaluru-reported customer location, "
                            "a Mumbai-associated transaction, an unrecognized device, and unconfirmed authentication."
                        ),
                        "complaint_text": (
                            "Customer CUST-1024 says they never made transaction TXN-98765 for INR 45000. "
                            "The customer-reported location is Bengaluru, while the transaction-associated "
                            "location is Mumbai. The device is unrecognized and authentication was not confirmed. "
                            "Please investigate missing evidence and provide a policy-grounded report."
                        ),
                        "primary_transaction_reference": TRANSACTION_REFERENCE,
                        "customer_reported_location": "Bengaluru",
                        "risk_score": Decimal("86.50"),
                        "opened_at": occurred_at,
                        "closed_at": None,
                    },
                )
                if was_created:
                    created.append("cases")

                device, was_created = upsert_row(
                    session,
                    Device,
                    {"device_fingerprint": "synthetic-unrecognized-device-cust-1024"},
                    {
                        "customer_id": CUSTOMER_ID,
                        "label": "Unrecognized synthetic device",
                        "platform": "unknown",
                        "ip_address": "203.0.113.10",
                        "user_agent": "SyntheticTrainingDevice/1.0 (fictional)",
                        "is_recognized": False,
                        "first_seen_at": occurred_at,
                        "last_seen_at": occurred_at,
                    },
                )
                if was_created:
                    created.append("devices")

                transaction, was_created = upsert_row(
                    session,
                    Transaction,
                    {"transaction_reference": TRANSACTION_REFERENCE},
                    {
                        "case": case,
                        "device": device,
                        "transaction_type": TransactionType.PURCHASE,
                        "channel": TransactionChannel.ONLINE,
                        "status": TransactionStatus.POSTED,
                        "amount": Decimal("45000.0000"),
                        "currency": "INR",
                        "merchant_name": "Synthetic Online Merchant",
                        "merchant_category": "electronics",
                        "transaction_location": "Mumbai",
                        "authentication_status": AuthenticationStatus.NOT_CONFIRMED,
                        "details": {
                            "fictional": True,
                            "training_only": True,
                            "customer_reported_location": "Bengaluru",
                            "transaction_associated_location": "Mumbai",
                            "device_recognition": "unrecognized",
                            "authentication": "not_confirmed",
                        },
                        "occurred_at": occurred_at,
                    },
                )
                if was_created:
                    created.append("transactions")

                chunk_definitions = [
                    (
                        0,
                        "1. Fictional scope and limitation",
                        (
                            "This document is a fictional training artifact for the FinTrust capstone. "
                            "It is not a real bank policy and does not authorize, require, or prohibit "
                            "any operational banking action."
                        ),
                        [0.11, 0.05, -0.02, 0.19, 0.08, -0.01, 0.04, 0.13],
                        43,
                    ),
                    (
                        1,
                        "2. Synthetic location mismatch review",
                        (
                            "For training only, a material difference between a customer-reported location "
                            "and a transaction-associated location may be recorded as a risk indicator. "
                            "The fictional Bengaluru and Mumbai locations in this dataset are synthetic inputs."
                        ),
                        [0.21, -0.04, 0.09, 0.16, -0.03, 0.06, 0.02, 0.18],
                        51,
                    ),
                    (
                        2,
                        "3. Synthetic device and authentication review",
                        (
                            "For training only, an unrecognized device combined with authentication that is "
                            "not confirmed may increase review priority. Such evidence is not independently "
                            "sufficient for a fraud conclusion in this fictional example."
                        ),
                        [-0.06, 0.14, 0.17, 0.03, 0.12, -0.08, 0.2, 0.01],
                        47,
                    ),
                ]

                for chunk_index, section, content, embedding, token_count in chunk_definitions:
                    _, chunk_created = upsert_row(
                        session,
                        PolicyChunk,
                        {"policy_id": policy.id, "chunk_index": chunk_index},
                        {
                            "section": section,
                            "content": content,
                            "embedding": embedding,
                            "chunk_metadata": {
                                "document_name": POLICY_DOCUMENT_NAME,
                                "version": POLICY_VERSION,
                                "section": section,
                                "chunk_index": chunk_index,
                                "fictional": True,
                                "training_only": True,
                                "not_a_real_bank_policy": True,
                                "embedding_note": "Synthetic JSON vector for demonstration only",
                            },
                            "token_count": token_count,
                        },
                    )
                    if chunk_created and "policy_chunks" not in created:
                        created.append("policy_chunks")

                evidence_definitions = [
                    (
                        "EVD-BFS-FRD-1001-001",
                        EvidenceType.CUSTOMER_STATEMENT,
                        "Customer-reported location",
                        "The customer-reported location for this synthetic case is Bengaluru.",
                        "synthetic_customer_statement",
                        Decimal("90.00"),
                        {"location": "Bengaluru", "fictional": True},
                    ),
                    (
                        "EVD-BFS-FRD-1001-002",
                        EvidenceType.LOCATION,
                        "Transaction-associated location",
                        "The transaction-associated location for this synthetic case is Mumbai.",
                        "synthetic_transaction_metadata",
                        Decimal("88.00"),
                        {"location": "Mumbai", "fictional": True},
                    ),
                    (
                        "EVD-BFS-FRD-1001-003",
                        EvidenceType.DEVICE,
                        "Unrecognized device",
                        "The transaction was associated with a synthetic device not recognized for the customer.",
                        "synthetic_device_telemetry",
                        Decimal("84.00"),
                        {"is_recognized": False, "fictional": True},
                    ),
                    (
                        "EVD-BFS-FRD-1001-004",
                        EvidenceType.AUTHENTICATION,
                        "Authentication not confirmed",
                        "Authentication was not confirmed for the synthetic transaction.",
                        "synthetic_authentication_log",
                        Decimal("82.00"),
                        {"authentication_status": "not_confirmed", "fictional": True},
                    ),
                ]

                for reference, evidence_type, title, summary, source, confidence, details in evidence_definitions:
                    _, evidence_created = upsert_row(
                        session,
                        EvidenceRecord,
                        {"evidence_reference": reference},
                        {
                            "case": case,
                            "transaction": transaction,
                            "evidence_type": evidence_type,
                            "title": title,
                            "summary": summary,
                            "source": source,
                            "confidence": confidence,
                            "details": details,
                            "collected_at": occurred_at,
                        },
                    )
                    if evidence_created and "evidence_records" not in created:
                        created.append("evidence_records")

                agent_run, was_created = upsert_row(
                    session,
                    AgentRun,
                    {"run_reference": "RUN-BFS-FRD-1001-001"},
                    {
                        "case": case,
                        "agent_name": "synthetic_fraud_triage_agent",
                        "status": AgentRunStatus.COMPLETED,
                        "input_payload": {
                            "case_number": CASE_NUMBER,
                            "customer_id": CUSTOMER_ID,
                            "transaction_reference": TRANSACTION_REFERENCE,
                            "fictional": True,
                        },
                        "output_payload": {
                            "risk_indicators": [
                                "customer-reported location Bengaluru differs from transaction location Mumbai",
                                "device unrecognized",
                                "authentication not confirmed",
                            ],
                            "recommended_next_step": "collect additional customer and authentication evidence",
                            "fictional": True,
                        },
                        "error_message": None,
                        "started_at": occurred_at,
                        "completed_at": occurred_at,
                    },
                )
                if was_created:
                    created.append("agent_runs")

                report, was_created = upsert_row(
                    session,
                    InvestigationReport,
                    {"report_reference": "RPT-BFS-FRD-1001-001"},
                    {
                        "case": case,
                        "agent_run": agent_run,
                        "created_by_user": analyst,
                        "report_type": ReportType.INITIAL,
                        "status": ReportStatus.DRAFT,
                        "title": "Synthetic initial investigation report",
                        "summary": (
                            "Fictional training report: Bengaluru/Mumbai location mismatch, unrecognized device, "
                            "and unconfirmed authentication justify additional review but not a final conclusion."
                        ),
                        "content": (
                            "This is synthetic capstone training content, not a real bank investigation. "
                            "Evidence indicates a location mismatch, unrecognized device, and authentication "
                            "that was not confirmed. Additional evidence is required."
                        ),
                        "recommendations": [
                            "Verify customer contact and travel context",
                            "Review authentication telemetry",
                            "Compare recent device history",
                        ],
                        "confidence": Decimal("78.00"),
                    },
                )
                if was_created:
                    created.append("investigation_reports")

                _, was_created = upsert_row(
                    session,
                    AnalystDecision,
                    {"decision_reference": "DEC-BFS-FRD-1001-001"},
                    {
                        "case": case,
                        "analyst": analyst,
                        "report": report,
                        "decision": DecisionType.MORE_INFORMATION_REQUIRED,
                        "rationale": (
                            "Synthetic analyst decision: risk indicators are material, but the fictional evidence "
                            "is insufficient for a final fraud conclusion."
                        ),
                        "confidence": Decimal("74.00"),
                        "decided_at": occurred_at,
                    },
                )
                if was_created:
                    created.append("analyst_decisions")

                audit_entries = [
                    (
                        "AUD-BFS-FRD-1001-001",
                        ActorType.SYSTEM,
                        "training_case_seeded",
                        "case",
                        CASE_NUMBER,
                        {"synthetic": True, "customer_id": CUSTOMER_ID},
                        None,
                    ),
                    (
                        "AUD-BFS-FRD-1001-002",
                        ActorType.AGENT,
                        "agent_run_completed",
                        "agent_run",
                        "RUN-BFS-FRD-1001-001",
                        {"synthetic": True, "agent_name": "synthetic_fraud_triage_agent"},
                        None,
                    ),
                    (
                        "AUD-BFS-FRD-1001-003",
                        ActorType.USER,
                        "analyst_decision_recorded",
                        "analyst_decision",
                        "DEC-BFS-FRD-1001-001",
                        {"synthetic": True, "decision": "more_information_required"},
                        analyst,
                    ),
                ]
                audit_created = False
                for reference, actor_type, action, entity_type, entity_id, details, actor_user in audit_entries:
                    audit_created = ensure_audit_log(
                        session,
                        audit_reference=reference,
                        case=case,
                        actor_type=actor_type,
                        action=action,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        details=details,
                        actor_user=actor_user,
                    ) or audit_created
                if audit_created:
                    created.append("audit_logs")

                summary = {
                    "case_number": case.case_number,
                    "customer_id": case.customer_id,
                    "transaction_reference": transaction.transaction_reference,
                    "amount": str(transaction.amount),
                    "currency": transaction.currency,
                    "customer_reported_location": case.customer_reported_location,
                    "transaction_associated_location": transaction.transaction_location,
                    "device_recognized": device.is_recognized,
                    "authentication_status": transaction.authentication_status.value,
                    "policy_document_name": policy.document_name,
                    "policy_version": policy.version,
                    "tables_with_new_rows": sorted(created),
                    "fictional_training_data": True,
                }

        logger.info("Synthetic database seed completed", extra={"case_number": CASE_NUMBER})
        return summary
    except SQLAlchemyError:
        logger.exception("Database seed failed; transaction rolled back")
        raise


if __name__ == "__main__":
    initialize_database()
    print(json.dumps(seed_database(), indent=2))
