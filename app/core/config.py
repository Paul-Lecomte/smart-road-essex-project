"""
Configuration management for SmartRoad.

Loads and validates application configuration from environment variables.
"""

import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "SmartRoad"
    app_env: str = "development"
    debug: bool = True

    # Database
    database_url: str = "sqlite:///data/smartroad.db"

    # Security - Encryption
    encryption_key: str = Field(
        default="", description="Fernet encryption key for readings"
    )

    # Security - Advisory signing
    advisory_signing_key: str = Field(
        default="", description="HMAC key for signing advisories"
    )

    # Security - Freshness window (seconds)
    reading_freshness_window: int = 300

    # Security - Rate limiting
    rate_limit_requests: int = 100
    rate_limit_window: int = 60

    # Security - Request size limit (bytes)
    max_request_size: int = 1048576

    # Retention policy (days)
    retention_raw_readings_days: int = 7
    retention_archived_days: int = 30

    # Weather API (Open-Meteo)
    weather_api_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_cache_ttl: int = 300
    road_a_coordinates: str = "51.5074,-0.1278"
    road_b_coordinates: str = "51.5100,-0.1300"
    road_c_coordinates: str = "51.5050,-0.1250"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Dashboard
    dashboard_host: str = "0.0.0.0"
    dashboard_port: int = 8501

    def get_device_secret(self, device_id: str) -> str | None:
        """
        Get the HMAC secret for a specific device.

        Args:
            device_id: The device identifier.

        Returns:
            The device secret if configured, None otherwise.
        """
        env_var = f"DEVICE_{device_id.upper()}_SECRET"
        return os.getenv(env_var)

    def get_road_coordinates(self, road_id: str) -> tuple[float, float]:
        """
        Get coordinates for a road.

        Args:
            road_id: The road identifier (ROAD_A, ROAD_B, ROAD_C).

        Returns:
            Tuple of (latitude, longitude).
        """
        coord_map = {
            "ROAD_A": self.road_a_coordinates,
            "ROAD_B": self.road_b_coordinates,
            "ROAD_C": self.road_c_coordinates,
        }
        coords_str = coord_map.get(road_id.upper(), self.road_a_coordinates)
        lat_str, lon_str = coords_str.split(",")
        return float(lat_str.strip()), float(lon_str.strip())

    def validate_secrets(self) -> list[str]:
        """
        Validate that required secrets are configured.

        Returns:
            List of warning messages for missing secrets.
        """
        warnings = []

        if not self.encryption_key:
            warnings.append("ENCRYPTION_KEY not set - readings will not be encrypted")

        if not self.advisory_signing_key:
            warnings.append(
                "ADVISORY_SIGNING_KEY not set - advisories will not be signed"
            )

        if self.app_env == "production" and self.debug:
            warnings.append("DEBUG should be false in production")

        return warnings


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the global settings instance."""
    return settings
