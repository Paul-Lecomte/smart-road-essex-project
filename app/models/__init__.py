"""
Models package for SmartRoad.

Contains all domain models: User, Device, Road, Reading, Advisory, AuditEvent.
"""

from app.models.user import User, UserRole, UserStatus
from app.models.device import Device, DeviceType, DeviceStatus
from app.models.road import Road
from app.models.reading import Reading, ReadingType
from app.models.advisory import Advisory, AdvisoryStatus
from app.models.audit_event import AuditEvent, AuditEventType, AuditEventSeverity

__all__ = [
    # User
    "User",
    "UserRole",
    "UserStatus",
    # Device
    "Device",
    "DeviceType",
    "DeviceStatus",
    # Road
    "Road",
    # Reading
    "Reading",
    "ReadingType",
    # Advisory
    "Advisory",
    "AdvisoryStatus",
    # Audit Event
    "AuditEvent",
    "AuditEventType",
    "AuditEventSeverity",
]