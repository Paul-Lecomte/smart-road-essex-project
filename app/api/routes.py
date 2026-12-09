"""
FastAPI routes for SmartRoad API.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.dependencies import (
    get_auth_service,
    get_authz_service,
    get_current_device,
    get_current_user,
    get_device_service_dep,
    get_repository,
    require_admin,
    require_auditor_or_above,
    require_operator_or_admin,
    require_road_access,
)
from app.api.schemas import (
    AdvisoryResponse,
    AuditEventResponse,
    AuditEventsListResponse,
    DeviceListResponse,
    DeviceRegistrationRequest,
    DeviceRegistrationResponse,
    DeviceResponse,
    ErrorResponse,
    HealthResponse,
    ReadingResponse,
    ReadingsListResponse,
    ReadingSubmissionResponse,
    UserLoginRequest,
    UserLoginResponse,
    UserResponse,
)
from app.core.exceptions import DeviceError
from app.core.security import get_security_manager
from app.models.audit_event import AuditEventType
from app.models.device import Device, DeviceType
from app.models.user import User, UserRole
from app.repositories.repository import SmartRoadRepository
from app.services.advisory_service import get_advisory_service
from app.services.authentication import AuthenticationService
from app.services.device_service import DeviceService
from app.services.security_pipeline import get_security_pipeline

# Create router with version prefix
router = APIRouter(prefix="/api/v1")


# ===== Health Check =====


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Health check endpoint",
)
async def health_check():
    """Health check endpoint for monitoring."""
    return HealthResponse(
        status="healthy",
        service="SmartRoad",
        version="1.0.0",
        timestamp=datetime.now(UTC).isoformat(),
    )


# ===== Device Reading Submission =====


@router.post(
    "/devices/readings",
    response_model=ReadingSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Devices"],
    summary="Submit sensor reading",
    responses={
        201: {"description": "Reading accepted"},
        400: {"model": ErrorResponse, "description": "Invalid request"},
        401: {"model": ErrorResponse, "description": "Authentication failed"},
        403: {"model": ErrorResponse, "description": "Authorization failed"},
        409: {"model": ErrorResponse, "description": "Replay attack detected"},
        413: {"model": ErrorResponse, "description": "Payload too large"},
        422: {"model": ErrorResponse, "description": "Validation failed"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
    },
)
async def submit_reading(
    request: Request,
    device: Annotated[Device, Depends(get_current_device)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
):
    """
    Submit a sensor reading from a registered device.

    The device must be authenticated via headers:
    - X-Device-ID: Device identifier
    - X-Signature: HMAC-SHA256 signature
    - X-Timestamp: Unix timestamp
    - X-Nonce: Unique nonce

    The request body must be valid JSON matching the device type schema.
    """
    # The security pipeline already validated and processed the reading
    # We just need to return success - the pipeline saved the reading
    pipeline = get_security_pipeline(repo)

    # Re-process to get the result (in production, we'd cache this)
    body = await request.body()
    content_type = request.headers.get("Content-Type", "application/json")
    x_signature = request.headers.get("X-Signature")
    x_timestamp = float(request.headers.get("X-Timestamp", 0))
    x_nonce = request.headers.get("X-Nonce")

    result = pipeline.process_reading(
        payload=body,
        signature=x_signature,
        timestamp=x_timestamp,
        nonce=x_nonce,
        content_type=content_type,
    )

    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.error_message,
        )

    return ReadingSubmissionResponse(
        success=True,
        reading_id=result.reading.reading_id if result.reading else None,
    )


# ===== Advisory Endpoints =====


@router.get(
    "/roads/{road_id}/advisory",
    response_model=AdvisoryResponse,
    tags=["Advisories"],
    summary="Get latest advisory for a road",
    responses={
        200: {"description": "Advisory retrieved"},
        401: {"model": ErrorResponse, "description": "Authentication required"},
        403: {"model": ErrorResponse, "description": "Access denied"},
        404: {"model": ErrorResponse, "description": "Road not found"},
    },
)
async def get_road_advisory(
    road_id: str,
    user: Annotated[User, Depends(require_road_access)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
):
    """
    Get the latest traffic advisory for a specific road.

    Requires authentication and road access permission.
    Operators can only access assigned roads.
    """
    # Verify road exists
    road = repo.get_road(road_id)
    if not road:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Road {road_id} not found",
        )

    # Get advisory service
    advisory_service = get_advisory_service(repo)

    # Get latest advisory
    advisory = advisory_service.get_latest_advisory(road_id)

    if not advisory:
        # Generate new advisory if none exists
        advisory = advisory_service.generate_advisory(road_id)

    # Verify advisory is still valid
    if advisory.is_expired():
        # Generate fresh advisory
        advisory = advisory_service.generate_advisory(road_id)

    return AdvisoryResponse(
        advisory_id=advisory.advisory_id,
        road_id=advisory.road_id,
        status=advisory.status.value,
        message=advisory.message,
        average_speed=advisory.average_speed,
        vehicle_count=advisory.vehicle_count,
        created_at=advisory.created_at.isoformat() if advisory.created_at else "",
        expires_at=advisory.expires_at.isoformat() if advisory.expires_at else None,
        signature=advisory.signature,
        source_reading_ids=list(advisory.source_reading_ids),
        is_expired=advisory.is_expired(),
    )


@router.post(
    "/roads/{road_id}/advisory/generate",
    response_model=AdvisoryResponse,
    tags=["Advisories"],
    summary="Generate new advisory for a road",
    responses={
        200: {"description": "Advisory generated"},
        401: {"model": ErrorResponse, "description": "Authentication required"},
        403: {"model": ErrorResponse, "description": "Operator or admin required"},
        404: {"model": ErrorResponse, "description": "Road not found"},
    },
)
async def generate_road_advisory(
    road_id: str,
    user: Annotated[User, Depends(require_operator_or_admin)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
):
    """
    Generate a fresh traffic advisory for a specific road.

    Requires operator or admin role.
    """
    # Verify road exists
    road = repo.get_road(road_id)
    if not road:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Road {road_id} not found",
        )

    # Check road access for operators
    authz = get_authz_service(repo)
    if user.role == UserRole.OPERATOR and not authz.can_access_road(user, road_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied for road {road_id}",
        )

    # Generate advisory
    advisory_service = get_advisory_service(repo)
    advisory = advisory_service.generate_advisory(road_id)

    return AdvisoryResponse(
        advisory_id=advisory.advisory_id,
        road_id=advisory.road_id,
        status=advisory.status.value,
        message=advisory.message,
        average_speed=advisory.average_speed,
        vehicle_count=advisory.vehicle_count,
        created_at=advisory.created_at.isoformat() if advisory.created_at else "",
        expires_at=advisory.expires_at.isoformat() if advisory.expires_at else None,
        signature=advisory.signature,
        source_reading_ids=list(advisory.source_reading_ids),
        is_expired=advisory.is_expired(),
    )


@router.get(
    "/roads/{road_id}/advisories",
    response_model=list[AdvisoryResponse],
    tags=["Advisories"],
    summary="Get advisory history for a road",
)
async def get_road_advisories(
    road_id: str,
    user: Annotated[User, Depends(require_road_access)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
):
    """Get advisory history for a road."""
    road = repo.get_road(road_id)
    if not road:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Road {road_id} not found",
        )

    advisories = repo.get_road_advisories(road_id, limit=limit)

    return [
        AdvisoryResponse(
            advisory_id=a.advisory_id,
            road_id=a.road_id,
            status=a.status.value,
            message=a.message,
            average_speed=a.average_speed,
            vehicle_count=a.vehicle_count,
            created_at=a.created_at.isoformat() if a.created_at else "",
            expires_at=a.expires_at.isoformat() if a.expires_at else None,
            signature=a.signature,
            source_reading_ids=list(a.source_reading_ids),
            is_expired=a.is_expired(),
        )
        for a in advisories
    ]


# ===== Reading Endpoints =====


@router.get(
    "/roads/{road_id}/readings",
    response_model=ReadingsListResponse,
    tags=["Readings"],
    summary="Get readings for a road",
    responses={
        200: {"description": "Readings retrieved"},
        401: {"model": ErrorResponse, "description": "Authentication required"},
        403: {"model": ErrorResponse, "description": "Operator or admin required"},
        404: {"model": ErrorResponse, "description": "Road not found"},
    },
)
async def get_road_readings(
    road_id: str,
    user: Annotated[User, Depends(require_operator_or_admin)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    since: Annotated[str | None, Query(description="ISO 8601 timestamp")] = None,
):
    """
    Get sensor readings for a road.

    Requires operator or admin role.
    Operators can only access assigned roads.
    """
    # Verify road exists
    road = repo.get_road(road_id)
    if not road:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Road {road_id} not found",
        )

    # Check road access for operators
    authz = get_authz_service(repo)
    if user.role == UserRole.OPERATOR and not authz.can_access_road(user, road_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied for road {road_id}",
        )

    # Parse since timestamp
    since_dt = None
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid since timestamp format",
            )

    # Get readings
    readings = repo.get_road_readings(road_id, since=since_dt, limit=limit)

    # Decrypt readings for response
    security = get_security_manager()
    response_readings = []

    for r in readings[offset:]:
        # Try to decrypt if encrypted
        if r.encrypted_data:
            try:
                security.decrypt_reading(r.encrypted_data)
            except (ValueError, TypeError):
                # If decryption fails, return what we have
                pass

        response_readings.append(
            ReadingResponse(
                reading_id=r.reading_id,
                device_id=r.device_id,
                road_id=r.road_id,
                timestamp=r.timestamp.isoformat() if r.timestamp else "",
                reading_type=r.reading_type.value,
                vehicle_count=r.vehicle_count,
                average_speed=r.average_speed,
                speed_vehicle_count=r.speed_vehicle_count,
                signal_phase=r.signal_phase,
                fault_status=r.fault_status,
                nonce=r.nonce,
                signature=r.signature,
                received_at=r.received_at.isoformat() if r.received_at else "",
                processed=r.processed,
            )
        )

    return ReadingsListResponse(
        readings=response_readings,
        total=len(readings),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/devices/{device_id}/readings",
    response_model=ReadingsListResponse,
    tags=["Readings"],
    summary="Get readings from a specific device",
)
async def get_device_readings(
    device_id: str,
    user: Annotated[User, Depends(require_operator_or_admin)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    since: Annotated[str | None, Query()] = None,
):
    """Get readings from a specific device."""
    device = repo.get_device(device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} not found",
        )

    # Check road access for operators
    authz = get_authz_service(repo)
    if user.role == UserRole.OPERATOR and not authz.can_access_road(
        user, device.road_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied for device {device_id}",
        )

    since_dt = None
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid since timestamp format",
            )

    readings = repo.get_device_readings(device_id, since=since_dt, limit=limit)

    get_security_manager()
    response_readings = []

    for r in readings[offset:]:
        response_readings.append(
            ReadingResponse(
                reading_id=r.reading_id,
                device_id=r.device_id,
                road_id=r.road_id,
                timestamp=r.timestamp.isoformat() if r.timestamp else "",
                reading_type=r.reading_type.value,
                vehicle_count=r.vehicle_count,
                average_speed=r.average_speed,
                speed_vehicle_count=r.speed_vehicle_count,
                signal_phase=r.signal_phase,
                fault_status=r.fault_status,
                nonce=r.nonce,
                signature=r.signature,
                received_at=r.received_at.isoformat() if r.received_at else "",
                processed=r.processed,
            )
        )

    return ReadingsListResponse(
        readings=response_readings,
        total=len(readings),
        limit=limit,
        offset=offset,
    )


# ===== Audit Event Endpoints =====


@router.get(
    "/admin/events",
    response_model=AuditEventsListResponse,
    tags=["Admin"],
    summary="Get audit events",
    responses={
        200: {"description": "Events retrieved"},
        401: {"model": ErrorResponse, "description": "Authentication required"},
        403: {"model": ErrorResponse, "description": "Admin or auditor required"},
    },
)
async def get_audit_events(
    user: Annotated[User, Depends(require_auditor_or_above)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    event_type: Annotated[str | None, Query()] = None,
    actor_id: Annotated[str | None, Query()] = None,
    since: Annotated[str | None, Query()] = None,
):
    """
    Get audit events with filtering.

    Requires auditor, operator, or admin role.
    """
    since_dt = None
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid since timestamp format",
            )

    event_type_enum = None
    if event_type:
        try:
            event_type_enum = AuditEventType(event_type)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid event_type: {event_type}",
            )

    events = repo.get_events(
        limit=limit,
        offset=offset,
        event_type=event_type_enum,
        actor_id=actor_id,
        since=since_dt,
    )
    total = repo.get_events_count(
        event_type=event_type_enum,
        actor_id=actor_id,
        since=since_dt,
    )

    return AuditEventsListResponse(
        events=[
            AuditEventResponse(
                event_id=e.event_id,
                event_type=e.event_type.value,
                timestamp=e.timestamp.isoformat() if e.timestamp else "",
                actor_id=e.actor_id,
                actor_type=e.actor_type,
                severity=e.severity.value,
                description=e.description,
                road_id=e.road_id,
                device_id=e.device_id,
                metadata=dict(e.metadata),
            )
            for e in events
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


# ===== Device Management Endpoints =====


@router.post(
    "/admin/devices",
    response_model=DeviceRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Admin"],
    summary="Register a new device",
    responses={
        201: {"description": "Device registered"},
        401: {"model": ErrorResponse, "description": "Authentication required"},
        403: {"model": ErrorResponse, "description": "Admin required"},
        409: {"model": ErrorResponse, "description": "Device already exists"},
    },
)
async def register_device(
    request: DeviceRegistrationRequest,
    user: Annotated[User, Depends(require_admin)],
    device_service: Annotated[DeviceService, Depends(get_device_service_dep)],
):
    """
    Register a new sensor device.

    Requires admin role.
    Returns the device secret key (only time it's exposed).
    """
    try:
        device_type_map = {
            "camera": DeviceType.CAMERA,
            "speed_sensor": DeviceType.SPEED_SENSOR,
            "traffic_light": DeviceType.TRAFFIC_LIGHT,
        }

        device = device_service.register_device(
            admin_user=user,
            device_type=device_type_map[request.device_type],
            road_id=request.road_id,
            name=request.name,
            description=request.description,
        )

        return DeviceRegistrationResponse(
            device_id=device.device_id,
            device_type=device.device_type.value,
            road_id=device.road_id,
            status=device.status.value,
            secret_key=device.secret_key,
            name=device.name,
            description=device.description,
            registered_at=(
                device.registered_at.isoformat() if device.registered_at else ""
            ),
        )

    except DeviceError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        )


@router.get(
    "/admin/devices",
    response_model=DeviceListResponse,
    tags=["Admin"],
    summary="List all devices",
)
async def list_devices(
    user: Annotated[User, Depends(require_operator_or_admin)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
):
    """List all registered devices (without secrets)."""
    devices = repo.list_devices()

    return DeviceListResponse(
        devices=[
            DeviceResponse(
                device_id=d.device_id,
                device_type=d.device_type.value,
                road_id=d.road_id,
                status=d.status.value,
                name=d.name,
                description=d.description,
                registered_at=d.registered_at.isoformat() if d.registered_at else "",
                last_seen=d.last_seen.isoformat() if d.last_seen else None,
                key_rotated_at=(
                    d.key_rotated_at.isoformat() if d.key_rotated_at else None
                ),
            )
            for d in devices
        ],
        total=len(devices),
    )


@router.get(
    "/admin/devices/{device_id}",
    response_model=DeviceResponse,
    tags=["Admin"],
    summary="Get device details",
)
async def get_device(
    device_id: str,
    user: Annotated[User, Depends(require_operator_or_admin)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
):
    """Get device details (without secret)."""
    device = repo.get_device(device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} not found",
        )

    # Check road access for operators
    authz = get_authz_service(repo)
    if user.role == UserRole.OPERATOR and not authz.can_access_road(
        user, device.road_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied for device {device_id}",
        )

    return DeviceResponse(
        device_id=device.device_id,
        device_type=device.device_type.value,
        road_id=device.road_id,
        status=device.status.value,
        name=device.name,
        description=device.description,
        registered_at=device.registered_at.isoformat() if device.registered_at else "",
        last_seen=device.last_seen.isoformat() if device.last_seen else None,
        key_rotated_at=(
            device.key_rotated_at.isoformat() if device.key_rotated_at else None
        ),
    )


@router.delete(
    "/admin/devices/{device_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Admin"],
    summary="Revoke a device",
    responses={
        204: {"description": "Device revoked"},
        401: {"model": ErrorResponse, "description": "Authentication required"},
        403: {"model": ErrorResponse, "description": "Admin required"},
        404: {"model": ErrorResponse, "description": "Device not found"},
    },
)
async def revoke_device(
    device_id: str,
    user: Annotated[User, Depends(require_admin)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
):
    """
    Revoke a device (permanently disable).

    Requires admin role.
    """
    device = repo.get_device(device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device {device_id} not found",
        )

    success = repo.revoke_device(device_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Device {device_id} already revoked or not found",
        )


# ===== User Authentication Endpoints =====


@router.post(
    "/auth/login",
    response_model=UserLoginResponse,
    tags=["Authentication"],
    summary="User login",
    responses={
        200: {"description": "Login successful"},
        401: {"model": ErrorResponse, "description": "Invalid credentials"},
    },
)
async def login(
    request: UserLoginRequest,
    auth_service: Annotated[AuthenticationService, Depends(get_auth_service)],
    repo: Annotated[SmartRoadRepository, Depends(get_repository)],
):
    """Authenticate user and return session token."""
    result = auth_service.authenticate_user(request.username, request.password)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    user, session_token = result

    return UserLoginResponse(
        session_token=session_token,
        user_id=user.user_id,
        username=user.username,
        role=user.role.value,
        assigned_roads=list(user.assigned_roads),
        expires_at="",  # Token doesn't include expiry in current implementation
    )


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Authentication"],
    summary="User logout",
)
async def logout(
    user: Annotated[User, Depends(get_current_user)],
    auth_service: Annotated[AuthenticationService, Depends(get_auth_service)],
):
    """Logout current user (invalidate session)."""
    # In a real implementation, we'd extract session token and invalidate
    # For now, this is a placeholder


@router.get(
    "/auth/me",
    response_model=UserResponse,
    tags=["Authentication"],
    summary="Get current user info",
)
async def get_current_user_info(
    user: Annotated[User, Depends(get_current_user)],
):
    """Get current authenticated user information."""
    return UserResponse(
        user_id=user.user_id,
        username=user.username,
        role=user.role.value,
        status=user.status.value,
        assigned_roads=list(user.assigned_roads),
        created_at=user.created_at.isoformat() if user.created_at else "",
        last_login=user.last_login.isoformat() if user.last_login else None,
    )
