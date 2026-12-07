"""
Device service for SmartRoad.

Handles device registration, revocation, key rotation, and status management.
"""

import secrets
from datetime import UTC, datetime

from app.core.exceptions import DeviceError
from app.core.security import get_security_manager
from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.models.device import Device, DeviceStatus, DeviceType
from app.models.user import User
from app.repositories.repository import SmartRoadRepository
from app.services.authorization import get_authorization_service


class DeviceService:
    """
    Service for device management operations.

    All operations require admin authorization.
    """

    def __init__(self, repository: SmartRoadRepository):
        self._repository = repository
        self._security = get_security_manager()
        self._authz = get_authorization_service(repository)

    def register_device(
        self,
        admin_user: User,
        device_type: DeviceType,
        road_id: str,
        name: str = "",
        description: str = "",
    ) -> Device:
        """
        Register a new device.

        Args:
            admin_user: The admin user performing the registration.
            device_type: The type of device.
            road_id: The road the device is assigned to.
            name: Optional device name.
            description: Optional device description.

        Returns:
            The registered Device with generated secret key.

        Raises:
            AuthorizationError: If user is not admin.
            DeviceError: If road doesn't exist or device ID conflicts.
        """
        # Check admin permission
        self._authz.require_permission(admin_user, "register_device")

        # Verify road exists
        road = self._repository.get_road(road_id)
        if not road:
            raise DeviceError(f"Road {road_id} does not exist")

        # Generate device ID and secret
        device_id = f"{device_type.value}_{secrets.token_hex(4)}"
        secret_key = self._security.generate_device_secret()

        # Create device
        device = Device(
            device_id=device_id,
            device_type=device_type,
            road_id=road_id,
            status=DeviceStatus.ACTIVE,
            secret_key=secret_key,
            name=name,
            description=description,
            registered_at=datetime.now(UTC),
        )

        # Save to repository
        self._repository.register_device(device)

        # Update road with device assignment
        updated_road = road.with_device(device_id)
        self._repository.update_road(updated_road)

        # Record audit event
        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=AuditEventType.DEVICE_REGISTERED,
            timestamp=datetime.now(UTC),
            actor_id=admin_user.user_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"Device {device_id} registered for {road_id}",
            road_id=road_id,
            device_id=device_id,
        ).with_metadata("device_type", device_type.value)
        self._repository.add_event(event)

        return device

    def revoke_device(self, admin_user: User, device_id: str) -> bool:
        """
        Revoke a device.

        Args:
            admin_user: The admin user performing the revocation.
            device_id: The device to revoke.

        Returns:
            True if device was revoked.

        Raises:
            AuthorizationError: If user is not admin.
            DeviceError: If device doesn't exist.
        """
        self._authz.require_permission(admin_user, "revoke_device")

        device = self._repository.get_device(device_id)
        if not device:
            raise DeviceError(f"Device {device_id} not found")

        if device.is_revoked():
            return False  # Already revoked

        # Revoke in repository
        success = self._repository.revoke_device(device_id)

        if success:
            # Update road to remove device
            road = self._repository.get_road(device.road_id)
            if road:
                updated_road = road.without_device(device_id)
                self._repository.update_road(updated_road)

            # Record audit event
            event = AuditEvent(
                event_id=f"evt_{secrets.token_hex(8)}",
                event_type=AuditEventType.DEVICE_REVOKED,
                timestamp=datetime.now(UTC),
                actor_id=admin_user.user_id,
                actor_type="user",
                severity=AuditEventSeverity.WARNING,
                description=f"Device {device_id} revoked",
                road_id=device.road_id,
                device_id=device_id,
            )
            self._repository.add_event(event)

        return success

    def rotate_device_key(self, admin_user: User, device_id: str) -> Device:
        """
        Rotate a device's secret key.

        Args:
            admin_user: The admin user performing the rotation.
            device_id: The device to rotate key for.

        Returns:
            The updated Device with new secret key.

        Raises:
            AuthorizationError: If user is not admin.
            DeviceError: If device doesn't exist.
        """
        self._authz.require_permission(admin_user, "rotate_device_key")

        device = self._repository.get_device(device_id)
        if not device:
            raise DeviceError(f"Device {device_id} not found")

        # Generate new secret
        new_secret = self._security.generate_device_secret()
        updated_device = device.with_secret_key(new_secret)

        self._repository.update_device(updated_device)

        # Record audit event
        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=AuditEventType.DEVICE_KEY_ROTATED,
            timestamp=datetime.now(UTC),
            actor_id=admin_user.user_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"Device {device_id} key rotated",
            road_id=device.road_id,
            device_id=device_id,
        )
        self._repository.add_event(event)

        return updated_device

    def change_device_status(
        self, admin_user: User, device_id: str, new_status: DeviceStatus
    ) -> Device:
        """
        Change a device's status.

        Args:
            admin_user: The admin user performing the change.
            device_id: The device to update.
            new_status: The new status.

        Returns:
            The updated Device.

        Raises:
            AuthorizationError: If user is not admin.
            DeviceError: If device doesn't exist.
        """
        self._authz.require_permission(admin_user, "manage_devices")

        device = self._repository.get_device(device_id)
        if not device:
            raise DeviceError(f"Device {device_id} not found")

        updated_device = device.with_status(new_status)
        self._repository.update_device(updated_device)

        # Record audit event
        event = (
            AuditEvent(
                event_id=f"evt_{secrets.token_hex(8)}",
                event_type=AuditEventType.DEVICE_STATUS_CHANGED,
                timestamp=datetime.now(UTC),
                actor_id=admin_user.user_id,
                actor_type="user",
                severity=AuditEventSeverity.INFO,
                description=f"Device {device_id} status changed to {new_status.value}",
                road_id=device.road_id,
                device_id=device_id,
            )
            .with_metadata("old_status", device.status.value)
            .with_metadata("new_status", new_status.value)
        )
        self._repository.add_event(event)

        return updated_device

    def get_device(self, device_id: str, include_secret: bool = False) -> Device | None:
        """
        Get a device by ID.

        Args:
            device_id: The device ID.
            include_secret: Whether to include secret key (admin only).

        Returns:
            The Device or None if not found.
        """
        device = self._repository.get_device(device_id)
        if device and not include_secret:
            # Return device without secret for non-admin views
            return Device(
                device_id=device.device_id,
                device_type=device.device_type,
                road_id=device.road_id,
                status=device.status,
                secret_key="",  # Don't expose secret
                name=device.name,
                description=device.description,
                registered_at=device.registered_at,
                last_seen=device.last_seen,
                key_rotated_at=device.key_rotated_at,
                metadata=device.metadata,
            )
        return device

    def list_devices(self, road_id: str | None = None) -> list[Device]:
        """
        List devices, optionally filtered by road.

        Args:
            road_id: Optional road to filter by.

        Returns:
            List of devices (without secrets).
        """
        if road_id:
            devices = self._repository.get_devices_by_road(road_id)
        else:
            devices = self._repository.list_devices()

        # Return devices without secrets
        return [
            Device(
                device_id=d.device_id,
                device_type=d.device_type,
                road_id=d.road_id,
                status=d.status,
                secret_key="",
                name=d.name,
                description=d.description,
                registered_at=d.registered_at,
                last_seen=d.last_seen,
                key_rotated_at=d.key_rotated_at,
                metadata=d.metadata,
            )
            for d in devices
        ]

    def get_devices_for_road(self, road_id: str) -> list[Device]:
        """Get active devices for a road (for traffic engine)."""
        devices = self._repository.get_devices_by_road(road_id)
        return [d for d in devices if d.can_submit_readings()]


# Global device service instance
_device_service: DeviceService | None = None


def get_device_service(repository: SmartRoadRepository = None) -> DeviceService:
    """Get or create the global device service instance."""
    global _device_service
    if _device_service is None:
        if repository is None:
            from app.core.exceptions import ConfigurationError

            raise ConfigurationError("Repository required for first initialization")
        _device_service = DeviceService(repository)
    return _device_service
