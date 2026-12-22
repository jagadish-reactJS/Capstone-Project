import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import CustomerHistory
from app.schemas.evidence_schema import CustomerHistoryEvidence

logger = logging.getLogger(__name__)


def customer_history_to_schema(history: CustomerHistory) -> CustomerHistoryEvidence:
    return CustomerHistoryEvidence(
        customer_history_id=history.id,
        customer_id=history.customer_id,
        total_transactions=history.total_transactions,
        average_transaction_amount=history.average_transaction_amount,
        typical_currency=history.typical_currency,
        home_location=history.home_location,
        frequent_locations=list(history.frequent_locations or []),
        known_device_count=history.known_device_count,
        prior_fraud_cases=history.prior_fraud_cases,
        account_age_days=history.account_age_days,
        last_transaction_at=history.last_transaction_at,
        created_at=history.created_at,
        updated_at=history.updated_at,
    )


class CustomerHistoryTool:
    """Approved read-only customer-history evidence access."""

    name = "customer_history_tool"

    def get_customer_history(
        self,
        session: Session,
        customer_id: str,
    ) -> CustomerHistoryEvidence | None:
        """Read customer history by customer ID. This method performs no write or commit."""
        if not customer_id or not customer_id.strip():
            raise ValueError("customer_id cannot be blank")
        normalized_customer_id = customer_id.strip()
        history = session.scalar(
            select(CustomerHistory).where(CustomerHistory.customer_id == normalized_customer_id)
        )
        if history is None:
            logger.info(
                "Customer history evidence not found",
                extra={"customer_id_present": True},
            )
            return None
        return customer_history_to_schema(history)
