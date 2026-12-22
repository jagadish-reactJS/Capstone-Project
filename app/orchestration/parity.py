"""Deterministic parity helpers for the independent orchestration implementations."""

from typing import Any

from pydantic import BaseModel, Field

from app.orchestration.base import OrchestrationResponse


class ParityComparison(BaseModel):
    """Structured comparison result with nondeterministic timestamps omitted."""

    matches: bool
    left_summary: dict[str, Any] = Field(default_factory=dict)
    right_summary: dict[str, Any] = Field(default_factory=dict)
    mismatches: dict[str, dict[str, Any]] = Field(default_factory=dict)


def _jsonable(value: Any) -> Any:
    """Normalize Pydantic-rich nested values without retaining timestamps or objects."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def parity_summary(response: OrchestrationResponse) -> dict[str, Any]:
    """
    Return the deterministic investigation facts used for framework parity.

    Framework run timestamps, checkpoint IDs, event ordering metadata, generated-at
    timestamps, object identities, and other runtime details are deliberately excluded.
    """
    report = response.normalized_report
    evidence = report.evidence if report is not None else None
    case_context = evidence.case_context if evidence is not None else None
    risk = report.risk_assessment if report is not None else None
    policy_answer = report.policy_answer if report is not None else None

    indicators = []
    for indicator in sorted(
        risk.indicators if risk is not None else [],
        key=lambda item: item.code,
    ):
        indicators.append(
            {
                "code": indicator.code,
                "severity": indicator.severity.value,
                "source_evidence_references": sorted(indicator.source_evidence_references),
                "supporting_facts": _jsonable(indicator.supporting_facts),
            }
        )

    citations = []
    for citation in sorted(
        policy_answer.citations if policy_answer is not None else [],
        key=lambda item: (item.chunk_id, item.document_name, item.version, item.section),
    ):
        citations.append(
            {
                "chunk_id": citation.chunk_id,
                "document_name": citation.document_name,
                "version": citation.version,
                "section": citation.section,
                "chunk_index": citation.chunk_index,
            }
        )

    return {
        "case_number": response.case_number,
        "case_id": case_context.case_id if case_context is not None else None,
        "indicators": indicators,
        "missing_evidence": sorted(evidence.missing_evidence) if evidence is not None else [],
        "missing_information": sorted(report.missing_information) if report is not None else [],
        "evidence_references": sorted(response.evidence_references),
        "policy_citations": citations,
        "policy_abstained": policy_answer.abstained if policy_answer is not None else None,
        "review_priority": report.review_priority.value if report is not None else None,
        "recommended_review_route": (
            report.recommended_review_route.value if report is not None else None
        ),
        "human_review_required": report.human_review_required if report is not None else None,
        "final_fraud_verdict": report.final_fraud_verdict if report is not None else None,
    }


def compare_orchestration_responses(
    left: OrchestrationResponse,
    right: OrchestrationResponse,
) -> ParityComparison:
    """Compare two framework responses after normalizing nondeterministic runtime fields."""
    left_summary = parity_summary(left)
    right_summary = parity_summary(right)
    keys = sorted(set(left_summary) | set(right_summary))
    mismatches = {
        key: {"left": left_summary.get(key), "right": right_summary.get(key)}
        for key in keys
        if left_summary.get(key) != right_summary.get(key)
    }
    return ParityComparison(
        matches=not mismatches,
        left_summary=left_summary,
        right_summary=right_summary,
        mismatches=mismatches,
    )
