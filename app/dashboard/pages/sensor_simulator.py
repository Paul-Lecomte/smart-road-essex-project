"""
Sensor simulator page for Streamlit dashboard.
"""

import json
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path

# When Streamlit executes this page directly, sys.path[0] is the pages
# folder and app/dashboard/app.py can shadow the `app` package. Ensure the
# project root (where the real `app` package lives) takes precedence.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_PROJECT_ROOT) in sys.path:
    sys.path.remove(str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT))


import streamlit as st

from app.core.security import get_security_manager
from app.models.device import Device, DeviceType
from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.authorization import AuthorizationService
from app.services.security_pipeline import get_security_pipeline


def render_sensor_simulator_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the sensor simulator page.

    Args:
        repo: Data repository.
        authz_service: Authorization service.
        current_user: Currently authenticated user.
    """
    # Check permission
    if current_user.role.value not in ("admin", "operator"):
        st.error("You don't have permission to use the sensor simulator.")
        return

    # Get accessible roads
    all_roads = repo.list_roads()
    accessible_roads = _get_accessible_roads(current_user, authz_service, all_roads)

    # Get devices for accessible roads
    devices = []
    for road in accessible_roads:
        devices.extend(repo.get_devices_by_road(road.road_id))

    # Filter active devices
    active_devices = [d for d in devices if d.status.value == "active"]

    if not active_devices:
        st.warning("No active devices available for your assigned roads.")
        return

    st.title("Sensor Simulator")
    st.caption("Submit synthetic sensor readings through the secure pipeline")

    # Device selector
    device_options = {
        f"{d.device_id} ({d.device_type.value}, {d.road_id})": d for d in active_devices
    }
    selected_label = st.selectbox("Select Device", options=list(device_options.keys()))
    device = device_options[selected_label]

    st.info(
        f"Device: **{device.device_id}** | Type: **{device.device_type.value}** | Road: **{device.road_id}**"
    )

    # Reading form based on device type
    if device.device_type == DeviceType.CAMERA:
        _render_camera_form(device, repo)
    elif device.device_type == DeviceType.SPEED_SENSOR:
        _render_speed_sensor_form(device, repo)
    elif device.device_type == DeviceType.TRAFFIC_LIGHT:
        _render_traffic_light_form(device, repo)


def _get_accessible_roads(
    user: User, authz_service: AuthorizationService, all_roads: list
) -> list:
    """Get roads accessible to the user."""
    if user.role.value == "admin":
        return all_roads
    return [
        road for road in all_roads if authz_service.can_access_road(user, road.road_id)
    ]


def _render_camera_form(device: Device, repo: SmartRoadRepository) -> None:
    """Render camera reading submission form."""
    st.subheader("Camera Reading")

    with st.form("camera_reading_form"):
        vehicle_count = st.number_input(
            "Vehicle Count", min_value=0, max_value=500, value=25
        )
        nonce = st.text_input(
            "Nonce (32+ chars)", placeholder="Enter unique nonce", value=""
        )
        signature = st.text_input(
            "HMAC Signature", placeholder="Enter HMAC-SHA256 signature", value=""
        )

        submitted = st.form_submit_button("Submit Reading", use_container_width=True)

        if submitted:
            if not nonce or len(nonce) < 32:
                st.error("Nonce must be at least 32 characters.")
            elif not signature:
                st.error("Signature is required.")
            else:
                _submit_camera_reading(device, vehicle_count, nonce, signature, repo)


def _render_speed_sensor_form(device: Device, repo: SmartRoadRepository) -> None:
    """Render speed sensor reading submission form."""
    st.subheader("Speed Sensor Reading")

    with st.form("speed_sensor_reading_form"):
        average_speed = st.number_input(
            "Average Speed (km/h)", min_value=0.0, max_value=200.0, value=50.0, step=0.1
        )
        vehicle_count = st.number_input(
            "Vehicle Count", min_value=0, max_value=500, value=20
        )
        nonce = st.text_input(
            "Nonce (32+ chars)", placeholder="Enter unique nonce", value=""
        )
        signature = st.text_input(
            "HMAC Signature", placeholder="Enter HMAC-SHA256 signature", value=""
        )

        submitted = st.form_submit_button("Submit Reading", use_container_width=True)

        if submitted:
            if not nonce or len(nonce) < 32:
                st.error("Nonce must be at least 32 characters.")
            elif not signature:
                st.error("Signature is required.")
            else:
                _submit_speed_sensor_reading(
                    device, average_speed, vehicle_count, nonce, signature, repo
                )


def _render_traffic_light_form(device: Device, repo: SmartRoadRepository) -> None:
    """Render traffic light reading submission form."""
    st.subheader("Traffic Light Reading")

    with st.form("traffic_light_reading_form"):
        signal_phase = st.selectbox("Signal Phase", options=["RED", "YELLOW", "GREEN"])
        fault_status = st.selectbox("Fault Status", options=["NONE", "FAULT"])
        nonce = st.text_input(
            "Nonce (32+ chars)", placeholder="Enter unique nonce", value=""
        )
        signature = st.text_input(
            "HMAC Signature", placeholder="Enter HMAC-SHA256 signature", value=""
        )

        submitted = st.form_submit_button("Submit Reading", use_container_width=True)

        if submitted:
            if not nonce or len(nonce) < 32:
                st.error("Nonce must be at least 32 characters.")
            elif not signature:
                st.error("Signature is required.")
            else:
                _submit_traffic_light_reading(
                    device, signal_phase, fault_status, nonce, signature, repo
                )


def _submit_camera_reading(
    device: Device,
    vehicle_count: int,
    nonce: str,
    signature: str,
    repo: SmartRoadRepository,
) -> None:
    """Submit camera reading through security pipeline."""
    pipeline = get_security_pipeline(repo)
    security = get_security_manager()

    timestamp = datetime.now(UTC)
    timestamp_str = timestamp.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    timestamp_unix = timestamp.timestamp()

    reading_id = f"rdg_{secrets.token_hex(8)}"
    payload_dict = {
        "reading_id": reading_id,
        "device_id": device.device_id,
        "road_id": device.road_id,
        "timestamp": timestamp_str,
        "reading_type": "camera",
        "vehicle_count": vehicle_count,
        "nonce": nonce,
    }
    payload_bytes = json.dumps(payload_dict, sort_keys=True, separators=(",", ":")).encode()

    # Compute HMAC signature server-side using device's secret key
    computed_signature = security.generate_hmac(payload_bytes, device.secret_key.encode())

    with st.spinner("Processing through security pipeline..."):
        result = pipeline.process_reading(
            payload=payload_bytes,
            signature=computed_signature,
            timestamp=timestamp_unix,
            nonce=nonce,
        )

    _display_pipeline_result(result)


def _submit_speed_sensor_reading(
    device: Device,
    average_speed: float,
    vehicle_count: int,
    nonce: str,
    signature: str,
    repo: SmartRoadRepository,
) -> None:
    """Submit speed sensor reading through security pipeline."""
    pipeline = get_security_pipeline(repo)
    security = get_security_manager()

    timestamp = datetime.now(UTC)
    timestamp_str = timestamp.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    timestamp_unix = timestamp.timestamp()

    reading_id = f"rdg_{secrets.token_hex(8)}"
    payload_dict = {
        "reading_id": reading_id,
        "device_id": device.device_id,
        "road_id": device.road_id,
        "timestamp": timestamp_str,
        "reading_type": "speed_sensor",
        "average_speed": average_speed,
        "vehicle_count": vehicle_count,
        "nonce": nonce,
    }
    payload_bytes = json.dumps(payload_dict, sort_keys=True, separators=(",", ":")).encode()

    # Compute HMAC signature server-side using device's secret key
    computed_signature = security.generate_hmac(payload_bytes, device.secret_key.encode())

    with st.spinner("Processing through security pipeline..."):
        result = pipeline.process_reading(
            payload=payload_bytes,
            signature=computed_signature,
            timestamp=timestamp_unix,
            nonce=nonce,
        )

    _display_pipeline_result(result)


def _submit_traffic_light_reading(
    device: Device,
    signal_phase: str,
    fault_status: str,
    nonce: str,
    signature: str,
    repo: SmartRoadRepository,
) -> None:
    """Submit traffic light reading through security pipeline."""
    pipeline = get_security_pipeline(repo)
    security = get_security_manager()

    timestamp = datetime.now(UTC)
    timestamp_str = timestamp.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    timestamp_unix = timestamp.timestamp()

    reading_id = f"rdg_{secrets.token_hex(8)}"
    payload_dict = {
        "reading_id": reading_id,
        "device_id": device.device_id,
        "road_id": device.road_id,
        "timestamp": timestamp_str,
        "reading_type": "traffic_light",
        "signal_phase": signal_phase,
        "fault_status": fault_status,
        "nonce": nonce,
    }
    payload_bytes = json.dumps(payload_dict, sort_keys=True, separators=(",", ":")).encode()

    # Compute HMAC signature server-side using device's secret key
    computed_signature = security.generate_hmac(payload_bytes, device.secret_key.encode())

    with st.spinner("Processing through security pipeline..."):
        result = pipeline.process_reading(
            payload=payload_bytes,
            signature=computed_signature,
            timestamp=timestamp_unix,
            nonce=nonce,
        )

    _display_pipeline_result(result)


def _display_pipeline_result(result) -> None:
    """Display security pipeline processing result."""
    if result.success:
        st.success("[Success] Reading accepted and processed!")
        if result.reading:
            st.write(f"**Reading ID:** {result.reading.reading_id}")
            st.write(f"**Type:** {result.reading.reading_type.value}")
            st.write(f"**Road:** {result.reading.road_id}")

        if result.audit_event:
            with st.expander("Audit Event"):
                st.write(f"**Event ID:** {result.audit_event.event_id}")
                st.write(f"**Type:** {result.audit_event.event_type.value}")
                st.write(f"**Severity:** {result.audit_event.severity.value}")
                st.write(f"**Description:** {result.audit_event.description}")
    else:
        st.error("[Rejected] Reading rejected!")
        st.write(f"**Error:** {result.error_code}")
        st.write(f"**Message:** {result.error_message}")

        if result.audit_event:
            with st.expander("Audit Event (Rejection)"):
                st.write(f"**Event ID:** {result.audit_event.event_id}")
                st.write(f"**Type:** {result.audit_event.event_type.value}")
                st.write(f"**Severity:** {result.audit_event.severity.value}")
                st.write(f"**Description:** {result.audit_event.description}")
