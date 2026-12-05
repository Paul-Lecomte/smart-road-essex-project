"""
Services package for SmartRoad.

Contains business logic services: authentication, authorization, device management,
traffic engine, advisory, audit, and retention services.
"""

from app.services.authentication import AuthenticationService, get_authentication_service
from app.services.authorization import AuthorizationService, get_authorization_service
from app.services.device_service import DeviceService, get_device_service
from app.services.security_pipeline import (
    SecurityPipelineService,
    get_security_pipeline,
    PipelineResult,
    CameraReadingPayload,
    SpeedSensorReadingPayload,
    TrafficLightReadingPayload,
    ReadingPayload,
)
from app.services.traffic_engine import (
    TrafficEngine,
    get_traffic_engine,
    TrafficStrategy,
    ThresholdStrategy,
    RoadData,
)
from app.services.advisory_service import (
    AdvisoryService,
    get_advisory_service,
)
from app.services.audit_service import (
    AuditService,
    get_audit_service,
)
from app.services.retention_service import (
    RetentionService,
    get_retention_service,
)

__all__ = [
    "AuthenticationService",
    "get_authentication_service",
    "AuthorizationService",
    "get_authorization_service",
    "DeviceService",
    "get_device_service",
    "SecurityPipelineService",
    "get_security_pipeline",
    "PipelineResult",
    "CameraReadingPayload",
    "SpeedSensorReadingPayload",
    "TrafficLightReadingPayload",
    "ReadingPayload",
    "TrafficEngine",
    "get_traffic_engine",
    "TrafficStrategy",
    "ThresholdStrategy",
    "RoadData",
    "AdvisoryService",
    "get_advisory_service",
    "AuditService",
    "get_audit_service",
    "RetentionService",
    "get_retention_service",
]