# LangGraph and Google ADK Framework Comparison

This document compares the two independent orchestration implementations in the FinTrust Bank Fraud Investigation capstone.

## 1. Implementation inventory

| Area | LangGraph implementation | Google ADK implementation |
|---|---|---|
| Main files | `app/orchestration/langgraph_flow.py` | `app/orchestration/adk_flow.py`, `app/orchestration/adk/` |
| Framework/package | `langgraph==1.2.25` | `google-adk==2.16.1` |
| Native execution model | `StateGraph` with typed state, explicit nodes, edges, conditional failure routing, interrupts, and `Command(resume=...)` | `Workflow` with custom `Agent` subclasses, `Runner`, ADK session state, and `EventActions(state_delta=...)` |
| Native persistence | MySQL-backed checkpoints through `langgraph-checkpoint-mysql==3.0.0` | `InMemorySessionService` in the current implementation |
| Framework human gate | Native `interrupt(...)` at `human_review_gate` | Explicit `human_review_boundary_adk_agent` stop; no approval tool/node |
| Resume behavior | Validates application-layer human review, confirms a real pending interrupt, then uses `Command(resume=...)` | Validates application-layer human review and completes after the boundary using the durable boundary record as canonical state |
| Application trace persistence | `agent_runs` row with normalized response, evidence references, trace, status, errors | Same `agent_runs` persistence |
| Independent implementation | Yes; does not invoke ADK | Yes; does not invoke LangGraph |
| Shared contract | `OrchestrationInput`, `OrchestrationResponse`, shared schemas, and `HumanApprovalApplicationService` from `app/orchestration/base.py` | Same shared contract |
| Automated evidence | `tests/test_langgraph_checkpointing.py`, parity/API tests | `tests/test_orchestration_parity.py`, parity/API tests |

## 2. Shared design

The implementations intentionally share only a small framework-independent contract:

- `OrchestrationFramework` values: `langgraph` and `adk`;
- `OrchestrationInput` for case number, customer ID, transaction reference, complaint text, policy question, thread ID, retrieval controls, and metadata;
- `OrchestrationResponse` for typed agent outputs, normalized report, human-review result, evidence references, citations, trace, errors, and execution details;
- `get_orchestrator`, `run_orchestration`, and `resume_orchestration_after_human_review` dispatch functions;
- `HumanApprovalApplicationService`, which centralizes validation/recording of human decisions.

The six business agents and approved read-only tools are shared business logic. This does not make the orchestration implementations the same: graph construction, execution state, human-boundary mechanics, persistence behavior, and resume behavior are framework-specific.

## 3. Detailed behavioral comparison

### 3.1 Initial execution

| Behavior | LangGraph | ADK |
|---|---|---|
| Executes complaint intake | Yes | Yes |
| Executes transaction/device evidence retrieval | Yes | Yes |
| Executes customer-history risk assessment | Yes | Yes |
| Executes policy RAG | Yes | Yes |
| Produces normalized report | Yes | Yes |
| Stops before consequential action | Yes | Yes |
| Initial status | `awaiting_human_review` | `awaiting_human_review` |
| Produces autonomous fraud verdict | No | No |
| Takes refund/freeze action | No | No |

### 3.2 Human-review enforcement

| Control | LangGraph | ADK |
|---|---|---|
| API analyst-only authorization | Yes, when invoked through FastAPI | Yes, when invoked through FastAPI |
| Application-layer analyst validation | Yes | Yes |
| Active database user required | Yes | Yes |
| Analyst/investigator database role required by compliance control | Yes | Yes |
| Case-number mismatch rejection | Yes | Yes |
| Report/case consistency validation | Yes | Yes |
| Human provenance/confirmation required | Yes | Yes |
| Durable recording required for consequential decisions | Yes | Yes |
| Native pending interrupt checked | Yes | Not applicable; durable pending boundary record is checked instead |
| Additional in-graph payload validation | Yes | No equivalent native resume node; boundary design has no approval node |
| Repeat completion rejection | Yes | Yes |

### 3.3 Persistence and recovery

| Property | LangGraph | ADK |
|---|---|---|
| Native workflow state survives process restart | Yes, through MySQL checkpoint tables | No, current ADK session state is in-memory |
| Durable business execution trace | Yes, `agent_runs` | Yes, `agent_runs` |
| Can reconstruct latest boundary state after restart | Yes, using durable persisted response and/or checkpoint state | Partially, using durable `agent_runs` boundary; not native ADK session recovery |
| Uses database-native checkpoint tables | Yes: `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` | No |
| Requires process-local orchestrator continuity for native resume | No for the checkpointed interrupt design | Yes for native ADK session continuity; application-layer completion relies on durable records |

## 4. Parity methodology

`app/orchestration/parity.py` intentionally excludes runtime-specific values and compares deterministic investigation facts:

- case identity;
- observed risk-indicator codes/severities/supporting facts;
- missing evidence and missing information;
- evidence references;
- policy citation document/version/section/chunk identity;
- policy abstention state;
- review priority;
- recommended review route;
- human-review requirement;
- final verdict absence.

Excluded by design:

- timestamps;
- run references;
- checkpoint IDs;
- object identities;
- ADK/LangGraph event implementation details;
- framework-specific internal state representations.

This is the correct parity boundary: it verifies equivalent investigation behavior without requiring two different frameworks to produce identical infrastructure metadata.

## 5. Observed deterministic demonstration result

The executable demonstration was run in deterministic mock mode after the final integration review. Condensed observed output:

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

Full local output was written to `/tmp/fintrust-demo-orchestration.json` during verification; that `/tmp` artifact is environment-specific and is not part of the submission.

## 6. Strengths and trade-offs

### LangGraph strengths

- Explicit typed state graph makes stage order and failure routing visible.
- Native interrupt/resume maps directly to the mandatory human gate.
- MySQL checkpoints provide durable framework-level execution state.
- Checkpoint advancement can be tested directly.

### LangGraph trade-offs

- Additional checkpoint tables and saver compatibility concerns.
- Checkpoint state is operational workflow state, not an audit or authorization mechanism.
- MySQL collation compatibility required a narrow subclass workaround in this project.

### ADK strengths

- Natural agent abstraction using custom `Agent` subclasses.
- `Workflow`/`Runner` provides a clear agentic execution model.
- Session-state deltas make step outputs traceable within ADK.
- The implementation demonstrates that the same business workflow can be represented without importing or invoking LangGraph.

### ADK trade-offs

- Current native session service is in-memory.
- Completion after human review is application-layer completion rather than native durable ADK interrupt resume.
- Durable `agent_runs` evidence should not be misrepresented as ADK-native checkpoint persistence.

## 7. Recommendation for this capstone

Both implementations satisfy the assignment requirement for independent orchestration implementations behind a common interface. For production-like durability and native human-interrupt recovery, LangGraph is stronger in the current implementation. For demonstrating agent-framework portability and ADK orchestration concepts, the ADK implementation is useful but should not be represented as equally durable.

A future production hardening iteration could evaluate ADK `DatabaseSessionService`, an async MySQL driver, migration ownership, native resumability semantics, and framework-specific concurrency controls. That is out of scope for the verified capstone implementation.

## 8. Non-goals for both frameworks

Neither framework is permitted to:

- autonomously approve or reject a consequential fraud outcome;
- issue a final AI fraud verdict;
- approve refunds;
- freeze accounts;
- reverse transactions;
- close cases operationally;
- invent missing transaction/device/policy evidence;
- accept model output as proof of human authorization.

Those controls are architectural requirements, not merely prompt instructions.
