"""
Authentication service for SmartRoad.

Handles user and device authentication, session management, and password operations.
"""

import secrets
import time
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, ConfigurationError
from app.core.security import get_security_manager
from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.models.device import Device
from app.models.user import User, UserRole, UserStatus
from app.repositories.repository import SmartRoadRepository


class AuthenticationService:
    """
    Central authentication service for users and devices.

    Provides:
    - User login/logout with password verification
    - Session management with expiration
    - Device authentication via HMAC
    - Account lockout after failed attempts
    """

    def __init__(self, repository: SmartRoadRepository):
        self._repository = repository
        self._settings = get_settings()
        self._security = get_security_manager()

        # In-memory session store (in production, use Redis or database)
        self._user_sessions: dict[str, dict] = (
            {}
        )  # session_id -> {user_id, created_at, expires_at}
        self._device_sessions: dict[str, dict] = (
            {}
        )  # device_id -> {created_at, expires_at}

        # Session configuration
        self._session_timeout = 3600  # 1 hour
        self._max_failed_attempts = 5
        self._lockout_duration = 900  # 15 minutes

    def authenticate_user(self, username: str, password: str) -> tuple[User, str]:
        """
        Authenticate a user with username and password.

        Args:
            username: The username.
            password: The plaintext password.

        Returns:
            Tuple of (User, session_id).

        Raises:
            AuthenticationError: If authentication fails.
        """
        user = self._repository.get_user_by_username(username)

        # Generic error message to prevent username enumeration
        if not user:
            self._record_failed_login(username)
            raise AuthenticationError("Invalid credentials")

        if not user.is_active():
            raise AuthenticationError("Account is not active")

        # Check if account is locked
        if user.failed_login_attempts >= self._max_failed_attempts:
            raise AuthenticationError(
                "Account temporarily locked due to failed attempts"
            )

        # Verify password
        if not self._security.verify_password(password, user.password_hash):
            self._record_failed_login(username)
            # Update user with incremented failed attempts
            updated_user = user.with_failed_login()
            self._repository.update_user(updated_user)
            raise AuthenticationError("Invalid credentials")

        # Successful login - reset failed attempts and update last login
        updated_user = user.with_last_login(datetime.now(UTC))
        self._repository.update_user(updated_user)

        # Create session
        session_id = self._create_user_session(updated_user.user_id)

        # Record audit event
        event = AuditEvent.create_login_success(
            event_id=f"evt_{secrets.token_hex(8)}",
            user_id=updated_user.user_id,
            timestamp=datetime.now(UTC),
        )
        self._repository.add_event(event)

        return updated_user, session_id

    def _record_failed_login(self, username: str) -> None:
        """Record a failed login attempt."""
        event = AuditEvent.create_login_failed(
            event_id=f"evt_{secrets.token_hex(8)}",
            username=username,
            timestamp=datetime.now(UTC),
            reason="invalid credentials",
        )
        self._repository.add_event(event)

    def _create_user_session(self, user_id: str) -> str:
        """Create a new user session."""
        session_id = secrets.token_urlsafe(32)
        now = time.time()
        self._user_sessions[session_id] = {
            "user_id": user_id,
            "created_at": now,
            "expires_at": now + self._session_timeout,
        }
        return session_id

    def validate_user_session(self, session_id: str) -> User | None:
        """
        Validate a user session and return the associated user.

        Args:
            session_id: The session ID to validate.

        Returns:
            User if session is valid, None otherwise.
        """
        session = self._user_sessions.get(session_id)
        if not session:
            return None

        # Check expiration
        if time.time() > session["expires_at"]:
            del self._user_sessions[session_id]
            return None

        # Refresh session
        session["expires_at"] = time.time() + self._session_timeout

        user = self._repository.get_user(session["user_id"])
        if not user or not user.is_active():
            del self._user_sessions[session_id]
            return None

        return user

    def logout_user(self, session_id: str) -> bool:
        """
        Log out a user by invalidating their session.

        Args:
            session_id: The session ID to invalidate.

        Returns:
            True if session was found and removed, False otherwise.
        """
        if session_id in self._user_sessions:
            user_id = self._user_sessions[session_id]["user_id"]
            del self._user_sessions[session_id]

            # Record audit event
            event = AuditEvent(
                event_id=f"evt_{secrets.token_hex(8)}",
                event_type=AuditEventType.LOGOUT,
                timestamp=datetime.now(UTC),
                actor_id=user_id,
                actor_type="user",
                severity=AuditEventSeverity.INFO,
                description="User logged out",
            )
            self._repository.add_event(event)
            return True
        return False

    def change_password(
        self, user_id: str, old_password: str, new_password: str
    ) -> bool:
        """
        Change a user's password.

        Args:
            user_id: The user ID.
            old_password: The current password.
            new_password: The new password.

        Returns:
            True if password was changed, False otherwise.

        Raises:
            AuthenticationError: If old password is incorrect.
        """
        user = self._repository.get_user(user_id)
        if not user:
            raise AuthenticationError("User not found")

        if not self._security.verify_password(old_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect")

        # Hash new password
        new_hash = self._security.hash_password(new_password)
        updated_user = user.with_password_hash(new_hash)
        self._repository.update_user(updated_user)

        # Record audit event
        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=AuditEventType.PASSWORD_CHANGED,
            timestamp=datetime.now(UTC),
            actor_id=user_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description="Password changed",
        )
        self._repository.add_event(event)

        return True

    def authenticate_device(
        self,
        device_id: str,
        payload: bytes,
        signature: str,
        timestamp: float,
        nonce: str,
    ) -> Device:
        """
        Authenticate a device using HMAC signature verification.

        This implements steps 2-5 of the 7-stage security pipeline:
        2. Device authentication
        3. Road authorization
        4. Timestamp and nonce checks
        5. HMAC-SHA256 verification

        Args:
            device_id: The device identifier.
            payload: The canonical payload that was signed.
            signature: The HMAC signature to verify.
            timestamp: The timestamp from the device.
            nonce: The nonce from the device.

        Returns:
            The authenticated Device.

        Raises:
            AuthenticationError: If any authentication step fails.
        """
        # Step 2: Device authentication - check device exists and is active
        device = self._repository.get_device(device_id)
        if not device:
            self._record_device_rejection(
                device_id, "unknown device", "DEVICE_NOT_FOUND"
            )
            raise AuthenticationError("Device not registered")

        if not device.can_submit_readings():
            self._record_device_rejection(
                device_id, f"device status: {device.status.value}", "DEVICE_INACTIVE"
            )
            raise AuthenticationError("Device not authorized to submit readings")

        # Step 4: Timestamp and nonce checks
        if not self._security.validate_timestamp(timestamp):
            self._record_device_rejection(
                device_id, "timestamp outside freshness window", "TIMESTAMP_EXPIRED"
            )
            from app.core.exceptions import FreshnessError

            raise FreshnessError("Reading timestamp outside freshness window")

        # Check nonce replay protection (atomic check-and-store)
        if not self._security.check_and_store_nonce(nonce):
            self._record_device_rejection(device_id, "reused nonce", "REPLAY_ATTACK")
            from app.core.exceptions import ReplayAttackError

            raise ReplayAttackError("Replay attack detected - nonce already used")

        # Also persist nonce to database
        self._repository.add_used_nonce(nonce)

        # Step 5: HMAC-SHA256 verification
        device_secret = device.secret_key.encode()
        if not self._security.verify_hmac(payload, device_secret, signature):
            self._record_device_rejection(
                device_id, "invalid HMAC signature", "INVALID_SIGNATURE"
            )
            from app.core.exceptions import SignatureError

            raise SignatureError("Invalid device signature")

        # Update device last seen
        updated_device = device.with_last_seen(datetime.now(UTC))
        self._repository.update_device(updated_device)

        # Record successful authentication
        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=AuditEventType.READING_ACCEPTED,
            timestamp=datetime.now(UTC),
            actor_id=device_id,
            actor_type="device",
            severity=AuditEventSeverity.INFO,
            description="Device authenticated successfully",
            road_id=device.road_id,
            device_id=device_id,
        )
        self._repository.add_event(event)

        return updated_device

    def _record_device_rejection(
        self, device_id: str, reason: str, event_type: str
    ) -> None:
        """Record a device authentication rejection."""
        type_map = {
            "DEVICE_NOT_FOUND": AuditEventType.READING_REJECTED,
            "DEVICE_INACTIVE": AuditEventType.READING_REJECTED,
            "TIMESTAMP_EXPIRED": AuditEventType.EXPIRED_TIMESTAMP,
            "REPLAY_ATTACK": AuditEventType.REPLAY_ATTEMPT,
            "INVALID_SIGNATURE": AuditEventType.INVALID_SIGNATURE,
        }

        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=type_map.get(event_type, AuditEventType.READING_REJECTED),
            timestamp=datetime.now(UTC),
            actor_id=device_id,
            actor_type="device",
            severity=(
                AuditEventSeverity.WARNING
                if event_type != "REPLAY_ATTACK"
                else AuditEventSeverity.CRITICAL
            ),
            description=f"Device authentication failed: {reason}",
        )
        self._repository.add_event(event)

    def create_user(
        self,
        username: str,
        password: str,
        role: UserRole,
        assigned_roads: list[str] | None = None,
    ) -> User:
        """
        Create a new user (admin only operation).

        Args:
            username: The username.
            password: The plaintext password.
            role: The user role.
            assigned_roads: List of road IDs for operators.

        Returns:
            The created User.
        """
        # Check if username exists
        if self._repository.get_user_by_username(username):
            raise ValueError(f"Username '{username}' already exists")

        # Hash password
        password_hash = self._security.hash_password(password)

        # Create user
        user = User(
            user_id=f"user_{secrets.token_hex(8)}",
            username=username,
            password_hash=password_hash,
            role=role,
            assigned_roads=frozenset(assigned_roads or []),
        )

        self._repository.add_user(user)

        # Record audit event
        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=AuditEventType.LOGIN_SUCCESS,
            timestamp=datetime.now(UTC),
            actor_id=user.user_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"User created with role {role.value}",
        )
        self._repository.add_event(event)

        return user

    def cleanup_expired_sessions(self) -> int:
        """Remove expired sessions. Returns count of removed sessions."""
        now = time.time()
        expired = [
            sid for sid, sess in self._user_sessions.items() if now > sess["expires_at"]
        ]
        for sid in expired:
            del self._user_sessions[sid]
        return len(expired)

    def change_user_role(
        self,
        target_user_id: str,
        new_role: UserRole,
        actor_id: str,
    ) -> User:
        """Change a user's role."""
        user = self._repository.get_user(target_user_id)
        if not user:
            raise ValueError(f"User {target_user_id} not found")

        old_role = user.role.value
        updated_user = User(
            user_id=user.user_id,
            username=user.username,
            password_hash=user.password_hash,
            role=new_role,
            status=user.status,
            assigned_roads=user.assigned_roads,
            created_at=user.created_at,
            last_login=user.last_login,
            failed_login_attempts=user.failed_login_attempts,
        )
        self._repository.update_user(updated_user)

        event = (
            AuditEvent(
                event_id=f"evt_{secrets.token_hex(8)}",
                event_type=AuditEventType.ROLE_CHANGED,
                timestamp=datetime.now(UTC),
                actor_id=actor_id,
                actor_type="user",
                severity=AuditEventSeverity.INFO,
                description=f"Role changed for user {target_user_id}: {old_role} -> {new_role.value}",
            )
            .with_metadata("target_user_id", target_user_id)
            .with_metadata("old_role", old_role)
            .with_metadata("new_role", new_role.value)
        )
        self._repository.add_event(event)

        return updated_user

    def change_user_status(
        self,
        target_user_id: str,
        status: UserStatus,
        actor_id: str,
    ) -> User:
        """Change a user's account status."""
        user = self._repository.get_user(target_user_id)
        if not user:
            raise ValueError(f"User {target_user_id} not found")

        old_status = user.status.value
        updated_user = User(
            user_id=user.user_id,
            username=user.username,
            password_hash=user.password_hash,
            role=user.role,
            status=status,
            assigned_roads=user.assigned_roads,
            created_at=user.created_at,
            last_login=user.last_login,
            failed_login_attempts=user.failed_login_attempts,
        )
        self._repository.update_user(updated_user)

        event = (
            AuditEvent(
                event_id=f"evt_{secrets.token_hex(8)}",
                event_type=AuditEventType.ROLE_CHANGED,
                timestamp=datetime.now(UTC),
                actor_id=actor_id,
                actor_type="user",
                severity=AuditEventSeverity.INFO,
                description=f"Status changed for user {target_user_id}: {old_status} -> {status.value}",
            )
            .with_metadata("target_user_id", target_user_id)
            .with_metadata("old_status", old_status)
            .with_metadata("new_status", status.value)
        )
        self._repository.add_event(event)

        return updated_user

    def assign_user_roads(
        self,
        target_user_id: str,
        road_ids: set[str],
        actor_id: str,
    ) -> User:
        """Assign roads to a user."""
        user = self._repository.get_user(target_user_id)
        if not user:
            raise ValueError(f"User {target_user_id} not found")

        old_roads = set(user.assigned_roads)
        updated_user = User(
            user_id=user.user_id,
            username=user.username,
            password_hash=user.password_hash,
            role=user.role,
            status=user.status,
            assigned_roads=frozenset(road_ids),
            created_at=user.created_at,
            last_login=user.last_login,
            failed_login_attempts=user.failed_login_attempts,
        )
        self._repository.update_user(updated_user)

        event = (
            AuditEvent(
                event_id=f"evt_{secrets.token_hex(8)}",
                event_type=AuditEventType.ROAD_ASSIGNMENT_CHANGED,
                timestamp=datetime.now(UTC),
                actor_id=actor_id,
                actor_type="user",
                severity=AuditEventSeverity.INFO,
                description=f"Road assignment changed for user {target_user_id}",
            )
            .with_metadata("target_user_id", target_user_id)
            .with_metadata("old_roads", ",".join(sorted(old_roads)))
            .with_metadata("new_roads", ",".join(sorted(road_ids)))
        )
        self._repository.add_event(event)

        return updated_user

    def reset_user_password(
        self,
        target_user_id: str,
        new_password: str,
        actor_id: str,
    ) -> bool:
        """Reset a user's password."""
        user = self._repository.get_user(target_user_id)
        if not user:
            raise ValueError(f"User {target_user_id} not found")

        new_hash = self._security.hash_password(new_password)
        updated_user = user.with_password_hash(new_hash)
        self._repository.update_user(updated_user)

        event = AuditEvent(
            event_id=f"evt_{secrets.token_hex(8)}",
            event_type=AuditEventType.PASSWORD_CHANGED,
            timestamp=datetime.now(UTC),
            actor_id=actor_id,
            actor_type="user",
            severity=AuditEventSeverity.INFO,
            description=f"Password reset for user {target_user_id}",
        )
        self._repository.add_event(event)

        return True


# Global authentication service instance
_auth_service: AuthenticationService | None = None


def get_authentication_service(
    repository: SmartRoadRepository = None,
) -> AuthenticationService:
    """Get or create the global authentication service instance."""
    global _auth_service
    if _auth_service is None:
        if repository is None:
            raise ConfigurationError("Repository required for first initialization")
        _auth_service = AuthenticationService(repository)
    return _auth_service
