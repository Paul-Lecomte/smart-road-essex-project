"""
Repository abstraction for SmartRoad.

Defines the interface for data persistence operations.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, List, Set, Dict, Any

from app.models.user import User, UserRole, UserStatus
from app.models.device import Device, DeviceType, DeviceStatus
from app.models.road import Road
from app.models.reading import Reading, ReadingType
from app.models.advisory import Advisory, AdvisoryStatus
from app.models.audit_event import AuditEvent, AuditEventType, AuditEventSeverity


class SmartRoadRepository(ABC):
    """
    Abstract repository interface for SmartRoad.

    All implementations must provide these methods for data persistence.
    """

    # User operations
    @abstractmethod
    def add_user(self, user: User) -> None:
        """Add a new user."""
        pass

    @abstractmethod
    def get_user(self, user_id: str) -> Optional[User]:
        """Get user by ID."""
        pass

    @abstractmethod
    def get_user_by_username(self, username: str) -> Optional[User]:
        """Get user by username."""
        pass

    @abstractmethod
    def update_user(self, user: User) -> None:
        """Update an existing user."""
        pass

    @abstractmethod
    def list_users(self) -> List[User]:
        """List all users."""
        pass

    @abstractmethod
    def delete_user(self, user_id: str) -> bool:
        """Delete a user. Returns True if deleted."""
        pass

    # Device operations
    @abstractmethod
    def register_device(self, device: Device) -> None:
        """Register a new device."""
        pass

    @abstractmethod
    def get_device(self, device_id: str) -> Optional[Device]:
        """Get device by ID."""
        pass

    @abstractmethod
    def get_devices_by_road(self, road_id: str) -> List[Device]:
        """Get all devices assigned to a road."""
        pass

    @abstractmethod
    def update_device(self, device: Device) -> None:
        """Update an existing device."""
        pass

    @abstractmethod
    def list_devices(self) -> List[Device]:
        """List all devices."""
        pass

    @abstractmethod
    def revoke_device(self, device_id: str) -> bool:
        """Revoke a device. Returns True if revoked."""
        pass

    # Road operations
    @abstractmethod
    def add_road(self, road: Road) -> None:
        """Add a new road."""
        pass

    @abstractmethod
    def get_road(self, road_id: str) -> Optional[Road]:
        """Get road by ID."""
        pass

    @abstractmethod
    def update_road(self, road: Road) -> None:
        """Update an existing road."""
        pass

    @abstractmethod
    def list_roads(self) -> List[Road]:
        """List all roads."""
        pass

    # Reading operations
    @abstractmethod
    def save_reading(self, reading: Reading) -> None:
        """Save a reading."""
        pass

    @abstractmethod
    def get_reading(self, reading_id: str) -> Optional[Reading]:
        """Get reading by ID."""
        pass

    @abstractmethod
    def get_road_readings(self, road_id: str, since: Optional[datetime] = None, limit: int = 100) -> List[Reading]:
        """Get readings for a road, optionally since a timestamp."""
        pass

    @abstractmethod
    def get_device_readings(self, device_id: str, since: Optional[datetime] = None, limit: int = 100) -> List[Reading]:
        """Get readings from a specific device."""
        pass

    @abstractmethod
    def get_latest_reading_per_device(self, road_id: str, since: Optional[datetime] = None) -> Dict[str, Reading]:
        """Get the latest reading from each device on a road."""
        pass

    # Advisory operations
    @abstractmethod
    def save_advisory(self, advisory: Advisory) -> None:
        """Save an advisory."""
        pass

    @abstractmethod
    def get_advisory(self, advisory_id: str) -> Optional[Advisory]:
        """Get advisory by ID."""
        pass

    @abstractmethod
    def get_latest_advisory(self, road_id: str) -> Optional[Advisory]:
        """Get the latest advisory for a road."""
        pass

    @abstractmethod
    def get_road_advisories(self, road_id: str, limit: int = 100) -> List[Advisory]:
        """Get advisories for a road."""
        pass

    # Audit event operations
    @abstractmethod
    def add_event(self, event: AuditEvent) -> None:
        """Add an audit event."""
        pass

    @abstractmethod
    def get_event(self, event_id: str) -> Optional[AuditEvent]:
        """Get event by ID."""
        pass

    @abstractmethod
    def get_events(self, limit: int = 100, offset: int = 0, event_type: Optional[AuditEventType] = None,
                   actor_id: Optional[str] = None, since: Optional[datetime] = None) -> List[AuditEvent]:
        """Get audit events with filtering."""
        pass

    @abstractmethod
    def get_events_count(self, event_type: Optional[AuditEventType] = None,
                         actor_id: Optional[str] = None, since: Optional[datetime] = None) -> int:
        """Get count of audit events with filtering."""
        pass

    # Nonce operations (for replay protection)
    @abstractmethod
    def add_used_nonce(self, nonce: str) -> None:
        """Record a used nonce."""
        pass

    @abstractmethod
    def is_nonce_used(self, nonce: str) -> bool:
        """Check if a nonce has been used."""
        pass

    @abstractmethod
    def get_all_used_nonces(self) -> Set[str]:
        """Get all used nonces (for loading into memory)."""
        pass

    # Retention operations
    @abstractmethod
    def archive_old_readings(self, before_date: datetime) -> int:
        """Archive readings older than the given date. Returns count archived."""
        pass

    @abstractmethod
    def delete_archived_readings(self, before_date: datetime) -> int:
        """Delete archived readings older than the given date. Returns count deleted."""
        pass

    @abstractmethod
    def get_reading_count_by_age(self, days: int) -> int:
        """Get count of readings older than specified days."""
        pass

    @abstractmethod
    def get_archived_reading_count(self) -> int:
        """Get total count of archived readings."""
        pass

    @abstractmethod
    def get_raw_reading_count(self) -> int:
        """Get total count of non-archived (raw) readings."""
        pass

    # Initialization
    @abstractmethod
    def initialize(self) -> None:
        """Initialize the repository (create tables, load data)."""
        pass

    @abstractmethod
    def close(self) -> None:
        """Close the repository and release resources."""
        pass