from __future__ import annotations

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    event,
    false,
    func,
    true,
)
from sqlalchemy.ext.mutable import MutableDict, MutableList
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.connection import Base


def enum_values(enum_class: type[enum.Enum]) -> list[str]:
    return [str(member.value) for member in enum_class]


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        server_onupdate=func.now(),
        nullable=False,
    )


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    ANALYST = "analyst"
    INVESTIGATOR = "investigator"
    AUDITOR = "auditor"
    SYSTEM = "system"


class CaseStatus(str, enum.Enum):
    OPEN = "open"
    TRIAGE = "triage"
    INVESTIGATING = "investigating"
    ESCALATED = "escalated"
    CLOSED = "closed"


class CasePriority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TransactionType(str, enum.Enum):
    PURCHASE = "purchase"
    TRANSFER = "transfer"
    WITHDRAWAL = "withdrawal"
    DEPOSIT = "deposit"
    PAYMENT = "payment"


class TransactionChannel(str, enum.Enum):
    ONLINE = "online"
    MOBILE = "mobile"
    ATM = "atm"
    POS = "pos"
    BRANCH = "branch"
    WIRE = "wire"


class TransactionStatus(str, enum.Enum):
    PENDING = "pending"
    POSTED = "posted"
    DECLINED = "declined"
    REVERSED = "reversed"


class AuthenticationStatus(str, enum.Enum):
    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not_confirmed"
    UNKNOWN = "unknown"


class EvidenceType(str, enum.Enum):
    LOCATION = "location"
    DEVICE = "device"
    AUTHENTICATION = "authentication"
    BEHAVIORAL = "behavioral"
    DOCUMENT = "document"
    NETWORK = "network"
    CUSTOMER_STATEMENT = "customer_statement"
    POLICY_ANALYSIS = "policy_analysis"


class ReportType(str, enum.Enum):
    INITIAL = "initial"
    INTERIM = "interim"
    FINAL = "final"


class ReportStatus(str, enum.Enum):
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class DecisionType(str, enum.Enum):
    FRAUD_CONFIRMED = "fraud_confirmed"
    FALSE_POSITIVE = "false_positive"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    ESCALATED = "escalated"
    MORE_INFORMATION_REQUIRED = "more_information_required"
    ROUTE_APPROVED = "route_approved"
    ROUTE_REJECTED = "route_rejected"


class ActorType(str, enum.Enum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class AgentRunStatus(str, enum.Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AppendOnlyAuditError(RuntimeError):
    pass


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, values_callable=enum_values, validate_strings=True, length=30),
        nullable=False,
    )
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    assigned_cases: Mapped[list["Case"]] = relationship(back_populates="assigned_analyst")
    analyst_decisions: Mapped[list["AnalystDecision"]] = relationship(back_populates="analyst")
    investigation_reports: Mapped[list["InvestigationReport"]] = relationship(
        back_populates="created_by_user"
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="actor_user")

    __table_args__ = (
        Index("ix_users_role_active", "role", "is_active"),
    )


class Case(TimestampMixin, Base):
    __tablename__ = "cases"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    case_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    customer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    assigned_analyst_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[CaseStatus] = mapped_column(
        SAEnum(CaseStatus, values_callable=enum_values, validate_strings=True, length=30),
        default=CaseStatus.OPEN,
        nullable=False,
    )
    priority: Mapped[CasePriority] = mapped_column(
        SAEnum(CasePriority, values_callable=enum_values, validate_strings=True, length=20),
        default=CasePriority.MEDIUM,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    complaint_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_transaction_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    customer_reported_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    risk_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    assigned_analyst: Mapped[User | None] = relationship(back_populates="assigned_cases")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="case")
    evidence_records: Mapped[list["EvidenceRecord"]] = relationship(back_populates="case")
    investigation_reports: Mapped[list["InvestigationReport"]] = relationship(back_populates="case")
    analyst_decisions: Mapped[list["AnalystDecision"]] = relationship(back_populates="case")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="case")
    agent_runs: Mapped[list["AgentRun"]] = relationship(back_populates="case")

    __table_args__ = (
        CheckConstraint(
            "risk_score IS NULL OR (risk_score >= 0 AND risk_score <= 100)",
            name="risk_score_range",
        ),
        Index("ix_cases_customer_status", "customer_id", "status"),
        Index("ix_cases_status_priority", "status", "priority"),
        Index("ix_cases_analyst_status", "assigned_analyst_id", "status"),
    )


class Device(TimestampMixin, Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    device_fingerprint: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    customer_id: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    platform: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_recognized: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    transactions: Mapped[list["Transaction"]] = relationship(back_populates="device")

    __table_args__ = (
        Index("ix_devices_customer_recognized", "customer_id", "is_recognized"),
        Index("ix_devices_last_seen", "last_seen_at"),
    )


class Transaction(TimestampMixin, Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transaction_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    case_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("cases.id", ondelete="SET NULL"),
        nullable=True,
    )
    device_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
    )
    transaction_type: Mapped[TransactionType] = mapped_column(
        SAEnum(TransactionType, values_callable=enum_values, validate_strings=True, length=30),
        nullable=False,
    )
    channel: Mapped[TransactionChannel] = mapped_column(
        SAEnum(TransactionChannel, values_callable=enum_values, validate_strings=True, length=30),
        nullable=False,
    )
    status: Mapped[TransactionStatus] = mapped_column(
        SAEnum(TransactionStatus, values_callable=enum_values, validate_strings=True, length=30),
        default=TransactionStatus.POSTED,
        nullable=False,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    merchant_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    merchant_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    transaction_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    authentication_status: Mapped[AuthenticationStatus] = mapped_column(
        SAEnum(
            AuthenticationStatus,
            values_callable=enum_values,
            validate_strings=True,
            length=30,
        ),
        default=AuthenticationStatus.UNKNOWN,
        nullable=False,
    )
    details: Mapped[dict[str, Any] | None] = mapped_column(
        MutableDict.as_mutable(JSON), nullable=True
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    case: Mapped[Case | None] = relationship(back_populates="transactions")
    device: Mapped[Device | None] = relationship(back_populates="transactions")
    evidence_records: Mapped[list["EvidenceRecord"]] = relationship(back_populates="transaction")

    __table_args__ = (
        CheckConstraint("amount > 0", name="transaction_amount_positive"),
        Index("ix_transactions_case_occurred", "case_id", "occurred_at"),
        Index("ix_transactions_device_occurred", "device_id", "occurred_at"),
        Index("ix_transactions_status_channel", "status", "channel"),
    )


class CustomerHistory(TimestampMixin, Base):
    __tablename__ = "customer_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    customer_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    total_transactions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    average_transaction_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(19, 4), nullable=True
    )
    typical_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    home_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    frequent_locations: Mapped[list[str] | None] = mapped_column(
        MutableList.as_mutable(JSON), nullable=True
    )
    known_device_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prior_fraud_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    account_age_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_transaction_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        CheckConstraint("total_transactions >= 0", name="total_transactions_nonnegative"),
        CheckConstraint("known_device_count >= 0", name="known_device_count_nonnegative"),
        CheckConstraint("prior_fraud_cases >= 0", name="prior_fraud_cases_nonnegative"),
        CheckConstraint(
            "account_age_days IS NULL OR account_age_days >= 0",
            name="account_age_days_nonnegative",
        ),
    )


class Policy(TimestampMixin, Base):
    __tablename__ = "policies"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_type: Mapped[str] = mapped_column(
        String(100), nullable=False, default="fraud_investigation"
    )
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    document_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        MutableDict.as_mutable(JSON), nullable=True
    )

    chunks: Mapped[list["PolicyChunk"]] = relationship(
        back_populates="policy", cascade="all, delete-orphan", order_by="PolicyChunk.chunk_index"
    )

    __table_args__ = (
        UniqueConstraint("document_name", "version", name="policy_document_version"),
        Index("ix_policies_active_type", "is_active", "document_type"),
    )


class PolicyChunk(TimestampMixin, Base):
    __tablename__ = "policy_chunks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    policy_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("policies.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    section: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        MutableList.as_mutable(JSON), nullable=True
    )
    chunk_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        MutableDict.as_mutable(JSON), nullable=True
    )
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    policy: Mapped[Policy] = relationship(back_populates="chunks")

    __table_args__ = (
        UniqueConstraint("policy_id", "chunk_index", name="policy_chunk_index"),
        CheckConstraint("chunk_index >= 0", name="chunk_index_nonnegative"),
        CheckConstraint(
            "token_count IS NULL OR token_count >= 0",
            name="token_count_nonnegative",
        ),
        Index("ix_policy_chunks_section", "section"),
    )


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    evidence_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    case_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    transaction_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_type: Mapped[EvidenceType] = mapped_column(
        SAEnum(EvidenceType, values_callable=enum_values, validate_strings=True, length=40),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(
        MutableDict.as_mutable(JSON), nullable=True
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    case: Mapped[Case] = relationship(back_populates="evidence_records")
    transaction: Mapped[Transaction | None] = relationship(back_populates="evidence_records")

    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 100)",
            name="confidence_range",
        ),
        Index("ix_evidence_case_type", "case_id", "evidence_type"),
        Index("ix_evidence_transaction_type", "transaction_id", "evidence_type"),
    )


class InvestigationReport(TimestampMixin, Base):
    __tablename__ = "investigation_reports"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    report_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    case_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    agent_run_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("agent_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    report_type: Mapped[ReportType] = mapped_column(
        SAEnum(ReportType, values_callable=enum_values, validate_strings=True, length=20),
        nullable=False,
    )
    status: Mapped[ReportStatus] = mapped_column(
        SAEnum(ReportStatus, values_callable=enum_values, validate_strings=True, length=30),
        default=ReportStatus.DRAFT,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    recommendations: Mapped[list[str] | None] = mapped_column(
        MutableList.as_mutable(JSON), nullable=True
    )
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    case: Mapped[Case] = relationship(back_populates="investigation_reports")
    agent_run: Mapped[AgentRun | None] = relationship(back_populates="investigation_reports")
    created_by_user: Mapped[User | None] = relationship(back_populates="investigation_reports")
    analyst_decisions: Mapped[list["AnalystDecision"]] = relationship(back_populates="report")

    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 100)",
            name="confidence_range",
        ),
        Index("ix_reports_case_type_status", "case_id", "report_type", "status"),
    )


class AnalystDecision(TimestampMixin, Base):
    __tablename__ = "analyst_decisions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    decision_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    case_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    analyst_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    report_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("investigation_reports.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision: Mapped[DecisionType] = mapped_column(
        SAEnum(DecisionType, values_callable=enum_values, validate_strings=True, length=50),
        nullable=False,
    )
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    case: Mapped[Case] = relationship(back_populates="analyst_decisions")
    analyst: Mapped[User | None] = relationship(back_populates="analyst_decisions")
    report: Mapped[InvestigationReport | None] = relationship(back_populates="analyst_decisions")

    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 100)",
            name="confidence_range",
        ),
        Index("ix_decisions_case_decision", "case_id", "decision"),
        Index("ix_decisions_analyst_decided", "analyst_id", "decided_at"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    audit_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    case_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("cases.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_type: Mapped[ActorType] = mapped_column(
        SAEnum(ActorType, values_callable=enum_values, validate_strings=True, length=20),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details: Mapped[dict[str, Any] | None] = mapped_column(
        MutableDict.as_mutable(JSON), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    case: Mapped[Case | None] = relationship(back_populates="audit_logs")
    actor_user: Mapped[User | None] = relationship(back_populates="audit_logs")

    __table_args__ = (
        Index("ix_audit_case_created", "case_id", "created_at"),
        Index("ix_audit_actor_created", "actor_user_id", "created_at"),
        Index("ix_audit_action_created", "action", "created_at"),
    )


class AgentRun(TimestampMixin, Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    case_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("cases.id", ondelete="RESTRICT"),
        nullable=False,
    )
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[AgentRunStatus] = mapped_column(
        SAEnum(AgentRunStatus, values_callable=enum_values, validate_strings=True, length=30),
        default=AgentRunStatus.QUEUED,
        nullable=False,
    )
    input_payload: Mapped[dict[str, Any] | None] = mapped_column(
        MutableDict.as_mutable(JSON), nullable=True
    )
    output_payload: Mapped[dict[str, Any] | None] = mapped_column(
        MutableDict.as_mutable(JSON), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped[Case] = relationship(back_populates="agent_runs")
    investigation_reports: Mapped[list[InvestigationReport]] = relationship(
        back_populates="agent_run"
    )

    __table_args__ = (
        Index("ix_agent_runs_case_status", "case_id", "status"),
        Index("ix_agent_runs_agent_started", "agent_name", "started_at"),
    )


@event.listens_for(AuditLog, "before_update")
def prevent_audit_log_update(mapper: Any, connection: Any, target: AuditLog) -> None:
    raise AppendOnlyAuditError("Audit log records are append-only and cannot be updated")


@event.listens_for(AuditLog, "before_delete")
def prevent_audit_log_delete(mapper: Any, connection: Any, target: AuditLog) -> None:
    raise AppendOnlyAuditError("Audit log records are append-only and cannot be deleted")
