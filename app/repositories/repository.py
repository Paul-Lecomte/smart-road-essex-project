"""
Repository abstraction for SmartRoad.

Defines the interface for data persistence operations.
"""

from abc import ABC, abstractmethod
from datetime import datetime

from app.models.advisory import Advisory
from app.models.audit_event import AuditEvent, AuditEventType
from app.models.device import Device
from app.models.reading import Reading
from app.models.road import Road
from app.models.user import User


class SmartRoadRepository(ABC):
    """
    Abstract repository interface for SmartRoad.

    All implementations must provide these methods for data persistence.
    """

    # User operations
    @abstractmethod
    def add_user(self, user: User) -> None:
        """Add a new user."""

    @abstractmethod
    def get_user(self, user_id: str) -> User | None:
        """Get user by ID."""

    @abstractmethod
    def get_user_by_username(self, username: str) -> User | None:
        """Get user by username."""

    @abstractmethod
    def update_user(self, user: User) -> None:
        """Update an existing user."""

    @abstractmethod
    def list_users(self) -> list[User]:
        """List all users."""

    @abstractmethod
    def delete_user(self, user_id: str) -> bool:
        """Delete a user. Returns True if deleted."""

    # Device operations
    @abstractmethod
    def register_device(self, device: Device) -> None:
        """Register a new device."""

    @abstractmethod
    def get_device(self, device_id: str) -> Device | None:
        """Get device by ID."""

    @abstractmethod
    def get_devices_by_road(self, road_id: str) -> list[Device]:
        """Get all devices assigned to a road."""

    @abstractmethod
    def update_device(self, device: Device) -> None:
        """Update an existing device."""

    @abstractmethod
    def list_devices(self) -> list[Device]:
        """List all devices."""

    @abstractmethod
    def revoke_device(self, device_id: str) -> bool:
        """Revoke a device. Returns True if revoked."""

    # Road operations
    @abstractmethod
    def add_road(self, road: Road) -> None:
        """Add a new road."""

    @abstractmethod
    def get_road(self, road_id: str) -> Road | None:
        """Get road by ID."""

    @abstractmethod
    def update_road(self, road: Road) -> None:
        """Update an existing road."""

    @abstractmethod
    def list_roads(self) -> list[Road]:
        """List all roads."""

    # Reading operations
    @abstractmethod
    def save_reading(self, reading: Reading) -> None:
        """Save a reading."""

    @abstractmethod
    def get_reading(self, reading_id: str) -> Reading | None:
        """Get reading by ID."""

    @abstractmethod
    def get_road_readings(
        self, road_id: str, since: datetime | None = None, limit: int = 100
    ) -> list[Reading]:
        """Get readings for a road, optionally since a timestamp."""

    @abstractmethod
    def get_device_readings(
        self, device_id: str, since: datetime | None = None, limit: int = 100
    ) -> list[Reading]:
        """Get readings from a specific device."""

    @abstractmethod
    def get_latest_reading_per_device(
        self, road_id: str, since: datetime | None = None
    ) -> dict[str, Reading]:
        """Get the latest reading from each device on a road."""

    # Advisory operations
    @abstractmethod
    def save_advisory(self, advisory: Advisory) -> None:
        """Save an advisory."""

    @abstractmethod
    def get_advisory(self, advisory_id: str) -> Advisory | None:
        """Get advisory by ID."""

    @abstractmethod
    def get_latest_advisory(self, road_id: str) -> Advisory | None:
        """Get the latest advisory for a road."""

    @abstractmethod
    def get_road_advisories(self, road_id: str, limit: int = 100) -> list[Advisory]:
        """Get advisories for a road."""

    # Audit event operations
    @abstractmethod
    def add_event(self, event: AuditEvent) -> None:
        """Add an audit event."""

    @abstractmethod
    def get_event(self, event_id: str) -> AuditEvent | None:
        """Get event by ID."""

    @abstractmethod
    def get_events(
        self,
        limit: int = 100,
        offset: int = 0,
        event_type: AuditEventType | None = None,
        actor_id: str | None = None,
        since: datetime | None = None,
    ) -> list[AuditEvent]:
        """Get audit events with filtering."""

    @abstractmethod
    def get_events_count(
        self,
        event_type: AuditEventType | None = None,
        actor_id: str | None = None,
        since: datetime | None = None,
    ) -> int:
        """Get count of audit events with filtering."""

    # Nonce operations (for replay protection)
    @abstractmethod
    def add_used_nonce(self, nonce: str) -> None:
        """Record a used nonce."""

    @abstractmethod
    def is_nonce_used(self, nonce: str) -> bool:
        """Check if a nonce has been used."""

    @abstractmethod
    def get_all_used_nonces(self) -> set[str]:
        """Get all used nonces (for loading into memory)."""

    # Retention operations
    @abstractmethod
    def archive_old_readings(self, before_date: datetime) -> int:
        """Archive readings older than the given date. Returns count archived."""

    @abstractmethod
    def delete_archived_readings(self, before_date: datetime) -> int:
        """Delete archived readings older than the given date. Returns count deleted."""

    @abstractmethod
    def get_reading_count_by_age(self, days: int) -> int:
        """Get count of readings older than specified days."""

    @abstractmethod
    def get_archived_reading_count(self) -> int:
        """Get total count of archived readings."""

    @abstractmethod
    def get_raw_reading_count(self) -> int:
        """Get total count of non-archived (raw) readings."""

    # Initialization
    @abstractmethod
    def initialize(self) -> None:
        """Initialize the repository (create tables, load data)."""

    @abstractmethod
    def close(self) -> None:
        """Close the repository and release resources."""
