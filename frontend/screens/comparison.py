import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import dataframe, display_json, format_datetime, page_header, select_case, show_api_error


def _framework_card(name: str, data: dict) -> None:
    st.subheader(name)
    if not data.get("available"):
        st.info(f"No usable {name} orchestration response is available.")
        return
    summary = data.get("summary") or {}
    cols = st.columns(3)
    cols[0].metric("Status", str(data.get("status") or "—").replace("_", " "))
    cols[1].metric("Priority", str(summary.get("review_priority") or "—").title())
    cols[2].metric("Route", str(summary.get("recommended_review_route") or "—").replace("_", " ").title())
    st.caption(
        f"Run {data.get('run_reference') or '—'} · created {format_datetime(data.get('created_at'))} · "
        f"indicators {len(summary.get('indicators') or [])} · citations {len(summary.get('policy_citations') or [])}"
    )


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "LangGraph versus Google ADK",
        "Deterministic normalized comparison of independently executed orchestration runtimes.",
    )
    selected = select_case(client, key="comparison_case_selector")
    if selected is None:
        return
    try:
        with st.spinner("Loading framework comparison…"):
            comparison = client.compare_orchestrations(selected["id"])
    except APIClientError as exc:
        show_api_error(exc)
        return

    st.caption(comparison.get("message") or "")
    cols = st.columns(4)
    cols[0].metric("LangGraph available", "Yes" if comparison["langgraph"].get("available") else "No")
    cols[1].metric("ADK available", "Yes" if comparison["adk"].get("available") else "No")
    cols[2].metric("Comparable", "Yes" if comparison.get("comparable") else "No")
    matches = comparison.get("matches")
    cols[3].metric("Parity", "Match" if matches else ("Mismatch" if matches is False else "Unavailable"))

    left, right = st.columns(2)
    with left:
        _framework_card("LangGraph", comparison.get("langgraph") or {})
    with right:
        _framework_card("Google ADK", comparison.get("adk") or {})

    if not comparison.get("comparable"):
        st.info(
            "Execute both runtimes for the same case and complaint input in the workspace, then return here. "
            "Neither framework invokes the other; comparison uses their persisted normalized outputs."
        )
    elif comparison.get("matches"):
        st.success(
            "Normalized deterministic outputs match for case ID, indicators, missing evidence, evidence references, "
            "policy citations, review priority, route, and human-review flag."
        )
    else:
        st.error("Normalized outputs differ. Inspect the mismatch table before trusting either workflow result.")

    mismatches = comparison.get("mismatches") or {}
    st.subheader("Mismatch details")
    rows = [
        {
            "Field": key,
            "LangGraph": value.get("left"),
            "Google ADK": value.get("right"),
        }
        for key, value in mismatches.items()
    ]
    dataframe(rows, empty_message="No normalized mismatches were reported.")

    lang_summary = (comparison.get("langgraph") or {}).get("summary") or {}
    adk_summary = (comparison.get("adk") or {}).get("summary") or {}
    if lang_summary or adk_summary:
        st.subheader("Normalized field comparison")
        keys = sorted(set(lang_summary) | set(adk_summary))
        dataframe(
            [
                {
                    "Field": key,
                    "LangGraph": lang_summary.get(key),
                    "Google ADK": adk_summary.get(key),
                    "Match": lang_summary.get(key) == adk_summary.get(key),
                }
                for key in keys
            ]
        )
    display_json(comparison, label="Complete comparison response")
    st.caption("Nondeterministic timestamps, checkpoint internals, object identities, and runtime metadata are intentionally excluded.")
