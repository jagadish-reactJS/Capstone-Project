import re

import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import display_json, page_header, show_api_error


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Complaint Registration",
        "Register a new fraud complaint through the secured FastAPI backend.",
    )
    st.caption(
        "Enter facts supplied by the customer or banking intake channel. "
        "The portal does not infer transaction facts or generate evidence."
    )

    with st.form("complaint_registration_form", clear_on_submit=False):
        left, right = st.columns(2)
        with left:
            case_number = st.text_input(
                "Case number *",
                placeholder="BFS-FRD-1002",
                help="Letters, numbers, underscore, dot, colon, and hyphen are allowed.",
            )
            customer_id = st.text_input("Customer ID *", placeholder="CUST-1024")
            title = st.text_input("Complaint title *", placeholder="Unauthorized UPI transfer complaint")
            customer_location = st.text_input(
                "Customer-reported location",
                placeholder="Bengaluru",
            )
        with right:
            priority = st.selectbox("Priority", ["low", "medium", "high", "critical"], index=1)
            transaction_reference = st.text_input(
                "Customer-reported transaction reference",
                placeholder="TXN-98765",
                help="This is stored as a reported reference only; evidence remains backend/database sourced.",
            )
            description = st.text_area(
                "Short case description",
                placeholder="Customer reports an unauthorized transaction requiring investigation.",
                height=92,
            )
        complaint_text = st.text_area(
            "Customer complaint narrative *",
            placeholder=(
                "Example structure: I did not authorize transaction TXN-98765 for INR 45000. "
                "I was in Bengaluru, while the transaction appears associated with Mumbai. "
                "I do not recognize the device and did not confirm authentication."
            ),
            height=170,
        )
        submitted = st.form_submit_button("Register complaint", type="primary", width="stretch")

    if not submitted:
        return

    errors: list[str] = []
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{3,64}", case_number.strip()):
        errors.append("Case number must be 3–64 characters and use only letters, numbers, underscore, dot, colon, or hyphen.")
    if not customer_id.strip():
        errors.append("Customer ID is required.")
    if len(title.strip()) < 3:
        errors.append("Complaint title must contain at least three characters.")
    if len(complaint_text.strip()) < 20:
        errors.append("Complaint narrative must contain at least 20 characters.")
    for message in errors:
        st.error(message)
    if errors:
        return

    payload = {
        "case_number": case_number.strip(),
        "customer_id": customer_id.strip(),
        "title": title.strip(),
        "description": description.strip() or None,
        "complaint_text": complaint_text.strip(),
        "primary_transaction_reference": transaction_reference.strip() or None,
        "customer_reported_location": customer_location.strip() or None,
        "priority": priority,
    }
    try:
        with st.spinner("Submitting complaint to FastAPI…"):
            created = client.create_case(payload)
    except APIClientError as exc:
        show_api_error(exc)
        return

    st.success(f"Complaint registered as case {created['case_number']} (database ID {created['id']}).")
    st.session_state.selected_case_id = created["id"]
    display_json(created, label="Created case response")
    st.info("Open Case Management or the AI Investigation Workspace from the sidebar to continue.")
