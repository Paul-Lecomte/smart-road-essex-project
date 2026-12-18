"""
Overview page for Streamlit dashboard.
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


import plotly.express as px
import streamlit as st

from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.advisory_service import get_advisory_service
from app.services.authorization import AuthorizationService
from app.services.traffic_engine import get_traffic_engine


def render_overview_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the overview page with road status summary.

    Args:
        repo: Data repository.
        authz_service: Authorization service.
        current_user: Currently authenticated user.
    """
    st.title("Road Overview")

    # Get accessible roads
    all_roads = repo.list_roads()
    accessible_roads = _get_accessible_roads(current_user, authz_service, all_roads)

    if not accessible_roads:
        st.warning("You don't have access to any roads.")
        return

    # Get traffic engine and advisory service
    traffic_engine = get_traffic_engine(repo)
    advisory_service = get_advisory_service(repo)

    # Evaluate all accessible roads
    road_statuses = {}
    for road in accessible_roads:
        try:
            status_str = traffic_engine.evaluate_road(road.road_id)
            road_data = traffic_engine.get_road_data(road.road_id)
            road_statuses[road.road_id] = {
                "status": status_str,
                "message": _status_message(status_str),
                "average_speed": road_data.average_speed,
                "vehicle_count": road_data.total_vehicle_count,
            }
        except (ValueError, KeyError, RuntimeError) as e:
            st.error(f"Error evaluating {road.name}: {e}")
            road_statuses[road.road_id] = {"status": "ERROR", "message": str(e)}

    # Summary metrics
    _render_summary_metrics(road_statuses)

    st.divider()

    # Road cards
    _render_road_cards(accessible_roads, road_statuses, advisory_service)

    st.divider()

    # Status distribution chart
    _render_status_distribution(road_statuses)

    # Recent advisories
    _render_recent_advisories(accessible_roads, advisory_service)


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


def _render_summary_metrics(road_statuses: dict) -> None:
    """Render summary metric cards."""
    total = len(road_statuses)
    congestion = sum(
        1 for s in road_statuses.values() if s.get("status") == "CONGESTION_REVIEW"
    )
    normal = sum(1 for s in road_statuses.values() if s.get("status") == "NORMAL")
    no_data = sum(1 for s in road_statuses.values() if s.get("status") == "NO_DATA")
    error = sum(1 for s in road_statuses.values() if s.get("status") == "ERROR")

    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        st.metric("Monitored Roads", total)
    with col2:
        st.metric("Congestion Review", congestion, delta_color="inverse")
    with col3:
        st.metric("Normal", normal)
    with col4:
        st.metric("No Data", no_data)
    with col5:
        if error > 0:
            st.metric("Errors", error, delta_color="inverse")


def _render_road_cards(roads: list, road_statuses: dict, advisory_service) -> None:
    """Render individual road status cards."""
    st.subheader("Road Status")

    # Create columns for road cards (max 3 per row)
    for i in range(0, len(roads), 3):
        cols = st.columns(3)
        for j, road in enumerate(roads[i : i + 3]):
            with cols[j]:
                _render_road_card(
                    road, road_statuses.get(road.road_id, {}), advisory_service
                )


def _render_road_card(road, status: dict, advisory_service) -> None:
    """Render a single road card."""
    road_status = status.get("status", "UNKNOWN")
    message = status.get("message", "No data available")
    avg_speed = status.get("average_speed")
    vehicle_count = status.get("vehicle_count")

    # Status color and label
    status_config = {
        "NORMAL": ("Normal", "green"),
        "CONGESTION_REVIEW": ("Congestion Review", "red"),
        "NO_DATA": ("No Data", "orange"),
        "ERROR": ("Error", "gray"),
    }

    label, _color = status_config.get(road_status, ("Unknown", "gray"))

    with st.container(border=True):
        st.markdown(f"### {road.name} ({road.road_id})")
        st.markdown(f"**Status:** **{label}**")

        if avg_speed is not None:
            st.metric("Average Speed", f"{avg_speed:.1f} km/h")
        if vehicle_count is not None:
            st.metric("Vehicle Count", f"{vehicle_count}")

        st.caption(message)

        # Get latest advisory
        advisory = advisory_service.get_latest_advisory(road.road_id)
        if advisory:
            with st.expander("Latest Advisory"):
                st.write(f"**Status:** {advisory.status.value}")
                st.write(f"**Message:** {advisory.message}")
                st.write(f"**Created:** {advisory.created_at}")
                st.write(f"**Expires:** {advisory.expires_at}")


def _render_status_distribution(road_statuses: dict) -> None:
    """Render status distribution pie chart."""
    st.subheader("Traffic Status Distribution")

    status_counts = {}
    for status in road_statuses.values():
        s = status.get("status", "UNKNOWN")
        status_counts[s] = status_counts.get(s, 0) + 1

    if not status_counts:
        st.info("No data available")
        return

    fig = px.pie(
        values=list(status_counts.values()),
        names=list(status_counts.keys()),
        title="Road Status Distribution",
        color_discrete_map={
            "NORMAL": "#28a745",
            "CONGESTION_REVIEW": "#dc3545",
            "NO_DATA": "#ffc107",
            "ERROR": "#6c757d",
        },
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    st.plotly_chart(fig, use_container_width=True)


def _render_recent_advisories(roads: list, advisory_service) -> None:
    """Render recent advisories table."""
    st.subheader("Recent Advisories")

    advisories = []
    for road in roads:
        road_advisories = (
            [advisory_service.get_latest_advisory(road.road_id)]
            if advisory_service.get_latest_advisory(road.road_id)
            else []
        )
        for adv in road_advisories:
            advisories.append(
                {
                    "Road": road.name,
                    "Status": adv.status.value,
                    "Message": adv.message,
                    "Avg Speed (km/h)": adv.average_speed,
                    "Vehicle Count": adv.vehicle_count,
                    "Created": (
                        adv.created_at.strftime("%Y-%m-%d %H:%M")
                        if adv.created_at
                        else "N/A"
                    ),
                    "Expires": (
                        adv.expires_at.strftime("%Y-%m-%d %H:%M")
                        if adv.expires_at
                        else "N/A"
                    ),
                }
            )

    if advisories:
        st.dataframe(advisories, use_container_width=True, hide_index=True)
    else:
        st.info("No advisories available")
