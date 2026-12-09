"""
Unit tests for AuditService.
"""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.models.device import Device, DeviceStatus, DeviceType
from app.models.user import User, UserRole, UserStatus
from app.services.audit_service import AuditService


class TestAuditService:
    """Test AuditService functionality."""

    @pytest.fixture
    def mock_repo(self):
        """Create a mock repository."""
        return Mock()

    @pytest.fixture
    def audit_service(self, mock_repo):
        """Create an AuditService with mock repository."""
        return AuditService(mock_repo)

    @pytest.fixture
    def sample_user(self):
        """Create a sample user."""
        return User(
            user_id="user_001",
            username="testuser",
            password_hash="hash",
            role=UserRole.OPERATOR,
            status=UserStatus.ACTIVE,
            assigned_roads=frozenset(["ROAD_A"]),
        )

    @pytest.fixture
    def sample_device(self):
        """Create a sample device."""
        return Device(
            device_id="device_001",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            status=DeviceStatus.ACTIVE,
            secret_key="secret",
        )

    def test_log_event(self, audit_service, mock_repo):
        """Test logging a generic event."""
        event = AuditEvent(
            event_id="evt_001",
            event_type=AuditEventType.LOGIN_SUCCESS,
            timestamp=datetime.now(UTC),
            actor_id="user_001",
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description="Test event",
        )
        audit_service.log_event(event)
        mock_repo.add_event.assert_called_once_with(event)

    def test_log_authentication_success(self, audit_service, mock_repo):
        """Test logging successful authentication."""
        audit_service.log_authentication_success(
            actor_id="user_001",
            actor_type="user",
            description="Successful login",
            road_id="ROAD_A",
            device_id="device_001",
            metadata={"ip": "192.168.1.1"},
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.LOGIN_SUCCESS
        assert event.severity == AuditEventSeverity.INFO
        assert event.actor_id == "user_001"
        assert event.get_metadata("ip") == "192.168.1.1"

    def test_log_authentication_failure(self, audit_service, mock_repo):
        """Test logging failed authentication."""
        audit_service.log_authentication_failure(
            actor_id="user_001",
            actor_type="user",
            reason="Invalid password",
            road_id="ROAD_A",
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.LOGIN_FAILED
        assert event.severity == AuditEventSeverity.WARNING
        assert "Invalid password" in event.description

    def test_log_device_registration(self, audit_service, mock_repo):
        """Test logging device registration."""
        audit_service.log_device_registration(
            device_id="device_001",
            road_id="ROAD_A",
            actor_id="admin",
            metadata={"type": "camera"},
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.DEVICE_REGISTERED
        assert event.device_id == "device_001"
        assert event.road_id == "ROAD_A"

    def test_log_device_revocation(self, audit_service, mock_repo):
        """Test logging device revocation."""
        audit_service.log_device_revocation(
            device_id="device_001",
            road_id="ROAD_A",
            actor_id="admin",
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.DEVICE_REVOKED
        assert event.severity == AuditEventSeverity.WARNING

    def test_log_reading_rejected_severity_mapping(self, audit_service, mock_repo):
        """Test that reading rejections get correct severity."""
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

        for error_type, expected_severity in severity_map.items():
            mock_repo.reset_mock()
            audit_service.log_reading_rejected(
                device_id="device_001",
                road_id="ROAD_A",
                reason="Test reason",
                error_type=error_type,
            )
            event = mock_repo.add_event.call_args[0][0]
            assert event.severity == expected_severity, f"Failed for {error_type}"

    def test_log_reading_rejected_unknown_error_type(self, audit_service, mock_repo):
        """Test reading rejection with unknown error type defaults to WARNING."""
        audit_service.log_reading_rejected(
            device_id="device_001",
            road_id="ROAD_A",
            reason="Unknown error",
            error_type="UnknownError",
        )
        event = mock_repo.add_event.call_args[0][0]
        assert event.severity == AuditEventSeverity.WARNING

    def test_log_permission_failure(self, audit_service, mock_repo):
        """Test logging permission failure."""
        audit_service.log_permission_failure(
            actor_id="user_001",
            actor_type="user",
            resource="road",
            action="view_readings",
            road_id="ROAD_B",
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.PERMISSION_DENIED
        assert event.severity == AuditEventSeverity.WARNING
        assert (
            "PERMISSION_DENIED" in event.description
            or "Permission denied" in event.description
        )

    def test_log_role_change(self, audit_service, mock_repo):
        """Test logging role change."""
        audit_service.log_role_change(
            target_user_id="user_002",
            old_role="operator",
            new_role="admin",
            actor_id="admin_001",
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.ROLE_CHANGED
        assert event.get_metadata("old_role") == "operator"
        assert event.get_metadata("new_role") == "admin"

    def test_log_config_change(self, audit_service, mock_repo):
        """Test logging configuration change."""
        audit_service.log_config_change(
            setting="rate_limit",
            old_value="100",
            new_value="200",
            actor_id="admin_001",
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.CONFIG_CHANGED
        assert event.get_metadata("setting") == "rate_limit"
        assert event.get_metadata("changed") == "true"
        # Values should not be logged for security
        assert "old_value" not in event.metadata
        assert "new_value" not in event.metadata

    def test_log_data_export(self, audit_service, mock_repo):
        """Test logging data export."""
        audit_service.log_data_export(
            actor_id="admin_001",
            data_type="user_data",
            record_count=100,
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.DATA_EXPORTED
        assert event.get_metadata("record_count") == 100

    def test_log_data_deletion(self, audit_service, mock_repo):
        """Test logging data deletion."""
        audit_service.log_data_deletion(
            actor_id="admin_001",
            data_type="audit_events",
            record_count=50,
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.DATA_DELETED
        assert event.severity == AuditEventSeverity.WARNING

    def test_log_system_event(self, audit_service, mock_repo):
        """Test logging generic system event."""
        audit_service.log_system_event(
            event_type=AuditEventType.DATA_DELETED,
            description="Archived 100 readings",
            severity=AuditEventSeverity.INFO,
            metadata={"count": 100},
        )
        mock_repo.add_event.assert_called_once()
        event = mock_repo.add_event.call_args[0][0]
        assert event.event_type == AuditEventType.DATA_DELETED
        assert event.actor_id == "system"
        assert event.actor_type == "user"


class TestGetAuditService:
    """Test get_audit_service factory function."""

    def test_get_audit_service_creates_instance(self):
        """Test that get_audit_service creates a new instance."""
        # Reset global
        import app.services.audit_service as audit_module
        from app.core.config import get_settings
        from app.repositories.sqlite_repository import SQLiteRepository
        from app.services.audit_service import get_audit_service

        audit_module._audit_service = None

        repo = SQLiteRepository(get_settings().database_url)
        repo.initialize()

        service = get_audit_service(repo)
        assert isinstance(service, AuditService)

        # Second call should return same instance
        service2 = get_audit_service()
        assert service is service2

    def test_get_audit_service_requires_repo_first(self):
        """Test that get_audit_service requires repository on first call."""
        import app.services.audit_service as audit_module
        from app.core.exceptions import ConfigurationError
        from app.services.audit_service import get_audit_service

        audit_module._audit_service = None

        with pytest.raises(ConfigurationError):
            get_audit_service()
