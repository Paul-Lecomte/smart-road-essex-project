"""
Unit tests for RetentionService.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

import pytest

from app.core.exceptions import ConfigurationError, DatabaseError
from app.models.audit_event import AuditEventSeverity, AuditEventType
from app.models.user import User, UserRole, UserStatus
from app.services.retention_service import RetentionService


class TestRetentionService:
    """Test RetentionService functionality."""

    @pytest.fixture
    def mock_repo(self):
        """Create a mock repository."""
        repo = Mock()
        repo.archive_old_readings.return_value = 5
        repo.delete_archived_readings.return_value = 3
        repo.get_reading_count_by_age.return_value = 10
        repo.get_archived_reading_count.return_value = 100
        repo.get_raw_reading_count.return_value = 50
        return repo

    @pytest.fixture
    def mock_audit_service(self):
        """Create a mock audit service."""
        return Mock()

    @pytest.fixture
    def retention_service(self, mock_repo, mock_audit_service):
        """Create a RetentionService with mocks."""
        with patch("app.services.retention_service.get_settings") as mock_settings:
            mock_settings.return_value.retention_raw_readings_days = 7
            mock_settings.return_value.retention_archived_days = 30
            service = RetentionService(mock_repo, mock_audit_service)
            return service

    def test_run_retention_job_archive_and_delete(
        self, retention_service, mock_repo, mock_audit_service
    ):
        """Test running the full retention job."""
        results = retention_service.run_retention_job()

        assert results["archived_count"] == 5
        assert results["deleted_count"] == 3
        assert results["errors"] == []

        # Verify archive was called with correct date (7 days ago)
        mock_repo.archive_old_readings.assert_called_once()
        archive_arg = mock_repo.archive_old_readings.call_args[0][0]
        expected = datetime.now(UTC) - timedelta(days=7)
        assert abs((archive_arg - expected).total_seconds()) < 2

        # Verify delete was called with correct date (30 days ago)
        mock_repo.delete_archived_readings.assert_called_once()
        delete_arg = mock_repo.delete_archived_readings.call_args[0][0]
        expected = datetime.now(UTC) - timedelta(days=30)
        assert abs((delete_arg - expected).total_seconds()) < 2

        # Verify audit events logged
        assert mock_audit_service.log_system_event.call_count == 2

    def test_run_retention_job_archive_error(
        self, retention_service, mock_repo, mock_audit_service
    ):
        """Test retention job handles archive error."""
        mock_repo.archive_old_readings.side_effect = DatabaseError("Archive failed")

        results = retention_service.run_retention_job()

        assert results["archived_count"] == 0
        assert "Archival failed: Archive failed" in results["errors"]
        # Delete should still run
        mock_repo.delete_archived_readings.assert_called_once()

    def test_run_retention_job_delete_error(
        self, retention_service, mock_repo, mock_audit_service
    ):
        """Test retention job handles delete error."""
        mock_repo.delete_archived_readings.side_effect = DatabaseError("Delete failed")

        results = retention_service.run_retention_job()

        assert results["deleted_count"] == 0
        assert "Deletion failed: Delete failed" in results["errors"]

    def test_archive_readings(self, retention_service, mock_repo, mock_audit_service):
        """Test manual archive operation."""
        before_date = datetime.now(UTC) - timedelta(days=7)
        count = retention_service.archive_readings(before_date)

        assert count == 5
        mock_repo.archive_old_readings.assert_called_once_with(before_date)
        mock_audit_service.log_system_event.assert_called_once()
        event = mock_audit_service.log_system_event.call_args[1]
        assert event["event_type"] == AuditEventType.DATA_ARCHIVED

    def test_delete_archived_readings(
        self, retention_service, mock_repo, mock_audit_service
    ):
        """Test manual delete operation."""
        before_date = datetime.now(UTC) - timedelta(days=30)
        count = retention_service.delete_archived_readings(before_date)

        assert count == 3
        mock_repo.delete_archived_readings.assert_called_once_with(before_date)
        mock_audit_service.log_system_event.assert_called_once()
        event = mock_audit_service.log_system_event.call_args[1]
        assert event["event_type"] == AuditEventType.DATA_DELETED
        assert event["severity"] == AuditEventSeverity.WARNING

    def test_get_retention_stats(self, retention_service, mock_repo):
        """Test getting retention statistics."""
        stats = retention_service.get_retention_stats()

        assert "0-1 days" in stats
        assert "1-3 days" in stats
        assert "3-7 days" in stats
        assert "7-14 days" in stats
        assert "14-30 days" in stats
        assert "30+ days" in stats
        assert stats["archived_total"] == 100
        assert stats["raw_total"] == 50

        # Verify get_reading_count_by_age called for each bracket
        assert mock_repo.get_reading_count_by_age.call_count == 6

    def test_export_user_data(self, retention_service, mock_repo, mock_audit_service):
        """Test GDPR user data export."""
        user = User(
            user_id="user_001",
            username="testuser",
            password_hash="hash",
            role=UserRole.OPERATOR,
            status=UserStatus.ACTIVE,
            assigned_roads=frozenset(["ROAD_A", "ROAD_B"]),
            created_at=datetime.now(UTC),
            last_login=datetime.now(UTC),
        )
        mock_repo.get_user.return_value = user

        data = retention_service.export_user_data("user_001")

        assert data["user"]["user_id"] == "user_001"
        assert data["user"]["username"] == "testuser"
        assert data["user"]["role"] == "operator"
        assert data["user"]["status"] == "active"
        assert set(data["user"]["assigned_roads"]) == {"ROAD_A", "ROAD_B"}
        assert "exported_at" in data

        # Verify audit event logged
        mock_audit_service.log_system_event.assert_called_once()
        event = mock_audit_service.log_system_event.call_args[1]
        assert event["event_type"] == AuditEventType.DATA_EXPORTED

    def test_export_user_data_not_found(self, retention_service, mock_repo):
        """Test export for non-existent user."""
        mock_repo.get_user.return_value = None

        with pytest.raises(ValueError, match="User user_999 not found"):
            retention_service.export_user_data("user_999")

    def test_delete_user_data_requires_confirmation(self, retention_service):
        """Test that deletion requires confirmation."""
        with pytest.raises(ValueError, match="Deletion requires explicit confirmation"):
            retention_service.delete_user_data("user_001", confirm=False)

    def test_delete_user_data_success(
        self, retention_service, mock_repo, mock_audit_service
    ):
        """Test successful user data deletion."""
        user = User(
            user_id="user_001",
            username="testuser",
            password_hash="hash",
            role=UserRole.OPERATOR,
            status=UserStatus.ACTIVE,
        )
        mock_repo.get_user.return_value = user
        mock_repo.delete_user.return_value = True

        result = retention_service.delete_user_data("user_001", confirm=True)

        assert result is True
        mock_repo.delete_user.assert_called_once_with("user_001")

        # Verify audit event logged before deletion
        mock_audit_service.log_system_event.assert_called_once()
        event = mock_audit_service.log_system_event.call_args[1]
        assert event["event_type"] == AuditEventType.DATA_DELETED

    def test_delete_user_data_not_found(self, retention_service, mock_repo):
        """Test deletion of non-existent user."""
        mock_repo.get_user.return_value = None
        mock_repo.delete_user.return_value = False

        result = retention_service.delete_user_data("user_999", confirm=True)

        assert result is False

    def test_purge_expired_sessions(
        self, retention_service, mock_repo, mock_audit_service
    ):
        """Test purging expired sessions."""
        with patch(
            "app.services.authentication.get_authentication_service"
        ) as mock_get_auth:
            mock_auth = Mock()
            mock_auth.cleanup_expired_sessions.return_value = 5
            mock_get_auth.return_value = mock_auth

            purged = retention_service.purge_expired_sessions()

            assert purged == 5
            mock_auth.cleanup_expired_sessions.assert_called_once()
            mock_audit_service.log_system_event.assert_called_once()
            event = mock_audit_service.log_system_event.call_args[1]
            assert event["event_type"] == AuditEventType.DATA_DELETED


class TestGetRetentionService:
    """Test get_retention_service factory function."""

    def test_get_retention_service_creates_instance(self):
        """Test that get_retention_service creates a new instance."""
        # Reset global
        import app.services.retention_service as retention_module
        from app.core.config import get_settings
        from app.repositories.sqlite_repository import SQLiteRepository
        from app.services.retention_service import (
            get_retention_service,
        )

        retention_module._retention_service = None

        repo = SQLiteRepository(get_settings().database_url)
        repo.initialize()

        service = get_retention_service(repo)
        assert isinstance(service, RetentionService)

        # Second call should return same instance
        service2 = get_retention_service()
        assert service is service2

    def test_get_retention_service_requires_repo_first(self):
        """Test that get_retention_service requires repository on first call."""
        import app.services.retention_service as retention_module
        from app.services.retention_service import get_retention_service

        retention_module._retention_service = None

        with pytest.raises(ConfigurationError):
            get_retention_service()
