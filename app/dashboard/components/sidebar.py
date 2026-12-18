"""Sidebar component for the Streamlit dashboard.
Provides the navigation sidebar for authenticated users.
"""

import streamlit as st

from app.models.user import User, UserRole

# Page icons mapping
PAGE_ICONS = {
    "overview": "🏠",
    "road_detail": "🛣️",
    "user_management": "👥",
    "security_centre": "🔒",
    "devices": "📷",
    "advisories": "⚠️",
    "sensor_simulator": "🎮",
    "weather": "🌤️",
}

# Section definitions for each role
SECTION_DEFINITIONS = {
    UserRole.ADMIN: [
        {"name": "Main", "pages": ["overview"]},
        {
            "name": "Management",
            "pages": ["road_detail", "user_management", "security_centre"],
        },
        {
            "name": "Tools",
            "pages": ["devices", "advisories", "sensor_simulator", "weather"],
        },
    ],
    UserRole.OPERATOR: [
        {"name": "Main", "pages": ["overview"]},
        {
            "name": "Tools",
            "pages": ["devices", "advisories", "sensor_simulator", "weather"],
        },
    ],
    UserRole.AUDITOR: [
        {"name": "Main", "pages": ["overview"]},
        {
            "name": "Tools",
            "pages": ["devices", "advisories", "sensor_simulator", "weather"],
        },
    ],
}


def get_page_icon(page: str) -> str:
    """Get the icon for a page.

    Args:
        page: Page name.

    Returns:
        Icon string (emoji).
    """
    return PAGE_ICONS.get(page, "📄")


def get_sidebar_pages(current_user: User) -> list[str]:
    """Get the list of navigation pages available to the user based on their role.

    Args:
        current_user: The currently authenticated user.

    Returns:
        List of page names the user can access.
    """
    # All authenticated users have access to overview
    page_options = ["overview"]

    # Admin users get additional management pages
    if current_user.role == UserRole.ADMIN:
        page_options.extend(["road_detail", "user_management", "security_centre"])

    # All roles get access to these pages
    page_options.extend(["devices", "advisories", "sensor_simulator", "weather"])

    return page_options


def get_sidebar_sections(current_user: User) -> list[dict]:
    """Get the sidebar sections for the current user.

    Args:
        current_user: The currently authenticated user.

    Returns:
        List of section dicts with name and pages.
    """
    sections = SECTION_DEFINITIONS.get(
        current_user.role, SECTION_DEFINITIONS[UserRole.OPERATOR]
    )

    # Filter out pages the user doesn't have access to
    allowed_pages = set(get_sidebar_pages(current_user))
    filtered_sections = []

    for section in sections:
        filtered_pages = [p for p in section["pages"] if p in allowed_pages]
        if filtered_pages:
            filtered_sections.append({"name": section["name"], "pages": filtered_pages})

    return filtered_sections


def render_sidebar(current_user: User, authz_service) -> str:
    """Render the sidebar navigation and return the selected page.

    Args:
        current_user: The currently authenticated user.
        authz_service: Authorization service instance.

    Returns:
        The name of the selected page.
    """
    # User profile header
    role_badge = current_user.role.value.title()
    st.sidebar.markdown(f"### 👤 {current_user.username}")
    st.sidebar.caption(f"Role: {role_badge}")
    st.sidebar.divider()

    # Navigation sections
    sections = get_sidebar_sections(current_user)

    # Build flat list of pages with section headers for radio
    page_options = []
    page_to_section = {}

    for section in sections:
        # Add section header as a disabled option (visual only)
        page_options.append(f"── {section['name']} ──")
        for page in section["pages"]:
            icon = get_page_icon(page)
            label = f"{icon}  {page.replace('_', ' ').title()}"
            page_options.append(label)
            page_to_section[label] = page

    # Render sidebar radio selection
    selected_label = st.sidebar.radio(
        "Navigation", page_options, label_visibility="collapsed"
    )

    # Map back to actual page name
    if selected_label in page_to_section:
        return page_to_section[selected_label]

    # Fallback to overview
    return "overview"
