"""
Test for road overview data - verifies that all 6 roads have proper data
and vehicle data is correctly associated and accessible.
"""

from datetime import datetime, timedelta, UTC

from app.models.device import Device, DeviceStatus, DeviceType
from app.models.reading import Reading, ReadingType
from app.models.road import Road
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.traffic_engine import TrafficEngine, reset_traffic_engine


class TestRoadOverviewData:
    """Tests to verify all 6 roads have data and vehicle data is properly accessible."""

    def setup_method(self):
        """Set up test repository with in-memory database."""
        reset_traffic_engine()  # Ensure clean global state
        self.repo = SQLiteRepository("sqlite:///:memory:")
        # Create tables but don't seed initial data
        self.repo._create_tables()
        self.repo._load_in_memory_structures()

        # Manually seed all 6 roads with devices and fresh readings
        self._seed_all_roads()

        self.engine = TrafficEngine(self.repo)

    def teardown_method(self):
        """Clean up after tests."""
        self.repo.close()
        reset_traffic_engine()  # Clean up global state

    def _seed_all_roads(self):
        """Seed all 6 roads with devices and fresh readings."""
        from app.core.security import get_security_manager
        security = get_security_manager()

        now = datetime.now(UTC)
        road_specs = [
            ("ROAD_A", "Road A", "Main arterial road", 51.5074, -0.1278),
            ("ROAD_B", "Road B", "Secondary highway", 51.5100, -0.1300),
            ("ROAD_C", "Road C", "Urban connector", 51.5050, -0.1250),
            ("ROAD_D", "Road D", "Industrial area road", 51.5200, -0.1400),
            ("ROAD_E", "Road E", "Residential area road", 51.5150, -0.1350),
            ("ROAD_F", "Road F", "Bridge location", 51.5250, -0.1450),
        ]

        for road_id, name, desc, lat, lon in road_specs:
            # Get or create road
            road = self.repo.get_road(road_id)
            if not road:
                road = Road(road_id=road_id, name=name, description=desc, latitude=lat, longitude=lon)
                self.repo.add_road(road)

            # Create devices for each road
            device_specs = [
                (f"cam_{road_id.lower()}_01", DeviceType.CAMERA, f"Camera 1 - {name}"),
                (f"cam_{road_id.lower()}_02", DeviceType.CAMERA, f"Camera 2 - {name}"),
                (f"speed_{road_id.lower()}_01", DeviceType.SPEED_SENSOR, f"Speed Sensor - {name}"),
                (f"light_{road_id.lower()}_01", DeviceType.TRAFFIC_LIGHT, f"Traffic Light - {name}"),
            ]

            for device_id, device_type, device_name in device_specs:
                device = Device(
                    device_id=device_id,
                    device_type=device_type,
                    road_id=road_id,
                    status=DeviceStatus.ACTIVE,
                    secret_key=security.generate_device_secret(),
                    name=device_name,
                )
                self.repo.register_device(device)
                # Update road with device assignment
                updated_road = self.repo.get_road(road_id)
                if updated_road:
                    updated_road = updated_road.with_device(device_id)
                    self.repo.update_road(updated_road)

            # Add fresh readings for camera and speed sensor
            # Use vehicle counts that total < 80 to avoid CONGESTION_REVIEW
            cam_reading = Reading(
                reading_id=f"r_cam_{road_id.lower()}",
                device_id=f"cam_{road_id.lower()}_01",
                road_id=road_id,
                timestamp=now,
                reading_type=ReadingType.CAMERA,
                vehicle_count=40,
                nonce=f"nonce_cam_{road_id.lower()}_123456789012345678901234",
                signature="sig",
                received_at=now,
            )
            speed_reading = Reading(
                reading_id=f"r_speed_{road_id.lower()}",
                device_id=f"speed_{road_id.lower()}_01",
                road_id=road_id,
                timestamp=now,
                reading_type=ReadingType.SPEED_SENSOR,
                average_speed=40.0,
                speed_vehicle_count=20,
                nonce=f"nonce_speed_{road_id.lower()}_123456789012345678901234",
                signature="sig",
                received_at=now,
            )
            self.repo.save_reading(cam_reading)
            self.repo.save_reading(speed_reading)

    def test_all_six_roads_exist(self):
        """Test that all 6 roads exist in the database."""
        roads = self.repo.list_roads()
        road_ids = {r.road_id for r in roads}
        expected = {"ROAD_A", "ROAD_B", "ROAD_C", "ROAD_D", "ROAD_E", "ROAD_F"}
        assert road_ids == expected, f"Expected {expected}, got {road_ids}"

    def test_all_roads_have_devices_assigned(self):
        """Test that all 6 roads have devices assigned in the road record."""
        for road_id in ["ROAD_A", "ROAD_B", "ROAD_C", "ROAD_D", "ROAD_E", "ROAD_F"]:
            road = self.repo.get_road(road_id)
            assert road is not None, f"Road {road_id} not found"
            assert len(road.devices) > 0, f"Road {road_id} has no devices assigned"
            # Should have 4 devices each (2 cameras, 1 speed sensor, 1 traffic light)
            assert len(road.devices) == 4, f"Road {road_id} should have 4 devices, has {len(road.devices)}"

    def test_all_roads_have_active_devices(self):
        """Test that all 6 roads have active, non-revoked devices."""
        for road_id in ["ROAD_A", "ROAD_B", "ROAD_C", "ROAD_D", "ROAD_E", "ROAD_F"]:
            devices = self.repo.get_devices_by_road(road_id)
            active_devices = [d for d in devices if d.status == DeviceStatus.ACTIVE and not d.is_revoked()]
            assert len(active_devices) >= 2, f"Road {road_id} should have at least 2 active devices (camera + speed sensor)"

    def test_all_roads_have_fresh_readings(self):
        """Test that all 6 roads have fresh readings within the freshness window."""
        for road_id in ["ROAD_A", "ROAD_B", "ROAD_C", "ROAD_D", "ROAD_E", "ROAD_F"]:
            road_data = self.engine.get_road_data(road_id)
            assert road_data.has_data, f"Road {road_id} should have fresh data"
            assert road_data.average_speed is not None, f"Road {road_id} should have speed data"
            assert road_data.total_vehicle_count > 0, f"Road {road_id} should have vehicle count data"
            assert road_data.data_freshness < 300, f"Road {road_id} data should be fresh (< 300s), got {road_data.data_freshness}s"

    def test_all_roads_evaluate_to_normal(self):
        """Test that all 6 roads evaluate to NORMAL with the seeded data."""
        for road_id in ["ROAD_A", "ROAD_B", "ROAD_C", "ROAD_D", "ROAD_E", "ROAD_F"]:
            status = self.engine.evaluate_road(road_id)
            assert status == "NORMAL", f"Road {road_id} should be NORMAL, got {status}"

    def test_road_overview_returns_data_for_all_roads(self):
        """Test that the road overview (traffic_engine.evaluate_all_roads) returns data for all 6 roads."""
        results = self.engine.evaluate_all_roads()
        expected_roads = {"ROAD_A", "ROAD_B", "ROAD_C", "ROAD_D", "ROAD_E", "ROAD_F"}
        assert set(results.keys()) == expected_roads, f"Expected {expected_roads}, got {set(results.keys())}"
        for road_id, status in results.items():
            assert status == "NORMAL", f"Road {road_id} should be NORMAL, got {status}"

    def test_road_data_includes_vehicle_count_and_speed(self):
        """Test that road data includes both vehicle count and average speed."""
        for road_id in ["ROAD_A", "ROAD_B", "ROAD_C", "ROAD_D", "ROAD_E", "ROAD_F"]:
            road_data = self.engine.get_road_data(road_id)
            assert road_data.average_speed == 40.0, f"Road {road_id} average speed should be 40.0, got {road_data.average_speed}"
            assert road_data.total_vehicle_count == 60, f"Road {road_id} vehicle count should be 60 (40+20), got {road_data.total_vehicle_count}"

    def test_no_road_shows_no_data_with_fresh_readings(self):
        """Test that no road shows NO_DATA when fresh readings exist."""
        results = self.engine.evaluate_all_roads()
        no_data_roads = [road_id for road_id, status in results.items() if status == "NO_DATA"]
        assert len(no_data_roads) == 0, f"Roads showing NO_DATA: {no_data_roads}"