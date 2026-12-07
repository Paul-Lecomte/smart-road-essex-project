"""
Security pipeline service for SmartRoad.

Implements the 7-stage sensor-to-service security pipeline:
1. Transport security (rate limiting, request size)
2. Device authentication
3. Road authorization
4. Timestamp and nonce checks
5. HMAC-SHA256 verification
6. Payload validation
7. Processing and audit
"""

import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DeviceError,
    FreshnessError,
    PayloadTooLargeError,
    RateLimitError,
    ReplayAttackError,
    SignatureError,
    ValidationError,
)
from app.core.security import get_security_manager
from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.models.device import Device, DeviceType
from app.models.reading import Reading, ReadingType
from app.repositories.repository import SmartRoadRepository


class CameraReadingPayload(BaseModel):
    """Payload schema for camera readings."""

    reading_id: str = Field(..., min_length=1, max_length=64)
    device_id: str = Field(..., min_length=1, max_length=64)
    road_id: str = Field(..., min_length=1, max_length=32)
    timestamp: str  # ISO 8601 format
    reading_type: Literal["camera"]
    vehicle_count: int = Field(..., ge=0, le=10000)
    nonce: str = Field(..., min_length=32, max_length=64)


class SpeedSensorReadingPayload(BaseModel):
    """Payload schema for speed sensor readings."""

    reading_id: str = Field(..., min_length=1, max_length=64)
    device_id: str = Field(..., min_length=1, max_length=64)
    road_id: str = Field(..., min_length=1, max_length=32)
    timestamp: str  # ISO 8601 format
    reading_type: Literal["speed_sensor"]
    vehicle_count: int = Field(..., ge=0, le=10000)
    average_speed: float = Field(..., ge=0.0, le=300.0)  # km/h, max 300
    nonce: str = Field(..., min_length=32, max_length=64)


class TrafficLightReadingPayload(BaseModel):
    """Payload schema for traffic light readings."""

    reading_id: str = Field(..., min_length=1, max_length=64)
    device_id: str = Field(..., min_length=1, max_length=64)
    road_id: str = Field(..., min_length=1, max_length=32)
    timestamp: str  # ISO 8601 format
    reading_type: Literal["traffic_light"]
    signal_phase: str = Field(..., pattern="^(red|green|yellow|flashing)$")
    fault_status: bool
    nonce: str = Field(..., min_length=32, max_length=64)


# Union type for all reading payloads
ReadingPayload = (
    CameraReadingPayload | SpeedSensorReadingPayload | TrafficLightReadingPayload
)


@dataclass
class PipelineResult:
    """Result of the security pipeline processing."""

    success: bool
    reading: Reading | None = None
    error_code: str | None = None
    error_message: str | None = None
    audit_event: AuditEvent | None = None


class SecurityPipelineService:
    """
    Implements the 7-stage security pipeline for sensor communication.

    Each stage must pass for the reading to be accepted.
    Stages are executed in order; any failure stops the pipeline.
    """

    def __init__(self, repository: SmartRoadRepository):
        self._repository = repository
        self._security = get_security_manager()
        self._settings = get_settings()

        # Rate limiting state (in production, use Redis)
        self._request_counts: dict[str, tuple[int, float]] = (
            {}
        )  # device_id -> (count, window_start)
        self._rate_limit_window = 60  # 1 minute
        self._rate_limit_max = 60  # max requests per window

    def process_reading(
        self,
        payload: bytes,
        signature: str,
        timestamp: float,
        nonce: str,
        content_type: str = "application/json",
    ) -> PipelineResult:
        """
        Process a device reading through the complete 7-stage security pipeline.

        Args:
            payload: The raw payload bytes (canonical JSON)
            signature: HMAC-SHA256 signature
            timestamp: Unix timestamp from device
            nonce: Unique nonce from device
            content_type: Content-Type header value

        Returns:
            PipelineResult with success status and reading or error details
        """
        device_id = None
        road_id = None

        try:
            # Stage 1: Transport security (handled by web framework, but validate here)
            self._stage1_transport_security(payload, content_type)

            # Stage 2: Device authentication
            device = self._stage2_device_authentication(payload, device_id)
            device_id = device.device_id

            # Stage 3: Road authorization
            road_id = self._stage3_road_authorization(device, payload)

            # Stage 4: Timestamp and nonce checks
            self._stage4_timestamp_nonce_checks(device_id, timestamp, nonce)

            # Stage 5: HMAC-SHA256 verification
            self._stage5_hmac_verification(device, payload, signature)

            # Stage 6: Payload validation
            reading = self._stage6_payload_validation(
                device, payload, timestamp, nonce, signature
            )

            # Stage 7: Processing and audit
            audit_event = self._stage7_processing_and_audit(device, reading, payload)

            return PipelineResult(
                success=True,
                reading=reading,
                audit_event=audit_event,
            )

        except (
            AuthenticationError,
            AuthorizationError,
            DeviceError,
            SignatureError,
            ReplayAttackError,
            FreshnessError,
            ValidationError,
            RateLimitError,
            PayloadTooLargeError,
        ) as e:
            # Create audit event for the rejection
            audit_event = self._create_rejection_audit_event(
                device_id=device_id or "unknown",
                road_id=road_id,
                error_type=type(e).__name__,
                error_message=str(e),
            )
            return PipelineResult(
                success=False,
                error_code=type(e).__name__,
                error_message=str(e),
                audit_event=audit_event,
            )

    # ==================== STAGE 1: Transport Security ====================

    def _stage1_transport_security(self, payload: bytes, content_type: str) -> None:
        """
        Stage 1: Transport security checks.

        Validates:
        - Request size limits
        - Content type
        - Rate limiting (per device, but we don't have device_id yet)
        """
        # Check payload size
        max_size = self._settings.max_request_size
        if len(payload) > max_size:
            raise PayloadTooLargeError(
                f"Payload size {len(payload)} bytes exceeds maximum {max_size} bytes"
            )

        # Validate content type
        if content_type != "application/json":
            raise ValidationError(
                f"Invalid content type: {content_type}. Expected application/json"
            )

        # Note: Rate limiting by device_id requires device_id from payload
        # which we can't get until after signature verification (chicken-egg)
        # In practice, rate limiting should be done at the web framework level
        # or by IP address before reaching this pipeline

    def check_rate_limit(self, device_id: str) -> bool:
        """
        Check and update rate limit for a device.

        Returns True if within limits, False if rate limited.
        """
        now = time.time()
        count, window_start = self._request_counts.get(device_id, (0, now))

        # Reset window if expired
        if now - window_start > self._rate_limit_window:
            count = 0
            window_start = now

        if count >= self._rate_limit_max:
            return False

        self._request_counts[device_id] = (count + 1, window_start)
        return True

    # ==================== STAGE 2: Device Authentication ====================

    def _stage2_device_authentication(
        self, payload: bytes, device_id: str | None
    ) -> Device:
        """
        Stage 2: Device authentication.

        Verifies:
        - Device exists in registry
        - Device is active (not inactive, maintenance, or revoked)
        - Device has valid credentials
        """
        # Parse device_id from payload for lookup
        # We need to extract it without full validation first
        import json

        try:
            payload_dict = json.loads(payload.decode())
            device_id = payload_dict.get("device_id")
        except (ValueError, KeyError, RuntimeError):
            raise AuthenticationError("Invalid payload format")

        if not device_id:
            raise AuthenticationError("Missing device_id in payload")

        device = self._repository.get_device(device_id)
        if not device:
            raise AuthenticationError("Device not registered")

        if not device.can_submit_readings():
            raise AuthenticationError(
                f"Device not authorized to submit readings (status: {device.status.value})"
            )

        return device

    # ==================== STAGE 3: Road Authorization ====================

    def _stage3_road_authorization(self, device: Device, payload: bytes) -> str:
        """
        Stage 3: Road authorization.

        Verifies:
        - Device's assigned road matches the road in the payload
        - Uses trusted server-side device data, not client-supplied road_id
        """
        import json

        try:
            payload_dict = json.loads(payload.decode())
            payload_road_id = payload_dict.get("road_id")
        except (ValueError, KeyError, RuntimeError):
            raise ValidationError("Invalid payload format for road authorization")

        if not payload_road_id:
            raise ValidationError("Missing road_id in payload")

        # Critical: Use server-side device road_id, not client-supplied
        if device.road_id != payload_road_id:
            raise AuthorizationError(
                f"Device {device.device_id} assigned to road {device.road_id}, "
                f"cannot submit readings for road {payload_road_id}"
            )

        # Verify road exists
        road = self._repository.get_road(payload_road_id)
        if not road:
            raise AuthorizationError(f"Road {payload_road_id} does not exist")

        return payload_road_id

    # ==================== STAGE 4: Timestamp and Nonce Checks ====================

    def _stage4_timestamp_nonce_checks(
        self, device_id: str, timestamp: float, nonce: str
    ) -> None:
        """
        Stage 4: Timestamp freshness and nonce replay protection.

        Validates:
        - Timestamp is within configured freshness window
        - Nonce has not been used before (atomic check-and-store)
        """
        # Check timestamp freshness
        if not self._security.validate_timestamp(timestamp):
            raise FreshnessError(
                f"Timestamp outside freshness window ({self._settings.reading_freshness_window}s)"
            )

        # Atomic nonce check-and-store (in-memory)
        if not self._security.check_and_store_nonce(nonce):
            raise ReplayAttackError("Replay attack detected - nonce already used")

        # Also persist to database for durability across restarts
        self._repository.add_used_nonce(nonce)

    # ==================== STAGE 5: HMAC-SHA256 Verification ====================

    def _stage5_hmac_verification(
        self, device: Device, payload: bytes, signature: str
    ) -> None:
        """
        Stage 5: HMAC-SHA256 signature verification.

        Verifies:
        - Signature matches payload using device's secret key
        - Uses constant-time comparison
        """
        device_secret = device.secret_key.encode()

        if not self._security.verify_hmac(payload, device_secret, signature):
            raise SignatureError("Invalid device signature")

    # ==================== STAGE 6: Payload Validation ====================

    def _stage6_payload_validation(
        self,
        device: Device,
        payload: bytes,
        timestamp: float,
        nonce: str,
        signature: str,
    ) -> Reading:
        """
        Stage 6: Payload schema and content validation.

        Validates:
        - Required fields and data types per device type
        - Sensor-specific schemas
        - Numeric bounds
        - Valid device and road identifiers
        - Content type
        - Unexpected fields (handled by Pydantic)
        """
        import json
        from datetime import datetime

        try:
            payload_dict = json.loads(payload.decode())
        except json.JSONDecodeError as e:
            raise ValidationError(f"Invalid JSON payload: {e}")

        # Validate against device-type-specific schema
        reading_type = payload_dict.get("reading_type")
        if not reading_type:
            raise ValidationError("Missing reading_type in payload")

        # Parse and validate based on device type
        try:
            if device.device_type == DeviceType.CAMERA:
                validated = self._validate_camera_payload(
                    payload_dict, device, timestamp, nonce
                )
            elif device.device_type == DeviceType.SPEED_SENSOR:
                validated = self._validate_speed_sensor_payload(
                    payload_dict, device, timestamp, nonce
                )
            elif device.device_type == DeviceType.TRAFFIC_LIGHT:
                validated = self._validate_traffic_light_payload(
                    payload_dict, device, timestamp, nonce
                )
            else:
                raise ValidationError(f"Unknown device type: {device.device_type}")
        except (ValueError, KeyError, RuntimeError) as e:
            # Catch Pydantic validation errors and convert to our ValidationError
            if (
                "pydantic" in type(e).__module__
                or "ValidationError" in type(e).__name__
            ):
                raise ValidationError(f"Payload validation failed: {e}")
            raise

        # Convert to Reading domain model
        reading = Reading(
            reading_id=validated.reading_id,
            device_id=device.device_id,
            road_id=device.road_id,
            timestamp=datetime.fromisoformat(validated.timestamp),
            reading_type=ReadingType(validated.reading_type),
            vehicle_count=getattr(validated, "vehicle_count", None),
            average_speed=getattr(validated, "average_speed", None),
            signal_phase=getattr(validated, "signal_phase", None),
            fault_status=getattr(validated, "fault_status", None),
            nonce=nonce,
            signature=signature,
        )

        return reading

    def _validate_camera_payload(
        self, payload_dict: dict, device: Device, timestamp: float, nonce: str
    ) -> CameraReadingPayload:
        """Validate camera reading payload."""
        # Verify device_id matches
        if payload_dict.get("device_id") != device.device_id:
            raise ValidationError(
                "Payload device_id does not match authenticated device"
            )

        # Verify road_id matches
        if payload_dict.get("road_id") != device.road_id:
            raise ValidationError(
                "Payload road_id does not match device's assigned road"
            )

        # Verify nonce matches
        if payload_dict.get("nonce") != nonce:
            raise ValidationError("Payload nonce does not match header nonce")

        # Verify timestamp matches (within 1 second tolerance for clock skew)
        payload_ts = payload_dict.get("timestamp")
        if payload_ts:
            try:
                payload_dt = datetime.fromisoformat(payload_ts)
                payload_timestamp = payload_dt.timestamp()
                if abs(payload_timestamp - timestamp) > 1:
                    raise ValidationError(
                        "Payload timestamp does not match header timestamp"
                    )
            except ValueError:
                raise ValidationError("Invalid timestamp format in payload")

        # Validate with Pydantic model
        return CameraReadingPayload(**payload_dict)

    def _validate_speed_sensor_payload(
        self, payload_dict: dict, device: Device, timestamp: float, nonce: str
    ) -> SpeedSensorReadingPayload:
        """Validate speed sensor reading payload."""
        if payload_dict.get("device_id") != device.device_id:
            raise ValidationError(
                "Payload device_id does not match authenticated device"
            )

        if payload_dict.get("road_id") != device.road_id:
            raise ValidationError(
                "Payload road_id does not match device's assigned road"
            )

        if payload_dict.get("nonce") != nonce:
            raise ValidationError("Payload nonce does not match header nonce")

        payload_ts = payload_dict.get("timestamp")
        if payload_ts:
            try:
                payload_dt = datetime.fromisoformat(payload_ts)
                payload_timestamp = payload_dt.timestamp()
                if abs(payload_timestamp - timestamp) > 1:
                    raise ValidationError(
                        "Payload timestamp does not match header timestamp"
                    )
            except ValueError:
                raise ValidationError("Invalid timestamp format in payload")

        return SpeedSensorReadingPayload(**payload_dict)

    def _validate_traffic_light_payload(
        self, payload_dict: dict, device: Device, timestamp: float, nonce: str
    ) -> TrafficLightReadingPayload:
        """Validate traffic light reading payload."""
        if payload_dict.get("device_id") != device.device_id:
            raise ValidationError(
                "Payload device_id does not match authenticated device"
            )

        if payload_dict.get("road_id") != device.road_id:
            raise ValidationError(
                "Payload road_id does not match device's assigned road"
            )

        if payload_dict.get("nonce") != nonce:
            raise ValidationError("Payload nonce does not match header nonce")

        payload_ts = payload_dict.get("timestamp")
        if payload_ts:
            try:
                payload_dt = datetime.fromisoformat(payload_ts)
                payload_timestamp = payload_dt.timestamp()
                if abs(payload_timestamp - timestamp) > 1:
                    raise ValidationError(
                        "Payload timestamp does not match header timestamp"
                    )
            except ValueError:
                raise ValidationError("Invalid timestamp format in payload")

        return TrafficLightReadingPayload(**payload_dict)

    # ==================== STAGE 7: Processing and Audit ====================

    def _stage7_processing_and_audit(
        self, device: Device, reading: Reading, payload: bytes
    ) -> AuditEvent:
        """
        Stage 7: Processing and audit.

        After all checks pass:
        1. Encrypt the accepted reading
        2. Persist to SQLite
        3. Record a separate audit event
        4. Update device last_seen

        Returns:
            The audit event created for the accepted reading.
        """
        # Encrypt reading
        import json

        reading_data = {
            "reading_id": reading.reading_id,
            "device_id": reading.device_id,
            "road_id": reading.road_id,
            "timestamp": reading.timestamp.isoformat(),
            "reading_type": reading.reading_type.value,
            "vehicle_count": reading.vehicle_count,
            "average_speed": reading.average_speed,
            "signal_phase": reading.signal_phase,
            "fault_status": reading.fault_status,
        }
        encrypted = self._security.encrypt_reading(json.dumps(reading_data).encode())

        # Create processed reading with encrypted data
        processed_reading = reading.with_processed(encrypted)

        # Save encrypted reading
        self._repository.save_reading(processed_reading)

        # Update device last_seen
        from datetime import datetime

        updated_device = device.with_last_seen(datetime.now())
        self._repository.update_device(updated_device)

        # Record audit event for accepted reading
        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=AuditEventType.READING_ACCEPTED,
            timestamp=datetime.now(),
            actor_id=device.device_id,
            actor_type="device",
            severity=AuditEventSeverity.INFO,
            description=f"Reading {reading.reading_id} accepted from {device.device_id}",
            road_id=device.road_id,
            device_id=device.device_id,
        ).with_metadata("reading_type", reading.reading_type.value)
        self._repository.add_event(event)

        return event

    def _create_rejection_audit_event(
        self,
        device_id: str,
        road_id: str | None,
        error_type: str,
        error_message: str,
    ) -> AuditEvent:
        """Create an audit event for a rejected reading."""
        # Map error types to audit event types
        type_map = {
            "AuthenticationError": AuditEventType.READING_REJECTED,
            "AuthorizationError": AuditEventType.READING_REJECTED,
            "DeviceError": AuditEventType.READING_REJECTED,
            "SignatureError": AuditEventType.INVALID_SIGNATURE,
            "ReplayAttackError": AuditEventType.REPLAY_ATTEMPT,
            "FreshnessError": AuditEventType.EXPIRED_TIMESTAMP,
            "ValidationError": AuditEventType.READING_REJECTED,
            "RateLimitError": AuditEventType.READING_REJECTED,
            "PayloadTooLargeError": AuditEventType.READING_REJECTED,
        }

        severity_map = {
            "ReplayAttackError": AuditEventSeverity.CRITICAL,
            "SignatureError": AuditEventSeverity.WARNING,
            "AuthenticationError": AuditEventSeverity.WARNING,
            "AuthorizationError": AuditEventSeverity.WARNING,
        }

        event = (
            AuditEvent(
                event_id=f"evt_{secrets.token_hex(8)}",
                event_type=type_map.get(error_type, AuditEventType.READING_REJECTED),
                timestamp=datetime.now(),
                actor_id=device_id,
                actor_type="device",
                severity=severity_map.get(error_type, AuditEventSeverity.WARNING),
                description=f"Reading rejected: {error_message}",
                road_id=road_id,
                device_id=device_id,
            )
            .with_metadata("error_type", error_type)
            .with_metadata("error_message", error_message)
        )

        self._repository.add_event(event)
        return event


# Global security pipeline instance
_pipeline_service: SecurityPipelineService | None = None


def get_security_pipeline(
    repository: SmartRoadRepository = None,
) -> SecurityPipelineService:
    """Get or create the global security pipeline service instance."""
    global _pipeline_service
    if _pipeline_service is None:
        if repository is None:
            from app.core.exceptions import ConfigurationError

            raise ConfigurationError("Repository required for first initialization")
        _pipeline_service = SecurityPipelineService(repository)
    return _pipeline_service
