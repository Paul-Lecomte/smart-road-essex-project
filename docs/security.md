# SmartRoad Security Documentation

## Threat Model

### Assets
| Asset | Classification | Impact if Compromised |
|-------|----------------|----------------------|
| Device secret keys | Critical | Device impersonation, forged readings |
| Master encryption key | Critical | Reading decryption, data confidentiality |
| User credentials | High | Unauthorized access, privilege escalation |
| Traffic advisories | Medium | Misinformation, operational disruption |
| Audit logs | High | Cover-up of attacks, compliance violation |
| Personal data (GDPR) | High | Legal penalties, privacy violation |

### Threat Actors
1. **External Attacker**: Network-based, no credentials
2. **Compromised Device**: Valid credentials, malicious payload
3. **Insider (Operator)**: Valid auth, exceeds permissions
4. **Malicious Admin**: Full access, intentional sabotage

### Attack Surface

```
┌─────────────────────────────────────────────────────────────────┐
│                    Attack Surface                               │
├─────────────────────────────────────────────────────────────────┤
│  1. POST /api/v1/readings (Device-facing, unauthenticated)     │
│     - Payload injection, signature forgery, replay             │
│                                                                 │
│  2. POST /api/v1/auth/login (User-facing)                      │
│     - Brute force, credential stuffing                         │
│                                                                 │
│  3. GET /api/v1/* (Authenticated user endpoints)               │
│     - Privilege escalation, IDOR, data exfiltration            │
│                                                                 │
│  4. GET /api/v1/weather/{road_id} (Public)                     │
│     - SSRF via coordinate injection (mitigated)                │
│                                                                 │
│  5. Database (SQLite file)                                     │
│     - File read/write, backup theft                            │
└─────────────────────────────────────────────────────────────────┘
```

## Defense in Depth Layers

### Layer 1: Transport Security
- **Request Size Limit**: 10 KB default (configurable)
- **Rate Limiting**: 60 req/min per device/IP (in-memory + per-device)
- **CORS**: Restricted origins in production
- **Security Headers**: Via FastAPI/Starlette middleware

### Layer 2: Device Authentication
```
Device Registration:
  Admin generates device → Creates secret_key (32 bytes, base64)
  Device stores secret_key securely

Reading Submission:
  1. Device creates canonical payload JSON
  2. Adds timestamp (ISO8601 UTC) and nonce (random 32 bytes)
  3. Computes HMAC-SHA256(payload + timestamp + nonce, secret_key)
  4. Sends: X-Device-ID, X-Timestamp, X-Nonce, X-Signature, payload

Server Verification:
  1. Lookup device by X-Device-ID
  2. Check device.status == ACTIVE
  3. Verify device.road_id matches target road
  4. Check timestamp within ±30s window
  5. Check nonce not in used_nonces set (atomic check-and-store)
  6. Verify HMAC with device.secret_key
  7. Validate payload against device-type Pydantic schema
```

**Key Properties:**
- Per-device secrets (compromise isolates to single device)
- Nonce replay protection (memory + persistent)
- Timestamp freshness window (prevents delayed replay)
- Constant-time HMAC comparison

### Layer 3: Road Authorization
- Devices bound to single `road_id` at registration
- Reading road_id must match device.road_id
- Users have `assigned_roads` (frozenset)
- Operators: read/write assigned roads only
- Admins: all roads
- Auditors: read-only audit events

### Layer 4: Payload Validation
Pydantic schemas per device type with strict bounds:

| Device Type | Field | Constraints |
|-------------|-------|-------------|
| Camera | vehicle_count | 0-1000 |
| Camera | occupancy_percentage | 0.0-100.0 |
| Speed Sensor | average_speed_kmh | 0.0-200.0 |
| Speed Sensor | vehicle_count | 0-1000 |
| Traffic Light | signal_phase | red/amber/green |
| Traffic Light | queue_length | 0-500 |

Rejection creates `READING_REJECTED` audit event with severity mapping.

### Layer 5: Data Encryption
- **Algorithm**: Fernet (AES-128-GCM + HMAC-SHA256)
- **Key**: MASTER_KEY (32 bytes, base64, from env)
- **Scope**: Reading.payload encrypted at rest
- **Key Rotation**: Not implemented (prototype limitation)

### Layer 6: Audit Logging
Every security-relevant event logged with:
- Event type (enum, 30+ types)
- Severity: INFO/WARNING/ERROR/CRITICAL
- Actor (user/device), timestamp, road, device
- Metadata (key-value, sensitive fields filtered)
- Immutable append-only

**Severity Mapping:**
| Event | Severity |
|-------|----------|
| Replay attack | CRITICAL |
| Invalid signature | WARNING |
| Auth failure | WARNING |
| Permission denied | WARNING |
| Validation error | INFO |
| Config change | INFO |
| Data export | INFO |
| Data deletion | WARNING |

### Layer 7: Session Management
- **User sessions**: Secure random tokens, 1hr expiry, in-memory store
- **Device sessions**: Stateless (HMAC per request)
- **Cleanup**: Background purge of expired sessions

## Cryptographic Details

### Keys
| Key | Purpose | Length | Source |
|-----|---------|--------|--------|
| MASTER_KEY | Fernet encryption | 32 bytes | Env: SMARTROAD_MASTER_KEY |
| DEVICE_HMAC_KEY | Device HMAC (fallback) | 32 bytes | Env: SMARTROAD_DEVICE_HMAC_KEY |
| SESSION_SECRET | Session token signing | 32 bytes | Env: SMARTROAD_SESSION_SECRET |
| ADVISORY_SIGNING_KEY | Advisory HMAC | 32 bytes | Derived from MASTER_KEY |

### Algorithms
| Operation | Algorithm | Library |
|-----------|-----------|---------|
| Password hashing | bcrypt (cost=12) | passlib |
| Symmetric encryption | Fernet (AES-128-GCM) | cryptography |
| HMAC | HMAC-SHA256 | hmac/hashlib |
| Token generation | secrets.token_urlsafe | secrets |
| Nonce generation | secrets.token_bytes(32) | secrets |

### Advisory Signing
```python
def canonicalize(advisory):
    """Deterministic field ordering for signature verification."""
    fields = [
        advisory.advisory_id,
        advisory.road_id,
        advisory.status.value,
        advisory.message or "",
        str(advisory.average_speed) if advisory.average_speed else "",
        str(advisory.vehicle_count) if advisory.vehicle_count else "",
        advisory.created_at.isoformat(),
        advisory.expires_at.isoformat(),
        ",".join(sorted(advisory.source_reading_ids or []))
    ]
    return "|".join(fields)

signature = hmac_sha256(canonicalize(advisory), ADVISORY_SIGNING_KEY)
```

## Security Test Coverage (Plan.md §13.2)

| Scenario | Test | Result |
|----------|------|--------|
| Forged device identity | `test_unknown_device_rejected`, `test_mismatched_device_id_rejected` | ✅ Pass |
| Invalid HMAC | `test_invalid_signature_rejected` | ✅ Pass |
| Replayed nonce | `test_replay_attack_rejected` | ✅ Pass |
| Expired timestamp | `test_expired_timestamp_rejected` | ✅ Pass |
| Revoked device | `test_revoked_device_rejected` | ✅ Pass |
| Unauthorized road | `test_wrong_road_rejected` | ✅ Pass |
| Negative vehicle count | `test_negative_vehicle_count_rejected` | ✅ Pass |
| Implausible speed | `test_implausible_speed_rejected`, `test_negative_speed_rejected` | ✅ Pass |
| Excessive request size | `test_payload_too_large_rejected` | ✅ Pass |
| Excessive request rate | Rate limiting in pipeline (integration) | ⚠️ Manual |
| Unauthorized audit access | RBAC tests, dashboard auth | ✅ Pass |

## GDPR Compliance

### Article 15 - Right of Access
```
GET /api/v1/gdpr/export/{user_id}
Returns: All user data, assigned roads, login history
Audit: DATA_EXPORTED event logged
```

### Article 17 - Right to Erasure
```
DELETE /api/v1/gdpr/delete/{user_id}?confirm=true
Returns: Success/failure
Audit: DATA_DELETED event logged BEFORE deletion
Cascade: User, sessions, audit events (as actor)
```

### Retention Policy
| Data Type | Retention | Action |
|-----------|-----------|--------|
| Raw readings | 7 days | Archive to summaries |
| Archived summaries | 30 days | Delete |
| Audit events | Indefinite | Manual purge |
| Sessions | 1 hour | Auto-cleanup |
| User data | Until deletion | GDPR request |

## Known Vulnerabilities (Prototype)

1. **No TLS/HTTPS**: Plaintext transmission in development
2. **In-memory nonce store**: Lost on restart (mitigated by DB persistence)
3. **No key rotation**: MASTER_KEY static
4. **SQLite file permissions**: OS-level only
5. **Rate limiting in-memory**: Not distributed
6. **No HSM**: Keys in environment variables
7. **Single database**: No replication/backup automation

## Production Hardening Checklist

- [ ] Deploy behind TLS termination (nginx/Traefik)
- [ ] Use HSM or cloud KMS for MASTER_KEY
- [ ] Implement automated key rotation (90 days)
- [ ] Replace SQLite with PostgreSQL + replication
- [ ] Distributed rate limiting (Redis)
- [ ] WAF for API protection
- [ ] SIEM integration for audit events
- [ ] Automated backup encryption
- [ ] Penetration testing
- [ ] Security code review
- [ ] Dependency scanning (bandit, safety)
- [ ] Incident response plan