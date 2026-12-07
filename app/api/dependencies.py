"""
FastAPI dependencies for authentication and authorization.
"""

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from app.core.config import get_settings
from app.models.device import Device
from app.models.user import User, UserRole, UserStatus
from app.repositories.repository import SmartRoadRepository
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.authentication import (
    AuthenticationService,
    get_authentication_service,
)
from app.services.authorization import AuthorizationService, get_authorization_service
from app.services.device_service import DeviceService, get_device_service
from app.services.security_pipeline import get_security_pipeline

# Global instances (initialized on startup)
_repository: SmartRoadRepository | None = None
_auth_service: AuthenticationService | None = None
_authz_service: AuthorizationService | None = None
_device_service: DeviceService | None = None


def get_repository() -> SmartRoadRepository:
    """Get the global repository instance."""
    global _repository
    if _repository is None:
        _repository = SQLiteRepository()
        _repository.initialize()
    return _repository


def get_auth_service(
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
) -> AuthenticationService:
    """Get the authentication service."""
    global _auth_service
    if _auth_service is None:
        _auth_service = get_authentication_service(repo)
    return _auth_service


def get_authz_service(
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
) -> AuthorizationService:
    """Get the authorization service."""
    global _authz_service
    if _authz_service is None:
        _authz_service = get_authorization_service(repo)
    return _authz_service


def get_device_service_dep(
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
) -> DeviceService:
    """Get the device service."""
    global _device_service
    if _device_service is None:
        _device_service = get_device_service(repo)
    return _device_service


# ===== Device Authentication =====


async def get_current_device(
    request: Request,
    x_device_id: Annotated[str, Header(alias="X-Device-ID")],
    x_signature: Annotated[str, Header(alias="X-Signature")],
    x_timestamp: Annotated[float, Header(alias="X-Timestamp")],
    x_nonce: Annotated[str, Header(alias="X-Nonce")],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
    content_type: Annotated[str, Header(alias="Content-Type")] = "application/json",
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
        http_status = status_code_map.get(
            result.error_code, status.HTTP_400_BAD_REQUEST
        )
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
    authorization: Annotated[str, Header(alias="Authorization")],
    auth_service: Annotated[AuthenticationService, Depends(get_auth_service)],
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

    user = auth_service.validate_user_session(session_token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is not active",
        )

    return user


# ===== Authorization Dependencies =====


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Require admin role."""
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def require_operator_or_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Require operator or admin role."""
    if user.role not in (UserRole.ADMIN, UserRole.OPERATOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or admin access required",
        )
    return user


def require_auditor_or_above(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Require auditor, operator, or admin role."""
    if user.role not in (UserRole.ADMIN, UserRole.OPERATOR, UserRole.AUDITOR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Auditor access required",
        )
    return user


def require_road_access(
    road_id: str,
    user: Annotated[User, Depends(get_current_user)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
) -> User:
    """Require user to have access to specific road."""
    authz = get_authorization_service(repo)
    if not authz.can_user_view_road(user, road_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied for road {road_id}",
        )
    return user


# ===== Optional User (for public endpoints) =====


async def get_optional_user(
    auth_service: Annotated[AuthenticationService, Depends(get_auth_service)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> User | None:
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
