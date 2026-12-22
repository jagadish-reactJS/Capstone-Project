import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import dataframe, display_json, format_datetime, page_header, select_case, show_api_error


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Audit History",
        "Read-only append-only audit records returned by the backend.",
    )
    selected = select_case(client, key="audit_case_selector")
    if selected is None:
        return
    try:
        with st.spinner("Loading audit history…"):
            response = client.list_audit(selected["id"], limit=200)
    except APIClientError as exc:
        show_api_error(exc)
        return

    items = response.get("items", [])
    rows = [
        {
            "Time": format_datetime(item.get("created_at")),
            "Audit reference": item.get("audit_reference"),
            "Action": item.get("action"),
            "Entity": item.get("entity_type"),
            "Entity ID": item.get("entity_id") or "—",
            "Actor type": item.get("actor_type"),
            "Actor user ID": item.get("actor_user_id") or "—",
        }
        for item in items
    ]
    dataframe(rows, empty_message="No audit records are visible for this case.")
    st.caption(f"{len(items)} visible audit records. Audit records cannot be modified or deleted through the API.")

    if not items:
        return
    selected_ref = st.selectbox(
        "Inspect audit entry",
        [item["audit_reference"] for item in items],
        key=f"audit_record_{selected['id']}",
    )
    record = next(item for item in items if item["audit_reference"] == selected_ref)
    details = record.get("details") or {}
    if details:
        st.markdown("**Recorded details**")
        dataframe(
            [{"Field": key, "Value": value} for key, value in details.items() if not isinstance(value, (dict, list))],
            empty_message="No scalar detail fields.",
        )
    display_json(record, label="Complete audit record")
