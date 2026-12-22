import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database.models import CasePriority, CaseStatus, UserRole
from app.orchestration.base import OrchestrationFramework, OrchestrationResponse
from app.schemas.agent_schema import HumanDecisionType, HumanReviewResult, NormalizedInvestigationReport


class APIModel(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class LoginRequest(APIModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(APIModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int
    user: "UserResponse"


class UserResponse(APIModel):
    id: int
    username: str
    email: str
    full_name: str
    role: UserRole
    is_active: bool


class CaseCreateRequest(APIModel):
    case_number: str = Field(min_length=3, max_length=64)
    customer_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=3, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    complaint_text: str | None = Field(default=None, max_length=10000)
    primary_transaction_reference: str | None = Field(default=None, max_length=64)
    customer_reported_location: str | None = Field(default=None, max_length=255)
    priority: CasePriority = CasePriority.MEDIUM

    @field_validator("case_number")
    @classmethod
    def validate_case_number(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_.:-]+", value):
            raise ValueError("case_number may contain only letters, numbers, underscore, dot, colon, and hyphen")
        return value


class CaseResponse(APIModel):
    id: int
    case_number: str
    customer_id: str
    assigned_analyst_id: int | None
    status: CaseStatus
    priority: CasePriority
    title: str
    description: str | None
    complaint_text: str | None
    primary_transaction_reference: str | None
    customer_reported_location: str | None
    risk_score: Decimal | None
    opened_at: datetime
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CaseListResponse(APIModel):
    items: list[CaseResponse]
    total: int
    limit: int
    offset: int


class InvestigationStartRequest(APIModel):
    framework: OrchestrationFramework
    complaint_text: str = Field(min_length=10, max_length=10000)
    transaction_reference: str | None = Field(default=None, max_length=64)
    policy_question: str = Field(
        default=(
            "How should an unrecognized device with authentication not confirmed "
            "be reviewed in this fictional policy?"
        ),
        min_length=1,
        max_length=5000,
    )
    thread_id: str | None = Field(default=None, min_length=1, max_length=128)
    top_k: int = Field(default=3, ge=1, le=20)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)

    @field_validator("thread_id")
    @classmethod
    def validate_thread_id(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Za-z0-9_.:-]+", value):
            raise ValueError("thread_id may contain only letters, numbers, underscore, dot, colon, and hyphen")
        return value


class InvestigationStartResponse(APIModel):
    case_id: int
    case_number: str
    framework: OrchestrationFramework
    status: str
    run_reference: str
    report_reference: str | None = None
    human_review_required: bool
    autonomous_decision_made: bool
    errors: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    orchestration: OrchestrationResponse


class InvestigationReportResponse(APIModel):
    case_id: int
    case_number: str
    report_reference: str | None
    agent_run_reference: str | None
    framework: str | None
    status: str | None
    report: NormalizedInvestigationReport | None
    generated_at: datetime | None
    final_fraud_verdict: str | None = None
    notice: str = (
        "This report is decision support only. It is not a final fraud verdict, "
        "refund approval, account-freeze approval, or authorization decision."
    )


class ReviewRequest(APIModel):
    decision: HumanDecisionType
    rationale: str = Field(min_length=20, max_length=5000)
    confidence: Decimal | None = Field(default=None, ge=0, le=100)
    report_reference: str | None = Field(default=None, max_length=64)
    decision_reference: str | None = Field(default=None, max_length=64)
    framework: OrchestrationFramework | None = None
    human_decision_confirmed: bool

    @field_validator("rationale")
    @classmethod
    def validate_rationale(cls, value: str) -> str:
        if len(value.strip()) < 20:
            raise ValueError("rationale must contain at least 20 non-blank characters")
        return value.strip()

    @field_validator("human_decision_confirmed")
    @classmethod
    def validate_confirmation(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("human_decision_confirmed must be true")
        return value


class ReviewResponse(APIModel):
    case_id: int
    case_number: str
    review: HumanReviewResult
    orchestration: OrchestrationResponse | None = None
    autonomous_decision_made: bool = False
    notice: str = (
        "The recorded decision is human-supplied. The AI system did not approve a refund, "
        "freeze an account, or independently make a final fraud decision."
    )


class AuditLogResponse(APIModel):
    id: int
    audit_reference: str
    case_id: int | None
    actor_user_id: int | None
    actor_type: str
    action: str
    entity_type: str
    entity_id: str | None
    details: dict[str, Any] | None
    created_at: datetime


class AuditLogListResponse(APIModel):
    items: list[AuditLogResponse]
    total: int
    limit: int
    offset: int


class UserCreateRequest(APIModel):
    username: str = Field(min_length=3, max_length=100)
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=2, max_length=200)
    role: UserRole
    password: str = Field(min_length=12, max_length=128)
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("email must be a valid email address")
        return value


class UserUpdateRequest(APIModel):
    email: str | None = Field(default=None, min_length=3, max_length=255)
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    role: UserRole | None = None
    password: str | None = Field(default=None, min_length=12, max_length=128)
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def validate_optional_email(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("email must be a valid email address")
        return value


class UserListResponse(APIModel):
    items: list[UserResponse]
    total: int


class DashboardActivity(APIModel):
    audit_reference: str
    action: str
    entity_type: str
    entity_id: str | None
    case_id: int | None
    actor_type: str
    created_at: datetime


class DashboardSummaryResponse(APIModel):
    total_cases: int
    pending_investigations: int
    high_priority_cases: int
    completed_reviews: int
    cases_by_status: dict[str, int]
    cases_by_priority: dict[str, int]
    recent_activities: list[DashboardActivity]


class AgentRunResponse(APIModel):
    id: int
    run_reference: str
    case_id: int
    agent_name: str
    status: str
    framework: str | None = None
    thread_id: str | None = None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    evidence_references: list[str] = Field(default_factory=list)
    trace_event_count: int = 0


class AgentRunListResponse(APIModel):
    items: list[AgentRunResponse]
    total: int


class OrchestrationFrameworkSummary(APIModel):
    available: bool
    run_reference: str | None = None
    status: str | None = None
    created_at: datetime | None = None
    summary: dict[str, Any] | None = None


class OrchestrationComparisonResponse(APIModel):
    case_id: int
    case_number: str
    langgraph: OrchestrationFrameworkSummary
    adk: OrchestrationFrameworkSummary
    comparable: bool
    matches: bool | None = None
    mismatches: dict[str, dict[str, Any]] = Field(default_factory=dict)
    message: str


class ErrorResponse(APIModel):
    detail: str
    request_id: str | None = None


TokenResponse.model_rebuild()
