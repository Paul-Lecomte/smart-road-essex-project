"""
Device model for SmartRoad.

Represents registered sensor devices with types, road assignments, and credentials.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class DeviceType(str, Enum):
    """Types of traffic monitoring devices."""

    CAMERA = "camera"
    SPEED_SENSOR = "speed_sensor"
    TRAFFIC_LIGHT = "traffic_light"


class DeviceStatus(str, Enum):
    """Device operational status."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    REVOKED = "revoked"
    MAINTENANCE = "maintenance"


@dataclass(frozen=True)
class Device:
    """
    Registered sensor device.

    Immutable dataclass representing a device in the system.
    """

    device_id: str
    device_type: DeviceType
    road_id: str
    status: DeviceStatus = DeviceStatus.ACTIVE
    secret_key: str = ""  # HMAC secret for signing readings
    name: str = ""
    description: str = ""
    registered_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_seen: datetime | None = None
    key_rotated_at: datetime | None = None
    metadata: frozenset[tuple[str, str]] = field(default_factory=frozenset)

    def __post_init__(self):
        """Validate device data after initialization."""
        if not self.device_id:
            raise ValueError("device_id cannot be empty")
        if not isinstance(self.device_type, DeviceType):
            raise TypeError(f"Invalid device type: {self.device_type}")
        if not self.road_id:
            raise ValueError("road_id cannot be empty")
        if not isinstance(self.status, DeviceStatus):
            raise TypeError(f"Invalid status: {self.status}")

    def is_active(self) -> bool:
        """Check if device is active and can submit readings."""
        return self.status == DeviceStatus.ACTIVE

    def is_revoked(self) -> bool:
        """Check if device has been revoked."""
        return self.status == DeviceStatus.REVOKED

    def can_submit_readings(self) -> bool:
        """Check if device is authorized to submit readings."""
        return self.is_active() and bool(self.secret_key)

    def with_status(self, new_status: DeviceStatus) -> "Device":
        """Return a new Device with updated status."""
        return Device(
            device_id=self.device_id,
            device_type=self.device_type,
            road_id=self.road_id,
            status=new_status,
            secret_key=self.secret_key,
            name=self.name,
            description=self.description,
            registered_at=self.registered_at,
            last_seen=self.last_seen,
            key_rotated_at=self.key_rotated_at,
            metadata=self.metadata,
        )

    def with_secret_key(self, new_secret: str) -> "Device":
        """Return a new Device with rotated secret key."""
        return Device(
            device_id=self.device_id,
            device_type=self.device_type,
            road_id=self.road_id,
            status=self.status,
            secret_key=new_secret,
            name=self.name,
            description=self.description,
            registered_at=self.registered_at,
            last_seen=self.last_seen,
            key_rotated_at=datetime.now(UTC),
            metadata=self.metadata,
        )

    def with_last_seen(self, seen_at: datetime) -> "Device":
        """Return a new Device with updated last seen timestamp."""
        return Device(
            device_id=self.device_id,
            device_type=self.device_type,
            road_id=self.road_id,
            status=self.status,
            secret_key=self.secret_key,
            name=self.name,
            description=self.description,
            registered_at=self.registered_at,
            last_seen=seen_at,
            key_rotated_at=self.key_rotated_at,
            metadata=self.metadata,
        )

    def with_metadata(self, key: str, value: str) -> "Device":
        """Return a new Device with updated metadata."""
        meta_dict = dict(self.metadata)
        meta_dict[key] = value
        return Device(
            device_id=self.device_id,
            device_type=self.device_type,
            road_id=self.road_id,
            status=self.status,
            secret_key=self.secret_key,
            name=self.name,
            description=self.description,
            registered_at=self.registered_at,
            last_seen=self.last_seen,
            key_rotated_at=self.key_rotated_at,
            metadata=frozenset(meta_dict.items()),
        )

    def get_metadata(self, key: str, default: str = "") -> str:
        """Get metadata value by key."""
        return dict(self.metadata).get(key, default)

    def to_dict(self, include_secret: bool = False) -> dict:
        """
        Convert device to dictionary.

        Args:
            include_secret: Whether to include the secret key (for admin only).

        Returns:
            Dictionary representation of the device.
        """
        result = {
            "device_id": self.device_id,
            "device_type": self.device_type.value,
            "road_id": self.road_id,
            "status": self.status.value,
            "name": self.name,
            "description": self.description,
            "registered_at": (
                self.registered_at.isoformat() if self.registered_at else None
            ),
            "last_seen": self.last_seen.isoformat() if self.last_seen else None,
            "key_rotated_at": (
                self.key_rotated_at.isoformat() if self.key_rotated_at else None
            ),
            "metadata": dict(self.metadata),
        }
        if include_secret:
            result["secret_key"] = self.secret_key
        return result
