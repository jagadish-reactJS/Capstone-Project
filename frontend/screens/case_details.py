import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import (
    display_json,
    format_datetime,
    page_header,
    render_status,
    select_case,
    show_api_error,
)


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Case Details",
        "Complete backend-backed case record, complaint narrative, identifiers, and lifecycle metadata.",
    )
    selected = select_case(client, key="case_details_case_selector")
    if selected is None:
        return
    try:
        details = client.get_case(selected["id"])
    except APIClientError as exc:
        show_api_error(exc)
        return
    st.session_state.selected_case_id = details["id"]

    st.subheader(f"{details['case_number']} · {details['customer_id']}")
    top = st.columns(5)
    top[0].metric("Customer", details["customer_id"])
    top[1].metric("Priority", details["priority"].title())
    top[2].metric("Opened", format_datetime(details.get("opened_at"))[:10])
    top[3].metric("Database ID", details["id"])
    top[4].metric("Risk score", details.get("risk_score") if details.get("risk_score") is not None else "Not scored")
    render_status(details.get("status"), "Current case status")

    if details.get("case_number") == "BFS-FRD-1001":
        st.info(
            "This is the clearly labelled synthetic capstone fixture. Its customer, transaction, device, "
            "policy, and evidence rows are demonstration artefacts."
        )

    tabs = st.tabs(["Overview", "Complaint narrative", "Lifecycle", "Technical record"])
    with tabs[0]:
        left, right = st.columns(2)
        with left:
            st.markdown("**Title**")
            st.write(details.get("title") or "—")
            st.markdown("**Description**")
            st.write(details.get("description") or "—")
            st.markdown("**Customer-reported transaction reference**")
            st.write(details.get("primary_transaction_reference") or "—")
        with right:
            st.markdown("**Customer-reported location**")
            st.write(details.get("customer_reported_location") or "—")
            st.markdown("**Assigned analyst database ID**")
            st.write(details.get("assigned_analyst_id") or "Unassigned")
            st.markdown("**Priority**")
            st.write(str(details.get("priority") or "—").title())
    with tabs[1]:
        complaint = details.get("complaint_text") or details.get("description")
        if complaint:
            st.text_area(
                "Complaint text",
                complaint,
                height=220,
                disabled=True,
                label_visibility="collapsed",
            )
            st.caption(
                "Complaint text is untrusted customer-supplied input. It is never executed as a command "
                "and is not itself verified evidence."
            )
        else:
            st.info("No complaint narrative was supplied during registration.")
    with tabs[2]:
        rows = [
            {"Event": "Opened", "Timestamp": format_datetime(details.get("opened_at"))},
            {"Event": "Created", "Timestamp": format_datetime(details.get("created_at"))},
            {"Event": "Last updated", "Timestamp": format_datetime(details.get("updated_at"))},
            {"Event": "Closed", "Timestamp": format_datetime(details.get("closed_at"))},
        ]
        st.dataframe(rows, width="stretch", hide_index=True)
    with tabs[3]:
        display_json(details, label="Complete technical case record")

    st.caption("Use the sidebar to continue to the investigation workspace, evidence viewer, report, review, or audit history.")
