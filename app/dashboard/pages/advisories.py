"""
Advisories page for Streamlit dashboard.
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

from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.advisory_service import get_advisory_service
from app.services.authorization import AuthorizationService
from app.services.traffic_engine import get_traffic_engine


def render_advisories_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the advisories page.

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

    st.title("📋 Traffic Advisories")

    advisory_service = get_advisory_service(repo)
    traffic_engine = get_traffic_engine(repo)

    # Road selector for generating new advisory
    st.subheader("Generate Advisory")
    road_options = {f"{road.name} ({road.road_id})": road for road in accessible_roads}
    selected_road_label = st.selectbox("Select Road", options=list(road_options.keys()))
    selected_road = road_options[selected_road_label]

    if st.button("Generate Advisory", use_container_width=True):
        try:
            advisory_service.generate_advisory(selected_road.road_id)
            st.success(f"Advisory generated for {selected_road.name}")
            st.rerun()
        except (ValueError, KeyError, RuntimeError) as e:
            st.error(f"Failed to generate advisory: {e}")

    st.divider()

    # Current advisories for each accessible road
    st.subheader("Current Advisories")

    for road in accessible_roads:
        with st.expander(f"{road.name} ({road.road_id})", expanded=True):
            _render_road_advisory(road, advisory_service, traffic_engine)

    st.divider()

    # Advisory history
    st.subheader("Advisory History")

    road_history_options = {"All Roads": None}
    road_history_options.update(
        {f"{road.name} ({road.road_id})": road.road_id for road in accessible_roads}
    )

    selected_history_label = st.selectbox(
        "Filter by Road", options=list(road_history_options.keys())
    )
    selected_history_road = road_history_options[selected_history_label]

    advisories = []
    if selected_history_road:
        advisories = advisory_service.get_road_advisories(
            selected_history_road, limit=50
        )
    else:
        for road in accessible_roads:
            advisories.extend(
                advisory_service.get_road_advisories(road.road_id, limit=20)
            )

    # Sort by created_at descending
    advisories.sort(key=lambda a: a.created_at, reverse=True)

    if advisories:
        advisory_data = []
        for adv in advisories[:50]:
            # Find road name
            road_name = next(
                (r.name for r in accessible_roads if r.road_id == adv.road_id),
                adv.road_id,
            )

            # Check if expired
            is_expired = adv.is_expired()
            status_display = f"{adv.status.value}" + (
                " ⚠️ EXPIRED" if is_expired else ""
            )

            advisory_data.append(
                {
                    "Road": road_name,
                    "Advisory ID": adv.advisory_id,
                    "Status": status_display,
                    "Message": adv.message,
                    "Avg Speed": (
                        f"{adv.average_speed:.1f}" if adv.average_speed else "N/A"
                    ),
                    "Vehicles": adv.vehicle_count if adv.vehicle_count else "N/A",
                    "Created": adv.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                    "Expires": adv.expires_at.strftime("%Y-%m-%d %H:%M:%S"),
                }
            )

        st.dataframe(advisory_data, use_container_width=True, hide_index=True)
    else:
        st.info("No advisories found.")


def _get_accessible_roads(
    user: User, authz_service: AuthorizationService, all_roads: list
) -> list:
    """Get roads accessible to the user."""
    if user.role.value == "admin":
        return all_roads
    return [
        road for road in all_roads if authz_service.can_access_road(user, road.road_id)
    ]


def _render_road_advisory(road, advisory_service, traffic_engine) -> None:
    """Render advisory for a single road."""
    advisory = advisory_service.get_latest_advisory(road.road_id)

    if advisory:
        is_expired = advisory.is_expired()

        col1, col2, col3 = st.columns(3)
        with col1:
            status_color = (
                "🔴"
                if advisory.status.value == "CONGESTION_REVIEW"
                else "🟢" if advisory.status.value == "NORMAL" else "🟡"
            )
            st.metric("Status", f"{status_color} {advisory.status.value}")
        with col2:
            if advisory.average_speed:
                st.metric("Avg Speed", f"{advisory.average_speed:.1f} km/h")
        with col3:
            if advisory.vehicle_count:
                st.metric("Vehicles", advisory.vehicle_count)

        if is_expired:
            st.warning("⚠️ This advisory has expired")

        st.write(f"**Message:** {advisory.message}")
        st.caption(f"Created: {advisory.created_at} | Expires: {advisory.expires_at}")

        if advisory.signature:
            with st.expander("Technical Details"):
                st.write(f"**Advisory ID:** {advisory.advisory_id}")
                st.write(f"**Signature:** {advisory.signature}")
    else:
        st.info("No advisory available for this road.")

        # Show traffic engine evaluation
        status = traffic_engine.evaluate_road(road.road_id)
        if status.get("status") != "NO_DATA":
            st.write(f"**Engine Status:** {status.get('status')}")
            st.write(f"**Message:** {status.get('message')}")
