"""
Integrations package for SmartRoad.

Contains external service integrations.
"""

from app.integrations.weather import (
    WeatherData,
    WeatherService,
    get_weather_service,
)

__all__ = ["WeatherData", "WeatherService", "get_weather_service"]
