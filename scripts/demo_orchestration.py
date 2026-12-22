import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.database.connection import initialize_database
from app.database.seed import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE, seed_database
from app.orchestration.base import OrchestrationInput, get_orchestrator
from app.orchestration.parity import compare_orchestration_responses, parity_summary
from app.schemas.agent_schema import HumanDecisionType, HumanReviewInput
from scripts.demo_agents import DEMO_COMPLAINT, deactivate_mock_policy, prepare_mock_policy


def compact_response(response) -> dict:
    report = response.normalized_report
    return {
        "framework": response.framework.value,
        "status": response.status.value,
        "run_reference": response.run_reference,
        "recommended_review_route": (
            report.recommended_review_route.value if report is not None else None
        ),
        "review_priority": report.review_priority.value if report is not None else None,
        "human_review_required": response.human_review_required,
        "autonomous_decision_made": response.autonomous_decision_made,
        "final_fraud_verdict": report.final_fraud_verdict if report is not None else None,
        "evidence_references": response.evidence_references,
        "policy_citations": [
            {
                "chunk_id": citation.chunk_id,
                "document_name": citation.document_name,
                "version": citation.version,
                "section": citation.section,
            }
            for citation in response.policy_citations
        ],
        "trace_steps": [event.step for event in response.trace],
        "errors": response.errors,
    }


def review_input(decision_reference: str, analyst_username: str) -> HumanReviewInput:
    return HumanReviewInput(
        case_number=CASE_NUMBER,
        analyst_username=analyst_username,
        decision=HumanDecisionType.MORE_INFORMATION_REQUIRED,
        rationale=(
            "The observed location, device, and authentication indicators require "
            "additional human review before any final conclusion."
        ),
        confidence=70,
        report_reference="RPT-BFS-FRD-1001-001",
        decision_reference=decision_reference,
        human_decision_confirmed=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Demonstrate independent LangGraph and Google ADK orchestration for BFS-FRD-1001"
    )
    parser.add_argument(
        "--framework",
        choices=["langgraph", "adk", "both"],
        default="both",
        help="Select one framework or run both for parity comparison",
    )
    parser.add_argument(
        "--record-human-review",
        action="store_true",
        help="Persist the synthetic non-consequential human decision instead of validation-only completion",
    )
    args = parser.parse_args()

    settings = get_settings().model_copy(update={"gemini_mock_mode": True})
    initialize_database()
    seed_database()
    policy_data = prepare_mock_policy(settings)

    try:
        request = OrchestrationInput(
            case_number=CASE_NUMBER,
            customer_id=CUSTOMER_ID,
            transaction_reference=TRANSACTION_REFERENCE,
            complaint_text=DEMO_COMPLAINT,
        )
        frameworks = ["langgraph", "adk"] if args.framework == "both" else [args.framework]
        orchestrators = {
            framework: get_orchestrator(framework, settings=settings)
            for framework in frameworks
        }
        initial = {
            framework: orchestrators[framework].run(request)
            for framework in frameworks
        }
        unauthorized = {}
        resumed = {}
        for framework in frameworks:
            orchestrator = orchestrators[framework]
            label = framework.upper()
            unauthorized[framework] = orchestrator.resume_after_human_review(
                request,
                review_input(f"DEC-BFS-FRD-1001-{label}-BAD-ACTOR", "missing.user"),
                record_decision=False,
                prior_response=initial[framework],
            )
            resumed[framework] = orchestrator.resume_after_human_review(
                request,
                review_input(f"DEC-BFS-FRD-1001-{label}-ORCH-DEMO", "demo.fraud.analyst"),
                record_decision=args.record_human_review,
                prior_response=initial[framework],
            )

        output = {
            "demonstration_case": CASE_NUMBER,
            "mode": "deterministic_mock",
            "human_decision_write_mode": (
                "recorded_if_not_already_present" if args.record_human_review else "validation_only"
            ),
            "initial": {
                framework: compact_response(response)
                for framework, response in initial.items()
            },
            "unauthorized_resume": {
                framework: {
                    "status": response.status.value,
                    "errors": response.errors,
                    "resume_attempt_rejected": response.execution_details.get("resume_attempt_rejected"),
                    "autonomous_decision_made": response.autonomous_decision_made,
                }
                for framework, response in unauthorized.items()
            },
            "validated_resume": {
                framework: {
                    **compact_response(response),
                    "human_review": (
                        response.human_review.model_dump(mode="json")
                        if response.human_review is not None
                        else None
                    ),
                }
                for framework, response in resumed.items()
            },
            "normalized_initial_parity": {},
        }
        if len(frameworks) == 2:
            comparison = compare_orchestration_responses(initial["langgraph"], initial["adk"])
            output["normalized_initial_parity"] = {
                "matches": comparison.matches,
                "mismatches": comparison.mismatches,
                "summary": parity_summary(initial["langgraph"]),
            }

        print(json.dumps(output, indent=2, sort_keys=True, default=str))
        return 0
    finally:
        deactivate_mock_policy(policy_data)


if __name__ == "__main__":
    raise SystemExit(main())
