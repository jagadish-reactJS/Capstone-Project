import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import dataframe, display_json, page_header, render_citations, select_case, show_api_error


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Banking Policy RAG and Citations",
        "Inspect grounded policy answers, abstentions, and database-backed citations.",
    )
    selected = select_case(client, key="policy_case_selector")
    if selected is None:
        return
    try:
        response = client.get_report(selected["id"])
    except APIClientError as exc:
        if exc.status_code == 404:
            st.info("No investigation report exists yet. Execute an investigation in the workspace first.")
            return
        show_api_error(exc)
        return

    report = response.get("report") or {}
    answer = report.get("policy_answer") or {}
    if not answer:
        st.info("The latest report does not contain a policy retrieval answer.")
        return

    st.subheader("Policy question")
    st.write(answer.get("question") or "—")
    cols = st.columns(5)
    cols[0].metric("Abstained", "Yes" if answer.get("abstained") else "No")
    cols[1].metric("Citations", len(answer.get("citations") or []))
    cols[2].metric("Retrieved chunks", len(answer.get("retrieved_chunk_ids") or []))
    cols[3].metric("Mode", "Mock" if answer.get("mock_mode") else "Live")
    cols[4].metric("Warnings", len(answer.get("grounding_warnings") or []))

    st.divider()
    if answer.get("abstained"):
        st.warning(f"The policy agent abstained: {answer.get('abstention_reason') or 'No reason supplied.'}")
    else:
        st.subheader("Grounded answer")
        st.write(answer.get("answer") or "No answer text was returned.")

    for warning in answer.get("grounding_warnings") or []:
        st.warning(warning)

    st.subheader("Validated citations")
    citations = answer.get("citations") or []
    render_citations(citations)
    if citations:
        for index, citation in enumerate(citations, start=1):
            with st.expander(
                f"Citation {index}: {citation.get('document_name')} v{citation.get('version')} · {citation.get('section')}"
            ):
                st.caption(
                    f"Chunk ID {citation.get('chunk_id')} · chunk index {citation.get('chunk_index')} · "
                    f"similarity {citation.get('similarity')}"
                )
                st.write(citation.get("excerpt") or "No excerpt available.")

    st.subheader("Citation integrity")
    retrieved = set(answer.get("retrieved_chunk_ids") or [])
    cited = {item.get("chunk_id") for item in citations}
    if cited and cited.issubset(retrieved):
        st.success("Every displayed citation belongs to the retrieved chunk set.")
    elif not cited:
        st.info("No citations are present; the backend either abstained or rejected unsupported citations.")
    else:
        st.error("A citation outside the retrieved set is present; this should not occur and must be investigated.")

    dataframe(
        [{"Retrieved chunk ID": item} for item in sorted(retrieved)],
        empty_message="No retrieved chunk IDs were returned.",
    )
    st.caption(
        "The cited passages come from the labelled fictional capstone banking policy unless your local ingestion "
        "configuration explicitly supplies different material."
    )
    display_json(answer, label="Complete RAG answer")
