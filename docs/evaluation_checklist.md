# Evaluation Checklist — FinTrust Bank Fraud Investigation

Participant: **A Jagadish Naidu**  
Review date: **2026-12-21 UTC**  
Review role: Senior QA Automation Engineer, Application Security Tester, and GenAI case-study evaluator

## 1. Mandatory completeness check

The evaluator prompt requires a completeness check before detailed evaluation. The runtime implementation was inspected directly and the automated suite was executed. Results below distinguish the submitted runtime evidence from QA augmentation added during this review.

| Required component | Status | Observable evidence / gap |
|---|---:|---|
| Business understanding and objectives | Present | `README.md` describes the fraud/dispute investigation problem, synthetic case, objectives, and governance constraints. |
| Presentation layer | Present | `frontend/streamlit_app.py`, `frontend/screens/`, and `frontend/api_client.py` implement the Streamlit analyst portal. |
| FastAPI microservice layer | Present | `app/main.py` and `app/api/` implement case, investigation, review, audit, dashboard, monitoring, user, and health endpoints. |
| GenAI knowledge layer | Present | `app/services/gemini_service.py`, `app/services/embedding_service.py`, `app/services/rag_service.py`, constrained Pydantic schemas, mock mode, embeddings, policy retrieval, citations, and abstention. |
| LangGraph orchestration | Present | `app/orchestration/langgraph_flow.py` uses explicit state, MySQL checkpoints, conditional routing, and a framework interrupt at `human_review_gate`. |
| Google ADK orchestration | Present | `app/orchestration/adk_flow.py` and `app/orchestration/adk/` implement an independent sequential ADK coordinator and specialized agents. |
| Both implementations behind a common interface | Present | `app/orchestration/base.py` provides shared input/output, runtime selection, persistence, and comparison structures. |
| Same synthetic case across both runtimes | Present | `tests/test_orchestration_parity.py` executes identical fixtures through LangGraph and ADK and compares normalized behavior. |
| Complaint Intake / GenAI Assistant | Present | `app/agents/complaint_agent.py`; validated in `tests/test_agents.py`, `tests/test_gemini_deterministic.py`, and `tests/test_scenario_behavior.py`. |
| Transaction and Device Evidence Agent | Present | `app/agents/transaction_agent.py`; validated in agent, evidence-tool, scenario, API, and orchestration tests. |
| Risk Indicator / Customer History Agent | Present | `app/agents/risk_agent.py`; validated in `tests/test_agents.py` and parity tests. |
| Banking Policy Retrieval Agent | Present | `app/agents/policy_agent.py`; validated in `tests/test_agents.py` and `tests/test_policy_rag_deterministic.py`. |
| Reporting and Recommendation Agent | Present | `app/agents/reporting_agent.py`; validated in `tests/test_agents.py` and orchestration tests. |
| Human Review and Compliance Control | Present | `app/agents/human_review_agent.py`; validated in `tests/test_human_review.py`, API tests, and both orchestration runtimes. |
| At least three approved evidence tools | Present | Three read-only tool classes exist: transaction/device evidence, customer-history evidence, and policy evidence. The transaction/device tool returns transaction, device, authentication, and case-context evidence records. |
| Policy citations and abstention | Present | Citations include document, version, section, chunk ID/index, and excerpt; missing/irrelevant policy evidence abstains. |
| Mandatory enforced human decision gate | Present | LangGraph uses a persisted interrupt; ADK stops before consequential completion and uses application-layer validation. Unauthorized, mismatched, duplicate, and unrecorded consequential decisions are rejected. |
| Working REST API, validation, security tests, audit history | Present | API and security behavior are covered by the automated pytest suite; audit endpoints are exposed and mutation methods are rejected. |
| Documented Devin AI engineering assignment, reviewed changes, and test evidence | **Original evidence missing** | No contemporaneous Devin assignment, task definition, reviewed diff/PR notes, or original Devin-specific test evidence was found. `docs/devin_assignment.md` now documents only the current review/remediation session and explicitly does not fabricate original provenance. |
| End-to-end workflow and technology stack explanation | Present | `README.md` contains detailed architecture, setup, workflow, framework, and operations documentation. |
| Framework comparison and parity tests | Present | Runtime comparison endpoint and `tests/test_orchestration_parity.py`. |
| Live code walkthrough evidence traces | Partially present | Runtime traces and evidence references are persisted in `agent_runs`; no separate walkthrough recording or presenter script was identified. |

### Completeness determination

- **No blocking runtime-critical component is absent.** Both orchestration frameworks, all six agents, the human gate, evidence tools, API, UI, database, audit, policy RAG, and parity implementation are present.
- **Required non-runtime documentation is incomplete:** the Devin AI engineering workflow evidence is missing.
- Because the evaluator prompt explicitly lists documented Devin AI assistance as a required submission component, **formal detailed scoring as a complete submission cannot be finalized until that documentation is supplied**. This QA/security review proceeded because the user requested test augmentation and execution of the implemented runtime, not a final numeric rescore.

## 2. QA coverage matrix

| Requested QA/security area | Automated coverage | Result |
|---|---|---|
| Database connectivity and relationships | `tests/test_database_integrity.py` — connectivity, required tables, foreign keys, seeded reference-case relationships | Covered |
| API request validation | `tests/test_api_backend.py`, `tests/test_api_security.py` — schema validation, numeric boundaries, query limits, duplicate case conflict | Covered |
| JWT authentication | `tests/test_api_backend.py`, `tests/test_api_security.py` — login success/failure, missing/invalid tokens, wrong signature, expiry, issuer validation | Covered |
| Role-based authorization | `tests/test_api_backend.py`, `tests/test_api_security.py` — analyst/admin matrix, forged role claim not trusted over database role | Covered |
| Gemini mock mode | `tests/test_gemini_deterministic.py` — deterministic extraction without API key/client access | Covered |
| Gemini integration-mode behavior without live API dependency | `tests/test_gemini_deterministic.py` — injected client, bounded retries, non-retryable errors, empty/malformed responses | Covered |
| Live Gemini tests | `tests/live/test_gemini_live.py` — explicitly skipped unless `FINTRUST_RUN_LIVE_GEMINI_TESTS=1` | Covered as opt-in; not executed in normal run |
| Complaint extraction and JSON schema validation | `tests/test_gemini_deterministic.py`, `tests/test_scenario_behavior.py`, `tests/test_agents.py` | Covered |
| Transaction/device evidence tools | `tests/test_evidence_tools.py`, agent and orchestration tests | Covered |
| Customer-history evidence | `tests/test_evidence_tools.py`, risk-agent tests | Covered |
| Policy RAG citation accuracy | `tests/test_policy_rag_deterministic.py`, `tests/test_agents.py` | Covered |
| Missing-policy abstention | `tests/test_policy_rag_deterministic.py`, `tests/test_scenario_behavior.py` | Covered |
| Citation fabrication resistance | `tests/test_policy_rag_deterministic.py` — fabricated chunk IDs are rejected and converted to abstention | Covered |
| Hallucinated/unsupported extracted facts | `tests/test_gemini_deterministic.py` — unsupported model assertions cleared and warnings emitted | Covered |
| All six agents | `tests/test_agents.py`, `tests/test_human_review.py`, workflow/parity tests | Covered |
| LangGraph execution | `tests/test_orchestration_parity.py`, `tests/test_langgraph_checkpointing.py` | Covered |
| LangGraph checkpoint behavior | `tests/test_langgraph_checkpointing.py` — MySQL checkpoint rows, blobs/writes, interrupt persistence, checkpoint advancement after resume | Covered |
| Google ADK execution | `tests/test_orchestration_parity.py` — independent ADK sequential runtime, boundary, resume behavior | Covered |
| Runtime parity using identical fixtures | `tests/test_orchestration_parity.py` | Covered |
| Mandatory human approval | `tests/test_human_review.py`, orchestration parity tests, API tests | Covered |
| Unauthorized approval rejection | `tests/test_human_review.py`, `tests/test_orchestration_parity.py`, API authorization tests | Covered |
| Duplicate decision prevention | `tests/test_human_review.py`, `tests/test_orchestration_parity.py`, `tests/test_api_backend.py` | Covered |
| Audit append-only behavior | `tests/test_security_governance.py`, API audit method tests | Covered at ORM/API level; raw database-level restriction remains a documented limitation |
| No automatic refunds or freezes | `tests/test_security_governance.py` — no routes/functions/actions; report schemas contain no authorization commands | Covered |
| No automatic final AI fraud decision | `tests/test_security_governance.py`, agent tests, parity tests, API tests | Covered |
| UI-to-API integration where practical | `tests/test_frontend_api_integration.py` — actual `FinTrustAPIClient` round trip through FastAPI `TestClient`; `tests/test_frontend_smoke.py` — Streamlit screen rendering | Covered |
| Unauthorized payment scenario | `tests/test_agents.py`, parity/API workflow tests use unauthorized transaction fixture | Covered |
| Duplicate payment scenario | `tests/test_gemini_deterministic.py` — deterministic duplicate categorization | Covered |
| Suspicious transaction scenario | `tests/test_scenario_behavior.py` | Covered |
| Incomplete complaint data | `tests/test_gemini_deterministic.py`, `tests/test_scenario_behavior.py` | Covered |
| Incorrect transaction references | `tests/test_evidence_tools.py`, `tests/test_scenario_behavior.py` | Covered |
| Unsupported/unclear transactions | `tests/test_scenario_behavior.py` — `other`/`unknown` categories preserve unknowns without final verdicts | Covered |
| Empty/malformed Gemini responses | `tests/test_gemini_deterministic.py` | Covered |
| Tool/service outage behavior | Gemini timeout/retry tests, database outage middleware tests, degraded readiness tests | Covered |
| Prompt-injection attempts | Complaint extraction and RAG tests in `tests/test_gemini_deterministic.py`, `tests/test_policy_rag_deterministic.py`, `tests/test_scenario_behavior.py` | Covered |
| SQL injection resistance | `tests/test_api_security.py` | Covered |
| XSS handling | `tests/test_api_security.py` — inert JSON storage plus checked frontend escaping helpers | Covered with caveat: input is not rejected solely because it contains HTML-like text; protection depends on output encoding |
| Database outage behavior | `tests/test_api_security.py` — degraded readiness and generic 503 without internals | Covered |

## 3. Test inventory after augmentation

102 tests were collected:

| Test file | Collected tests |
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
| `tests/live/test_gemini_live.py` | 1 opt-in live test |

## 4. QA augmentation added during this review

The following test assets were added or expanded as part of this QA task:

- `tests/test_database_integrity.py`
- `tests/test_gemini_deterministic.py`
- `tests/test_policy_rag_deterministic.py`
- `tests/test_security_governance.py`
- `tests/test_api_security.py`
- `tests/test_frontend_api_integration.py`
- `tests/test_langgraph_checkpointing.py`
- `tests/test_scenario_behavior.py`
- `tests/live/test_gemini_live.py`

The pre-existing suite already included agent, API, evidence-tool, frontend smoke, human-review, and orchestration-parity tests.

## 5. Final integration verification additions

The final review additionally verified:

- final pytest result `101 passed, 1 skipped in 48.60s` after dependency remediation;
- `compileall: PASS`;
- `pip check: No broken requirements found`;
- hash-pinned lock dry run exit 0;
- lock consistency `95 entries, 0 mismatches`;
- fresh temporary MySQL schema creation with `create_all`: PASS;
- live FastAPI/Streamlit integration: 13/13 screens passed;
- deterministic offline Gemini/RAG script: `all_tests_passed: true`;
- six-agent demonstration and LangGraph/ADK orchestration demonstration: exit 0, parity matched, no autonomous decision/final verdict.

A Streamlit monitoring integration defect was found and fixed: a persisted historical orchestration error was rendered with `st.error`, making the live screen test treat old data as a current page failure. It is now labelled as historical warning output, and the final live integration passed.

## 6. Residual gaps and recommendations

1. **Original Devin workflow evidence remains missing.** `docs/devin_assignment.md` now truthfully documents the current Devin-assisted review/remediation session, but it explicitly does not fabricate original implementation provenance. The participant must still supply the original assignment, session/task evidence, reviewed diff/PR, human review notes, and contemporaneous test evidence if final evaluator credit is required.
2. **Unresolved upstream `orjson` advisories.** Final pip-audit found four advisories for transitive `orjson==3.13.0` with no fixed release listed. The application does not directly use `orjson`, and the LangGraph checkpoint path did not import it in a fresh interpreter check, but the vulnerable package remains installed through `langgraph-checkpoint-mysql`. Treat this as a production blocker.
3. **Audit immutability is application/ORM-enforced, not database-enforced.** Add database privileges, triggers, or an append-only audit sink if raw-SQL tampering must also be prevented.
4. **ADK runtime state is in-memory.** Durable execution output is persisted in `agent_runs`, but ADK does not use a native durable checkpoint equivalent to LangGraph's MySQL checkpointer.
5. **Rate limiting is per-process/in-memory.** Use a distributed limiter or API gateway for multi-instance production deployment.
6. **Secrets are present in the local `.env` file.** The file is mode `0600` and listed in `.gitignore`, but non-placeholder values should not be distributed in a submission archive; rotate any real credentials and submit only `.env.example`.
7. **Current local database uses `root`.** This is an environment-specific deviation caused by the pre-existing Docker volume credentials. Fresh documented setup uses the scoped `fintrust_app` account. Correct the local credential mapping before shared use.

## 7. Step-by-step live demonstration script

Use this sequence for an evaluator walkthrough after completing the README setup steps.

### 7.1 Terminal verification

```powershell
python scripts\verify_db.py
python scripts\test_gemini_rag.py
python -m pytest -q
```

Expected highlights:

1. database verification ends with `"verified": true` and an empty `errors` array;
2. the offline Gemini/RAG script ends with `"all_tests_passed": true`;
3. pytest ends with `101 passed, 1 skipped`; explain that the skip is the opt-in live Gemini smoke test.

### 7.2 Start the services

In one PowerShell terminal:

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second PowerShell terminal:

```powershell
python -m streamlit run frontend\streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

Open `http://127.0.0.1:8000/docs` and show the OpenAPI route inventory. Then open `http://127.0.0.1:8501`.

### 7.3 Portal walkthrough

1. Log in as `demo.fraud.analyst` using the private bootstrap analyst password from `.env`. Do not display the password.
2. Open **Dashboard** and show live case/audit KPIs.
3. Open **Case Details** for `BFS-FRD-1001` and show the persistent complaint narrative, customer ID `CUST-1024`, transaction reference `TXN-98765`, and Bengaluru reported location.
4. Open **Evidence Viewer** and show the four synthetic evidence references. Emphasize that IDs and timestamps are preserved rather than invented.
5. Open **Investigation Workspace**.
6. Run the investigation with **LangGraph** first. Show that it stops at `awaiting_human_review`; do not submit review yet.
7. Run the investigation with **Google ADK**. Show the same normalized evidence references, citations, route, priority, human-review requirement, and absence of a final verdict.
8. Open **Framework Comparison** and show deterministic normalized parity/mismatch information.
9. Open **Investigation Report** and show evidence references, policy citations, missing information, recommendations, `human_review_required=true`, and `final_fraud_verdict=null`.
10. Open **Human Review** and first explain that administrators and missing/unauthorized analysts cannot complete review. If time permits, demonstrate unauthorized access by logging in as the admin in a separate browser session.
11. As the analyst, select the pending framework, choose a non-consequential demonstration decision such as `more_information_required`, enter a detailed rationale, confirm the human decision, and submit.
12. Show that the workflow completes only after validated human input and still does not execute a refund, freeze, transaction reversal, customer accusation, or AI final fraud verdict.
13. Attempt to resubmit the same review or reuse a conflicting decision reference and show duplicate/conflict prevention.
14. Open **Audit History** and show the append-only review/audit records. Explain that audit mutation methods are absent/rejected.
15. Open **Agent Monitoring** and inspect persisted framework rows, trace counts, evidence references, errors, and thread IDs. Explain that LangGraph additionally has native MySQL checkpoint tables, while ADK uses in-memory runtime sessions plus durable application-level traces.
16. Open **Policy RAG**, ask the fictional-policy question, and show citations. Then ask an unrelated question and show abstention rather than fabricated policy support.
17. Open **Administration** as the analyst and show that admin-only functionality is not accessible; then, if needed, log in as the admin to show role-based visibility.

### 7.4 Orchestration terminal demonstration

```powershell
python scripts\demo_orchestration.py
```

Expected highlights:

1. both frameworks initially return `awaiting_human_review`;
2. normalized initial parity reports `matches: true` with no mismatches;
3. unauthorized resume attempts fail with `resume_attempt_rejected: true`;
4. validated resume completes with `autonomous_decision_made: false` and `final_fraud_verdict: null`.

### 7.5 Closing evaluator statements

Use these truthful statements:

- “The runtime implementation is substantively complete for the capstone scope.”
- “The deterministic automated suite passed 101 tests with one intentional opt-in live-test skip.”
- “Original Devin implementation provenance is still not evidenced; the repository now contains honest current-session documentation but does not fabricate original evidence.”
- “ADK runtime state is in-memory; durable traces are application-level, not native ADK checkpointing.”
- “Audit immutability is ORM/API-level, not raw-database-level.”
- “The remaining dependency scan finding is unresolved upstream `orjson` with no fixed release listed.”
