"""
Unit tests for the Advisory Service (Phase 7).

Tests advisory generation, signing, verification, and expiry.
"""

from datetime import UTC, datetime, timedelta

from app.models.advisory import Advisory, AdvisoryStatus
from app.models.device import Device, DeviceStatus, DeviceType
from app.models.reading import Reading, ReadingType
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.advisory_service import AdvisoryService
from app.services.traffic_engine import ThresholdStrategy, TrafficEngine


class TestAdvisoryService:
    """Tests for the AdvisoryService."""

    def setup_method(self):
        """Set up test repository and services."""
        self.repo = SQLiteRepository("sqlite:///:memory:")
        self.repo.initialize()

        # Use existing ROAD_A from seed data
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
        self.repo.register_device(self.camera)
        self.repo.register_device(self.speed_sensor)

        # Create traffic engine with threshold strategy
        strategy = ThresholdStrategy(speed_threshold=20.0, count_threshold=80)
        self.engine = TrafficEngine(self.repo, strategy)
        self.service = AdvisoryService(self.repo, self.engine)

    def teardown_method(self):
        """Clean up after tests."""
        self.repo.close()

    def test_generate_advisory_no_data(self):
        """Test advisory generation with no readings."""
        advisory = self.service.generate_advisory("ROAD_A")

        assert advisory.road_id == "ROAD_A"
        assert advisory.status == AdvisoryStatus.NO_DATA
        assert advisory.average_speed is None
        assert advisory.vehicle_count is None
        assert advisory.signature != ""
        assert advisory.expires_at is not None
        assert advisory.created_at is not None
        assert "No recent traffic data" in advisory.message

    def test_generate_advisory_normal(self):
        """Test advisory generation with normal traffic."""
        now = datetime.now()

        # Camera: 40 vehicles (below 80)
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

        # Speed sensor: 50 km/h (above 20), 30 vehicles
        speed_reading = Reading(
            reading_id="r_002",
            device_id="SPEED_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.SPEED_SENSOR,
            average_speed=50.0,
            speed_vehicle_count=30,
            nonce="speed_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        self.repo.save_reading(cam_reading)
        self.repo.save_reading(speed_reading)

        advisory = self.service.generate_advisory("ROAD_A")

        assert advisory.status == AdvisoryStatus.NORMAL
        assert advisory.average_speed == 50.0
        assert advisory.vehicle_count == 70  # 40 + 30
        assert advisory.signature != ""
        assert "Traffic flowing normally" in advisory.message
        assert len(advisory.source_reading_ids) == 2

    def test_generate_advisory_congestion_speed(self):
        """Test advisory generation with congestion due to low speed."""
        now = datetime.now()

        # Speed sensor: 15 km/h (below 20)
        speed_reading = Reading(
            reading_id="r_001",
            device_id="SPEED_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.SPEED_SENSOR,
            average_speed=15.0,
            speed_vehicle_count=10,
            nonce="speed_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        self.repo.save_reading(speed_reading)

        advisory = self.service.generate_advisory("ROAD_A")

        assert advisory.status == AdvisoryStatus.CONGESTION_REVIEW
        assert advisory.average_speed == 15.0
        assert "require review" in advisory.message
        assert "15.0 km/h" in advisory.message

    def test_generate_advisory_congestion_count(self):
        """Test advisory generation with congestion due to high vehicle count."""
        now = datetime.now()

        # Camera: 90 vehicles (above 80)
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

        advisory = self.service.generate_advisory("ROAD_A")

        assert advisory.status == AdvisoryStatus.CONGESTION_REVIEW
        assert advisory.vehicle_count == 90
        assert "90 vehicles detected" in advisory.message

    def test_generate_advisory_both_congestion(self):
        """Test advisory when both speed and count trigger congestion."""
        now = datetime.now()

        # Camera: 100 vehicles
        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=100,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        # Speed sensor: 10 km/h
        speed_reading = Reading(
            reading_id="r_002",
            device_id="SPEED_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.SPEED_SENSOR,
            average_speed=10.0,
            speed_vehicle_count=20,
            nonce="speed_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )

        self.repo.save_reading(cam_reading)
        self.repo.save_reading(speed_reading)

        advisory = self.service.generate_advisory("ROAD_A")

        assert advisory.status == AdvisoryStatus.CONGESTION_REVIEW
        assert advisory.average_speed == 10.0
        assert advisory.vehicle_count == 120
        assert "10.0 km/h" in advisory.message
        assert "120 vehicles detected" in advisory.message

    def test_generate_all_advisories(self):
        """Test generating advisories for all roads."""
        now = datetime.now()

        # Add reading for ROAD_A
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

        advisories = self.service.generate_all_advisories()

        assert len(advisories) == 3  # ROAD_A, ROAD_B, ROAD_C
        road_ids = {a.road_id for a in advisories}
        assert road_ids == {"ROAD_A", "ROAD_B", "ROAD_C"}

        # ROAD_A should be CONGESTION_REVIEW
        road_a_adv = next(a for a in advisories if a.road_id == "ROAD_A")
        assert road_a_adv.status == AdvisoryStatus.CONGESTION_REVIEW

        # ROAD_B and ROAD_C should be NO_DATA
        for adv in advisories:
            if adv.road_id != "ROAD_A":
                assert adv.status == AdvisoryStatus.NO_DATA

    def test_verify_advisory_valid(self):
        """Test verifying a valid advisory."""
        now = datetime.now()

        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=50,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(cam_reading)

        advisory = self.service.generate_advisory("ROAD_A")
        assert self.service.verify_advisory(advisory) is True

    def test_verify_advisory_expired(self):
        """Test verifying an expired advisory."""
        # Create advisory with past expiry
        advisory = Advisory(
            advisory_id="adv_test",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            created_at=datetime.now() - timedelta(hours=1),
            expires_at=datetime.now() - timedelta(minutes=30),
            signature="dummy_signature",
        )

        assert self.service.verify_advisory(advisory) is False

    def test_verify_advisory_invalid_signature(self):
        """Test verifying advisory with wrong signature."""
        now = datetime.now()

        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=50,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(cam_reading)

        advisory = self.service.generate_advisory("ROAD_A")

        # Create advisory with tampered signature
        tampered = Advisory(
            advisory_id=advisory.advisory_id,
            road_id=advisory.road_id,
            status=advisory.status,
            message=advisory.message,
            average_speed=advisory.average_speed,
            vehicle_count=advisory.vehicle_count,
            created_at=advisory.created_at,
            expires_at=advisory.expires_at,
            signature="wrong_signature",
            source_reading_ids=advisory.source_reading_ids,
        )

        assert self.service.verify_advisory(tampered) is False

    def test_get_latest_advisory(self):
        """Test retrieving latest advisory for a road."""
        now = datetime.now()

        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=50,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(cam_reading)

        self.service.generate_advisory("ROAD_A")
        advisory2 = self.service.generate_advisory("ROAD_A")

        latest = self.service.get_latest_advisory("ROAD_A")
        assert latest is not None
        assert latest.advisory_id == advisory2.advisory_id

    def test_get_advisory_by_id(self):
        """Test retrieving advisory by ID."""
        now = datetime.now()

        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=50,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(cam_reading)

        advisory = self.service.generate_advisory("ROAD_A")
        retrieved = self.service.get_advisory(advisory.advisory_id)

        assert retrieved is not None
        assert retrieved.advisory_id == advisory.advisory_id

    def test_get_valid_advisories(self):
        """Test getting all non-expired advisories."""
        now = datetime.now()

        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=50,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(cam_reading)

        self.service.generate_advisory("ROAD_A")

        valid = self.service.get_valid_advisories()
        assert len(valid) >= 1
        for adv in valid:
            assert not adv.is_expired()

    def test_generate_advisory_nonexistent_road(self):
        """Test generating advisory for non-existent road."""
        try:
            self.service.generate_advisory("NONEXISTENT")
            assert False, "Should have raised ValueError"
        except ValueError as e:
            assert "does not exist" in str(e)

    def test_advisory_structure_matches_spec(self):
        """Test that advisory structure matches the specification."""
        now = datetime.now()

        cam_reading = Reading(
            reading_id="r_001",
            device_id="CAM_001",
            road_id="ROAD_A",
            timestamp=now,
            reading_type=ReadingType.CAMERA,
            vehicle_count=50,
            nonce="cam_nonce_123456789012345678901234",
            signature="sig",
            received_at=now,
        )
        self.repo.save_reading(cam_reading)

        advisory = self.service.generate_advisory("ROAD_A")

        # Check all required fields from spec
        assert hasattr(advisory, "advisory_id")
        assert hasattr(advisory, "road_id")
        assert hasattr(advisory, "status")
        assert hasattr(advisory, "message")
        assert hasattr(advisory, "average_speed")
        assert hasattr(advisory, "vehicle_count")
        assert hasattr(advisory, "created_at")
        assert hasattr(advisory, "expires_at")
        assert hasattr(advisory, "signature")

        # Check status is one of the allowed values
        assert advisory.status in [
            AdvisoryStatus.NORMAL,
            AdvisoryStatus.CONGESTION_REVIEW,
            AdvisoryStatus.NO_DATA,
        ]

        # Check to_dict includes all fields
        adv_dict = advisory.to_dict()
        assert "advisory_id" in adv_dict
        assert "road_id" in adv_dict
        assert "status" in adv_dict
        assert "message" in adv_dict
        assert "average_speed" in adv_dict
        assert "vehicle_count" in adv_dict
        assert "created_at" in adv_dict
        assert "expires_at" in adv_dict
        assert "signature" in adv_dict
        assert "source_reading_ids" in adv_dict
        assert "is_expired" in adv_dict


class TestAdvisoryModel:
    """Tests for the Advisory model."""

    def test_advisory_creation(self):
        """Test creating an advisory."""
        advisory = Advisory(
            advisory_id="adv_001",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            average_speed=50.0,
            vehicle_count=100,
        )

        assert advisory.advisory_id == "adv_001"
        assert advisory.road_id == "ROAD_A"
        assert advisory.status == AdvisoryStatus.NORMAL

    def test_advisory_validation(self):
        """Test advisory validation."""
        # Missing required fields should raise
        try:
            Advisory(
                advisory_id="",
                road_id="ROAD_A",
                status=AdvisoryStatus.NORMAL,
                message="Test",
            )
            assert False, "Should have raised ValueError"
        except ValueError:
            pass

        try:
            Advisory(
                advisory_id="adv_001",
                road_id="",
                status=AdvisoryStatus.NORMAL,
                message="Test",
            )
            assert False, "Should have raised ValueError"
        except ValueError:
            pass

    def test_advisory_with_signature(self):
        """Test with_signature method."""
        advisory = Advisory(
            advisory_id="adv_001",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
        )

        signed = advisory.with_signature("abc123")
        assert signed.signature == "abc123"
        assert signed.advisory_id == advisory.advisory_id

    def test_advisory_with_expiry(self):
        """Test with_expiry method."""
        advisory = Advisory(
            advisory_id="adv_001",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
        )

        future = datetime.now() + timedelta(hours=1)
        with_expiry = advisory.with_expiry(future)
        assert with_expiry.expires_at == future

    def test_advisory_is_expired(self):
        """Test is_expired method."""
        # Not expired
        future = datetime.now() + timedelta(hours=1)
        advisory = Advisory(
            advisory_id="adv_001",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            expires_at=future,
        )
        assert advisory.is_expired() is False
        assert advisory.is_valid() is True

        # Expired - use UTC to match model's datetime.now(UTC)
        past = datetime.now(UTC) - timedelta(hours=1)
        advisory2 = Advisory(
            advisory_id="adv_002",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            expires_at=past,
        )
        assert advisory2.is_expired() is True
        assert advisory2.is_valid() is False

        # No expiry
        advisory3 = Advisory(
            advisory_id="adv_003",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            expires_at=None,
        )
        assert advisory3.is_expired() is False
        assert advisory3.is_valid() is True

    def test_advisory_to_canonical_dict(self):
        """Test canonical dict for signature verification."""
        now = datetime.now()
        future = now + timedelta(hours=1)

        advisory = Advisory(
            advisory_id="adv_001",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            average_speed=50.0,
            vehicle_count=100,
            created_at=now,
            expires_at=future,
        )

        canonical = advisory.to_canonical_dict()

        assert canonical["advisory_id"] == "adv_001"
        assert canonical["road_id"] == "ROAD_A"
        assert canonical["status"] == "normal"
        assert canonical["message"] == "Test"
        assert canonical["average_speed"] == 50.0
        assert canonical["vehicle_count"] == 100
        assert canonical["created_at"] == now.isoformat()
        assert canonical["expires_at"] == future.isoformat()

        # Should not include signature
        assert "signature" not in canonical
        assert "source_reading_ids" not in canonical
