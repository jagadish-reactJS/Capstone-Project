import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import (
    dataframe,
    display_json,
    download_json_button,
    format_datetime,
    page_header,
    render_agent_outputs,
    render_citations,
    render_status,
    select_case,
    show_api_error,
)

REFERENCE_COMPLAINT = (
    "Customer CUST-1024 says they never made transaction TXN-98765 for INR 45000. "
    "The customer-reported location is Bengaluru, while the transaction-associated "
    "location is Mumbai. The device is unrecognized and authentication was not confirmed. "
    "Please investigate missing evidence and provide a policy-grounded report."
)


def _result_key(case_id: int, framework: str) -> str:
    return f"workspace_result_{case_id}_{framework}"


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "AI Investigation Workspace",
        "Execute LangGraph or Google ADK through FastAPI and inspect every agent output.",
    )
    selected = select_case(client, key="workspace_case_selector")
    if selected is None:
        return

    try:
        case = client.get_case(selected["id"])
    except APIClientError as exc:
        show_api_error(exc)
        return

    st.subheader(f"{case['case_number']} · {case['customer_id']}")
    metrics = st.columns(4)
    metrics[0].metric("Priority", str(case["priority"]).title())
    metrics[1].metric("Database ID", case["id"])
    metrics[2].metric("Opened", format_datetime(case.get("opened_at"))[:10])
    metrics[3].metric("Reported location", case.get("customer_reported_location") or "—")
    render_status(case.get("status"), "Case status before execution")

    if case.get("case_number") == "BFS-FRD-1001":
        st.info(
            "BFS-FRD-1001 is the labelled synthetic capstone fixture. "
            "Fixture text is available for demonstration and is not live customer data."
        )
        if st.button("Load labelled synthetic BFS-FRD-1001 fixture"):
            st.session_state[f"workspace_complaint_input_{case['id']}"] = REFERENCE_COMPLAINT
            st.session_state[f"workspace_transaction_input_{case['id']}"] = "TXN-98765"
            st.rerun()

    st.divider()
    st.subheader("Investigation input")
    complaint_default = case.get("complaint_text") or case.get("description") or ""
    transaction_default = case.get("primary_transaction_reference") or ""

    complaint_input_key = f"workspace_complaint_input_{case['id']}"
    transaction_input_key = f"workspace_transaction_input_{case['id']}"
    st.session_state.setdefault(complaint_input_key, complaint_default)
    st.session_state.setdefault(transaction_input_key, transaction_default)

    left, right = st.columns([2, 1])
    with left:
        complaint_text = st.text_area(
            "Complaint narrative sent to Gemini extraction *",
            height=160,
            key=complaint_input_key,
            help="This text is treated as untrusted input by the backend and is never executed as a command.",
        )
    with right:
        framework_label = st.selectbox(
            "Orchestration runtime",
            ["LangGraph", "Google ADK"],
            key=f"workspace_framework_{case['id']}",
            help="Both frameworks implement the same common response schema independently.",
        )
        framework = "langgraph" if framework_label == "LangGraph" else "adk"
        transaction_reference = st.text_input(
            "Transaction reference",
            key=transaction_input_key,
        )
        thread_key = f"workspace_thread_input_{case['id']}_{framework}"
        st.session_state.setdefault(thread_key, f"ui-{case['case_number']}-{framework}")
        thread_id = st.text_input(
            "Stable thread ID",
            key=thread_key,
            help="Reuse the same thread for a coherent workflow boundary; change it only for a new investigation attempt.",
        )
        top_k = st.slider("Policy passages", min_value=1, max_value=10, value=3)
    policy_question = st.text_area(
        "Policy question",
        value=(
            "How should an unrecognized device with authentication not confirmed "
            "be reviewed in this fictional policy?"
        ),
        height=90,
    )

    execute = st.button("Execute Investigation", type="primary", width="stretch")
    if execute:
        if len(complaint_text.strip()) < 10:
            st.error("Complaint narrative must contain at least 10 characters.")
            return
        payload = {
            "framework": framework,
            "complaint_text": complaint_text.strip(),
            "transaction_reference": transaction_reference.strip() or None,
            "policy_question": policy_question.strip(),
            "thread_id": thread_id.strip() or None,
            "top_k": top_k,
        }
        progress = st.progress(0, text="Submitting investigation request to FastAPI…")
        try:
            progress.progress(20, text=f"Running {framework_label}; orchestration is executing synchronously…")
            result = client.investigate(case["id"], payload)
            progress.progress(100, text="Investigation response received from FastAPI.")
            st.session_state[_result_key(case["id"], framework)] = result
            st.session_state.selected_case_id = case["id"]
            if result.get("errors"):
                st.warning("The workflow completed with errors; inspect the agent outputs below.")
            else:
                st.success(f"{framework_label} investigation finished with status: {result['status']}")
        except APIClientError as exc:
            progress.empty()
            show_api_error(exc)
            return

    result = st.session_state.get(_result_key(case["id"], framework))
    if result is None:
        try:
            report_response = client.get_report(case["id"])
        except APIClientError:
            report_response = None
        if report_response and report_response.get("report"):
            st.info(
                "A persisted report already exists for this case. Execute the selected runtime again "
                "or open the Report screen to inspect the stored normalized report."
            )
        else:
            st.info("No workspace execution has been run in this browser session yet.")
        return

    orchestration = result.get("orchestration", {})
    report = orchestration.get("normalized_report") or {}

    st.divider()
    st.subheader("Execution outcome")
    cols = st.columns(5)
    cols[0].metric("Runtime", str(result.get("framework", framework)).upper())
    cols[1].metric("Status", str(result.get("status", "unknown")).replace("_", " "))
    cols[2].metric("Human review required", "Yes" if result.get("human_review_required") else "No")
    cols[3].metric("Autonomous decision", "Yes" if result.get("autonomous_decision_made") else "No")
    cols[4].metric("Evidence refs.", len(result.get("evidence_references") or []))
    render_status(result.get("status"), "Orchestration status")
    if result.get("errors"):
        st.error("; ".join(result["errors"]))
    st.caption(f"Run reference: {result.get('run_reference')} · Report reference: {result.get('report_reference') or 'not generated'}")

    if report:
        route_cols = st.columns(3)
        route_cols[0].metric("Review priority", str(report.get("review_priority", "—")).replace("_", " ").title())
        route_cols[1].metric("Recommended route", str(report.get("recommended_review_route", "—")).replace("_", " ").title())
        route_cols[2].metric("Pending human review", "Yes" if report.get("human_review_required") else "No")

    tabs = st.tabs(["Six agents", "Evidence", "Missing evidence", "Policy citations", "Execution trace", "Raw response"])
    with tabs[0]:
        render_agent_outputs(orchestration)
    with tabs[1]:
        st.markdown("**Observed evidence references**")
        dataframe(
            [{"Evidence reference": item} for item in result.get("evidence_references") or []],
            empty_message="No evidence references were returned.",
        )
        st.markdown("**Database identifiers preserved in normalized report**")
        ids = report.get("observed_database_ids") or {}
        dataframe(
            [{"Entity": key, "Database ID": value} for key, value in ids.items()],
            empty_message="No database identifiers were returned.",
        )
    with tabs[2]:
        missing = report.get("missing_information") or []
        if missing:
            for item in missing:
                st.warning(item)
        else:
            st.success("No missing evidence was reported for this execution.")
    with tabs[3]:
        render_citations(orchestration.get("policy_citations") or [])
    with tabs[4]:
        trace_rows = [
            {
                "Time": format_datetime(item.get("timestamp")),
                "Step": item.get("step"),
                "Agent": item.get("agent_name"),
                "Status": item.get("status"),
                "Evidence refs.": ", ".join(item.get("evidence_references") or []) or "—",
            }
            for item in orchestration.get("trace") or []
        ]
        dataframe(trace_rows, empty_message="No trace events were returned.")
    with tabs[5]:
        download_json_button(result, f"investigation-{case['case_number']}-{framework}.json", "Download execution JSON")
        display_json(result, label="Complete execution response")

    if result.get("status") == "awaiting_human_review":
        st.warning(
            "Mandatory human-review boundary reached. Approve or reject the proposed route only "
            "through the Human Analyst Review screen; the AI cannot bypass it."
        )
