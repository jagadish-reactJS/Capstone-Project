from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvidenceSchemaModel(BaseModel):
    """Base model for evidence transfer objects shared by tools and agents."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class CaseContext(EvidenceSchemaModel):
    case_id: int = Field(gt=0)
    case_number: str
    customer_id: str
    status: str
    priority: str
    title: str
    description: str | None = None
    customer_reported_location: str | None = None
    risk_score: Decimal | None = None
    opened_at: datetime
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DeviceEvidence(EvidenceSchemaModel):
    device_id: int = Field(gt=0)
    device_fingerprint: str
    customer_id: str
    label: str | None = None
    platform: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    is_recognized: bool
    first_seen_at: datetime
    last_seen_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TransactionEvidence(EvidenceSchemaModel):
    transaction_id: int = Field(gt=0)
    transaction_reference: str
    case_id: int | None = Field(default=None, gt=0)
    device_id: int | None = Field(default=None, gt=0)
    transaction_type: str
    channel: str
    status: str
    amount: Decimal = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3)
    merchant_name: str | None = None
    merchant_category: str | None = None
    transaction_location: str | None = None
    authentication_status: str
    details: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime
    created_at: datetime
    updated_at: datetime


class StoredEvidenceRecord(EvidenceSchemaModel):
    evidence_record_id: int = Field(gt=0)
    evidence_reference: str
    case_id: int = Field(gt=0)
    transaction_id: int | None = Field(default=None, gt=0)
    evidence_type: str
    title: str
    summary: str
    source: str
    confidence: Decimal | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    collected_at: datetime
    created_at: datetime


class CustomerHistoryEvidence(EvidenceSchemaModel):
    customer_history_id: int = Field(gt=0)
    customer_id: str
    total_transactions: int = Field(ge=0)
    average_transaction_amount: Decimal | None = None
    typical_currency: str = Field(min_length=3, max_length=3)
    home_location: str | None = None
    frequent_locations: list[str] = Field(default_factory=list)
    known_device_count: int = Field(ge=0)
    prior_fraud_cases: int = Field(ge=0)
    account_age_days: int | None = Field(default=None, ge=0)
    last_transaction_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PolicyChunkEvidence(EvidenceSchemaModel):
    chunk_id: int = Field(gt=0)
    policy_id: int = Field(gt=0)
    document_name: str
    version: str
    section: str
    chunk_index: int = Field(ge=0)
    content: str
    chunk_metadata: dict[str, Any] = Field(default_factory=dict)
    has_embedding: bool
    created_at: datetime
    updated_at: datetime


class TransactionDeviceEvidenceBundle(EvidenceSchemaModel):
    """Normalized read-only evidence bundle returned by approved evidence tools."""

    case_context: CaseContext
    transaction: TransactionEvidence | None = None
    device: DeviceEvidence | None = None
    evidence_records: list[StoredEvidenceRecord] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    retrieval_warnings: list[str] = Field(default_factory=list)
    source_tools: list[str] = Field(
        default_factory=lambda: ["transaction_tool", "device_tool"]
    )
    read_only: bool = True
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
