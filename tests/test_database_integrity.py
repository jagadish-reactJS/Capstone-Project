from sqlalchemy import inspect, select, text

from app.database.connection import check_database_health, engine
from app.database.models import Case, Transaction
from tests.conftest import CASE_NUMBER, TRANSACTION_REFERENCE


REQUIRED_TABLES = {
    "users",
    "cases",
    "transactions",
    "devices",
    "customer_history",
    "policies",
    "policy_chunks",
    "evidence_records",
    "investigation_reports",
    "analyst_decisions",
    "audit_logs",
    "agent_runs",
}


def test_database_connectivity_health_check_uses_real_select():
    health = check_database_health()

    assert health["status"] == "healthy"
    assert health["database"] == engine.url.database
    assert health["latency_ms"] >= 0
    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1


def test_required_schema_tables_and_foreign_keys_exist(database_ready):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    assert REQUIRED_TABLES.issubset(table_names)
    transaction_foreign_keys = inspector.get_foreign_keys("transactions")
    referred_tables = {foreign_key["referred_table"] for foreign_key in transaction_foreign_keys}
    assert {"cases", "devices"}.issubset(referred_tables)

    evidence_foreign_keys = inspector.get_foreign_keys("evidence_records")
    assert "cases" in {foreign_key["referred_table"] for foreign_key in evidence_foreign_keys}
    audit_foreign_keys = inspector.get_foreign_keys("audit_logs")
    assert "cases" in {foreign_key["referred_table"] for foreign_key in audit_foreign_keys}


def test_seeded_case_relationship_graph_is_consistent(db_session):
    case = db_session.scalar(select(Case).where(Case.case_number == CASE_NUMBER))

    assert case is not None
    assert case.customer_id == "CUST-1024"
    assert case.customer_reported_location == "Bengaluru"
    assert len(case.transactions) == 1
    assert len(case.evidence_records) == 4
    assert case.investigation_reports
    assert case.analyst_decisions
    assert case.audit_logs
    assert case.agent_runs

    transaction = case.transactions[0]
    assert transaction.transaction_reference == TRANSACTION_REFERENCE
    assert transaction.case_id == case.id
    assert transaction.device is not None
    assert transaction.device.is_recognized is False
    assert transaction.authentication_status.value == "not_confirmed"
    assert str(transaction.amount) == "45000.0000"
    assert transaction.transaction_location == "Mumbai"

    evidence_case_ids = {record.case_id for record in case.evidence_records}
    assert evidence_case_ids == {case.id}
    assert all(record.evidence_reference.startswith("EVD-BFS-FRD-1001-") for record in case.evidence_records)


def test_transaction_query_preserves_device_relationship(db_session):
    transaction = db_session.scalar(
        select(Transaction).where(Transaction.transaction_reference == TRANSACTION_REFERENCE)
    )

    assert transaction is not None
    assert transaction.case is not None
    assert transaction.case.case_number == CASE_NUMBER
    assert transaction.device is not None
    assert transaction.device.customer_id == transaction.case.customer_id
