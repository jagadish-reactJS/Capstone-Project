from decimal import Decimal

from sqlalchemy.orm import Session

from app.agents.base_agent import BaseAgent, safe_error_message
from app.config import Settings, get_settings
from app.schemas.agent_schema import (
    AgentExecutionStatus,
    ObservedRiskIndicator,
    RiskAssessmentInput,
    RiskAssessmentResult,
    RiskSeverity,
)
from app.schemas.evidence_schema import CustomerHistoryEvidence, TransactionDeviceEvidenceBundle
from app.tools.customer_history_tool import CustomerHistoryTool


class RiskIndicatorCustomerHistoryAgent(BaseAgent):
    """Identify observed risk indicators without issuing any final fraud verdict."""

    agent_name = "risk_indicator_customer_history_agent"

    def __init__(
        self,
        settings: Settings | None = None,
        customer_history_tool: CustomerHistoryTool | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings or get_settings()
        self.customer_history_tool = customer_history_tool or CustomerHistoryTool()

    def run(
        self,
        request: RiskAssessmentInput,
        session: Session | None = None,
    ) -> RiskAssessmentResult:
        try:
            indicators: list[ObservedRiskIndicator] = []
            missing = list(dict.fromkeys(request.extraction.missing_information if request.extraction else []))
            bundle = request.evidence_bundle
            history = request.customer_history
            customer_id = request.customer_id or (
                bundle.case_context.customer_id if bundle is not None else None
            )
            if history is None and session is not None and customer_id:
                history = self.customer_history_tool.get_customer_history(session, customer_id)

            if bundle is None:
                missing.append("transaction and device evidence bundle")
            else:
                missing.extend(bundle.missing_evidence)
                indicators.extend(self._transaction_and_device_indicators(bundle))
                if history is not None:
                    indicators.extend(self._customer_history_indicators(bundle, history))

            if history is None:
                missing.append("customer history evidence")

            missing = sorted(dict.fromkeys(missing))
            status = (
                AgentExecutionStatus.PARTIAL
                if bundle is None or history is None or missing
                else AgentExecutionStatus.SUCCESS
            )
            dispute_summary = self._dispute_history_summary(history)
            result = RiskAssessmentResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=status,
                indicators=indicators,
                missing_information=missing,
                dispute_history_summary=dispute_summary,
                final_fraud_verdict=None,
                no_final_fraud_verdict=True,
            )
            self.log_result(
                status.value,
                indicator_count=len(indicators),
                missing_information_count=len(missing),
                final_fraud_verdict=None,
            )
            return result
        except Exception as exc:
            self.log_error(exc, case_number=request.case_number)
            return RiskAssessmentResult(
                agent_name=self.agent_name,
                case_number=request.case_number,
                status=AgentExecutionStatus.FAILED,
                errors=[safe_error_message(exc, self.settings)],
                final_fraud_verdict=None,
                no_final_fraud_verdict=True,
            )

    def _transaction_and_device_indicators(
        self,
        bundle: TransactionDeviceEvidenceBundle,
    ) -> list[ObservedRiskIndicator]:
        indicators: list[ObservedRiskIndicator] = []
        transaction = bundle.transaction
        device = bundle.device
        case = bundle.case_context

        if transaction is None:
            return indicators

        base_ids = {"case_id": case.case_id, "transaction_id": transaction.transaction_id}
        if device is not None:
            base_ids["device_id"] = device.device_id

        customer_location = case.customer_reported_location
        transaction_location = transaction.transaction_location
        if (
            customer_location
            and transaction_location
            and customer_location.strip().casefold() != transaction_location.strip().casefold()
        ):
            indicators.append(
                ObservedRiskIndicator(
                    code="location_discrepancy",
                    description=(
                        "Customer-reported location differs from the transaction-associated location."
                    ),
                    severity=RiskSeverity.HIGH,
                    source_evidence_references=self._references(
                        bundle,
                        {"customer_statement", "location"},
                    ),
                    source_database_ids=base_ids,
                    observed_timestamps=[transaction.occurred_at],
                    supporting_facts={
                        "customer_reported_location": customer_location,
                        "transaction_location": transaction_location,
                    },
                )
            )

        if device is not None and not device.is_recognized:
            indicators.append(
                ObservedRiskIndicator(
                    code="unrecognized_device",
                    description="The transaction was associated with a device not recognized for the customer.",
                    severity=RiskSeverity.HIGH,
                    source_evidence_references=self._references(bundle, {"device"}),
                    source_database_ids=base_ids,
                    observed_timestamps=[
                        timestamp
                        for timestamp in (device.first_seen_at, device.last_seen_at)
                        if timestamp is not None
                    ],
                    supporting_facts={
                        "device_fingerprint": device.device_fingerprint,
                        "is_recognized": device.is_recognized,
                    },
                )
            )

        if transaction.authentication_status in {"not_confirmed", "unconfirmed", "unknown"}:
            severity = (
                RiskSeverity.HIGH
                if transaction.authentication_status in {"not_confirmed", "unconfirmed"}
                else RiskSeverity.MEDIUM
            )
            indicators.append(
                ObservedRiskIndicator(
                    code="authentication_not_confirmed",
                    description="Transaction authentication was not positively confirmed.",
                    severity=severity,
                    source_evidence_references=self._references(bundle, {"authentication"}),
                    source_database_ids=base_ids,
                    observed_timestamps=[transaction.occurred_at],
                    supporting_facts={
                        "authentication_status": transaction.authentication_status,
                    },
                )
            )

        return indicators

    def _customer_history_indicators(
        self,
        bundle: TransactionDeviceEvidenceBundle,
        history: CustomerHistoryEvidence,
    ) -> list[ObservedRiskIndicator]:
        indicators: list[ObservedRiskIndicator] = []
        transaction = bundle.transaction
        if transaction is None:
            return indicators

        base_ids = {
            "case_id": bundle.case_context.case_id,
            "transaction_id": transaction.transaction_id,
            "customer_history_id": history.customer_history_id,
        }
        if bundle.device is not None:
            base_ids["device_id"] = bundle.device.device_id

        average = history.average_transaction_amount
        if average is not None and average > 0:
            ratio = transaction.amount / average
            if ratio >= Decimal("2.0"):
                indicators.append(
                    ObservedRiskIndicator(
                        code="amount_above_customer_average",
                        description="Transaction amount is materially above the customer's historical average.",
                        severity=RiskSeverity.MEDIUM,
                        source_evidence_references=[],
                        source_database_ids=base_ids,
                        observed_timestamps=[transaction.occurred_at],
                        supporting_facts={
                            "amount": str(transaction.amount),
                            "average_transaction_amount": str(average),
                            "ratio_to_average": str(ratio.quantize(Decimal("0.01"))),
                        },
                    )
                )

        transaction_location = transaction.transaction_location
        known_locations = {
            location.strip().casefold()
            for location in [history.home_location, *history.frequent_locations]
            if location
        }
        if transaction_location and transaction_location.strip().casefold() not in known_locations:
            indicators.append(
                ObservedRiskIndicator(
                    code="location_outside_customer_history",
                    description="Transaction location is outside the customer's recorded home and frequent locations.",
                    severity=RiskSeverity.MEDIUM,
                    source_evidence_references=self._references(bundle, {"location"}),
                    source_database_ids=base_ids,
                    observed_timestamps=[transaction.occurred_at],
                    supporting_facts={
                        "transaction_location": transaction_location,
                        "home_location": history.home_location,
                        "frequent_locations": list(history.frequent_locations),
                    },
                )
            )

        return indicators

    @staticmethod
    def _references(
        bundle: TransactionDeviceEvidenceBundle,
        evidence_types: set[str],
    ) -> list[str]:
        return [
            record.evidence_reference
            for record in bundle.evidence_records
            if record.evidence_type in evidence_types
        ]

    @staticmethod
    def _dispute_history_summary(history: CustomerHistoryEvidence | None) -> dict[str, object]:
        if history is None:
            return {"available": False}
        return {
            "available": True,
            "total_transactions": history.total_transactions,
            "prior_fraud_cases": history.prior_fraud_cases,
            "known_device_count": history.known_device_count,
            "account_age_days": history.account_age_days,
            "last_transaction_at": history.last_transaction_at,
        }
