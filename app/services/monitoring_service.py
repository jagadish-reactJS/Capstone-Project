import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import AgentRun, Case
from app.orchestration.base import OrchestrationFramework, OrchestrationResponse
from app.orchestration.parity import compare_orchestration_responses, parity_summary
from app.schemas.api_schema import (
    AgentRunListResponse,
    AgentRunResponse,
    OrchestrationComparisonResponse,
    OrchestrationFrameworkSummary,
)
from app.services.case_service import get_case_or_raise

logger = logging.getLogger(__name__)


def _frameworks() -> list[str]:
    return [f"{framework.value}_orchestrator" for framework in OrchestrationFramework]


def list_case_agent_runs(
    session: Session,
    *,
    case_id: int,
    limit: int,
    offset: int,
) -> AgentRunListResponse:
    case = get_case_or_raise(session, case_id)
    rows = session.scalars(
        select(AgentRun)
        .where(AgentRun.case_id == case.id)
        .order_by(AgentRun.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = len(session.scalars(select(AgentRun.id).where(AgentRun.case_id == case.id)).all())
    items: list[AgentRunResponse] = []
    for row in rows:
        input_payload = row.input_payload or {}
        output_payload = row.output_payload or {}
        evidence_references = output_payload.get("evidence_references")
        if not isinstance(evidence_references, list):
            response_payload = output_payload.get("response") or {}
            evidence_references = response_payload.get("evidence_references") or []
        trace = output_payload.get("trace")
        items.append(
            AgentRunResponse(
                id=row.id,
                run_reference=row.run_reference,
                case_id=row.case_id,
                agent_name=row.agent_name,
                status=row.status.value,
                framework=input_payload.get("framework") if isinstance(input_payload.get("framework"), str) else None,
                thread_id=input_payload.get("thread_id") if isinstance(input_payload.get("thread_id"), str) else None,
                error_message=row.error_message,
                started_at=row.started_at,
                completed_at=row.completed_at,
                created_at=row.created_at,
                evidence_references=[str(value) for value in evidence_references],
                trace_event_count=len(trace) if isinstance(trace, list) else 0,
            )
        )
    return AgentRunListResponse(items=items, total=total)


def _latest_framework_response(
    session: Session,
    *,
    case: Case,
    framework: OrchestrationFramework,
) -> tuple[AgentRun, OrchestrationResponse] | None:
    rows = session.scalars(
        select(AgentRun)
        .where(AgentRun.case_id == case.id, AgentRun.agent_name == f"{framework.value}_orchestrator")
        .order_by(AgentRun.id.desc())
    ).all()
    for row in rows:
        response_payload = (row.output_payload or {}).get("response")
        if not isinstance(response_payload, dict):
            continue
        execution_details = response_payload.get("execution_details") or {}
        if execution_details.get("resume_attempt_rejected") or execution_details.get("resume_precheck_failed"):
            continue
        try:
            return row, OrchestrationResponse.model_validate(response_payload)
        except Exception:
            logger.warning(
                "Persisted orchestration response failed validation for comparison",
                extra={"run_reference": row.run_reference},
            )
    return None


def compare_case_orchestrations(
    session: Session,
    *,
    case_id: int,
) -> OrchestrationComparisonResponse:
    case = get_case_or_raise(session, case_id)
    summaries: dict[OrchestrationFramework, OrchestrationFrameworkSummary] = {}
    responses: dict[OrchestrationFramework, OrchestrationResponse] = {}
    for framework in OrchestrationFramework:
        latest = _latest_framework_response(session, case=case, framework=framework)
        if latest is None:
            summaries[framework] = OrchestrationFrameworkSummary(available=False)
            continue
        row, response = latest
        responses[framework] = response
        summaries[framework] = OrchestrationFrameworkSummary(
            available=True,
            run_reference=response.run_reference,
            status=response.status.value,
            created_at=response.created_at,
            summary=parity_summary(response),
        )

    langgraph_response = responses.get(OrchestrationFramework.LANGGRAPH)
    adk_response = responses.get(OrchestrationFramework.ADK)
    if langgraph_response is None or adk_response is None:
        missing = []
        if langgraph_response is None:
            missing.append("LangGraph")
        if adk_response is None:
            missing.append("Google ADK")
        return OrchestrationComparisonResponse(
            case_id=case.id,
            case_number=case.case_number,
            langgraph=summaries[OrchestrationFramework.LANGGRAPH],
            adk=summaries[OrchestrationFramework.ADK],
            comparable=False,
            matches=None,
            mismatches={},
            message=f"Comparison requires completed or pending execution data from: {', '.join(missing)}",
        )

    comparison = compare_orchestration_responses(langgraph_response, adk_response)
    return OrchestrationComparisonResponse(
        case_id=case.id,
        case_number=case.case_number,
        langgraph=summaries[OrchestrationFramework.LANGGRAPH],
        adk=summaries[OrchestrationFramework.ADK],
        comparable=True,
        matches=comparison.matches,
        mismatches=comparison.mismatches,
        message=(
            "Deterministic facts match across frameworks"
            if comparison.matches
            else "Deterministic facts differ; inspect mismatch details before relying on either output"
        ),
    )
