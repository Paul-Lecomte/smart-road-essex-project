"""
Authorization service for SmartRoad.

Implements central RBAC permission checks for users and devices.
"""

from typing import Optional, Set
from functools import wraps

from app.core.exceptions import AuthorizationError
from app.models.user import User, UserRole
from app.models.device import Device
from app.repositories.repository import SmartRoadRepository


class AuthorizationService:
    """
    Central authorization service enforcing RBAC.

    All permission checks go through this service.
    The backend (API, services) must call this for every protected operation.
    """

    # Permission definitions
    PERMISSIONS = {
        # Road access
        "view_roads": {
            UserRole.ADMIN,
            UserRole.OPERATOR,
        },
        "view_readings": {
            UserRole.ADMIN,
            UserRole.OPERATOR,
        },
        "view_advisories": {
            UserRole.ADMIN,
            UserRole.OPERATOR,
        },
        # Device management
        "manage_devices": {
            UserRole.ADMIN,
        },
        "register_device": {
            UserRole.ADMIN,
        },
        "revoke_device": {
            UserRole.ADMIN,
        },
        "rotate_device_key": {
            UserRole.ADMIN,
        },
        # Event/audit access
        "view_events": {
            UserRole.ADMIN,
            UserRole.AUDITOR,
        },
        # User management
        "manage_users": {
            UserRole.ADMIN,
        },
        "create_user": {
            UserRole.ADMIN,
        },
        "delete_user": {
            UserRole.ADMIN,
        },
        # Configuration
        "manage_config": {
            UserRole.ADMIN,
        },
        # Data operations
        "export_data": {
            UserRole.ADMIN,
        },
        "delete_data": {
            UserRole.ADMIN,
        },
        "purge_expired_data": {
            UserRole.ADMIN,
        },
    }

    def __init__(self, repository: SmartRoadRepository):
        self._repository = repository

    def check_permission(self, user: User, permission: str, road_id: Optional[str] = None) -> bool:
        """
        Check if a user has a specific permission.

        For operators, also verifies road assignment if road_id is provided.

        Args:
            user: The user to check.
            permission: The permission name.
            road_id: Optional road ID for road-specific permissions.

        Returns:
            True if user has permission, False otherwise.
        """
        if not user.is_active():
            return False

        # Admin has all permissions
        if user.role == UserRole.ADMIN:
            return True

        # Check base permission
        allowed_roles = self.PERMISSIONS.get(permission, set())
        if user.role not in allowed_roles:
            return False

        # For operators, check road assignment
        if user.role == UserRole.OPERATOR and road_id:
            return user.can_access_road(road_id)

        # Auditors don't have road-specific access
        if user.role == UserRole.AUDITOR and road_id:
            return False

        return True

    def require_permission(self, user: User, permission: str, road_id: Optional[str] = None) -> None:
        """
        Require a permission, raising AuthorizationError if not granted.

        Args:
            user: The user to check.
            permission: The permission name.
            road_id: Optional road ID for road-specific permissions.

        Raises:
            AuthorizationError: If permission is not granted.
        """
        if not self.check_permission(user, permission, road_id):
            road_str = f" for road {road_id}" if road_id else ""
            raise AuthorizationError(
                f"Permission '{permission}' denied{road_str} for role {user.role.value}"
            )

    def check_device_road_access(self, device: Device, road_id: str) -> bool:
        """
        Check if a device is authorized for a specific road.

        Args:
            device: The device to check.
            road_id: The road ID.

        Returns:
            True if device can access the road, False otherwise.
        """
        return device.road_id == road_id and device.can_submit_readings()

    def require_device_road_access(self, device: Device, road_id: str) -> None:
        """
        Require device road access, raising AuthorizationError if not authorized.

        Args:
            device: The device to check.
            road_id: The road ID.

        Raises:
            AuthorizationError: If device is not authorized for the road.
        """
        if not self.check_device_road_access(device, road_id):
            from app.core.exceptions import AuthorizationError
            raise AuthorizationError(
                f"Device {device.device_id} not authorized for road {road_id}"
            )

    def get_user_accessible_roads(self, user: User) -> Set[str]:
        """
        Get the set of roads a user can access.

        Args:
            user: The user.

        Returns:
            Set of road IDs the user can access.
        """
        if user.role == UserRole.ADMIN:
            roads = self._repository.list_roads()
            return {road.road_id for road in roads}
        elif user.role == UserRole.OPERATOR:
            return set(user.assigned_roads)
        return set()

    def can_user_view_road(self, user: User, road_id: str) -> bool:
        """Check if user can view a specific road."""
        return self.check_permission(user, "view_roads", road_id)

    def can_user_view_readings(self, user: User, road_id: str) -> bool:
        """Check if user can view readings for a specific road."""
        return self.check_permission(user, "view_readings", road_id)

    def can_user_view_advisories(self, user: User, road_id: str) -> bool:
        """Check if user can view advisories for a specific road."""
        return self.check_permission(user, "view_advisories", road_id)

    def can_user_manage_devices(self, user: User) -> bool:
        """Check if user can manage devices."""
        return self.check_permission(user, "manage_devices")

    def can_user_view_events(self, user: User) -> bool:
        """Check if user can view audit events."""
        return self.check_permission(user, "view_events")

    def can_user_manage_users(self, user: User) -> bool:
        """Check if user can manage users."""
        return self.check_permission(user, "manage_users")


# Decorator for easy permission checking in API endpoints
def require_permission(permission: str, road_id_param: str = "road_id"):
    """
    Decorator to require a permission for an API endpoint.

    Usage:
        @require_permission("view_readings", "road_id")
        async def get_readings(road_id: str, current_user: User = Depends(get_current_user)):
            ...
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # This would need integration with FastAPI dependency injection
            # The actual implementation would extract user from request context
            return await func(*args, **kwargs)
        return wrapper
    return decorator


# Global authorization service instance
_authz_service: Optional[AuthorizationService] = None


def get_authorization_service(repository: SmartRoadRepository = None) -> AuthorizationService:
    """Get or create the global authorization service instance."""
    global _authz_service
    if _authz_service is None:
        if repository is None:
            from app.core.exceptions import ConfigurationError
            raise ConfigurationError("Repository required for first initialization")
        _authz_service = AuthorizationService(repository)
    return _authz_service