"""
Road detail page for Streamlit dashboard.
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


import plotly.express as px
import streamlit as st

from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.advisory_service import get_advisory_service
from app.services.authorization import AuthorizationService
from app.services.traffic_engine import get_traffic_engine


def render_road_detail_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the road detail page.

    Args:
        repo: Data repository.
        authz_service: Authorization service.
        current_user: Currently authenticated user.
    """
    # Get accessible roads
    all_roads = repo.list_roads()
    accessible_roads = _get_accessible_roads(current_user, authz_service, all_roads)

    if not accessible_roads:
        st.warning("You don't have access to any roads.")
        return

    # Road selector
    road_options = {f"{road.name} ({road.road_id})": road for road in accessible_roads}
    selected_road_label = st.selectbox("Select Road", options=list(road_options.keys()))
    road = road_options[selected_road_label]

    st.title(f"🛣️ {road.name}")
    st.caption(f"Road ID: {road.road_id}")

    # Get traffic engine and advisory service
    traffic_engine = get_traffic_engine(repo)
    advisory_service = get_advisory_service(repo)

    # Evaluate road
    status_str = traffic_engine.evaluate_road(road.road_id)
    road_data = traffic_engine.get_road_data(road.road_id)
    status = {
        "status": status_str,
        "message": _status_message(status_str),
        "average_speed": road_data.average_speed,
        "vehicle_count": road_data.total_vehicle_count,
    }

    # Current advisory
    advisory = advisory_service.get_latest_advisory(road.road_id)

    # Render sections
    _render_current_status(road, status, advisory)
    st.divider()

    _render_sensor_status(road, road_data)
    st.divider()

    _render_latest_readings(road, repo)
    st.divider()

    _render_historical_charts(road, repo)


def _status_message(status: str) -> str:
    """Human-readable message for a traffic status string."""
    return {
        "NORMAL": "Normal traffic conditions",
        "CONGESTION_REVIEW": "Congestion detected",
        "NO_DATA": "No recent sensor data",
        "ERROR": "Error evaluating road",
    }.get(status, "Unknown status")


def _get_accessible_roads(
    user: User, authz_service: AuthorizationService, all_roads: list
) -> list:
    """Get roads accessible to the user."""
    if user.role.value == "admin":
        return all_roads
    return [
        road for road in all_roads if authz_service.can_access_road(user, road.road_id)
    ]


def _render_current_status(road, status: dict, advisory) -> None:
    """Render current road status and advisory."""
    st.subheader("Current Status")

    road_status = status.get("status", "UNKNOWN")
    message = status.get("message", "No data available")
    avg_speed = status.get("average_speed")
    vehicle_count = status.get("vehicle_count")

    # Status indicator
    status_config = {
        "NORMAL": ("🟢", "Normal", "green"),
        "CONGESTION_REVIEW": ("🔴", "Congestion Review", "red"),
        "NO_DATA": ("🟡", "No Data", "orange"),
        "ERROR": ("⚫", "Error", "gray"),
    }

    icon, label, _color = status_config.get(road_status, ("⚪", "Unknown", "gray"))

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Status", f"{icon} {label}")
    with col2:
        if avg_speed is not None:
            st.metric("Average Speed", f"{avg_speed:.1f} km/h")
        else:
            st.metric("Average Speed", "N/A")
    with col3:
        if vehicle_count is not None:
            st.metric("Vehicle Count", f"{vehicle_count}")
        else:
            st.metric("Vehicle Count", "N/A")

    st.info(message)

    # Advisory details
    if advisory:
        with st.expander("📋 Current Advisory", expanded=True):
            st.write(f"**Advisory ID:** {advisory.advisory_id}")
            st.write(f"**Status:** {advisory.status.value}")
            st.write(f"**Message:** {advisory.message}")
            if advisory.average_speed is not None:
                st.write(f"**Average Speed:** {advisory.average_speed:.1f} km/h")
            if advisory.vehicle_count is not None:
                st.write(f"**Vehicle Count:** {advisory.vehicle_count}")
            st.write(f"**Created:** {advisory.created_at}")
            st.write(f"**Expires:** {advisory.expires_at}")
            if advisory.signature:
                st.write(f"**Signature:** {advisory.signature[:32]}...")


def _render_sensor_status(road, road_data) -> None:
    """Render sensor status for the road."""
    st.subheader("Sensor Status")

    devices = road_data.get("devices", {}) if road_data else {}

    if not devices:
        st.info("No sensors assigned to this road.")
        return

    # Group by device type
    for device_id, data in devices.items():
        device = data.get("device")
        latest_reading = data.get("latest_reading")

        with st.container(border=True):
            col1, col2 = st.columns([3, 1])

            with col1:
                st.write(
                    f"**{device_id}** ({device.device_type.value if device else 'Unknown'})"
                )
                if device:
                    st.caption(f"Status: {device.status.value}")

            with col2:
                if latest_reading:
                    age = (datetime.now(UTC) - latest_reading.timestamp).total_seconds()
                    if age < 300:  # 5 minutes
                        st.success("🟢 Active")
                    elif age < 3600:  # 1 hour
                        st.warning("🟡 Stale")
                    else:
                        st.error("🔴 Inactive")
                else:
                    st.error("🔴 No Data")

            if latest_reading:
                reading = latest_reading
                if reading.reading_type.value == "camera":
                    st.write(f"Vehicle Count: {reading.vehicle_count}")
                elif reading.reading_type.value == "speed_sensor":
                    st.write(f"Average Speed: {reading.average_speed:.1f} km/h")
                    st.write(f"Vehicle Count: {reading.vehicle_count}")
                elif reading.reading_type.value == "traffic_light":
                    st.write(f"Signal Phase: {reading.signal_phase}")
                    st.write(f"Fault Status: {reading.fault_status}")
                st.caption(
                    f"Last reading: {reading.timestamp.strftime('%Y-%m-%d %H:%M:%S')}"
                )


def _render_latest_readings(road, repo: SmartRoadRepository) -> None:
    """Render latest readings table."""
    st.subheader("Latest Readings")

    readings = repo.get_road_readings(road.road_id, limit=20)

    if not readings:
        st.info("No readings available for this road.")
        return

    # Format readings for display
    reading_data = []
    for r in readings:
        reading_data.append(
            {
                "Time": r.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "Device": r.device_id,
                "Type": r.reading_type.value,
                "Vehicle Count": (
                    r.vehicle_count if r.vehicle_count is not None else "N/A"
                ),
                "Avg Speed (km/h)": (
                    f"{r.average_speed:.1f}" if r.average_speed is not None else "N/A"
                ),
                "Signal Phase": r.signal_phase if r.signal_phase else "N/A",
                "Fault": r.fault_status if r.fault_status else "N/A",
            }
        )

    st.dataframe(reading_data, use_container_width=True, hide_index=True)


def _render_historical_charts(road, repo: SmartRoadRepository) -> None:
    """Render historical speed and vehicle count charts."""
    st.subheader("Historical Trends")

    # Get readings from last 24 hours
    since = datetime.now(UTC) - timedelta(hours=24)
    readings = repo.get_road_readings(road.road_id, since=since, limit=500)

    if not readings:
        st.info("No historical data available.")
        return

    # Separate by reading type
    speed_readings = [
        r
        for r in readings
        if r.reading_type.value == "speed_sensor" and r.average_speed is not None
    ]
    camera_readings = [
        r
        for r in readings
        if r.reading_type.value == "camera" and r.vehicle_count is not None
    ]

    col1, col2 = st.columns(2)

    with col1:
        if speed_readings:
            fig = px.line(
                x=[r.timestamp for r in speed_readings],
                y=[r.average_speed for r in speed_readings],
                title="Average Speed (Last 24h)",
                labels={"x": "Time", "y": "Speed (km/h)"},
            )
            fig.add_hline(
                y=20,
                line_dash="dash",
                line_color="red",
                annotation_text="Congestion Threshold",
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No speed sensor data available")

    with col2:
        if camera_readings:
            fig = px.line(
                x=[r.timestamp for r in camera_readings],
                y=[r.vehicle_count for r in camera_readings],
                title="Vehicle Count (Last 24h)",
                labels={"x": "Time", "y": "Vehicle Count"},
            )
            fig.add_hline(
                y=80,
                line_dash="dash",
                line_color="red",
                annotation_text="Congestion Threshold",
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No camera data available")
