"""
User model for SmartRoad.

Represents staff accounts with roles and authentication.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class UserRole(str, Enum):
    """User roles in the system."""

    ADMIN = "admin"
    OPERATOR = "operator"
    AUDITOR = "auditor"


class UserStatus(str, Enum):
    """User account status."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    LOCKED = "locked"


@dataclass(frozen=True)
class User:
    """
    Staff user account.

    Immutable dataclass representing a user in the system.
    """

    user_id: str
    username: str
    password_hash: str
    role: UserRole
    status: UserStatus = UserStatus.ACTIVE
    assigned_roads: frozenset[str] = field(default_factory=frozenset)
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_login: Optional[datetime] = None
    failed_login_attempts: int = 0

    def __post_init__(self):
        """Validate user data after initialization."""
        if not self.user_id:
            raise ValueError("user_id cannot be empty")
        if not self.username:
            raise ValueError("username cannot be empty")
        if not self.password_hash:
            raise ValueError("password_hash cannot be empty")
        if not isinstance(self.role, UserRole):
            raise ValueError(f"Invalid role: {self.role}")
        if not isinstance(self.status, UserStatus):
            raise ValueError(f"Invalid status: {self.status}")

    def can_access_road(self, road_id: str) -> bool:
        """
        Check if user can access a specific road.

        Args:
            road_id: The road identifier to check.

        Returns:
            True if user can access the road, False otherwise.
        """
        if self.role == UserRole.ADMIN:
            return True
        if self.role == UserRole.OPERATOR:
            return road_id in self.assigned_roads
        if self.role == UserRole.AUDITOR:
            return False  # Auditors have read-only event access, not road data
        return False

    def has_permission(self, permission: str) -> bool:
        """
        Check if user has a specific permission.

        Args:
            permission: The permission to check.

        Returns:
            True if user has the permission, False otherwise.
        """
        permissions = {
            UserRole.ADMIN: {
                "view_roads",
                "view_readings",
                "view_advisories",
                "manage_devices",
                "view_events",
                "manage_users",
                "manage_config",
                "export_data",
                "delete_data",
            },
            UserRole.OPERATOR: {
                "view_roads",
                "view_readings",
                "view_advisories",
                "view_events",
            },
            UserRole.AUDITOR: {
                "view_events",
            },
        }
        return permission in permissions.get(self.role, set())

    def is_active(self) -> bool:
        """Check if user account is active."""
        return self.status == UserStatus.ACTIVE

    def with_password_hash(self, new_hash: str) -> "User":
        """Return a new User with updated password hash."""
        return User(
            user_id=self.user_id,
            username=self.username,
            password_hash=new_hash,
            role=self.role,
            status=self.status,
            assigned_roads=self.assigned_roads,
            created_at=self.created_at,
            last_login=self.last_login,
            failed_login_attempts=self.failed_login_attempts,
        )

    def with_status(self, new_status: UserStatus) -> "User":
        """Return a new User with updated status."""
        return User(
            user_id=self.user_id,
            username=self.username,
            password_hash=self.password_hash,
            role=self.role,
            status=new_status,
            assigned_roads=self.assigned_roads,
            created_at=self.created_at,
            last_login=self.last_login,
            failed_login_attempts=self.failed_login_attempts,
        )

    def with_last_login(self, login_time: datetime) -> "User":
        """Return a new User with updated last login time."""
        return User(
            user_id=self.user_id,
            username=self.username,
            password_hash=self.password_hash,
            role=self.role,
            status=self.status,
            assigned_roads=self.assigned_roads,
            created_at=self.created_at,
            last_login=login_time,
            failed_login_attempts=0,
        )

    def with_failed_login(self) -> "User":
        """Return a new User with incremented failed login attempts."""
        return User(
            user_id=self.user_id,
            username=self.username,
            password_hash=self.password_hash,
            role=self.role,
            status=self.status,
            assigned_roads=self.assigned_roads,
            created_at=self.created_at,
            last_login=self.last_login,
            failed_login_attempts=self.failed_login_attempts + 1,
        )

    def to_dict(self) -> dict:
        """Convert user to dictionary (excluding password hash)."""
        return {
            "user_id": self.user_id,
            "username": self.username,
            "role": self.role.value,
            "status": self.status.value,
            "assigned_roads": list(self.assigned_roads),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login": self.last_login.isoformat() if self.last_login else None,
            "failed_login_attempts": self.failed_login_attempts,
        }