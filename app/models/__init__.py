"""
Models package for SmartRoad.

Contains all domain models: User, Device, Road, Reading, Advisory, AuditEvent.
"""

from app.models.advisory import Advisory, AdvisoryStatus
from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.models.device import Device, DeviceStatus, DeviceType
from app.models.reading import Reading, ReadingType
from app.models.road import Road
from app.models.user import User, UserRole, UserStatus

__all__ = [
    # Advisory
    "Advisory",
    "AdvisoryStatus",
    # Audit Event
    "AuditEvent",
    "AuditEventSeverity",
    "AuditEventType",
    # Device
    "Device",
    "DeviceStatus",
    "DeviceType",
    # Reading
    "Reading",
    "ReadingType",
    # Road
    "Road",
    # User
    "User",
    "UserRole",
    "UserStatus",
]
