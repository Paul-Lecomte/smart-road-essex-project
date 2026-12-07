"""
Unit tests for SmartRoad models.
"""

from datetime import datetime

import pytest

from app.models.advisory import Advisory, AdvisoryStatus
from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.models.device import Device, DeviceStatus, DeviceType
from app.models.reading import Reading, ReadingType
from app.models.road import Road
from app.models.user import User, UserRole, UserStatus


class TestUser:
    """Tests for User model."""

    def test_create_user(self):
        user = User(
            user_id="user_001",
            username="admin",
            password_hash="hashed_password",
            role=UserRole.ADMIN,
        )
        assert user.user_id == "user_001"
        assert user.username == "admin"
        assert user.role == UserRole.ADMIN
        assert user.status == UserStatus.ACTIVE

    def test_user_requires_fields(self):
        with pytest.raises(ValueError):
            User(
                user_id="", username="admin", password_hash="hash", role=UserRole.ADMIN
            )

        with pytest.raises(ValueError):
            User(
                user_id="user_001",
                username="",
                password_hash="hash",
                role=UserRole.ADMIN,
            )

    def test_user_can_access_road_admin(self):
        user = User(
            user_id="user_001",
            username="admin",
            password_hash="hash",
            role=UserRole.ADMIN,
        )
        assert user.can_access_road("ROAD_A") is True
        assert user.can_access_road("ROAD_B") is True

    def test_user_can_access_road_operator(self):
        user = User(
            user_id="user_002",
            username="operator",
            password_hash="hash",
            role=UserRole.OPERATOR,
            assigned_roads=frozenset(["ROAD_A"]),
        )
        assert user.can_access_road("ROAD_A") is True
        assert user.can_access_road("ROAD_B") is False

    def test_user_can_access_road_auditor(self):
        user = User(
            user_id="user_003",
            username="auditor",
            password_hash="hash",
            role=UserRole.AUDITOR,
        )
        assert user.can_access_road("ROAD_A") is False

    def test_user_has_permission(self):
        admin = User(user_id="u1", username="a", password_hash="h", role=UserRole.ADMIN)
        operator = User(
            user_id="u2", username="o", password_hash="h", role=UserRole.OPERATOR
        )
        auditor = User(
            user_id="u3", username="au", password_hash="h", role=UserRole.AUDITOR
        )

        assert admin.has_permission("manage_users") is True
        assert operator.has_permission("view_roads") is True
        assert auditor.has_permission("view_events") is True
        assert auditor.has_permission("manage_users") is False

    def test_user_immutability(self):
        user = User(
            user_id="u1", username="test", password_hash="h", role=UserRole.ADMIN
        )
        new_user = user.with_status(UserStatus.INACTIVE)
        assert user.status == UserStatus.ACTIVE
        assert new_user.status == UserStatus.INACTIVE


class TestDevice:
    """Tests for Device model."""

    def test_create_device(self):
        device = Device(
            device_id="cam_001",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            secret_key="secret123",
        )
        assert device.device_id == "cam_001"
        assert device.device_type == DeviceType.CAMERA
        assert device.road_id == "ROAD_A"
        assert device.status == DeviceStatus.ACTIVE

    def test_device_can_submit_readings(self):
        active_device = Device(
            device_id="dev_001",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            secret_key="secret",
        )
        inactive_device = Device(
            device_id="dev_002",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            status=DeviceStatus.INACTIVE,
            secret_key="secret",
        )
        revoked_device = Device(
            device_id="dev_003",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            status=DeviceStatus.REVOKED,
            secret_key="secret",
        )
        no_secret_device = Device(
            device_id="dev_004",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            secret_key="",
        )

        assert active_device.can_submit_readings() is True
        assert inactive_device.can_submit_readings() is False
        assert revoked_device.can_submit_readings() is False
        assert no_secret_device.can_submit_readings() is False

    def test_device_immutability(self):
        device = Device(device_id="d1", device_type=DeviceType.CAMERA, road_id="ROAD_A")
        new_device = device.with_status(DeviceStatus.REVOKED)
        assert device.status == DeviceStatus.ACTIVE
        assert new_device.status == DeviceStatus.REVOKED


class TestRoad:
    """Tests for Road model."""

    def test_create_road(self):
        road = Road(road_id="ROAD_A", name="Road A", latitude=51.5, longitude=-0.1)
        assert road.road_id == "ROAD_A"
        assert road.name == "Road A"
        assert road.latitude == 51.5

    def test_road_device_management(self):
        road = Road(road_id="ROAD_A", name="Road A")
        road_with_device = road.with_device("cam_001")
        assert road.get_device_count() == 0
        assert road_with_device.get_device_count() == 1
        assert road_with_device.has_device("cam_001") is True

        road_without = road_with_device.without_device("cam_001")
        assert road_without.get_device_count() == 0


class TestReading:
    """Tests for Reading model."""

    def test_create_camera_reading(self):
        reading = Reading(
            reading_id="r_001",
            device_id="cam_001",
            road_id="ROAD_A",
            timestamp=datetime.utcnow(),
            reading_type=ReadingType.CAMERA,
            vehicle_count=42,
            nonce="nonce123",
            signature="sig123",
        )
        assert reading.reading_type == ReadingType.CAMERA
        assert reading.get_vehicle_count() == 42
        assert reading.is_camera_reading() is True

    def test_create_speed_sensor_reading(self):
        reading = Reading(
            reading_id="r_002",
            device_id="speed_001",
            road_id="ROAD_A",
            timestamp=datetime.utcnow(),
            reading_type=ReadingType.SPEED_SENSOR,
            average_speed=35.5,
            speed_vehicle_count=30,
            nonce="nonce123",
            signature="sig123",
        )
        assert reading.reading_type == ReadingType.SPEED_SENSOR
        assert reading.get_average_speed() == 35.5
        assert reading.get_vehicle_count() == 30
        assert reading.is_speed_reading() is True

    def test_reading_validation_camera(self):
        with pytest.raises(ValueError):
            Reading(
                reading_id="r_001",
                device_id="d1",
                road_id="ROAD_A",
                timestamp=datetime.utcnow(),
                reading_type=ReadingType.CAMERA,
                nonce="nonce",
                signature="sig",
            )

    def test_reading_validation_speed(self):
        with pytest.raises(ValueError):
            Reading(
                reading_id="r_001",
                device_id="d1",
                road_id="ROAD_A",
                timestamp=datetime.utcnow(),
                reading_type=ReadingType.SPEED_SENSOR,
                nonce="nonce",
                signature="sig",
            )

    def test_reading_bounds_validation(self):
        with pytest.raises(ValueError):
            Reading(
                reading_id="r_001",
                device_id="d1",
                road_id="ROAD_A",
                timestamp=datetime.utcnow(),
                reading_type=ReadingType.SPEED_SENSOR,
                average_speed=-10,
                nonce="nonce",
                signature="sig",
            )

        with pytest.raises(ValueError):
            Reading(
                reading_id="r_001",
                device_id="d1",
                road_id="ROAD_A",
                timestamp=datetime.utcnow(),
                reading_type=ReadingType.SPEED_SENSOR,
                average_speed=600,
                nonce="nonce",
                signature="sig",
            )


class TestAdvisory:
    """Tests for Advisory model."""

    def test_create_advisory(self):
        advisory = Advisory(
            advisory_id="adv_001",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Traffic normal",
            average_speed=50.0,
            vehicle_count=20,
        )
        assert advisory.status == AdvisoryStatus.NORMAL
        assert advisory.is_valid() is True

    def test_advisory_expiry(self):
        from datetime import timedelta

        past = datetime.utcnow() - timedelta(hours=1)
        future = datetime.utcnow() + timedelta(hours=1)

        expired = Advisory(
            advisory_id="adv_001",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            expires_at=past,
        )
        valid = Advisory(
            advisory_id="adv_002",
            road_id="ROAD_A",
            status=AdvisoryStatus.NORMAL,
            message="Test",
            expires_at=future,
        )

        assert expired.is_expired() is True
        assert valid.is_expired() is False


class TestAuditEvent:
    """Tests for AuditEvent model."""

    def test_create_audit_event(self):
        event = AuditEvent(
            event_id="evt_001",
            event_type=AuditEventType.LOGIN_SUCCESS,
            timestamp=datetime.utcnow(),
            actor_id="user_001",
            actor_type="user",
        )
        assert event.event_type == AuditEventType.LOGIN_SUCCESS
        assert event.actor_type == "user"

    def test_audit_event_factory_methods(self):
        now = datetime.utcnow()
        login = AuditEvent.create_login_success("evt_001", "user_001", now)
        assert login.event_type == AuditEventType.LOGIN_SUCCESS
        assert login.severity == AuditEventSeverity.INFO

        failed = AuditEvent.create_login_failed(
            "evt_002", "user_001", now, "invalid password"
        )
        assert failed.event_type == AuditEventType.LOGIN_FAILED
        assert failed.severity == AuditEventSeverity.WARNING

        replay = AuditEvent.create_replay_attempt(
            "evt_003", "dev_001", "ROAD_A", "nonce123", now
        )
        assert replay.event_type == AuditEventType.REPLAY_ATTEMPT
        assert replay.severity == AuditEventSeverity.CRITICAL


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
