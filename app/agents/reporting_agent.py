from app.agents.base_agent import BaseAgent, safe_error_message
from app.config import Settings, get_settings
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    NormalizedInvestigationReport,
    ReportingInput,
    ReportingResult,
    ReviewPriority,
    ReviewRoute,
    RiskSeverity,
)


class ReportingRecommendationAgent(BaseAgent):
    """Combine evidence into a normalized report and recommend a human review route."""

    agent_name = "reporting_recommendation_agent"

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__()
        self.settings = settings or get_settings()

    def run(self, request: ReportingInput) -> ReportingResult:
        try:
            extraction = (
                request.complaint_result.extraction if request.complaint_result is not None else None
            )
            evidence = (
                request.evidence_result.evidence_bundle if request.evidence_result is not None else None
            )
            risk = request.risk_result
            policy = request.policy_result
            policy_answer = policy.rag_answer if policy is not None else None

            warnings = self._collect_warnings(request)
            if evidence is not None and evidence.case_context.customer_id != request.customer_id:
                warnings.append(
                    "customer_id in the reporting input differs from the retrieved case evidence"
                )

            route = self._select_review_route(evidence=evidence, risk=risk, policy=policy)
            review_priority = self._select_review_priority(risk=risk, route=route)
            recommendations = self._recommendations(
                evidence=evidence,
                risk=risk,
                policy_answer_present=policy_answer is not None and not policy_answer.abstained,
            )
            summary = self._build_summary(
                extraction=extraction,
                evidence=evidence,
                risk=risk,
                citation_count=len(policy_answer.citations) if policy_answer else 0,
                policy_abstained=True if policy_answer is None else policy_answer.abstained,
            )
            missing_information = self._combine_missing_information(
                extraction=extraction,
                risk=risk,
                evidence=evidence,
            )
            observed_ids = self._observed_database_ids(evidence=evidence, risk=risk)
            observed_references = (
                [record.evidence_reference for record in evidence.evidence_records]
                if evidence is not None
                else []
            )

            report = NormalizedInvestigationReport(
                case_number=request.case_number,
                customer_id=request.customer_id,
                title=f"Normalized investigation report for {request.case_number}",
                summary=summary,
                allegation_category=(
                    extraction.allegation_category.value if extraction is not None else None
                ),
                complaint_extraction=extraction,
                evidence=evidence,
                risk_assessment=risk,
                policy_answer=policy_answer,
                observed_evidence_references=observed_references,
                observed_database_ids=observed_ids,
                missing_information=missing_information,
                validation_warnings=list(dict.fromkeys(warnings)),
                recommendations=recommendations,
                recommended_review_route=route,
                review_priority=review_priority,
                human_review_required=True,
                final_fraud_verdict=None,
            )

            degraded = any(
                child is None or child.status == AgentExecutionStatus.FAILED
                for child in (
                    request.complaint_result,
                    request.evidence_result,
                    request.risk_result,
                    request.policy_result,
                )
            )
            status = AgentExecutionStatus.PARTIAL if degraded or missing_information else AgentExecutionStatus.SUCCESS
            result = ReportingResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=status,
                warnings=report.validation_warnings,
                report=report,
            )
            self.log_result(
                status.value,
                review_route=route.value,
                human_review_required=True,
                recommendation_count=len(recommendations),
                final_fraud_verdict=None,
            )
            return result
        except Exception as exc:
            self.log_error(exc, case_number=request.case_number)
            return ReportingResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=AgentExecutionStatus.FAILED,
                errors=[safe_error_message(exc, self.settings)],
                report=None,
            )

    @staticmethod
    def _collect_warnings(request: ReportingInput) -> list[str]:
        warnings: list[str] = []
        for child in (
            request.complaint_result,
            request.evidence_result,
            request.risk_result,
            request.policy_result,
        ):
            if child is not None:
                warnings.extend(child.warnings)
                warnings.extend(f"upstream agent error: {error}" for error in child.errors)
        return list(dict.fromkeys(warnings))

    @staticmethod
    def _select_review_route(*, evidence, risk, policy) -> ReviewRoute:
        evidence_incomplete = (
            evidence is None
            or evidence.transaction is None
            or evidence.device is None
            or bool(evidence.missing_evidence)
        )
        policy_unavailable = policy is None or policy.rag_answer is None or policy.rag_answer.abstained
        if evidence_incomplete or policy_unavailable:
            return ReviewRoute.EVIDENCE_COMPLETION_REVIEW
        high_indicator_count = sum(
            1
            for indicator in (risk.indicators if risk is not None else [])
            if indicator.severity == RiskSeverity.HIGH
        )
        if high_indicator_count >= 2:
            return ReviewRoute.ENHANCED_HUMAN_REVIEW
        return ReviewRoute.STANDARD_HUMAN_REVIEW

    @staticmethod
    def _select_review_priority(*, risk, route: ReviewRoute) -> ReviewPriority:
        indicators = risk.indicators if risk is not None else []
        high_count = sum(1 for indicator in indicators if indicator.severity == RiskSeverity.HIGH)
        medium_count = sum(1 for indicator in indicators if indicator.severity == RiskSeverity.MEDIUM)
        if high_count >= 3:
            return ReviewPriority.CRITICAL
        if high_count >= 1 or route == ReviewRoute.ENHANCED_HUMAN_REVIEW:
            return ReviewPriority.HIGH
        if medium_count >= 1 or route == ReviewRoute.EVIDENCE_COMPLETION_REVIEW:
            return ReviewPriority.MEDIUM
        return ReviewPriority.LOW

    @staticmethod
    def _recommendations(*, evidence, risk, policy_answer_present: bool) -> list[str]:
        recommendations: list[str] = []
        indicator_codes = {
            indicator.code for indicator in (risk.indicators if risk is not None else [])
        }
        if evidence is None or evidence.transaction is None:
            recommendations.append("Collect the transaction evidence before relying on transaction facts")
        if evidence is None or evidence.device is None:
            recommendations.append("Collect device evidence before relying on device recognition status")
        if "location_discrepancy" in indicator_codes or "location_outside_customer_history" in indicator_codes:
            recommendations.append("Verify customer contact, travel context, and location evidence")
        if "unrecognized_device" in indicator_codes:
            recommendations.append("Compare the device fingerprint with prior customer device history")
        if "authentication_not_confirmed" in indicator_codes:
            recommendations.append("Review authentication telemetry and any step-up authentication records")
        if "amount_above_customer_average" in indicator_codes:
            recommendations.append("Compare the amount with the customer's transaction history")
        if not policy_answer_present:
            recommendations.append("Obtain applicable policy evidence before relying on policy statements")
        recommendations.append("Route the normalized report to an authorized human analyst for review")
        return list(dict.fromkeys(recommendations))

    @staticmethod
    def _build_summary(
        *,
        extraction,
        evidence,
        risk,
        citation_count: int,
        policy_abstained: bool,
    ) -> str:
        fragments: list[str] = []
        if extraction is not None:
            fragments.append(
                f"Complaint extraction categorized the allegation as {extraction.allegation_category.value}"
            )
        if evidence is not None and evidence.transaction is not None:
            transaction = evidence.transaction
            fragments.append(
                "Retrieved transaction evidence "
                f"{transaction.transaction_reference} for {transaction.amount} {transaction.currency} "
                f"at {transaction.transaction_location or 'an unavailable location'} with "
                f"authentication status {transaction.authentication_status}"
            )
        if evidence is not None and evidence.device is not None:
            fragments.append(
                "The associated device is "
                + ("recognized" if evidence.device.is_recognized else "unrecognized")
            )
        indicator_count = len(risk.indicators) if risk is not None else 0
        fragments.append(f"Observed risk indicator count is {indicator_count}")
        if policy_abstained:
            fragments.append("Policy retrieval abstained or was unavailable")
        else:
            fragments.append(f"Policy retrieval supplied {citation_count} validated citation(s)")
        fragments.append(
            "This report does not issue a final fraud verdict and requires human review"
        )
        return "; ".join(fragments) + "."

    @staticmethod
    def _combine_missing_information(*, extraction, risk, evidence) -> list[str]:
        missing: list[str] = []
        if extraction is not None:
            missing.extend(extraction.missing_information)
        if risk is not None:
            missing.extend(risk.missing_information)
        missing = sorted(dict.fromkeys(missing))

        transaction = evidence.transaction if evidence is not None else None
        if transaction is not None:
            evidence_resolves = {
                "transaction reference": bool(transaction.transaction_reference),
                "transaction amount": transaction.amount is not None,
                "transaction currency": bool(transaction.currency),
                "transaction-associated location": bool(transaction.transaction_location),
                "transaction date or time": transaction.occurred_at is not None,
                "merchant name": bool(transaction.merchant_name),
                "transaction channel": bool(transaction.channel),
                "transaction type": bool(transaction.transaction_type),
                "authentication status": bool(transaction.authentication_status),
                "device recognition status": evidence.device is not None,
                "customer-reported location": bool(evidence.case_context.customer_reported_location),
            }
            missing = [
                item
                for item in missing
                if not evidence_resolves.get(item, False)
            ]
        return missing

    @staticmethod
    def _observed_database_ids(*, evidence, risk) -> dict[str, int]:
        observed: dict[str, int] = {}
        if evidence is not None:
            observed["case_id"] = evidence.case_context.case_id
            if evidence.transaction is not None:
                observed["transaction_id"] = evidence.transaction.transaction_id
            if evidence.device is not None:
                observed["device_id"] = evidence.device.device_id
        if risk is not None:
            for indicator in risk.indicators:
                for key, value in indicator.source_database_ids.items():
                    observed.setdefault(key, value)
        return observed
