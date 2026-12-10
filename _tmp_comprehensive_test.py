"""Comprehensive validation test for all SmartRoad fixes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd().resolve()))

from app.repositories.sqlite_repository import SQLiteRepository
from app.services.authentication import get_authentication_service
from app.services.authorization import get_authorization_service
from app.services.device_service import get_device_service
from app.services.traffic_engine import get_traffic_engine
from app.services.advisory_service import get_advisory_service
from app.core.security import get_security_manager
from app.services.security_pipeline import get_security_pipeline
from app.models.user import UserRole, UserStatus
from app.models.device import DeviceType
import secrets
import json
from datetime import UTC, datetime

errors = []

def check(name, condition, detail=""):
    if condition:
        print(f"  [PASS] {name}")
    else:
        print(f"  [FAIL] {name} {detail}")
        errors.append(name)

print("=" * 60)
print("TEST 1: Repository initialization with mock data")
print("=" * 60)
repo = SQLiteRepository()
repo.initialize()

roads = repo.list_roads()
check("Roads seeded", len(roads) == 3, f"got {len(roads)}")
road_ids = {r.road_id for r in roads}
check("ROAD_A exists", "ROAD_A" in road_ids)
check("ROAD_B exists", "ROAD_B" in road_ids)
check("ROAD_C exists", "ROAD_C" in road_ids)

users = repo.list_users()
check("Users seeded", len(users) == 3, f"got {len(users)}")
admin = repo.get_user_by_username("admin")
operator = repo.get_user_by_username("operator")
auditor = repo.get_user_by_username("auditor")
check("Admin user exists", admin is not None)
check("Operator user exists", operator is not None)
check("Auditor user exists", auditor is not None)

devices = repo.list_devices()
check("Devices seeded", len(devices) >= 6, f"got {len(devices)}")
cam_ra = repo.get_device("cam_road_a_001")
speed_ra = repo.get_device("speed_road_a_001")
light_ra = repo.get_device("light_road_a_001")
check("cam_road_a_001 exists", cam_ra is not None)
check("speed_road_a_001 exists", speed_ra is not None)
check("light_road_a_001 exists", light_ra is not None)

print()
print("=" * 60)
print("TEST 2: Authentication login flow")
print("=" * 60)
auth_service = get_authentication_service(repo)

try:
    user, token = auth_service.authenticate_user("admin", "admin123")
    check("Admin login succeeds", user is not None and token is not None)
    check("Admin role correct", user.role == UserRole.ADMIN)
except Exception as e:
    check("Admin login succeeds", False, f"error: {e}")

try:
    user, token = auth_service.authenticate_user("operator", "operator123")
    check("Operator login succeeds", user is not None and token is not None)
except Exception as e:
    check("Operator login succeeds", False, f"error: {e}")

validated = auth_service.validate_user_session(token)
check("Session validation works", validated is not None and validated.username == "operator")

invalid = auth_service.validate_user_session("invalid-token")
check("Invalid token returns None", invalid is None)

print()
print("=" * 60)
print("TEST 3: Device service operations")
print("=" * 60)
device_service = get_device_service(repo)

try:
    new_device = device_service.register_device(
        admin_user=admin,
        device_type=DeviceType.CAMERA,
        road_id="ROAD_A",
        name="Test Camera",
    )
    check("Device registration works", new_device is not None)
    check("Device has secret key", len(new_device.secret_key) > 0)
except Exception as e:
    check("Device registration works", False, f"error: {e}")

all_devices = device_service.list_devices()
check("List devices works", len(all_devices) >= 6)

try:
    revoked = device_service.revoke_device(admin_user=admin, device_id=new_device.device_id)
    check("Device revocation works", revoked == True)
except Exception as e:
    check("Device revocation works", False, f"error: {e}")