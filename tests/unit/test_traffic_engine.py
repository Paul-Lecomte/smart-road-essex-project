"""
Unit tests for the Traffic Engine (Phase 6).

Tests the Strategy Pattern implementation and ThresholdStrategy
for evaluating road traffic conditions.
"""

from datetime import datetime, timedelta, UTC

from app.models.device import Device, DeviceStatus, DeviceType
from app.models.reading import Reading, ReadingType
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.traffic_engine import (
    RoadData,
    ThresholdStrategy,
    TrafficEngine,
    TrafficStrategy,
    reset_traffic_engine,
)


class TestThresholdStrategy:
    """Tests for the ThresholdStrategy implementation."""

    def test_no_data_returns_no_data(self):
        """Test that empty road data returns NO_DATA."""
        strategy = ThresholdStrategy()
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=None,
            total_vehicle_count=0,
            data_freshness=float("inf"),
            has_data=False,
        )
        assert strategy.evaluate(road_data) == "NO_DATA"

    def test_speed_below_threshold_returns_congestion(self):
        """Test that speed below 20 km/h triggers CONGESTION_REVIEW."""
        strategy = ThresholdStrategy(speed_threshold=20.0)
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=15.0,  # Below threshold
            total_vehicle_count=10,
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "CONGESTION_REVIEW"

    def test_speed_at_threshold_returns_normal(self):
        """Test that speed at threshold does not trigger congestion."""
        strategy = ThresholdStrategy(speed_threshold=20.0)
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=20.0,  # At threshold
            total_vehicle_count=10,
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "NORMAL"

    def test_vehicle_count_above_threshold_returns_congestion(self):
        """Test that vehicle count >= 80 triggers CONGESTION_REVIEW."""
        strategy = ThresholdStrategy(count_threshold=80)
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=50.0,
            total_vehicle_count=80,  # At threshold
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "CONGESTION_REVIEW"

    def test_vehicle_count_below_threshold_returns_normal(self):
        """Test that vehicle count below 80 does not trigger congestion."""
        strategy = ThresholdStrategy(count_threshold=80)
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=50.0,
            total_vehicle_count=79,  # Below threshold
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "NORMAL"

    def test_both_below_thresholds_returns_normal(self):
        """Test that both metrics below thresholds returns NORMAL."""
        strategy = ThresholdStrategy()
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=50.0,
            total_vehicle_count=50,
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "NORMAL"

    def test_both_above_thresholds_returns_congestion(self):
        """Test that either metric above threshold triggers congestion."""
        strategy = ThresholdStrategy()
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=15.0,
            total_vehicle_count=100,
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "CONGESTION_REVIEW"

    def test_no_speed_data_only_count_check(self):
        """Test evaluation when no speed sensor data available."""
        strategy = ThresholdStrategy()
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=None,  # No speed data
            total_vehicle_count=90,
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "CONGESTION_REVIEW"

    def test_custom_thresholds(self):
        """Test strategy with custom thresholds."""
        strategy = ThresholdStrategy(speed_threshold=30.0, count_threshold=100)
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=25.0,  # Below custom threshold
            total_vehicle_count=50,
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "CONGESTION_REVIEW"


class TestTrafficEngine:
    """Tests for the TrafficEngine with SQLiteRepository."""

    def setup_method(self):
        """Set up test repository with in-memory database."""
        reset_traffic_engine()  # Ensure clean global state
        self.repo = SQLiteRepository("sqlite:///:memory:")
        self.repo.initialize()

        # Roads are already seeded by initialize() - use existing ROAD_A
        # Create test devices
        self.camera = Device(
            device_id="CAM_001",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            status=DeviceStatus.ACTIVE,
            secret_key="test_secret_cam",
            name="Test Camera",
        )
        self.speed_sensor = Device(
            device_id="SPEED_001",
            device_type=DeviceType.SPEED_SENSOR,
            road_id="ROAD_A",
            status=DeviceStatus.ACTIVE,
            secret_key="test_secret_speed",
            name="Test Speed Sensor",
        )
        self.traffic_light = Device(
            device_id="LIGHT_001",
            device_type=DeviceType.TRAFFIC_LIGHT,
            road_id="ROAD_A",
            status=DeviceStatus.ACTIVE,
            secret_key="test_secret_light",
            name="Test Traffic Light",
        )
        self.repo.register_device(self.camera)
        self.repo.register_device(self.speed_sensor)
        self.repo.register_device(self.traffic_light)

        self.engine = TrafficEngine(self.repo)

    def teardown_method(self):
        """Clean up after tests."""
        self.repo.close()
        reset_traffic_engine()  # Clean up global state

    def test_no_readings_returns_no_data(self):
        """Test road with no readings returns NO_DATA."""
        result = self.engine.evaluate_road("ROAD_A")
        assert result == "NO_DATA"

    def test_camera_only_vehicle_count(self):
        """Test evaluation with only camera readings."""
        now = datetime.now(UTC)
        camera_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=85,
            nonce="camera_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(camera_reading)

        result = self.engine.evaluate_road("ROAD_A")
        # Camera only: 85 vehicles, no speed data -> CONGESTION_REVIEW (count >= 80)
        assert result == "CONGESTION_REVIEW"

    def test_speed_sensor_only_average_speed(self):
        """Test evaluation with only speed sensor readings."""
        now = datetime.now(UTC)
        speed_reading = Reading(
            reading_id="r_002",
            device_id="SPEED_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.SPEED_SENSOR,
            average_speed=15.0,  # Below 20 km/h
            speed_vehicle_count=10,
            nonce="speed_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(speed_reading)

        result = self.engine.evaluate_road("ROAD_A")
        # Speed only: 15 km/h average -> CONGESTION_REVIEW
        assert result == "CONGESTION_REVIEW"

    def test_multiple_devices_aggregation(self):
        """Test aggregation from multiple device types."""
        now = datetime.now(UTC)

        # Camera: 40 vehicles
        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=40,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        # Speed sensor: 20 km/h, 30 vehicles
        speed_reading = Reading(
            reading_id="r_002",
            device_id="SPEED_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.SPEED_SENSOR,
            average_speed=25.0,  # Above threshold
            speed_vehicle_count=30,
            nonce="speed_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        self.repo.save_reading(cam_reading)
        self.repo.save_reading(speed_reading)

        # Total vehicles = 40 + 30 = 70 (< 80)
        # Average speed = 25.0 (>= 20)
        # Result: NORMAL
        result = self.engine.evaluate_road("ROAD_A")
        assert result == "NORMAL"

    def test_latest_reading_per_device(self):
        """Test that only latest reading per device is used."""
        now = datetime.now(UTC)

        # First reading from camera: 10 vehicles
        cam_reading1 = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now - timedelta(minutes=10),
            reading_type=ReadingType.CAMERA,
            vehicle_count=10,
            nonce="cam_nonce_1_123456789012345678901234",
            signature="sig",
            received_at=now - timedelta(minutes=10),
        )

        # Second reading from same camera: 90 vehicles (latest)
        cam_reading2 = Reading(
            reading_id="r_002",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=90,
            nonce="cam_nonce_2_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        self.repo.save_reading(cam_reading1)
        self.repo.save_reading(cam_reading2)

        # Should use latest (90 vehicles) -> CONGESTION_REVIEW
        result = self.engine.evaluate_road("ROAD_A")
        assert result == "CONGESTION_REVIEW"

    def test_expired_readings_excluded(self):
        """Test that readings older than freshness window are excluded."""
        now = datetime.now(UTC)
        freshness_window = 300  # 5 minutes (default)

        # Old reading (expired)
        old_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now - timedelta(seconds=freshness_window + 10),
            reading_type=ReadingType.CAMERA,
            vehicle_count=90,
            nonce="old_nonce_123456789012345678901234",
            signature="sig",
            received_at=now - timedelta(seconds=freshness_window + 10),
        )

        self.repo.save_reading(old_reading)

        # Should be NO_DATA (reading expired)
        result = self.engine.evaluate_road("ROAD_A")
        assert result == "NO_DATA"

    def test_revoked_device_excluded(self):
        """Test that readings from revoked devices are excluded."""
        now = datetime.now(UTC)

        reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=90,
            nonce="revoked_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(reading)

        # Revoke the device
        self.repo.revoke_device("CAM_001")

        # Should be NO_DATA (device revoked)
        result = self.engine.evaluate_road("ROAD_A")
        assert result == "NO_DATA"

    def test_inactive_device_excluded(self):
        """Test that readings from inactive devices are excluded."""
        now = datetime.now(UTC)

        reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=90,
            nonce="inactive_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(reading)

        # Set device to INACTIVE
        inactive_device = self.camera.with_status(DeviceStatus.INACTIVE)
        self.repo.update_device(inactive_device)

        # Should be NO_DATA (device inactive)
        result = self.engine.evaluate_road("ROAD_A")
        assert result == "NO_DATA"

    def test_traffic_light_no_contribution(self):
        """Test that traffic light readings don't contribute to counts/speed."""
        now = datetime.now(UTC)

        # Traffic light only (no vehicle count, no speed)
        light_reading = Reading(
            reading_id="r_001",
            device_id="LIGHT_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.TRAFFIC_LIGHT,
            signal_phase="green",
            fault_status=False,
            nonce="light_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(light_reading)

        # Should be NO_DATA (traffic light doesn't provide count or speed)
        result = self.engine.evaluate_road("ROAD_A")
        assert result == "NO_DATA"

    def test_multiple_roads_evaluation(self):
        """Test evaluating all roads."""
        # ROAD_B already exists from seed data - just add a device and reading for ROAD_A
        now = datetime.now(UTC)
        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=90,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(cam_reading)

        results = self.engine.evaluate_all_roads()
        assert "ROAD_A" in results
        assert "ROAD_B" in results
        assert "ROAD_C" in results
        assert results["ROAD_A"] == "CONGESTION_REVIEW"
        assert results["ROAD_B"] == "NO_DATA"
        assert results["ROAD_C"] == "NO_DATA"

    def test_get_road_data_returns_correct_aggregates(self):
        """Test that get_road_data returns correct aggregated metrics."""
        now = datetime.now(UTC)

        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=40,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        speed_reading = Reading(
            reading_id="r_002",
            device_id="SPEED_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.SPEED_SENSOR,
            average_speed=25.0,
            speed_vehicle_count=30,
            nonce="speed_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        self.repo.save_reading(cam_reading)
        self.repo.save_reading(speed_reading)

        road_data = self.engine.get_road_data("ROAD_A")

        assert road_data.has_data is True
        assert road_data.total_vehicle_count == 70  # 40 + 30
        assert road_data.average_speed == 25.0  # Only from speed sensor
        assert len(road_data.latest_readings) == 2  # Camera + speed sensor


class TestTrafficStrategyProtocol:
    """Test that TrafficStrategy is a proper protocol/ABC."""

    def test_cannot_instantiate_abstract_strategy(self):
        """Test that TrafficStrategy cannot be instantiated directly."""
        try:
            TrafficStrategy()
            assert False, "Should have raised TypeError"
        except TypeError:
            pass  # Expected

    def test_custom_strategy_implementation(self):
        """Test implementing a custom strategy."""

        class CustomStrategy(TrafficStrategy):
            def evaluate(self, road_data: RoadData) -> str:
                if not road_data.has_data:
                    return "NO_DATA"
                return "CUSTOM_STATUS"

        strategy = CustomStrategy()
        road_data = RoadData(
            road_id="ROAD_A",
            latest_readings={},
            average_speed=50.0,
            total_vehicle_count=10,
            data_freshness=60.0,
            has_data=True,
        )
        assert strategy.evaluate(road_data) == "CUSTOM_STATUS"
