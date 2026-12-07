"""
Audit Event model for SmartRoad.

Represents security and administrative events for monitoring.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class AuditEventType(str, Enum):
    """Types of audit events."""

    # Authentication events
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    PASSWORD_CHANGED = "password_changed"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_UNLOCKED = "account_unlocked"

    # Device events
    DEVICE_REGISTERED = "device_registered"
    DEVICE_REVOKED = "device_revoked"
    DEVICE_KEY_ROTATED = "device_key_rotated"
    DEVICE_STATUS_CHANGED = "device_status_changed"

    # Reading events
    READING_ACCEPTED = "reading_accepted"
    READING_REJECTED = "reading_rejected"
    REPLAY_ATTEMPT = "replay_attempt"
    INVALID_SIGNATURE = "invalid_signature"
    EXPIRED_TIMESTAMP = "expired_timestamp"
    UNAUTHORIZED_ROAD = "unauthorized_road"
    INVALID_PAYLOAD = "invalid_payload"

    # Permission events
    PERMISSION_DENIED = "permission_denied"
    ROLE_CHANGED = "role_changed"
    ROAD_ASSIGNMENT_CHANGED = "road_assignment_changed"

    # Configuration events
    CONFIG_CHANGED = "config_changed"
    RETENTION_RUN = "retention_run"
    DATA_ARCHIVED = "data_archived"
    DATA_EXPORTED = "data_exported"
    DATA_DELETED = "data_deleted"

    # Advisory events
    ADVISORY_GENERATED = "advisory_generated"
    ADVISORY_SIGNED = "advisory_signed"


class AuditEventSeverity(str, Enum):
    """Severity levels for audit events."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass(frozen=True)
class AuditEvent:
    """
    Security or administrative audit event.

    Immutable dataclass representing an audit event in the system.
    """

    event_id: str
    event_type: AuditEventType
    timestamp: datetime
    actor_id: str  # User ID or Device ID that triggered the event
    actor_type: str  # "user" or "device"
    severity: AuditEventSeverity = AuditEventSeverity.INFO
    description: str = ""
    road_id: str | None = None
    device_id: str | None = None
    metadata: frozenset[tuple[str, str]] = field(default_factory=frozenset)
    # Sensitive data that should never be logged
    _sensitive_fields: frozenset[str] = field(
        default_factory=lambda: frozenset(["password", "secret_key", "token", "hash"])
    )

    def __post_init__(self):
        """Validate audit event data after initialization."""
        if not self.event_id:
            raise ValueError("event_id cannot be empty")
        if not isinstance(self.event_type, AuditEventType):
            raise TypeError(f"Invalid event type: {self.event_type}")
        if not self.actor_id:
            raise ValueError("actor_id cannot be empty")
        if self.actor_type not in ("user", "device"):
            raise ValueError(f"Invalid actor_type: {self.actor_type}")
        if not isinstance(self.severity, AuditEventSeverity):
            raise TypeError(f"Invalid severity: {self.severity}")

    def get_metadata(self, key: str, default: str = "") -> str:
        """Get metadata value by key."""
        return dict(self.metadata).get(key, default)

    def with_metadata(self, key: str, value: str) -> "AuditEvent":
        """Return a new AuditEvent with additional metadata."""
        meta_dict = dict(self.metadata)
        meta_dict[key] = value
        return AuditEvent(
            event_id=self.event_id,
            event_type=self.event_type,
            timestamp=self.timestamp,
            actor_id=self.actor_id,
            actor_type=self.actor_type,
            severity=self.severity,
            description=self.description,
            road_id=self.road_id,
            device_id=self.device_id,
            metadata=frozenset(meta_dict.items()),
        )

    def to_dict(self, include_sensitive: bool = False) -> dict:
        """
        Convert audit event to dictionary.

        Args:
            include_sensitive: Whether to include sensitive metadata (admin only).

        Returns:
            Dictionary representation of the audit event.
        """
        metadata = dict(self.metadata)
        if not include_sensitive:
            # Filter out sensitive fields
            metadata = {
                k: v
                for k, v in metadata.items()
                if k.lower() not in self._sensitive_fields
            }

        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "actor_id": self.actor_id,
            "actor_type": self.actor_type,
            "severity": self.severity.value,
            "description": self.description,
            "road_id": self.road_id,
            "device_id": self.device_id,
            "metadata": metadata,
        }

    @classmethod
    def create_login_success(
        cls,
        event_id: str,
        user_id: str,
        timestamp: datetime,
        road_id: str | None = None,
    ) -> "AuditEvent":
        """Create a login success event."""
        return cls(
            event_id=event_id,
            event_type=AuditEventType.LOGIN_SUCCESS,
            timestamp=timestamp,
            actor_id=user_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description="Successful user login",
            road_id=road_id,
        )

    @classmethod
    def create_login_failed(
        cls, event_id: str, username: str, timestamp: datetime, reason: str
    ) -> "AuditEvent":
        """Create a login failed event."""
        return cls(
            event_id=event_id,
            event_type=AuditEventType.LOGIN_FAILED,
            timestamp=timestamp,
            actor_id=username,
            actor_type="user",
            severity=AuditEventSeverity.WARNING,
            description=f"Failed login attempt: {reason}",
        )

    @classmethod
    def create_reading_accepted(
        cls,
        event_id: str,
        device_id: str,
        road_id: str,
        reading_id: str,
        timestamp: datetime,
    ) -> "AuditEvent":
        """Create a reading accepted event."""
        return cls(
            event_id=event_id,
            event_type=AuditEventType.READING_ACCEPTED,
            timestamp=timestamp,
            actor_id=device_id,
            actor_type="device",
            severity=AuditEventSeverity.INFO,
            description=f"Reading {reading_id} accepted from device {device_id}",
            road_id=road_id,
            device_id=device_id,
        ).with_metadata("reading_id", reading_id)

    @classmethod
    def create_reading_rejected(
        cls,
        event_id: str,
        device_id: str,
        road_id: str,
        reason: str,
        timestamp: datetime,
    ) -> "AuditEvent":
        """Create a reading rejected event."""
        return cls(
            event_id=event_id,
            event_type=AuditEventType.READING_REJECTED,
            timestamp=timestamp,
            actor_id=device_id,
            actor_type="device",
            severity=AuditEventSeverity.WARNING,
            description=f"Reading rejected: {reason}",
            road_id=road_id,
            device_id=device_id,
        ).with_metadata("rejection_reason", reason)

    @classmethod
    def create_replay_attempt(
        cls,
        event_id: str,
        device_id: str,
        road_id: str,
        nonce: str,
        timestamp: datetime,
    ) -> "AuditEvent":
        """Create a replay attempt event."""
        return cls(
            event_id=event_id,
            event_type=AuditEventType.REPLAY_ATTEMPT,
            timestamp=timestamp,
            actor_id=device_id,
            actor_type="device",
            severity=AuditEventSeverity.CRITICAL,
            description="Replay attack detected - reused nonce",
            road_id=road_id,
            device_id=device_id,
        ).with_metadata("nonce", nonce)
