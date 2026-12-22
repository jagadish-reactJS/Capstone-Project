import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import (
    dataframe,
    format_datetime,
    page_header,
    render_status,
    show_api_error,
)


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Case Management and Search",
        "Search live case records and choose the working investigation case.",
    )
    controls = st.columns([2, 1, 1])
    with controls[0]:
        query = st.text_input("Search", placeholder="Case number, customer ID, title, or transaction reference")
    with controls[1]:
        status_filter = st.selectbox(
            "Status",
            ["all", "open", "triage", "investigating", "awaiting_human_review", "under_review", "closed", "cancelled"],
        )
    with controls[2]:
        limit = st.selectbox("Rows", [25, 50, 100, 200], index=3)

    try:
        with st.spinner("Loading cases…"):
            response = client.list_cases(
                status=None if status_filter == "all" else status_filter,
                limit=limit,
            )
    except APIClientError as exc:
        show_api_error(exc)
        return

    rows = list(response.get("items", []))
    if query.strip():
        needle = query.strip().lower()
        rows = [
            row
            for row in rows
            if needle in " ".join(
                str(row.get(field) or "")
                for field in (
                    "case_number",
                    "customer_id",
                    "title",
                    "description",
                    "complaint_text",
                    "primary_transaction_reference",
                )
            ).lower()
        ]

    table_rows = [
        {
            "ID": row["id"],
            "Case number": row["case_number"],
            "Customer": row["customer_id"],
            "Priority": row["priority"],
            "Status": row["status"],
            "Opened": format_datetime(row.get("opened_at")),
            "Transaction ref.": row.get("primary_transaction_reference") or "—",
        }
        for row in rows
    ]
    dataframe(table_rows, empty_message="No live cases match the selected filters.")
    st.caption(f"{len(rows)} shown from {response.get('total', len(rows))} backend cases.")

    if not rows:
        return

    labels = {f"{row['case_number']} · {row['customer_id']}": row for row in rows}
    current_id = st.session_state.get("selected_case_id")
    default_index = 0
    for index, row in enumerate(rows):
        if row.get("id") == current_id:
            default_index = index
            break
    selected_label = st.selectbox("Select working case", list(labels), index=default_index, key="case_management_selector")
    selected = labels[selected_label]
    st.session_state.selected_case_id = selected["id"]

    st.divider()
    st.subheader(f"Working case · {selected['case_number']}")
    top = st.columns(4)
    top[0].metric("Customer", selected["customer_id"])
    top[1].metric("Priority", str(selected["priority"]).title())
    top[2].metric("Opened", format_datetime(selected.get("opened_at"))[:10])
    top[3].metric("Database ID", selected["id"])
    render_status(selected.get("status"), "Current case status")
    st.info("Open **Case Details** from the sidebar for the complete complaint, lifecycle, and technical record.")
