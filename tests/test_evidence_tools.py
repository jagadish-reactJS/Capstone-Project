from app.tools.customer_history_tool import CustomerHistoryTool
from app.tools.policy_tool import PolicyEvidenceTool
from app.tools.transaction_tool import TransactionEvidenceTool
from tests.conftest import CASE_NUMBER, CUSTOMER_ID, TRANSACTION_REFERENCE


def test_transaction_tool_preserves_evidence_ids_and_timestamps(db_session):
    bundle = TransactionEvidenceTool().get_case_evidence_bundle(
        db_session,
        case_number=CASE_NUMBER,
        transaction_reference=TRANSACTION_REFERENCE,
    )

    assert bundle.read_only is True
    assert bundle.case_context.case_number == CASE_NUMBER
    assert bundle.case_context.customer_id == CUSTOMER_ID
    assert bundle.case_context.customer_reported_location == "Bengaluru"

    transaction = bundle.transaction
    assert transaction is not None
    assert transaction.transaction_id > 0
    assert transaction.transaction_reference == TRANSACTION_REFERENCE
    assert str(transaction.amount) == "45000.0000"
    assert transaction.currency == "INR"
    assert transaction.transaction_location == "Mumbai"
    assert transaction.authentication_status == "not_confirmed"
    assert transaction.occurred_at is not None
    assert transaction.created_at is not None
    assert transaction.updated_at is not None

    device = bundle.device
    assert device is not None
    assert device.device_id > 0
    assert device.is_recognized is False
    assert device.first_seen_at is not None

    references = [record.evidence_reference for record in bundle.evidence_records]
    assert references == [
        "EVD-BFS-FRD-1001-001",
        "EVD-BFS-FRD-1001-002",
        "EVD-BFS-FRD-1001-003",
        "EVD-BFS-FRD-1001-004",
    ]
    assert all(record.evidence_record_id > 0 for record in bundle.evidence_records)
    assert all(record.collected_at is not None for record in bundle.evidence_records)
    assert any(record.evidence_type == "authentication" for record in bundle.evidence_records)
    assert bundle.missing_evidence == []

    assert list(db_session.new) == []
    assert list(db_session.dirty) == []
    assert list(db_session.deleted) == []


def test_transaction_tool_does_not_invent_missing_transaction(db_session):
    bundle = TransactionEvidenceTool().get_case_evidence_bundle(
        db_session,
        case_number=CASE_NUMBER,
        transaction_reference="TXN-DOES-NOT-EXIST",
    )

    assert bundle.transaction is None
    assert bundle.device is None
    assert any("TXN-DOES-NOT-EXIST" in item for item in bundle.missing_evidence)
    assert list(db_session.new) == []
    assert list(db_session.dirty) == []


def test_customer_history_tool_returns_only_stored_history(db_session):
    history = CustomerHistoryTool().get_customer_history(db_session, CUSTOMER_ID)

    assert history is not None
    assert history.customer_history_id > 0
    assert history.customer_id == CUSTOMER_ID
    assert history.total_transactions == 128
    assert str(history.average_transaction_amount) == "8500.0000"
    assert history.home_location == "Bengaluru"
    assert history.frequent_locations == ["Bengaluru", "Chennai", "Hyderabad"]
    assert history.known_device_count == 3
    assert history.prior_fraud_cases == 0

    missing = CustomerHistoryTool().get_customer_history(db_session, "CUST-MISSING")
    assert missing is None
    assert list(db_session.new) == []
    assert list(db_session.dirty) == []


def test_policy_tool_lists_active_chunks_without_writes(db_session, settings):
    # RAGService is constructed in mock mode but retrieval is not invoked here.
    from app.services.rag_service import RAGService

    tool = PolicyEvidenceTool(RAGService(settings))
    chunks = tool.list_active_policy_chunks(db_session)

    assert chunks
    assert all(chunk.chunk_id > 0 for chunk in chunks)
    assert all(chunk.document_name for chunk in chunks)
    assert all(chunk.version for chunk in chunks)
    assert all(chunk.section for chunk in chunks)
    assert list(db_session.new) == []
    assert list(db_session.dirty) == []
