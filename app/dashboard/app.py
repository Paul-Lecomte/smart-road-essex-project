"""
SmartRoad Streamlit Dashboard.

Main entry point for the Streamlit dashboard application.
"""

import sys
from pathlib import Path

# When Streamlit executes this file directly, sys.path[0] is app/dashboard/,
# which shadows the `app` package with this app.py module. Ensure the
# project root (where the real `app` package lives) takes precedence.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) in sys.path:
    sys.path.remove(str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT))


import streamlit as st

from app.core.config import get_settings
from app.dashboard.components.auth import (
    check_authentication,
    get_current_token,
    get_current_user,
    init_session_state,
    logout,
)
from app.dashboard.components.sidebar import render_sidebar
from app.dashboard.pages.advisories import render_advisories_page
from app.dashboard.pages.devices import render_devices_page
from app.dashboard.pages.login import render_login_page
from app.dashboard.pages.overview import render_overview_page
from app.dashboard.pages.road_detail import render_road_detail_page
from app.dashboard.pages.security_centre import render_security_centre_page
from app.dashboard.pages.user_management import render_user_management_page
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.advisory_service import reset_advisory_service
from app.services.audit_service import get_audit_service
from app.services.authentication import get_authentication_service
from app.services.authorization import get_authorization_service
from app.services.traffic_engine import reset_traffic_engine


def create_repository() -> SQLiteRepository:
    """Create and initialize the SQLite repository."""
    settings = get_settings()
    repo = SQLiteRepository(settings.database_url)
    repo.initialize()
    return repo


def init_services(repo: SQLiteRepository) -> None:
    """Initialize global services with the repository."""
    # Reset global singletons to ensure they use the current repository
    reset_traffic_engine()
    reset_advisory_service()
    get_authentication_service(repo)
    get_authorization_service(repo)
    get_audit_service(repo)


def main() -> None:
    """Main entry point for the Streamlit dashboard."""
    st.set_page_config(
        page_title="SmartRoad - Traffic Advisory Dashboard",
        page_icon="🚦",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    # Hide the auto-generated Streamlit sidebar navigation (stSidebarNav)
    # We use our own custom sidebar rendered via st.sidebar.radio()
    st.markdown(
        """
        <style>
            [data-testid="stSidebarNav"] {display: none;}
        </style>
        """,
        unsafe_allow_html=True,
    )

    # Initialize session state
    init_session_state()

    # Create repository and initialize services
    if "repository" not in st.session_state:
        st.session_state.repository = create_repository()
        init_services(st.session_state.repository)

    repo = st.session_state.repository
    auth_service = get_authentication_service(repo)
    authz_service = get_authorization_service(repo)

    # Check authentication
    if not check_authentication(auth_service):
        render_login_page(auth_service)
        return

    # User is authenticated - render sidebar and main content
    current_user = get_current_user()
    get_current_token()

    if current_user is None:
        # Session expired or invalid
        logout()
        st.rerun()

    # Check if user is still active
    if current_user.status.value != "active":
        logout()
        st.error("Your account has been deactivated. Please contact an administrator.")
        st.stop()

    # Render sidebar navigation
    selected_page = render_sidebar(current_user, authz_service)

    # Route to appropriate page
    page_routes = {
        "overview": lambda: render_overview_page(repo, authz_service, current_user),
        "road_detail": lambda: render_road_detail_page(
            repo, authz_service, current_user
        ),
        "devices": lambda: render_devices_page(repo, authz_service, current_user),
        "advisories": lambda: render_advisories_page(repo, authz_service, current_user),
        "security_centre": lambda: render_security_centre_page(
            repo, authz_service, current_user
        ),
        "user_management": lambda: render_user_management_page(
            repo, authz_service, current_user
        ),
        "sensor_simulator": lambda: render_sensor_simulator_page(
            repo, authz_service, current_user
        ),
        "weather": lambda: render_weather_page(repo, authz_service, current_user),
    }

    if selected_page in page_routes:
        page_routes[selected_page]()
    else:
        render_overview_page(repo, authz_service, current_user)


def render_sensor_simulator_page(repo, authz_service, current_user):
    """Render sensor simulator page."""
    from app.dashboard.pages.sensor_simulator import (
        render_sensor_simulator_page as _render,
    )

    _render(repo, authz_service, current_user)


def render_weather_page(repo, authz_service, current_user):
    """Render weather page."""
    from app.dashboard.pages.weather import render_weather_page as _render

    _render(repo, authz_service, current_user)


if __name__ == "__main__":
    main()
