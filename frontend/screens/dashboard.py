import pandas as pd
import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import dataframe, format_datetime, kpi_cards, page_header, show_api_error


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Banking Investigation Dashboard",
        "Live operational view supplied by the secured FastAPI backend.",
    )
    try:
        with st.spinner("Loading live dashboard metrics…"):
            summary = client.dashboard_summary()
    except APIClientError as exc:
        show_api_error(exc)
        return

    kpi_cards(
        [
            ("Total cases", summary["total_cases"], "All registered investigation cases"),
            ("Pending investigations", summary["pending_investigations"], "Open, triage, or investigating"),
            ("High-priority cases", summary["high_priority_cases"], "High or critical priority and not closed"),
            ("Completed reviews", summary["completed_reviews"], "Recorded human analyst decisions"),
        ]
    )
    st.write("")

    left, right = st.columns(2)
    with left:
        st.subheader("Cases by status")
        status_rows = [
            {"Status": key.replace("_", " ").title(), "Cases": value}
            for key, value in summary["cases_by_status"].items()
        ]
        status_frame = pd.DataFrame(status_rows).set_index("Status")
        st.bar_chart(status_frame, width="stretch")
    with right:
        st.subheader("Cases by priority")
        priority_rows = [
            {"Priority": key.title(), "Cases": value}
            for key, value in summary["cases_by_priority"].items()
        ]
        priority_frame = pd.DataFrame(priority_rows).set_index("Priority")
        st.bar_chart(priority_frame, width="stretch")

    st.subheader("Recent audit activity")
    rows = [
        {
            "Time": format_datetime(item.get("created_at")),
            "Action": item.get("action"),
            "Entity": item.get("entity_type"),
            "Reference": item.get("entity_id") or "—",
            "Case ID": item.get("case_id") or "—",
            "Actor": item.get("actor_type"),
        }
        for item in summary.get("recent_activities", [])
    ]
    dataframe(rows, empty_message="No audit activity has been recorded yet.")
    st.caption("All values are retrieved live from FastAPI; the portal never connects directly to MySQL.")
