import pandas as pd
import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import dataframe, display_json, format_datetime, page_header, render_status, select_case, show_api_error


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Agent Execution Monitoring",
        "Inspect persisted orchestration runs, evidence references, errors, and trace counts.",
    )
    selected = select_case(client, key="monitoring_case_selector")
    if selected is None:
        return
    try:
        with st.spinner("Loading agent runs…"):
            response = client.list_agent_runs(selected["id"], limit=200)
    except APIClientError as exc:
        show_api_error(exc)
        return

    items = list(response.get("items", []))
    if not items:
        st.info("No persisted agent runs exist for this case yet.")
        return

    filters = st.columns(2)
    frameworks = sorted({item.get("framework") or "unknown" for item in items})
    statuses = sorted({item.get("status") or "unknown" for item in items})
    with filters[0]:
        framework_filter = st.multiselect("Framework", frameworks, default=frameworks)
    with filters[1]:
        status_filter = st.multiselect("Status", statuses, default=statuses)
    items = [
        item
        for item in items
        if (item.get("framework") or "unknown") in framework_filter and (item.get("status") or "unknown") in status_filter
    ]

    counts = pd.DataFrame(
        [{"Status": key, "Runs": value} for key, value in pd.Series([item.get("status") for item in items]).value_counts().items()]
    ).set_index("Status")
    if not counts.empty:
        st.bar_chart(counts, width="stretch")

    rows = [
        {
            "Run reference": item.get("run_reference"),
            "Agent": item.get("agent_name"),
            "Framework": item.get("framework") or "—",
            "Status": item.get("status"),
            "Started": format_datetime(item.get("started_at")),
            "Completed": format_datetime(item.get("completed_at")),
            "Evidence refs.": len(item.get("evidence_references") or []),
            "Trace events": item.get("trace_event_count"),
            "Error": item.get("error_message") or "—",
        }
        for item in items
    ]
    dataframe(rows, empty_message="No agent runs match the selected filters.")
    if not items:
        return

    selected_ref = st.selectbox(
        "Inspect run",
        [item["run_reference"] for item in items],
        key=f"agent_run_{selected['id']}",
    )
    run = next(item for item in items if item["run_reference"] == selected_ref)
    st.subheader(run["run_reference"])
    render_status(run.get("status"), "Run status")
    cols = st.columns(4)
    cols[0].metric("Framework", str(run.get("framework") or "—").upper())
    cols[1].metric("Evidence references", len(run.get("evidence_references") or []))
    cols[2].metric("Trace events", run.get("trace_event_count") or 0)
    cols[3].metric("Thread", run.get("thread_id") or "—")
    if run.get("error_message"):
        st.warning(f"Persisted historical run error: {run['error_message']}")
    dataframe(
        [{"Evidence reference": item} for item in run.get("evidence_references") or []],
        empty_message="No evidence references are attached to this run.",
    )
    display_json(run, label="Run summary JSON")
    st.caption("Detailed orchestration payloads remain backend-persisted; this screen intentionally exposes the safe monitoring summary.")
