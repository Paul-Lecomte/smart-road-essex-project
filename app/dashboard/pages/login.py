"""
Login page for Streamlit dashboard.
"""

import sys
from pathlib import Path

# When Streamlit executes this page directly, sys.path[0] is the pages
# folder and app/dashboard/app.py can shadow the `app` package. Ensure the
# project root (where the real `app` package lives) takes precedence.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_PROJECT_ROOT) in sys.path:
    sys.path.remove(str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT))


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

        # Login form
        with st.form(key="login_form", clear_on_submit=False):
            username = st.text_input("Username", placeholder="Enter your username")
            password = st.text_input("Password", type="password", placeholder="Enter your password")
            submit_button = st.form_submit_button(label="Log in")

            if submit_button:
                if not username or not password:
                    st.error("Please enter both username and password.")
                else:
                    success, message = login(username, password, auth_service)
                    if success:
                        st.session_state.authenticated = True
                        st.rerun()
                    else:
                        st.error(message)

        st.divider()
        st.write("SmartRoad Dashboard - Traffic Advisory System")

