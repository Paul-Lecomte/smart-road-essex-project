"""
Pydantic schemas for SmartRoad API requests and responses.
"""

from datetime import datetime
from typing import Optional, List, Literal
from pydantic import BaseModel, Field, field_validator


# ===== Device Reading Schemas =====

class CameraReadingRequest(BaseModel):
    """Request schema for camera reading submission."""
    reading_id: str = Field(..., min_length=1, max_length=64)
    device_id: str = Field(..., min_length=1, max_length=64)
    road_id: str = Field(..., min_length=1, max_length=32)
    timestamp: str  # ISO 8601 format
    reading_type: Literal["camera"]
    vehicle_count: int = Field(..., ge=0, le=10000)
    nonce: str = Field(..., min_length=32, max_length=64)


class SpeedSensorReadingRequest(BaseModel):
    """Request schema for speed sensor reading submission."""
    reading_id: str = Field(..., min_length=1, max_length=64)
    device_id: str = Field(..., min_length=1, max_length=64)
    road_id: str = Field(..., min_length=1, max_length=32)
    timestamp: str  # ISO 8601 format
    reading_type: Literal["speed_sensor"]
    vehicle_count: int = Field(..., ge=0, le=10000)
    average_speed: float = Field(..., ge=0.0, le=300.0)
    nonce: str = Field(..., min_length=32, max_length=64)


class TrafficLightReadingRequest(BaseModel):
    """Request schema for traffic light reading submission."""
    reading_id: str = Field(..., min_length=1, max_length=64)
    device_id: str = Field(..., min_length=1, max_length=64)
    road_id: str = Field(..., min_length=1, max_length=32)
    timestamp: str  # ISO 8601 format
    reading_type: Literal["traffic_light"]
    signal_phase: str = Field(..., pattern="^(red|green|yellow|flashing)$")
    fault_status: bool
    nonce: str = Field(..., min_length=32, max_length=64)


# Union for any reading request
ReadingRequest = CameraReadingRequest | SpeedSensorReadingRequest | TrafficLightReadingRequest


class ReadingSubmissionResponse(BaseModel):
    """Response for reading submission."""
    success: bool
    reading_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None


# ===== Advisory Schemas =====

class AdvisoryResponse(BaseModel):
    """Response schema for traffic advisory."""
    advisory_id: str
    road_id: str
    status: Literal["normal", "congestion_review", "no_data"]
    message: str
    average_speed: Optional[float] = None
    vehicle_count: Optional[int] = None
    created_at: str
    expires_at: Optional[str] = None
    signature: str
    source_reading_ids: List[str] = []
    is_expired: bool = False


# ===== Reading Response Schemas =====

class ReadingResponse(BaseModel):
    """Response schema for a reading (decrypted)."""
    reading_id: str
    device_id: str
    road_id: str
    timestamp: str
    reading_type: str
    vehicle_count: Optional[int] = None
    average_speed: Optional[float] = None
    speed_vehicle_count: Optional[int] = None
    signal_phase: Optional[str] = None
    fault_status: Optional[bool] = None
    nonce: str
    signature: str
    received_at: str
    processed: bool


class ReadingsListResponse(BaseModel):
    """Response for listing readings."""
    readings: List[ReadingResponse]
    total: int
    limit: int
    offset: int


# ===== Audit Event Schemas =====

class AuditEventResponse(BaseModel):
    """Response schema for audit event."""
    event_id: str
    event_type: str
    timestamp: str
    actor_id: str
    actor_type: str
    severity: str
    description: str
    road_id: Optional[str] = None
    device_id: Optional[str] = None
    metadata: dict = {}


class AuditEventsListResponse(BaseModel):
    """Response for listing audit events."""
    events: List[AuditEventResponse]
    total: int
    limit: int
    offset: int


# ===== Device Management Schemas =====

class DeviceRegistrationRequest(BaseModel):
    """Request schema for device registration."""
    device_id: str = Field(..., min_length=1, max_length=64)
    device_type: Literal["camera", "speed_sensor", "traffic_light"]
    road_id: str = Field(..., min_length=1, max_length=32)
    name: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=512)


class DeviceRegistrationResponse(BaseModel):
    """Response for device registration."""
    device_id: str
    device_type: str
    road_id: str
    status: str
    secret_key: str  # Only returned on creation
    name: str
    description: str
    registered_at: str


class DeviceResponse(BaseModel):
    """Response schema for device (without secret)."""
    device_id: str
    device_type: str
    road_id: str
    status: str
    name: str
    description: str
    registered_at: str
    last_seen: Optional[str] = None
    key_rotated_at: Optional[str] = None


class DeviceListResponse(BaseModel):
    """Response for listing devices."""
    devices: List[DeviceResponse]
    total: int


# ===== User Authentication Schemas =====

class UserLoginRequest(BaseModel):
    """Request schema for user login."""
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1)


class UserLoginResponse(BaseModel):
    """Response for user login."""
    session_token: str
    user_id: str
    username: str
    role: str
    assigned_roads: List[str]
    expires_at: str


class UserResponse(BaseModel):
    """Response schema for user."""
    user_id: str
    username: str
    role: str
    status: str
    assigned_roads: List[str]
    created_at: str
    last_login: Optional[str] = None


# ===== Error Response =====

class ErrorResponse(BaseModel):
    """Standard error response."""
    error_code: str
    error_message: str
    details: Optional[dict] = None


# ===== Health Check =====

class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    service: str
    version: str
    timestamp: str