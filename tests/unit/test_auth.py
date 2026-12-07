"""
Unit tests for SmartRoad authentication and authorization services.
"""

import time
from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    FreshnessError,
    ReplayAttackError,
    SignatureError,
)
from app.core.security import SecurityManager
from app.models.device import Device, DeviceStatus, DeviceType
from app.models.user import User, UserRole, UserStatus
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.authentication import AuthenticationService
from app.services.authorization import AuthorizationService
from app.services.device_service import DeviceService


class TestAuthenticationService:
    """Tests for AuthenticationService."""

    def setup_method(self):
        """Set up test repository and services."""
        # Use in-memory database for tests
        self.repo = SQLiteRepository("sqlite:///:memory:")
        self.repo.initialize()

        # Create test settings with keys
        self.settings = Settings(
            encryption_key="yEShfxT9U_0CfbBFfIWPar1Iwk1GshSZQAg5m3dK8Ns=",
            advisory_signing_key="7a987b6b4a24839dd7125dd3823f6919543c7321022bce6a6c07269322c3e2ad",
        )

        # Create security manager with test settings and set as global
        self.security = SecurityManager()
        self.security._settings = self.settings
        self.security._fernet = None

        # Replace global security manager for tests
        import app.core.security as security_module

        security_module._security_manager = self.security

        # Create services
        self.auth = AuthenticationService(self.repo)
        self.authz = AuthorizationService(self.repo)
        self.device_service = DeviceService(self.repo)

        # Create test admin user
        self.admin_user = self.auth.create_user(
            username="admin",
            password="admin123",
            role=UserRole.ADMIN,
        )

        # Create test operator user
        self.operator_user = self.auth.create_user(
            username="operator",
            password="operator123",
            role=UserRole.OPERATOR,
            assigned_roads=["ROAD_A"],
        )

        # Create test auditor user
        self.auditor_user = self.auth.create_user(
            username="auditor",
            password="auditor123",
            role=UserRole.AUDITOR,
        )

        # Register a test device
        self.test_device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            name="Test Camera",
        )

    def teardown_method(self):
        """Clean up after tests."""
        self.repo.close()

    def test_user_login_success(self):
        """Test successful user login."""
        user, session_id = self.auth.authenticate_user("admin", "admin123")
        assert user.username == "admin"
        assert user.role == UserRole.ADMIN
        assert session_id is not None
        assert len(session_id) > 0

    def test_user_login_failure_wrong_password(self):
        """Test login failure with wrong password."""
        with pytest.raises(AuthenticationError, match="Invalid credentials"):
            self.auth.authenticate_user("admin", "wrong_password")

    def test_user_login_failure_nonexistent_user(self):
        """Test login failure with nonexistent user."""
        with pytest.raises(AuthenticationError, match="Invalid credentials"):
            self.auth.authenticate_user("nonexistent", "password")

    def test_user_login_generic_error(self):
        """Test that error message doesn't reveal user existence."""
        # Both should give same generic error
        try:
            self.auth.authenticate_user("nonexistent", "password")
        except AuthenticationError as e:
            error_nonexistent = str(e)

        try:
            self.auth.authenticate_user("admin", "wrong_password")
        except AuthenticationError as e:
            error_wrong_pass = str(e)

        assert error_nonexistent == error_wrong_pass

    def test_user_login_inactive_account(self):
        """Test login failure for inactive account."""
        # Create inactive user
        inactive_user = self.auth.create_user(
            username="inactive",
            password="password123",
            role=UserRole.OPERATOR,
        )
        # Manually set to inactive
        updated = inactive_user.with_status(UserStatus.INACTIVE)
        self.repo.update_user(updated)

        with pytest.raises(AuthenticationError, match="not active"):
            self.auth.authenticate_user("inactive", "password123")

    def test_user_logout(self):
        """Test user logout."""
        _user, session_id = self.auth.authenticate_user("admin", "admin123")
        assert self.auth.validate_user_session(session_id) is not None

        result = self.auth.logout_user(session_id)
        assert result is True
        assert self.auth.validate_user_session(session_id) is None

    def test_validate_session(self):
        """Test session validation."""
        user, session_id = self.auth.authenticate_user("admin", "admin123")
        validated = self.auth.validate_user_session(session_id)
        assert validated is not None
        assert validated.user_id == user.user_id

    def test_validate_expired_session(self):
        """Test expired session validation."""
        _user, session_id = self.auth.authenticate_user("admin", "admin123")
        # Manually expire the session
        self.auth._user_sessions[session_id]["expires_at"] = 0
        validated = self.auth.validate_user_session(session_id)
        assert validated is None

    def test_change_password(self):
        """Test password change."""
        result = self.auth.change_password(
            self.admin_user.user_id, "admin123", "newpassword123"
        )
        assert result is True

        # Verify new password works
        user, _session_id = self.auth.authenticate_user("admin", "newpassword123")
        assert user.username == "admin"

    def test_change_password_wrong_old(self):
        """Test password change with wrong old password."""
        with pytest.raises(AuthenticationError, match="Current password is incorrect"):
            self.auth.change_password(self.admin_user.user_id, "wrong", "newpassword")

    def test_device_authentication_success(self):
        """Test successful device authentication."""
        # Create a valid reading payload
        import json

        payload_data = {
            "reading_id": "r_001",
            "device_id": self.test_device.device_id,
            "road_id": "ROAD_A",
            "timestamp": datetime.now(UTC).isoformat(),
            "reading_type": "camera",
            "vehicle_count": 42,
            "nonce": "test_nonce_123",
        }
        payload = json.dumps(
            payload_data, sort_keys=True, separators=(",", ":")
        ).encode()

        # Generate signature
        signature = self.security.generate_hmac(
            payload, self.test_device.secret_key.encode()
        )
        timestamp = time.time()
        nonce = "test_nonce_123"

        # Authenticate
        device = self.auth.authenticate_device(
            device_id=self.test_device.device_id,
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )
        assert device.device_id == self.test_device.device_id

    def test_device_authentication_invalid_signature(self):
        """Test device authentication with invalid signature."""
        import json

        payload_data = {
            "reading_id": "r_001",
            "device_id": self.test_device.device_id,
            "road_id": "ROAD_A",
            "timestamp": datetime.now(UTC).isoformat(),
            "reading_type": "camera",
            "vehicle_count": 42,
            "nonce": "test_nonce_456",
        }
        payload = json.dumps(
            payload_data, sort_keys=True, separators=(",", ":")
        ).encode()

        # Wrong signature
        signature = "invalid_signature"
        timestamp = time.time()
        nonce = "test_nonce_456"

        with pytest.raises(SignatureError):
            self.auth.authenticate_device(
                device_id=self.test_device.device_id,
                payload=payload,
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
            )

    def test_device_authentication_replay_attack(self):
        """Test device authentication rejects replayed nonce."""
        import json

        payload_data = {
            "reading_id": "r_001",
            "device_id": self.test_device.device_id,
            "road_id": "ROAD_A",
            "timestamp": datetime.now(UTC).isoformat(),
            "reading_type": "camera",
            "vehicle_count": 42,
            "nonce": "replay_nonce_789",
        }
        payload = json.dumps(
            payload_data, sort_keys=True, separators=(",", ":")
        ).encode()

        signature = self.security.generate_hmac(
            payload, self.test_device.secret_key.encode()
        )
        timestamp = time.time()
        nonce = "replay_nonce_789"

        # First request succeeds
        self.auth.authenticate_device(
            device_id=self.test_device.device_id,
            payload=payload,
            signature=signature,
            timestamp=timestamp,
            nonce=nonce,
        )

        # Second request with same nonce fails
        with pytest.raises(ReplayAttackError):
            self.auth.authenticate_device(
                device_id=self.test_device.device_id,
                payload=payload,
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
            )

    def test_device_authentication_expired_timestamp(self):
        """Test device authentication rejects expired timestamp."""
        import json

        payload_data = {
            "reading_id": "r_001",
            "device_id": self.test_device.device_id,
            "road_id": "ROAD_A",
            "timestamp": (
                datetime.now(UTC) - timedelta(seconds=400)
            ).isoformat(),  # Older than 300s window
            "reading_type": "camera",
            "vehicle_count": 42,
            "nonce": "expired_nonce_123",
        }
        payload = json.dumps(
            payload_data, sort_keys=True, separators=(",", ":")
        ).encode()

        signature = self.security.generate_hmac(
            payload, self.test_device.secret_key.encode()
        )
        timestamp = (datetime.now(UTC) - timedelta(seconds=400)).timestamp()
        nonce = "expired_nonce_123"

        with pytest.raises(FreshnessError):
            self.auth.authenticate_device(
                device_id=self.test_device.device_id,
                payload=payload,
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
            )

    def test_device_authentication_unknown_device(self):
        """Test device authentication rejects unknown device."""
        import json

        payload_data = {
            "reading_id": "r_001",
            "device_id": "unknown_device",
            "road_id": "ROAD_A",
            "timestamp": datetime.now(UTC).isoformat(),
            "reading_type": "camera",
            "vehicle_count": 42,
            "nonce": "unknown_nonce_123",
        }
        payload = json.dumps(
            payload_data, sort_keys=True, separators=(",", ":")
        ).encode()

        signature = self.security.generate_hmac(payload, b"fake_secret")
        timestamp = time.time()
        nonce = "unknown_nonce_123"

        with pytest.raises(AuthenticationError, match="Device not registered"):
            self.auth.authenticate_device(
                device_id="unknown_device",
                payload=payload,
                signature=signature,
                timestamp=timestamp,
                nonce=nonce,
            )


class TestAuthorizationService:
    """Tests for AuthorizationService."""

    def setup_method(self):
        """Set up test repository and services."""
        self.repo = SQLiteRepository("sqlite:///:memory:")
        self.repo.initialize()
        self.authz = AuthorizationService(self.repo)

        # Create test users
        self.admin = User(
            user_id="admin_001",
            username="admin",
            password_hash="hash",
            role=UserRole.ADMIN,
        )
        self.operator = User(
            user_id="op_001",
            username="operator",
            password_hash="hash",
            role=UserRole.OPERATOR,
            assigned_roads=frozenset(["ROAD_A"]),
        )
        self.auditor = User(
            user_id="aud_001",
            username="auditor",
            password_hash="hash",
            role=UserRole.AUDITOR,
        )
        self.inactive = User(
            user_id="inact_001",
            username="inactive",
            password_hash="hash",
            role=UserRole.OPERATOR,
            assigned_roads=frozenset(["ROAD_A"]),
            status=UserStatus.INACTIVE,
        )

    def teardown_method(self):
        self.repo.close()

    def test_admin_has_all_permissions(self):
        """Test admin has all permissions."""
        assert self.authz.check_permission(self.admin, "view_roads") is True
        assert self.authz.check_permission(self.admin, "manage_devices") is True
        assert self.authz.check_permission(self.admin, "view_events") is True
        assert self.authz.check_permission(self.admin, "manage_users") is True
        assert self.authz.check_permission(self.admin, "delete_data") is True

    def test_operator_road_permissions(self):
        """Test operator permissions with road assignment."""
        assert (
            self.authz.check_permission(self.operator, "view_roads", "ROAD_A") is True
        )
        assert (
            self.authz.check_permission(self.operator, "view_readings", "ROAD_A")
            is True
        )
        assert (
            self.authz.check_permission(self.operator, "view_advisories", "ROAD_A")
            is True
        )
        assert (
            self.authz.check_permission(self.operator, "view_roads", "ROAD_B") is False
        )
        assert (
            self.authz.check_permission(self.operator, "view_readings", "ROAD_B")
            is False
        )

    def test_operator_no_management_permissions(self):
        """Test operator cannot manage devices or users."""
        assert self.authz.check_permission(self.operator, "manage_devices") is False
        assert self.authz.check_permission(self.operator, "manage_users") is False
        assert self.authz.check_permission(self.operator, "register_device") is False

    def test_auditor_permissions(self):
        """Test auditor permissions."""
        assert self.authz.check_permission(self.auditor, "view_events") is True
        assert self.authz.check_permission(self.auditor, "view_roads") is False
        assert (
            self.authz.check_permission(self.auditor, "view_readings", "ROAD_A")
            is False
        )
        assert self.authz.check_permission(self.auditor, "manage_users") is False

    def test_inactive_user_no_permissions(self):
        """Test inactive user has no permissions."""
        assert (
            self.authz.check_permission(self.inactive, "view_roads", "ROAD_A") is False
        )
        assert self.authz.check_permission(self.inactive, "view_events") is False

    def test_require_permission_raises(self):
        """Test require_permission raises AuthorizationError."""
        with pytest.raises(AuthorizationError):
            self.authz.require_permission(self.operator, "manage_devices")

    def test_device_road_access(self):
        """Test device road access check."""
        device = Device(
            device_id="cam_001",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            status=DeviceStatus.ACTIVE,
            secret_key="secret",
        )
        assert self.authz.check_device_road_access(device, "ROAD_A") is True
        assert self.authz.check_device_road_access(device, "ROAD_B") is False

    def test_device_road_access_inactive(self):
        """Test inactive device has no road access."""
        device = Device(
            device_id="cam_001",
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            status=DeviceStatus.INACTIVE,
            secret_key="secret",
        )
        assert self.authz.check_device_road_access(device, "ROAD_A") is False


class TestDeviceService:
    """Tests for DeviceService."""

    def setup_method(self):
        """Set up test repository and services."""
        self.repo = SQLiteRepository("sqlite:///:memory:")
        self.repo.initialize()

        settings = Settings(
            encryption_key="yEShfxT9U_0CfbBFfIWPar1Iwk1GshSZQAg5m3dK8Ns=",
            advisory_signing_key="7a987b6b4a24839dd7125dd3823f6919543c7321022bce6a6c07269322c3e2ad",
        )
        security = SecurityManager()
        security._settings = settings
        security._fernet = None

        self.auth = AuthenticationService(self.repo)
        self.authz = AuthorizationService(self.repo)
        self.device_service = DeviceService(self.repo)

        self.admin_user = self.auth.create_user(
            username="admin",
            password="admin123",
            role=UserRole.ADMIN,
        )

    def teardown_method(self):
        self.repo.close()

    def test_register_device(self):
        """Test device registration."""
        device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
            name="Test Camera",
        )
        assert device.device_id.startswith("camera_")
        assert device.device_type == DeviceType.CAMERA
        assert device.road_id == "ROAD_A"
        assert device.status == DeviceStatus.ACTIVE
        assert len(device.secret_key) == 64  # 32 bytes hex

    def test_register_device_requires_admin(self):
        """Test device registration requires admin."""
        operator = self.auth.create_user(
            username="op",
            password="pass",
            role=UserRole.OPERATOR,
        )
        with pytest.raises(AuthorizationError):
            self.device_service.register_device(
                admin_user=operator,
                device_type=DeviceType.CAMERA,
                road_id="ROAD_A",
            )

    def test_revoke_device(self):
        """Test device revocation."""
        device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.SPEED_SENSOR,
            road_id="ROAD_B",
        )
        result = self.device_service.revoke_device(self.admin_user, device.device_id)
        assert result is True

        # Verify device is revoked
        revoked = self.repo.get_device(device.device_id)
        assert revoked.is_revoked()

        # Verify road no longer has device
        road = self.repo.get_road("ROAD_B")
        assert not road.has_device(device.device_id)

    def test_rotate_device_key(self):
        """Test device key rotation."""
        device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.TRAFFIC_LIGHT,
            road_id="ROAD_C",
        )
        old_key = device.secret_key

        updated = self.device_service.rotate_device_key(
            self.admin_user, device.device_id
        )
        assert updated.secret_key != old_key
        assert len(updated.secret_key) == 64

    def test_change_device_status(self):
        """Test device status change."""
        device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
        )

        updated = self.device_service.change_device_status(
            self.admin_user, device.device_id, DeviceStatus.MAINTENANCE
        )
        assert updated.status == DeviceStatus.MAINTENANCE

    def test_get_device_without_secret(self):
        """Test getting device without secret key."""
        device = self.device_service.register_device(
            admin_user=self.admin_user,
            device_type=DeviceType.CAMERA,
            road_id="ROAD_A",
        )

        # Default should not include secret
        retrieved = self.device_service.get_device(device.device_id)
        assert retrieved.secret_key == ""

        # With include_secret=True should include secret
        retrieved_with_secret = self.device_service.get_device(
            device.device_id, include_secret=True
        )
        assert retrieved_with_secret.secret_key == device.secret_key

    def test_list_devices(self):
        """Test listing devices."""
        self.device_service.register_device(
            self.admin_user, DeviceType.CAMERA, "ROAD_A"
        )
        self.device_service.register_device(
            self.admin_user, DeviceType.SPEED_SENSOR, "ROAD_A"
        )
        self.device_service.register_device(
            self.admin_user, DeviceType.CAMERA, "ROAD_B"
        )

        all_devices = self.device_service.list_devices()
        assert len(all_devices) == 3

        road_a_devices = self.device_service.list_devices("ROAD_A")
        assert len(road_a_devices) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
