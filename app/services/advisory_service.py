"""
Advisory generation service for SmartRoad.

Converts traffic engine results into structured, signed road-level advisories.
"""

import secrets
from datetime import UTC, datetime, timedelta
from types import MappingProxyType

from app.core.config import get_settings
from app.core.security import get_security_manager
from app.models.advisory import Advisory, AdvisoryStatus
from app.repositories.repository import SmartRoadRepository
from app.services.traffic_engine import TrafficEngine, get_traffic_engine


class AdvisoryService:
    """
    Service for generating and managing traffic advisories.

    Uses the traffic engine to evaluate road conditions and produces
    signed advisories with expiration and freshness guarantees.
    """

    # Advisory messages per status (immutable)
    STATUS_MESSAGES = MappingProxyType(
        {
            AdvisoryStatus.NORMAL: "Traffic flowing normally.",
            AdvisoryStatus.CONGESTION_REVIEW: "Traffic conditions require review.",
            AdvisoryStatus.NO_DATA: "No recent traffic data available.",
        }
    )

    # Default advisory validity period (seconds)
    DEFAULT_ADVISORY_TTL = 300  # 5 minutes

    def __init__(
        self,
        repository: SmartRoadRepository,
        traffic_engine: TrafficEngine = None,
    ):
        """
        Initialize the advisory service.

        Args:
            repository: Data repository for persistence.
            traffic_engine: Traffic engine for road evaluation.
        """
        self._repository = repository
        self._traffic_engine = traffic_engine or get_traffic_engine(repository)
        self._settings = get_settings()
        self._security = get_security_manager()

    def generate_advisory(self, road_id: str) -> Advisory:
        """
        Generate a traffic advisory for a specific road.

        Args:
            road_id: The road identifier.

        Returns:
            Signed Advisory with expiration and source readings.

        Raises:
            ValueError: If road doesn't exist.
        """
        # Verify road exists
        road = self._repository.get_road(road_id)
        if not road:
            raise ValueError(f"Road {road_id} does not exist")

        # Evaluate road using traffic engine
        status_str = self._traffic_engine.evaluate_road(road_id)
        status = AdvisoryStatus(status_str.lower())

        # Get road data for advisory details
        road_data = self._traffic_engine.get_road_data(road_id)

        # Build advisory message
        message = self._build_message(status, road_data)

        # Collect source reading IDs
        source_reading_ids = frozenset(road_data.latest_readings.keys())

        # Create advisory
        now = datetime.now(UTC)
        expires_at = now + timedelta(seconds=self.DEFAULT_ADVISORY_TTL)

        advisory = Advisory(
            advisory_id=f"adv_{secrets.token_hex(8)}",
            road_id=road_id,
            status=status,
            message=message,
            average_speed=road_data.average_speed,
            vehicle_count=road_data.total_vehicle_count if road_data.has_data else None,
            created_at=now,
            expires_at=expires_at,
            signature="",  # Will be set after signing
            source_reading_ids=source_reading_ids,
        )

        # Sign the advisory
        signed_advisory = self._sign_advisory(advisory)

        # Persist the advisory
        self._repository.save_advisory(signed_advisory)

        return signed_advisory

    def generate_all_advisories(self) -> list[Advisory]:
        """
        Generate advisories for all active roads.

        Returns:
            List of signed advisories.
        """
        roads = self._repository.list_roads()
        advisories = []
        for road in roads:
            if road.active:
                advisory = self.generate_advisory(road.road_id)
                advisories.append(advisory)
        return advisories

    def get_advisory(self, advisory_id: str) -> Advisory | None:
        """
        Retrieve an advisory by ID.

        Args:
            advisory_id: The advisory identifier.

        Returns:
            Advisory if found, None otherwise.
        """
        return self._repository.get_advisory(advisory_id)

    def get_latest_advisory(self, road_id: str) -> Advisory | None:
        """
        Get the latest advisory for a road.

        Args:
            road_id: The road identifier.

        Returns:
            Latest advisory if exists, None otherwise.
        """
        return self._repository.get_latest_advisory(road_id)

    def verify_advisory(self, advisory: Advisory) -> bool:
        """
        Verify an advisory's signature and freshness.

        Args:
            advisory: The advisory to verify.

        Returns:
            True if valid and not expired, False otherwise.
        """
        # Check expiration
        if advisory.is_expired():
            return False

        # Verify signature
        canonical = advisory.to_canonical_dict()
        canonical_bytes = self._security.canonicalize_payload(canonical)
        return self._security.verify_advisory_signature(
            canonical_bytes, advisory.signature
        )

    def get_valid_advisories(self) -> list[Advisory]:
        """
        Get all non-expired advisories.

        Returns:
            List of valid advisories.
        """
        all_advisories = []
        for road in self._repository.list_roads():
            if road.active:
                advisories = self._repository.get_road_advisories(
                    road.road_id, limit=10
                )
                for adv in advisories:
                    if not adv.is_expired():
                        all_advisories.append(adv)
        return all_advisories

    def _build_message(self, status: AdvisoryStatus, road_data) -> str:
        """Build human-readable advisory message."""
        base_message = self.STATUS_MESSAGES.get(status, "Status unknown.")

        if status == AdvisoryStatus.CONGESTION_REVIEW and road_data.has_data:
            details = []
            if road_data.average_speed is not None and road_data.average_speed < 20:
                details.append(f"average speed {road_data.average_speed:.1f} km/h")
            if road_data.total_vehicle_count >= 80:
                details.append(f"{road_data.total_vehicle_count} vehicles detected")
            if details:
                base_message += " (" + "; ".join(details) + ")."

        return base_message

    def _sign_advisory(self, advisory: Advisory) -> Advisory:
        """Sign advisory with HMAC-SHA256."""
        canonical = advisory.to_canonical_dict()
        canonical_bytes = self._security.canonicalize_payload(canonical)
        signature = self._security.sign_advisory(canonical_bytes)
        return advisory.with_signature(signature)


# Global advisory service instance
_advisory_service: AdvisoryService | None = None


def reset_advisory_service() -> None:
    """Reset the global advisory service instance. Useful for testing or reinitialization."""
    global _advisory_service
    _advisory_service = None


def get_advisory_service(
    repository: SmartRoadRepository = None,
    traffic_engine: TrafficEngine = None,
) -> AdvisoryService:
    """
    Get or create the global advisory service instance.

    Args:
        repository: Required for first initialization.
        traffic_engine: Optional traffic engine.

    Returns:
        AdvisoryService instance.

    Raises:
        ConfigurationError: If repository not provided on first call.
    """
    global _advisory_service
    if _advisory_service is None:
        if repository is None:
            from app.core.exceptions import ConfigurationError

            raise ConfigurationError("Repository required for first initialization")
        _advisory_service = AdvisoryService(repository, traffic_engine)
    return _advisory_service
