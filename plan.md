# SmartRoad --- Secure Traffic Advisory Dashboard

> **Project implementation roadmap and technical development plan**\
> Team Global Coders · Python · Streamlit · FastAPI · SQLite

## 1. Project overview

SmartRoad is a secure traffic advisory dashboard for **three simulated
road sections**. Registered devices submit aggregate traffic
observations to a central Python service. The service validates the
observations, evaluates road conditions and generates advisory-only
decisions. Staff access the information through a Streamlit dashboard or
a command-line interface (CLI).

SmartRoad is an **advisory-only prototype**. It does not control real
roads, traffic signals or vehicles, and it does not predict traffic
conditions. All traffic readings used in the prototype are synthetic.

### 1.1 Core objectives

-   Receive observations from registered, simulated traffic devices.
-   Authenticate users and devices and enforce role-based access control
    (RBAC).
-   Validate, authenticate and securely store sensor readings.
-   Evaluate traffic conditions using a replaceable Strategy Pattern
    implementation.
-   Generate road-level traffic advisories.
-   Provide a Streamlit dashboard and a terminal-compatible CLI.
-   Monitor security events and apply data-retention controls.
-   Retrieve contextual weather information through the Open-Meteo API.
-   Verify functionality with automated unit, integration and security
    tests.

### 1.2 Technology choices

  -----------------------------------------------------------------------
  Area                                Technology
  ----------------------------------- -----------------------------------
  Programming language                Python

  Application architecture            Object-oriented, modular services

  Dashboard                           Streamlit

  Backend API                         FastAPI

  Database                            SQLite

  Database access                     SQLAlchemy or parameterised SQLite
                                      queries

  Reading encryption                  Fernet (`cryptography`)

  Password hashing                    bcrypt

  Request validation                  Pydantic

  Charts                              Plotly

  Weather                             Open-Meteo REST API

  Testing                             pytest and pytest-cov

  Configuration                       Environment variables and `.env`
                                      for local development
  -----------------------------------------------------------------------

FastAPI is the recommended service layer for the proposed versioned REST
API. Streamlit and the CLI should act as clients of that service.
Neither interface should communicate directly with sensors or bypass
backend authorisation.

------------------------------------------------------------------------

## 2. Scope, assumptions and system boundaries

### 2.1 Simulated roads

The prototype monitors three roads:

-   Road A
-   Road B
-   Road C

Registered sensors provide aggregate speed and vehicle-count
observations. All readings are synthetic.

### 2.2 Device types

**Camera simulator**

-   Device identifier.
-   Assigned road.
-   Timestamp.
-   Vehicle count calculated by the camera.

The prototype does not receive or store photographs or number plates.

**Speed sensor simulator**

-   Device identifier.
-   Assigned road.
-   Timestamp.
-   Average speed.
-   Vehicle count per interval.

**Smart traffic-light simulator**

-   Device identifier.
-   Junction or road reference.
-   Signal phase.
-   Fault status.
-   Timestamp.

Traffic lights may receive advisory information, but SmartRoad must
never change their signal phase or timing. Their own controller remains
responsible for signal operation.

**Connected cars**

Connected cars are receive-only in this design. They send no
observations to SmartRoad and may receive a signed, road-level advisory.

### 2.3 System boundaries

-   Devices communicate with the Python service.
-   The Streamlit dashboard and CLI communicate with the service.
-   The service enforces authentication, authorisation and business
    rules.
-   The repository persists application data.
-   The weather adapter is separate and non-critical.
-   No real road infrastructure, cameras, traffic lights or vehicles are
    controlled.

### 2.4 Assumptions requiring validation

-   An administrator registers staff and devices.
-   Only registered, active devices may submit readings.
-   Devices are restricted to their assigned roads.
-   The prototype uses synthetic data.
-   Congestion thresholds are illustrative and are not validated
    traffic-engineering standards.
-   The transcript assumes an EU public-task lawful basis; this must be
    legally validated for any actual deployment and jurisdiction.

------------------------------------------------------------------------

## 3. Target architecture and data flow

### 3.1 Logical components

  -----------------------------------------------------------------------
  Component                           Responsibility
  ----------------------------------- -----------------------------------
  Device simulators                   Create synthetic camera,
                                      speed-sensor and traffic-light
                                      observations

  API                                 Receive requests and expose
                                      authorised application operations

  Authentication service              Authenticate staff and devices

  Authorisation service               Enforce roles, permissions and road
                                      assignments

  Security pipeline                   Check freshness, nonces, signatures
                                      and payload validity

  Traffic engine                      Select trusted readings and
                                      evaluate road conditions

  Advisory service                    Create and sign road-level
                                      advisories

  Repository                          Persist users, devices, readings,
                                      advisories and events

  Dashboard                           Display road status, analytics,
                                      devices and events

  CLI                                 Provide authorised terminal access

  Weather adapter                     Retrieve contextual weather from
                                      Open-Meteo

  Retention service                   Archive and delete data according
                                      to policy
  -----------------------------------------------------------------------

### 3.2 Sensor-to-advisory processing sequence

Every device message should pass through the following stages, in order:

1.  **Transport security:** HTTPS for deployment, preferring TLS 1.3;
    enforce request-size and rate limits.
2.  **Device authentication:** Verify that the device is registered,
    active and not revoked.
3.  **Authorisation:** Verify the device's role/identity and assigned
    road.
4.  **Freshness and replay checks:** Validate the timestamp and
    atomically reject reused nonces.
5.  **Signature verification:** Verify the per-device HMAC-SHA-256
    signature using constant-time comparison.
6.  **Payload validation:** Validate schema, data types, bounds, content
    type and unexpected fields.
7.  **Processing:** Encrypt and persist the accepted reading, then
    record a separate audit event.

Failures must be rejected before normal traffic processing. Do not store
rejected payloads as accepted traffic readings.

### 3.3 Architecture rule

The dashboard and CLI must not implement their own traffic calculations
or permission decisions. They request information and display the
response from the service. The backend remains the authority for
permissions and business logic.

------------------------------------------------------------------------

## 4. Recommended repository structure

``` text
smartroad/
│
├── app/
│   ├── main.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   └── security.py
│   │
│   ├── models/
│   │   ├── user.py
│   │   ├── device.py
│   │   ├── road.py
│   │   ├── reading.py
│   │   └── advisory.py
│   │
│   ├── repositories/
│   │   ├── repository.py
│   │   └── sqlite_repository.py
│   │
│   ├── services/
│   │   ├── authentication.py
│   │   ├── device_service.py
│   │   ├── traffic_engine.py
│   │   ├── advisory_service.py
│   │   ├── audit_service.py
│   │   └── retention_service.py
│   │
│   ├── strategies/
│   │   ├── base.py
│   │   └── threshold_strategy.py
│   │
│   ├── api/
│   │   ├── routes/
│   │   ├── middleware.py
│   │   └── schemas.py
│   │
│   ├── dashboard/
│   │   ├── pages/
│   │   └── components/
│   │
│   ├── cli/
│   │   └── commands.py
│   │
│   └── integrations/
│       └── weather.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/
│   └── fixtures/
│
├── scripts/
│   ├── seed_database.py
│   └── simulate_sensors.py
│
├── data/
│   └── .gitkeep
│
├── docs/
│   ├── architecture.md
│   ├── api.md
│   ├── security.md
│   ├── testing.md
│   └── limitations.md
│
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

The structure is a recommended target. Existing working prototype files
should be inspected and reused where appropriate rather than rewritten
without reason.

------------------------------------------------------------------------

# 5. Phased implementation plan

Implement the project incrementally. Each phase should produce a
testable result before the next phase begins.

## Phase 1 --- Project setup and requirements

**Objective:** Establish the development environment, repository
structure and configuration.

### Steps

1.  Create or inspect the `smartroad` repository.
2.  Create a Python virtual environment.
3.  Create the modular directory structure.
4.  Install the initial dependencies.
5.  Add `.gitignore` entries for virtual environments, local databases,
    `.env` files, secrets, caches and generated files.
6.  Create `.env.example` with variable names and safe placeholders
    only.
7.  Implement `app/core/config.py` to load and validate configuration.
8.  Define database location, encryption-key configuration, freshness
    window, request limits, rate limits, retention periods and weather
    settings.
9.  Write the functional and security requirements in
    `docs/architecture.md` or a requirements document.
10. Verify that the application can start with development
    configuration.

### Initial dependencies

``` bash
pip install streamlit fastapi uvicorn sqlalchemy
pip install cryptography bcrypt pydantic httpx
pip install pandas plotly python-dotenv
pip install pytest pytest-cov
```

### Completion criteria

-   Dependencies install successfully.
-   The application starts.
-   Configuration loads correctly.
-   The project has a clear modular structure.
-   No secrets are committed to version control.

## Phase 2 --- Data models and object-oriented architecture

**Objective:** Represent the main SmartRoad entities using
object-oriented Python.

### Required classes

  -----------------------------------------------------------------------
  Class                               Responsibility
  ----------------------------------- -----------------------------------
  `User`                              Staff account, password hash, role
                                      and active state

  `Device`                            Registered sensor identity, type,
                                      road assignment and status

  `Road`                              One monitored road and its
                                      associated devices

  `Reading`                           A validated sensor observation

  `Advisory`                          A road-level traffic recommendation

  `AuditEvent`                        A security or administrative event
  -----------------------------------------------------------------------

### Steps

1.  Implement each model in its own module.
2.  Define constructors, attributes and appropriate validation.
3.  Define device types for cameras, speed sensors and traffic lights.
4.  Represent optional fields explicitly according to sensor type.
5.  Define relationships: a road has devices and readings; a device
    produces readings; a road has advisories; users perform auditable
    actions.
6.  Keep models independent of Streamlit and CLI code.
7.  Add unit tests for model construction and invalid values.
8.  Create or update the UML class diagram to reflect the implemented
    classes and relationships.

### Reading envelope

A reading message should include the relevant observation fields plus a
security envelope. For example:

``` json
{
  "reading_id": "reading_001",
  "device_id": "device_001",
  "road_id": "ROAD_A",
  "timestamp": "2026-11-30T10:00:00Z",
  "reading_type": "speed_sensor",
  "vehicle_count": 42,
  "average_speed": 35,
  "nonce": "unique-random-value",
  "signature": "hmac-signature"
}
```

The exact schema should be defined and validated. Fields that do not
apply to a device type should be optional or excluded according to that
schema. The signature and nonce are security-envelope fields, not
traffic observations.

### Completion criteria

-   All primary models can be instantiated independently.
-   Model relationships are documented.
-   Invalid model data is rejected.
-   The UML diagram matches the implementation.

## Phase 3 --- Repository and SQLite database

**Objective:** Implement persistent data management and the three
required data structures.

The project specifically requires a **dictionary, list and set**. Each
must have a meaningful responsibility.

### 3.1 Dictionary --- users

Use a dictionary for efficient in-memory user lookup.

``` python
users = {
    "user_001": {
        "username": "admin",
        "password_hash": "...",
        "role": "admin",
        "active": True
    }
}
```

**Strengths** - Fast lookup by user ID. - Straightforward account
management. - Efficient role retrieval.

**Weaknesses** - Uses memory as the number of users grows. - In-memory
changes disappear on restart unless persisted. - Concurrent updates
require careful management.

### 3.2 List --- audit events

Use a list to maintain an ordered in-memory collection of audit events.

``` python
events = [
    {
        "event_id": "event_001",
        "event_type": "LOGIN_SUCCESS",
        "timestamp": "...",
        "actor_id": "user_001"
    }
]
```

**Strengths** - Maintains event order. - Easy to iterate through. -
Suitable for chronological processing.

**Weaknesses** - Searching may require scanning the list. - Removing old
entries requires filtering. - Large histories should not remain entirely
in memory.

### 3.3 Set --- revoked devices

Use a set to manage revoked device identifiers.

``` python
revoked_devices = {
    "device_004",
    "device_008"
}
```

**Strengths** - Fast membership checks. - Prevents duplicate
identifiers. - Simple revocation checks.

**Weaknesses** - Does not preserve order. - Cannot store duplicate
identifiers. - Must be persisted to survive restarts.

### 3.4 SQLite persistence

Create tables for:

  Table               Purpose
  ------------------- ----------------------------------------------
  `users`             Staff accounts and password hashes
  `roads`             Three monitored roads
  `devices`           Registered devices and protected credentials
  `readings`          Encrypted sensor readings
  `advisories`        Generated road-level advisories
  `audit_events`      Security and administrative history
  `revoked_devices`   Revoked device identifiers
  `used_nonces`       Replay-prevention records

The dictionary, list and set are logical in-memory repository structures
backed by SQLite. Load their state from persistent storage on startup
and persist changes transactionally. SQLite remains the durable source
of truth.

### 3.5 Repository methods

Implement a repository abstraction with methods such as:

``` python
class SmartRoadRepository:
    def add_user(self, user):
        ...

    def get_user(self, user_id):
        ...

    def register_device(self, device):
        ...

    def revoke_device(self, device_id):
        ...

    def save_reading(self, reading):
        ...

    def get_road_readings(self, road_id):
        ...

    def add_event(self, event):
        ...
```

Use parameterised SQL queries and transactions.

### 3.6 Reading encryption

Encrypt readings with Fernet before inserting them into SQLite.

``` python
from cryptography.fernet import Fernet

key = Fernet.generate_key()
cipher = Fernet(key)

encrypted = cipher.encrypt(b'{"speed": 35, "vehicles": 42}')
decrypted = cipher.decrypt(encrypted)
```

This is a mechanism example, not production key management. Generate or
provision the key securely once, store it outside source control and
load it from protected configuration. Do not generate a new key on every
application start.

### Completion criteria

-   Dictionary, list and set are implemented and documented.
-   Their state survives application restarts.
-   Readings are encrypted before database insertion.
-   Database changes use transactions.
-   Revoked devices remain revoked after restart.

## Phase 4 --- User authentication, device authentication and RBAC

**Objective:** Ensure only authorised staff and registered devices can
interact with SmartRoad.

### 4.1 User authentication

Implement:

1.  Administrator-created staff accounts.
2.  Login and password verification.
3.  Secure password hashing using bcrypt.
4.  Account activation and deactivation.
5.  Logout.
6.  Session expiration.
7.  Generic authentication errors that do not reveal whether a username
    exists.

Never store plaintext passwords.

### 4.2 Roles

  Role       Permissions
  ---------- -------------------------------------
  Admin      Full management and configuration
  Operator   Access to assigned roads
  Auditor    Read-only access to security events

### 4.3 Central permission checks

Implement a central authorisation service. Example permission names
include:

-   `view_roads`
-   `view_readings`
-   `view_advisories`
-   `manage_devices`
-   `view_events`
-   `manage_users`

An operator must additionally be restricted to assigned roads. An
auditor must remain read-only. The backend must enforce permissions on
every protected operation; hiding a dashboard control is not sufficient.

### 4.4 Device registration and authentication

Each registered device should have:

-   Unique device ID.
-   Device type.
-   Assigned road or authorised road set.
-   Active/revoked status.
-   Per-device secret key.
-   Registration and key-rotation metadata.

Protect device secrets. Never expose them in dashboard pages, logs,
source control or API responses.

### 4.5 Required permission tests

-   Operator attempts to access an unassigned road.
-   Auditor attempts to register or revoke a device.
-   Inactive user attempts to log in.
-   Revoked device attempts to submit a reading.
-   Administrator accesses all three roads.

### Completion criteria

User and device authentication work independently. Permissions are
enforced by the backend and covered by tests.

## Phase 5 --- Secure sensor communication

**Objective:** Implement the seven-stage sensor-to-service security
pipeline.

### Step 1: Transport security

-   Use HTTPS for deployment.
-   Prefer TLS 1.3.
-   Apply request-size limits.
-   Apply rate limits.
-   Keep local development configuration distinct from deployment
    configuration.

### Step 2: Device authentication

Verify that the device exists, is active, has valid credentials and has
not been revoked.

### Step 3: Road authorisation

Verify the road assignment using trusted server-side device data. Do not
trust a road identifier merely because the device supplied it in the
request.

### Step 4: Timestamp and nonce checks

Every message must include a timestamp and unique nonce.

Reject: - Messages outside the configured freshness window. - Previously
used nonces. - Invalid timestamps.

Nonce validation and insertion must be atomic to prevent concurrent
replay attempts.

### Step 5: HMAC-SHA-256 verification

Each device has a unique secret key. The device signs a canonical
representation of its message; the server independently calculates and
verifies the signature.

``` python
import hmac
import hashlib

def generate_signature(payload: bytes, secret: bytes) -> str:
    return hmac.new(
        secret,
        payload,
        hashlib.sha256
    ).hexdigest()
```

Use deterministic canonicalisation and constant-time signature
comparison. Implement key rotation and revocation. Store secrets in
protected configuration or a suitable secret-management system.

### Step 6: Payload validation

Validate: - Required fields and data types. - Sensor-specific schemas. -
Numeric bounds. - Valid device and road identifiers. - Maximum vehicle
counts. - Content type. - Unexpected fields.

Examples of invalid inputs include negative vehicle counts and
implausible speeds such as 500 km/h. Final bounds must be explicitly
defined and documented.

### Step 7: Processing and audit

Only after all checks succeed:

1.  Encrypt the accepted reading.
2.  Persist it to SQLite.
3.  Record a separate audit event.
4.  Return a success response.

Rejected requests must not enter normal traffic processing.

### Completion criteria

Forged, replayed, unauthorised, revoked and malformed requests are
rejected. The processing order is verified by tests.

## Phase 6 --- Traffic processing engine

**Objective:** Analyse recent, validated sensor observations and
determine each road's status.

### 6.1 Select reliable readings

For each road:

1.  Retrieve readings from authorised devices.
2.  Exclude expired or untrusted readings.
3.  Exclude readings from revoked devices.
4.  Select the latest reliable reading from each sensor.
5.  Ensure repeated readings from one sensor are not counted twice.

### 6.2 Implement the stated thresholds

The poster and transcript specify:

-   Congestion review if average sensor-reported speed is **below 20
    km/h**.
-   Congestion review if combined latest sensor counts are **at least 80
    vehicles**.
-   If no recent trusted data exists, return **NO_DATA**, rather than
    claiming the road is normal.

The source documents do not fully define how readings from different
sensor types should be combined into one road-wide average speed. Before
implementation, document an explicit aggregation policy. Do not silently
average incompatible measurements.

Overlapping sensors can still affect count accuracy. This limitation
must be documented and tested.

### 6.3 Strategy Pattern

Define an abstract traffic strategy:

``` python
from abc import ABC, abstractmethod

class TrafficStrategy(ABC):
    @abstractmethod
    def evaluate(self, road_data):
        pass
```

Implement the initial threshold strategy:

``` python
class ThresholdStrategy(TrafficStrategy):
    def evaluate(self, road_data):
        if not road_data:
            return "NO_DATA"

        if road_data.average_speed < 20:
            return "CONGESTION_REVIEW"

        if road_data.vehicle_count >= 80:
            return "CONGESTION_REVIEW"

        return "NORMAL"
```

This is illustrative decision logic. The complete implementation must
also handle freshness, sensor aggregation, data quality and missing
values.

### 6.4 Keep the engine independent

The traffic engine must not depend on Streamlit, FastAPI request objects
or CLI output. It accepts validated domain data and returns a structured
result.

### Completion criteria

-   The engine evaluates all three roads.
-   Only recent trusted data is used.
-   Repeated readings from one sensor are not double-counted.
-   Threshold behaviour is tested.
-   The Strategy Pattern permits a different strategy without
    redesigning authentication, storage or interfaces.

## Phase 7 --- Advisory generation

**Objective:** Convert traffic-engine results into structured,
road-level advisories.

### 7.1 Advisory statuses

  Status                Meaning
  --------------------- ------------------------------------------------
  `NORMAL`              No illustrative congestion threshold triggered
  `CONGESTION_REVIEW`   At least one congestion condition triggered
  `NO_DATA`             No recent trusted observations are available

### 7.2 Advisory structure

An advisory may contain:

``` json
{
  "advisory_id": "advisory_001",
  "road_id": "ROAD_A",
  "status": "CONGESTION_REVIEW",
  "message": "Traffic conditions require review.",
  "average_speed": 13,
  "vehicle_count": 113,
  "created_at": "...",
  "expires_at": "...",
  "signature": "..."
}
```

### 7.3 Signing and freshness

Implement: - HMAC signing of advisory responses. - Signature
verification by intended recipients. - Expiration and freshness
checks. - Replay protection for advisory consumers. - Road-level
addressing rather than individual vehicle addressing.

### 7.4 Advisory-only boundary

SmartRoad must never issue commands that change traffic-light phases,
signal timings, vehicle steering, vehicle speed or road infrastructure.

### Completion criteria

Each road produces a correctly structured, appropriately signed
advisory. Stale advisories can be rejected by consumers.

## Phase 8 --- REST API

**Objective:** Expose SmartRoad functionality through a versioned API.

Base path: `/api/v1`

### 8.1 Proposed endpoint contract

  Method     Endpoint                       Intended access
  ---------- ------------------------------ ---------------------------------------
  `POST`     `/devices/readings`            Registered device; assigned road only
  `GET`      `/roads/{road_id}/advisory`    Permitted user/device
  `GET`      `/roads/{road_id}/readings`    Authorised operator
  `GET`      `/admin/events`                Admin/auditor
  `POST`     `/admin/devices`               Admin
  `DELETE`   `/admin/devices/{device_id}`   Admin

Every administrative action must be audited. Event listings should be
paginated and exclude secrets.

### 8.2 Request schemas

Use Pydantic schemas for: - Camera readings. - Speed-sensor readings. -
Traffic-light observations. - Advisory responses. - Device
registration. - User authentication.

Validate input before business processing.

### 8.3 Central authorisation

Every protected endpoint must verify the authenticated identity and its
permissions. Operators must only access assigned roads. Auditors must
remain read-only.

### 8.4 Error handling

Use consistent responses, for example:

  HTTP status   Situation
  ------------- -----------------------------------------
  200           Successful retrieval
  201           Resource created
  400           Invalid request
  401           Authentication failure
  403           Permission denied
  404           Resource not found
  409           Replayed nonce or conflicting operation
  422           Schema validation failure
  429           Rate limit exceeded
  500           Internal service error

Return generic public errors and avoid leaking secrets or sensitive
implementation details.

### 8.5 API documentation

Use FastAPI's OpenAPI documentation. Document authentication, request
and response formats, error codes, permissions and example requests.

### Completion criteria

All proposed endpoints are implemented, permission-checked and
independently testable.

## Phase 9 --- Security monitoring and data retention

**Objective:** Implement the Security Centre and retention controls.

### 9.1 Audit events

Record events such as:

-   Successful and failed sign-ins.
-   Device registration and revocation.
-   Rejected device requests.
-   Replay attempts.
-   Permission failures.
-   Role changes.
-   Configuration changes.
-   Data exports and deletion operations.

### 9.2 Audit data protection

Never record passwords, authentication tokens, device secret keys,
secret key material or unnecessary raw traffic payloads. Restrict event
access to administrators and auditors.

### 9.3 Retention policy

The stated prototype policy is:

  -----------------------------------------------------------------------
  Data age                            Action
  ----------------------------------- -----------------------------------
  First 7 days                        Retain encrypted raw readings for
                                      operational analysis

  After 7 days                        Archive raw readings into
                                      road-level summaries

  After 30 days archived              Delete archived data
  -----------------------------------------------------------------------

The retention service must use timestamps and a scheduled maintenance
process. Test boundary dates and ensure deletion is actually performed.

### 9.4 Maintenance operations

Provide operations for: - Exporting user data. - Deleting user data. -
Purging expired data.

Require appropriate permissions and confirmation for destructive CLI
operations. Record the action in the audit history without logging
sensitive content.

### 9.5 GDPR-aware design

Implement technical safeguards for data minimisation, access
restriction, defined retention, export/deletion mechanisms and
accountability.

The transcript assumes public task under GDPR Article 6(1)(e). That
lawful basis, applicable national law, data-subject rights processes,
backup handling and operational assurance require deployment governance
and legal validation.

### Completion criteria

Audit events are recorded and access-restricted. Archival and deletion
operations work and are covered by tests.

## Phase 10 --- Streamlit dashboard

**Objective:** Implement the dashboard demonstrated in the poster.

### 10.1 Login screen

Include username, password, login action, generic errors and session
management. Authenticate through the backend service.

### 10.2 Road overview

Display: - Number of monitored roads. - Number requiring review. -
Number normal. - Number with no-data status.

Show an individual card for each road, including its status, average
speed and vehicle count.

### 10.3 Road detail pages

Each road detail page should show: - Road name and current advisory. -
Average speed and vehicle count. - Sensor status. - Latest readings. -
Historical speed trends. - Historical vehicle counts.

### 10.4 Analytics

Use Plotly to provide: 1. Speed trends over time. 2. Vehicle-count
comparison between roads. 3. Traffic-status distribution. 4. Sensor
reading history.

### 10.5 Sensor simulation

Provide a form to: 1. Select a registered device. 2. Confirm its
assigned road. 3. Enter the appropriate speed and/or vehicle count. 4.
Submit a reading. 5. Display the processing result. 6. Refresh the
relevant road and advisory views.

The simulator must use the same secure service pipeline as a device. It
must not bypass authentication, signature verification, replay
protection or validation.

### 10.6 Security Centre

Display authorised views of: - Recent audit events. - Successful and
failed sign-ins. - Rejected sensor requests. - Device management. -
Revoked devices.

### 10.7 Weather panel

Display temperature, precipitation, condition and last successful
update.

### 10.8 Role-dependent navigation

  Page                Admin         Operator     Auditor
  ----------------- ------- ---------------- -----------
  Overview              Yes              Yes          No
  Road details          All   Assigned roads          No
  Devices               Yes               No          No
  Advisories            All   Assigned roads          No
  Security Centre       Yes               No   Read-only
  User management       Yes               No          No

The backend must enforce these restrictions even if a user manipulates
the interface.

### Completion criteria

The dashboard displays verified backend data, supports the sensor
demonstration and respects backend permissions.

## Phase 11 --- Command-line interface

**Objective:** Provide terminal access using the same authentication and
permissions as the dashboard.

### 11.1 Login

Use hidden password entry:

``` python
from getpass import getpass

username = input("Username: ")
password = getpass("Password: ")
```

### 11.2 Suggested commands

``` text
smartroad login
smartroad roads
smartroad road ROAD_A
smartroad advisory ROAD_A
smartroad readings ROAD_A
smartroad devices
smartroad events
smartroad export-user-data
smartroad delete-user-data
smartroad purge-expired-data
smartroad logout
```

Final command syntax may be adjusted during implementation.

### 11.3 CLI behaviour

-   Use consistent status labels.
-   Provide plain-language help.
-   Display generic errors.
-   Confirm changes and deletions.
-   Avoid printing secrets or sensitive data.
-   Enforce the same role and road permissions as the dashboard.

### Completion criteria

The CLI performs authorised operations through the service and does not
directly bypass application permissions or repository rules.

## Phase 12 --- Open-Meteo integration

**Objective:** Add contextual weather information through a separate
server-side adapter.

### 12.1 Adapter

Create `app/integrations/weather.py`.

It should: - Request weather data from Open-Meteo. - Send only relevant
road coordinates. - Parse and validate the response. - Handle timeouts
and API errors. - Cache responses appropriately. - Return structured
weather information.

### 12.2 Failure handling

Weather is non-critical. If Open-Meteo is unavailable: - The dashboard
continues working. - Traffic processing remains unaffected. - The
weather panel shows an unavailable/stale status. - An appropriate
monitoring event may be recorded.

### 12.3 Tests

Mock responses for successful requests, invalid responses, timeouts, API
errors and missing fields.

### Completion criteria

Weather works independently of the traffic engine and an outage cannot
affect congestion decisions.

## Phase 13 --- Testing and security verification

**Objective:** Verify application behaviour and security controls with
automated tests.

The presentation transcript reports that 16 backend tests previously
passed, covering credentials, replay, encryption, road isolation,
signatures, retention and mocked API replies. Re-run and inspect those
tests in the current codebase; do not assume they still pass after
changes. Reproduce and extend coverage as needed.

### 13.1 Unit tests

  Component        Test coverage
  ---------------- -----------------------------------------
  User             Password hashing and authentication
  Device           Registration, assignment and revocation
  Reading          Schema and range validation
  Repository       CRUD, persistence and transactions
  Encryption       Encryption/decryption and key handling
  Traffic engine   Threshold and aggregation logic
  Advisory         Correct status, signing and expiry
  Retention        Archival and deletion
  Weather          Mocked API responses

### 13.2 Security tests

  Attack or failure scenario   Expected result
  ---------------------------- -----------------
  Forged device identity       Reject
  Invalid HMAC                 Reject
  Replayed nonce               Reject
  Expired timestamp            Reject
  Revoked device               Reject
  Unauthorised road            Reject
  Negative vehicle count       Reject
  Implausible speed            Reject
  Excessive request size       Reject
  Excessive request rate       Rate-limit
  Unauthorised audit access    Reject

### 13.3 Integration tests

Test the complete flow:

``` text
Device simulator
      |
      v
Versioned API
      |
      v
Device authentication
      |
      v
Road authorisation
      |
      v
Timestamp and nonce checks
      |
      v
HMAC verification
      |
      v
Payload validation
      |
      v
Encryption and SQLite
      |
      v
Traffic processing
      |
      v
Advisory generation
      |
      v
Dashboard / CLI
```

Also test that rejected requests do not create accepted readings or
trigger normal traffic processing.

### 13.4 Reference three-road scenario

The poster provides the following synthetic reference results:

  Road         Speed   Vehicles Expected status
  -------- --------- ---------- -------------------
  Road A     13 km/h        113 Congestion review
  Road B     49 km/h         39 Normal
  Road C     30 km/h         66 Normal

Expected overview: - 3 monitored roads. - 1 requiring review. - 2
normal. - 0 no-data.

Test additional boundary cases: - Speed exactly 20 km/h. - Vehicle count
exactly 80. - No recent trusted readings. - Repeated readings from the
same sensor. - Overlapping sensor coverage.

The exact-20 km/h case should not trigger the `< 20 km/h` rule. The
exact-80-vehicle case should trigger the `>= 80` rule.

### 13.5 Test commands and report

``` bash
pytest tests/ -v
pytest --cov=app tests/
```

Record: - Total tests. - Passed and failed tests. - Coverage. - Known
limitations. - Security issues discovered and their status.

### Completion criteria

All critical security and business-logic tests pass. Known limitations
and unresolved issues are documented.

## Phase 14 --- Integration and final delivery

**Objective:** Deliver a reproducible, documented application and
demonstrate its behaviour.

### 14.1 Full integration checks

Verify: - API starts successfully. - SQLite initialises and persists
data. - Dashboard communicates with the API. - CLI communicates with the
API. - Device simulation uses the secure pipeline. - Weather integration
works independently. - Security events are recorded. - Retention
operations work.

### 14.2 Demonstration sequence

1.  Log in as administrator.
2.  Open the road overview.
3.  Register a simulated sensor and assign it to Road A.
4.  Submit a valid signed reading.
5.  Show the security processing and successful response.
6.  Show the updated reading and advisory.
7.  Submit an invalid signature or replay an existing nonce and show the
    rejection.
8.  Open the Security Centre and show the recorded event.
9.  Log in as an operator and demonstrate road restrictions.
10. Log in as an auditor and demonstrate read-only event access.
11. Use the CLI to retrieve a road advisory.
12. Show the Open-Meteo weather panel.
13. Explain the advisory-only boundary and known limitations.

### 14.3 Final documentation

  -----------------------------------------------------------------------
  File                                Content
  ----------------------------------- -----------------------------------
  `README.md`                         Project overview, setup, launch and
                                      implementation roadmap

  `docs/architecture.md`              Architecture, data flow and class
                                      relationships

  `docs/api.md`                       Endpoint and schema documentation

  `docs/security.md`                  Security mechanisms and threat
                                      model

  `docs/testing.md`                   Test strategy, execution and
                                      results

  `docs/limitations.md`               Prototype limitations and future
                                      work
  -----------------------------------------------------------------------

### 14.4 Deployment considerations

Before describing SmartRoad as production-ready, address: - Trusted
HTTPS/TLS deployment. - Secure key management and rotation. - Backup
encryption and deletion. - Database recovery. - Monitoring and
alerting. - Rate limiting at the deployment boundary. - Independent
security assessment. - Applicable legal and safety requirements.

A successful local prototype is not, by itself, evidence of production
readiness.

------------------------------------------------------------------------

# 6. Suggested development milestones

  Milestone   Deliverable
  ----------- -------------------------------------------------
  M1          Working Python foundation and project structure
  M2          Models, repository and SQLite
  M3          Authentication and device management
  M4          Secure sensor communication
  M5          Traffic engine and advisory generation
  M6          REST API
  M7          Security monitoring and retention
  M8          Complete Streamlit dashboard
  M9          CLI and weather integration
  M10         Full security testing and documentation

## Recommended implementation order

Prioritise the backend and security before dashboard styling.

Suggested allocation of development effort (planning estimate, not a
measured estimate):

  Area                            Suggested effort
  ----------------------------- ------------------
  Backend and architecture                     20%
  Security and authentication                  20%
  Traffic processing                           12%
  Database and repository                      10%
  API implementation                           10%
  Dashboard                                    12%
  Testing and QA                               10%
  CLI and weather                               4%
  Documentation                                 2%

Build and test each layer before moving to the next. Testing should
happen throughout development, not only at the end.

------------------------------------------------------------------------

# 7. Final implementation checklist

Use this checklist to track actual completion. Mark an item complete
only after its implementation has been verified.

## Architecture and data

-   [ ] Python project structure established.
-   [ ] Object-oriented models implemented.
-   [ ] Dictionary, list and set implemented and justified.
-   [ ] SQLite persistence working.
-   [ ] Sensor readings encrypted before storage.

## Security

-   [ ] User authentication working.
-   [ ] Device authentication working.
-   [ ] RBAC enforced by backend.
-   [ ] Road-level authorisation enforced.
-   [ ] Timestamp and nonce verification implemented.
-   [ ] HMAC-SHA-256 signatures verified.
-   [ ] Device revocation implemented.
-   [ ] Audit monitoring working.
-   [ ] Retention and deletion working.

## Traffic processing

-   [ ] Three simulated roads configured.
-   [ ] Latest reliable readings selected.
-   [ ] Repeated readings from one sensor not double-counted.
-   [ ] Threshold Strategy implemented.
-   [ ] No-data fallback implemented.
-   [ ] Signed advisories generated.

## Interfaces and integrations

-   [ ] Versioned REST API implemented.
-   [ ] Streamlit dashboard completed.
-   [ ] Sensor simulation functional.
-   [ ] Security Centre completed.
-   [ ] CLI completed.
-   [ ] Open-Meteo integration completed.

## Testing and delivery

-   [ ] Unit tests passing.
-   [ ] Integration tests passing.
-   [ ] Security tests passing.
-   [ ] Reference poster scenario reproduced.
-   [ ] README and technical documentation completed.
-   [ ] Deployment limitations documented.

------------------------------------------------------------------------

# 8. Important technical decisions and limitations

  -----------------------------------------------------------------------
  Topic                               Implementation decision
  ----------------------------------- -----------------------------------
  Cameras                             Simulate locally calculated vehicle
                                      counts; no image processing

  Traffic lights                      Receive advisory information only

  Connected cars                      Receive signed road-level
                                      advisories; do not send data

  Sensor overlap                      Document and test possible
                                      double-counting across different
                                      devices

  Weather                             Separate, non-critical service

  Encryption                          Encrypt readings before SQLite
                                      insertion

  Device keys                         Protected storage, rotation and
                                      revocation

  Retention                           Seven-day archival and 30-day
                                      archived deletion

  HTTPS                               Local development separated from
                                      trusted deployment

  GDPR                                Technical safeguards implemented;
                                      lawful basis and governance
                                      validated separately
  -----------------------------------------------------------------------

### Distinguish implemented features from proposed features

The poster and transcript explicitly distinguish the prototype's
demonstrated features from proposed deployment capabilities. The
proposed API contract and seven-stage secure processing sequence must
not be described as implemented until they have actually been built and
tested.

The transcript also reports 16 previously passing backend tests. Those
results should be treated as reported historical prototype results until
the current code and test suite have been inspected and re-run.

### Traffic-engine limitations

The 20 km/h and 80-vehicle thresholds are illustrative. They are not
validated traffic-engineering standards. The aggregation policy for
combining sensor types must be explicitly documented. Overlapping sensor
coverage can affect count accuracy.

### Deployment and privacy limitations

The prototype uses aggregate road-level observations and staff
account/audit information. Backups, lawful basis, rights processes,
trusted TLS, key management and operational assurance require additional
deployment governance.

------------------------------------------------------------------------

## 9. Suggested first development session

Do not attempt all 14 phases in one large development session.

Start by inspecting the existing SmartRoad source code and test suite,
if available. Reuse working components and the previously reported tests
where they are still valid.

Then:

1.  Confirm the existing repository structure and current application
    entry points.
2.  Identify which of the 14 phases are already implemented.
3.  Run the existing tests and record the baseline results.
4.  Create a gap analysis against this roadmap.
5.  Implement or refactor Phase 1.
6.  Implement and test Phase 2.
7.  Continue one phase at a time, maintaining working tests and
    documentation.

**Primary development principle:** implement the backend and security
pipeline first; build the dashboard and CLI as clients of that verified
service; and never claim that a proposed security control is implemented
until its behaviour has been demonstrated by tests.
