import html
import json
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient


def page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="fintrust-hero">
            <h1>{html.escape(title)}</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kpi_cards(items: list[tuple[str, Any, str]]) -> None:
    columns = st.columns(len(items))
    for column, (label, value, caption) in zip(columns, items, strict=True):
        column.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">{html.escape(label)}</div>
                <div class="kpi-value">{html.escape(str(value))}</div>
                <div class="kpi-caption">{html.escape(caption)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def status_badge(value: str | None) -> str:
    normalized = (value or "unknown").lower()
    if normalized in {"completed", "success", "healthy", "closed", "active"}:
        css = "status-success"
    elif normalized in {"awaiting_human_review", "running", "investigating", "triage", "under_review", "open"}:
        css = "status-warning"
    elif normalized in {"failed", "cancelled", "inactive", "rejected"}:
        css = "status-danger"
    else:
        css = "status-info"
    return f'<span class="status-badge {css}">{html.escape(normalized.replace("_", " "))}</span>'


def render_status(value: str | None, label: str = "Status") -> None:
    st.markdown(f"**{html.escape(label)}:** {status_badge(value)}", unsafe_allow_html=True)


def show_api_error(exc: APIClientError) -> None:
    if exc.status_code == 401:
        st.error("Your session is invalid or expired. Sign in again.")
    elif exc.status_code == 403:
        st.error(f"Access denied by backend role enforcement: {exc}")
    elif exc.status_code == 409:
        st.warning(f"Conflict: {exc}")
    else:
        st.error(str(exc))


def _display_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, default=str, sort_keys=True)
    if isinstance(value, datetime):
        return format_datetime(value)
    return str(value)


def dataframe(rows: list[dict[str, Any]], *, empty_message: str = "No records are available.") -> None:
    if not rows:
        st.info(empty_message)
        return
    normalized = [
        {key: _display_cell(value) for key, value in row.items()}
        for row in rows
    ]
    st.dataframe(pd.DataFrame(normalized), width="stretch", hide_index=True)


def format_datetime(value: Any) -> str:
    if not value:
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    text = str(value).replace("T", " ").replace("Z", "+00:00")
    return text[:26]


def case_rows(client: FinTrustAPIClient) -> list[dict[str, Any]]:
    response = client.list_cases(limit=200)
    return list(response.get("items", []))


def select_case(
    client: FinTrustAPIClient,
    *,
    label: str = "Select case",
    key: str,
) -> dict[str, Any] | None:
    try:
        rows = case_rows(client)
    except APIClientError as exc:
        show_api_error(exc)
        return None
    if not rows:
        st.info("No cases are available. Register a complaint first.")
        return None

    labels = {
        f"{row['case_number']} · {row['customer_id']} · {row['status']}": row
        for row in rows
    }
    options = list(labels)
    current_id = st.session_state.get("selected_case_id")
    default_index = 0
    for index, row in enumerate(rows):
        if row.get("id") == current_id:
            default_index = index
            break
    selected_label = st.selectbox(label, options, index=default_index, key=key)
    selected = labels[selected_label]
    st.session_state.selected_case_id = selected["id"]
    return selected


def display_json(data: Any, *, label: str = "Technical details") -> None:
    with st.expander(label):
        st.json(data)


def as_table_records(data: dict[str, Any] | None, exclude: set[str] | None = None) -> list[dict[str, Any]]:
    if not data:
        return []
    exclude = exclude or set()
    return [
        {"Field": key.replace("_", " ").title(), "Value": format_datetime(value) if "at" in key else value}
        for key, value in data.items()
        if key not in exclude and not isinstance(value, (dict, list))
    ]


def render_citations(citations: list[dict[str, Any]]) -> None:
    rows = [
        {
            "Chunk ID": item.get("chunk_id"),
            "Document": item.get("document_name"),
            "Version": item.get("version"),
            "Section": item.get("section"),
            "Chunk": item.get("chunk_index"),
        }
        for item in citations
    ]
    dataframe(rows, empty_message="No validated policy citations are available.")


def render_agent_outputs(orchestration: dict[str, Any]) -> None:
    sections = [
        ("1. Complaint Intake Agent", orchestration.get("complaint_result")),
        ("2. Transaction and Device Evidence Agent", orchestration.get("evidence_result")),
        ("3. Risk Indicator / Customer History Agent", orchestration.get("risk_result")),
        ("4. Banking Policy Retrieval Agent", orchestration.get("policy_result")),
        ("5. Reporting and Recommendation Agent", orchestration.get("reporting_result")),
        ("6. Human Review and Compliance Control", orchestration.get("human_review")),
    ]
    for title, payload in sections:
        with st.expander(title, expanded=False):
            if payload is None:
                st.info("This stage has not produced an output yet. The mandatory human-review boundary is still pending.")
                continue
            render_status(payload.get("status"), "Agent status")
            if payload.get("errors"):
                st.error("; ".join(str(item) for item in payload["errors"]))
            if payload.get("warnings"):
                st.warning("; ".join(str(item) for item in payload["warnings"]))
            st.json(payload)


def download_json_button(data: Any, filename: str, label: str) -> None:
    st.download_button(
        label,
        data=json.dumps(data, indent=2),
        file_name=filename,
        mime="application/json",
    )
