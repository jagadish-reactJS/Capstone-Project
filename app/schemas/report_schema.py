from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ReportSchemaModel(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class RetrievedPassage(ReportSchemaModel):
    chunk_id: int = Field(gt=0)
    policy_id: int = Field(gt=0)
    document_name: str
    version: str
    section: str
    chunk_index: int = Field(ge=0)
    content: str
    similarity: float = Field(ge=-1.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class PolicyCitation(ReportSchemaModel):
    chunk_id: int = Field(gt=0)
    document_name: str
    version: str
    section: str
    chunk_index: int = Field(ge=0)
    excerpt: str
    similarity: float = Field(ge=-1.0, le=1.0)


class GeneratedGroundedResponse(ReportSchemaModel):
    """Structured model output before local citation verification."""

    answer: str = ""
    cited_chunk_ids: list[int] = Field(default_factory=list)
    abstained: bool
    abstention_reason: str | None = None

    @model_validator(mode="after")
    def validate_answer_or_abstention(self) -> "GeneratedGroundedResponse":
        if self.abstained:
            if not self.abstention_reason:
                raise ValueError("abstention_reason is required when abstained is true")
            return self
        if not self.answer:
            raise ValueError("answer is required when abstained is false")
        if not self.cited_chunk_ids:
            raise ValueError("at least one cited_chunk_id is required when abstained is false")
        if any(chunk_id <= 0 for chunk_id in self.cited_chunk_ids):
            raise ValueError("cited chunk ids must be positive integers")
        return self


class RAGAnswer(ReportSchemaModel):
    question: str
    answer: str
    abstained: bool
    abstention_reason: str | None = None
    citations: list[PolicyCitation] = Field(default_factory=list)
    retrieved_chunk_ids: list[int] = Field(default_factory=list)
    grounding_warnings: list[str] = Field(default_factory=list)
    generation_model: str
    embedding_model: str
    mock_mode: bool


class InvestigationReportDraft(ReportSchemaModel):
    case_number: str
    title: str
    summary: str
    rag_answer: RAGAnswer
    recommended_next_steps: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    fictional_data_notice: str = (
        "This draft uses synthetic capstone data and fictional policy material. "
        "It is not an authorization decision or real bank guidance."
    )
