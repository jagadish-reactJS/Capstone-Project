import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from app.database.connection import engine

REQUIRED_TABLES = [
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
]

CASE_NUMBER = "BFS-FRD-1001"
TRANSACTION_REFERENCE = "TXN-98765"


def rows_as_dicts(result: Any) -> list[dict[str, Any]]:
    return [dict(row._mapping) for row in result]


def main() -> int:
    errors: list[str] = []
    with engine.connect() as connection:
        existing_tables = set(inspect(connection).get_table_names())
        missing_tables = [table for table in REQUIRED_TABLES if table not in existing_tables]
        if missing_tables:
            errors.append(f"Missing tables: {', '.join(missing_tables)}")

        table_counts: dict[str, int] = {}
        for table in REQUIRED_TABLES:
            if table in existing_tables:
                table_counts[table] = connection.execute(
                    text(f"SELECT COUNT(*) FROM `{table}`")
                ).scalar_one()

        case_rows = rows_as_dicts(
            connection.execute(
                text(
                    """
                    SELECT
                        c.case_number,
                        c.customer_id,
                        c.customer_reported_location,
                        (SELECT COUNT(*) FROM transactions AS t WHERE t.case_id = c.id) AS transaction_count,
                        (SELECT COUNT(*) FROM evidence_records AS e WHERE e.case_id = c.id) AS evidence_count,
                        (SELECT COUNT(*) FROM investigation_reports AS r WHERE r.case_id = c.id) AS report_count,
                        (SELECT COUNT(*) FROM analyst_decisions AS d WHERE d.case_id = c.id) AS decision_count,
                        (SELECT COUNT(*) FROM agent_runs AS ar WHERE ar.case_id = c.id) AS agent_run_count,
                        (SELECT COUNT(*) FROM audit_logs AS al WHERE al.case_id = c.id) AS audit_count
                    FROM cases AS c
                    WHERE c.case_number = :case_number
                    """
                ),
                {"case_number": CASE_NUMBER},
            )
        )
        if not case_rows:
            errors.append(f"Seed case {CASE_NUMBER} was not found")
            case_summary = None
        else:
            case_summary = case_rows[0]
            expected_counts = {
                "transaction_count": 1,
                "evidence_count": 4,
                "report_count": 1,
                "decision_count": 1,
                "agent_run_count": 1,
                "audit_count": 3,
            }
            for column, minimum in expected_counts.items():
                if int(case_summary[column]) < minimum:
                    errors.append(f"{column} is below {minimum} for {CASE_NUMBER}")

        transaction_rows = rows_as_dicts(
            connection.execute(
                text(
                    """
                    SELECT
                        t.transaction_reference,
                        t.amount,
                        t.currency,
                        t.transaction_location,
                        t.authentication_status,
                        d.is_recognized AS device_is_recognized
                    FROM transactions AS t
                    LEFT JOIN devices AS d ON d.id = t.device_id
                    WHERE t.transaction_reference = :transaction_reference
                    """
                ),
                {"transaction_reference": TRANSACTION_REFERENCE},
            )
        )
        if not transaction_rows:
            errors.append(f"Seed transaction {TRANSACTION_REFERENCE} was not found")
            transaction_summary = None
        else:
            transaction_summary = transaction_rows[0]
            if str(transaction_summary["amount"]) != "45000.0000":
                errors.append("Seed transaction amount is not INR 45000.0000")
            if transaction_summary["currency"] != "INR":
                errors.append("Seed transaction currency is not INR")
            if transaction_summary["transaction_location"] != "Mumbai":
                errors.append("Seed transaction location is not Mumbai")
            if transaction_summary["authentication_status"] != "not_confirmed":
                errors.append("Seed authentication status is not not_confirmed")
            if int(transaction_summary["device_is_recognized"]) != 0:
                errors.append("Seed device is not unrecognized")

        policy_chunks = rows_as_dicts(
            connection.execute(
                text(
                    """
                    SELECT
                        p.document_name,
                        p.version,
                        p.title,
                        p.document_type,
                        JSON_UNQUOTE(JSON_EXTRACT(p.document_metadata, '$.fictional')) AS document_fictional,
                        JSON_UNQUOTE(JSON_EXTRACT(p.document_metadata, '$.training_only')) AS document_training_only,
                        JSON_UNQUOTE(JSON_EXTRACT(p.document_metadata, '$.not_a_real_bank_policy')) AS document_not_real_policy,
                        pc.chunk_index,
                        pc.section,
                        JSON_LENGTH(pc.embedding) AS embedding_dimensions,
                        JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.document_name')) AS metadata_document_name,
                        JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.version')) AS metadata_version,
                        JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.section')) AS metadata_section,
                        JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.fictional')) AS metadata_fictional,
                        JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.training_only')) AS metadata_training_only,
                        JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.not_a_real_bank_policy')) AS metadata_not_real_policy
                    FROM policies AS p
                    JOIN policy_chunks AS pc ON pc.policy_id = p.id
                    WHERE p.document_name = 'FICTIONAL_FRAUD_INVESTIGATION_TRAINING_POLICY.md'
                      AND p.version = 'TRAINING-0.1'
                    ORDER BY pc.chunk_index
                    """
                )
            )
        )
        if len(policy_chunks) < 3:
            errors.append("Fewer than three fictional policy chunks were found")
        for chunk in policy_chunks:
            if "FICTIONAL" not in chunk["title"] or "Not a Real Bank Policy" not in chunk["title"]:
                errors.append("Policy title does not clearly label the sample as fictional and not real")
            if chunk["document_type"] != "fictional_training_policy":
                errors.append("Policy document type is not fictional_training_policy")
            for flag_column in (
                "document_fictional",
                "document_training_only",
                "document_not_real_policy",
                "metadata_fictional",
                "metadata_training_only",
                "metadata_not_real_policy",
            ):
                if str(chunk[flag_column]).lower() != "true":
                    errors.append(f"Policy safety flag {flag_column} is not true")
            if chunk["metadata_document_name"] != chunk["document_name"]:
                errors.append("Policy chunk metadata does not preserve the document name")
            if chunk["metadata_version"] != chunk["version"]:
                errors.append("Policy chunk metadata does not preserve the document version")
            if chunk["metadata_section"] != chunk["section"]:
                errors.append("Policy chunk metadata does not preserve the section")
            if int(chunk["embedding_dimensions"]) <= 0:
                errors.append("Policy chunk embedding is empty")

        history_rows = rows_as_dicts(
            connection.execute(
                text(
                    """
                    SELECT customer_id, home_location, frequent_locations, known_device_count
                    FROM customer_history
                    WHERE customer_id = 'CUST-1024'
                    """
                )
            )
        )
        if not history_rows:
            errors.append("Customer history for CUST-1024 was not found")

        result = {
            "required_tables": REQUIRED_TABLES,
            "missing_tables": missing_tables,
            "table_counts": table_counts,
            "case_relationship_summary": case_summary,
            "transaction_fact_summary": transaction_summary,
            "customer_history": history_rows,
            "policy_chunk_metadata": policy_chunks,
            "errors": errors,
            "verified": not errors,
        }

    print(json.dumps(result, indent=2, default=str))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
