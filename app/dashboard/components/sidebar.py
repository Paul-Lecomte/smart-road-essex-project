"""Sidebar component for the Streamlit dashboard.
Provides the navigation sidebar for authenticated users.
"""

import streamlit as st

from app.models.user import User, UserRole

# Page icons mapping (professional text-based, no emojis)
PAGE_ICONS = {
    "overview": "OVERVIEW",
    "road_detail": "ROADS",
    "user_management": "USERS",
    "security_centre": "SECURITY",
    "devices": "DEVICES",
    "advisories": "ADVISORIES",
    "sensor_simulator": "SIMULATOR",
    "weather": "WEATHER",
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

# Modern sidebar CSS
SIDEBAR_CSS = """
<style>
/* ========================================
   SMARTROAD SIDEBAR - Modern Styling
   ======================================== */

/* CSS Custom Properties for theming */
:root {
    --sidebar-bg: #0e1117;
    --sidebar-border: #262730;
    --sidebar-text: #fafafa;
    --sidebar-text-muted: #a0a0a0;
    --sidebar-accent: #1f77b4;
    --sidebar-accent-hover: #2e86c1;
    --sidebar-success: #28a745;
    --sidebar-warning: #ffc107;
    --sidebar-danger: #dc3545;
    --sidebar-hover-bg: rgba(31, 119, 180, 0.1);
    --sidebar-active-bg: rgba(31, 119, 180, 0.2);
    --sidebar-radius: 8px;
    --sidebar-transition: all 0.2s ease;
}

/* User Profile Section */
.sidebar-user-profile {
    padding: 1.25rem 1rem 1rem;
    border-bottom: 1px solid var(--sidebar-border);
    margin-bottom: 0.5rem;
}

.sidebar-user-profile-content {
    display: flex;
    align-items: center;
    gap: 0.75rem;
}

.sidebar-user-avatar {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    background: linear-gradient(135deg, var(--sidebar-accent) 0%, #2e86c1 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 1.25rem;
    color: white;
    box-shadow: 0 2px 8px rgba(31, 119, 180, 0.3);
    flex-shrink: 0;
}

.sidebar-user-info {
    flex: 1;
    min-width: 0;
}

.sidebar-user-name {
    font-size: 1rem;
    font-weight: 600;
    color: var(--sidebar-text);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    line-height: 1.3;
    margin-bottom: 0.125rem;
}

.sidebar-user-role {
    display: inline-flex;
    align-items: center;
    padding: 0.125rem 0.5rem;
    background: var(--sidebar-hover-bg);
    border-radius: 9999px;
    font-size: 0.7rem;
    font-weight: 500;
    color: var(--sidebar-accent);
    text-transform: uppercase;
    letter-spacing: 0.05em;
}

/* Navigation Sections */
.sidebar-section {
    margin-bottom: 1rem;
}

.sidebar-section-header {
    padding: 0.375rem 1rem 0.25rem;
    font-size: 0.65rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--sidebar-text-muted);
    border-left: 2px solid transparent;
    margin-left: 0.5rem;
    padding-left: 0.75rem;
}

/* Navigation Items */
.sidebar-nav-item {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 0.625rem 1rem;
    border-radius: var(--sidebar-radius);
    color: var(--sidebar-text);
    text-decoration: none;
    transition: var(--sidebar-transition);
    margin: 0.125rem 0.5rem;
    cursor: pointer;
    border: 1px solid transparent;
}

.sidebar-nav-item:hover {
    background: var(--sidebar-hover-bg);
    border-color: var(--sidebar-accent);
    color: var(--sidebar-accent);
    transform: translateX(2px);
}

.sidebar-nav-item.active {
    background: var(--sidebar-active-bg);
    border-color: var(--sidebar-accent);
    color: var(--sidebar-accent);
    font-weight: 500;
    box-shadow: 0 0 0 1px var(--sidebar-accent);
}

.sidebar-nav-icon {
    font-size: 1.125rem;
    width: 24px;
    height: 24px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.sidebar-nav-label {
    font-size: 0.875rem;
    font-weight: 400;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    flex: 1;
}

.sidebar-nav-item.active .sidebar-nav-label {
    font-weight: 500;
}

/* Divider */
.sidebar-divider {
    height: 1px;
    background: var(--sidebar-border);
    margin: 0.75rem 1rem;
    border: none;
}

/* Logout button */
.sidebar-logout {
    margin: 1rem 0.5rem 0.5rem;
    padding: 0.625rem 1rem;
    border-radius: var(--sidebar-radius);
    background: transparent;
    border: 1px solid var(--sidebar-border);
    color: var(--sidebar-text-muted);
    font-size: 0.875rem;
    font-weight: 500;
    cursor: pointer;
    transition: var(--sidebar-transition);
    width: calc(100% - 1rem);
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.5rem;
}

.sidebar-logout:hover {
    background: rgba(220, 53, 69, 0.1);
    border-color: var(--sidebar-danger);
    color: var(--sidebar-danger);
}

/* Scrollbar styling */
[data-testid="stSidebar"] ::-webkit-scrollbar {
    width: 6px;
}

[data-testid="stSidebar"] ::-webkit-scrollbar-track {
    background: transparent;
}

[data-testid="stSidebar"] ::-webkit-scrollbar-thumb {
    background: var(--sidebar-border);
    border-radius: 3px;
}

[data-testid="stSidebar"] ::-webkit-scrollbar-thumb:hover {
    background: #3a3b4a;
}

/* Responsive adjustments */
@media (max-width: 768px) {
    .sidebar-user-profile {
        padding: 1rem 0.75rem 0.75rem;
    }

    .sidebar-user-avatar {
        width: 40px;
        height: 40px;
        font-size: 1.125rem;
    }

    .sidebar-nav-item {
        padding: 0.5rem 0.75rem;
        margin: 0.125rem 0.375rem;
    }

    .sidebar-section-header {
        padding: 0.375rem 0.75rem 0.25rem;
        margin-left: 0.375rem;
        padding-left: 0.5rem;
    }
}

/* Animation for page load */
@keyframes sidebarFadeIn {
    from {
        opacity: 0;
        transform: translateX(-10px);
    }
    to {
        opacity: 1;
        transform: translateX(0);
    }
}

.sidebar-user-profile,
.sidebar-section {
    animation: sidebarFadeIn 0.3s ease-out forwards;
}

.sidebar-section:nth-child(1) { animation-delay: 0.05s; }
.sidebar-section:nth-child(2) { animation-delay: 0.1s; }
.sidebar-section:nth-child(3) { animation-delay: 0.15s; }
.sidebar-section:nth-child(4) { animation-delay: 0.2s; }
</style>
"""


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


def get_sidebar_css() -> str:
    """Get the modern sidebar CSS.

    Returns:
        CSS string for sidebar styling.
    """
    return SIDEBAR_CSS


def _get_role_initial(role: UserRole) -> str:
    """Get initial for role avatar."""
    return role.value[0].upper()


def render_sidebar(current_user: User, authz_service) -> str:
    """Render the sidebar navigation and return the selected page.

    Args:
        current_user: The currently authenticated user.
        authz_service: Authorization service instance.

    Returns:
        The name of the selected page.
    """
    # Inject modern CSS
    st.sidebar.markdown(get_sidebar_css(), unsafe_allow_html=True)

    # User profile header with modern styling
    role_initial = _get_role_initial(current_user.role)
    st.sidebar.markdown(
        f"""
        <div class="sidebar-user-profile">
            <div class="sidebar-user-profile-content">
                <div class="sidebar-user-avatar">{role_initial}</div>
                <div class="sidebar-user-info">
                    <div class="sidebar-user-name">{current_user.username}</div>
                    <span class="sidebar-user-role">{current_user.role.value.title()}</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Navigation sections
    sections = get_sidebar_sections(current_user)

    # Track selected page in session state
    if "selected_page" not in st.session_state:
        st.session_state.selected_page = "overview"

    selected_page = st.session_state.selected_page

    # Render each section
    for section in sections:
        # Section header
        st.sidebar.markdown(
            f'<div class="sidebar-section-header">{section["name"]}</div>',
            unsafe_allow_html=True,
        )

        # Pages in this section
        for page in section["pages"]:
            icon = get_page_icon(page)
            label = page.replace("_", " ").title()
            is_active = page == selected_page

            # Create a clickable nav item using button
            if st.sidebar.button(
                f"{icon}  {label}",
                key=f"nav_{page}",
                use_container_width=True,
                type="primary" if is_active else "secondary",
            ):
                st.session_state.selected_page = page
                st.rerun()

            # Apply custom CSS classes via markdown (for styling)
            # Note: Streamlit buttons don't support custom classes directly,
            # so we rely on the CSS selectors for [data-testid] attributes

        # Add divider between sections (not after last)
        if section != sections[-1]:
            st.sidebar.markdown('<hr class="sidebar-divider">', unsafe_allow_html=True)

    # Logout button at bottom
    if st.sidebar.button(
        "Logout",
        key="nav_logout",
        use_container_width=True,
        type="secondary",
    ):
        # Clear session and rerun
        for key in ["authenticated", "user", "token", "token_expiry", "selected_page"]:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()

    return st.session_state.selected_page
