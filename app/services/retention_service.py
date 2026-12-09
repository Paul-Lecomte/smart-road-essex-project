"""
Retention service for SmartRoad.

Implements data retention, archival, and deletion policies per GDPR
and operational requirements.
"""

from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.core.exceptions import DatabaseError
from app.models.audit_event import AuditEventSeverity, AuditEventType
from app.repositories.repository import SmartRoadRepository
from app.services.audit_service import AuditService, get_audit_service


class RetentionService:
    """
    Service for managing data retention and archival.

    Policy:
    - First 7 days: Retain encrypted raw readings for operational analysis
    - After 7 days: Archive raw readings into road-level summaries
    - After 30 days archived: Delete archived data
    """

    def __init__(
        self,
        repository: SmartRoadRepository,
        audit_service: AuditService = None,
    ):
        """
        Initialize the retention service.

        Args:
            repository: Data repository.
            audit_service: Audit service for logging operations.
        """
        self._repository = repository
        self._audit_service = audit_service or get_audit_service(repository)
        self._settings = get_settings()

    def run_retention_job(self) -> dict:
        """
        Run the full retention maintenance job.

        Executes:
        1. Archive readings older than 7 days
        2. Delete archived readings older than 30 days

        Returns:
            Dictionary with counts of archived and deleted readings.
        """
        results = {
            "archived_count": 0,
            "deleted_count": 0,
            "errors": [],
        }

        try:
            # Archive old readings (older than 7 days)
            archive_before = datetime.now(UTC) - timedelta(
                days=self._settings.retention_raw_readings_days
            )
            archived = self._repository.archive_old_readings(archive_before)
            results["archived_count"] = archived

            if archived > 0:
                self._audit_service.log_system_event(
                    event_type=AuditEventType.DATA_ARCHIVED,
                    description=f"Archived {archived} readings older than {self._settings.retention_raw_readings_days} days",
                    severity=AuditEventSeverity.INFO,
                    metadata={
                        "count": archived,
                        "archive_before": archive_before.isoformat(),
                    },
                )

        except DatabaseError as e:
            results["errors"].append(f"Archival failed: {e}")

        try:
            # Delete archived readings (older than 30 days archived)
            delete_before = datetime.now(UTC) - timedelta(
                days=self._settings.retention_archived_days
            )
            deleted = self._repository.delete_archived_readings(delete_before)
            results["deleted_count"] = deleted

            if deleted > 0:
                self._audit_service.log_system_event(
                    event_type=AuditEventType.DATA_DELETED,
                    description=f"Deleted {deleted} archived readings older than {self._settings.retention_archived_days} days",
                    severity=AuditEventSeverity.INFO,
                    metadata={
                        "count": deleted,
                        "delete_before": delete_before.isoformat(),
                    },
                )

        except DatabaseError as e:
            results["errors"].append(f"Deletion failed: {e}")

        return results

    def archive_readings(self, before_date: datetime) -> int:
        """
        Archive readings older than the given date.

        Args:
            before_date: Archive readings with timestamp before this date.

        Returns:
            Number of readings archived.
        """
        count = self._repository.archive_old_readings(before_date)
        if count > 0:
            self._audit_service.log_system_event(
                event_type=AuditEventType.DATA_ARCHIVED,
                description=f"Manually archived {count} readings before {before_date.isoformat()}",
                severity=AuditEventSeverity.INFO,
                metadata={"count": count, "before_date": before_date.isoformat()},
            )
        return count

    def delete_archived_readings(self, before_date: datetime) -> int:
        """
        Delete archived readings older than the given date.

        Args:
            before_date: Delete archived readings with timestamp before this date.

        Returns:
            Number of readings deleted.
        """
        count = self._repository.delete_archived_readings(before_date)
        if count > 0:
            self._audit_service.log_system_event(
                event_type=AuditEventType.DATA_DELETED,
                description=f"Manually deleted {count} archived readings before {before_date.isoformat()}",
                severity=AuditEventSeverity.WARNING,
                metadata={"count": count, "before_date": before_date.isoformat()},
            )
        return count

    def get_retention_stats(self) -> dict:
        """
        Get statistics about data age distribution.

        Returns:
            Dictionary with counts by age brackets.
        """
        datetime.now(UTC)
        stats = {}

        # Count readings by age brackets
        brackets = [
            ("0-1 days", 1),
            ("1-3 days", 3),
            ("3-7 days", 7),
            ("7-14 days", 14),
            ("14-30 days", 30),
            ("30+ days", None),
        ]

        for label, days in brackets:
            if days is None:
                # 30+ days
                count = self._repository.get_reading_count_by_age(30)
            else:
                count = self._repository.get_reading_count_by_age(days)
            stats[label] = count

        # Calculate archived counts
        stats["archived_total"] = self._repository.get_archived_reading_count()
        stats["raw_total"] = self._repository.get_raw_reading_count()

        return stats

    def export_user_data(self, user_id: str) -> dict:
        """
        Export all data associated with a user (GDPR Article 15).

        Args:
            user_id: The user identifier.

        Returns:
            Dictionary with user data.
        """

        user = self._repository.get_user(user_id)
        if not user:
            raise ValueError(f"User {user_id} not found")

        # Log the export request
        self._audit_service.log_system_event(
            event_type=AuditEventType.DATA_EXPORTED,
            description=f"User data export requested for user {user_id}",
            severity=AuditEventSeverity.INFO,
            actor_id=user_id,
            actor_type="user",
            metadata={"user_id": user_id},
        )

        return {
            "user": {
                "user_id": user.user_id,
                "username": user.username,
                "role": user.role.value,
                "status": user.status.value,
                "assigned_roads": list(user.assigned_roads),
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "last_login": user.last_login.isoformat() if user.last_login else None,
            },
            "exported_at": datetime.now(UTC).isoformat(),
        }

    def delete_user_data(self, user_id: str, confirm: bool = False) -> bool:
        """
        Delete all data associated with a user (GDPR Article 17).

        Args:
            user_id: The user identifier.
            confirm: Must be True to confirm deletion.

        Returns:
            True if deleted, False if user not found.

        Raises:
            ValueError: If confirmation not provided.
        """
        if not confirm:
            raise ValueError("Deletion requires explicit confirmation")

        user = self._repository.get_user(user_id)
        if not user:
            return False

        # Log the deletion request before deleting
        self._audit_service.log_system_event(
            event_type=AuditEventType.DATA_DELETED,
            description=f"User data deletion requested for user {user_id}",
            severity=AuditEventSeverity.WARNING,
            actor_id=user_id,
            actor_type="user",
            metadata={"user_id": user_id},
        )

        # Delete the user (cascade will handle related data)
        return self._repository.delete_user(user_id)

    def purge_expired_sessions(self) -> int:
        """
        Purge expired authentication sessions.

        Returns:
            Number of sessions purged.
        """
        from app.services.authentication import get_authentication_service

        auth_service = get_authentication_service(self._repository)
        purged = auth_service.cleanup_expired_sessions()

        if purged > 0:
            self._audit_service.log_system_event(
                event_type=AuditEventType.DATA_DELETED,
                description=f"Purged {purged} expired sessions",
                severity=AuditEventSeverity.INFO,
                metadata={"purged_count": purged},
            )

        return purged


# Global retention service instance
_retention_service: RetentionService | None = None


def get_retention_service(
    repository: SmartRoadRepository = None,
    audit_service: AuditService = None,
) -> RetentionService:
    """
    Get or create the global retention service instance.

    Args:
        repository: Required for first initialization.
        audit_service: Optional audit service.

    Returns:
        RetentionService instance.

    Raises:
        ConfigurationError: If repository not provided on first call.
    """
    global _retention_service
    if _retention_service is None:
        if repository is None:
            from app.core.exceptions import ConfigurationError

            raise ConfigurationError("Repository required for first initialization")
        _retention_service = RetentionService(repository, audit_service)
    return _retention_service
