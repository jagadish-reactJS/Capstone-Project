import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient, default_api_base_url
from frontend.screens import (
    admin,
    audit,
    case_details,
    cases,
    comparison,
    complaints,
    dashboard,
    evidence,
    monitoring,
    policy_rag,
    report,
    review,
    workspace,
)
from frontend.styles import APP_CSS

st.set_page_config(
    page_title="FinTrust Bank Investigation Portal",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(APP_CSS, unsafe_allow_html=True)


def clear_session() -> None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def render_login(client: FinTrustAPIClient) -> None:
    st.markdown(
        f"""
        <div class="fintrust-hero">
            <h1>FinTrust Bank Investigation Portal</h1>
            <p>Secure fraud-investigation workflow powered by FastAPI, LangGraph, Google ADK, and Gemini.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    left, center, right = st.columns([1, 1.25, 1])
    with center:
        st.subheader("Analyst sign-in")
        st.caption("Credentials are validated only by the FastAPI backend. Passwords and tokens are never displayed.")
        with st.form("login_form"):
            username = st.text_input("Username", autocomplete="username")
            password = st.text_input("Password", type="password", autocomplete="current-password")
            submitted = st.form_submit_button("Sign in", type="primary", width="stretch")
        if submitted:
            if not username or not password:
                st.error("Username and password are required.")
            else:
                try:
                    with st.spinner("Authenticating through FastAPI…"):
                        response = client.login(username.strip(), password)
                    st.session_state.token = response["access_token"]
                    st.session_state.user = response["user"]
                    st.session_state.token_expires_seconds = response.get("expires_in_seconds")
                    st.success("Signed in successfully.")
                    st.rerun()
                except APIClientError as exc:
                    st.error(str(exc))

        st.markdown(
            """
            <div class="security-notice">
                <strong>Capstone data notice:</strong> the BFS-FRD-1001 fixture, synthetic customer records,
                and sample banking policy are demonstration artefacts. They are clearly separated from
                live backend-derived operational data and must not be interpreted as real customer evidence.
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    try:
        health = client.health()
        if health.get("database") == "healthy" or health.get("status") == "healthy":
            st.caption("FastAPI backend and database health check: healthy")
        else:
            st.caption(f"FastAPI backend health check: {health}")
    except APIClientError:
        st.caption("FastAPI backend is unavailable. Start it before signing in.")


def sidebar_layout(client: FinTrustAPIClient) -> str:
    user = st.session_state.get("user") or {}
    with st.sidebar:
        st.markdown(
            f"""
            <div style="padding:0.6rem 0 1rem 0;">
                <div style="font-size:1.35rem;font-weight:800;color:white;">FinTrust Bank</div>
                <div style="font-size:0.82rem;color:#bfd3e6;">Fraud Investigation Portal</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(f"**Signed in:** {user.get('full_name', 'Unknown')}")
        st.caption(f"@{user.get('username', 'unknown')} · {str(user.get('role', 'unknown')).title()}")

        pages = [
            "Dashboard",
            "Complaint Registration",
            "Case Management",
            "Case Details",
            "Investigation Workspace",
            "Evidence Viewer",
            "Policy RAG",
            "Investigation Report",
            "Human Review",
            "Agent Monitoring",
            "Audit History",
            "Framework Comparison",
        ]
        if user.get("role") == "admin":
            pages.append("Administration")
        page = st.radio("Navigation", pages, label_visibility="collapsed")
        st.divider()
        st.caption(f"API: {client.base_url}")
        try:
            health = client.health()
            db_state = health.get("database") or health.get("status") or "unknown"
            st.caption(f"Backend health: {db_state}")
        except APIClientError:
            st.error("Backend unavailable")
        if st.button("Sign out", width="stretch"):
            clear_session()
            st.rerun()
    return page


def main() -> None:
    base_url = default_api_base_url()
    token = st.session_state.get("token")
    client = FinTrustAPIClient(base_url=base_url, token=token)

    if not token:
        render_login(client)
        return

    try:
        current_user = client.me()
        st.session_state.user = current_user
    except APIClientError as exc:
        clear_session()
        if exc.status_code == 401:
            st.warning("Your session expired. Please sign in again.")
        else:
            st.error(str(exc))
        st.rerun()
        return

    page = sidebar_layout(client)
    screens = {
        "Dashboard": dashboard.render,
        "Complaint Registration": complaints.render,
        "Case Management": cases.render,
        "Case Details": case_details.render,
        "Investigation Workspace": workspace.render,
        "Evidence Viewer": evidence.render,
        "Policy RAG": policy_rag.render,
        "Investigation Report": report.render,
        "Human Review": review.render,
        "Agent Monitoring": monitoring.render,
        "Audit History": audit.render,
        "Framework Comparison": comparison.render,
        "Administration": admin.render,
    }
    renderer = screens.get(page)
    if renderer is None:
        st.error("Unknown navigation selection.")
        return
    try:
        renderer(client)
    except APIClientError as exc:
        if exc.status_code == 401:
            clear_session()
            st.warning("Your session expired. Please sign in again.")
            st.rerun()
        else:
            st.error(str(exc))
    except Exception as exc:
        st.error(f"Unexpected portal error: {exc}")
        st.caption("The backend audit and investigation data were not modified by this display error.")


if __name__ == "__main__":
    main()
