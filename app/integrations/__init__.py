"""
Integrations package for SmartRoad.

Contains external service integrations.
"""

from app.integrations.weather import (
    WeatherService,
    get_weather_service,
    WeatherData,
)

__all__ = ["WeatherService", "get_weather_service", "WeatherData"]