"""
Traffic processing engine for SmartRoad.

Implements the Strategy Pattern for evaluating road traffic conditions
from validated sensor readings.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime

from app.core.config import get_settings
from app.models.device import DeviceStatus
from app.models.reading import Reading
from app.repositories.repository import SmartRoadRepository


@dataclass(frozen=True)
class RoadData:
    """
    Aggregated road data for strategy evaluation.

    Attributes:
        road_id: The road identifier.
        latest_readings: Latest reading from each active device on the road.
        average_speed: Average speed from speed sensors (km/h), None if no speed data.
        total_vehicle_count: Sum of vehicle counts from camera and speed sensors.
        data_freshness: Time since the most recent reading (seconds).
        has_data: Whether any recent trusted data exists.
    """

    road_id: str
    latest_readings: dict[str, Reading]  # device_id -> Reading
    average_speed: float | None
    total_vehicle_count: int
    data_freshness: float
    has_data: bool


class TrafficStrategy(ABC):
    """
    Abstract base class for traffic evaluation strategies.

    The Strategy Pattern allows different evaluation algorithms to be
    swapped without changing the traffic engine or other components.
    """

    @abstractmethod
    def evaluate(self, road_data: RoadData) -> str:
        """
        Evaluate road traffic conditions.

        Args:
            road_data: Aggregated data for a single road.

        Returns:
            Status string: "NORMAL", "CONGESTION_REVIEW", or "NO_DATA".
        """


class ThresholdStrategy(TrafficStrategy):
    """
    Threshold-based traffic evaluation strategy.

    Implements the congestion thresholds from the specification:
    - CONGESTION_REVIEW if average sensor-reported speed < 20 km/h
    - CONGESTION_REVIEW if combined latest sensor counts >= 80 vehicles
    - NO_DATA if no recent trusted data exists
    - NORMAL otherwise

    Aggregation Policy (documented as required):
    - Average speed: Arithmetic mean of speed_sensor readings only.
      Camera and traffic_light readings do not report speed and are excluded.
    - Vehicle count: Sum of vehicle_count from camera readings and
      speed_vehicle_count from speed_sensor readings.
      Traffic_light readings do not report vehicle counts and are excluded.
    - Each device contributes at most one reading (the latest).
    - Readings older than the freshness window are excluded.
    - Readings from revoked or inactive devices are excluded.
    """

    def __init__(self, speed_threshold: float = 20.0, count_threshold: int = 80):
        """
        Initialize the threshold strategy.

        Args:
            speed_threshold: Speed below which congestion is triggered (km/h).
            count_threshold: Vehicle count above which congestion is triggered.
        """
        self._speed_threshold = speed_threshold
        self._count_threshold = count_threshold

    def evaluate(self, road_data: RoadData) -> str:
        """
        Evaluate road traffic conditions using threshold rules.

        Args:
            road_data: Aggregated data for a single road.

        Returns:
            Status: "NORMAL", "CONGESTION_REVIEW", or "NO_DATA".
        """
        if not road_data.has_data:
            return "NO_DATA"

        # Check speed threshold (only if speed data exists)
        if (
            road_data.average_speed is not None
            and road_data.average_speed < self._speed_threshold
        ):
            return "CONGESTION_REVIEW"

        # Check vehicle count threshold
        if road_data.total_vehicle_count >= self._count_threshold:
            return "CONGESTION_REVIEW"

        return "NORMAL"


class TrafficEngine:
    """
    Traffic processing engine for evaluating road conditions.

    Uses a TrafficStrategy to evaluate roads based on recent, validated
    sensor readings. The engine handles data retrieval, filtering,
    aggregation, and delegates evaluation to the strategy.
    """

    def __init__(
        self,
        repository: SmartRoadRepository,
        strategy: TrafficStrategy | None = None,
    ):
        """
        Initialize the traffic engine.

        Args:
            repository: Data repository for accessing readings and devices.
            strategy: Traffic evaluation strategy (defaults to ThresholdStrategy).
        """
        self._repository = repository
        self._strategy = strategy or ThresholdStrategy()
        self._settings = get_settings()

    def evaluate_road(self, road_id: str) -> str:
        """
        Evaluate traffic conditions for a single road.

        Args:
            road_id: The road identifier.

        Returns:
            Status: "NORMAL", "CONGESTION_REVIEW", or "NO_DATA".
        """
        road_data = self._aggregate_road_data(road_id)
        return self._strategy.evaluate(road_data)

    def evaluate_all_roads(self) -> dict[str, str]:
        """
        Evaluate traffic conditions for all roads.

        Returns:
            Dictionary mapping road_id to status.
        """
        roads = self._repository.list_roads()
        results = {}
        for road in roads:
            if road.active:
                results[road.road_id] = self.evaluate_road(road.road_id)
        return results

    def get_road_data(self, road_id: str) -> RoadData:
        """
        Get aggregated road data without evaluation.

        Useful for inspection or testing.

        Args:
            road_id: The road identifier.

        Returns:
            RoadData with aggregated information.
        """
        return self._aggregate_road_data(road_id)

    def _aggregate_road_data(self, road_id: str) -> RoadData:
        """
        Aggregate recent trusted readings for a road.

        Retrieves the latest reading from each active, non-revoked device
        on the road, filters by freshness, and computes aggregate metrics.

        Args:
            road_id: The road identifier.

        Returns:
            RoadData with aggregated metrics.
        """
        # Get all devices assigned to this road
        devices = self._repository.get_devices_by_road(road_id)

        # Filter: only active, non-revoked devices
        active_devices = [
            d for d in devices if d.status == DeviceStatus.ACTIVE and not d.is_revoked()
        ]

        if not active_devices:
            return RoadData(
                road_id=road_id,
                latest_readings={},
                average_speed=None,
                total_vehicle_count=0,
                data_freshness=float("inf"),
                has_data=False,
            )

        # Get latest reading per device
        latest_readings = self._repository.get_latest_reading_per_device(road_id)

        # Filter by device status and freshness
        freshness_window = self._settings.reading_freshness_window
        now = datetime.now(UTC)
        valid_readings = {}

        for device in active_devices:
            reading = latest_readings.get(device.device_id)
            if reading is None:
                continue

            # Check freshness - handle both naive and aware datetimes
            reading_ts = reading.timestamp
            if reading_ts.tzinfo is None:
                # Assume UTC for naive datetimes
                reading_ts = reading_ts.replace(tzinfo=UTC)
            age = (now - reading_ts).total_seconds()
            if age > freshness_window:
                continue

            valid_readings[device.device_id] = reading

        if not valid_readings:
            return RoadData(
                road_id=road_id,
                latest_readings={},
                average_speed=None,
                total_vehicle_count=0,
                data_freshness=float("inf"),
                has_data=False,
            )

        # Aggregate metrics
        # Average speed: arithmetic mean of speed_sensor readings only
        speed_readings = [
            r
            for r in valid_readings.values()
            if r.is_speed_reading() and r.get_average_speed() is not None
        ]
        average_speed = None
        if speed_readings:
            average_speed = sum(r.get_average_speed() for r in speed_readings) / len(
                speed_readings
            )

        # Vehicle count: sum of camera vehicle_count + speed_sensor speed_vehicle_count
        total_vehicle_count = sum(
            r.get_vehicle_count() for r in valid_readings.values()
        )

        # Determine if we have meaningful data (readings that contribute to metrics)
        # A reading has meaningful data if it is a speed sensor or camera reading
        # with actual data, or if it has vehicle_count > 0 or average_speed is not None
        has_meaningful_data = any(
            r.is_speed_reading() or r.is_camera_reading()
            for r in valid_readings.values()
        ) or any(
            r.get_vehicle_count() is not None and r.get_vehicle_count() > 0
            or r.get_average_speed() is not None
            for r in valid_readings.values()
        )

        # Data freshness: age of most recent reading (only if meaningful data exists)
        if has_meaningful_data:
            most_recent = max(r.timestamp for r in valid_readings.values())
            # Handle naive datetimes
            if most_recent.tzinfo is None:
                most_recent = most_recent.replace(tzinfo=UTC)
            data_freshness = (now - most_recent).total_seconds()
        else:
            data_freshness = float("inf")

        return RoadData(
            road_id=road_id,
            latest_readings=valid_readings,
            average_speed=average_speed,
            total_vehicle_count=total_vehicle_count,
            data_freshness=data_freshness,
            has_data=has_meaningful_data,
        )


# Global traffic engine instance
_traffic_engine: TrafficEngine | None = None


def reset_traffic_engine() -> None:
    """Reset the global traffic engine instance. Useful for testing or reinitialization."""
    global _traffic_engine
    _traffic_engine = None


def get_traffic_engine(
    repository: SmartRoadRepository = None,
    strategy: TrafficStrategy = None,
) -> TrafficEngine:
    """
    Get or create the global traffic engine instance.

    Args:
        repository: Required for first initialization.
        strategy: Optional strategy to use.

    Returns:
        TrafficEngine instance.

    Raises:
        ConfigurationError: If repository not provided on first call.
    """
    global _traffic_engine
    if _traffic_engine is None:
        if repository is None:
            from app.core.exceptions import ConfigurationError

            raise ConfigurationError("Repository required for first initialization")
        _traffic_engine = TrafficEngine(repository, strategy)
    return _traffic_engine
