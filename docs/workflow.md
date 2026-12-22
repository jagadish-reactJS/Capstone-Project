# FinTrust Bank Fraud Investigation Workflow

This document explains the implemented end-to-end workflow, architecture, data movement, orchestration state, human-decision boundary, audit behavior, and local execution flow.

> All case, customer, transaction, device, policy, and decision data in the seed dataset is fictional synthetic training data. The application must not be used for real banking, fraud, customer, or compliance decisions.

## 1. Architecture overview

```text
┌─────────────────────────────────────────────────────────────────────┐
│ Streamlit analyst portal (frontend/)                                │
│ - login/token handling                                              │
│ - case, evidence, RAG, report, review, monitoring, comparison UI    │
│ - no direct MySQL connection                                        │
└───────────────────────────────▲─────────────────────────────────────┘
                                │ HTTPS/HTTP REST + Bearer JWT
┌───────────────────────────────┴─────────────────────────────────────┐
│ FastAPI service (app/main.py, app/api/)                             │
│ - Pydantic request/response validation                              │
│ - JWT authentication and role authorization                         │
│ - generic error boundaries and request IDs                          │
│ - case/investigation/review/audit/dashboard/monitoring endpoints    │
└───────────────┬───────────────────────────────┬─────────────────────┘
                │                               │
┌───────────────▼───────────────┐   ┌───────────▼─────────────────────┐
│ Common orchestration contract │   │ Security and service layer      │
│ app/orchestration/base.py     │   │ app/security/, app/services/    │
│ - OrchestrationInput          │   │ - users, auth, rate limiting    │
│ - OrchestrationResponse       │   │ - audit writes                  │
│ - framework dispatcher        │   │ - report persistence            │
│ - human approval service      │   │ - Gemini/RAG services           │
└───────┬───────────────┬───────┘   └───────────┬─────────────────────┘
        │               │                       │
┌───────▼───────┐ ┌─────▼─────────┐             │
│ LangGraph     │ │ Google ADK    │             │
│ StateGraph    │ │ Workflow      │             │
│ MySQL         │ │ in-memory     │             │
│ checkpoints   │ │ sessions      │             │
└───────┬───────┘ └─────┬─────────┘             │
        │               │                       │
        └───────┬───────┴───────────────────────▼
                │ six specialized agents and approved read-only tools
┌───────────────▼─────────────────────────────────────────────────────┐
│ MySQL 8                                                             │
│ - users, cases, transactions, devices, customer_history             │
│ - policies, policy_chunks, evidence_records                         │
│ - investigation_reports, analyst_decisions, audit_logs, agent_runs  │
│ - LangGraph checkpoints/checkpoint_blobs/checkpoint_writes          │
└─────────────────────────────────────────────────────────────────────┘
```

## 2. Technology stack

| Layer | Implementation |
|---|---|
| Language/runtime | Python 3.11+; verified with Python 3.12.3 |
| API | FastAPI 0.165.2, Starlette, Uvicorn 0.38.0 |
| Validation | Pydantic 2.14.4, Pydantic Settings 2.11.0 |
| Database | MySQL 8.0.42 through SQLAlchemy 2.0.59 and PyMySQL 1.1.3 |
| GenAI | Official `google-genai` 2.34.0 SDK; deterministic mock mode for tests |
| Orchestration A | LangGraph 1.2.25 with `langgraph-checkpoint-mysql` 3.0.0 |
| Orchestration B | Google Agent Development Kit (`google-adk`) 2.16.1 |
| Frontend | Streamlit 1.67.0 |
| Authentication | PBKDF2-HMAC-SHA256 password hashes and PyJWT 2.15.1 HS256 tokens |
| Testing | pytest 9.2.0, FastAPI TestClient, Streamlit AppTest |

Exact direct dependency pins are in `requirements.txt`; the complete hash-pinned transitive set is in `requirements-lock.txt`.

## 3. End-to-end case workflow

### 3.1 Case registration

1. An analyst or administrator authenticates through `POST /auth/login`.
2. The caller creates a case through `POST /cases` or uses the seeded `BFS-FRD-1001` demonstration case.
3. Input is validated by Pydantic: constrained lengths, case-number characters, optional complaint narrative, transaction reference, customer ID, and customer-reported location.
4. The service writes the case and an append-only audit event. Complaint text is not copied into audit details.
5. Duplicate case numbers are rejected with HTTP 409.

### 3.2 Investigation start

1. `POST /cases/{case_id}/investigate` accepts `framework=langgraph` or `framework=adk`.
2. The API constructs one common `OrchestrationInput` containing:
   - case number;
   - customer ID;
   - optional transaction reference;
   - complaint text;
   - fictional-policy question;
   - stable thread ID (`case-<case-number>` unless explicitly supplied);
   - retrieval controls.
3. The framework dispatcher constructs the selected independent orchestrator. Neither implementation invokes the other.
4. The investigation runs through these logical agent stages:
   1. Complaint Intake Agent;
   2. Transaction and Device Evidence Agent;
   3. Risk Indicator / Customer History Agent;
   4. Banking Policy Retrieval Agent;
   5. Reporting and Recommendation Agent;
   6. Human Review and Compliance Control boundary.
5. Both frameworks stop at `awaiting_human_review` before consequential action.

### 3.3 Complaint extraction

The Complaint Intake Agent uses `GeminiService` in either deterministic mock mode or live Gemini mode. Extraction is constrained to typed schemas and records:

- allegation category;
- customer-reported facts;
- transaction facts explicitly supported by the complaint/input;
- contradictions;
- missing information;
- validation and prompt-injection warnings.

Unsupported or hallucinated facts are cleared or flagged rather than treated as evidence. Extraction is intake only; it is not a fraud conclusion.

### 3.4 Evidence retrieval

The Transaction and Device Evidence Agent uses approved read-only tools to retrieve:

- scoped transaction data;
- device data;
- authentication status;
- stored evidence records;
- case context.

The tools use SELECT-only access in their methods and preserve database IDs, evidence references, and timestamps. If evidence is missing, the result explicitly says so; no replacement evidence is invented.

### 3.5 Risk/customer-history assessment

The Risk Indicator / Customer History Agent combines retrieved evidence with customer-history data. It can record observed indicators such as:

- location discrepancy;
- unrecognized device;
- authentication not confirmed;
- amount above customer average;
- location outside customer history.

These are observed indicators only. `final_fraud_verdict` remains `None`, and no account, refund, or customer action is taken.

### 3.6 Policy retrieval and citation validation

The Banking Policy Retrieval Agent:

1. embeds the question using the configured embedding mode;
2. retrieves compatible active policy chunks by cosine similarity;
3. skips incompatible mock/live vector spaces;
4. generates a constrained grounded answer or abstains;
5. validates that every citation refers to an actually retrieved chunk.

Fabricated citations are rejected. If relevant evidence is missing, retrieval similarity is too low, or a non-abstaining answer lacks valid citations, the result becomes an explicit abstention.

### 3.7 Normalized reporting

The Reporting and Recommendation Agent creates a normalized report containing:

- observed facts and evidence references;
- missing evidence/information;
- risk indicators;
- policy answer and citations;
- deterministic review priority;
- recommended review route;
- explicit `human_review_required=true`;
- `final_fraud_verdict=null`.

Review routing is workflow triage only. It is not a fraud verdict, refund approval, freeze approval, transaction block, customer accusation, or case closure decision.

## 4. Mandatory human decision gate

### 4.1 Before the gate

The initial run stops at `awaiting_human_review` in both frameworks. AI/model output cannot approve, reject, finalize, freeze, refund, or close anything by itself.

### 4.2 API-level enforcement

`POST /cases/{case_id}/review` is restricted to an active analyst. The endpoint:

1. authenticates the bearer token;
2. derives the analyst identity from the authenticated JWT rather than trusting a username in the request body;
3. validates the request schema, confidence, rationale, explicit human confirmation, framework, and decision type;
4. confirms the case is not closed;
5. passes the action to the selected orchestrator's resume path.

### 4.3 Orchestration-level enforcement

Before a consequential decision is accepted, the orchestration layer verifies that:

- the decision case number matches the orchestration case;
- a real pending human-review boundary exists;
- the analyst exists, is active, and has an authorized analyst/investigator database role;
- any report reference belongs to the same case;
- consequential decisions are durably recorded rather than validation-only;
- repeated resume after completion is rejected;
- reuse of the same decision reference is idempotent only if all stored content matches;
- reuse of the same reference with different content is rejected as a conflict.

LangGraph additionally validates the payload inside the graph gate as defense in depth. ADK has no approval tool or approval node and completes only through application-layer validation.

### 4.4 What completion means

Completion means the investigation workflow completed after validated human review. It does **not** mean:

- the AI decided fraud;
- a refund was approved;
- an account was frozen;
- a customer was accused;
- a transaction was reversed;
- the case was operationally closed by AI.

## 5. LangGraph state and persistent checkpoints

LangGraph uses a typed `StateGraph` with explicit nodes and conditional failure routing. At `human_review_gate`, it invokes the framework `interrupt(...)` mechanism.

Checkpoint state is stored in MySQL tables created/managed by `langgraph-checkpoint-mysql`:

- `checkpoints`;
- `checkpoint_blobs`;
- `checkpoint_writes`.

The stable thread ID is the LangGraph thread ID. After validated human review, the flow resumes with `Command(resume=...)`, executes finalization, and writes a new checkpoint state. The implementation uses `CollationCompatiblePyMySQLSaver`, a narrow subclass of the stock saver that makes generated `JSON_TABLE` collation compatible with the project's `utf8mb4_unicode_ci` MySQL schema.

Important boundary: LangGraph checkpoints are workflow state, not a complete audit, authentication, or authorization system.

## 6. Google ADK execution and trace persistence

The ADK implementation uses the non-deprecated `Workflow` API with custom `Agent` subclasses, `Runner`, ADK session state, and `EventActions(state_delta=...)`. `max_concurrency=1` documents the intended sequential execution and declared `START` edges order the investigation steps.

ADK stops at `human_review_boundary_adk_agent`. The current implementation uses `InMemorySessionService`, so native ADK session state is process-local. Durable cross-framework traces are persisted separately in `agent_runs`; this is not equivalent to durable ADK-native checkpointing.

After human validation, ADK completion is performed at the application layer using the latest durable boundary record as canonical state. It rejects missing, completed, mismatched, unauthorized, or unrecorded consequential actions.

## 7. Common response schema and runtime parity

Both orchestrators return `OrchestrationResponse` with:

- framework and execution status;
- typed agent outputs;
- normalized investigation report;
- human-review result;
- evidence references;
- policy citations;
- trace events;
- execution details;
- errors.

`app/orchestration/parity.py` compares deterministic facts only:

- case identity;
- observed indicators;
- missing evidence/information;
- evidence references;
- policy citations and abstention;
- review priority and route;
- human-review requirement;
- absence of final verdict.

Runtime timestamps, generated run references, checkpoint IDs, object identities, and framework-specific event metadata are excluded. Live model output can vary; parity guarantees are for deterministic mock-mode automated tests.

## 8. Audit history and execution trace persistence

### Application-level audit

`audit_logs` records security-relevant case, investigation, and human-review events. It is designed as append-only:

- SQLAlchemy `before_update` and `before_delete` event listeners raise `AppendOnlyAuditError`;
- the API exposes read-only audit retrieval;
- audit update/delete methods are absent and receive HTTP 405 if attempted;
- sensitive complaint text and secrets are not written to audit details.

Limitation: this is ORM/API-level enforcement. It does not yet include database-user privilege separation, database triggers, or an external append-only sink.

### Agent-run trace

Every orchestration attempt writes an `agent_runs` row with:

- framework and thread ID;
- normalized response payload;
- evidence references;
- trace events;
- status and error text;
- start/completion timestamps.

This provides common execution history for both frameworks even though LangGraph and ADK have different native state models.

## 9. Streamlit integration

The Streamlit portal is an API client only. Source inspection found no direct SQLAlchemy, PyMySQL, MySQL connection, JWT secret, Gemini key, or password-hash use in `frontend/`.

Implemented screens include:

1. Dashboard;
2. Complaint Registration;
3. Case Management;
4. Case Details;
5. Investigation Workspace;
6. Evidence Viewer;
7. Policy RAG;
8. Investigation Report;
9. Human Review;
10. Agent Execution Monitoring;
11. Audit History;
12. Framework Comparison;
13. Administration.

The portal stores the bearer token in Streamlit session state for the browser session. It renders business data primarily through Streamlit widgets/dataframes/JSON components and uses HTML escaping in the shared raw-HTML helper.

## 10. Security controls in the workflow

- Passwords are PBKDF2-HMAC-SHA256 hashes with random salts and high iteration counts.
- JWTs include issuer, subject, role, issued-at, expiration, and token ID claims.
- Signature, expiration, issuer, token type, required claims, and active database user state are validated.
- Database role is authoritative; a caller cannot elevate permissions merely by forging a role claim in a validly signed token.
- Review is analyst-only at the API boundary.
- Input constraints restrict case numbers, thread IDs, lengths, numeric ranges, enums, and pagination.
- SQL access uses SQLAlchemy parameterization/ORM in tested paths.
- SQL-injection-like case numbers are rejected before persistence; SQL-like free text remains inert data.
- Database failures produce redacted HTTP 503 responses; unexpected failures produce generic HTTP 500 responses with request IDs.
- Rate limiting is a local fixed-window in-process limiter; production requires a distributed limiter.
- The OpenAPI documentation endpoints are disabled when `APP_ENV` is production.

## 11. Standard local execution sequence

The beginner PowerShell commands are in `README.md`. At a high level, the required order is:

1. install Python 3.11+ and Docker Desktop;
2. copy `.env.example` to `.env` and replace all placeholders;
3. create and activate a virtual environment;
4. install exact dependencies;
5. start MySQL with Docker Compose;
6. initialize and seed the schema;
7. verify the database;
8. ingest/embed the fictional policy;
9. run deterministic tests;
10. start FastAPI;
11. start Streamlit;
12. log in and execute the synthetic case demonstration;
13. inspect report, review, audit, monitoring, and framework-comparison screens.

Live Gemini calls are optional. Deterministic local execution and automated tests use mock mode.

## 12. Data-safety guarantees and limitations

### Implemented guarantees

- No automatic refund or account-freeze route/function/action is exposed.
- No automatic final AI fraud verdict is produced.
- Missing evidence remains missing.
- Evidence references are preserved rather than invented.
- Invalid policy citations are rejected or converted to abstention.
- Unauthorized human approval is rejected before completion.
- Duplicate review writes are prevented/idempotent only for exactly matching references.

### Documented limitations

- ADK session state is in-memory rather than durable native checkpointing.
- Audit immutability is ORM/API-level, not database-privilege-level.
- Rate limiting is process-local.
- This capstone does not implement enterprise IAM, MFA, signed user actions, token revocation, segregation-of-duties policy, distributed locking, database migrations, or production multi-instance coordination.
- The submitted `.env` is private and gitignored, but it contains local non-placeholder secret values; it must not be distributed in a submission archive and any exposed real credentials should be rotated.
- The current local development database uses the `root` MySQL account because the pre-existing local container volume does not accept the configured `fintrust_app` password. Fresh setup using the documented Docker initialization flow creates and uses `fintrust_app`; the local discrepancy is an environment/security caveat, not a required application behavior.
