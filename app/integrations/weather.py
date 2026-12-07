"""
Open-Meteo weather integration for SmartRoad.

Provides contextual weather information through a separate server-side adapter.
Weather is non-critical - failures do not affect traffic processing.
"""

import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings


@dataclass
class WeatherData:
    """Structured weather data."""

    temperature: float | None = None
    wind_speed: float | None = None
    weather_code: int | None = None
    condition: str = "Unknown"
    last_updated: str | None = None
    hourly_temperatures: list = None
    hourly_times: list = None
    hourly_precipitation: list = None

    def __post_init__(self):
        if self.hourly_temperatures is None:
            self.hourly_temperatures = []
        if self.hourly_times is None:
            self.hourly_times = []
        if self.hourly_precipitation is None:
            self.hourly_precipitation = []


class WeatherService:
    """
    Service for retrieving weather data from Open-Meteo API.

    Features:
    - Requests weather data for road coordinates
    - Parses and validates responses
    - Handles timeouts and API errors gracefully
    - Caches responses appropriately
    - Returns structured weather information

    Weather is non-critical - if Open-Meteo is unavailable:
    - The dashboard continues working
    - Traffic processing remains unaffected
    - The weather panel shows an unavailable/stale status
    """

    def __init__(self):
        """Initialize the weather service."""
        self._settings = get_settings()
        self._cache: dict[str, tuple[WeatherData, float]] = {}
        self._cache_ttl = self._settings.weather_cache_ttl

    def get_weather(self, road_id: str) -> WeatherData:
        """
        Get current weather for a road.

        Args:
            road_id: Road identifier (ROAD_A, ROAD_B, ROAD_C).

        Returns:
            WeatherData object with current conditions and forecast.
        """
        # Check cache first
        cached = self._get_cached(road_id)
        if cached:
            return cached

        # Get coordinates for road
        try:
            lat, lon = self._settings.get_road_coordinates(road_id)
        except (ValueError, KeyError, RuntimeError):
            lat, lon = 51.5074, -0.1278  # Default to London

        # Fetch from API
        weather_data = self._fetch_weather(lat, lon)

        # Cache the result
        self._cache[road_id] = (weather_data, time.time())

        return weather_data

    def _fetch_weather(self, lat: float, lon: float) -> WeatherData:
        """
        Fetch weather data from Open-Meteo API.

        Args:
            lat: Latitude.
            lon: Longitude.

        Returns:
            WeatherData object.
        """
        try:
            url = self._settings.weather_api_url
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
                data = response.json()

            return self._parse_weather_response(data)

        except httpx.TimeoutException:
            return WeatherData(condition="Timeout - Service Unavailable")
        except httpx.HTTPStatusError as e:
            return WeatherData(condition=f"HTTP Error: {e.response.status_code}")
        except httpx.RequestError as e:
            return WeatherData(condition=f"Connection Error: {str(e)[:50]}")
        except (ValueError, KeyError, RuntimeError) as e:
            return WeatherData(condition=f"Error: {str(e)[:50]}")

    def _parse_weather_response(self, data: dict) -> WeatherData:
        """Parse Open-Meteo API response."""
        current = data.get("current_weather", {})
        hourly = data.get("hourly", {})

        weather = WeatherData()

        if current:
            weather.temperature = current.get("temperature")
            weather.wind_speed = current.get("windspeed")
            weather.weather_code = current.get("weathercode")
            weather.condition = self._weather_code_to_condition(
                current.get("weathercode")
            )
            weather.last_updated = current.get("time")

        if hourly and "time" in hourly:
            weather.hourly_times = hourly["time"][:24]
            weather.hourly_temperatures = hourly.get("temperature_2m", [])[:24]
            weather.hourly_precipitation = hourly.get("precipitation", [])[:24]

        return weather

    def _get_cached(self, road_id: str) -> WeatherData | None:
        """Get cached weather data if still valid."""
        if road_id in self._cache:
            data, timestamp = self._cache[road_id]
            if time.time() - timestamp < self._cache_ttl:
                return data
        return None

    def _weather_code_to_condition(self, code: int | None) -> str:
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

    def clear_cache(self) -> None:
        """Clear the weather cache."""
        self._cache.clear()


# Global weather service instance
_weather_service: WeatherService | None = None


def get_weather_service() -> WeatherService:
    """
    Get or create the global weather service instance.

    Returns:
        WeatherService instance.
    """
    global _weather_service
    if _weather_service is None:
        _weather_service = WeatherService()
    return _weather_service
