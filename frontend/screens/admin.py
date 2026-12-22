import re

import streamlit as st

from frontend.api_client import APIClientError, FinTrustAPIClient
from frontend.components import dataframe, display_json, page_header, show_api_error


def _load_users(client: FinTrustAPIClient) -> list[dict]:
    response = client.list_users()
    return list(response.get("items", []))


def render(client: FinTrustAPIClient) -> None:
    page_header(
        "Administration and User Management",
        "Role-restricted user administration enforced again by the FastAPI backend.",
    )
    user = st.session_state.get("user") or {}
    if user.get("role") != "admin":
        st.error("Administrator role required. Backend role enforcement will reject user-management requests.")
        return

    notice = st.session_state.pop("admin_notice", None)
    if notice:
        st.success(notice)

    try:
        users = _load_users(client)
    except APIClientError as exc:
        show_api_error(exc)
        return

    st.subheader("Users")
    dataframe(
        [
            {
                "ID": item["id"],
                "Username": item["username"],
                "Full name": item["full_name"],
                "Email": item["email"],
                "Role": item["role"],
                "Active": item["is_active"],
            }
            for item in users
        ],
        empty_message="No users are present.",
    )

    create_tab, update_tab = st.tabs(["Create user", "Update user"])
    with create_tab:
        with st.form("create_user_form", clear_on_submit=True):
            left, right = st.columns(2)
            with left:
                username = st.text_input("Username *")
                full_name = st.text_input("Full name *")
                role = st.selectbox("Role", ["analyst", "admin"])
            with right:
                email = st.text_input("Email *")
                password = st.text_input("Temporary password *", type="password")
                active = st.checkbox("Active", value=True)
            submitted = st.form_submit_button("Create user", type="primary", width="stretch")
        if submitted:
            errors = []
            if len(username.strip()) < 3:
                errors.append("Username must contain at least three characters.")
            if len(full_name.strip()) < 2:
                errors.append("Full name is required.")
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()):
                errors.append("A valid email address is required.")
            if len(password) < 12:
                errors.append("Temporary password must contain at least 12 characters.")
            for message in errors:
                st.error(message)
            if not errors:
                try:
                    created = client.create_user(
                        {
                            "username": username.strip(),
                            "email": email.strip(),
                            "full_name": full_name.strip(),
                            "role": role,
                            "password": password,
                            "is_active": active,
                        }
                    )
                    st.session_state.admin_notice = f"User {created['username']} created with role {created['role']}."
                    st.rerun()
                except APIClientError as exc:
                    show_api_error(exc)

    with update_tab:
        if not users:
            st.info("No users are available to update.")
            return
        labels = {f"{item['username']} ({item['role']})": item for item in users}
        selected_label = st.selectbox("Select user", list(labels), key="admin_user_update_selector")
        selected = labels[selected_label]
        with st.form("update_user_form"):
            left, right = st.columns(2)
            with left:
                full_name = st.text_input("Full name", value=selected["full_name"])
                email = st.text_input("Email", value=selected["email"])
            with right:
                role = st.selectbox("Role", ["analyst", "admin"], index=0 if selected["role"] == "analyst" else 1)
                active = st.checkbox("Active", value=bool(selected["is_active"]))
            new_password = st.text_input(
                "Reset password (optional)",
                type="password",
                help="Leave blank to keep the existing password. The portal never displays stored hashes or secrets.",
            )
            update_submitted = st.form_submit_button("Update user", type="primary", width="stretch")
        if update_submitted:
            payload = {
                "full_name": full_name.strip(),
                "email": email.strip(),
                "role": role,
                "is_active": active,
            }
            if new_password:
                if len(new_password) < 12:
                    st.error("New password must contain at least 12 characters.")
                    return
                payload["password"] = new_password
            try:
                updated = client.update_user(selected["id"], payload)
                st.session_state.admin_notice = f"User {updated['username']} updated."
                st.rerun()
            except APIClientError as exc:
                show_api_error(exc)
        display_json(selected, label="Selected user (non-secret fields only)")

    st.caption(
        "The interface hides credentials and never displays password hashes. All create/update authorization "
        "decisions are revalidated server-side using the JWT administrator role."
    )
