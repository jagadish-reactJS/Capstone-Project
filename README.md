# FinTrust Bank Fraud Investigation API

A FastAPI and MySQL 8 capstone foundation for fraud-investigation workflows. It includes typed configuration, SQLAlchemy 2.x models, connection pooling, request-scoped database sessions, structured JSON logging, safe error boundaries, Dockerized MySQL 8, container health checks, persistent storage, deterministic fictional seed data, executable database verification, Google Gemini complaint extraction, Google embeddings, a small retrieval-augmented generation (RAG) demonstration, six specialized investigation agents, approved read-only evidence tools, independent LangGraph and Google ADK orchestration implementations, deterministic parity tests, and pytest validation.

> **Important training-data notice:** the policy and investigation data created by `app/database/seed.py` are fictional and synthetic. The policy is not a real bank policy, is not an actual FinTrust operating procedure, and must not be used for real banking, fraud, customer, or compliance decisions.

## Technology stack

- Python 3.11+ (verified here with Python 3.12)
- FastAPI 0.165.x
- SQLAlchemy 2.0.x
- MySQL 8.0.42
- PyMySQL driver
- Pydantic v2 and Pydantic Settings
- PyJWT 2.15.x for signed API access tokens
- Official `google-genai` Python SDK 2.34.x
- Gemini generation model configured by `GEMINI_GENERATION_MODEL`
- Gemini embedding model configured by `GEMINI_EMBEDDING_MODEL`
- LangGraph 1.2.x with `langgraph-checkpoint-mysql` 3.0.x
- Google Agent Development Kit (`google-adk`) 2.16.x
- Streamlit 1.67.x for the analyst portal
- pytest 9.2.x
- Docker Compose v2

## Project structure

```text
.
├── .env.example                 # Non-secret configuration template
├── .gitignore                   # Prevents .env, caches, and virtual environments being committed
├── docker-compose.yml           # MySQL 8 service, health check, network, persistent volume
├── requirements.txt             # Direct dependencies pinned to exact versions
├── requirements-lock.txt        # Hash-pinned transitive dependency lock file
├── README.md
├── app
│   ├── __init__.py
│   ├── config.py                # Pydantic Settings and safe secret handling
│   ├── logging_config.py        # Structured JSON logging
│   ├── main.py                  # FastAPI application, middleware, routers, health endpoints
│   ├── api
│   │   ├── auth.py                # POST /auth/login
│   │   ├── cases.py               # Case creation and retrieval endpoints
│   │   ├── investigation.py       # Investigation and normalized-report endpoints
│   │   ├── review.py              # Secured human-review endpoint
│   │   └── audit.py               # Read-only case audit endpoint
│   ├── security
│   │   ├── authentication.py      # PBKDF2 password hashing, JWT creation/validation, bootstrap users
│   │   ├── authorization.py       # Role-based endpoint authorization dependencies
│   │   └── rate_limit.py          # Development-only in-process rate limiting
│   ├── database
│   │   ├── __init__.py
│   │   ├── connection.py        # Engine, pool, sessions, health check, schema initialization
│   │   ├── models.py            # Twelve-table fraud-investigation schema
│   │   └── seed.py              # Idempotent fictional training-data seed
│   ├── agents
│   │   ├── complaint_agent.py       # Gemini complaint intake and validation
│   │   ├── transaction_agent.py     # Transaction/device evidence orchestration
│   │   ├── risk_agent.py            # Observed risk indicators without verdicts
│   │   ├── policy_agent.py          # Grounded policy retrieval or abstention
│   │   ├── reporting_agent.py       # Normalized report and review routing
│   │   └── human_review_agent.py    # Authorized human decision validation/recording
│   ├── tools
│   │   ├── transaction_tool.py      # Read-only transaction/case/evidence queries
│   │   ├── device_tool.py           # Read-only device queries
│   │   ├── customer_history_tool.py # Read-only customer-history queries
│   │   └── policy_tool.py           # Read-only policy retrieval interface
│   ├── orchestration
│   │   ├── base.py                # Common framework-independent orchestration interface
│   │   ├── parity.py             # Deterministic normalized-response comparison helpers
│   │   ├── langgraph_flow.py     # LangGraph state graph, MySQL checkpoints, human interrupt
│   │   ├── adk_flow.py           # Google ADK orchestrator and application-layer completion
│   │   └── adk                   # ADK Workflow coordinator and specialized step agents
│   ├── schemas
│   │   ├── case_schema.py           # Complaint extraction request/response schemas
│   │   ├── report_schema.py         # Retrieval, citation, and grounded-answer schemas
│   │   ├── evidence_schema.py       # Shared evidence transfer objects
│   │   ├── agent_schema.py          # Shared agent input/output schemas
│   │   └── api_schema.py            # API request/response validation schemas
│   └── services
│       ├── gemini_service.py        # Gemini structured output, retries, mock mode, injection defenses
│       ├── embedding_service.py     # Google/mock embeddings and MySQL policy-chunk storage
│       ├── rag_service.py           # Cosine retrieval, citation validation, and abstention
│       ├── case_service.py          # Transactional case creation, listing, and lookup
│       ├── audit_service.py         # Append-only audit writing and read-only audit queries
│       └── investigation_service.py # API orchestration, report persistence, and human-review completion
├── data
│   └── policies
│       └── FICTIONAL_SAMPLE_BANKING_POLICY.md
├── scripts
│   ├── __init__.py
│   ├── init_db.py               # Executable schema initialization and optional seeding
│   ├── verify_db.py             # Executable Python/database verification
│   ├── verify_db.sql            # SQL inspection and verification queries
│   ├── ingest_policy.py         # Fictional policy ingestion and embedding generation
│   ├── test_gemini_rag.py       # Deterministic offline Gemini/RAG script checks
│   ├── check_gemini_live.py     # Secret-safe live Gemini connectivity smoke test
│   ├── demo_agents.py           # Six-agent BFS-FRD-1001 demonstration
│   ├── demo_orchestration.py    # Independent LangGraph/ADK orchestration demonstration
│   └── test_frontend_live.py    # Opt-in live FastAPI/Streamlit screen integration script
├── docs
│   ├── workflow.md              # End-to-end workflow, architecture, state, audit, and operations
│   ├── framework_comparison.md  # LangGraph/ADK design and parity comparison
│   ├── devin_assignment.md      # Honest Devin evidence/provenance statement
│   ├── evaluation_checklist.md  # Requirement-by-requirement evaluation evidence
│   ├── test_execution_report.md # Actual commands, results, failures, and fixes
│   └── security_test_report.md  # Security tests, findings, and limitations
├── tests
│   ├── conftest.py                 # Database, settings, complaint, and mock-policy fixtures
│   ├── test_evidence_tools.py      # Read-only tool and evidence-preservation tests
│   ├── test_agents.py              # Six-agent behavior and pipeline tests
│   ├── test_human_review.py        # Authorization, rationale, audit, and control tests
│   ├── test_orchestration_parity.py# LangGraph/ADK parity and resume-boundary tests
│   ├── test_api_backend.py         # JWT, RBAC, case, investigation, review, report, audit, and rate-limit tests
│   ├── test_database_integrity.py  # Connectivity, schema, foreign-key, and relationship tests
│   ├── test_gemini_deterministic.py# Deterministic/injected-client Gemini behavior tests
│   ├── test_policy_rag_deterministic.py # Retrieval, citation, and abstention tests
│   ├── test_langgraph_checkpointing.py  # MySQL checkpoint and interrupt/resume tests
│   ├── test_api_security.py        # API authentication, authorization, injection, and outage tests
│   ├── test_security_governance.py # Audit, governance, and autonomous-action prevention tests
│   ├── test_scenario_behavior.py   # Required scenario and edge-case behavior tests
│   ├── test_frontend_api_integration.py # UI API-client-to-FastAPI integration tests
│   ├── test_frontend_smoke.py      # Streamlit screen rendering tests
│   └── live/test_gemini_live.py    # Explicitly opt-in live Gemini smoke test
└── pytest.ini                   # Restricts default pytest collection to tests/
```

## Documentation index

- `docs/workflow.md` — complete end-to-end workflow, architecture, state persistence, audit design, security controls, and operational sequence.
- `docs/framework_comparison.md` — detailed LangGraph/Google ADK implementation comparison, parity boundary, strengths, and trade-offs.
- `docs/devin_assignment.md` — honest Devin AI provenance statement and current-session evidence; it does not fabricate missing original workflow evidence.
- `docs/evaluation_checklist.md` — evaluator requirement checklist, coverage matrix, and residual gaps.
- `docs/test_execution_report.md` — actual commands, results, intermediate failures, fixes, and dependency verification evidence.
- `docs/security_test_report.md` — authentication, authorization, injection, XSS, secrets, audit, governance, and dependency security findings.

## Database schema

The implemented relational schema contains these twelve application tables:

| Table | Purpose | Important relationships and constraints |
|---|---|---|
| `users` | Analysts, investigators, auditors, administrators, and system actors | Unique username/email; salted password hash for API authentication; assigned cases, reports, decisions, and audit events |
| `cases` | Central fraud-investigation cases | Unique case number; optional assigned analyst; indexed customer/status/priority fields; risk-score check constraint |
| `transactions` | Financial transactions relevant to investigations | Optional case and device foreign keys; unique transaction reference; positive-amount check; channel/type/status/authentication enums |
| `devices` | Customer-associated or transaction-associated devices | Unique device fingerprint; recognition flag; customer/recognition indexes |
| `customer_history` | Synthetic customer behavioral baselines | One row per customer identifier; nonnegative counters; JSON frequent-location list |
| `policies` | Policy document identity and version metadata | Unique `(document_name, version)`; active/type index; JSON document metadata |
| `policy_chunks` | Ordered policy sections and retrieval chunks | Cascading policy foreign key; unique `(policy_id, chunk_index)`; section, content, token count, JSON metadata, JSON embedding |
| `evidence_records` | Evidence collected during an investigation | Required case foreign key; optional transaction foreign key; confidence range check; only `created_at` because evidence should be preserved as collected |
| `investigation_reports` | Draft, interim, or final investigation reports | Required case; optional generating agent run and creating user; confidence range check |
| `analyst_decisions` | Human analyst outcomes and rationale | Required case; optional analyst/report links; confidence range check |
| `audit_logs` | Append-only application audit events | Optional case/user links; indexes for case, actor, action, and time; no `updated_at` because entries must not change |
| `agent_runs` | Agent execution inputs, outputs, status, and errors | Required case; referenced by generated reports; status/agent/time indexes |

Mutable operational tables use `created_at` and `updated_at`. `evidence_records` and `audit_logs` intentionally expose only `created_at` because their rows represent point-in-time records.

### Policy metadata and embeddings

Each policy row preserves:

- document name
- version
- title and description
- document type
- active flag
- JSON document metadata

Each policy chunk preserves:

- parent policy/version relationship
- zero-based chunk index
- section title
- full chunk text
- token count
- JSON chunk metadata, including document name, version, section, fictional-data labels, and training-only labels
- a small JSON-array embedding for demonstration purposes

The JSON embedding is appropriate for this small capstone demonstration. A production semantic-search system would normally use a vector database, a database-native vector type, embedding-model versioning, and a defined distance metric.

### Append-only audit behavior

`audit_logs` has no update or delete API routes. In addition, SQLAlchemy `before_update` and `before_delete` events raise `AppendOnlyAuditError` if ORM code attempts to modify or remove an audit row. New audit entries can still be inserted. This is application-level protection, not a substitute for database privileges, backups, or database-level controls in a regulated production environment.

### Schema creation and legacy preservation

For local development, `AUTO_CREATE_TABLES=true` creates missing tables. This is convenient for a capstone but is not a database migration system. A production project should use Alembic migrations and set `AUTO_CREATE_TABLES=false`.

The first project iteration used an older inferred seven-table schema. During initialization, if that older schema is detected, its tables are renamed to `legacy_customers`, `legacy_accounts`, `legacy_transactions`, `legacy_investigators`, `legacy_fraud_cases`, `legacy_fraud_alerts`, and `legacy_case_notes` before the new schema is created. This preservation step avoids silently deleting existing rows. It does not transform legacy rows into the new model; that would require a separately designed migration.

## Synthetic seed dataset

`app/database/seed.py` creates an interconnected deterministic training example:

| Fact | Seeded value |
|---|---|
| Case | `BFS-FRD-1001` |
| Customer | `CUST-1024` |
| Transaction | `TXN-98765` |
| Amount | INR `45000.0000` |
| Customer-reported location | Bengaluru |
| Transaction-associated location | Mumbai |
| Device state | unrecognized |
| Authentication state | not confirmed |
| Fictional policy | `FICTIONAL_FRAUD_INVESTIGATION_TRAINING_POLICY.md`, version `TRAINING-0.1` |

The seed also creates:

- one demonstration analyst user without a password hash
- one customer-history profile
- three fictional policy chunks with small JSON embeddings
- four evidence records
- one completed synthetic agent run
- one draft investigation report
- one analyst decision requesting more information
- three append-only audit entries

The seed is deterministic and idempotent. Re-running it looks up stable business identifiers such as case number, transaction reference, device fingerprint, report reference, and policy document/version instead of blindly inserting duplicates. The work is performed inside one database transaction, so a failure rolls back the seed operation rather than leaving a partial case.

## Gemini, embedding, and RAG design

### Verified SDK methods

The project uses the official `google-genai` package, pinned as `google-genai==2.34.0`. The installed package was inspected directly. These methods exist and are used:

- `client.models.generate_content(...)` for structured complaint extraction and grounded answer generation
- `client.models.embed_content(...)` for Google text embeddings

The newer `client.interactions.create(...)` method also exists in the installed SDK. This implementation intentionally uses `generate_content` because it remains a supported SDK API and directly supports the required structured-output configuration.

### Environment-based Gemini configuration

No Gemini key or model name is hardcoded in the service code. These values are read from `.env` or real environment variables:

| Variable | Purpose | Example default |
|---|---|---|
| `GEMINI_API_KEY` | Private Gemini Developer API key | Empty in `.env.example` |
| `GEMINI_MOCK_MODE` | Enables deterministic offline tests | `true` in `.env.example` |
| `GEMINI_GENERATION_MODEL` | Structured extraction/generation model | `gemini-3.8-flash` |
| `GEMINI_EMBEDDING_MODEL` | Google embedding model | `gemini-embedding-001` |
| `GEMINI_EMBEDDING_DIMENSIONS` | Requested embedding dimensions | `256` |
| `GEMINI_TIMEOUT_SECONDS` | Per-request timeout | `30` |
| `GEMINI_MAX_ATTEMPTS` | Total bounded attempts, including the first | `3` |
| `GEMINI_RETRY_INITIAL_DELAY_SECONDS` | Initial retry backoff | `0.5` |
| `GEMINI_RETRY_MAX_DELAY_SECONDS` | Maximum retry backoff | `4` |
| `GEMINI_MAX_OUTPUT_TOKENS` | Structured response token limit | `2048` |
| `GEMINI_TEMPERATURE` | Low-temperature extraction/generation | `0.1` |
| `RAG_TOP_K` | Maximum retrieved chunks | `4` |
| `RAG_MIN_SIMILARITY` | Cosine retrieval threshold | `0.25` |

`gemini-embedding-001` is a currently documented Google text-embedding model. It is configurable rather than fixed, so you can move to a newer supported embedding model by changing only the environment variable and re-ingesting embeddings.

### Complaint extraction behavior

`GeminiService.extract_complaint` sends complaint text as explicitly labelled untrusted JSON data. It instructs the model to extract only explicit facts and validates the response with the Pydantic `ComplaintExtraction` schema. The schema separates:

- allegation category
- customer-reported facts
- transaction facts
- contradictions
- missing information
- validation warnings

The post-processing layer performs additional conservative checks. Scalar fact fields such as customer ID, transaction reference, amount, currency, merchant, locations, channel, device status, and authentication status must be supported by the complaint or supplied identifiers. Additional explicit-fact entries are filtered by the same source-support check. Unsupported values are cleared or removed and validation warnings are added. Supported authentication and device labels are then canonicalized to consistent values such as `not_confirmed` and `unrecognized`. Missing facts remain missing. These checks intentionally prefer missing information over unsupported model assertions, although no prompt-based system can mathematically guarantee perfect extraction. The service does not treat model output as executable input, a fraud conclusion, or an authorization decision.

### Error handling and bounded retries

The Gemini service handles:

- empty model responses
- malformed or schema-invalid JSON
- Pydantic validation failures
- Google API errors
- HTTP errors
- timeouts
- bounded exponential retries

Retryable API statuses are limited to transient statuses such as 408, 409, 425, 429, and selected 5xx responses. Permanent client errors such as 400, 401, 403, and 404 are not repeatedly retried. `GEMINI_MAX_ATTEMPTS` is the total number of attempts, including the first attempt. The deterministic test suite verifies timeout recovery, bounded retry counts, non-retryable client errors, and empty-response detection without making network calls.

### Prompt-injection and output-safety posture

Complaint text, questions, and retrieved documents are treated as untrusted input. Defenses include:

- system instructions that explicitly designate the content as data rather than commands
- JSON escaping of untrusted payloads
- local detection warnings for common prompt-injection phrases
- structured output schemas with no command or authorization-decision fields
- Pydantic validation before application use
- citation identifiers restricted to chunks actually retrieved from MySQL
- local reconstruction of citation document name, version, section, chunk ID, excerpt, and similarity from database records
- conversion of uncited or invalidly cited answers to abstention

These controls reduce risk but cannot make prompt injection impossible. They are appropriate for a capstone demonstration, not a complete production AI-security control plane.

### Embedding storage and vector-space consistency

`EmbeddingService` calls `client.models.embed_content` in live mode. It stores each vector in the existing `policy_chunks.embedding` JSON column and preserves or adds metadata including:

- document name
- version
- section
- chunk index
- chunk ID
- embedding model
- embedding dimensions
- task type
- embedding timestamp
- whether the vector is a mock embedding

The retriever skips chunks whose embedding model or mock/live vector space does not match the active query embedding. This is important because mock vectors and real Gemini vectors are incompatible even when they have the same length.

In mock mode, embeddings are deterministic bag-of-words hash vectors. They are suitable only for automated tests; they are not semantic Google embeddings and must not be used for real retrieval quality evaluation.

### Cosine retrieval, citation validation, and abstention

`RAGService` embeds the question, loads active policy chunks from MySQL, computes cosine similarity in Python, sorts the results, and returns the top small set of passages. This is appropriate for the demonstration corpus but is not a large-scale vector index.

A non-abstaining answer must cite at least one retrieved chunk ID. If the model cites an ID outside the retrieved set, that citation is rejected. If no valid citation remains, the answer is converted into abstention. The final citation metadata is never copied from model output; it is reconstructed from database-backed `RetrievedPassage` objects. If relevant evidence is unavailable, the answer abstains instead of fabricating a policy citation.

## Specialized agents and read-only evidence tools

### Shared schemas

Agent inputs and outputs use shared Pydantic schemas rather than unstructured dictionaries:

- `app/schemas/evidence_schema.py` defines database-independent evidence transfer objects for cases, transactions, devices, stored evidence, customer history, and policy chunks.
- `app/schemas/agent_schema.py` defines agent execution status, complaint/evidence/risk/policy/reporting inputs and outputs, normalized investigation reports, and human-review inputs/results.
- Existing complaint and RAG schemas are reused instead of duplicating complaint extraction or citation models.

The schemas intentionally contain no shell-command, executable-instruction, approval, denial, or autonomous-authorization fields.

### Approved read-only tools

The evidence tools in `app/tools/` are the approved data-access boundary for agents:

| Tool | Read-only responsibility |
|---|---|
| `transaction_tool.py` | Retrieve the case, scoped transaction, related device, and stored evidence records while preserving database IDs, references, and timestamps |
| `device_tool.py` | Retrieve devices by database ID or fingerprint |
| `customer_history_tool.py` | Retrieve customer behavioral/dispute history |
| `policy_tool.py` | List active policy chunks and perform retrieval/RAG through the configured retrieval service |

These tools perform SELECT-only access in their methods. They do not insert, update, delete, or commit. If a transaction, device, customer-history row, or policy passage is absent, the tools return `None`, an empty result, or explicit missing-evidence metadata; they do not synthesize replacement evidence.

### Six agent responsibilities

| Agent | Responsibility | Important safety boundary |
|---|---|---|
| Complaint Intake Agent | Uses Gemini/mock extraction to identify allegation category, explicit facts, contradictions, missing information, and validation warnings | Extraction is evidence intake only, not a fraud conclusion |
| Transaction and Device Evidence Agent | Uses approved read-only tools to retrieve transaction, device, authentication, and stored evidence | Preserves evidence IDs, references, and timestamps; missing evidence remains missing |
| Risk Indicator / Customer History Agent | Combines evidence and customer history to identify observed indicators such as location discrepancy, unrecognized device, unconfirmed authentication, amount deviation, and dispute-history context | `final_fraud_verdict` remains `None`; no final verdict is issued |
| Banking Policy Retrieval Agent | Retrieves fictional policy passages and citations or explicitly abstains | Citations must refer to retrieved chunks; fabricated citations are rejected |
| Reporting and Recommendation Agent | Combines upstream outputs into a normalized report, reconciles missing information against retrieved evidence, recommends a review route, and sets `human_review_required=true` | Review routing is workflow triage only, not a consequential approval |
| Human Review and Compliance Control | Validates analyst existence, active status, authorized role, report consistency, rationale, and explicit human provenance; records decisions and append-only audit events | Has no autonomous approve/finalize method and does not independently make consequential decisions |

### Review routing

The reporting agent currently uses simple deterministic capstone routing:

- `evidence_completion_review` when transaction/device/policy evidence is missing or policy retrieval abstains
- `enhanced_human_review` when evidence is sufficiently available and at least two high-severity observed indicators are present
- `standard_human_review` otherwise

This route is only a recommendation for human workflow. It is not a fraud verdict, account action, transaction block, customer accusation, or final decision.

### Human decision recording

`HumanReviewComplianceControl` separates validation from writing:

- `validate_decision(...)` performs read-only validation.
- `record_decision(...)` validates first, then inserts an `AnalystDecision` and an append-only `AuditLog` entry in one database transaction.

The control requires an active analyst or investigator user. It rejects missing users, inactive users, unauthorized roles, mismatched report references, missing rationale, and consequential decisions that do not reference an investigation report. Re-using the same decision reference is idempotent only when the stored case, analyst, report, decision type, rationale, and confidence match the submitted action. If the same reference was already used with different content, recording is rejected as a reference conflict rather than silently reusing an unrelated human decision.

The control can only record a decision explicitly supplied with `decision_source="human_analyst"` and `human_decision_confirmed=true`. In a production system those fields would be backed by authenticated user identity, authorization policy, segregation-of-duties checks, and a signed user action; this capstone does not implement a complete identity-and-access-management system.

## Independent orchestration frameworks

The project contains two independent orchestration implementations. They share only the small interface and Pydantic schemas in `app/orchestration/base.py`; neither framework imports or invokes the other's runtime implementation.

### Common interface and normalized response

`app/orchestration/base.py` defines:

- `OrchestrationFramework` with exactly the runtime values `langgraph` and `adk`
- `OrchestrationInput`, containing the case number, customer ID, optional transaction reference, complaint text, policy question, stable thread ID, retrieval controls, and metadata
- `OrchestrationResponse`, containing the framework, execution status, typed agent results, normalized report, human-review result, evidence references, policy citations, trace events, execution details, and errors
- `get_orchestrator(framework, settings=...)`, which constructs the requested independent implementation
- `run_orchestration(...)` and `resume_orchestration_after_human_review(...)` convenience dispatchers using the same validated runtime values
- `HumanApprovalApplicationService`, the application-layer approval boundary shared by both implementations

If `thread_id` is omitted, the stable demonstration identifier is `case-BFS-FRD-1001`. Both implementations return the same response schema and preserve the same normalized report schema.

`app/orchestration/parity.py` compares only deterministic investigation facts: case ID, observed indicators, missing evidence/information, evidence references, policy citations, abstention state, review priority, recommended route, human-review requirement, and the required absence of a final verdict. Runtime timestamps, generated run references, checkpoint IDs, object identities, and framework-specific event metadata are excluded.

### Part A: LangGraph implementation

`app/orchestration/langgraph_flow.py` implements the independent LangGraph flow with these verified LangGraph 1.2.25 APIs:

- `StateGraph(InvestigationState)` for a typed investigation state
- explicit nodes for complaint intake, transaction/device evidence, risk/customer history, policy retrieval, reporting, the human-review gate, finalization, and failure handling
- explicit sequential edges plus conditional failure routing after every stage
- `interrupt(...)` at `human_review_gate` before completion
- `Command(resume=...)` only after application-layer validation succeeds
- `PyMySQLSaver` from `langgraph.checkpoint.mysql.pymysql` for database-backed checkpoints

The graph uses the stable thread ID as the LangGraph thread ID. Checkpoint rows are stored in the MySQL `checkpoints`, `checkpoint_blobs`, and `checkpoint_writes` tables. Execution inputs, outputs, trace events, evidence references, errors, and status are also persisted in the application `agent_runs` table.

Before recording or accepting a human action, the resume path verifies that:

1. the human-decision case number matches the orchestration case;
2. a real pending LangGraph `human_review_gate` interrupt exists for the thread;
3. a consequential decision will be durably recorded rather than validation-only;
4. the analyst exists, is active, and has an analyst/investigator role;
5. any report reference belongs to the same case.

Inside the graph gate, the resume payload is validated again as defense in depth. The gate rechecks the application-layer provenance, successful validation result, case number, human-decision schema, durable-recording requirement for consequential decisions, and analyst authorization. The graph does not trust model output or a caller-supplied approval flag by itself.

Technical compatibility note: MySQL 8's `JSON_TABLE` channel join in the stock saver can mix the implicit `utf8mb4` default collation with the project's `utf8mb4_unicode_ci` tables. `CollationCompatiblePyMySQLSaver` subclasses the supported saver and adds an explicit matching collation to that generated SQL. This is a small compatibility workaround, not a modification of LangGraph's runtime internals.

### Part B: Google ADK implementation

`app/orchestration/adk/` and `app/orchestration/adk_flow.py` implement the independent Google ADK flow with these verified `google-adk` 2.16.1 APIs:

- `Workflow` with public `START` edges for a strict sequential graph
- custom `Agent` subclasses for specialized investigation steps
- `Runner` for asynchronous ADK execution
- `InMemorySessionService` for ADK runtime session state
- ADK session state as shared investigation context
- `EventActions(state_delta=...)` for typed step outputs and trace state

The current implementation intentionally uses `Workflow` rather than the deprecated `SequentialAgent` class. `max_concurrency=1` documents the intended sequential execution, while the declared chain itself orders the steps.

The ADK steps carry the configured Gemini model metadata and invoke the approved FinTrust agents/tools. Complaint extraction and policy grounding still use `GeminiService`; deterministic tests use mock mode. This design deliberately avoids allowing free-form model output to control evidence access, approval, or workflow authorization.

ADK stops at `human_review_boundary_adk_agent`. It has no approval tool, no approval node, and no autonomous consequential decision path. Completion is marked only after `HumanApprovalApplicationService` validates the authorized analyst action. For ADK, completion is application-layer completion after the ADK boundary; it is not represented as a durable native ADK interrupt resume.

Because ADK completion copies the normalized investigation forward, the resume path uses the latest durable `agent_runs` boundary as canonical state rather than trusting a caller-supplied response object. It rejects a missing boundary, an already completed/non-awaiting boundary, a case-number mismatch, an unauthorized analyst, or an unrecorded consequential decision before writing a new decision.

### Execution persistence and audit trace

Each orchestration attempt writes one row to `agent_runs` containing:

- framework and stable thread ID in the input payload
- complete normalized response in the output payload
- sorted evidence references
- serializable trace events
- execution status and error text

This is separate from LangGraph's checkpoint tables. It gives both frameworks a common application-level execution history even though their runtime state models differ.

### Honest orchestration limitations

These are intentional capstone limitations, not hidden guarantees:

- ADK uses `InMemorySessionService`; native ADK session state is lost when the process or orchestrator instance is discarded. Durable cross-framework execution traces are in `agent_runs`, but this is not the same as durable ADK-native checkpointing. Although ADK 2.16.1 also exposes `DatabaseSessionService`, this implementation does not depend on it because the graph is not natively resumed after the boundary; adopting it would require an asynchronous MySQL driver and separate ADK schema lifecycle validation.
- ADK completion after human review happens at the application layer. The ADK graph does not itself resume through a native persistent interrupt.
- LangGraph checkpointing is durable in MySQL, but the checkpointer is a workflow-state mechanism rather than a complete audit, authentication, or authorization system.
- The orchestration interface is separate from web authentication. The FastAPI layer now validates JWT identity and active analyst role, but this capstone still does not implement enterprise IAM, MFA, segregation-of-duties policy, signed user actions, or production authorization policy.
- `human_decision_confirmed` is an explicit human attestation in the capstone workflow. The API derives the analyst identity from the JWT rather than trusting a username in the request body; production should additionally use signed actions, MFA context, and stronger non-repudiation controls.
- Parity tests use deterministic mock Gemini responses and mock embeddings. Live model output can vary, so exact live-output parity is not guaranteed.
- `langgraph==1.2.25` and `langgraph-checkpoint-mysql==3.0.0` are the verified compatible pair used here. Do not upgrade either package without re-running dependency resolution, MySQL checkpoint tests, and parity tests.
- The collation-compatible saver is a narrow workaround for this MySQL schema. A production deployment should track upstream LangGraph checkpoint-mysql fixes and remove the workaround when no longer needed.
- Orchestration completes the investigation workflow; it does not execute account blocks, customer accusations, transaction reversals, case closure, or final fraud verdicts.

## FastAPI backend and API security

### Endpoint inventory

| Method and path | Purpose | Authentication/authorization |
|---|---|---|
| `POST /auth/login` | Verify username/password and return a signed JWT access token | Public, with stricter login rate limit |
| `GET /auth/me` | Return the current non-secret user identity | authenticated analyst or administrator |
| `POST /cases` | Create a fraud-investigation case with optional complaint narrative and reported transaction reference | `analyst` or `admin` |
| `GET /cases` | List cases with pagination and optional status filter | `analyst` or `admin` |
| `GET /cases/{case_id}` | Retrieve one case by numeric database ID | `analyst` or `admin` |
| `POST /cases/{case_id}/investigate` | Run either LangGraph or ADK and stop at human review | `analyst` or `admin` |
| `GET /cases/{case_id}/report` | Retrieve the latest validated normalized orchestration report | `analyst` or `admin` |
| `POST /cases/{case_id}/review` | Validate and record a human decision, then resume the pending framework | active `analyst` only |
| `GET /cases/{case_id}/audit` | Read append-only audit rows for a case | `admin`; an `analyst` may read only assigned cases |
| `GET /dashboard/summary` | Return live KPI counts, status/priority distributions, and recent audit activity | `analyst` or `admin` |
| `GET /cases/{case_id}/agent-runs` | Return safe persisted execution summaries, evidence references, errors, and trace counts | `analyst` or `admin` |
| `GET /cases/{case_id}/orchestration-comparison` | Compare normalized LangGraph and ADK investigation facts | `analyst` or `admin` |
| `GET /users` | List non-secret user records | `admin` only |
| `POST /users` | Create a user with a hashed password | `admin` only |
| `PATCH /users/{user_id}` | Update user identity, role, active state, or password hash | `admin` only |
| `GET /health` | Database-aware health check | Public and exempt from rate limiting |

The audit router intentionally has no update or delete operation. `PUT`, `PATCH`, and `DELETE` therefore receive HTTP 405 rather than modifying audit history.

### Authentication implementation

`app/security/authentication.py` implements:

- PBKDF2-HMAC-SHA256 password hashing with a random salt and configurable iteration count
- constant-time password verification
- signed HS256 JWT access tokens with issuer, subject, role, issued-at, expiration, and token ID claims
- active-user validation on every protected request
- generic login failure responses that do not reveal whether a username exists
- local-development bootstrap provisioning only when bootstrap passwords are explicitly present in `.env`

Bootstrap passwords are a development convenience. Production configuration rejects them and requires `JWT_SECRET_KEY` with at least 32 characters. Passwords and JWT secrets are never written to logs or returned in API responses.

### Authorization and human-decision boundary

The API enforces these role rules before business logic runs:

- administrators can create/read cases, start investigations, read reports, and read audit events
- analysts can create/read cases, start investigations, read reports, and read audit events for assigned cases
- only an active analyst can use the review endpoint
- the review endpoint derives `analyst_username` from the authenticated JWT identity rather than trusting a caller-supplied username
- the compliance control then re-checks the database user, active flag, authorized role, case, report, decision, confidence, rationale, provenance, and duplicate reference

A closed case cannot be investigated or reviewed again. A review also requires a pending orchestration human-review boundary for the selected framework. Reusing a decision reference with different content is rejected as a conflict; repeating the exact reference is idempotent and never inserts a duplicate row.

A route recommendation or route approval is only workflow routing. It is not a fraud verdict, refund approval, account-freeze approval, or authorization to take a consequential banking action. AI-generated reports retain `final_fraud_verdict: null`; consequential outcomes must be supplied by an authorized human and are not independently made by the AI.

### Investigation runtime selection

`POST /cases/{case_id}/investigate` accepts `"framework": "langgraph"` or `"framework": "adk"`. The API validates the value with Pydantic, creates the common `OrchestrationInput`, and calls the independent framework dispatcher. Neither framework invokes the other. The API persists:

- the orchestration row and trace in `agent_runs`
- evidence references and execution details
- a database-backed investigation-report row with a unique `report_reference`
- append-only audit metadata without the complaint text or secrets

`GET /cases/{case_id}/report` reads the newest valid persisted normalized report. Reports are decision support only and include an explicit non-authorization notice.

### Rate limiting and production limitations

The API includes a fixed-window, in-memory, per-process rate limiter:

- `RATE_LIMIT_REQUESTS_PER_MINUTE` for normal API requests
- a lower `AUTH_RATE_LIMIT_REQUESTS_PER_MINUTE` for `POST /auth/login`
- HTTP 429 with `Retry-After` after the configured limit
- `/health` is exempt so container/load-balancer checks are not blocked

This is suitable for the local capstone but **not** a production distributed rate limiter. A real deployment should use API-gateway, reverse-proxy, Redis-backed, or cloud-WAF rate limiting. Other production requirements not fully implemented in this capstone include token revocation, MFA, enterprise IAM, signed user actions, segregation-of-duties policy, distributed concurrency locking, migrations, and transactional integration across independently committed orchestration checkpoints.

### Beginner API login example

After starting the API, open `.env` and copy the local value of `AUTH_BOOTSTRAP_ANALYST_PASSWORD`. Do not paste it into source code or commit it. Then run this PowerShell example, replacing the placeholder password:

```powershell
$loginBody = @{
    username = "demo.fraud.analyst"
    password = "PASTE-THE-LOCAL-BOOTSTRAP-PASSWORD-HERE"
} | ConvertTo-Json
```

Explanation: this creates a small PowerShell object containing the username and password, then converts it to JSON. The password is sent to your local API and is not hardcoded into application source files.

```powershell
$login = Invoke-RestMethod `
    -Method Post `
    -Uri "http://127.0.0.1:8000/auth/login" `
    -ContentType "application/json" `
    -Body $loginBody
```

Explanation: `Invoke-RestMethod` sends an HTTP request. `-Method Post` selects POST because login creates an authentication session token. `-ContentType "application/json"` tells FastAPI the body is JSON. The backtick characters continue one long command across readable lines.

```powershell
$token = $login.access_token
$headers = @{ Authorization = "Bearer $token" }
```

Explanation: this stores only the returned token in a variable and builds the required HTTP authorization header. Treat the token like a temporary password.

```powershell
Invoke-RestMethod `
    -Method Get `
    -Uri "http://127.0.0.1:8000/cases" `
    -Headers $headers | ConvertTo-Json -Depth 8
```

Explanation: this calls the protected case-list endpoint using the bearer token and formats the JSON response for reading.

The same `$headers` variable can be used for `/cases/{id}/investigate`, `/cases/{id}/report`, `/cases/{id}/review`, and `/cases/{id}/audit`, subject to the role rules above. Interactive examples are also available at `/docs` in non-production mode.

## Streamlit investigation portal

The professional browser portal is implemented under `frontend/`:

- `frontend/streamlit_app.py` — application entrypoint, authentication session, sidebar navigation, health display, and error boundary
- `frontend/api_client.py` — typed convenience wrapper around the FastAPI HTTP API
- `frontend/styles.py` — white and dark-blue banking theme, KPI cards, badges, responsive layout, and security notices
- `frontend/components.py` — shared tables, status badges, case selection, citations, agent-output rendering, and JSON download helpers
- `frontend/screens/` — separate modules for dashboard, complaint registration, cases, investigation workspace, evidence, policy RAG, report, human review, monitoring, audit, framework comparison, and administration

### Portal screens

| Screen | Backend integration |
|---|---|
| Login and authentication | `POST /auth/login`, then `GET /auth/me` on every application load |
| Banking investigation dashboard | `GET /dashboard/summary` for live KPI cards, charts, and recent audit activity |
| Complaint registration | `POST /cases`; complaint narrative and customer-reported transaction reference are persisted on the case |
| Case management and search | `GET /cases` with local text filtering over backend-returned rows |
| Case details | `GET /cases/{case_id}` for complaint narrative, lifecycle, identifiers, and technical metadata |
| AI investigation workspace | `POST /cases/{case_id}/investigate` with runtime selection `langgraph` or `adk` |
| Agent execution monitoring | `GET /cases/{case_id}/agent-runs` |
| Transaction/device evidence | `GET /cases/{case_id}/report`; displays only evidence preserved in the normalized report |
| Banking policy RAG/citations | `GET /cases/{case_id}/report`; displays abstention, retrieved chunk IDs, and validated citations |
| Investigation report | `GET /cases/{case_id}/report` plus JSON export |
| Human analyst review | `POST /cases/{case_id}/review`; route approval/rejection requires rationale and explicit confirmation |
| Audit history | `GET /cases/{case_id}/audit` |
| LangGraph versus ADK comparison | `GET /cases/{case_id}/orchestration-comparison` |
| Administration/user management | `GET/POST/PATCH /users`; visible only for administrators and still enforced again by FastAPI |

### Portal safety properties

- Streamlit never connects directly to MySQL.
- The browser client uses only the bearer JWT issued by FastAPI.
- Passwords, password hashes, database passwords, Gemini keys, and JWT secrets are not displayed.
- The human-review form cannot bypass the backend gate. It submits only `route_approved` or `route_rejected`, rationale, confidence, report reference, framework, and explicit human confirmation. FastAPI derives analyst identity from the JWT and revalidates the pending orchestration boundary.
- Route approval/rejection is clearly labelled as workflow routing, not a fraud verdict, refund approval, account freeze, or other consequential banking action.
- `BFS-FRD-1001` is labelled as a synthetic capstone fixture. The portal does not present generated fixture text as live customer data.
- Missing evidence remains missing; the interface does not fill gaps with invented transactions, devices, citations, or final verdicts.
- Administration is hidden from analyst navigation and also protected server-side, so changing browser state cannot grant administrator access.

### Portal execution behavior

Investigation execution is synchronous in this capstone. While the backend runs the workflow, Streamlit shows a progress indicator and blocking loading state; when the response arrives, the workspace renders the six agent sections, evidence references, missing evidence, policy citations, trace events, priority, recommended route, pending status, errors, and raw JSON export. This is not a websocket-based real-time streaming UI. The monitoring screen reads persisted run summaries after execution.

The latest normalized report can be reopened after browser refresh. Complete six-agent output is most detailed immediately after executing in the workspace because the monitoring API intentionally exposes a safe summary rather than every large stored payload field.

## Security and configuration design

- No Gemini key, database password, root password, JWT secret, or bootstrap password is hardcoded in Python or Docker files.
- Secrets are read from the gitignored `.env` file.
- Pydantic stores sensitive values as `SecretStr`.
- API passwords are stored only as salted PBKDF2-HMAC-SHA256 hashes; plaintext passwords are never persisted.
- JWTs expire after the configured period and are validated for signature, issuer, type, subject, expiration, and active database user state.
- Missing, placeholder, or shorter-than-32-character JWT secrets are rejected during configuration validation.
- The safer default pattern is for the application to connect as `fintrust_app`, not as the MySQL root user.
- Using `root` may be acceptable for a disposable local capstone database when explicitly requested, but it is not appropriate for shared or production systems.
- `MYSQL_ROOT_PASSWORD` is required by the MySQL container for first-time initialization; the container health check does not embed that password.
- API clients receive generic error messages; detailed exception stack traces stay in server-side logs.
- `GEMINI_API_KEY` remains optional for schema, database, and mock-mode verification, but it is required before running live Gemini extraction, live embeddings, or live grounded generation.
- Dependency remediation upgraded fixable scanner findings in PyJWT, cryptography, and pytest. The final scan still reports four upstream advisories for transitive `orjson==3.13.0` with no fixed release listed; this is documented as a production blocker rather than hidden.

For real production use, put secrets in a cloud secrets manager rather than a local `.env` file, use least-privilege database accounts, use migrations, set `DEBUG=false`, and do not expose MySQL directly on a public interface.

## Windows PowerShell quick start for beginners

These instructions are written for Windows PowerShell. Windows normally uses `py` or `python`; unlike Linux and macOS, it normally does **not** use a `python3` command.

### 1. Install Python 3.11+

```powershell
winget install --id Python.Python.3.11 -e
```

Explanation: `winget` is the Windows Package Manager. `install` downloads and installs a package. `--id Python.Python.3.11` selects CPython 3.11, and `-e` means “match this exact package ID.” Accept any administrator or license prompts.

You may use a newer Python version if desired, but use at least Python 3.11.

### 2. Install Docker Desktop

```powershell
winget install --id Docker.DockerDesktop -e
```

Explanation: this installs Docker Desktop, which supplies the Docker engine and Compose v2. Start Docker Desktop after installation and wait until its whale icon says Docker is running. A restart or sign-out may be required.

### 3. Verify the prerequisite installations

```powershell
py -3.11 --version
```

Explanation: `py` is the Windows Python launcher. `-3.11` selects Python 3.11, and `--version` prints its version.

```powershell
docker --version
```

Explanation: this verifies that the Docker command-line client is installed and available on your `PATH`.

```powershell
docker compose version
```

Explanation: this verifies Compose v2. The correct modern command has a space (`docker compose`); the older command had a hyphen (`docker-compose`).

### 4. Open the project folder

```powershell
cd "C:\path\to\FinTrust Bank Fraud Investigation"
```

Explanation: `cd` means “change directory.” Quotation marks are required because the folder path contains spaces. Replace the example path with the real project location.

### 5. Create the private environment file

```powershell
Copy-Item .env.example .env
```

Explanation: `Copy-Item` copies the non-secret template `.env.example` to `.env`. The real `.env` file is listed in `.gitignore`, so it should not be committed.

```powershell
notepad .env
```

Explanation: this opens `.env` in Notepad. Replace placeholder database passwords, `JWT_SECRET_KEY`, `AUTH_BOOTSTRAP_ADMIN_PASSWORD`, and `AUTH_BOOTSTRAP_ANALYST_PASSWORD` with independent long random values. The JWT secret must contain at least 32 characters. For offline testing, keep `GEMINI_MOCK_MODE=true` and leave `GEMINI_API_KEY` empty. Before live Gemini verification, paste your private Gemini Developer API key as the value of `GEMINI_API_KEY` and set `GEMINI_MOCK_MODE=false`. Save and close Notepad. Never paste secret values into Python files, commands, chat, screenshots, Git commits, or public issue reports.

For a disposable local capstone database, you may intentionally set `MYSQL_USER=root` if that is your local requirement. For a safer normal setup, leave `MYSQL_USER=fintrust_app` and use a different strong password for the application account and root account.

If you want PowerShell to generate a strong random password, run:

```powershell
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
[Convert]::ToBase64String($bytes)
```

Explanation: the first command allocates 32 bytes. The second fills them using the operating system’s cryptographic random-number generator. The third converts them to printable Base64 text. Run the three commands again to generate a second, different password. Copy the generated values into `.env`, then remove the temporary variable:

```powershell
Remove-Variable bytes
```

Explanation: this removes the variable from the current PowerShell session after you finish copying the generated values.

### 6. Create a Python virtual environment

```powershell
py -3.11 -m venv .venv
```

Explanation: `-m venv` runs Python’s built-in virtual-environment module. `.venv` is the folder that will contain an isolated Python interpreter and project dependencies.

```powershell
.\.venv\Scripts\Activate.ps1
```

Explanation: this activates the virtual environment in the current PowerShell window. After activation, `python` and `pip` refer to the isolated environment rather than system Python.

If PowerShell says script execution is disabled, run:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

Explanation: this permits local scripts and signed downloaded scripts for only your user account. It does not change system-wide policy. Then run the activation command again.

### 7. Install dependencies

Upgrade the packaging tools first:

```powershell
python -m pip install --upgrade pip setuptools wheel
```

Explanation: `python -m pip` means “run pip using the currently active Python.” `--upgrade` updates `pip`, `setuptools`, and `wheel`, which are used to download and install packages.

For normal development, install the direct pinned dependencies:

```powershell
python -m pip install -r requirements.txt
```

Explanation: `-r` means “read a requirements file.” Pip installs the exact direct dependency versions and resolves compatible transitive dependencies.

For the most reproducible installation, use the lock file instead:

```powershell
python -m pip install --require-hashes -r requirements-lock.txt
```

Explanation: this installs exact transitive dependency versions and verifies package cryptographic hashes. `--require-hashes` prevents pip from silently installing an unverified package. Use either this command or the previous `requirements.txt` command; you do not need both for the same fresh environment.

### 8. Start MySQL 8 in Docker

```powershell
docker compose up -d mysql
```

Explanation: `docker compose` reads `docker-compose.yml` in the current folder. `up` creates and starts the service. `-d` means detached mode, so the database keeps running in the background. `mysql` is the service name defined in the Compose file.

```powershell
docker compose ps
```

Explanation: this lists the Compose containers. Wait until the MySQL status includes `healthy`. The first startup can take longer because Docker downloads the image and initializes the persistent database volume.

If startup fails, inspect recent logs:

```powershell
docker compose logs --tail 100 mysql
```

Explanation: `logs` displays container output. `--tail 100` limits output to the last 100 lines, and `mysql` selects only the database service.

### 9. Initialize the schema and insert the fictional seed data

```powershell
python scripts\init_db.py --seed
```

Explanation: `python` starts the active virtual-environment interpreter. `scripts\init_db.py` is the executable initialization script. `--seed` tells it to create missing tables and then insert the fictional training dataset. The script prints JSON describing the result.

The command is safe to repeat. Existing rows are found by stable identifiers, so duplicate cases, transactions, policies, reports, and audit entries are not inserted. If you only want schema creation without data, run:

```powershell
python scripts\init_db.py
```

Explanation: omitting `--seed` initializes missing tables but does not insert the training case.

### 10. Verify the database

```powershell
python scripts\verify_db.py
```

Explanation: this executable Python verification script connects through the same SQLAlchemy engine as the application. It checks that all twelve required tables exist, counts rows, follows the important relationships, validates the seeded facts, and confirms that the fictional policy chunk metadata and JSON embeddings are present.

A successful result ends with fields equivalent to:

```json
{
  "errors": [],
  "verified": true
}
```

PowerShell also sets the process exit code to zero when verification succeeds. A nonzero exit code means at least one verification check failed; inspect the `errors` array in the JSON output.

Expected seed row counts are:

| Table | Expected minimum count |
|---|---:|
| `users` | 1 |
| `cases` | 1 |
| `transactions` | 1 |
| `devices` | 1 |
| `customer_history` | 1 |
| `policies` | 1 |
| `policy_chunks` | 3 |
| `evidence_records` | 4 |
| `investigation_reports` | 1 |
| `analyst_decisions` | 1 |
| `audit_logs` | 3 |
| `agent_runs` | 1 |

### 11. Ingest the fictional banking policy in mock mode

```powershell
python scripts\ingest_policy.py --mock --force
```

Explanation: `scripts\ingest_policy.py` reads `data\policies\FICTIONAL_SAMPLE_BANKING_POLICY.md`, splits it into labelled sections/chunks, creates the policy row, creates policy-chunk rows, and stores embeddings in MySQL. `--mock` uses deterministic local test vectors, so the command does not call Google or require an API key. `--force` replaces chunks for the same document/version if you run the command again, making the demonstration repeatable. The file is fictional training material and is not represented as a real bank policy.

For live Gemini embeddings, first configure a valid `GEMINI_API_KEY` in `.env`, then run:

```powershell
python scripts\ingest_policy.py --live --force
```

Explanation: `--live` overrides mock mode for this command, calls the configured Google embedding model, and stores real model-generated vectors plus embedding metadata. Do not evaluate real semantic retrieval quality using mock vectors; mock vectors are only test fixtures.

To embed every active policy that lacks a compatible embedding, run:

```powershell
python scripts\ingest_policy.py --live --embed-all-policies
```

Explanation: `--embed-all-policies` scans existing active policy chunks and generates missing embeddings. This is useful for the initial three seeded policy chunks as well as the larger fictional sample policy.

### 12. Run deterministic Gemini and RAG tests

```powershell
python scripts\test_gemini_rag.py
```

Explanation: this test script forcibly enables mock mode for the test process, so it does not make network calls even if `.env` contains a key. It verifies SDK method availability, structured complaint extraction, prompt-injection defenses, source-support checks that clear unsupported extracted facts, timeout and bounded-retry handling, ingestion, embedding metadata, retrieval, citation validation, abstention, fabricated-citation rejection, and the absence of authorization-decision output fields. It creates a clearly labelled `MOCK-TEST-2026.1` policy copy, tests it, and marks that test copy inactive afterward so it does not pollute normal retrieval.

A successful result includes:

```json
{
  "all_tests_passed": true
}
```

Explanation: `all_tests_passed` is a concise machine-readable final result. Review the nested fields if a test fails. Do not treat warning-only demonstrations, such as deliberately invalid mock citations, as real application errors; the test intentionally creates those situations to verify defensive behavior.

### 13. Optionally verify live Gemini connectivity

Perform this step only after placing a valid private key in `.env` and setting `GEMINI_MOCK_MODE=false`.

```powershell
python scripts\check_gemini_live.py
```

Explanation: this is a small live smoke test. It creates a Google GenAI client, performs one structured complaint-extraction request, checks that important normalized facts match the complaint, performs one embedding request, verifies vector dimensions, and prints only metadata. It prints only the Boolean `api_key_configured` status, never the actual secret value.

The live test normally reports information equivalent to:

```json
{
  "generation_model": "gemini-3.8-flash",
  "embedding_model": "gemini-embedding-001",
  "mock_mode": false,
  "api_key_configured": true,
  "generation_check": {
    "passed": true,
    "fact_checks": {
      "customer_id": true,
      "reported_location": true,
      "transaction_reference": true,
      "amount": true,
      "currency": true,
      "transaction_location": true,
      "device_status": true,
      "authentication_status": true,
      "location_contradiction": true
    }
  },
  "embedding_check": {
    "passed": true,
    "dimensions": 256
  },
  "live_checks_passed": true
}
```

Explanation: `api_key_configured` is a Boolean status. The real key must never appear in terminal output or committed files; only the configured/missing status is printed.

### 14. Run the pytest agent, tool, and orchestration test suite

```powershell
python -m pytest -q
```

Explanation: `pytest` is the test runner. `-q` means quiet output. `pytest.ini` restricts default collection to the `tests` folder, so the standalone script `scripts\test_gemini_rag.py` is not accidentally collected as a pytest module. The tests use synthetic case `BFS-FRD-1001`, mock Gemini mode, and deterministic mock embeddings; they do not call the live Gemini API.

The suite verifies database connectivity/relationships, API validation, JWT authentication, role authorization, deterministic Gemini extraction, unsupported-fact defenses, read-only evidence preservation, missing-evidence behavior, customer history, risk indicators without verdicts, policy citations and abstention, fabricated-citation rejection, normalized reporting, mandatory human review, human-decision authorization, rationale recording, append-only audit creation, idempotent matching decision references, decision-reference conflict rejection, deterministic LangGraph/ADK normalized parity, LangGraph MySQL checkpoint persistence and advancement, unauthorized-resume rejection, case-mismatch rejection, repeat-resume rejection, durable recording for consequential decisions, SQL-injection resistance, output-encoding checks, database-outage redaction, scenario behavior, frontend API integration, Streamlit screen rendering, and the absence of autonomous refunds, freezes, or final AI fraud verdicts.

The one normal-suite skip is intentional: `tests/live/test_gemini_live.py` is skipped unless `FINTRUST_RUN_LIVE_GEMINI_TESTS=1` is explicitly set. Live tests are not required for the deterministic suite.

A successful result resembles:

```text
101 passed, 1 skipped
```

The exact duration and test count can change as the project grows.

### 15. Demonstrate the six-agent workflow

```powershell
python scripts\demo_agents.py
```

Explanation: this runs the complete six-agent workflow against synthetic case `BFS-FRD-1001` in deterministic mock mode. It temporarily activates a clearly labelled mock policy copy for offline retrieval and deactivates that copy afterward. It prints compact JSON showing extracted facts, preserved transaction/device/evidence IDs and timestamps, observed risk indicators, policy citations, the normalized review route, and human-review validation.

By default the human-review decision is validated but **not inserted**. To intentionally demonstrate the write path, explicitly opt in:

```powershell
python scripts\demo_agents.py --record-human-review
```

Explanation: `--record-human-review` inserts the deterministic synthetic analyst decision `DEC-BFS-FRD-1001-HUMAN-REVIEW-DEMO` and an append-only audit entry after validation. Re-running it is idempotent because the same decision reference is reported as already recorded rather than duplicated. Do not use this flag if you only want a read-only demonstration.

For a live Gemini demonstration after configuring the key and live embeddings, run:

```powershell
python scripts\demo_agents.py --live
```

Explanation: `--live` uses the configured Gemini generation and embedding models rather than deterministic mock mode. Live output can vary because it depends on the current model response and the embeddings stored in MySQL.

### 16. Demonstrate the independent orchestration frameworks

```powershell
python scripts\demo_orchestration.py
```

Explanation: this runs both independent implementations against synthetic case `BFS-FRD-1001` in deterministic mock mode. It first runs LangGraph and Google ADK to the human-review boundary, compares their normalized evidence/report facts, demonstrates rejection of an unauthorized analyst, and then demonstrates validated completion using a non-consequential synthetic decision in validation-only mode. The command forces mock mode for this process and does not call live Gemini.

To exercise only one framework, run either:

```powershell
python scripts\demo_orchestration.py --framework langgraph
```

or:

```powershell
python scripts\demo_orchestration.py --framework adk
```

Explanation: `--framework` selects the independent runtime. Use `langgraph` or `adk` exactly; any other value is rejected.

To intentionally persist the synthetic non-consequential human decision and audit entry, explicitly opt in:

```powershell
python scripts\demo_orchestration.py --record-human-review
```

Explanation: without this flag, the valid human action is validation-only and no new decision row is inserted. With the flag, the application records `more_information_required` after analyst validation. Re-running it is idempotent because the stable demonstration decision reference is reported as already recorded rather than duplicated. Consequential decisions such as `fraud_confirmed` are never allowed through validation-only orchestration completion.

A successful both-framework demonstration includes:

- initial status `awaiting_human_review` for both frameworks
- normalized parity `matches: true` with empty mismatches
- unauthorized resume status `failed` and `resume_attempt_rejected: true`
- validated resume status `completed`
- `autonomous_decision_made: false`
- `final_fraud_verdict: null`
- the four seeded evidence references `EVD-BFS-FRD-1001-001` through `EVD-BFS-FRD-1001-004`

### 17. Run the FastAPI server

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Explanation: `uvicorn` is the ASGI web server. `app.main:app` means “open the `app` package, then the `main.py` module, and use the variable named `app`.” `--reload` restarts the server when Python files change during development. `--host 127.0.0.1` listens only on your own computer. `--port 8000` selects TCP port 8000.

On startup, because `AUTO_CREATE_TABLES=true` in the local environment file, the application creates any missing schema tables. It does not automatically insert seed data; use the initialization command in step 9 for seeding. If the two bootstrap password variables are configured, startup also creates or updates the local `demo.admin` login and the password hash for seeded `demo.fraud.analyst`. Password values are never logged. Leave this window open while using the API.

### 18. Test the health endpoint

Open a second PowerShell window, activate the virtual environment again if needed, and run:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" | ConvertTo-Json -Depth 6
```

Explanation: `Invoke-RestMethod` sends an HTTP GET request and parses the JSON response. The pipe (`|`) passes that response to `ConvertTo-Json`, and `-Depth 6` prints nested objects such as the database health result.

A healthy response has HTTP status 200 and resembles:

```json
{
  "status": "healthy",
  "service": "FinTrust Bank Fraud Investigation",
  "version": "0.1.0",
  "database": {
    "status": "healthy",
    "database": "fintrust_fraud",
    "latency_ms": 2.5
  }
}
```

You can also test process liveness independently of the database:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health/live"
```

Explanation: this endpoint proves that the FastAPI process is running even if the database is temporarily unavailable.

And test explicit database readiness:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health/ready"
```

Explanation: readiness means the application can execute a real `SELECT 1` database query through the connection pool.

### 19. Open interactive API documentation

```powershell
Start-Process "http://127.0.0.1:8000/docs"
```

Explanation: `Start-Process` opens the URL in your default browser. FastAPI generates this Swagger documentation page from the application’s routes and type annotations. It now includes authentication, case, dashboard, investigation, report, human-review, monitoring, comparison, audit, administration, and health routes. The audit routes intentionally remain read-only; there are no audit update or delete endpoints.

### 20. Run the Streamlit investigation portal

Keep the FastAPI window open. Open another PowerShell window, activate the same virtual environment, move to the project directory, and run:

```powershell
python -m streamlit run frontend\streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

Explanation: Streamlit starts a second local web application. It is intentionally separate from FastAPI. `frontend\streamlit_app.py` is the browser entrypoint, `--server.address 127.0.0.1` listens only on your computer, and `--server.port 8501` selects the conventional local Streamlit port.

Open:

```powershell
Start-Process "http://127.0.0.1:8501"
```

Sign in as `demo.fraud.analyst` using the private `AUTH_BOOTSTRAP_ANALYST_PASSWORD` value from your local `.env`. Do not paste that value into source code, screenshots, or public notes. To inspect administration, sign out and sign in with `AUTH_BOOTSTRAP_ADMIN_USERNAME` and the private administrator bootstrap password. The administrator can manage users but intentionally cannot submit analyst review decisions.

If FastAPI is running on a different host or port, set this environment variable before starting Streamlit:

```powershell
$env:FINTRUST_API_BASE_URL = "http://127.0.0.1:8000"
python -m streamlit run frontend\streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

Explanation: the portal reads `FINTRUST_API_BASE_URL` when the Streamlit process starts. It does not read MySQL credentials and has no direct database connection.

### 21. Exercise the reference investigation in the portal

1. Open **Case Management** and select `BFS-FRD-1001`. This is the clearly labelled synthetic capstone fixture.
2. Open **Investigation Workspace**. The seeded complaint narrative and transaction reference `TXN-98765` are loaded from the backend case record.
3. Select **LangGraph** or **Google ADK** and choose **Execute Investigation**.
4. Inspect the six agent sections, evidence references, missing evidence, citations, priority, route, trace, and pending human-review status.
5. Open **Evidence Viewer**, **Policy RAG**, **Investigation Report**, **Agent Monitoring**, and **Framework Comparison** to inspect the persisted results.
6. As the analyst, open **Human Review**, choose approve/reject proposed route, enter a rationale of at least 20 meaningful characters, explicitly confirm the human provenance checkbox, and submit.
7. Open **Audit History** and verify the recorded audit event. Audit rows have no API update/delete operation.

For framework comparison, execute both runtimes for the same case/input. Neither framework invokes the other; the comparison endpoint compares their independently persisted normalized facts.

### 22. Run frontend smoke and live integration checks

Deterministic UI smoke tests use Streamlit's `AppTest` and mocked API responses, so they do not need a running backend or Gemini:

```powershell
python -m pytest tests\test_frontend_smoke.py -q
```

The live integration render check requires MySQL, seed data, and a running FastAPI server. It logs in using private bootstrap environment variables, renders every portal screen against the real API, and prints no password or token:

```powershell
python scripts\test_frontend_live.py
```

This live render check intentionally does not submit a human review or create/update users because those operations alter persistent records. Those write paths are covered separately by the backend integration tests.

## How to inspect the seeded data

### Option A: use the executable verification script

Run:

```powershell
python scripts\verify_db.py
```

Explanation: this is the simplest inspection method because it prints table counts, the case relationship summary, transaction facts, customer history, and policy chunk metadata as formatted JSON.

### Option B: use the provided SQL queries interactively

Open the file:

```powershell
notepad scripts\verify_db.sql
```

Explanation: the file contains commented SQL queries for table counts, columns, constraints, foreign keys, indexes, case relationships, transaction/device facts, customer history, policy metadata, evidence, reports, decisions, agent runs, and audit events.

Start the MySQL client inside the running container:

```powershell
docker compose exec mysql mysql -u fintrust_app -p fintrust_fraud
```

Explanation: `docker compose exec` runs a command inside the running container. The inner `mysql` program is the MySQL client. `-u fintrust_app` selects the application user. `-p` intentionally has no password beside it, so MySQL prompts you instead of placing the password in shell history. `fintrust_fraud` is the database to open. Type the password you placed in `.env`, then press Enter.

If you intentionally configured `MYSQL_USER=root` for a disposable local capstone database, use this instead:

```powershell
docker compose exec mysql mysql -u root -p fintrust_fraud
```

Explanation: this is the same client command, but it authenticates as the root account. Do not use root for shared or production systems.

After reaching the `mysql>` prompt, paste selected queries from `scripts\verify_db.sql`. Useful examples are shown below.

List tables:

```sql
SHOW TABLES;
```

Inspect the synthetic case and relationship counts:

```sql
SELECT
    c.case_number,
    c.customer_id,
    c.customer_reported_location,
    COUNT(DISTINCT t.id) AS transaction_count,
    COUNT(DISTINCT e.id) AS evidence_count,
    COUNT(DISTINCT r.id) AS report_count,
    COUNT(DISTINCT d.id) AS decision_count,
    COUNT(DISTINCT ar.id) AS agent_run_count,
    COUNT(DISTINCT al.id) AS audit_count
FROM cases AS c
LEFT JOIN transactions AS t ON t.case_id = c.id
LEFT JOIN evidence_records AS e ON e.case_id = c.id
LEFT JOIN investigation_reports AS r ON r.case_id = c.id
LEFT JOIN analyst_decisions AS d ON d.case_id = c.id
LEFT JOIN agent_runs AS ar ON ar.case_id = c.id
LEFT JOIN audit_logs AS al ON al.case_id = c.id
WHERE c.case_number = 'BFS-FRD-1001'
GROUP BY c.id, c.case_number, c.customer_id, c.customer_reported_location;
```

Explanation: each `LEFT JOIN` connects a child table to the central case. `COUNT(DISTINCT ...)` prevents multiplication of counts when several child tables are joined at once.

Inspect the transaction and device facts:

```sql
SELECT
    t.transaction_reference,
    t.amount,
    t.currency,
    t.transaction_location,
    t.authentication_status,
    d.is_recognized AS device_is_recognized
FROM transactions AS t
LEFT JOIN devices AS d ON d.id = t.device_id
WHERE t.transaction_reference = 'TXN-98765';
```

Explanation: this confirms the INR amount, Mumbai transaction-associated location, unconfirmed authentication state, and unrecognized device state.

Inspect policy document and chunk metadata:

```sql
SELECT
    p.document_name,
    p.version,
    pc.chunk_index,
    pc.section,
    JSON_LENGTH(pc.embedding) AS embedding_dimensions,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.document_name')) AS metadata_document_name,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.version')) AS metadata_version,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.section')) AS metadata_section,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.embedding_model')) AS embedding_model,
    JSON_UNQUOTE(JSON_EXTRACT(pc.chunk_metadata, '$.mock_embedding')) AS mock_embedding
FROM policies AS p
JOIN policy_chunks AS pc ON pc.policy_id = p.id
ORDER BY p.document_name, p.version, pc.chunk_index;
```

Explanation: `JSON_EXTRACT` reads a value inside a JSON column. `JSON_UNQUOTE` removes JSON quotation marks around a string. `JSON_LENGTH` counts elements in the small demonstration embedding array. The embedding-model and mock flags help you distinguish deterministic test vectors from real Google Gemini embeddings.

Inspect audit entries without modifying them:

```sql
SELECT
    audit_reference,
    actor_type,
    action,
    entity_type,
    entity_id,
    created_at
FROM audit_logs
ORDER BY created_at, id;
```

Explanation: this reads the append-only event history. There are intentionally no provided API routes or application helpers for updating or deleting these entries.

Leave the MySQL prompt:

```sql
EXIT;
```

### Option C: inspect table definitions

After connecting with the MySQL client, run:

```sql
DESCRIBE cases;
SHOW CREATE TABLE transactions\G
SELECT CONSTRAINT_NAME, CONSTRAINT_TYPE
FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
WHERE TABLE_SCHEMA = DATABASE()
ORDER BY TABLE_NAME, CONSTRAINT_TYPE;
```

Explanation: `DESCRIBE` shows columns and nullability. `SHOW CREATE TABLE` shows the full table DDL; `\G` formats it vertically in the MySQL client. The final query reads MySQL metadata about primary key, foreign key, unique, and check constraints.

## Additional verification commands

Compile-check all Python files:

```powershell
python -m compileall app frontend scripts tests
```

Explanation: Python parses and byte-compiles every file under `app`, `frontend`, `scripts`, and `tests`. Syntax errors are reported without needing to connect to the database.

Inspect the effective Docker Compose configuration:

```powershell
docker compose config
```

Explanation: Compose merges the YAML file with `.env` values and prints the final configuration. Because output can include sensitive environment values, do not paste it into public chat or issue trackers.

## Stop the application

In the FastAPI terminal and in the separate Streamlit terminal, press:

```powershell
Ctrl+C
```

Explanation: this sends an interrupt signal to each foreground Uvicorn/Streamlit process so it can shut down cleanly. The two web processes are independent; closing one does not automatically close the other.

Stop MySQL while preserving its data:

```powershell
docker compose down
```

Explanation: this stops and removes the Compose container and network. It does **not** remove the named `fintrust_mysql_data` volume, so database rows remain available the next time you run `docker compose up -d mysql`.

Do **not** run the following unless you intentionally want to erase all local database data:

```powershell
docker compose down -v
```

Explanation: `-v` also removes the persistent volume. This is destructive because all rows in the local MySQL database are permanently deleted.

## Troubleshooting

### Port 3306 is already in use

Another MySQL server may already use port 3306. In `.env`, change:

```text
MYSQL_PORT=3307
```

Then recreate the container:

```powershell
docker compose up -d --force-recreate mysql
```

Explanation: `--force-recreate` replaces the old container so the changed published port takes effect. The application also reads `MYSQL_PORT`, so it will connect to 3307 automatically.

### Access denied after changing passwords

MySQL container images initialize users only when a data volume is first created. Changing `MYSQL_PASSWORD` later does not automatically update an existing initialized database. Either change the password inside MySQL properly or intentionally reset the volume after backing up anything important. Do not use `docker compose down -v` unless data loss is acceptable.

### `.env` changes do not appear in the API or scripts

Stop Uvicorn with `Ctrl+C` and start it again. Pydantic Settings reads `.env` when each Python process starts. Run `scripts\init_db.py` or `scripts\verify_db.py` again after correcting the file.

### Docker commands cannot connect to the Docker engine

Start Docker Desktop and wait until its engine is fully running. Then repeat:

```powershell
docker compose ps
```

Explanation: this confirms whether the Docker client can communicate with the Docker engine and whether the Compose container exists.

### Gemini live checks report a missing key or mock mode

Open `.env` in Notepad and confirm that `GEMINI_API_KEY` has a value and `GEMINI_MOCK_MODE=false`. Save the file, close any running Python server or test process, and run the command again. Pydantic Settings reads `.env` only when each Python process starts. Do not paste the key into a command or terminal output.

### Gemini returns a quota, permission, or rate-limit error

Confirm that the key is valid, the Gemini Developer API is available for the Google account/project, and the account has remaining quota. For HTTP 429 or transient 5xx errors, the service already uses bounded retries. If the quota is exhausted, retry later or use a properly configured key/project. Do not bypass provider safety, quota, billing, or access controls.

### Retrieval quality appears poor after switching modes

Mock embeddings and real Gemini embeddings are different vector spaces. Re-ingest active policies in live mode after configuring the real key:

```powershell
python scripts\ingest_policy.py --live --force
python scripts\ingest_policy.py --live --embed-all-policies
```

Explanation: this replaces the sample policy chunks with live embeddings and fills compatible missing embeddings for other active policies. The retriever intentionally skips incompatible mock/live vectors rather than mixing them.

### Pytest cannot connect to MySQL or cannot find BFS-FRD-1001

Start MySQL and initialize the deterministic seed first:

```powershell
docker compose up -d mysql
python scripts\init_db.py --seed
```

Then run the tests again:

```powershell
python -m pytest -q
```

Explanation: the agent tests are integration tests against the synthetic MySQL dataset. They use mock Gemini mode, so they do not need a live Gemini key, but they do need the Dockerized database and seed rows.

### Streamlit cannot connect to FastAPI

Confirm that FastAPI is still running at `http://127.0.0.1:8000` and that `/health` returns HTTP 200. If you changed the API port, set `FINTRUST_API_BASE_URL` in the Streamlit terminal before starting Streamlit, then restart Streamlit. The portal intentionally has no direct MySQL fallback, so it cannot operate while the API is unavailable.

### Streamlit login succeeds but a screen shows access denied

Check which role you used. Only an active analyst can submit human review; only an administrator can open user administration successfully. This separation is deliberate. The backend revalidates the JWT role even if browser navigation state is manipulated.

### Analyst login fails after reseeding

Use the current seed and application code. An earlier development seed implementation could overwrite the analyst bootstrap password hash with `NULL` when reseeding. That defect has been corrected so reseeding preserves the existing hash. If an older database was already affected, restart FastAPI or call the startup provisioning path again after configuring `AUTH_BOOTSTRAP_ANALYST_PASSWORD`; never print or commit that password.

### Verification reports missing tables

Run initialization again:

```powershell
python scripts\init_db.py --seed
```

Then repeat:

```powershell
python scripts\verify_db.py
```

If errors remain, inspect the JSON `errors` array rather than guessing. Do not delete the persistent volume unless you intentionally accept complete local data loss.

## Local verification result

This repository was verified on Linux using Python 3.12.3, Docker, Compose v2, and MySQL 8.0.42. Port 3306 was already occupied there, so the local `.env` used published port 3307. The implementation passed these checks:

- all twelve required tables existed
- the earlier seven-table schema was preserved under `legacy_*` names rather than deleted
- the seed completed and re-running it did not create duplicate rows
- the original seed artifacts for case `BFS-FRD-1001` contained one transaction, four evidence records, one report, one analyst decision, one agent run, and three audit entries; later human-review demonstrations may add separate clearly referenced decisions/audit entries
- transaction `TXN-98765` had amount `45000.0000` INR, location Mumbai, unrecognized device state, and `not_confirmed` authentication
- fictional policy chunks preserved document name, version, section, metadata, embedding model, mock/live flag, and JSON embedding arrays
- ORM relationship loading was verified across the case object graph
- an attempted ORM update to an audit row was blocked by `AppendOnlyAuditError`
- every statement in `scripts\verify_db.sql` executed successfully
- `/health`, `/health/live`, and `/health/ready` returned HTTP 200
- the installed `google-genai` package exposed the verified `client.models.generate_content` and `client.models.embed_content` methods used by the services
- the deterministic offline suite reported `all_tests_passed: true` for extraction validation, unsupported-fact clearing, prompt-injection warnings, timeout recovery, bounded retries, non-retryable client errors, empty responses, ingestion, embedding metadata, cosine retrieval, citations, abstention, fabricated-citation rejection, and authorization-schema defenses
- the mock-test-only policy copy was deactivated after tests so normal retrieval continued using the active fictional training policies
- live complaint extraction succeeded with `gemini-3.8-flash`; all smoke-test fact checks passed for customer `CUST-1024`, transaction `TXN-98765`, INR 45000, Bengaluru/Mumbai, unrecognized device, unconfirmed authentication, and the location contradiction
- live embedding generation succeeded with `gemini-embedding-001` and returned finite 256-dimensional vectors
- live ingestion embedded the fictional policy corpus during verification; the final normal retrieval corpus contains eight active live-embedded chunks, while the five mock-test-only chunks are inactive
- the live smoke test reported `live_checks_passed: true` without printing the API key value
- the hash-pinned lock file was regenerated for the final dependency set, including `streamlit==1.67.0`, `PyJWT==2.15.1`, `pytest==9.2.0`, and `cryptography==51.0.1`; its `uvloop` entry carries a non-Windows environment marker because `uvloop` is not a Windows dependency; a final `pip install --dry-run --require-hashes -r requirements-lock.txt` validation exited 0 and the 95 locked package entries exactly matched the installed environment
- the final pytest suite reported `101 passed, 1 skipped in 48.60s` with 102 tests collected; the intentional skip is the opt-in live Gemini smoke test. Coverage includes database connectivity/relationships, API validation, JWT/RBAC, deterministic and injected-client Gemini behavior, extraction schema defenses, read-only evidence tools, customer history, policy RAG/citations/abstention/fabricated-citation rejection, all six agents, LangGraph execution and MySQL checkpoint advancement, Google ADK execution, deterministic runtime parity, mandatory human approval, unauthorized approval rejection, duplicate decision prevention, audit append-only controls, no autonomous refunds/freezes/final verdicts, SQL-injection resistance, output encoding, database-outage redaction, scenario behavior, frontend API integration, and Streamlit screen rendering
- the six-agent mock demonstration completed for `BFS-FRD-1001` with transaction `TXN-98765`, four preserved evidence records, five observed risk indicators, two validated mock policy citations, route `enhanced_human_review`, `human_review_required: true`, and `final_fraud_verdict: null`
- the demonstration's no-invented-evidence checks all passed: transaction IDs preserved, evidence IDs preserved, citations limited to retrieved chunks, no final verdict, and mandatory human review
- the optional human-review write path was explicitly exercised separately; it recorded rationale and audit metadata only after authorized human-decision validation, and repeating the same decision reference did not create a duplicate
- Python compilation with `compileall` passed for `app`, `frontend`, `scripts`, and `tests`
- both orchestration frameworks initially returned `awaiting_human_review` for `BFS-FRD-1001`, preserved all four evidence references, used route `enhanced_human_review`, priority `critical`, `human_review_required: true`, and `final_fraud_verdict: null`
- deterministic normalized LangGraph/ADK parity reported `matches: true` with no mismatches for case ID, indicators, missing evidence, evidence references, policy citations, priority, route, and human-review requirements
- LangGraph wrote MySQL-backed checkpoint rows and completed only through `human_review_gate` followed by `finalize_investigation` after validated human review
- Google ADK used the non-deprecated `Workflow` API, reached its explicit human-review boundary, and completed at the application layer only after validated human review
- unauthorized analyst resume attempts were rejected in both frameworks with `resume_attempt_rejected: true`, no autonomous decision, and no workflow completion
- case-mismatched resume attempts, repeated resume after completion, and validation-only consequential decisions were rejected before any new analyst decision row was recorded
- successful orchestration completion responses contained empty error lists; stale errors from earlier rejected resume attempts were not carried forward
- the executable orchestration demonstration completed with normalized parity `matches: true`, unauthorized-resume rejection, validated completion in both frameworks, and no live Gemini calls
- the FastAPI/OpenAPI application exposed all required routes: login, current identity, case creation/list/detail, investigation, report, review, case audit, dashboard, agent-run monitoring, orchestration comparison, user administration, and health
- unauthenticated protected-route requests returned HTTP 401, invalid credentials returned HTTP 401 with a generic message, cross-role review access returned HTTP 403, duplicate case/review conflicts returned HTTP 409, malformed requests returned HTTP 422, missing resources returned HTTP 404, and audit mutation methods returned HTTP 405
- the live Uvicorn smoke test returned HTTP 200 for `/health`, reported a healthy database, and completed analyst login with a bearer token while exposing no password or password-hash field
- the API integration tests verified both `langgraph` and `adk` runtime selection, normalized report retrieval before and after human review, duplicate-review rejection, append-only audit access, and the fixed-window rate limiter
- `pip check` reported no broken requirements after the final dependency remediation
- the portal source was scanned for direct SQLAlchemy/PyMySQL/MySQL connection usage and secret/password-hash references; none were present in `frontend/`
- the seeded `BFS-FRD-1001` case exposed the persistent complaint narrative and `TXN-98765` reported transaction reference through the API, and reseeding no longer overwrites an existing bootstrap password hash
- Streamlit started successfully at `http://127.0.0.1:8501` and returned HTTP 200 while FastAPI simultaneously returned healthy database status at `http://127.0.0.1:8000`
- the live AppTest integration script `scripts/test_frontend_live.py` passed all 13 portal screens against the real FastAPI service: dashboard, complaint registration, case management, case details, workspace, evidence, policy RAG, report, human review, monitoring, audit, framework comparison, and administration; it printed no password or token
- the deterministic Streamlit smoke suite passed all 14 tests using mocked API responses, including role-restricted administration visibility
- table rendering was rechecked after normalizing mixed-type values; the previous Arrow mixed-type conversion warnings no longer appeared in the live screen-render output
- a source-tree scan found no occurrence of the local Gemini key, database passwords, JWT secret, or bootstrap passwords outside the gitignored `.env` file
- a fresh temporary MySQL schema was created with SQLAlchemy `create_all` successfully and then removed, verifying first-time schema creation is not dependent on pre-existing tables
- the final Streamlit live integration script passed all 13 screens after the Agent Execution Monitoring historical-error display was corrected
- the final dependency vulnerability scan showed that the previously fixable cryptography, PyJWT, and pytest findings were remediated; `orjson==3.13.0` still has four upstream advisories with no fixed release and is a documented production blocker because it is a transitive requirement of `langgraph-checkpoint-mysql`
