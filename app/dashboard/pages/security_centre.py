"""
Security Centre page for Streamlit dashboard.
"""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

# When Streamlit executes this page directly, sys.path[0] is the pages
# folder and app/dashboard/app.py can shadow the `app` package. Ensure the
# project root (where the real `app` package lives) takes precedence.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_PROJECT_ROOT) in sys.path:
    sys.path.remove(str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT))


import streamlit as st

from app.models.audit_event import AuditEventSeverity, AuditEventType
from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.audit_service import get_audit_service
from app.services.authorization import AuthorizationService


def render_security_centre_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the security centre page.

    Args:
        repo: Data repository.
        authz_service: Authorization service.
        current_user: Currently authenticated user.
    """
    # Check permission
    can_view_events = authz_service.check_permission(current_user, "view_events")
    if not can_view_events:
        st.error("You don't have permission to view security events.")
        return

    is_admin = current_user.role.value == "admin"

    st.title("Security Centre")

    get_audit_service(repo)

    # Tabs
    if is_admin:
        tab1, tab2, tab3, tab4 = st.tabs(
            ["Audit Events", "Login Activity", "Rejected Readings", "Device Management"]
        )
    else:
        tab1, tab2, tab3 = st.tabs(
            ["Audit Events", "Login Activity", "Rejected Readings"]
        )

    with tab1:
        _render_audit_events(repo, current_user)

    with tab2:
        _render_login_activity(repo, current_user)

    with tab3:
        _render_rejected_readings(repo, current_user)

    if is_admin:
        with tab4:
            _render_device_security(repo, current_user)


def _render_audit_events(repo: SmartRoadRepository, current_user: User) -> None:
    """Render audit events with filtering."""
    st.subheader("Audit Events")

    # Filters
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        event_types = ["All"] + [e.value for e in AuditEventType]
        selected_type = st.selectbox("Event Type", options=event_types)
        event_type_filter = (
            None if selected_type == "All" else AuditEventType(selected_type)
        )

    with col2:
        severities = ["All"] + [s.value for s in AuditEventSeverity]
        selected_severity = st.selectbox("Severity", options=severities)
        severity_filter = (
            None
            if selected_severity == "All"
            else AuditEventSeverity(selected_severity)
        )

    with col3:
        actor_id = st.text_input("Actor ID (optional)")

    with col4:
        hours = st.number_input("Hours Back", min_value=1, max_value=168, value=24)
        since = datetime.now(UTC) - timedelta(hours=hours)

    # Get events
    events = repo.get_events(
        limit=100,
        event_type=event_type_filter,
        actor_id=actor_id if actor_id else None,
        since=since,
    )

    # Filter by severity in memory (not in repo query)
    if severity_filter:
        events = [e for e in events if e.severity == severity_filter]

    if events:
        event_data = []
        for event in events:
            severity_label = {
                "INFO": "[INFO]",
                "WARNING": "[WARNING]",
                "CRITICAL": "[CRITICAL]",
            }.get(event.severity.value, "")

            event_data.append(
                {
                    "Time": event.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "Type": event.event_type.value,
                    "Severity": f"{severity_label} {event.severity.value}",
                    "Actor": f"{event.actor_id} ({event.actor_type})",
                    "Description": event.description,
                    "Road": event.road_id or "N/A",
                    "Device": event.device_id or "N/A",
                }
            )

        st.dataframe(event_data, use_container_width=True, hide_index=True)
    else:
        st.info("No events found matching criteria.")


def _render_login_activity(repo: SmartRoadRepository, current_user: User) -> None:
    """Render login activity."""
    st.subheader("Login Activity")

    # Get login events from last 7 days
    since = datetime.now(UTC) - timedelta(days=7)
    events = repo.get_events(
        limit=200,
        since=since,
    )

    # Filter for login events
    login_events = [
        e
        for e in events
        if e.event_type in (AuditEventType.LOGIN_SUCCESS, AuditEventType.LOGIN_FAILED)
    ]

    if login_events:
        # Separate success and failure
        successes = [
            e for e in login_events if e.event_type == AuditEventType.LOGIN_SUCCESS
        ]
        failures = [
            e for e in login_events if e.event_type == AuditEventType.LOGIN_FAILED
        ]

        col1, col2 = st.columns(2)
        with col1:
            st.metric("Successful Logins", len(successes))
        with col2:
            st.metric("Failed Logins", len(failures))

        st.divider()

        # Show recent login attempts
        st.write("**Recent Login Attempts**")
        login_data = []
        for event in sorted(login_events, key=lambda x: x.timestamp, reverse=True)[:50]:
            status = (
                "[Success]"
                if event.event_type == AuditEventType.LOGIN_SUCCESS
                else "[Failed]"
            )
            login_data.append(
                {
                    "Time": event.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "Status": status,
                    "User": event.actor_id,
                    "Details": event.description,
                }
            )

        st.dataframe(login_data, use_container_width=True, hide_index=True)
    else:
        st.info("No login activity in the last 7 days.")


def _render_rejected_readings(repo: SmartRoadRepository, current_user: User) -> None:
    """Render rejected device readings."""
    st.subheader("Rejected Sensor Readings")

    # Get rejected reading events from last 7 days
    since = datetime.now(UTC) - timedelta(days=7)
    events = repo.get_events(
        limit=200,
        event_type=AuditEventType.READING_REJECTED,
        since=since,
    )

    if events:
        rejected_data = []
        for event in events:
            metadata = event.metadata or {}
            rejected_data.append(
                {
                    "Time": event.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    "Device": event.device_id,
                    "Road": event.road_id or "N/A",
                    "Error Type": next((v for k, v in metadata if k == "error_type"), "Unknown"),
                    "Reason": next((v for k, v in metadata if k == "reason"), event.description),
                    "Severity": event.severity.value,
                }
            )

        st.dataframe(rejected_data, use_container_width=True, hide_index=True)

        # Summary by error type
        st.divider()
        st.write("**Rejection Summary**")
        error_counts = {}
        for event in events:
            metadata = event.metadata or {}
            error_type = metadata.get("error_type", "Unknown")
            error_counts[error_type] = error_counts.get(error_type, 0) + 1

        for error_type, count in sorted(
            error_counts.items(), key=lambda x: x[1], reverse=True
        ):
            st.write(f"- {error_type}: {count}")
    else:
        st.info("No rejected readings in the last 7 days.")


def _render_device_security(repo: SmartRoadRepository, current_user: User) -> None:
    """Render device security status (Admin only)."""
    st.subheader("Device Security Status")

    devices = repo.list_devices()

    if not devices:
        st.info("No devices registered.")
        return

    # Count by status
    active_count = sum(1 for d in devices if d.status.value == "active")
    inactive_count = sum(1 for d in devices if d.status.value == "inactive")
    revoked_count = sum(1 for d in devices if d.status.value == "revoked")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Active", active_count)
    with col2:
        st.metric("Inactive", inactive_count)
    with col3:
        st.metric("Revoked", revoked_count)

    st.divider()

    # Device list with security info
    st.write("**Device Details**")
    device_data = []
    for device in devices:
        device_data.append(
            {
                "Device ID": device.device_id,
                "Type": device.device_type.value,
                "Road": device.road_id,
                "Status": device.status.value,
                "Registered": (
                    device.registered_at.strftime("%Y-%m-%d")
                    if device.registered_at
                    else "N/A"
                ),
                "Last Seen": (
                    device.last_seen.strftime("%Y-%m-%d %H:%M")
                    if device.last_seen
                    else "Never"
                ),
                "Key Rotated": (
                    device.last_key_rotation.strftime("%Y-%m-%d")
                    if device.last_key_rotation
                    else "Never"
                ),
            }
        )

    st.dataframe(device_data, use_container_width=True, hide_index=True)
