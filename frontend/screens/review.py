import uuid

import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import display_json, format_datetime, page_header, render_status, select_case, show_api_error


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Human Analyst Review",
        "Approve or reject the proposed route through the secured FastAPI review endpoint.",
    )
    user = st.session_state.get("user") or {}
    if user.get("role") != "analyst":
        st.error(
            "This screen requires the analyst role. Administrators can manage users and view audit data "
            "but cannot record analyst review decisions."
        )
        return

    selected = select_case(client, key="review_case_selector")
    if selected is None:
        return

    try:
        case = client.get_case(selected["id"])
    except APIClientError as exc:
        show_api_error(exc)
        return

    report_response = None
    try:
        report_response = client.get_report(case["id"])
    except APIClientError as exc:
        if exc.status_code != 404:
            show_api_error(exc)

    st.subheader(f"Reviewing {case['case_number']}")
    cols = st.columns(4)
    cols[0].metric("Analyst", user.get("username", "unknown"))
    cols[1].metric("Role", user.get("role", "unknown"))
    cols[2].metric("Case status", str(case.get("status", "unknown")).replace("_", " "))
    cols[3].metric("Workflow status", str((report_response or {}).get("status") or "none").replace("_", " "))
    render_status(case.get("status"), "Case status")

    if report_response and report_response.get("report"):
        report = report_response["report"]
        st.info(
            f"Proposed route: **{str(report.get('recommended_review_route', '—')).replace('_', ' ').title()}** · "
            f"priority **{str(report.get('review_priority', '—')).title()}** · "
            f"report reference `{report_response.get('report_reference') or 'not available'}`"
        )
        st.caption(
            "Route approval or rejection is a workflow-routing decision only. It is not a final fraud verdict, "
            "refund approval, account freeze, or other consequential banking action."
        )
    else:
        st.warning("No normalized report is available yet. Execute an investigation before submitting review.")

    if not report_response or report_response.get("status") != "awaiting_human_review":
        st.warning(
            "The latest backend report is not marked as awaiting human review. Submission will be rejected "
            "unless a real pending framework boundary exists."
        )

    framework_default = (report_response or {}).get("framework") or "langgraph"
    framework_label = st.selectbox(
        "Runtime to resume",
        ["LangGraph", "Google ADK"],
        index=0 if framework_default == "langgraph" else 1,
        help="This must match the runtime waiting at the human-review boundary.",
    )
    framework = "langgraph" if framework_label == "LangGraph" else "adk"

    with st.form("human_review_form"):
        decision_label = st.radio(
            "Route decision",
            ["Approve proposed route", "Reject proposed route"],
            horizontal=True,
        )
        rationale = st.text_area(
            "Analyst rationale *",
            placeholder=(
                "Explain the evidence and policy considerations supporting this route decision. "
                "Minimum 20 non-blank characters."
            ),
            height=150,
        )
        confidence = st.slider("Analyst confidence (percent)", min_value=0, max_value=100, value=70)
        confirmed = st.checkbox(
            "I confirm this is my human analyst decision and understand the AI did not make it autonomously.",
            value=False,
        )
        submitted = st.form_submit_button("Submit secured human decision", type="primary", width="stretch")

    if not submitted:
        return
    if len(rationale.strip()) < 20:
        st.error("Rationale must contain at least 20 non-blank characters.")
        return
    if not confirmed:
        st.error("Explicit human-decision confirmation is required.")
        return

    decision = "route_approved" if decision_label.startswith("Approve") else "route_rejected"
    key = f"decision_reference_{case['id']}_{framework}"
    if key not in st.session_state:
        st.session_state[key] = f"DEC-UI-{uuid.uuid4().hex[:20].upper()}"
    payload = {
        "decision": decision,
        "rationale": rationale.strip(),
        "confidence": confidence,
        "report_reference": (report_response or {}).get("report_reference"),
        "decision_reference": st.session_state[key],
        "framework": framework,
        "human_decision_confirmed": True,
    }
    try:
        with st.spinner("Validating and recording the human decision through FastAPI…"):
            response = client.submit_review(case["id"], payload)
    except APIClientError as exc:
        show_api_error(exc)
        return

    review = response.get("review") or {}
    st.success("Human decision accepted by the secured backend.")
    result_cols = st.columns(5)
    result_cols[0].metric("Decision", str(review.get("decision") or decision).replace("_", " "))
    result_cols[1].metric("Recorded", "Yes" if review.get("decision_recorded") else "No")
    result_cols[2].metric("Already recorded", "Yes" if review.get("already_recorded") else "No")
    result_cols[3].metric("Autonomous decision", "Yes" if review.get("autonomous_decision_made") else "No")
    result_cols[4].metric("Timestamp", format_datetime(review.get("decided_at"))[:19])
    st.caption(
        f"Analyst identity validated by backend: {review.get('analyst_username') or user.get('username')} · "
        f"decision reference {review.get('decision_reference') or st.session_state[key]} · "
        f"audit reference {review.get('audit_reference') or 'not returned'}"
    )
    if response.get("orchestration"):
        render_status(response["orchestration"].get("status"), "Post-review orchestration status")
    st.info(response.get("notice"))
    display_json(response, label="Complete review response")
