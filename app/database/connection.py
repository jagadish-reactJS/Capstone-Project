import logging
import time
from collections.abc import Generator
from typing import Any

from sqlalchemy import MetaData, create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=naming_convention)


engine = create_engine(
    settings.sqlalchemy_database_uri,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_timeout=settings.database_pool_timeout,
    pool_recycle=settings.database_pool_recycle,
    pool_pre_ping=True,
    connect_args={"connect_timeout": settings.database_connect_timeout},
    echo=False,
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    future=True,
)


def get_db() -> Generator[Session, None, None]:
    """Provide a scoped database session for a FastAPI request."""
    db = SessionLocal()
    try:
        yield db
    except SQLAlchemyError:
        db.rollback()
        raise
    finally:
        db.close()


LEGACY_TABLE_NAMES = {
    "customers": "legacy_customers",
    "accounts": "legacy_accounts",
    "transactions": "legacy_transactions",
    "investigators": "legacy_investigators",
    "fraud_cases": "legacy_fraud_cases",
    "fraud_alerts": "legacy_fraud_alerts",
    "case_notes": "legacy_case_notes",
}


def archive_legacy_schema(connection: Any) -> None:
    """Rename the earlier inferred capstone schema without deleting any tables or rows."""
    inspector = inspect(connection)
    existing_tables = set(inspector.get_table_names())
    if "transactions" not in existing_tables or "legacy_transactions" in existing_tables:
        return

    transaction_columns = {column["name"] for column in inspector.get_columns("transactions")}
    if "account_id" not in transaction_columns:
        return

    renames = [
        (source, target)
        for source, target in LEGACY_TABLE_NAMES.items()
        if source in existing_tables and target not in existing_tables
    ]
    if not renames:
        return

    rename_sql = "RENAME TABLE " + ", ".join(
        f"`{source}` TO `{target}`" for source, target in renames
    )
    connection.execute(text(rename_sql))
    logger.info(
        "Archived earlier inferred schema tables",
        extra={"tables": [source for source, _ in renames]},
    )


def initialize_database() -> None:
    """Create all ORM tables when AUTO_CREATE_TABLES is enabled for local development."""
    from app.database import models  # noqa: F401

    with engine.begin() as connection:
        archive_legacy_schema(connection)
    Base.metadata.create_all(bind=engine)
    decision_values = ",".join(f"'{member.value}'" for member in models.DecisionType)
    with engine.begin() as connection:
        table_names = set(inspect(connection).get_table_names())
        if "cases" in table_names:
            case_columns = {column["name"] for column in inspect(connection).get_columns("cases")}
            if "complaint_text" not in case_columns:
                connection.execute(text("ALTER TABLE cases ADD COLUMN complaint_text TEXT NULL"))
            if "primary_transaction_reference" not in case_columns:
                connection.execute(
                    text("ALTER TABLE cases ADD COLUMN primary_transaction_reference VARCHAR(64) NULL")
                )
        if "analyst_decisions" in table_names:
            connection.execute(
                text(
                    "ALTER TABLE analyst_decisions "
                    f"MODIFY COLUMN decision ENUM({decision_values}) NOT NULL"
                )
            )


def check_database_health() -> dict[str, Any]:
    """Execute a lightweight database query and return a redacted health result."""
    started_at = time.perf_counter()
    database_name = engine.url.database or settings.mysql_database
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1")).scalar_one()
        latency_ms = round((time.perf_counter() - started_at) * 1000, 2)
        return {
            "status": "healthy",
            "database": database_name,
            "latency_ms": latency_ms,
        }
    except SQLAlchemyError as exc:
        latency_ms = round((time.perf_counter() - started_at) * 1000, 2)
        logger.error("Database health check failed", exc_info=True)
        return {
            "status": "unhealthy",
            "database": database_name,
            "latency_ms": latency_ms,
            "error_type": type(exc).__name__,
        }


def dispose_engine() -> None:
    """Return pooled connections during application shutdown."""
    engine.dispose()
