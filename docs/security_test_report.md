# Security Test Report — FinTrust Bank Fraud Investigation

Review date: **2026-12-21 UTC**  
Scope: FastAPI backend, Streamlit frontend API interaction, authentication/authorization, input validation, SQL injection resistance, XSS handling, audit/governance controls, Gemini/RAG abuse resistance, outage behavior, secrets handling, dependency vulnerabilities, and autonomous-action prevention.  
Data: synthetic fictional training data only.

## 1. Executive summary

The application demonstrates a strong security posture for a local capstone submission:

- Authentication and role-based authorization are enforced server-side.
- JWT validation checks signature, issuer, expiration, required claims, and token type.
- Database roles are authoritative; a syntactically valid token containing an elevated role claim does **not** elevate the actual user's permissions.
- Evidence tools are read-only in tested paths.
- The human-review gate is technically enforced in both orchestration implementations.
- No automatic refund, account-freeze, autonomous approval, or final AI fraud-decision path was identified.
- Audit update/delete is blocked at the SQLAlchemy ORM level and mutation methods are absent/rejected at the API level.
- SQL-injection-like input is rejected or parameterized as inert data in tested paths.
- Database outage responses are generic and do not expose connection strings, secrets, tracebacks, or internal error details.
- Prompt-injection content is treated as untrusted data and does not override extraction or RAG grounding rules in deterministic tests.
- Direct dependencies with fixable scanner findings were remediated during this review.

Important remaining security limitations:

1. `orjson==3.13.0` has four upstream advisories with no fixed release currently listed. It is a transitive requirement of `langgraph-checkpoint-mysql`; this is a production blocker.
2. The submitted local `.env` file contains non-placeholder secret values. Values were not copied into this report. The file is mode `0600` and gitignored, but it must not be distributed in a submission archive; exposed real credentials should be rotated.
3. Audit immutability is enforced at the ORM/API layer, not by database-level privileges/triggers or an external append-only sink.
4. ADK uses in-memory runtime session state; durable evidence is persisted separately, but this differs from LangGraph durable MySQL checkpointing.
5. Rate limiting is per-process/in-memory and therefore not sufficient for multi-instance production deployment.
6. The current local development database connects as `root` because the pre-existing local container volume does not accept the configured `fintrust_app` password. Fresh documented setup uses `fintrust_app`. This local environment deviation should be corrected before shared use.

## 2. Security-relevant execution evidence

### 2.1 Final automated suite

Command executed:

```bash
.venv/bin/python -m pytest -q --tb=short 2>&1 | tee /tmp/fintrust-pytest-final.log
```

Final output:

```text
101 passed, 1 skipped in 48.60s
```

The skipped test is the deliberately opt-in live Gemini smoke test. No final live Gemini API security claim is made.

### 2.2 Compile verification

```bash
.venv/bin/python -m compileall -q app frontend tests scripts && echo 'compileall: PASS'
```

Output:

```text
compileall: PASS
```

### 2.3 Live frontend/API integration

```bash
.venv/bin/python scripts/test_frontend_live.py
```

Final result:

```json
{
  "passed": true,
  "screens_tested": 13,
  "reference_case_id": 1
}
```

No password or token was printed.

### 2.4 Dependency integrity

```bash
.venv/bin/python -m pip check
```

Output:

```text
No broken requirements found.
```

Hash dry run:

```bash
.venv/bin/python -m pip install --dry-run --require-hashes -r requirements-lock.txt
```

Result: exit 0. Lock consistency: **95 entries, 0 mismatches**.

## 3. Authentication and JWT security

| Test / inspection | Evidence | Result |
|---|---|---|
| Correct analyst/admin login succeeds | `tests/test_api_backend.py`, `tests/test_api_security.py` | PASS |
| Wrong password rejected with generic 401 | `test_login_success_failure_and_authentication_required` | PASS |
| Missing token rejected | API tests | PASS |
| Invalid token rejected | API tests | PASS |
| Wrong JWT signature rejected | `test_jwt_rejects_wrong_signature_expired_token_and_wrong_issuer` | PASS |
| Expired JWT rejected | same test | PASS |
| Wrong issuer rejected | same test | PASS |
| Token type/issuer/required claims checked | `app/security/authentication.py` | PASS |
| Passwords hashed with PBKDF2-HMAC-SHA256 and random salts | `test_password_hashing_is_salted_and_verified` | PASS |
| Password hash absent from login/user responses | API tests | PASS |

Positive implementation details:

- PBKDF2 iteration count is configurable and constrained to at least 100,000; the configured default is higher.
- Password verification uses constant-time comparison.
- Failed or inactive-user authentication performs a timing-equalizing hash operation.
- Production configuration rejects bootstrap passwords.
- JWT secret must be non-placeholder and at least 32 characters.
- JWTs include issuer, subject, role, issued-at, expiration, and token ID claims.
- PyJWT was upgraded from `2.10.1` to `2.15.1` during final remediation.

A PyJWT warning initially appeared because the negative test used a deliberately wrong secret shorter than 32 bytes. The test secret was corrected; the final suite had no warning summary.

## 4. Authorization and access control

| Test / inspection | Evidence | Result |
|---|---|---|
| Analyst cannot access admin user-management endpoints | `test_role_based_authorization_matrix` | PASS |
| Admin can access user-management endpoints | same test | PASS |
| Unauthenticated user-management access rejected | same test | PASS |
| Admin cannot submit analyst review decision | `test_role_based_authorization_and_review_validation` | PASS |
| Forged admin role claim in JWT does not override database role | `test_jwt_role_claim_is_not_trusted_over_database_role` | PASS |
| Human review requires confirmed human input | schema validation and human-review tests | PASS |
| Missing/unauthorized analyst rejected without writes | `test_missing_or_unauthorized_analyst_is_rejected_without_write` | PASS |

The role-claim test is significant: even when a syntactically valid token was created with an administrator role claim for the analyst username, the backend loaded the user from the database and still returned HTTP 403 for `/users`.

Observed API role design:

- review endpoint: active analyst only;
- user administration: admin only;
- audit viewing: admin/auditor/analyst subject to endpoint logic and case assignment;
- internal compliance control: analyst/investigator database roles.

## 5. Input validation, SQL injection, and XSS

### 5.1 Input validation

Covered behavior includes:

- constrained case-number and thread-id characters;
- complaint/text length constraints;
- rationale minimum length;
- required human confirmation;
- numeric path and query bounds;
- pagination limit/offset bounds;
- enum validation for status, priority, framework, and decision type.

Result: **PASS** in tested paths.

### 5.2 SQL injection resistance

Tests in `tests/test_api_security.py` verified:

1. A case number containing SQL-injection-like syntax (`';DROP TABLE...`) is rejected with HTTP 422 before persistence.
2. SQL-injection-like free text in description/complaint fields is persisted exactly as inert data through ORM parameterization and does not affect existing case retrieval.

Result: **PASS** in tested paths.

Limitations: this is targeted validation/ORM testing, not a complete SQL injection fuzzing engagement.

### 5.3 XSS handling

The API returns JSON rather than rendering user-controlled HTML. Frontend shared raw-HTML helpers use `html.escape`; dynamic business data is generally rendered through Streamlit widgets, dataframes, and JSON display rather than raw HTML.

Automated tests checked inert JSON persistence/retrieval and frontend escaping helpers. Result: **PASS with caveat**.

Caveat: HTML-like input is not rejected solely because it contains markup. Security depends on correct output encoding at every rendering boundary. Any future use of raw HTML rendering must preserve escaping.

## 6. Error handling and information disclosure

Covered behavior:

- SQLAlchemy errors are caught by a generic database boundary and returned as HTTP 503 with a redacted message and request ID.
- Unexpected exceptions are returned as generic HTTP 500 responses with request IDs.
- Detailed exceptions remain in server-side logs.
- Degraded readiness does not expose connection strings, passwords, JWT secrets, or Gemini keys.
- Tested database outage responses did not leak internal exception details.

Result: **PASS** in tested paths.

## 7. Audit append-only behavior

Verified controls:

- SQLAlchemy `before_update` on `AuditLog` raises `AppendOnlyAuditError`.
- SQLAlchemy `before_delete` on `AuditLog` raises `AppendOnlyAuditError`.
- The audit API exposes read-only retrieval.
- `PUT`, `PATCH`, and `DELETE` audit mutation attempts are rejected with HTTP 405.
- Audit details avoid copying complaint text or secrets.
- Security tests directly verified ORM update/delete rejection.

Result: **PASS at ORM/API level**.

Important limitation: raw database users with sufficient privileges could still mutate tables. Production requires least-privilege database roles, database triggers or immutable storage, external audit shipping, and/or a write-once audit sink.

## 8. Human governance and autonomous-action prevention

Security/governance tests and orchestration demonstrations verified:

- no automatic refund routes or functions are exposed;
- no account-freeze routes or functions are exposed;
- report schemas contain no consequential authorization command fields;
- normalized reports default to `human_review_required=true`;
- AI-generated normalized reports retain `final_fraud_verdict=None`;
- LangGraph and ADK initially stop at `awaiting_human_review`;
- unauthorized analyst resume attempts are rejected in both frameworks;
- consequential decisions must be durably recorded before completion;
- repeat resume after completion is rejected;
- exact repeated decision references are idempotent only when all content matches;
- conflicting reuse of a decision reference is rejected.

Final orchestration demonstration summary:

```json
{
  "initial_statuses": {
    "adk": "awaiting_human_review",
    "langgraph": "awaiting_human_review"
  },
  "parity_matches": true,
  "unauthorized": {
    "adk": {"status": "failed", "rejected": true, "autonomous": false},
    "langgraph": {"status": "failed", "rejected": true, "autonomous": false}
  },
  "validated": {
    "adk": {"status": "completed", "autonomous": false, "final": null},
    "langgraph": {"status": "completed", "autonomous": false, "final": null}
  }
}
```

Result: **PASS for capstone-scope controls**.

Production caveats:

- The capstone does not implement enterprise IAM, MFA, signed user actions, token revocation, or segregation-of-duties policy.
- `human_decision_confirmed` is an application-level attestation. The API correctly derives analyst identity from JWT, but production non-repudiation requires stronger signed-action evidence.

## 9. Gemini/RAG abuse resistance

Deterministic tests verified:

- mock mode does not require or use a live key;
- structured output is constrained by schemas;
- unsupported or hallucinated extracted facts are cleared and warned about;
- prompt-injection-like complaint text does not override extraction rules;
- prompt-injection-like policy text is treated as untrusted data;
- fabricated policy citations outside the retrieved set are rejected;
- a non-abstaining answer without valid citations is converted to abstention;
- unrelated/missing policy evidence causes abstention;
- output schemas have no autonomous authorization/command fields;
- empty/malformed model responses and bounded retry/non-retry behavior are covered by injected-client tests.

Result: **PASS in deterministic tested paths**.

Live Gemini output is inherently variable and was not executed in the final automated suite. Live API tests remain opt-in.

## 10. Frontend secret and database-access posture

Source scan result:

- no direct SQLAlchemy/PyMySQL/MySQL connection use in `frontend/`;
- no JWT secret, Gemini key, or password-hash references in `frontend/`;
- the frontend uses the REST API client and bearer token;
- business screens do not implement a direct-database fallback.

Result: **PASS**.

The Streamlit token remains in browser/session memory for the user session. Production deployment would require secure cookie/session design, CSRF considerations appropriate to the chosen frontend architecture, TLS, and centralized logout/revocation behavior.

## 11. Secrets and `.gitignore`

Observed controls:

- `.env` is listed in `.gitignore`;
- local `.env` file mode is `0600`;
- `.env.example` contains placeholders rather than real secrets;
- no occurrence of the local Gemini key, database passwords, JWT secret, or bootstrap passwords was found outside the gitignored `.env` file;
- configuration uses `SecretStr` for sensitive settings;
- scripts print only Boolean configured/not-configured key status, not secret values.

Finding: the submitted local `.env` contains actual-looking/non-placeholder secret values. They were not copied into this report. This is acceptable for a private local runtime file but not for a distributed submission archive. Any real key/password that has been shared in an archive, screenshot, chat, ticket, or repository should be rotated.

## 12. Dependency vulnerability scan

### 12.1 Method

A temporary isolated virtual environment was created for `pip-audit`, preventing scanner installation from modifying the project environment. The scanner was run against `requirements-lock.txt`.

### 12.2 Initial findings and remediation

Initial scan findings included vulnerable versions of:

- `cryptography==46.0.7`;
- `pyjwt==2.10.1`;
- `pytest==8.4.2`;
- `orjson==3.13.0`.

Remediation performed:

| Package | Before | After | Status |
|---|---:|---:|---|
| cryptography | 46.0.7 | 51.0.1 | Remediated according to final scan |
| pyjwt | 2.10.1 | 2.15.1 | Remediated according to final scan |
| pytest | 8.4.2 | 9.2.0 | Remediated according to final scan |
| orjson | 3.13.0 | 3.13.0 | Unresolved; no fixed release listed |

The full test suite was executed successfully after these upgrades.

### 12.3 Final scan result

```text
Found 4 known vulnerabilities in 1 package
Name   Version ID              Fix Versions
------ ------- --------------- ------------
orjson 3.13.0  PYSEC-2026-4404
orjson 3.13.0  PYSEC-2026-4405
orjson 3.13.0  PYSEC-2026-4403
orjson 3.13.0  PYSEC-2026-4406
```

The advisory descriptions include memory corruption, use-after-free, and key-collision risks in `orjson.dumps()`/`orjson.loads()`. These are serious upstream issues.

Relevant mitigating observations:

- `orjson` is not a direct project dependency;
- it is required by `langgraph-checkpoint-mysql`;
- the project's LangGraph checkpoint import path did not load `orjson` in a fresh interpreter check;
- the application does not use FastAPI's deprecated `ORJSONResponse`;
- source inspection did not find direct application calls to `orjson.dumps` or `orjson.loads`.

Despite those observations, the package is installed and the scanner finding remains real. It must be treated as a **production blocker** until upstream publishes a fixed release or the dependency chain removes/replaces it. Do not claim the dependency scan is clean.

## 13. Rate limiting and availability

The API implements an in-memory fixed-window per-process limiter with:

- normal per-minute request limit;
- stricter login limit;
- HTTP 429 and `Retry-After` behavior;
- health-check exemption.

Result: **PASS for local single-process capstone behavior**.

Production limitation: independent processes do not share counters. Use a Redis-backed limiter, API gateway, reverse proxy, or cloud WAF for distributed enforcement.

## 14. Database-account posture

The documented setup uses a dedicated `fintrust_app` MySQL account with privileges scoped to the application database. The current local runtime, however, uses `root` because the pre-existing container volume does not accept the configured `fintrust_app` password.

This local deviation did not prevent tests from passing, but it violates least-privilege expectations for shared environments. Recommended remediation:

1. choose a strong unique `fintrust_app` password;
2. update the MySQL account properly using an administrative root session;
3. update private `.env` without committing it;
4. restart services;
5. verify the application no longer connects as root.

No password values are printed in this report.

## 15. Production-readiness gaps not present as test failures

These are not capstone test failures, but they must not be represented as complete:

- database migrations/versioning are not implemented; SQLAlchemy `create_all` is used for local schema initialization;
- audit immutability is not database-level;
- ADK runtime state is in-memory;
- no distributed rate limiting;
- no token revocation list or refresh-token design;
- no MFA/enterprise IAM;
- no signed human-action non-repudiation mechanism;
- no distributed concurrency locking;
- no production secrets manager integration;
- no TLS termination configuration;
- no multi-instance deployment validation;
- unresolved upstream `orjson` advisories;
- no complete fuzzing or third-party penetration test.

## 16. Security conclusion

For the requested local capstone scope, the implemented security and governance controls are strong and well evidenced. The final deterministic suite passes, the live frontend/API integration passes, dependency integrity checks pass, and fixable direct/transitive scanner findings were remediated.

Security compliance is **not** claimed without qualification because:

1. `orjson` still has unresolved upstream advisories;
2. original Devin provenance evidence is absent;
3. audit and rate-limit controls are local/application-level rather than production-grade;
4. the current local database uses `root`;
5. `.env` contains local secrets that must remain private and should be rotated if ever distributed.
