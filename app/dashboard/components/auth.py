"""
Authentication components for Streamlit dashboard.
"""

from datetime import UTC, datetime

import streamlit as st

from app.models.user import User, UserRole
from app.services.authentication import AuthenticationService


def init_session_state() -> None:
    """Initialize session state variables."""
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if "user" not in st.session_state:
        st.session_state.user = None
    if "token" not in st.session_state:
        st.session_state.token = None
    if "token_expiry" not in st.session_state:
        st.session_state.token_expiry = None


def check_authentication(auth_service: AuthenticationService) -> bool:
    """
    Check if user is authenticated and session is valid.

    Args:
        auth_service: Authentication service instance.

    Returns:
        True if authenticated, False otherwise.
    """
    if not st.session_state.authenticated:
        return False

    token = st.session_state.token
    if not token:
        return False

    # Validate session
    user = auth_service.validate_user_session(token)
    if user is None:
        # Session expired or invalid
        st.session_state.authenticated = False
        st.session_state.user = None
        st.session_state.token = None
        st.session_state.token_expiry = None
        return False

    # Update session state with current user
    st.session_state.user = user
    return True


def get_current_user() -> User | None:
    """Get the currently authenticated user."""
    return st.session_state.get("user")


def get_current_token() -> str | None:
    """Get the current session token."""
    return st.session_state.get("token")


def login(
    username: str, password: str, auth_service: AuthenticationService
) -> tuple[bool, str]:
    """
    Attempt to log in a user.

    Args:
        username: Username.
        password: Password.
        auth_service: Authentication service instance.

    Returns:
        Tuple of (success, message).
    """
    try:
        user, token = auth_service.authenticate_user(username, password)
        st.session_state.authenticated = True
        st.session_state.user = user
        st.session_state.token = token
        st.session_state.token_expiry = datetime.now(UTC)
        return True, "Login successful"
    except (ValueError, KeyError, RuntimeError) as e:
        return False, str(e)


def logout() -> None:
    """Log out the current user."""
    token = st.session_state.get("token")
    if token:
        # We could call auth_service.logout(token) here if needed
        pass

    st.session_state.authenticated = False
    st.session_state.user = None
    st.session_state.token = None
    st.session_state.token_expiry = None


def has_permission(
    permission: str, authz_service, user: User, road_id: str | None = None
) -> bool:
    """
    Check if user has a specific permission.

    Args:
        permission: Permission name.
        authz_service: Authorization service instance.
        user: User to check.
        road_id: Optional road ID for road-level permissions.

    Returns:
        True if user has permission, False otherwise.
    """
    return authz_service.check_permission(user, permission, road_id)


def can_access_road(user: User, road_id: str, authz_service) -> bool:
    """
    Check if user can access a specific road.

    Args:
        user: User to check.
        road_id: Road ID.
        authz_service: Authorization service instance.

    Returns:
        True if user can access road, False otherwise.
    """
    return authz_service.can_access_road(user, road_id)


def get_accessible_roads(user: User, authz_service, all_roads: list) -> list:
    """
    Get list of roads the user can access.

    Args:
        user: User to check.
        authz_service: Authorization service instance.
        all_roads: List of all roads.

    Returns:
        List of accessible roads.
    """
    if user.role == UserRole.ADMIN:
        return all_roads
    return [
        road for road in all_roads if can_access_road(user, road.road_id, authz_service)
    ]
