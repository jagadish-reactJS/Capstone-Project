import enum
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SchemaModel(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class AllegationCategory(str, enum.Enum):
    UNAUTHORIZED_TRANSACTION = "unauthorized_transaction"
    DUPLICATE_PAYMENT = "duplicate_payment"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    ACCOUNT_TAKEOVER = "account_takeover"
    PHISHING_OR_SOCIAL_ENGINEERING = "phishing_or_social_engineering"
    CARD_NOT_PRESENT_FRAUD = "card_not_present_fraud"
    IDENTITY_THEFT = "identity_theft"
    MERCHANT_OR_SERVICE_DISPUTE = "merchant_or_service_dispute"
    OTHER = "other"
    UNKNOWN = "unknown"


class ComplaintExtractionRequest(SchemaModel):
    complaint_text: str = Field(min_length=1, max_length=20000)
    case_number: str | None = Field(default=None, max_length=64)
    customer_id: str | None = Field(default=None, max_length=64)
    transaction_reference: str | None = Field(default=None, max_length=64)

    @field_validator("complaint_text")
    @classmethod
    def complaint_text_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("complaint_text cannot be blank")
        return value


class CustomerReportedFacts(SchemaModel):
    customer_id: str | None = None
    reported_location: str | None = None
    reported_device: str | None = None
    reported_authentication: str | None = None
    reported_contact_channel: str | None = None
    additional_explicit_facts: list[str] = Field(default_factory=list)


class TransactionFacts(SchemaModel):
    transaction_reference: str | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    merchant_name: str | None = None
    transaction_location: str | None = None
    occurred_at_text: str | None = None
    transaction_type: str | None = None
    channel: str | None = None
    authentication_status: str | None = None
    device_status: str | None = None
    additional_explicit_facts: list[str] = Field(default_factory=list)


class Contradiction(SchemaModel):
    topic: str
    customer_reported_value: str | None = None
    transaction_fact_value: str | None = None
    description: str


class ComplaintExtraction(SchemaModel):
    allegation_category: AllegationCategory
    allegation_summary: str | None = None
    customer_reported_facts: CustomerReportedFacts = Field(
        default_factory=CustomerReportedFacts
    )
    transaction_facts: TransactionFacts = Field(default_factory=TransactionFacts)
    contradictions: list[Contradiction] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)

    @field_validator(
        "missing_information",
        "validation_warnings",
        mode="before",
    )
    @classmethod
    def remove_blank_list_entries(cls, value: object) -> object:
        if isinstance(value, list):
            return [item for item in value if isinstance(item, str) and item.strip()]
        return value
