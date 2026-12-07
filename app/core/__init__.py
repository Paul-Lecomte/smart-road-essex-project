"""
Core package for SmartRoad.

Contains configuration, exceptions, and security utilities.
"""

from app.core.config import Settings, get_settings, settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    DatabaseError,
    DeviceError,
    EncryptionError,
    FreshnessError,
    PayloadTooLargeError,
    RateLimitError,
    ReadingError,
    ReplayAttackError,
    RetentionError,
    SignatureError,
    SmartRoadError,
    ValidationError,
    WeatherError,
)
from app.core.security import SecurityManager, get_security_manager

__all__ = [
    "AuthenticationError",
    "AuthorizationError",
    "ConfigurationError",
    "DatabaseError",
    "DeviceError",
    "EncryptionError",
    "FreshnessError",
    "PayloadTooLargeError",
    "RateLimitError",
    "ReadingError",
    "ReplayAttackError",
    "RetentionError",
    # Security
    "SecurityManager",
    # Config
    "Settings",
    "SignatureError",
    # Exceptions
    "SmartRoadError",
    "ValidationError",
    "WeatherError",
    "get_security_manager",
    "get_settings",
    "settings",
]
