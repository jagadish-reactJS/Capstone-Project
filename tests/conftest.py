import pytest
from sqlalchemy import select

from app.config import get_settings
from app.database.connection import SessionLocal, initialize_database
from app.database.models import Policy
from app.database.seed import seed_database
from app.services.embedding_service import EmbeddingService
from scripts.ingest_policy import DEFAULT_POLICY_FILE, load_policy_file, upsert_policy_and_chunks

CASE_NUMBER = "BFS-FRD-1001"
CUSTOMER_ID = "CUST-1024"
TRANSACTION_REFERENCE = "TXN-98765"
MOCK_POLICY_VERSION = "MOCK-TEST-2026.1"


@pytest.fixture(scope="session")
def settings():
    return get_settings().model_copy(
        update={
            "gemini_mock_mode": True,
            "gemini_retry_initial_delay_seconds": 0.0,
            "gemini_retry_max_delay_seconds": 0.01,
        }
    )


@pytest.fixture(scope="session", autouse=True)
def database_ready():
    initialize_database()
    seed_database()
    yield


@pytest.fixture
def db_session(database_ready):
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def complaint_text() -> str:
    return (
        "Customer CUST-1024 says they never made transaction TXN-98765 for INR 45000. "
        "The customer-reported location is Bengaluru, while the transaction-associated "
        "location is Mumbai. The device is unrecognized and authentication is not confirmed."
    )


@pytest.fixture
def active_mock_policy(db_session, settings):
    """Temporarily activate the mock-vector policy copy for deterministic RAG tests."""
    policy_data = dict(load_policy_file(DEFAULT_POLICY_FILE))
    policy_data["version"] = MOCK_POLICY_VERSION
    upsert_policy_and_chunks(policy_data)
    embedding_service = EmbeddingService(settings)
    with SessionLocal() as embedding_session:
        with embedding_session.begin():
            embedding_service.embed_policy_chunks(
                embedding_session,
                document_name=policy_data["document_name"],
                version=policy_data["version"],
                force=True,
            )

    policy = db_session.scalar(select(Policy).where(Policy.version == MOCK_POLICY_VERSION))
    assert policy is not None
    policy.is_active = True
    db_session.commit()
    try:
        yield policy_data
    finally:
        policy.is_active = False
        db_session.commit()
