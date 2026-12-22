-- FinTrust database verification queries.
-- Run these statements after selecting the fintrust_fraud database.

SELECT DATABASE() AS current_database;

SHOW TABLES;

SELECT 'users' AS table_name, COUNT(*) AS row_count FROM users
UNION ALL SELECT 'cases', COUNT(*) FROM cases
UNION ALL SELECT 'transactions', COUNT(*) FROM transactions
UNION ALL SELECT 'devices', COUNT(*) FROM devices
UNION ALL SELECT 'customer_history', COUNT(*) FROM customer_history
UNION ALL SELECT 'policies', COUNT(*) FROM policies
UNION ALL SELECT 'policy_chunks', COUNT(*) FROM policy_chunks
UNION ALL SELECT 'evidence_records', COUNT(*) FROM evidence_records
UNION ALL SELECT 'investigation_reports', COUNT(*) FROM investigation_reports
UNION ALL SELECT 'analyst_decisions', COUNT(*) FROM analyst_decisions
UNION ALL SELECT 'audit_logs', COUNT(*) FROM audit_logs
UNION ALL SELECT 'agent_runs', COUNT(*) FROM agent_runs;

SELECT
    TABLE_NAME,
    COLUMN_NAME,
    COLUMN_TYPE,
    IS_NULLABLE,
    COLUMN_KEY
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME IN (
      'users', 'cases', 'transactions', 'devices', 'customer_history',
      'policies', 'policy_chunks', 'evidence_records', 'investigation_reports',
      'analyst_decisions', 'audit_logs', 'agent_runs'
  )
ORDER BY TABLE_NAME, ORDINAL_POSITION;

SELECT
    TABLE_NAME,
    CONSTRAINT_NAME,
    CONSTRAINT_TYPE
FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
WHERE TABLE_SCHEMA = DATABASE()
  AND TABLE_NAME IN (
      'users', 'cases', 'transactions', 'devices', 'customer_history',
      'policies', 'policy_chunks', 'evidence_records', 'investigation_reports',
      'analyst_decisions', 'audit_logs', 'agent_runs'
  )
ORDER BY TABLE_NAME, CONSTRAINT_TYPE, CONSTRAINT_NAME;

SELECT
    TABLE_NAME,
    CONSTRAINT_NAME,
    COLUMN_NAME,
    REFERENCED_TABLE_NAME,
    REFERENCED_COLUMN_NAME
FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
WHERE TABLE_SCHEMA = DATABASE()
  AND REFERENCED_TABLE_NAME IS NOT NULL
ORDER BY TABLE_NAME, ORDINAL_POSITION;

SELECT
    TABLE_NAME,
    INDEX_NAME,
    NON_UNIQUE,
    GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) AS indexed_columns
FROM INFORMATION_SCHEMA.STATISTICS
WHERE TABLE_SCHEMA = DATABASE()
GROUP BY TABLE_NAME, INDEX_NAME, NON_UNIQUE
ORDER BY TABLE_NAME, INDEX_NAME;

SELECT
    c.case_number,
    c.customer_id,
    c.customer_reported_location,
    c.status,
    c.priority,
    u.username AS assigned_analyst,
    (SELECT COUNT(*) FROM transactions AS t WHERE t.case_id = c.id) AS transaction_count,
    (SELECT COUNT(*) FROM evidence_records AS e WHERE e.case_id = c.id) AS evidence_count,
    (SELECT COUNT(*) FROM investigation_reports AS r WHERE r.case_id = c.id) AS report_count,
    (SELECT COUNT(*) FROM analyst_decisions AS d WHERE d.case_id = c.id) AS decision_count,
    (SELECT COUNT(*) FROM agent_runs AS ar WHERE ar.case_id = c.id) AS agent_run_count,
    (SELECT COUNT(*) FROM audit_logs AS al WHERE al.case_id = c.id) AS audit_count
FROM cases AS c
LEFT JOIN users AS u ON u.id = c.assigned_analyst_id
WHERE c.case_number = 'BFS-FRD-1001';

SELECT
    t.transaction_reference,
    t.case_id,
    t.amount,
    t.currency,
    t.transaction_location,
    t.authentication_status,
    t.status AS transaction_status,
    d.device_fingerprint,
    d.is_recognized AS device_is_recognized
FROM transactions AS t
LEFT JOIN devices AS d ON d.id = t.device_id
WHERE t.transaction_reference = 'TXN-98765';

SELECT
    ch.customer_id,
    ch.home_location,
    ch.frequent_locations,
    ch.known_device_count,
    ch.prior_fraud_cases,
    ch.average_transaction_amount
FROM customer_history AS ch
WHERE ch.customer_id = 'CUST-1024';

SELECT
    p.document_name,
    p.version,
    p.title,
    p.document_type,
    p.is_active,
    pc.chunk_index,
    pc.section,
    pc.token_count,
    JSON_LENGTH(pc.embedding) AS embedding_dimensions,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.document_name')) AS metadata_document_name,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.version')) AS metadata_version,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.section')) AS metadata_section,
    JSON_EXTRACT(pc.chunk_metadata, '$.fictional') AS metadata_fictional,
    JSON_EXTRACT(pc.chunk_metadata, '$.not_a_real_bank_policy') AS metadata_not_real_policy
FROM policies AS p
JOIN policy_chunks AS pc ON pc.policy_id = p.id
WHERE p.document_name = 'FICTIONAL_FRAUD_INVESTIGATION_TRAINING_POLICY.md'
  AND p.version = 'TRAINING-0.1'
ORDER BY pc.chunk_index;

SELECT
    e.evidence_reference,
    e.evidence_type,
    e.title,
    e.confidence,
    e.collected_at
FROM evidence_records AS e
JOIN cases AS c ON c.id = e.case_id
WHERE c.case_number = 'BFS-FRD-1001'
ORDER BY e.evidence_reference;

SELECT
    ar.run_reference,
    ar.agent_name,
    ar.status,
    ar.started_at,
    ar.completed_at,
    r.report_reference,
    r.report_type,
    r.status AS report_status,
    r.confidence AS report_confidence
FROM agent_runs AS ar
JOIN cases AS c ON c.id = ar.case_id
LEFT JOIN investigation_reports AS r ON r.agent_run_id = ar.id
WHERE c.case_number = 'BFS-FRD-1001';

SELECT
    ad.decision_reference,
    ad.decision,
    ad.confidence,
    ad.decided_at,
    u.username AS analyst_username,
    r.report_reference
FROM analyst_decisions AS ad
JOIN cases AS c ON c.id = ad.case_id
LEFT JOIN users AS u ON u.id = ad.analyst_id
LEFT JOIN investigation_reports AS r ON r.id = ad.report_id
WHERE c.case_number = 'BFS-FRD-1001';

SELECT
    al.audit_reference,
    al.actor_type,
    al.action,
    al.entity_type,
    al.entity_id,
    al.created_at
FROM audit_logs AS al
JOIN cases AS c ON c.id = al.case_id
WHERE c.case_number = 'BFS-FRD-1001'
ORDER BY al.created_at, al.id;
