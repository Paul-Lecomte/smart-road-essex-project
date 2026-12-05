"""
Sidebar navigation component for Streamlit dashboard.
"""

import streamlit as st
from typing import Literal

from app.models.user import User, UserRole
from app.services.authorization import AuthorizationService
from app.dashboard.components.auth import (
    get_current_user,
    logout,
    get_accessible_roads,
)


PageName = Literal[
    "overview",
    "road_detail",
    "devices",
    "advisories",
    "security_centre",
    "user_management",
    "sensor_simulator",
    "weather",
]


def render_sidebar(user: User, authz_service: AuthorizationService) -> PageName:
    """
    Render the sidebar navigation and return selected page.

    Args:
        user: Currently authenticated user.
        authz_service: Authorization service instance.

    Returns:
        Selected page name.
    """
    with st.sidebar:
        st.title("🚦 SmartRoad")
        st.caption("Traffic Advisory Dashboard")

        # User info
        st.divider()
        st.write(f"**Logged in as:** {user.username}")
        st.write(f"**Role:** {user.role.value.title()}")
        if user.assigned_roads:
            st.write(f"**Assigned Roads:** {', '.join(sorted(user.assigned_roads))}")

        # Logout button
        if st.button("🚪 Logout", use_container_width=True):
            logout()
            st.rerun()

        st.divider()

        # Navigation menu based on role
        pages = _get_navigation_pages(user, authz_service)

        # Use radio for page selection
        page_labels = {page: label for page, label, _ in pages}
        page_keys = list(page_labels.keys())

        selected = st.radio(
            "Navigation",
            options=page_keys,
            format_func=lambda x: page_labels[x],
            label_visibility="collapsed",
        )

        return selected


def _get_navigation_pages(
    user: User, authz_service: AuthorizationService
) -> list[tuple[PageName, str, bool]]:
    """
    Get navigation pages based on user role and permissions.

    Returns:
        List of (page_key, label, visible) tuples.
    """
    pages = []

    # Overview - Admin and Operator only
    if user.role in (UserRole.ADMIN, UserRole.OPERATOR):
        pages.append(("overview", "📊 Overview", True))

    # Road Details - Admin (all), Operator (assigned), Auditor (no)
    if user.role == UserRole.ADMIN:
        pages.append(("road_detail", "🛣️ Road Details", True))
    elif user.role == UserRole.OPERATOR and user.assigned_roads:
        pages.append(("road_detail", "🛣️ Road Details", True))

    # Devices - Admin only
    if user.role == UserRole.ADMIN:
        pages.append(("devices", "📷 Devices", True))

    # Advisories - Admin (all), Operator (assigned)
    if user.role == UserRole.ADMIN:
        pages.append(("advisories", "📋 Advisories", True))
    elif user.role == UserRole.OPERATOR and user.assigned_roads:
        pages.append(("advisories", "📋 Advisories", True))

    # Security Centre - Admin (full), Auditor (read-only)
    if user.role == UserRole.ADMIN:
        pages.append(("security_centre", "🔒 Security Centre", True))
    elif user.role == UserRole.AUDITOR:
        pages.append(("security_centre", "🔒 Security Centre", True))

    # User Management - Admin only
    if user.role == UserRole.ADMIN:
        pages.append(("user_management", "👥 User Management", True))

    # Sensor Simulator - Admin and Operator (assigned roads)
    if user.role == UserRole.ADMIN:
        pages.append(("sensor_simulator", "🎮 Sensor Simulator", True))
    elif user.role == UserRole.OPERATOR and user.assigned_roads:
        pages.append(("sensor_simulator", "🎮 Sensor Simulator", True))

    # Weather - All roles
    pages.append(("weather", "🌤️ Weather", True))

    return pages