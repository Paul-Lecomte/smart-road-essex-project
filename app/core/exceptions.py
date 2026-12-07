"""
Custom exceptions for SmartRoad.
"""


class SmartRoadError(Exception):
    """Base exception for SmartRoad errors."""

    def __init__(self, message: str, code: str = "SMARTROAD_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


class ConfigurationError(SmartRoadError):
    """Raised when configuration is invalid or missing."""

    def __init__(self, message: str):
        super().__init__(message, "CONFIGURATION_ERROR")


class AuthenticationError(SmartRoadError):
    """Raised when authentication fails."""

    def __init__(self, message: str = "Authentication failed"):
        super().__init__(message, "AUTHENTICATION_ERROR")


class AuthorizationError(SmartRoadError):
    """Raised when authorization fails."""

    def __init__(self, message: str = "Permission denied"):
        super().__init__(message, "AUTHORIZATION_ERROR")


class ValidationError(SmartRoadError):
    """Raised when input validation fails."""

    def __init__(self, message: str):
        super().__init__(message, "VALIDATION_ERROR")


class DeviceError(SmartRoadError):
    """Raised when device-related operations fail."""

    def __init__(self, message: str):
        super().__init__(message, "DEVICE_ERROR")


class ReadingError(SmartRoadError):
    """Raised when reading processing fails."""

    def __init__(self, message: str):
        super().__init__(message, "READING_ERROR")


class ReplayAttackError(ReadingError):
    """Raised when a replay attack is detected (nonce reuse)."""

    def __init__(self, message: str = "Replay attack detected"):
        super().__init__(message)
        self.code = "REPLAY_ATTACK"


class SignatureError(ReadingError):
    """Raised when HMAC signature verification fails."""

    def __init__(self, message: str = "Invalid signature"):
        super().__init__(message)
        self.code = "INVALID_SIGNATURE"


class FreshnessError(ReadingError):
    """Raised when a reading is outside the freshness window."""

    def __init__(self, message: str = "Reading timestamp outside freshness window"):
        super().__init__(message)
        self.code = "FRESHNESS_ERROR"


class EncryptionError(SmartRoadError):
    """Raised when encryption/decryption fails."""

    def __init__(self, message: str):
        super().__init__(message, "ENCRYPTION_ERROR")


class DatabaseError(SmartRoadError):
    """Raised when database operations fail."""

    def __init__(self, message: str):
        super().__init__(message, "DATABASE_ERROR")


class WeatherError(SmartRoadError):
    """Raised when weather service fails."""

    def __init__(self, message: str):
        super().__init__(message, "WEATHER_ERROR")


class RetentionError(SmartRoadError):
    """Raised when retention operations fail."""

    def __init__(self, message: str):
        super().__init__(message, "RETENTION_ERROR")


class RateLimitError(SmartRoadError):
    """Raised when rate limit is exceeded."""

    def __init__(self, message: str = "Rate limit exceeded"):
        super().__init__(message, "RATE_LIMIT_ERROR")


class PayloadTooLargeError(SmartRoadError):
    """Raised when payload exceeds maximum allowed size."""

    def __init__(self, message: str):
        super().__init__(message, "PAYLOAD_TOO_LARGE")
