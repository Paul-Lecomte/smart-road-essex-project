"""
FastAPI dependencies for authentication and authorization.
"""

from typing import Optional
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import get_security_manager
from app.models.device import Device, DeviceStatus
from app.models.user import User, UserRole, UserStatus
from app.repositories.repository import SmartRoadRepository
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.authentication import AuthenticationService, get_authentication_service
from app.services.authorization import AuthorizationService, get_authorization_service
from app.services.device_service import DeviceService, get_device_service
from app.services.security_pipeline import get_security_pipeline
from app.services.traffic_engine import get_traffic_engine
from app.services.advisory_service import get_advisory_service
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DeviceError,
    SignatureError,
    ReplayAttackError,
    FreshnessError,
    ValidationError,
    RateLimitError,
    PayloadTooLargeError,
)


# Global instances (initialized on startup)
_repository: Optional[SmartRoadRepository] = None
_auth_service: Optional[AuthenticationService] = None
_authz_service: Optional[AuthorizationService] = None
_device_service: Optional[DeviceService] = None


def get_repository() -> SmartRoadRepository:
    """Get the global repository instance."""
    global _repository
    if _repository is None:
        _repository = SQLiteRepository()
        _repository.initialize()
    return _repository


def get_auth_service(repo: SmartRoadRepository = Depends(get_repository)) -> AuthenticationService:
    """Get the authentication service."""
    global _auth_service
    if _auth_service is None:
        _auth_service = get_authentication_service(repo)
    return _auth_service


def get_authz_service(repo: SmartRoadRepository = Depends(get_repository)) -> AuthorizationService:
    """Get the authorization service."""
    global _authz_service
    if _authz_service is None:
        _authz_service = get_authorization_service(repo)
    return _authz_service


def get_device_service(repo: SmartRoadRepository = Depends(get_repository)) -> DeviceService:
    """Get the device service."""
    global _device_service
    if _device_service is None:
        _device_service = get_device_service(repo)
    return _device_service


# ===== Device Authentication =====

async def get_current_device(
    request: Request,
    x_device_id: str = Header(..., alias="X-Device-ID"),
    x_signature: str = Header(..., alias="X-Signature"),
    x_timestamp: float = Header(..., alias="X-Timestamp"),
    x_nonce: str = Header(..., alias="X-Nonce"),
    content_type: str = Header(default="application/json", alias="Content-Type"),
    repo: SmartRoadRepository = Depends(get_repository),
) -> Device:
    """
    Authenticate a device from request headers.

    Expects:
    - X-Device-ID: Device identifier
    - X-Signature: HMAC-SHA256 signature
    - X-Timestamp: Unix timestamp
    - X-Nonce: Unique nonce
    - Content-Type: application/json
    """
    # Read request body
    body = await request.body()

    # Validate payload size
    settings = get_settings()
    if len(body) > settings.max_request_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Payload too large",
        )

    # Get security pipeline
    pipeline = get_security_pipeline(repo)

    # Process through security pipeline
    result = pipeline.process_reading(
        payload=body,
        signature=x_signature,
        timestamp=x_timestamp,
        nonce=x_nonce,
        content_type=content_type,
    )

    if not result.success:
        # Map pipeline errors to HTTP status codes
        status_code_map = {
            "AuthenticationError": status.HTTP_401_UNAUTHORIZED,
            "AuthorizationError": status.HTTP_403_FORBIDDEN,
            "DeviceError": status.HTTP_403_FORBIDDEN,
            "SignatureError": status.HTTP_401_UNAUTHORIZED,
            "ReplayAttackError": status.HTTP_409_CONFLICT,
            "FreshnessError": status.HTTP_401_UNAUTHORIZED,
            "ValidationError": status.HTTP_422_UNPROCESSABLE_ENTITY,
            "RateLimitError": status.HTTP_429_TOO_MANY_REQUESTS,
            "PayloadTooLargeError": status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        }
        http_status = status_code_map.get(result.error_code, status.HTTP_400_BAD_REQUEST)
        raise HTTPException(
            status_code=http_status,
            detail=result.error_message or "Authentication failed",
        )

    # Get the authenticated device
    device = repo.get_device(x_device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device not found after authentication",
        )

    return device


# ===== User Authentication =====

async def get_current_user(
    authorization: str = Header(..., alias="Authorization"),
    auth_service: AuthenticationService = Depends(get_auth_service),
) -> User:
    """
    Authenticate a user from Bearer token.

    Expects: Authorization: Bearer <session_token>
    """
    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header",
        )

    session_token = authorization[7:]  # Remove "Bearer "

    session = auth_service.validate_session(session_token)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    user = auth_service.get_user(session.user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is not active",
        )

    return user


# ===== Authorization Dependencies =====

def require_admin(user: User = Depends(get_current_user)) -> User:
    """Require admin role."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def require_operator_or_admin(user: User = Depends(get_current_user)) -> User:
    """Require operator or admin role."""
    if user.role not in (UserRole.ADMIN, UserRole.OPERATOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or admin access required",
        )
    return user


def require_auditor_or_above(user: User = Depends(get_current_user)) -> User:
    """Require auditor, operator, or admin role."""
    if user.role not in (UserRole.ADMIN, UserRole.OPERATOR, UserRole.AUDITOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Auditor access required",
        )
    return user


def require_road_access(road_id: str, user: User = Depends(get_current_user)) -> User:
    """Require user to have access to specific road."""
    from app.services.authorization import AuthorizationService
    authz = get_authorization_service()
    if not authz.can_access_road(user, road_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied for road {road_id}",
        )
    return user


# ===== Optional User (for public endpoints) =====

async def get_optional_user(
    authorization: Optional[str] = Header(None, alias="Authorization"),
    auth_service: AuthenticationService = Depends(get_auth_service),
) -> Optional[User]:
    """Get user if authenticated, None otherwise."""
    if not authorization or not authorization.startswith("Bearer "):
        return None

    session_token = authorization[7:]
    session = auth_service.validate_session(session_token)
    if not session:
        return None

    user = auth_service.get_user(session.user_id)
    if not user or user.status != UserStatus.ACTIVE:
        return None

    return user