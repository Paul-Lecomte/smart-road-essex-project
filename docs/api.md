# SmartRoad API Reference

## Base URL
```
http://localhost:8000/api/v1
```

## Authentication

### User Authentication
```
POST /auth/login
Content-Type: application/json

{
  "username": "admin",
  "password": "admin123"
}
```

Response:
```json
{
  "session_token": "abc123...",
  "user_id": "user_...",
  "username": "admin",
  "role": "admin",
  "assigned_roads": [],
  "expires_at": ""
}
```

Use session token in subsequent requests:
```
Authorization: Bearer <session_token>
```

### Device Authentication
Devices authenticate via headers on reading submission:
```
X-Device-ID: device_001
X-Timestamp: 2026-12-05T12:00:00Z
X-Nonce: abc123...
X-Signature: hmac_sha256_hex...
```

## Endpoints

### Authentication

#### POST /auth/login
Authenticate user and return session token.

**Request:**
```json
{
  "username": "string",
  "password": "string"
}
```

**Response (200):**
```json
{
  "session_token": "string",
  "user_id": "string",
  "username": "string",
  "role": "admin|operator|auditor",
  "assigned_roads": ["ROAD_A", "ROAD_B"],
  "expires_at": "ISO8601 or empty"
}
```

**Errors:** 401 Invalid credentials

#### POST /auth/logout
Invalidate current session.

**Headers:** `Authorization: Bearer <token>`

**Response:** 204 No Content

### Roads

#### GET /roads/{road_id}/advisory
Get current advisory for a road.

**Headers:** `Authorization: Bearer <token>`

**Path Parameters:** `road_id` (string) - e.g., ROAD_A, ROAD_B, ROAD_C

**Response (200):**
```json
{
  "advisory_id": "adv_...",
  "road_id": "ROAD_A",
  "status": "normal|congestion_review|incident|no_data",
  "message": "string",
  "average_speed": 45.2,
  "vehicle_count": 39,
  "created_at": "2026-12-05T12:00:00Z",
  "expires_at": "2026-12-05T12:05:00Z",
  "signature": "hex_string",
  "source_reading_ids": ["rdg_...", "rdg_..."],
  "is_expired": false
}
```

**Errors:** 401 Unauthorized, 403 Forbidden (road access), 404 Not Found

#### GET /roads/{road_id}/advisories
Get advisory history for a road.

**Query Parameters:**
- `limit` (int, default 100, max 1000)
- `offset` (int, default 0)

**Response (200):**
```json
{
  "advisories": [...],
  "total": 150,
  "limit": 100,
  "offset": 0
}
```

#### GET /roads/{road_id}
Get road details including latest readings.

**Response (200):**
```json
{
  "road_id": "ROAD_A",
  "name": "Road A",
  "coordinates": {"lat": 51.5074, "lon": -0.1278},
  "latest_advisory": {...},
  "latest_readings": [...],
  "device_count": 3
}
```

#### GET /roads/{road_id}/readings
Get recent readings for a road.

**Query Parameters:**
- `limit` (int, default 100, max 1000)
- `offset` (int, default 0)
- `device_type` (string, optional): camera|speed_sensor|traffic_light

**Response (200):**
```json
{
  "readings": [
    {
      "reading_id": "rdg_...",
      "device_id": "device_001",
      "device_type": "camera",
      "road_id": "ROAD_A",
      "timestamp": "2026-12-05T12:00:00Z",
      "vehicle_count": 45,
      "occupancy_percentage": 65.2
    }
  ],
  "total": 500,
  "limit": 100,
  "offset": 0
}
```

### Devices

#### POST /readings
Submit sensor reading (device authentication required).

**Headers:**
```
X-Device-ID: device_001
X-Timestamp: 2026-12-05T12:00:00Z
X-Nonce: unique_nonce
X-Signature: hmac_sha256(payload, device_secret)
Content-Type: application/json
```

**Request (Camera):**
```json
{
  "device_type": "camera",
  "payload": {
    "vehicle_count": 45,
    "occupancy_percentage": 65.2
  }
}
```

**Request (Speed Sensor):**
```json
{
  "device_type": "speed_sensor",
  "payload": {
    "average_speed_kmh": 42.5,
    "vehicle_count": 38
  }
}
```

**Request (Traffic Light):**
```json
{
  "device_type": "traffic_light",
  "payload": {
    "signal_phase": "green",
    "queue_length": 12
  }
}
```

**Response (200):**
```json
{
  "reading_id": "rdg_...",
  "advisory_id": "adv_...",
  "status": "accepted"
}
```

**Errors:**
- 400: Invalid payload, missing headers
- 401: Unknown device, invalid signature, expired timestamp, replay attack
- 403: Device not authorized for road, device revoked/inactive
- 413: Payload too large
- 429: Rate limit exceeded

#### GET /devices (Admin only)
List all devices.

**Headers:** `Authorization: Bearer <admin_token>`

**Response (200):**
```json
{
  "devices": [
    {
      "device_id": "device_001",
      "device_type": "camera",
      "road_id": "ROAD_A",
      "status": "active",
      "last_seen": "2026-12-05T12:00:00Z",
      "registered_at": "2026-12-01T10:00:00Z"
    }
  ],
  "total": 10
}
```

#### POST /devices (Admin only)
Register new device.

**Request:**
```json
{
  "device_id": "device_002",
  "device_type": "speed_sensor",
  "road_id": "ROAD_B"
}
```

**Response (201):**
```json
{
  "device_id": "device_002",
  "device_type": "speed_sensor",
  "road_id": "ROAD_B",
  "status": "active",
  "secret_key": "base64_encoded_secret",
  "registered_at": "2026-12-05T12:00:00Z"
}
```

#### DELETE /devices/{device_id} (Admin only)
Revoke device.

#### POST /devices/{device_id}/rotate-key (Admin only)
Rotate device secret key.

#### PATCH /devices/{device_id}/status (Admin only)
Change device status.

**Request:**
```json
{
  "status": "inactive"
}
```

### Users (Admin only)

#### GET /users
List all users.

#### POST /users
Create new user.

**Request:**
```json
{
  "username": "operator1",
  "password": "secure_password",
  "role": "operator",
  "assigned_roads": ["ROAD_A"]
}
```

#### PATCH /users/{user_id}
Update user role, status, or roads.

#### POST /users/{user_id}/reset-password
Reset user password.

#### DELETE /users/{user_id}
Delete user.

### Audit (Admin/Auditor)

#### GET /audit/events
Get audit events.

**Query Parameters:**
- `limit` (int, default 100, max 1000)
- `offset` (int, default 0)
- `event_type` (string, optional)
- `severity` (string, optional): info|warning|error|critical
- `actor_id` (string, optional)
- `road_id` (string, optional)
- `start_time` (ISO8601, optional)
- `end_time` (ISO8601, optional)

#### GET /audit/events/{event_id}
Get specific audit event.

### GDPR (Admin only)

#### GET /gdpr/export/{user_id}
Export user data (Art. 15).

**Response (200):**
```json
{
  "user": {
    "user_id": "user_...",
    "username": "operator1",
    "role": "operator",
    "status": "active",
    "assigned_roads": ["ROAD_A"],
    "created_at": "2026-12-01T10:00:00Z",
    "last_login": "2026-12-05T12:00:00Z"
  },
  "exported_at": "2026-12-05T12:00:00Z"
}
```

#### DELETE /gdpr/delete/{user_id}
Delete user data (Art. 17).

**Query Parameters:** `confirm=true` (required)

#### GET /gdpr/retention/stats
Get retention statistics.

### System

#### GET /system/status
System health and status overview.

#### POST /system/retention/run
Run retention job manually.

#### POST /system/sessions/purge
Purge expired sessions.

### Weather

#### GET /weather/{road_id}
Get current weather for road.

**Response (200):**
```json
{
  "temperature": 15.5,
  "wind_speed": 8.2,
  "weather_code": 3,
  "condition": "Overcast",
  "last_updated": "2026-12-05T12:00:00Z",
  "hourly_forecast": [...]
}
```

## Error Responses

All errors follow consistent format:
```json
{
  "detail": "Human-readable error message"
}
```

### HTTP Status Codes
| Code | Meaning |
|------|---------|
| 200 | Success |
| 201 | Created |
| 204 | No Content |
| 400 | Bad Request |
| 401 | Unauthorized |
| 403 | Forbidden |
| 404 | Not Found |
| 413 | Payload Too Large |
| 422 | Validation Error |
| 429 | Too Many Requests |
| 500 | Internal Server Error |

## Rate Limiting

- Default: 60 requests/minute per device/IP
- Exceeding returns 429 with `Retry-After` header
- Configured via `SMARTROAD_RATE_LIMIT_REQUESTS` and `SMARTROAD_RATE_LIMIT_WINDOW`

## Payload Size Limits

- Default max: 10 KB
- Configured via `SMARTROAD_MAX_REQUEST_SIZE`
- Exceeding returns 413

## OpenAPI Documentation

Interactive docs available at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`