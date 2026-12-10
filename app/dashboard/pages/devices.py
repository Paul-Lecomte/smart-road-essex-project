"""
Devices page for Streamlit dashboard.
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

from app.models.device import DeviceStatus, DeviceType
from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.authorization import AuthorizationService
from app.services.device_service import get_device_service


def render_devices_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the devices management page (Admin only).

    Args:
        repo: Data repository.
        authz_service: Authorization service.
        current_user: Currently authenticated user.
    """
    # Check permission
    if not authz_service.check_permission(current_user, "manage_devices"):
        st.error("You don't have permission to manage devices.")
        return

    st.title("📷 Device Management")

    device_service = get_device_service(repo)

    # Tabs for different actions
    tab1, tab2, tab3 = st.tabs(
        ["Registered Devices", "Register New Device", "Device Actions"]
    )

    with tab1:
        _render_device_list(repo, device_service)

    with tab2:
        _render_register_device(device_service, current_user)

    with tab3:
        _render_device_actions(repo, device_service, current_user)


def _render_device_list(repo: SmartRoadRepository, device_service) -> None:
    """Render list of all registered devices."""
    st.subheader("Registered Devices")

    devices = repo.list_devices()

    if not devices:
        st.info("No devices registered.")
        return

    device_data = []
    for device in devices:
        device_data.append(
            {
                "Device ID": device.device_id,
                "Type": device.device_type.value,
                "Road": device.road_id,
                "Status": device.status.value,
                "Registered": (
                    device.registered_at.strftime("%Y-%m-%d %H:%M")
                    if device.registered_at
                    else "N/A"
                ),
                "Last Seen": (
                    device.last_seen.strftime("%Y-%m-%d %H:%M")
                    if device.last_seen
                    else "Never"
                ),
                "Key Rotated": (
                    device.last_key_rotation.strftime("%Y-%m-%d %H:%M")
                    if device.last_key_rotation
                    else "Never"
                ),
            }
        )

    st.dataframe(device_data, use_container_width=True, hide_index=True)


def _render_register_device(device_service, current_user: User) -> None:
    """Render form to register a new device."""
    st.subheader("Register New Device")

    with st.form("register_device_form"):
        device_id = st.text_input(
            "Device ID", placeholder="e.g., cam_001, speed_002, light_003"
        )
        device_type = st.selectbox("Device Type", options=[t.value for t in DeviceType])
        road_id = st.text_input("Road ID", placeholder="e.g., ROAD_A, ROAD_B, ROAD_C")
        submitted = st.form_submit_button("Register Device", use_container_width=True)

        if submitted:
            if not device_id or not device_type or not road_id:
                st.error("All fields are required.")
            else:
                try:
                    device = device_service.register_device(
                        admin_user=current_user,
                        device_type=DeviceType(device_type),
                        road_id=road_id,
                        name=device_id,
                    )
                    st.success(f"Device {device.device_id} registered successfully!")
                    st.info(f"Device Secret: {device.secret_key}")
                    st.warning("Save this secret! It will not be shown again.")
                    st.rerun()
                except (ValueError, KeyError, RuntimeError) as e:
                    st.error(f"Registration failed: {e}")


def _render_device_actions(
    repo: SmartRoadRepository, device_service, current_user: User
) -> None:
    """Render device action forms."""
    st.subheader("Device Actions")

    devices = repo.list_devices()
    if not devices:
        st.info("No devices available.")
        return

    device_options = {f"{d.device_id} ({d.road_id})": d for d in devices}
    selected_label = st.selectbox("Select Device", options=list(device_options.keys()))
    device = device_options[selected_label]

    col1, col2 = st.columns(2)

    with col1:
        st.write("**Revoke Device**")
        if st.button("Revoke Device", type="secondary", use_container_width=True):
            try:
                device_service.revoke_device(
                    admin_user=current_user,
                    device_id=device.device_id,
                )
                st.success(f"Device {device.device_id} revoked.")
                st.rerun()
            except (ValueError, KeyError, RuntimeError) as e:
                st.error(f"Revocation failed: {e}")

    with col2:
        st.write("**Rotate Device Key**")
        if st.button("Rotate Key", type="secondary", use_container_width=True):
            try:
                new_device = device_service.rotate_device_key(
                    admin_user=current_user,
                    device_id=device.device_id,
                )
                st.success(f"Key rotated for {device.device_id}!")
                st.info(f"New Secret: {new_device.secret_key}")
                st.warning("Save this secret! It will not be shown again.")
                st.rerun()
            except (ValueError, KeyError, RuntimeError) as e:
                st.error(f"Key rotation failed: {e}")

    # Change status
    st.write("**Change Device Status**")
    new_status = st.selectbox(
        "New Status",
        options=[s.value for s in DeviceStatus],
        index=[s.value for s in DeviceStatus].index(device.status.value),
    )
    if st.button("Update Status", use_container_width=True):
        try:
            device_service.change_device_status(
                admin_user=current_user,
                device_id=device.device_id,
                new_status=DeviceStatus(new_status),
            )
            st.success(f"Device status updated to {new_status}.")
            st.rerun()
        except (ValueError, KeyError, RuntimeError) as e:
            st.error(f"Status update failed: {e}")
