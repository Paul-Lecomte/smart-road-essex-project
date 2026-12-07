"""
Services package for SmartRoad.

Contains business logic services: authentication, authorization, device management,
traffic engine, advisory, audit, and retention services.
"""

from app.services.advisory_service import (
    AdvisoryService,
    get_advisory_service,
)
from app.services.audit_service import (
    AuditService,
    get_audit_service,
)
from app.services.authentication import (
    AuthenticationService,
    get_authentication_service,
)
from app.services.authorization import AuthorizationService, get_authorization_service
from app.services.device_service import DeviceService, get_device_service
from app.services.retention_service import (
    RetentionService,
    get_retention_service,
)
from app.services.security_pipeline import (
    CameraReadingPayload,
    PipelineResult,
    ReadingPayload,
    SecurityPipelineService,
    SpeedSensorReadingPayload,
    TrafficLightReadingPayload,
    get_security_pipeline,
)
from app.services.traffic_engine import (
    RoadData,
    ThresholdStrategy,
    TrafficEngine,
    TrafficStrategy,
    get_traffic_engine,
)

__all__ = [
    "AdvisoryService",
    "AuditService",
    "AuthenticationService",
    "AuthorizationService",
    "CameraReadingPayload",
    "DeviceService",
    "PipelineResult",
    "ReadingPayload",
    "RetentionService",
    "RoadData",
    "SecurityPipelineService",
    "SpeedSensorReadingPayload",
    "ThresholdStrategy",
    "TrafficEngine",
    "TrafficLightReadingPayload",
    "TrafficStrategy",
    "get_advisory_service",
    "get_audit_service",
    "get_authentication_service",
    "get_authorization_service",
    "get_device_service",
    "get_retention_service",
    "get_security_pipeline",
    "get_traffic_engine",
]
