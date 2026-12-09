"""
Unit tests for SmartRoad security pipeline service.
"""

import json
import time
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import SecurityManager
from app.models.audit_event import AuditEventSeverity, AuditEventType
from app.models.device import Device, DeviceType
from app.models.reading import ReadingType
from app.models.user import UserRole
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.security_pipeline import (
    CameraReadingPayload,
    SecurityPipelineService,
    SpeedSensorReadingPayload,
    TrafficLightReadingPayload,
)


class TestSecurityPipeline:
    """Tests for SecurityPipelineService."""

    def setup_method(self):
        """Set up test repository and services."""
        self.repo = SQLiteRepository("sqlite:///:memory:")
        self.repo.initialize()

        # Create test settings with keys
        self.settings = Settings(
            encryption_key="yEShfxT9U_0CfbBFfIWPar1Iwk1GshSZQAg5m3dK8Ns=",
            advisory_signing_key="7a987b6b4a24839dd7125dd3823f6919543c7321022bce6a6c07269322c3e2ad",
            reading_freshness_window=300,  # 5 minutes
            max_request_size=1024 * 1024,  # 1 MB
        )

        # Create security manager with test settings and set as global
        self.security = SecurityManager()
        self.security._settings = self.settings
        self.security._fernet = None

        # Replace global security manager for tests
        import app.core.security as security_module

        security_module._security_manager = self.security

        # Roads are pre-seeded by repository initialization (ROAD_A, ROAD_B, ROAD_C)
        self.road = self.repo.get_road("ROAD_A")

        # Create test admin user
        from app.services.authentication import AuthenticationService

        self.auth = AuthenticationService(self.repo)
        self.admin_user = self.auth.create_user(
            username="admin",
            password="admin123",
            role=UserRole.ADMIN,
        )

        # Create device service
        from app.services.device_service import DeviceService

        self.device_service = DeviceService(self.repo)

        # Register test devices on ROAD_A (pre-seeded)
        self.camera_device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            name="Test Camera",
        )

        self.speed_device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.SPEED_SENSOR,
            road_id="ROAD_A",
            name="Test Speed Sensor",
        )

        self.light_device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.TRAFFIC_LIGHT,
            road_id="ROAD_A",
            name="Test Traffic Light",
        )

        # Create pipeline service
        self.pipeline = SecurityPipelineService(self.repo)

    def teardown_method(self):
        """Clean up after tests."""
        self.repo.close()

    def _create_camera_payload(
        self, device: Device, nonce: str | None = None, **overrides
    ) -> dict:
        """Create a camera reading payload."""
        payload = {
            "reading_id": "r_001",
            "device_id": device.device_id,
            "road_id": device.road_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "reading_type": "camera",
            "vehicle_count": 42,
            "nonce": nonce or "test_nonce_123456789012345678901234",  # 32+ chars
        }
        payload.update(overrides)
        return payload

    def _create_speed_payload(
        self, device: Device, nonce: str | None = None, **overrides
    ) -> dict:
        """Create a speed sensor reading payload."""
        payload = {
            "reading_id": "r_001",
            "device_id": device.device_id,
            "road_id": device.road_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "reading_type": "speed_sensor",
            "vehicle_count": 42,
            "average_speed": 35.0,
            "nonce": nonce or "test_nonce_123456789012345678901234",  # 32+ chars
        }
        payload.update(overrides)
        return payload

    def _create_light_payload(
        self, device: Device, nonce: str | None = None, **overrides
    ) -> dict:
        """Create a traffic light reading payload."""
        payload = {
            "reading_id": "r_001",
            "device_id": device.device_id,
            "road_id": device.road_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "reading_type": "traffic_light",
            "signal_phase": "green",
            "fault_status": False,
            "nonce": nonce or "test_nonce_123456789012345678901234",  # 32+ chars
        }
        payload.update(overrides)
        return payload

    def _sign_payload(self, payload: dict, secret: str) -> str:
        """Generate HMAC signature for payload."""
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return self.security.generate_hmac(canonical, secret.encode())

    def test_camera_reading_success(self):
        """Test successful camera reading processing."""
        payload_dict = self._create_camera_payload(self.camera_device)
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is True
        assert result.reading is not None
        assert result.reading.device_id == self.camera_device.device_id
        assert result.reading.reading_type == ReadingType.CAMERA
        assert result.reading.vehicle_count == 42

    def test_speed_sensor_reading_success(self):
        """Test successful speed sensor reading processing."""
        payload_dict = self._create_speed_payload(self.speed_device)
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.speed_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is True
        assert result.reading is not None
        assert result.reading.device_id == self.speed_device.device_id
        assert result.reading.reading_type == ReadingType.SPEED_SENSOR
        assert result.reading.vehicle_count == 42
        assert result.reading.average_speed == 35.0

    def test_traffic_light_reading_success(self):
        """Test successful traffic light reading processing."""
        payload_dict = self._create_light_payload(self.light_device)
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.light_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is True
        assert result.reading is not None
        assert result.reading.device_id == self.light_device.device_id
        assert result.reading.reading_type == ReadingType.TRAFFIC_LIGHT
        assert result.reading.signal_phase == "green"
        assert result.reading.fault_status is False

    def test_replay_attack_rejected(self):
        """Test that replayed nonce is rejected."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="replay_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        # First request succeeds
        result1 = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )
        assert result1.success is True

        # Second request with same nonce fails
        result2 = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )
        assert result2.success is False
        assert result2.error_code == "ReplayAttackError"
        assert "replay" in result2.error_message.lower()

    def test_expired_timestamp_rejected(self):
        """Test that expired timestamp is rejected."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="expired_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)

        # Timestamp older than freshness window (300s)
        old_time = time.time() - 400
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=old_time,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "FreshnessError"
        assert "freshness" in result.error_message.lower()

    def test_invalid_signature_rejected(self):
        """Test that invalid signature is rejected."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="invalid_sig_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = "invalid_signature"
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "SignatureError"
        assert "signature" in result.error_message.lower()

    def test_unknown_device_rejected(self):
        """Test that unknown device is rejected."""
        payload_dict = self._create_camera_payload(self.camera_device)
        payload_dict["device_id"] = "unknown_device"
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, "fake_secret")
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "AuthenticationError"
        assert "not registered" in result.error_message.lower()

    def test_revoked_device_rejected(self):
        """Test that revoked device is rejected."""
        # Revoke the device
        self.device_service.revoke_device(self.admin_user, self.camera_device.device_id)

        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="revoked_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "AuthenticationError"
        assert "not authorized" in result.error_message.lower()

    def test_wrong_road_rejected(self):
        """Test that device submitting for wrong road is rejected."""
        # ROAD_B is pre-seeded by repository initialization
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="wrong_road_nonce_123456789012345678901234"
        )
        payload_dict["road_id"] = "ROAD_B"  # Device is assigned to ROAD_A
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "AuthorizationError"
        assert "cannot submit readings for road" in result.error_message.lower()

    def test_negative_vehicle_count_rejected(self):
        """Test that negative vehicle count is rejected."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="neg_count_nonce_123456789012345678901234"
        )
        payload_dict["vehicle_count"] = -1
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "ValidationError"

    def test_excessive_vehicle_count_rejected(self):
        """Test that excessive vehicle count is rejected."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="excess_count_nonce_123456789012345678901234"
        )
        payload_dict["vehicle_count"] = 10001  # Over limit
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "ValidationError"

    def test_implausible_speed_rejected(self):
        """Test that implausible speed is rejected."""
        payload_dict = self._create_speed_payload(
            self.speed_device, nonce="high_speed_nonce_123456789012345678901234"
        )
        payload_dict["average_speed"] = 500.0  # Implausible
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.speed_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "ValidationError"

    def test_negative_speed_rejected(self):
        """Test that negative speed is rejected."""
        payload_dict = self._create_speed_payload(
            self.speed_device, nonce="neg_speed_nonce_123456789012345678901234"
        )
        payload_dict["average_speed"] = -10.0
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.speed_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "ValidationError"

    def test_invalid_signal_phase_rejected(self):
        """Test that invalid signal phase is rejected."""
        payload_dict = self._create_light_payload(
            self.light_device, nonce="bad_phase_nonce_123456789012345678901234"
        )
        payload_dict["signal_phase"] = "purple"  # Invalid
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.light_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "ValidationError"

    def test_mismatched_device_id_rejected(self):
        """Test that mismatched device_id in payload is rejected."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="mismatch_nonce_123456789012345678901234"
        )
        payload_dict["device_id"] = "other_device"
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        # Device lookup fails in stage 2 before payload validation
        assert result.error_code == "AuthenticationError"
        assert "not registered" in result.error_message.lower()

    def test_mismatched_nonce_rejected(self):
        """Test that mismatched nonce in payload is rejected."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="header_nonce_123456789012345678901234"
        )
        # Sign with different nonce
        payload_dict["nonce"] = "payload_nonce_1234567890123456"
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        # Use header nonce
        nonce = "header_nonce_1234567890123456"

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "ValidationError"
        assert "nonce" in result.error_message.lower()

    def test_payload_too_large_rejected(self):
        """Test that oversized payload is rejected."""
        # Create a very large payload
        large_data = "x" * (2 * 1024 * 1024)  # 2 MB
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="large_nonce_123456789012345678901234"
        )
        payload_dict["extra_data"] = large_data
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "PayloadTooLargeError"

    def test_invalid_json_rejected(self):
        """Test that invalid JSON is rejected."""
        payload = b"not valid json"
        signature = "some_signature"
        timestamp = time.time()
        nonce = "invalid_json_nonce_1234567890123456"

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code in ("ValidationError", "AuthenticationError")

    def test_missing_required_fields_rejected(self):
        """Test that missing required fields are rejected."""
        payload_dict = {
            "reading_id": "r_001",
            "device_id": self.camera_device.device_id,
            # Missing road_id, timestamp, reading_type, vehicle_count, nonce
        }
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = "missing_fields_nonce_1234567890123456"

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.error_code == "ValidationError"

    def test_audit_event_created_on_success(self):
        """Test that audit event is created on successful processing."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="audit_success_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is True
        assert result.audit_event is not None
        assert result.audit_event.event_type == AuditEventType.READING_ACCEPTED

    def test_audit_event_created_on_rejection(self):
        """Test that audit event is created on rejection."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="audit_reject_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = "invalid_signature"
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is False
        assert result.audit_event is not None
        assert result.audit_event.event_type == AuditEventType.INVALID_SIGNATURE
        assert result.audit_event.severity == AuditEventSeverity.WARNING

    def test_reading_persisted_and_encrypted(self):
        """Test that reading is persisted and encrypted."""
        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="persist_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is True

        # Verify reading was saved
        readings = self.repo.get_road_readings("ROAD_A")
        assert len(readings) == 1
        saved_reading = readings[0]
        assert saved_reading.reading_id == "r_001"
        assert saved_reading.device_id == self.camera_device.device_id

        # Verify it's encrypted (not plaintext)
        assert saved_reading.encrypted_data is not None
        assert (
            b"vehicle_count" not in saved_reading.encrypted_data
        )  # Should be encrypted

    def test_device_last_seen_updated(self):
        """Test that device last_seen is updated after successful processing."""
        original_last_seen = self.camera_device.last_seen

        payload_dict = self._create_camera_payload(
            self.camera_device, nonce="last_seen_nonce_123456789012345678901234"
        )
        payload = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":")
        ).encode()
        signature = self._sign_payload(payload_dict, self.camera_device.secret_key)
        timestamp = time.time()
        nonce = payload_dict["nonce"]

        result = self.pipeline.process_reading(
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        assert result.success is True

        # Check device was updated
        updated_device = self.repo.get_device(self.camera_device.device_id)
        assert updated_device.last_seen is not None
        if original_last_seen:
            assert updated_device.last_seen > original_last_seen


class TestPayloadSchemas:
    """Tests for reading payload Pydantic schemas."""

    def test_camera_payload_valid(self):
        """Test valid camera payload."""
        payload = CameraReadingPayload(
            reading_id="r_001",
            device_id="cam_001",
            road_id="ROAD_A",
            timestamp="2026-01-01T10:00:00Z",
            reading_type="camera",
            vehicle_count=42,
            nonce="test_nonce_123456789012345678901234",
        )
        assert payload.vehicle_count == 42

    def test_camera_payload_negative_vehicle_count_invalid(self):
        """Test camera payload with negative vehicle count."""
        with pytest.raises(ValidationError):  # Pydantic ValidationError
            CameraReadingPayload(
                reading_id="r_001",
                device_id="cam_001",
                road_id="ROAD_A",
                timestamp="2026-01-01T10:00:00Z",
                reading_type="camera",
                vehicle_count=-1,
                nonce="test_nonce_123456789012345678901234",
            )

    def test_speed_payload_valid(self):
        """Test valid speed sensor payload."""
        payload = SpeedSensorReadingPayload(
            reading_id="r_001",
            device_id="speed_001",
            road_id="ROAD_A",
            timestamp="2026-01-01T10:00:00Z",
            reading_type="speed_sensor",
            vehicle_count=42,
            average_speed=35.0,
            nonce="test_nonce_123456789012345678901234",
        )
        assert payload.average_speed == 35.0

    def test_speed_payload_high_speed_invalid(self):
        """Test speed sensor payload with implausible speed."""
        with pytest.raises(ValidationError):
            SpeedSensorReadingPayload(
                reading_id="r_001",
                device_id="speed_001",
                road_id="ROAD_A",
                timestamp="2026-01-01T10:00:00Z",
                reading_type="speed_sensor",
                vehicle_count=42,
                average_speed=500.0,
                nonce="test_nonce_123456789012345678901234",
            )

    def test_light_payload_valid(self):
        """Test valid traffic light payload."""
        payload = TrafficLightReadingPayload(
            reading_id="r_001",
            device_id="light_001",
            road_id="ROAD_A",
            timestamp="2026-01-01T10:00:00Z",
            reading_type="traffic_light",
            signal_phase="green",
            fault_status=False,
            nonce="test_nonce_123456789012345678901234",
        )
        assert payload.signal_phase == "green"

    def test_light_payload_invalid_phase(self):
        """Test traffic light payload with invalid signal phase."""
        with pytest.raises(ValidationError):
            TrafficLightReadingPayload(
                reading_id="r_001",
                device_id="light_001",
                road_id="ROAD_A",
                timestamp="2026-01-01T10:00:00Z",
                reading_type="traffic_light",
                signal_phase="purple",
                fault_status=False,
                nonce="test_nonce_123456789012345678901234",
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
