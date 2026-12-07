"""
Audit service for SmartRoad.

Provides centralized audit logging with structured events.
"""

from datetime import UTC, datetime
from typing import Any

from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.repositories.repository import SmartRoadRepository


class AuditService:
    """
    Centralized audit logging service.

    Records security-relevant events for monitoring and compliance.
    Never logs sensitive data (passwords, tokens, secret keys).
    """

    def __init__(self, repository: SmartRoadRepository):
        """
        Initialize the audit service.

        Args:
            repository: Data repository for persistence.
        """
        self._repository = repository

    def log_event(self, event: AuditEvent) -> None:
        """
        Log an audit event.

        Args:
            event: The audit event to log.
        """
        self._repository.add_event(event)

    def log_authentication_success(
        self,
        actor_id: str,
        actor_type: str,
        description: str = "Successful authentication",
        road_id: str | None = None,
        device_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log successful authentication."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.LOGIN_SUCCESS,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type=actor_type,
            severity=AuditEventSeverity.INFO,
            description=description,
            road_id=road_id,
            device_id=device_id,
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_authentication_failure(
        self,
        actor_id: str,
        actor_type: str,
        reason: str,
        road_id: str | None = None,
        device_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log failed authentication attempt."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.LOGIN_FAILED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type=actor_type,
            severity=AuditEventSeverity.WARNING,
            description=f"Authentication failed: {reason}",
            road_id=road_id,
            device_id=device_id,
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_device_registration(
        self,
        device_id: str,
        road_id: str,
        actor_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log device registration."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.DEVICE_REGISTERED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"Device {device_id} registered to road {road_id}",
            road_id=road_id,
            device_id=device_id,
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_device_revocation(
        self,
        device_id: str,
        road_id: str,
        actor_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log device revocation."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.DEVICE_REVOKED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type="user",
            severity=AuditEventSeverity.WARNING,
            description=f"Device {device_id} revoked on road {road_id}",
            road_id=road_id,
            device_id=device_id,
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_reading_rejected(
        self,
        device_id: str,
        road_id: str,
        reason: str,
        error_type: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log rejected device reading."""
        severity_map = {
            "ReplayAttackError": AuditEventSeverity.CRITICAL,
            "SignatureError": AuditEventSeverity.WARNING,
            "AuthenticationError": AuditEventSeverity.WARNING,
            "AuthorizationError": AuditEventSeverity.WARNING,
            "ValidationError": AuditEventSeverity.INFO,
            "FreshnessError": AuditEventSeverity.INFO,
            "RateLimitError": AuditEventSeverity.WARNING,
            "PayloadTooLargeError": AuditEventSeverity.INFO,
        }

        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.READING_REJECTED,
            timestamp=datetime.now(UTC),
            actor_id=device_id,
            actor_type="device",
            severity=severity_map.get(error_type, AuditEventSeverity.WARNING),
            description=f"Reading rejected: {reason}",
            road_id=road_id,
            device_id=device_id,
        )
        event = event.with_metadata("error_type", error_type).with_metadata(
            "reason", reason
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_permission_failure(
        self,
        actor_id: str,
        actor_type: str,
        resource: str,
        action: str,
        road_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log permission/authorization failure."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.PERMISSION_DENIED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type=actor_type,
            severity=AuditEventSeverity.WARNING,
            description=f"Permission denied: {actor_type} {actor_id} attempted {action} on {resource}",
            road_id=road_id,
        )
        event = event.with_metadata("resource", resource).with_metadata(
            "action", action
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_role_change(
        self,
        target_user_id: str,
        old_role: str,
        new_role: str,
        actor_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log user role change."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.ROLE_CHANGED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"Role changed for user {target_user_id}: {old_role} -> {new_role}",
        )
        event = (
            event.with_metadata("target_user_id", target_user_id)
            .with_metadata("old_role", old_role)
            .with_metadata("new_role", new_role)
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_config_change(
        self,
        setting: str,
        old_value: str,
        new_value: str,
        actor_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log configuration change."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.CONFIG_CHANGED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"Configuration changed: {setting}",
        )
        # Don't log actual values if they might be sensitive
        event = event.with_metadata("setting", setting).with_metadata("changed", "true")
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_data_export(
        self,
        actor_id: str,
        data_type: str,
        record_count: int,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log data export operation."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.DATA_EXPORTED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"Data export: {data_type} ({record_count} records)",
        )
        event = event.with_metadata("data_type", data_type).with_metadata(
            "record_count", record_count
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_data_deletion(
        self,
        actor_id: str,
        data_type: str,
        record_count: int,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log data deletion operation."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=AuditEventType.DATA_DELETED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type="user",
            severity=AuditEventSeverity.WARNING,
            description=f"Data deletion: {data_type} ({record_count} records)",
        )
        event = event.with_metadata("data_type", data_type).with_metadata(
            "record_count", record_count
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)

    def log_system_event(
        self,
        event_type: AuditEventType,
        description: str,
        severity: AuditEventSeverity = AuditEventSeverity.INFO,
        actor_id: str = "system",
        actor_type: str = "user",
        road_id: str | None = None,
        device_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log a generic system event."""
        event = AuditEvent(
            event_id=f"evt_{datetime.now(UTC).timestamp()}",
            event_type=event_type,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type=actor_type,
            severity=severity,
            description=description,
            road_id=road_id,
            device_id=device_id,
        )
        if metadata:
            for k, v in metadata.items():
                event = event.with_metadata(k, v)
        self._repository.add_event(event)


# Global audit service instance
_audit_service: AuditService | None = None


def get_audit_service(repository: SmartRoadRepository = None) -> AuditService:
    """
    Get or create the global audit service instance.

    Args:
        repository: Required for first initialization.

    Returns:
        AuditService instance.

    Raises:
        ConfigurationError: If repository not provided on first call.
    """
    global _audit_service
    if _audit_service is None:
        if repository is None:
            from app.core.exceptions import ConfigurationError

            raise ConfigurationError("Repository required for first initialization")
        _audit_service = AuditService(repository)
    return _audit_service
