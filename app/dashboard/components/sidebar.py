"""Sidebar component for the Streamlit dashboard.
Provides the navigation sidebar for authenticated users.
"""

import streamlit as st

from app.models.user import UserRole


def render_sidebar(current_user: UserRole, authz_service) -> str:
    """Render the sidebar navigation and return the selected page.

    Args:
        current_user: The currently authenticated user.
        authz_service: Authorization service instance.

    Returns:
        The name of the selected page.
    """
    st.sidebar.title(f"Welcome, {current_user.username}")
    st.sidebar.divider()

    # Determine which pages the user can access based on their role
    page_options = ["overview"]

    if current_user.role == UserRole.ADMIN:
        page_options.extend(["road_detail", "user_management", "security_centre"])

    page_options.extend(["devices", "advisories", "sensor_simulator", "weather"])

    # Render sidebar radio selection
    selected_page = st.sidebar.radio("Navigation", page_options)

    return selected_page