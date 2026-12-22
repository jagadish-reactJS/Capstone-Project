#### GEN-AI Case Study – Executive Summary Report

The submission is a substantially complete and technically strong implementation of the FinTrust Bank fraud-investigation case study. The current folder contains a working Streamlit presentation layer, FastAPI service, MySQL persistence layer, constrained Gemini complaint extraction, policy embeddings and retrieval with citations/abstention, three approved read-only evidence-tool classes, six specialized agents, independent LangGraph and Google ADK orchestration implementations, deterministic cross-runtime parity tests, a technically enforced human-review boundary, append-only audit controls at the ORM/API level, extensive pytest coverage, and detailed setup/workflow/security documentation.

The implementation was re-verified during this evaluation rather than accepted solely from documentation. The deterministic automated suite passed with `101 passed, 1 skipped in 56.36s`; the skipped test is an intentionally opt-in live Gemini smoke test. Compilation, database verification, offline Gemini/RAG verification, dependency consistency, service availability, and a deterministic LangGraph/ADK orchestration demonstration also passed. No evaluator-defined critical failure was found: both frameworks are implemented, the human gate is enforced, no automatic refund/freeze/final-verdict path was identified, and at least three approved evidence tools are present.

The main scoring limitation is evidence provenance for the original Devin AI engineering workflow. `docs/devin_assignment.md` is transparent and documents the current Devin-assisted review/remediation session, but it explicitly states that no original Devin assignment, task link, reviewed diff/PR, human review notes, or contemporaneous Devin-specific test evidence was present. This is treated as a weak/incomplete area rather than fabricated or assumed. Additional production-readiness limitations remain: unresolved upstream `orjson` advisories, a local `.env` containing non-placeholder secrets, ADK in-memory session state, audit immutability enforced only at ORM/API level, per-process rate limiting, and a local development-database credential deviation.

#### Details of Submission

- Participant: Participant A Jagadish Naidu
- Case Study: AI-Powered Banking Fraud Investigation and Dispute Resolution
- Date: 2026-12-21
- Overall Score: 86/100
- Grade: Good
- Status: Pass

**Mandatory completeness determination:** Yes for detailed evaluation. No major runtime-critical component is absent. Both required orchestration frameworks, all six agents, the common interface, evidence tools, policy RAG, API, UI, audit capability, parity tests, and human-governance controls are present and executable. Devin workflow material is present only as post-hoc/current-session documentation and remains weak because original implementation provenance is missing; this is reflected in the Devin score rather than treated as evidence of original compliant use.

**Completeness evidence:**

| Required component | Evaluation result | Observable evidence |
|---|---|---|
| Business understanding and objectives | Present | `README.md`, `docs/workflow.md`, synthetic reference case, human-governance objectives |
| Streamlit/web presentation layer | Present | `frontend/streamlit_app.py`, `frontend/screens/`, `frontend/api_client.py` |
| FastAPI microservice layer | Present | `app/main.py`, routers in `app/api/` for auth, cases, investigation, review, audit, users, dashboard, monitoring |
| GenAI knowledge layer | Present | `app/services/gemini_service.py`, `embedding_service.py`, `rag_service.py`, typed Pydantic schemas |
| LangGraph orchestration | Present | `app/orchestration/langgraph_flow.py`; explicit `StateGraph`, MySQL checkpoints, `interrupt`, `Command(resume=...)` |
| Google ADK orchestration | Present | `app/orchestration/adk_flow.py` and `app/orchestration/adk/`; custom ADK `Workflow` and specialized step agents |
| Both implementations behind one interface | Present | `app/orchestration/base.py` and `parity.py` define shared input/output, dispatch, resume, and comparison contracts |
| Same synthetic case in both runtimes | Present and executed | `BFS-FRD-1001`; deterministic parity matched with zero mismatches |
| Six expected agents/components | Present | Complaint intake, transaction/device evidence, risk/customer history, policy retrieval, reporting/recommendation, human review/compliance control |
| At least three approved evidence tools | Present | Transaction/device evidence, customer-history, and policy-evidence read-only tool classes |
| Policy citations and abstention | Present | Citation schema includes document, version, section, chunk identity; retrieval/generation tests validate abstention and fabricated-citation rejection |
| Mandatory enforced human decision gate | Present | LangGraph persisted interrupt plus ADK boundary; application-layer validation requires active authorized analyst and durable decision recording |
| REST API, validation/security tests, audit history | Present | FastAPI endpoints and 102 collected pytest tests, including validation, security, governance, parity, checkpoint, and integration tests |
| Devin AI engineering assignment and evidence | Weak/partial | `docs/devin_assignment.md` is honest and detailed for the current session, but original assignment, diff/PR, and contemporaneous reviewed-change evidence are absent |
| End-to-end workflow and stack explanation | Present | `README.md`, `docs/workflow.md`, `docs/framework_comparison.md` |
| Framework comparison and parity tests | Present | `docs/framework_comparison.md`, `tests/test_orchestration_parity.py` |
| Live walkthrough evidence traces | Mostly present | Durable traces are stored in `agent_runs`; a demo script exists, but no separate recorded walkthrough artifact is included |

**Critical-failure check:** none triggered.

| Critical failure condition | Result |
|---|---|
| Only one of LangGraph/Google ADK implemented | Not triggered; both are implemented and executed |
| Human decision gate absent or bypassable | Not triggered in tested paths; unauthorized, mismatched, duplicate, and unrecorded consequential decisions are rejected |
| Automatic refund, freeze, or final AI fraud decision | Not triggered; no such route/action was identified and tests verify absence |
| Fewer than three functioning approved evidence tools | Not triggered; three read-only tool classes are implemented and tested |

**Execution evidence verified during this evaluation:**

| Command/check | Observed result |
|---|---|
| `.venv/bin/python -m pytest -q --tb=short` | `101 passed, 1 skipped in 56.36s`; skipped test is the opt-in live Gemini smoke test |
| `.venv/bin/python -m compileall -q app frontend tests scripts` | `compileall: PASS` |
| `.venv/bin/python scripts/verify_db.py` | `verified: true`, `errors: []`; all twelve application tables present; reference-case relationships verified |
| `.venv/bin/python scripts/test_gemini_rag.py` | `all_tests_passed: true`; extraction, prompt-injection defenses, unsupported-fact clearing, retries, citations, abstention, and fabricated-citation rejection passed |
| `.venv/bin/python scripts/demo_orchestration.py` | Both frameworks initially `awaiting_human_review`; parity `true` with zero mismatches; unauthorized resume failed; validated human resume completed with `autonomous=false` and `final=null` |
| `.venv/bin/python -m pip check` | `No broken requirements found` |
| Service availability check | FastAPI health endpoint HTTP 200; Streamlit endpoint HTTP 200 |
| `.env` file-permission check | Mode `0600`; `.env` is listed in `.gitignore`; non-placeholder secret values are present locally and must not be distributed |

#### Evaluation Summary Table

| Submission Complete (Yes/No) | Business Understanding | Architecture Quality | Agent Design Quality | Workflow & Orchestration | GenAI & Policy RAG | Explainability, Audit & Human Governance | API, Security & Testing | Devin Workflow | Implementation Readiness | Score (out of 100) | Key Remarks |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Yes | 9/10 | 14/15 | 14/15 | 13/15 | 8/10 | 14/15 | 8/10 | 2/5 | 4/5 | 86/100 | Strong end-to-end implementation with enforced human governance and unusually strong test evidence; original Devin provenance, unresolved `orjson` advisories, ADK durability, database-level audit hardening, and secret-handling hygiene prevent an Excellent rating. |

**Detailed scoring rationale:**

| Dimension | Award | Evidence supporting the award | Deductions and risks |
|---|---:|---|---|
| Business Understanding & Alignment | 9/10 | The solution clearly targets fragmented fraud evidence, slow manual review, inconsistent policy application, and auditability. It implements the reference case `BFS-FRD-1001 / CUST-1024 / TXN-98765`, preserves the Bengaluru/Mumbai contradiction, unrecognized-device state, and unconfirmed authentication state without converting them into an automatic verdict. Documentation consistently emphasizes acceleration, consistency, framework comparison, and human governance. | Minor deduction because business outcomes are not quantified with operational metrics such as analyst time saved, queue throughput, false-positive reduction, or control ownership in a realistic bank operating model. |
| Architecture & Layered Design | 14/15 | Clear separation exists across Streamlit presentation, FastAPI validation/security, service layer, GenAI/RAG services, orchestration, agents, evidence tools, SQLAlchemy models, and audit persistence. `app/orchestration/base.py` provides a common contract, while LangGraph and ADK are independent implementations rather than wrappers around each other. Devin is outside the runtime decision path. The schema and relationships are coherent and documented. | Minor deduction because the deployment remains a local/monolithic capstone service rather than a production-decomposed microservice architecture, and some durability concerns are implementation-specific rather than fully architecturally resolved. |
| Agent Design & Responsibilities | 14/15 | All six expected agents are present with typed inputs/outputs. Complaint intake captures allegation category, supported facts, contradictions, missing information, and warnings. Evidence agents preserve IDs/references. Risk output explicitly avoids final verdicts. Policy output supports citations/abstention. Reporting produces normalized priority, route, evidence references, and `human_review_required=true`. Human review validates analyst identity, rationale, report linkage, provenance, duplicates, and consequential-decision recording. | Minor deduction because much agent behavior is deterministic orchestration code rather than richer agentic reasoning/tool selection. This is acceptable for governance and reproducibility but less sophisticated as an agent design. MCP/FastMCP is optional and absent, so no credit or penalty is applied for it. |
| Orchestration & Workflow Quality | 13/15 | The eight-step workflow is implemented and documented. LangGraph uses explicit state, conditional routing, durable MySQL checkpoints, a persisted human-review interrupt, and validated `Command(resume=...)`. ADK uses an independent coordinator and specialized step agents with an application-level gate. Deterministic parity on identical fixtures passed with zero mismatches. Error paths, missing evidence, missing policy, and tool/service failure behavior are represented in tests. | Deduction for ADK using `InMemorySessionService`; durable `agent_runs` records are useful application traces but are not equivalent to native durable ADK checkpoint/session recovery. Error handling is strong for a capstone but not a production-grade outage/retry/dead-letter operational design. |
| GenAI, Prompting & Policy RAG Quality | 8/10 | Extraction is constrained by typed schemas; unsupported or hallucinated facts are cleared/flagged. Mock mode is deterministic. Injected-client tests verify bounded retries and malformed/empty response handling. Policy retrieval uses embeddings and cosine similarity over database-backed chunks. Citations include document, version, section, chunk ID/index, and excerpts. Missing-policy and unrelated-query abstention work. Fabricated citations are rejected/converted to abstention. Prompt-injection text generates warnings and does not create facts. | Deductions because the normal suite did not execute the live Gemini API, the demonstration embedding store is a small JSON-array/MySQL design rather than a production vector index, and prompt-injection mitigation is warning/grounding based rather than a comprehensive adversarial defense. |
| Explainability, Auditability & Human Governance | 14/15 | This is the strongest area. Recommendations carry evidence IDs and policy citations. The human gate is technically enforced in both runtimes. Analyst username, role, rationale, report linkage, decision reference, timestamp, and audit event are validated/recorded. Unauthorized resume attempts failed in demonstration. Conflicting duplicate decision references are rejected. No automatic refund, freeze, autonomous approval, or final AI fraud verdict was identified. Contradictions and missing evidence are surfaced rather than hidden. | Deduction because audit immutability is enforced at SQLAlchemy ORM/API level only. Direct database users could still mutate rows unless database privileges, triggers, or an external append-only sink are added. |
| API, Security & Testing | 8/10 | FastAPI endpoints work and enforce Pydantic validation, JWT authentication, issuer/expiry/signature checks, and database-authoritative role authorization. Tests cover SQL injection, XSS handling, outage behavior, authorization, validation boundaries, governance, checkpointing, parity, scenario behavior, UI-to-API integration, and deterministic Gemini/RAG behavior. Final suite result was independently re-executed: 101 passed, 1 intentionally skipped. | Deductions for the local `.env` containing non-placeholder secret values, unresolved `orjson==3.13.0` advisories with no fixed release, per-process rate limiting, and local use of the MySQL `root` account caused by the pre-existing development volume. These are security/readiness findings even though `.env` is mode `0600` and gitignored. |
| Devin AI Engineering Workflow | 2/5 | `docs/devin_assignment.md` is unusually transparent: it distinguishes current Devin-assisted review/remediation work from missing original provenance, lists current-session activities and generated evidence, and avoids fabricating history. This provides some evidence that Devin can be used in a controlled engineering/review workflow. | Major deduction because the original Devin assignment/task prompt, session identifier, implementation plan, actual reviewed diff/PR, human review notes, and contemporaneous test evidence are absent. The current documentation cannot retroactively prove original compliant use. |
| Technology Stack & Implementation Readiness | 4/5 | The stack is appropriate and meaningfully used: Python 3.12, FastAPI, Streamlit, MySQL 8, SQLAlchemy 2, Pydantic 2, Gemini SDK, LangGraph, Google ADK, PyJWT, pytest, and hash-pinned dependencies. Setup and Windows PowerShell instructions are detailed. Fresh schema creation, database verification, services, tests, demos, and offline RAG checks were executed successfully. | Deduction because production readiness is limited by unresolved transitive vulnerabilities, ADK memory state, non-distributed rate limiting, missing migration/TLS/secrets-manager/IAM controls, and environment-specific database credential deviation. |

**Evidence-based dimension notes:**

- `tests/test_orchestration_parity.py` contains 15 tests and validates independent runtime values, human resume boundaries, unauthorized resume rejection, duplicate completion rejection, case-mismatch rejection, and deterministic parity.
- `tests/test_langgraph_checkpointing.py` verifies MySQL checkpoint rows/blobs/writes, persistence of the interrupt, and checkpoint advancement after validated human resume.
- `tests/test_security_governance.py` verifies ORM-level audit update/delete blocking, absence of refund/freeze routes/actions, no autonomous approval method, no automatic final fraud verdict, and no autonomous action fields in decision-support schemas.
- `tests/test_api_security.py` covers JWT negative cases, database-authoritative roles, SQL-injection-like input, XSS-like input, database outage disclosure, and rate limiting.
- `tests/test_gemini_deterministic.py` and `tests/test_policy_rag_deterministic.py` substantiate constrained extraction, unsupported-fact defense, retry/error behavior, citation correctness, fabricated-citation defense, missing-policy abstention, and prompt-injection handling.
- `scripts/demo_orchestration.py` was executed in deterministic mock mode. Both frameworks returned `awaiting_human_review`; unauthorized resume returned failed status in both frameworks; validated human resume completed in both frameworks with no autonomous decision and no final fraud verdict.

#### Final Recommendations for Participant

- **Strengths to Highlight**
  - Strong end-to-end implementation across UI, API, database, GenAI/RAG, agents, orchestration, testing, and documentation.
  - Both LangGraph and Google ADK are independently implemented behind a common normalized contract and were executed against the same synthetic case.
  - Human governance is not merely described; it is enforced through schema validation, analyst authorization, durable decision recording, orchestration boundaries, tests, and demonstration evidence.
  - Explainability is strong: normalized reports preserve evidence references, database IDs, policy citations, missing information, validation warnings, contradictions, review priority, and recommended route.
  - The deterministic test strategy is appropriate for automated evaluation, while live Gemini testing is correctly separated as opt-in.
  - Security testing is broader than typical capstone work and covers authentication, authorization, injection, XSS handling, outage behavior, audit mutation controls, and autonomous-action prevention.
  - Documentation is detailed, operational, and unusually honest about limitations rather than overstating compliance.

- **Areas for Improvement**
  - Supply original Devin AI evidence if available: assignment prompt, session/task link, implementation plan, reviewed diff or pull request, human review notes, contemporaneous test output, and identification of AI-generated versus human-written changes. Do not fabricate it if unavailable.
  - Remove real secrets from any submission archive. Submit only `.env.example`, rotate exposed credentials, and use a secrets manager or secure local secret injection for real deployments.
  - Resolve the transitive `orjson==3.13.0` advisories by upgrading when a fixed release exists, replacing the dependency chain, or obtaining a documented upstream remediation. Treat this as a production blocker.
  - Add database-level audit immutability through least-privilege database roles, triggers, or an external append-only audit sink; ORM-level blocking alone is not sufficient against direct database access.
  - Replace or supplement ADK `InMemorySessionService` with a durable session/checkpointing approach if ADK runtime recovery is required. Clearly distinguish application trace persistence from native framework checkpointing.
  - Move from per-process rate limiting to a distributed limiter, API gateway, or reverse-proxy control before multi-instance deployment.
  - Correct the local database credential deviation so the application uses the scoped `fintrust_app` account rather than `root`; rebuild or migrate the local Docker volume deliberately rather than hiding the mismatch.
  - For production-like GenAI retrieval, use a vector database or database-native vector type, embedding-version governance, retrieval-quality measurements, and adversarial prompt-injection test sets.
  - Add production deployment controls if the project is extended beyond capstone scope: migrations, TLS configuration, centralized identity/MFA, token revocation, signed analyst actions, distributed locking, structured audit shipping, and operational runbooks.
  - Add quantitative business evidence such as analyst preparation-time reduction, evidence completeness, citation precision/recall, queue throughput, and parity/test trend reporting.

- **Learning Outcomes Demonstrated**
  - Designing a layered, secure, human-governed GenAI/agentic application rather than a simple chatbot.
  - Implementing constrained LLM extraction with typed schemas, deterministic mocks, unsupported-fact defenses, and error/retry handling.
  - Implementing policy RAG with document/version/section/chunk citations and safe abstention.
  - Comparing two agentic orchestration frameworks using shared fixtures and a carefully defined normalized parity boundary.
  - Using durable workflow state and framework-native interrupts in LangGraph.
  - Enforcing human-in-the-loop decision making through both application controls and workflow boundaries.
  - Building automated security, governance, integration, database, orchestration, and scenario tests with executable evidence.
  - Documenting architecture, operations, framework trade-offs, security limitations, and provenance gaps honestly.

- **Final Verdict on Solution Quality**
  - The solution is **Good** and earns **86/100** with **Pass** status.
  - It is a strong capstone implementation and is suitable for a live local walkthrough. The most important technical qualities are the enforced human gate, dual-framework parity, evidence-backed reporting, citations/abstention, and broad deterministic test coverage.
  - It is **not** production-ready without remediation of the dependency, secrets, audit-durability, ADK-state, rate-limiting, and database-credential limitations.
  - It should not receive an Excellent rating until original Devin AI workflow provenance is supplied and the material security/durability limitations are addressed. No critical failure was found, and no automatic refund, account freeze, or final AI fraud verdict path was identified in the evaluated implementation.
