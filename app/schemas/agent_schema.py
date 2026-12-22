import enum
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.case_schema import ComplaintExtraction
from app.schemas.evidence_schema import CustomerHistoryEvidence, TransactionDeviceEvidenceBundle
from app.schemas.report_schema import RAGAnswer


class AgentSchemaModel(BaseModel):
    """Base model for shared agent input and output schemas."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class AgentExecutionStatus(str, enum.Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class BaseAgentResult(AgentSchemaModel):
    agent_name: str
    case_number: str
    status: AgentExecutionStatus
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ComplaintIntakeResult(BaseAgentResult):
    extraction: ComplaintExtraction | None = None


class EvidenceRetrievalInput(AgentSchemaModel):
    case_number: str = Field(min_length=1, max_length=64)
    transaction_reference: str | None = Field(default=None, max_length=64)


class EvidenceRetrievalResult(BaseAgentResult):
    evidence_bundle: TransactionDeviceEvidenceBundle | None = None


class RiskSeverity(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ObservedRiskIndicator(AgentSchemaModel):
    """An observed, evidence-backed indicator; never a final fraud verdict."""

    code: str
    description: str
    severity: RiskSeverity
    source_evidence_references: list[str] = Field(default_factory=list)
    source_database_ids: dict[str, int] = Field(default_factory=dict)
    observed_timestamps: list[datetime] = Field(default_factory=list)
    supporting_facts: dict[str, Any] = Field(default_factory=dict)


class RiskAssessmentInput(AgentSchemaModel):
    case_number: str = Field(min_length=1, max_length=64)
    customer_id: str | None = Field(default=None, max_length=64)
    extraction: ComplaintExtraction | None = None
    evidence_bundle: TransactionDeviceEvidenceBundle | None = None
    customer_history: CustomerHistoryEvidence | None = None


class RiskAssessmentResult(BaseAgentResult):
    indicators: list[ObservedRiskIndicator] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    dispute_history_summary: dict[str, Any] = Field(default_factory=dict)
    final_fraud_verdict: str | None = None
    no_final_fraud_verdict: bool = True


class PolicyRetrievalInput(AgentSchemaModel):
    case_number: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=5000)
    top_k: int | None = Field(default=None, ge=1, le=20)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)


class PolicyRetrievalResult(BaseAgentResult):
    question: str
    rag_answer: RAGAnswer | None = None
    abstained: bool = True
    citation_count: int = 0


class ReviewRoute(str, enum.Enum):
    STANDARD_HUMAN_REVIEW = "standard_human_review"
    ENHANCED_HUMAN_REVIEW = "enhanced_human_review"
    EVIDENCE_COMPLETION_REVIEW = "evidence_completion_review"


class ReviewPriority(str, enum.Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ReportingInput(AgentSchemaModel):
    case_number: str = Field(min_length=1, max_length=64)
    customer_id: str = Field(min_length=1, max_length=64)
    complaint_result: ComplaintIntakeResult | None = None
    evidence_result: EvidenceRetrievalResult | None = None
    risk_result: RiskAssessmentResult | None = None
    policy_result: PolicyRetrievalResult | None = None


class NormalizedInvestigationReport(AgentSchemaModel):
    case_number: str
    customer_id: str
    title: str
    summary: str
    allegation_category: str | None = None
    complaint_extraction: ComplaintExtraction | None = None
    evidence: TransactionDeviceEvidenceBundle | None = None
    risk_assessment: RiskAssessmentResult | None = None
    policy_answer: RAGAnswer | None = None
    observed_evidence_references: list[str] = Field(default_factory=list)
    observed_database_ids: dict[str, int] = Field(default_factory=dict)
    missing_information: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    recommended_review_route: ReviewRoute
    review_priority: ReviewPriority = ReviewPriority.MEDIUM
    human_review_required: bool = True
    final_fraud_verdict: str | None = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    fictional_data_notice: str = (
        "This normalized report uses synthetic capstone data and fictional policy material. "
        "It is not a final fraud verdict, authorization decision, or real bank guidance."
    )


class ReportingResult(BaseAgentResult):
    report: NormalizedInvestigationReport | None = None


class HumanDecisionType(str, enum.Enum):
    FRAUD_CONFIRMED = "fraud_confirmed"
    FALSE_POSITIVE = "false_positive"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    ESCALATED = "escalated"
    MORE_INFORMATION_REQUIRED = "more_information_required"
    ROUTE_APPROVED = "route_approved"
    ROUTE_REJECTED = "route_rejected"


class HumanReviewInput(AgentSchemaModel):
    case_number: str = Field(min_length=1, max_length=64)
    analyst_username: str = Field(min_length=1, max_length=100)
    decision: HumanDecisionType
    rationale: str = Field(min_length=20, max_length=5000)
    confidence: Decimal | None = Field(default=None, ge=0, le=100)
    report_reference: str | None = Field(default=None, max_length=64)
    decision_reference: str | None = Field(default=None, max_length=64)
    decision_source: Literal["human_analyst"] = "human_analyst"
    human_decision_confirmed: bool
    decided_at: datetime | None = None

    @field_validator("rationale")
    @classmethod
    def rationale_must_contain_content(cls, value: str) -> str:
        if not value.strip() or len(value.strip()) < 20:
            raise ValueError("rationale must contain at least 20 non-blank characters")
        return value.strip()

    @field_validator("human_decision_confirmed")
    @classmethod
    def human_decision_must_be_confirmed(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("human_decision_confirmed must be true for a recorded human decision")
        return value


class HumanReviewResult(BaseAgentResult):
    decision_recorded: bool = False
    already_recorded: bool = False
    decision_reference: str | None = None
    decision: str | None = None
    analyst_username: str | None = None
    report_reference: str | None = None
    audit_reference: str | None = None
    rationale_recorded: bool = False
    validation_only: bool = False
    autonomous_decision_made: bool = False
    decided_at: datetime | None = None
