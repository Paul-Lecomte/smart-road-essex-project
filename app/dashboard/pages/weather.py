"""
Weather page for Streamlit dashboard.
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


import httpx
import streamlit as st

from app.models.road import Road
from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.authorization import AuthorizationService

# Road coordinates for weather lookup (example coordinates)
ROAD_COORDINATES = {
    "ROAD_A": {"lat": 51.5074, "lon": -0.1278, "name": "London"},
    "ROAD_B": {"lat": 52.4862, "lon": -1.8904, "name": "Birmingham"},
    "ROAD_C": {"lat": 53.4808, "lon": -2.2426, "name": "Manchester"},
}


def render_weather_page(
    repo: SmartRoadRepository,
    authz_service: AuthorizationService,
    current_user: User,
) -> None:
    """
    Render the weather page.

    Args:
        repo: Data repository.
        authz_service: Authorization service.
        current_user: Currently authenticated user.
    """
    st.title("🌤️ Weather Information")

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

    # Get weather for selected road
    coordinates = ROAD_COORDINATES.get(road.road_id)
    if not coordinates:
        st.error(f"No coordinates configured for {road.road_id}")
        return

    weather_data = _fetch_weather(coordinates["lat"], coordinates["lon"])

    if weather_data:
        _render_weather_display(road, coordinates, weather_data)
    else:
        st.error(
            "Failed to fetch weather data. The weather service may be unavailable."
        )
        st.info("Traffic processing continues unaffected - weather is non-critical.")


def _get_accessible_roads(
    user: User, authz_service: AuthorizationService, all_roads: list
) -> list:
    """Get roads accessible to the user."""
    if user.role.value == "admin":
        return all_roads
    return [
        road for road in all_roads if authz_service.can_access_road(user, road.road_id)
    ]


def _fetch_weather(lat: float, lon: float) -> dict | None:
    """
    Fetch weather data from Open-Meteo API.

    Args:
        lat: Latitude.
        lon: Longitude.

    Returns:
        Weather data dictionary or None on failure.
    """
    try:
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": lat,
            "longitude": lon,
            "current_weather": "true",
            "hourly": "temperature_2m,precipitation,weathercode",
            "timezone": "auto",
        }

        with httpx.Client(timeout=10.0) as client:
            response = client.get(url, params=params)
            response.raise_for_status()
            return response.json()
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as e:
        st.error(f"Weather API error: {e}")
        return None


def _render_weather_display(road: Road, coordinates: dict, data: dict) -> None:
    """Render weather information."""
    current = data.get("current_weather", {})
    hourly = data.get("hourly", {})

    st.subheader(f"Weather for {road.name} ({coordinates['name']})")

    if current:
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            temp = current.get("temperature")
            st.metric("Temperature", f"{temp}°C" if temp is not None else "N/A")

        with col2:
            wind = current.get("windspeed")
            st.metric("Wind Speed", f"{wind} km/h" if wind is not None else "N/A")

        with col3:
            code = current.get("weathercode")
            condition = _weather_code_to_condition(code)
            st.metric("Condition", condition)

        with col4:
            time_str = current.get("time")
            st.metric("Last Updated", time_str if time_str else "N/A")

    # Hourly forecast chart
    if hourly and "time" in hourly and "temperature_2m" in hourly:
        st.divider()
        st.subheader("24-Hour Forecast")

        import plotly.express as px

        times = hourly["time"][:24]
        temps = hourly["temperature_2m"][:24]
        precip = hourly.get("precipitation", [0] * 24)[:24]

        fig = px.line(
            x=times,
            y=temps,
            title="Temperature Forecast",
            labels={"x": "Time", "y": "Temperature (°C)"},
        )
        st.plotly_chart(fig, use_container_width=True)

        # Precipitation chart
        if any(p > 0 for p in precip):
            fig2 = px.bar(
                x=times,
                y=precip,
                title="Precipitation Forecast",
                labels={"x": "Time", "y": "Precipitation (mm)"},
            )
            st.plotly_chart(fig2, use_container_width=True)


def _weather_code_to_condition(code: int | None) -> str:
    """Convert WMO weather code to human-readable condition."""
    if code is None:
        return "Unknown"

    conditions = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Depositing rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        56: "Light freezing drizzle",
        57: "Dense freezing drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        66: "Light freezing rain",
        67: "Heavy freezing rain",
        71: "Slight snow fall",
        73: "Moderate snow fall",
        75: "Heavy snow fall",
        77: "Snow grains",
        80: "Slight rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        85: "Slight snow showers",
        86: "Heavy snow showers",
        95: "Thunderstorm",
        96: "Thunderstorm with slight hail",
        99: "Thunderstorm with heavy hail",
    }

    return conditions.get(code, f"Unknown (code: {code})")
