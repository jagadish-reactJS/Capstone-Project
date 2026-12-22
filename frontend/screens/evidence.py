import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import (
    as_table_records,
    dataframe,
    display_json,
    format_datetime,
    page_header,
    select_case,
    show_api_error,
)


def _get_report(client: FinTrustAPIClient, case_id: int) -> dict | None:
    try:
        return client.get_report(case_id)
    except APIClientError as exc:
        if exc.status_code == 404:
            st.info("No investigation report exists yet. Execute an investigation in the workspace first.")
            return None
        show_api_error(exc)
        return None


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Transaction and Device Evidence",
        "Inspect only evidence preserved and returned by the secured backend.",
    )
    selected = select_case(client, key="evidence_case_selector")
    if selected is None:
        return
    response = _get_report(client, selected["id"])
    if response is None:
        return
    report = response.get("report") or {}
    bundle = report.get("evidence") or {}
    if not bundle:
        st.info("The latest report does not contain a transaction/device evidence bundle.")
        return

    transaction = bundle.get("transaction")
    device = bundle.get("device")
    records = bundle.get("evidence_records") or []

    top = st.columns(4)
    top[0].metric("Evidence records", len(records))
    top[1].metric("Transaction present", "Yes" if transaction else "No")
    top[2].metric("Device present", "Yes" if device else "No")
    top[3].metric("Missing evidence", len(bundle.get("missing_evidence") or []))

    tabs = st.tabs(["Transaction", "Device", "Stored evidence records", "Missing evidence", "Raw bundle"])
    with tabs[0]:
        if transaction:
            amount_text = f"{transaction.get('currency', '')} {transaction.get('amount', '')}".strip()
            metrics = st.columns(4)
            metrics[0].metric("Reference", transaction.get("transaction_reference"))
            metrics[1].metric("Amount", amount_text)
            metrics[2].metric("Authentication", str(transaction.get("authentication_status")).replace("_", " "))
            metrics[3].metric("Occurred", format_datetime(transaction.get("occurred_at"))[:16])
            dataframe(as_table_records(transaction, exclude={"details"}), empty_message="No transaction fields.")
            if transaction.get("details"):
                display_json(transaction["details"], label="Transaction details")
        else:
            st.warning("No transaction evidence was retrieved; nothing was invented to fill this gap.")
    with tabs[1]:
        if device:
            metrics = st.columns(4)
            metrics[0].metric("Device DB ID", device.get("device_id"))
            metrics[1].metric("Recognized", "Yes" if device.get("is_recognized") else "No")
            metrics[2].metric("Platform", device.get("platform") or "—")
            metrics[3].metric("Last seen", format_datetime(device.get("last_seen_at"))[:16])
            dataframe(as_table_records(device), empty_message="No device fields.")
        else:
            st.warning("No device evidence was retrieved; nothing was invented to fill this gap.")
    with tabs[2]:
        rows = [
            {
                "Evidence DB ID": item.get("evidence_record_id"),
                "Reference": item.get("evidence_reference"),
                "Type": item.get("evidence_type"),
                "Title": item.get("title"),
                "Source": item.get("source"),
                "Collected": format_datetime(item.get("collected_at")),
            }
            for item in records
        ]
        dataframe(rows, empty_message="No stored evidence records were returned.")
        if records:
            selected_ref = st.selectbox(
                "Inspect evidence record",
                [item.get("evidence_reference") for item in records],
                key=f"evidence_record_{selected['id']}",
            )
            item = next(item for item in records if item.get("evidence_reference") == selected_ref)
            st.write(item.get("summary") or "No summary supplied.")
            display_json(item, label="Evidence record detail")
    with tabs[3]:
        missing = bundle.get("missing_evidence") or []
        if missing:
            for item in missing:
                st.warning(item)
        else:
            st.success("The evidence bundle did not report missing transaction/device evidence.")
        warnings = bundle.get("retrieval_warnings") or []
        for item in warnings:
            st.info(item)
    with tabs[4]:
        display_json(bundle, label="Complete evidence bundle")
