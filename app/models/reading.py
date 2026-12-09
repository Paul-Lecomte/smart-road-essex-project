"""
Reading model for SmartRoad.

Represents validated sensor observations with security envelope.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class ReadingType(str, Enum):
    """Types of sensor readings."""

    CAMERA = "camera"
    SPEED_SENSOR = "speed_sensor"
    TRAFFIC_LIGHT = "traffic_light"


@dataclass(frozen=True)
class Reading:
    """
    Validated sensor observation.

    Immutable dataclass representing a reading in the system.
    """

    reading_id: str
    device_id: str
    road_id: str
    timestamp: datetime
    reading_type: ReadingType
    # Camera fields
    vehicle_count: int | None = None
    # Speed sensor fields
    average_speed: float | None = None
    speed_vehicle_count: int | None = None
    # Traffic light fields
    signal_phase: str | None = None
    fault_status: bool | None = None
    # Security envelope
    nonce: str = ""
    signature: str = ""
    # Processing metadata
    received_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    processed: bool = False
    encrypted_data: bytes | None = None

    def __post_init__(self):
        """Validate reading data after initialization."""
        if not self.reading_id:
            raise ValueError("reading_id cannot be empty")
        if not self.device_id:
            raise ValueError("device_id cannot be empty")
        if not self.road_id:
            raise ValueError("road_id cannot be empty")
        if not isinstance(self.reading_type, ReadingType):
            raise TypeError(f"Invalid reading type: {self.reading_type}")
        if self.timestamp is None:
            raise ValueError("timestamp cannot be None")

        # Validate type-specific fields
        if self.reading_type == ReadingType.CAMERA:
            if self.vehicle_count is None:
                raise ValueError("Camera reading requires vehicle_count")
            if self.vehicle_count < 0:
                raise ValueError("vehicle_count cannot be negative")
        elif self.reading_type == ReadingType.SPEED_SENSOR:
            if self.average_speed is None:
                raise ValueError("Speed sensor reading requires average_speed")
            if self.average_speed < 0:
                raise ValueError("average_speed cannot be negative")
            if self.average_speed > 500:
                raise ValueError(
                    "average_speed exceeds maximum plausible value (500 km/h)"
                )
            if self.speed_vehicle_count is not None and self.speed_vehicle_count < 0:
                raise ValueError("speed_vehicle_count cannot be negative")
        elif self.reading_type == ReadingType.TRAFFIC_LIGHT:
            if self.signal_phase is None:
                raise ValueError("Traffic light reading requires signal_phase")
            if self.fault_status is None:
                raise ValueError("Traffic light reading requires fault_status")

        # Security envelope validation
        if not self.nonce:
            raise ValueError("nonce cannot be empty")
        if not self.signature:
            raise ValueError("signature cannot be empty")

    def get_vehicle_count(self) -> int:
        """Get the vehicle count for this reading (regardless of type)."""
        if self.reading_type == ReadingType.CAMERA:
            return self.vehicle_count or 0
        elif self.reading_type == ReadingType.SPEED_SENSOR:
            return self.speed_vehicle_count or 0
        return 0

    def get_average_speed(self) -> float | None:
        """Get the average speed for this reading (speed sensor only)."""
        if self.reading_type == ReadingType.SPEED_SENSOR:
            return self.average_speed
        return None

    def is_speed_reading(self) -> bool:
        """Check if this is a speed sensor reading."""
        return self.reading_type == ReadingType.SPEED_SENSOR

    def is_camera_reading(self) -> bool:
        """Check if this is a camera reading."""
        return self.reading_type == ReadingType.CAMERA

    def is_traffic_light_reading(self) -> bool:
        """Check if this is a traffic light reading."""
        return self.reading_type == ReadingType.TRAFFIC_LIGHT

    def with_processed(self, encrypted_data: bytes) -> "Reading":
        """Return a new Reading marked as processed with encrypted data."""
        return Reading(
            reading_id=self.reading_id,
            device_id=self.device_id,
            road_id=self.road_id,
            timestamp=self.timestamp,
            reading_type=self.reading_type,
            vehicle_count=self.vehicle_count,
            average_speed=self.average_speed,
            speed_vehicle_count=self.speed_vehicle_count,
            signal_phase=self.signal_phase,
            fault_status=self.fault_status,
            nonce=self.nonce,
            signature=self.signature,
            received_at=self.received_at,
            processed=True,
            encrypted_data=encrypted_data,
        )

    def to_dict(self, include_encrypted: bool = False) -> dict:
        """
        Convert reading to dictionary.

        Args:
            include_encrypted: Whether to include encrypted data.

        Returns:
            Dictionary representation of the reading.
        """
        result = {
            "reading_id": self.reading_id,
            "device_id": self.device_id,
            "road_id": self.road_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "reading_type": self.reading_type.value,
            "vehicle_count": self.vehicle_count,
            "average_speed": self.average_speed,
            "speed_vehicle_count": self.speed_vehicle_count,
            "signal_phase": self.signal_phase,
            "fault_status": self.fault_status,
            "nonce": self.nonce,
            "signature": self.signature,
            "received_at": self.received_at.isoformat() if self.received_at else None,
            "processed": self.processed,
        }
        if include_encrypted and self.encrypted_data:
            result["encrypted_data"] = self.encrypted_data.hex()
        return result

    def to_canonical_dict(self) -> dict:
        """
        Convert reading to canonical dictionary for signature verification.

        Excludes fields that are not part of the signed payload.
        """
        return {
            "reading_id": self.reading_id,
            "device_id": self.device_id,
            "road_id": self.road_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "reading_type": self.reading_type.value,
            "vehicle_count": self.vehicle_count,
            "average_speed": self.average_speed,
            "speed_vehicle_count": self.speed_vehicle_count,
            "signal_phase": self.signal_phase,
            "fault_status": self.fault_status,
            "nonce": self.nonce,
        }
