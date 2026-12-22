import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import (
    dataframe,
    display_json,
    download_json_button,
    format_datetime,
    page_header,
    render_citations,
    render_status,
    select_case,
    show_api_error,
)


def _render_extraction(extraction: dict) -> None:
    if not extraction:
        st.info("No complaint extraction is present in the report.")
        return
    cols = st.columns(3)
    cols[0].metric("Allegation category", extraction.get("allegation_category") or "Unknown")
    cols[1].metric("Contradictions", len(extraction.get("contradictions") or []))
    cols[2].metric("Missing items", len(extraction.get("missing_information") or []))
    st.markdown("**Allegation summary**")
    st.write(extraction.get("allegation_summary") or "—")
    left, right = st.columns(2)
    with left:
        st.markdown("**Customer-reported facts**")
        dataframe(
            [{"Fact": item} for item in extraction.get("customer_reported_facts") or []],
            empty_message="No customer-reported fact list was returned.",
        )
    with right:
        st.markdown("**Transaction facts**")
        transaction_facts = extraction.get("transaction_facts") or {}
        dataframe(
            [{"Field": key.replace("_", " ").title(), "Value": value} for key, value in transaction_facts.items()],
            empty_message="No transaction fact object was returned.",
        )
    for warning in extraction.get("validation_warnings") or []:
        st.warning(warning)


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Investigation Report",
        "Normalized decision-support report generated through the selected orchestration runtime.",
    )
    selected = select_case(client, key="report_case_selector")
    if selected is None:
        return
    try:
        response = client.get_report(selected["id"])
    except APIClientError as exc:
        if exc.status_code == 404:
            st.info("No report exists yet. Execute an investigation in the workspace first.")
            return
        show_api_error(exc)
        return

    report = response.get("report")
    if not report:
        st.info("A report row is not available yet. The workflow may still be waiting at the human-review boundary.")
        return

    st.subheader(f"{response.get('case_number')} · {report.get('title') or 'Investigation report'}")
    cols = st.columns(5)
    cols[0].metric("Framework", str(response.get("framework") or "—").upper())
    cols[1].metric("Status", str(response.get("status") or "—").replace("_", " "))
    cols[2].metric("Review priority", str(report.get("review_priority") or "—").title())
    cols[3].metric("Human review", "Required" if report.get("human_review_required") else "Not required")
    cols[4].metric("Final fraud verdict", report.get("final_fraud_verdict") or "None")
    render_status(response.get("status"), "Persisted report status")
    st.info(response.get("notice"))
    st.caption(
        f"Report reference {response.get('report_reference') or '—'} · agent run "
        f"{response.get('agent_run_reference') or '—'} · generated {format_datetime(response.get('generated_at'))}"
    )

    st.markdown("**Executive summary**")
    st.write(report.get("summary") or "No summary was generated.")
    st.warning(report.get("fictional_data_notice"))

    tabs = st.tabs(["Recommendation", "Complaint extraction", "Evidence references", "Policy", "Warnings", "Raw report"])
    with tabs[0]:
        st.metric("Recommended review route", str(report.get("recommended_review_route") or "—").replace("_", " ").title())
        st.markdown("**Recommendations**")
        for item in report.get("recommendations") or []:
            st.write(f"• {item}")
        if not report.get("recommendations"):
            st.info("No recommendation list was returned.")
        st.caption(
            "A route recommendation is not a fraud verdict, refund approval, account freeze, "
            "or other consequential banking action."
        )
    with tabs[1]:
        _render_extraction(report.get("complaint_extraction") or {})
    with tabs[2]:
        st.markdown("**Evidence references**")
        dataframe(
            [{"Evidence reference": item} for item in report.get("observed_evidence_references") or []],
            empty_message="No evidence references are present.",
        )
        st.markdown("**Missing information**")
        missing = report.get("missing_information") or []
        if missing:
            for item in missing:
                st.warning(item)
        else:
            st.success("No missing information was reported.")
        st.markdown("**Database identifiers**")
        dataframe(
            [
                {"Entity": key, "Database ID": value}
                for key, value in (report.get("observed_database_ids") or {}).items()
            ],
            empty_message="No database identifiers are present.",
        )
    with tabs[3]:
        answer = report.get("policy_answer") or {}
        if answer.get("abstained"):
            st.warning(f"Policy answer abstained: {answer.get('abstention_reason') or 'No reason supplied.'}")
        else:
            st.write(answer.get("answer") or "No policy answer text is present.")
        render_citations(answer.get("citations") or [])
    with tabs[4]:
        warnings = report.get("validation_warnings") or []
        if warnings:
            for warning in warnings:
                st.warning(warning)
        else:
            st.success("No report-level validation warnings were returned.")
        risk = report.get("risk_assessment") or {}
        st.markdown("**Observed risk indicators**")
        dataframe(
            [
                {
                    "Code": item.get("code"),
                    "Severity": item.get("severity"),
                    "Description": item.get("description"),
                    "Evidence refs.": ", ".join(item.get("source_evidence_references") or []) or "—",
                }
                for item in risk.get("indicators") or []
            ],
            empty_message="No risk indicators are present.",
        )
    with tabs[5]:
        download_json_button(response, f"report-{response.get('case_number')}.json", "Download report JSON")
        display_json(response, label="Complete report response")
