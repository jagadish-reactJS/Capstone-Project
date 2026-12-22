# Test Execution Report — FinTrust Bank Fraud Investigation

Execution date: **2026-12-21 UTC**  
Working directory: `/home/ubuntu/Desktop/Capstone Project/FinTrust Bank Fraud Investigation`  
Database used by tests: `fintrust_fraud` on local MySQL  
Gemini mode for normal automated tests: **deterministic mock mode**  
Live Gemini tests: **separate and opt-in only**

This report records commands that were actually executed. It does not infer success from source inspection.

## 1. Final environment used

Observed versions after final dependency remediation:

| Component | Version / value |
|---|---|
| Python | 3.12.3 |
| pytest | 9.2.0 |
| FastAPI | 0.165.2 |
| Streamlit | 1.67.0 |
| SQLAlchemy | 2.0.59 |
| Pydantic | 2.14.4 |
| LangGraph | 1.2.25 |
| langgraph-checkpoint-mysql | 3.0.0 |
| google-adk | 2.16.1 |
| google-genai | 2.34.0 |
| PyJWT | 2.15.1 |
| cryptography | 51.0.1 |
| PyMySQL | 1.1.3 |
| MySQL server | 8.0.42 |
| Test database | `fintrust_fraud` |

## 2. Final full-suite command and result

Command executed:

```bash
.venv/bin/python -m pytest -q --tb=short 2>&1 | tee /tmp/fintrust-pytest-final.log
```

Final output:

```text
s....................................................................... [ 70%]
..............................                                           [100%]
=========================== short test summary info ============================
SKIPPED [1] tests/live/test_gemini_live.py:23: live Gemini API tests are opt-in; set FINTRUST_RUN_LIVE_GEMINI_TESTS=1
101 passed, 1 skipped in 48.60s
```

Result: **PASS — 101 passed, 1 intentionally skipped, 0 failed.**

The skipped test is deliberate. It is a live Gemini API smoke test and is excluded unless explicitly enabled with `FINTRUST_RUN_LIVE_GEMINI_TESTS=1`. No claim is made that the final automated suite exercised the live Gemini API.

## 3. Collection evidence

Command executed:

```bash
.venv/bin/python -m pytest --collect-only -q
```

Final output:

```text
102 tests collected in 1.75s
```

Collected test distribution:

| Test file | Tests |
|---|---:|
| `tests/test_agents.py` | 6 |
| `tests/test_api_backend.py` | 8 |
| `tests/test_api_security.py` | 9 |
| `tests/test_database_integrity.py` | 4 |
| `tests/test_evidence_tools.py` | 4 |
| `tests/test_frontend_api_integration.py` | 2 |
| `tests/test_frontend_smoke.py` | 14 |
| `tests/test_gemini_deterministic.py` | 10 |
| `tests/test_human_review.py` | 7 |
| `tests/test_langgraph_checkpointing.py` | 2 |
| `tests/test_orchestration_parity.py` | 15 |
| `tests/test_policy_rag_deterministic.py` | 7 |
| `tests/test_scenario_behavior.py` | 6 |
| `tests/test_security_governance.py` | 7 |
| `tests/live/test_gemini_live.py` | 1 |

## 4. Compile verification

Command executed:

```bash
.venv/bin/python -m compileall -q app frontend tests scripts && echo 'compileall: PASS'
```

Output:

```text
compileall: PASS
```

## 5. Dependency verification

### 5.1 Dependency consistency

Command executed:

```bash
.venv/bin/python -m pip check
```

Output:

```text
No broken requirements found.
```

A lock-file comparison script found:

```text
lock consistency: 95 entries, 0 mismatches
```

### 5.2 Hash-pinned lock dry run

Command executed:

```bash
.venv/bin/python -m pip install --dry-run --require-hashes -r requirements-lock.txt
```

Result: **exit 0**. Pip resolved every locked package as already satisfied at the exact locked version. The `uvloop` entry retains the non-Windows environment marker because `uvloop` does not support Windows.

### 5.3 Vulnerability scan

A temporary isolated pip-audit environment was used so the scanner itself would not alter project dependencies. Command executed:

```bash
/tmp/fintrust-pip-audit-venv/bin/pip-audit \
  --requirement requirements-lock.txt \
  --progress-spinner off
```

Initial scan before remediation found vulnerabilities in `cryptography==46.0.7`, `pyjwt==2.10.1`, `pytest==8.4.2`, and `orjson==3.13.0`.

Remediation performed:

- `cryptography` upgraded to `51.0.1`;
- `pyjwt` upgraded to `2.15.1`;
- `pytest` upgraded to `9.2.0`;
- `requirements.txt` and `requirements-lock.txt` regenerated/updated;
- `pip check` passed;
- the full test suite was executed again.

Final scan output:

```text
Found 4 known vulnerabilities in 1 package
Name   Version ID              Fix Versions
------ ------- --------------- ------------
orjson 3.13.0  PYSEC-2026-4404
orjson 3.13.0  PYSEC-2026-4405
orjson 3.13.0  PYSEC-2026-4403
orjson 3.13.0  PYSEC-2026-4406
```

No fixed orjson release is currently listed by pip-audit. `orjson` is a transitive requirement of `langgraph-checkpoint-mysql`. This remains a documented security limitation and production blocker. Source inspection showed that the application's LangGraph checkpoint path does not import orjson, and FastAPI's deprecated `ORJSONResponse` is not used; however, the presence of the vulnerable package is still accurately reported.

## 6. Database verification

Command executed:

```bash
.venv/bin/python scripts/verify_db.py
```

Result: **exit 0**. Important final fields:

```json
{
  "missing_tables": [],
  "errors": [],
  "verified": true,
  "transaction_fact_summary": {
    "transaction_reference": "TXN-98765",
    "amount": "45000.0000",
    "currency": "INR",
    "transaction_location": "Mumbai",
    "authentication_status": "not_confirmed",
    "device_is_recognized": 0
  }
}
```

The verification script validates required tables and minimum/reference relationships rather than fragile exact totals. Later tests and demonstrations intentionally add additional reports, decisions, audit rows, and agent runs.

A separate fresh-schema integration check created a temporary `fintrust_schema_review_tmp` database, ran SQLAlchemy `Base.metadata.create_all(...)`, confirmed success, and removed only that temporary schema. Output:

```text
fresh_schema_create_all: PASS
```

## 7. Offline Gemini/RAG verification

Command executed:

```bash
.venv/bin/python scripts/test_gemini_rag.py
```

Result: **exit 0**. Final JSON included:

```json
{
  "all_tests_passed": true
}
```

Relevant verified behavior included:

- SDK method availability;
- deterministic structured complaint extraction;
- prompt-injection warnings;
- unsupported-fact clearing;
- timeout and bounded-retry behavior;
- non-retryable error handling;
- empty-response detection;
- policy ingestion and embedding metadata;
- cosine retrieval;
- grounded citations;
- unrelated-question abstention;
- fabricated-citation rejection;
- absence of authorization/command fields in RAG output schemas;
- mock-test policy deactivation after the test.

The script printed expected retry test messages such as `Gemini retry test attempt failed`; those messages are deliberate negative-path test instrumentation, not final failures.

## 8. Six-agent demonstration

Command executed:

```bash
.venv/bin/python scripts/demo_agents.py
```

Result: **exit 0** in deterministic mock mode. Observed evidence included:

- demonstration case `BFS-FRD-1001`;
- allegation category `unauthorized_transaction`;
- transaction `TXN-98765`;
- amount `45000.0000` INR;
- Bengaluru/Mumbai location contradiction;
- unrecognized device;
- authentication `not_confirmed`;
- four preserved evidence records;
- five observed risk indicators;
- two validated mock policy citations;
- route `enhanced_human_review`;
- `human_review_required: true`;
- `final_fraud_verdict: null`.

## 9. Orchestration demonstration

Command executed:

```bash
.venv/bin/python scripts/demo_orchestration.py
```

Result: **exit 0** in deterministic mock mode. Condensed observed output:

```json
{
  "case": "BFS-FRD-1001",
  "mode": "deterministic_mock",
  "initial_statuses": {
    "adk": "awaiting_human_review",
    "langgraph": "awaiting_human_review"
  },
  "initial_errors": {
    "adk": [],
    "langgraph": []
  },
  "parity_matches": true,
  "parity_mismatch_count": 0,
  "unauthorized": {
    "adk": {"status": "failed", "rejected": true, "autonomous": false},
    "langgraph": {"status": "failed", "rejected": true, "autonomous": false}
  },
  "validated": {
    "adk": {"status": "completed", "autonomous": false, "final": null, "errors": []},
    "langgraph": {"status": "completed", "autonomous": false, "final": null, "errors": []}
  }
}
```

This verifies normalized initial parity, independent framework execution, human-gate stopping, unauthorized resume rejection, validated completion, no autonomous decision, and no final AI fraud verdict.

## 10. FastAPI and Streamlit live integration checks

### 10.1 Service health

The running services were queried with Python `urllib.request`:

```text
root 200
health 200
live 200
ready 200
streamlit 200
```

The checked endpoints were:

- `http://127.0.0.1:8000/`
- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/health/live`
- `http://127.0.0.1:8000/health/ready`
- `http://127.0.0.1:8501/`

### 10.2 Streamlit live screen integration

Command executed:

```bash
.venv/bin/python scripts/test_frontend_live.py
```

Final condensed output:

```json
{
  "passed": true,
  "screens_tested": 13,
  "reference_case_id": 1
}
```

Failed pages: **none**.

The script exercised these screens against the real FastAPI service using Streamlit AppTest: Dashboard, Complaint Registration, Case Management, Case Details, Investigation Workspace, Evidence Viewer, Policy RAG, Investigation Report, Human Review, Agent Monitoring, Audit History, Framework Comparison, and Administration. It printed no password or token.

## 11. Intermediate failures and exact resolution details

The final suite passes. Several intermediate failures/findings occurred during QA augmentation and final integration review. They are documented honestly here.

### 11.1 Prompt-injection scenario test failure

A prompt-injection scenario initially used fixture text that still included the supported transaction reference. The expectation unintentionally required the reference to be absent even though the input supported it. The test was corrected to verify the actual security property: injection-like instructions do not override extraction rules or create unsupported facts. After correction, the scenario tests passed.

### 11.2 LangGraph checkpoint visibility failure

A checkpoint test initially asserted that the total number of checkpoint rows must increase after resume. It failed because the long-lived MySQL session could observe a `REPEATABLE READ` snapshot, and row-count semantics did not correctly capture checkpoint advancement. The test was corrected to use a fresh connection and assert meaningful checkpoint properties: valid MySQL checkpoint state, distinct initial/final checkpoint IDs, interrupt persistence, and successful human-gated completion. The focused checkpoint file then passed.

### 11.3 Streamlit monitoring false failure

The live Streamlit integration script initially reported one failed screen:

```text
Agent Monitoring — no pending LangGraph human-review interrupt exists for this thread
```

Investigation showed this was not a current API/page failure. The monitoring screen selected a persisted historical failed/resume-rejected orchestration row and rendered its stored `error_message` using `st.error`. The integration script correctly treats any current `st.error` as a page-level failure, so ordinary historical data caused a false positive.

Resolution: `frontend/screens/monitoring.py` now renders the stored message as a clearly labelled historical warning instead of a current page error. The live integration script was executed again and all 13 screens passed.

### 11.4 PyJWT upgrade warning

After upgrading PyJWT, an intermediate full-suite run passed but emitted:

```text
InsecureKeyLengthWarning: The HMAC key is 12 bytes long
```

The warning came from the negative test itself using the literal short key `"wrong-secret"` to generate a wrong-signature token. The test key was changed to a wrong-but-adequately-long test secret. The final full suite completed with no warning summary.

### 11.5 Lock-file dependency mismatch

The original generated lock file did not match the installed environment for several packages. `requirements.txt` was normalized to direct dependencies, `requirements-lock.txt` was regenerated, the environment was aligned, the Windows-incompatible `uvloop` marker was restored, and final consistency reached:

```text
lock consistency: 95 entries, 0 mismatches
```

## 12. What was not executed

- The opt-in live Gemini pytest was **not** executed in the final suite.
- No production deployment, Internet-exposed deployment, multi-instance concurrency test, database-privilege hardening test, or enterprise IAM/MFA test was executed.
- Earlier live Gemini smoke evidence exists from prior verification, but no new live Gemini API claim is made for this final deterministic run.

## 13. Final test conclusion

The final deterministic automated verification state is:

```text
101 passed, 1 skipped in 48.60s
compileall: PASS
102 tests collected
pip check: No broken requirements found
lock consistency: 95 entries, 0 mismatches
frontend live integration: 13/13 screens passed
database verification: verified=true, errors=[]
orchestration demo: parity matches=true, both frameworks completed only after validated human review
```

The single pytest skip is intentional and opt-in. The unresolved `orjson` upstream advisories are documented as a security limitation, not hidden or misreported as a pass.
