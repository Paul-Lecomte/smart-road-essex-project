"""
Core package for SmartRoad.

Contains configuration, exceptions, and security utilities.
"""

from app.core.config import Settings, get_settings, settings
from app.core.exceptions import (
    SmartRoadError,
    ConfigurationError,
    AuthenticationError,
    AuthorizationError,
    ValidationError,
    DeviceError,
    ReadingError,
    ReplayAttackError,
    SignatureError,
    FreshnessError,
    EncryptionError,
    DatabaseError,
    WeatherError,
    RetentionError,
)
from app.core.security import SecurityManager, get_security_manager

__all__ = [
    # Config
    "Settings",
    "get_settings",
    "settings",
    # Exceptions
    "SmartRoadError",
    "ConfigurationError",
    "AuthenticationError",
    "AuthorizationError",
    "ValidationError",
    "DeviceError",
    "ReadingError",
    "ReplayAttackError",
    "SignatureError",
    "FreshnessError",
    "EncryptionError",
    "DatabaseError",
    "WeatherError",
    "RetentionError",
    # Security
    "SecurityManager",
    "get_security_manager",
]