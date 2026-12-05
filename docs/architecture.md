# SmartRoad Architecture Documentation

## System Architecture Overview

SmartRoad follows a layered architecture with clear separation of concerns:

```
┌─────────────────────────────────────────────────────────────────┐
│                      Presentation Layer                         │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │   REST API  │  │  Dashboard  │  │     CLI     │              │
│  │  (FastAPI)  │  │ (Streamlit) │  │   (Click)   │              │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘              │
└─────────┼────────────────┼────────────────┼─────────────────────┘
          │                │                │
┌─────────┴────────────────┴────────────────┴─────────────────────┐
│                       Service Layer                              │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐             │
│  │  Security    │ │   Traffic    │ │  Advisory    │             │
│  │  Pipeline    │ │   Engine     │ │  Service     │             │
│  └──────┬───────┘ └──────┬───────┘ └──────┬───────┘             │
│         │                │                │                      │
│  ┌──────┴───────┐ ┌──────┴───────┐ ┌──────┴───────┐             │
│  │    Auth      │ │   Device     │ │  Retention   │             │
│  │  Service     │ │  Service     │ │  Service     │             │
│  └──────────────┘ └──────────────┘ └──────────────┘             │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────┴──────────────────────────────────────┐
│                      Data Access Layer                           │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │              SmartRoadRepository (Interface)               │  │
│  └────────────────────────────────────────────────────────────┘  │
│                          │                                       │
│  ┌───────────────────────┴────────────────────────────────────┐  │
│  │              SQLiteRepository (Implementation)             │  │
│  └────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
```

This document supersedes any prior architecture notes. Referenced from README.md.

## Core Design Principles

### 1. Immutability
All domain models use frozen dataclasses (`@dataclass(frozen=True)`). State changes return new instances via `with_*` methods.

```python
@dataclass(frozen=True)
class Device:
    device_id: str
    status: DeviceStatus
    
    def with_status(self, new_status: DeviceStatus) -> "Device":
        return Device(device_id=self.device_id, status=new_status, ...)
```

### 2. Repository Pattern
Data access abstracted behind `SmartRoadRepository` protocol. Enables testing with mocks and future storage backend changes.

### 3. Strategy Pattern
Traffic evaluation uses `TrafficStrategy` protocol. `ThresholdStrategy` implements congestion detection; new strategies can be added without modifying existing code.

### 4. Defense in Depth
- **Transport**: Request size limits, rate limiting
- **Device Auth**: HMAC-SHA256 with per-device secrets
- **Road Auth**: Role-based road assignments
- **Freshness**: Timestamp window (±30s) + nonce replay protection
- **Payload**: Pydantic schema validation per device type
- **Storage**: Fernet encryption for raw readings
- **Audit**: Comprehensive event logging

## Data Flow

### Sensor Reading Processing

```
Device                    SmartRoad API
  │                          │
  │  POST /readings          │
  │  {payload, signature,    │
  │   timestamp, nonce}      │
  ├─────────────────────────►│
  │                          │ 1. Transport Security
  │                          │    - Size check, rate limit
  │                          │ 2. Device Authentication
  │                          │    - Lookup device, verify status
  │                          │ 3. Road Authorization
  │                          │    - Check device.road_id matches
  │                          │ 4. Timestamp/Nonce
  │                          │    - Window check, replay protection
  │                          │ 5. HMAC Verification
  │                          │    - Verify signature with device secret
  │                          │ 6. Payload Validation
  │                          │    - Pydantic schema per device type
  │                          │ 7. Processing & Audit
  │                          │    - Encrypt, persist, log, evaluate
  │                          │
  │  200 {reading_id,        │
  │      advisory_id}        │
  │◄─────────────────────────┤
  │                          │
```

### Advisory Generation Flow

```
Security Pipeline
       │
       ▼
┌──────────────────┐
│ Traffic Engine   │──► Evaluates readings against thresholds
│ (Strategy)       │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Advisory Service │──► Creates advisory with status:
│                  │     - normal / congestion / incident / no_data
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ HMAC Signing     │──► Canonicalizes fields, signs with
│ (Advisory)       │     ADVISORY_SIGNING_KEY
└────────┬─────────┘
         │
         ▼
┌──────────────────┐
│ Persistence      │──► Stores advisory, links source readings
└──────────────────┘
```

## Domain Models

### Core Entities

| Model | Purpose | Key Fields |
|-------|---------|------------|
| `User` | System users | user_id, username, role, assigned_roads |
| `Device` | Roadside sensors | device_id, type, road_id, status, secret_key |
| `Reading` | Sensor data | reading_id, device_id, road_id, payload (encrypted), timestamp |
| `Advisory` | Traffic advisory | advisory_id, road_id, status, message, signature, expires_at |
| `AuditEvent` | Security log | event_id, event_type, actor_id, severity, metadata |

### Device Payloads (Pydantic Schemas)

```python
class CameraPayload(BaseModel):
    vehicle_count: int = Field(ge=0, le=1000)
    occupancy_percentage: float = Field(ge=0.0, le=100.0)

class SpeedSensorPayload(BaseModel):
    average_speed_kmh: float = Field(ge=0.0, le=200.0)
    vehicle_count: int = Field(ge=0, le=1000)

class TrafficLightPayload(BaseModel):
    signal_phase: Literal["red", "amber", "green"]
    queue_length: int = Field(ge=0, le=500)
```

## Service Layer Details

### SecurityPipelineService
Orchestrates 7-stage validation. Each stage raises specific exceptions mapped to audit event types and HTTP status codes.

### TrafficEngine
Uses `ThresholdStrategy`:
- **Speed threshold**: 20 km/h (below = congestion)
- **Vehicle threshold**: 80 vehicles (above = congestion)
- **Aggregation**: Weighted average across device types

### AdvisoryService
Generates advisories with statuses:
- `normal`: No issues detected
- `congestion_review`: Speed < threshold or vehicles > threshold
- `incident`: Manual trigger or anomaly detection
- `no_data`: No recent trusted readings

HMAC signing uses canonical field ordering for verification consistency.

### AuthenticationService
- User: bcrypt password hashing, session tokens (1hr expiry)
- Device: HMAC-SHA256 with per-device secrets
- Nonce tracking: In-memory + SQLite persistence

### AuthorizationService
Role hierarchy: Admin > Operator > Auditor
- Admin: Full access, user/device management
- Operator: Assigned roads only, readings/advisories
- Auditor: Read-only audit events

### RetentionService
- **Raw readings**: 7 days → archive to road-level summaries
- **Archived data**: 30 days → delete
- **GDPR**: Export (Art. 15), Delete (Art. 17)
- **Sessions**: Cleanup expired tokens

### AuditService
Centralized logging with severity mapping:
- `CRITICAL`: Replay attacks
- `WARNING`: Auth failures, permission denied, config changes
- `INFO`: Logins, device registration, data exports

## Database Schema

### Key Tables

```sql
users (user_id, username, password_hash, role, status, assigned_roads, ...)
devices (device_id, type, road_id, status, secret_key, last_seen, ...)
readings (reading_id, device_id, road_id, payload_encrypted, timestamp, ...)
advisories (advisory_id, road_id, status, message, signature, expires_at, ...)
audit_events (event_id, event_type, timestamp, actor_id, severity, ...)
sessions (session_id, user_id, created_at, expires_at, ...)
nonces (nonce, created_at)
retention_state (key, value)
```

## Class Relationships

```
SmartRoadRepository (Protocol)
    ▲
    │ implements
    │
SQLiteRepository
    │
    ├── users: dict[str, User]
    ├── devices: dict[str, Device]
    ├── readings: list[Reading]
    ├── advisories: list[Advisory]
    ├── audit_events: list[AuditEvent]
    └── nonces: set[str]

SecurityPipelineService
    ├── repository: SmartRoadRepository
    ├── security: SecurityManager
    ├── auth_service: AuthenticationService
    ├── authz_service: AuthorizationService
    ├── traffic_engine: TrafficEngine
    ├── advisory_service: AdvisoryService
    └── audit_service: AuditService

TrafficEngine
    ├── repository: SmartRoadRepository
    └── strategy: TrafficStrategy (ThresholdStrategy)

AuthenticationService
    ├── repository: SmartRoadRepository
    ├── security: SecurityManager
    └── _user_sessions: dict[str, SessionData]
```

## Configuration

All settings via `app.core.config.Settings` (Pydantic BaseSettings):
- Environment variables with `SMARTROAD_` prefix
- Secrets: MASTER_KEY, DEVICE_HMAC_KEY, SESSION_SECRET
- Thresholds: speed, vehicle count, freshness window
- Retention: raw days (7), archived days (30)
- Weather: API URL, cache TTL, road coordinates

## Security Boundaries

```
┌─────────────────────────────────────────────────────────────┐
│                    Trusted Zone                             │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐       │
│  │  API     │ │  DB      │ │  Config  │ │  Keys    │       │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘       │
└──────────────────────────┬──────────────────────────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        ▼                  ▼                  ▼
┌───────────────┐  ┌───────────────┐  ┌───────────────┐
│  Device       │  │  Operator     │  │  Auditor      │
│  (Untrusted)  │  │  (Semi-trust) │  │  (Read-only)  │
└───────────────┘  └───────────────┘  └───────────────┘
```

Devices are untrusted - all input validated. Operators have road-scoped access. Auditors read-only.