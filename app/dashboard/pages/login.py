"""
Login page for Streamlit dashboard.
"""

import streamlit as st

from app.dashboard.components.auth import login
from app.services.authentication import AuthenticationService


def render_login_page(auth_service: AuthenticationService) -> None:
    """
    Render the login page.

    Args:
        auth_service: Authentication service instance.
    """
    # Center the login form
    _col1, col2, _col3 = st.columns([1, 2, 1])

    with col2:
        st.title("🚦 SmartRoad")
        st.subheader("Traffic Advisory Dashboard")
        st.divider()

        st.write("Please log in to access the dashboard.")

        with st.form("login_form"):
            username = st.text_input("Username", placeholder="Enter your username")
            password = st.text_input(
                "Password", type="password", placeholder="Enter your password"
            )
            submitted = st.form_submit_button("Login", use_container_width=True)

            if submitted:
                if not username or not password:
                    st.error("Please enter both username and password.")
                else:
                    success, message = login(username, password, auth_service)
                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error("Invalid username or password.")

        st.divider()
        st.caption("SmartRoad - Secure Traffic Advisory System")
        st.caption("For authorized personnel only.")
