import logging

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.models import Case, EvidenceRecord, EvidenceType, Transaction
from app.schemas.evidence_schema import (
    CaseContext,
    StoredEvidenceRecord,
    TransactionDeviceEvidenceBundle,
    TransactionEvidence,
)
from app.tools.device_tool import device_to_schema

logger = logging.getLogger(__name__)


class TransactionToolError(RuntimeError):
    pass


class CaseNotFoundError(TransactionToolError):
    pass


def case_to_schema(case: Case) -> CaseContext:
    return CaseContext(
        case_id=case.id,
        case_number=case.case_number,
        customer_id=case.customer_id,
        status=case.status.value,
        priority=case.priority.value,
        title=case.title,
        description=case.description,
        customer_reported_location=case.customer_reported_location,
        risk_score=case.risk_score,
        opened_at=case.opened_at,
        closed_at=case.closed_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def transaction_to_schema(transaction: Transaction) -> TransactionEvidence:
    return TransactionEvidence(
        transaction_id=transaction.id,
        transaction_reference=transaction.transaction_reference,
        case_id=transaction.case_id,
        device_id=transaction.device_id,
        transaction_type=transaction.transaction_type.value,
        channel=transaction.channel.value,
        status=transaction.status.value,
        amount=transaction.amount,
        currency=transaction.currency,
        merchant_name=transaction.merchant_name,
        merchant_category=transaction.merchant_category,
        transaction_location=transaction.transaction_location,
        authentication_status=transaction.authentication_status.value,
        details=dict(transaction.details or {}),
        occurred_at=transaction.occurred_at,
        created_at=transaction.created_at,
        updated_at=transaction.updated_at,
    )


def evidence_record_to_schema(record: EvidenceRecord) -> StoredEvidenceRecord:
    return StoredEvidenceRecord(
        evidence_record_id=record.id,
        evidence_reference=record.evidence_reference,
        case_id=record.case_id,
        transaction_id=record.transaction_id,
        evidence_type=record.evidence_type.value,
        title=record.title,
        summary=record.summary,
        source=record.source,
        confidence=record.confidence,
        details=dict(record.details or {}),
        collected_at=record.collected_at,
        created_at=record.created_at,
    )


class TransactionEvidenceTool:
    """Approved read-only transaction and related evidence access."""

    name = "transaction_tool"

    def get_case_evidence_bundle(
        self,
        session: Session,
        *,
        case_number: str,
        transaction_reference: str | None = None,
    ) -> TransactionDeviceEvidenceBundle:
        """
        Read case, transaction, device, and stored evidence rows.

        This method only executes SELECT statements through the supplied session. It never
        inserts, updates, deletes, commits, or treats absent evidence as present.
        """
        if not case_number or not case_number.strip():
            raise ValueError("case_number cannot be blank")
        normalized_case_number = case_number.strip()
        case = session.scalar(select(Case).where(Case.case_number == normalized_case_number))
        if case is None:
            raise CaseNotFoundError(f"Case {normalized_case_number} was not found")

        missing_evidence: list[str] = []
        warnings: list[str] = []

        transaction_statement = (
            select(Transaction)
            .where(Transaction.case_id == case.id)
            .order_by(Transaction.occurred_at.desc(), Transaction.id.desc())
        )
        if transaction_reference:
            transaction_statement = transaction_statement.where(
                Transaction.transaction_reference == transaction_reference.strip()
            )
        transaction = session.scalar(transaction_statement)

        if transaction is None:
            if transaction_reference:
                missing_evidence.append(
                    f"transaction {transaction_reference.strip()} associated with the case"
                )
            else:
                missing_evidence.append("transaction associated with the case")
        elif transaction_reference is None:
            transaction_count = len(
                session.scalars(select(Transaction).where(Transaction.case_id == case.id)).all()
            )
            if transaction_count > 1:
                warnings.append(
                    "multiple case transactions exist; the most recent transaction was selected"
                )

        device = transaction.device if transaction is not None else None
        if transaction is not None and device is None:
            missing_evidence.append("device associated with the transaction")

        evidence_statement = (
            select(EvidenceRecord)
            .where(EvidenceRecord.case_id == case.id)
            .order_by(EvidenceRecord.collected_at.asc(), EvidenceRecord.id.asc())
        )
        if transaction is not None:
            evidence_statement = evidence_statement.where(
                or_(
                    EvidenceRecord.transaction_id == transaction.id,
                    EvidenceRecord.transaction_id.is_(None),
                )
            )
        evidence_rows = session.scalars(evidence_statement).all()
        evidence_records = [evidence_record_to_schema(row) for row in evidence_rows]

        if not evidence_records:
            missing_evidence.append("stored evidence records")
        if not any(
            record.evidence_type == EvidenceType.AUTHENTICATION.value for record in evidence_records
        ):
            missing_evidence.append("authentication evidence record")
        if not any(record.evidence_type == EvidenceType.DEVICE.value for record in evidence_records):
            missing_evidence.append("device evidence record")

        bundle = TransactionDeviceEvidenceBundle(
            case_context=case_to_schema(case),
            transaction=transaction_to_schema(transaction) if transaction is not None else None,
            device=device_to_schema(device) if device is not None else None,
            evidence_records=evidence_records,
            missing_evidence=missing_evidence,
            retrieval_warnings=warnings,
        )
        logger.info(
            "Read-only transaction evidence bundle retrieved",
            extra={
                "case_number": normalized_case_number,
                "transaction_present": transaction is not None,
                "device_present": device is not None,
                "evidence_record_count": len(evidence_records),
                "missing_evidence_count": len(missing_evidence),
            },
        )
        return bundle
