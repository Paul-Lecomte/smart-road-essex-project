"""
Road model for SmartRoad.

Represents monitored road sections with associated devices.
"""

from dataclasses import dataclass, field
from typing import Optional

from app.models.device import Device, DeviceType


@dataclass(frozen=True)
class Road:
    """
    Monitored road section.

    Immutable dataclass representing a road in the system.
    """

    road_id: str
    name: str
    description: str = ""
    latitude: float = 0.0
    longitude: float = 0.0
    devices: frozenset[str] = field(default_factory=frozenset)  # Device IDs assigned to this road
    created_at: str = field(default_factory=lambda: __import__("datetime").datetime.utcnow().isoformat())
    active: bool = True

    def __post_init__(self):
        """Validate road data after initialization."""
        if not self.road_id:
            raise ValueError("road_id cannot be empty")
        if not self.name:
            raise ValueError("name cannot be empty")

    def get_device_count(self) -> int:
        """Get the number of devices assigned to this road."""
        return len(self.devices)

    def has_device(self, device_id: str) -> bool:
        """Check if a device is assigned to this road."""
        return device_id in self.devices

    def with_device(self, device_id: str) -> "Road":
        """Return a new Road with an additional device assigned."""
        new_devices = set(self.devices)
        new_devices.add(device_id)
        return Road(
            road_id=self.road_id,
            name=self.name,
            description=self.description,
            latitude=self.latitude,
            longitude=self.longitude,
            devices=frozenset(new_devices),
            created_at=self.created_at,
            active=self.active,
        )

    def without_device(self, device_id: str) -> "Road":
        """Return a new Road with a device removed."""
        new_devices = set(self.devices)
        new_devices.discard(device_id)
        return Road(
            road_id=self.road_id,
            name=self.name,
            description=self.description,
            latitude=self.latitude,
            longitude=self.longitude,
            devices=frozenset(new_devices),
            created_at=self.created_at,
            active=self.active,
        )

    def with_coordinates(self, latitude: float, longitude: float) -> "Road":
        """Return a new Road with updated coordinates."""
        return Road(
            road_id=self.road_id,
            name=self.name,
            description=self.description,
            latitude=latitude,
            longitude=longitude,
            devices=self.devices,
            created_at=self.created_at,
            active=self.active,
        )

    def to_dict(self) -> dict:
        """Convert road to dictionary."""
        return {
            "road_id": self.road_id,
            "name": self.name,
            "description": self.description,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "devices": list(self.devices),
            "device_count": len(self.devices),
            "created_at": self.created_at,
            "active": self.active,
        }