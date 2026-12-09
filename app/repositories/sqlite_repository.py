"""
SQLite repository implementation for SmartRoad.

Provides persistent storage using SQLite with parameterized queries and transactions.
Implements the dictionary (users), list (audit events), and set (revoked devices) patterns
as in-memory structures backed by SQLite.
"""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import DatabaseError
from app.models.advisory import Advisory, AdvisoryStatus
from app.models.audit_event import AuditEvent, AuditEventSeverity, AuditEventType
from app.models.device import Device, DeviceStatus, DeviceType
from app.models.reading import Reading, ReadingType
from app.models.road import Road
from app.models.user import User, UserRole, UserStatus
from app.repositories.repository import SmartRoadRepository


class SQLiteRepository(SmartRoadRepository):
    """
    SQLite implementation of the SmartRoad repository.

    Uses parameterized queries and transactions for safety.
    Maintains in-memory dictionary (users), list (audit events), and set (revoked devices)
    backed by SQLite for persistence.
    """

    def __init__(self, database_url: str | None = None):
        self._settings = get_settings()
        self._database_url = database_url or self._settings.database_url
        self._db_path = self._extract_db_path(self._database_url)
        self._connection: sqlite3.Connection | None = None
        self._lock = threading.RLock()

        # In-memory structures (dictionary, list, set patterns)
        self._users: dict[str, User] = {}  # Dictionary for fast user lookup
        self._audit_events: list[AuditEvent] = []  # List for ordered audit events
        self._revoked_devices: set[str] = set()  # Set for fast revocation checks

    def _extract_db_path(self, database_url: str) -> Path:
        """Extract database file path from SQLite URL."""
        if database_url.startswith("sqlite:///"):
            path_str = database_url[10:]  # Remove "sqlite:///"
            return Path(path_str)
        raise ValueError(f"Unsupported database URL: {database_url}")

    @contextmanager
    def _get_connection(self):
        """Get a database connection with proper configuration."""
        with self._lock:
            if self._connection is None:
                self._db_path.parent.mkdir(parents=True, exist_ok=True)
                self._connection = sqlite3.connect(
                    str(self._db_path),
                    check_same_thread=False,
                    isolation_level=None,  # Autocommit mode - we manage transactions manually
                )
                self._connection.row_factory = sqlite3.Row
                # Enable foreign keys
                self._connection.execute("PRAGMA foreign_keys = ON")
                # Enable WAL mode for better concurrency
                self._connection.execute("PRAGMA journal_mode = WAL")
            yield self._connection

    def _execute_transaction(self, operations: callable) -> Any:
        """Execute a series of operations within a transaction."""
        with self._get_connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                result = operations(conn)
                conn.execute("COMMIT")
                return result
            except (ValueError, KeyError, RuntimeError) as e:
                conn.execute("ROLLBACK")
                raise DatabaseError(f"Transaction failed: {e}") from e

    def initialize(self) -> None:
        """Initialize the database schema and load in-memory structures."""
        self._create_tables()
        self._load_in_memory_structures()
        self._seed_initial_data()

    def _create_tables(self) -> None:
        """Create database tables if they don't exist."""
        with self._get_connection() as conn:
            # Users table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    status TEXT NOT NULL,
                    assigned_roads TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    last_login TEXT,
                    failed_login_attempts INTEGER NOT NULL DEFAULT 0
                )
            """)

            # Devices table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    device_id TEXT PRIMARY KEY,
                    device_type TEXT NOT NULL,
                    road_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    secret_key TEXT NOT NULL,
                    name TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    registered_at TEXT NOT NULL,
                    last_seen TEXT,
                    key_rotated_at TEXT,
                    metadata TEXT NOT NULL DEFAULT '{}'
                )
            """)

            # Roads table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS roads (
                    road_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    latitude REAL NOT NULL DEFAULT 0.0,
                    longitude REAL NOT NULL DEFAULT 0.0,
                    devices TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                )
            """)

            # Readings table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS readings (
                    reading_id TEXT PRIMARY KEY,
                    device_id TEXT NOT NULL,
                    road_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    reading_type TEXT NOT NULL,
                    vehicle_count INTEGER,
                    average_speed REAL,
                    speed_vehicle_count INTEGER,
                    signal_phase TEXT,
                    fault_status INTEGER,
                    nonce TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    processed INTEGER NOT NULL DEFAULT 0,
                    encrypted_data BLOB,
                    archived INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (device_id) REFERENCES devices (device_id),
                    FOREIGN KEY (road_id) REFERENCES roads (road_id)
                )
            """)

            # Advisories table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS advisories (
                    advisory_id TEXT PRIMARY KEY,
                    road_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    message TEXT NOT NULL,
                    average_speed REAL,
                    vehicle_count INTEGER,
                    created_at TEXT NOT NULL,
                    expires_at TEXT,
                    signature TEXT NOT NULL DEFAULT '',
                    source_reading_ids TEXT NOT NULL DEFAULT '[]',
                    FOREIGN KEY (road_id) REFERENCES roads (road_id)
                )
            """)

            # Audit events table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    actor_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    road_id TEXT,
                    device_id TEXT,
                    metadata TEXT NOT NULL DEFAULT '{}'
                )
            """)

            # Used nonces table (for replay protection)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS used_nonces (
                    nonce TEXT PRIMARY KEY,
                    used_at TEXT NOT NULL
                )
            """)

            # Revoked devices table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS revoked_devices (
                    device_id TEXT PRIMARY KEY,
                    revoked_at TEXT NOT NULL
                )
            """)

            # Create indexes for performance
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_readings_road_timestamp ON readings (road_id, timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_readings_device_timestamp ON readings (device_id, timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_events_timestamp ON audit_events (timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_events_actor ON audit_events (actor_id, actor_type)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_advisories_road_created ON advisories (road_id, created_at)"
            )

    def _load_in_memory_structures(self) -> None:
        """Load in-memory dictionary, list, and set from database."""
        with self._get_connection() as conn:
            # Load users into dictionary
            cursor = conn.execute("SELECT * FROM users")
            for row in cursor:
                user = self._row_to_user(row)
                self._users[user.user_id] = user

            # Load audit events into list (ordered by timestamp)
            cursor = conn.execute("SELECT * FROM audit_events ORDER BY timestamp ASC")
            for row in cursor:
                event = self._row_to_audit_event(row)
                self._audit_events.append(event)

            # Load revoked devices into set
            cursor = conn.execute("SELECT device_id FROM revoked_devices")
            for row in cursor:
                self._revoked_devices.add(row["device_id"])

    def _seed_initial_data(self) -> None:
        """Seed initial data if tables are empty."""
        from app.core.security import get_security_manager

        security = get_security_manager()

        with self._get_connection() as conn:
            # Check if roads exist
            cursor = conn.execute("SELECT COUNT(*) as count FROM roads")
            if cursor.fetchone()["count"] == 0:
                # Seed the three roads
                roads = [
                    Road(
                        road_id="ROAD_A",
                        name="Road A",
                        description="Main arterial road",
                        latitude=51.5074,
                        longitude=-0.1278,
                    ),
                    Road(
                        road_id="ROAD_B",
                        name="Road B",
                        description="Secondary highway",
                        latitude=51.5100,
                        longitude=-0.1300,
                    ),
                    Road(
                        road_id="ROAD_C",
                        name="Road C",
                        description="Urban connector",
                        latitude=51.5050,
                        longitude=-0.1250,
                    ),
                ]
                for road in roads:
                    self.add_road(road)

            # Check if users exist
            cursor = conn.execute("SELECT COUNT(*) as count FROM users")
            if cursor.fetchone()["count"] == 0:
                # Seed default users
                users = [
                    (
                        "user_admin_001",
                        "admin",
                        "admin123",
                        UserRole.ADMIN,
                        UserStatus.ACTIVE,
                        frozenset(),
                    ),
                    (
                        "user_operator_001",
                        "operator",
                        "operator123",
                        UserRole.OPERATOR,
                        UserStatus.ACTIVE,
                        frozenset(["ROAD_A"]),
                    ),
                    (
                        "user_auditor_001",
                        "auditor",
                        "auditor123",
                        UserRole.AUDITOR,
                        UserStatus.ACTIVE,
                        frozenset(),
                    ),
                ]
                for user_id, username, password, role, status, assigned_roads in users:
                    user = User(
                        user_id=user_id,
                        username=username,
                        password_hash=security.hash_password(password),
                        role=role,
                        status=status,
                        assigned_roads=assigned_roads,
                    )
                    self.add_user(user)

            # Check if devices exist
            cursor = conn.execute("SELECT COUNT(*) as count FROM devices")
            if cursor.fetchone()["count"] == 0:
                # Seed devices for each road
                device_specs = [
                    (
                        "cam_road_a_001",
                        DeviceType.CAMERA,
                        "ROAD_A",
                        "Camera ROAD_A-1",
                        "Main camera on Road A",
                    ),
                    (
                        "speed_road_a_001",
                        DeviceType.SPEED_SENSOR,
                        "ROAD_A",
                        "Speed Sensor ROAD_A-1",
                        "Speed sensor on Road A",
                    ),
                    (
                        "light_road_a_001",
                        DeviceType.TRAFFIC_LIGHT,
                        "ROAD_A",
                        "Traffic Light ROAD_A-1",
                        "Traffic light on Road A",
                    ),
                    (
                        "cam_road_b_001",
                        DeviceType.CAMERA,
                        "ROAD_B",
                        "Camera ROAD_B-1",
                        "Main camera on Road B",
                    ),
                    (
                        "speed_road_b_001",
                        DeviceType.SPEED_SENSOR,
                        "ROAD_B",
                        "Speed Sensor ROAD_B-1",
                        "Speed sensor on Road B",
                    ),
                    (
                        "cam_road_c_001",
                        DeviceType.CAMERA,
                        "ROAD_C",
                        "Camera ROAD_C-1",
                        "Main camera on Road C",
                    ),
                ]
                for device_id, device_type, road_id, name, desc in device_specs:
                    device = Device(
                        device_id=device_id,
                        device_type=device_type,
                        road_id=road_id,
                        status=DeviceStatus.ACTIVE,
                        secret_key=security.generate_device_secret(),
                        name=name,
                        description=desc,
                    )
                    self.register_device(device)
                    # Update road with device assignment
                    road = self.get_road(road_id)
                    if road:
                        updated_road = road.with_device(device_id)
                        self.update_road(updated_road)

    def close(self) -> None:
        """Close the database connection."""
        with self._lock:
            if self._connection:
                self._connection.close()
                self._connection = None

    # Row conversion helpers
    def _row_to_user(self, row: sqlite3.Row) -> User:
        return User(
            user_id=row["user_id"],
            username=row["username"],
            password_hash=row["password_hash"],
            role=UserRole(row["role"]),
            status=UserStatus(row["status"]),
            assigned_roads=frozenset(json.loads(row["assigned_roads"])),
            created_at=datetime.fromisoformat(row["created_at"]),
            last_login=(
                datetime.fromisoformat(row["last_login"]) if row["last_login"] else None
            ),
            failed_login_attempts=row["failed_login_attempts"],
        )

    def _row_to_device(self, row: sqlite3.Row) -> Device:
        return Device(
            device_id=row["device_id"],
            device_type=DeviceType(row["device_type"]),
            road_id=row["road_id"],
            status=DeviceStatus(row["status"]),
            secret_key=row["secret_key"],
            name=row["name"],
            description=row["description"],
            registered_at=datetime.fromisoformat(row["registered_at"]),
            last_seen=(
                datetime.fromisoformat(row["last_seen"]) if row["last_seen"] else None
            ),
            key_rotated_at=(
                datetime.fromisoformat(row["key_rotated_at"])
                if row["key_rotated_at"]
                else None
            ),
            metadata=frozenset(json.loads(row["metadata"]).items()),
        )

    def _row_to_road(self, row: sqlite3.Row) -> Road:
        return Road(
            road_id=row["road_id"],
            name=row["name"],
            description=row["description"],
            latitude=row["latitude"],
            longitude=row["longitude"],
            devices=frozenset(json.loads(row["devices"])),
            created_at=row["created_at"],
            active=bool(row["active"]),
        )

    def _row_to_reading(self, row: sqlite3.Row) -> Reading:
        return Reading(
            reading_id=row["reading_id"],
            device_id=row["device_id"],
            road_id=row["road_id"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            reading_type=ReadingType(row["reading_type"]),
            vehicle_count=row["vehicle_count"],
            average_speed=row["average_speed"],
            speed_vehicle_count=row["speed_vehicle_count"],
            signal_phase=row["signal_phase"],
            fault_status=(
                bool(row["fault_status"]) if row["fault_status"] is not None else None
            ),
            nonce=row["nonce"],
            signature=row["signature"],
            received_at=datetime.fromisoformat(row["received_at"]),
            processed=bool(row["processed"]),
            encrypted_data=row["encrypted_data"],
        )

    def _row_to_advisory(self, row: sqlite3.Row) -> Advisory:
        return Advisory(
            advisory_id=row["advisory_id"],
            road_id=row["road_id"],
            status=AdvisoryStatus(row["status"]),
            message=row["message"],
            average_speed=row["average_speed"],
            vehicle_count=row["vehicle_count"],
            created_at=datetime.fromisoformat(row["created_at"]),
            expires_at=(
                datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else None
            ),
            signature=row["signature"],
            source_reading_ids=frozenset(json.loads(row["source_reading_ids"])),
        )

    def _row_to_audit_event(self, row: sqlite3.Row) -> AuditEvent:
        return AuditEvent(
            event_id=row["event_id"],
            event_type=AuditEventType(row["event_type"]),
            timestamp=datetime.fromisoformat(row["timestamp"]),
            actor_id=row["actor_id"],
            actor_type=row["actor_type"],
            severity=AuditEventSeverity(row["severity"]),
            description=row["description"],
            road_id=row["road_id"],
            device_id=row["device_id"],
            metadata=frozenset(json.loads(row["metadata"]).items()),
        )

    # User operations
    def add_user(self, user: User) -> None:
        def ops(conn):
            conn.execute(
                """
                INSERT INTO users (user_id, username, password_hash, role, status,
                                 assigned_roads, created_at, last_login, failed_login_attempts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    user.user_id,
                    user.username,
                    user.password_hash,
                    user.role.value,
                    user.status.value,
                    json.dumps(list(user.assigned_roads)),
                    user.created_at.isoformat(),
                    user.last_login.isoformat() if user.last_login else None,
                    user.failed_login_attempts,
                ),
            )
            self._users[user.user_id] = user

        self._execute_transaction(ops)

    def get_user(self, user_id: str) -> User | None:
        return self._users.get(user_id)

    def get_user_by_username(self, username: str) -> User | None:
        for user in self._users.values():
            if user.username == username:
                return user
        return None

    def update_user(self, user: User) -> None:
        def ops(conn):
            conn.execute(
                """
                UPDATE users SET username=?, password_hash=?, role=?, status=?,
                               assigned_roads=?, last_login=?, failed_login_attempts=?
                WHERE user_id=?
            """,
                (
                    user.username,
                    user.password_hash,
                    user.role.value,
                    user.status.value,
                    json.dumps(list(user.assigned_roads)),
                    user.last_login.isoformat() if user.last_login else None,
                    user.failed_login_attempts,
                    user.user_id,
                ),
            )
            self._users[user.user_id] = user

        self._execute_transaction(ops)

    def list_users(self) -> list[User]:
        return list(self._users.values())

    def delete_user(self, user_id: str) -> bool:
        if user_id not in self._users:
            return False

        def ops(conn):
            conn.execute("DELETE FROM users WHERE user_id=?", (user_id,))
            del self._users[user_id]

        self._execute_transaction(ops)
        return True

    # Device operations
    def register_device(self, device: Device) -> None:
        def ops(conn):
            conn.execute(
                """
                INSERT INTO devices (device_id, device_type, road_id, status, secret_key,
                                   name, description, registered_at, last_seen, key_rotated_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    device.device_id,
                    device.device_type.value,
                    device.road_id,
                    device.status.value,
                    device.secret_key,
                    device.name,
                    device.description,
                    device.registered_at.isoformat(),
                    device.last_seen.isoformat() if device.last_seen else None,
                    (
                        device.key_rotated_at.isoformat()
                        if device.key_rotated_at
                        else None
                    ),
                    json.dumps(dict(device.metadata)),
                ),
            )

        self._execute_transaction(ops)

    def get_device(self, device_id: str) -> Device | None:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM devices WHERE device_id=?", (device_id,)
            )
            row = cursor.fetchone()
            return self._row_to_device(row) if row else None

    def get_devices_by_road(self, road_id: str) -> list[Device]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM devices WHERE road_id=?", (road_id,))
            return [self._row_to_device(row) for row in cursor]

    def update_device(self, device: Device) -> None:
        def ops(conn):
            conn.execute(
                """
                UPDATE devices SET device_type=?, road_id=?, status=?, secret_key=?,
                                   name=?, description=?, last_seen=?, key_rotated_at=?, metadata=?
                WHERE device_id=?
            """,
                (
                    device.device_type.value,
                    device.road_id,
                    device.status.value,
                    device.secret_key,
                    device.name,
                    device.description,
                    device.last_seen.isoformat() if device.last_seen else None,
                    (
                        device.key_rotated_at.isoformat()
                        if device.key_rotated_at
                        else None
                    ),
                    json.dumps(dict(device.metadata)),
                    device.device_id,
                ),
            )

        self._execute_transaction(ops)

    def list_devices(self) -> list[Device]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM devices")
            return [self._row_to_device(row) for row in cursor]

    def revoke_device(self, device_id: str) -> bool:
        device = self.get_device(device_id)
        if not device or device.is_revoked():
            return False

        def ops(conn):
            conn.execute(
                "UPDATE devices SET status=? WHERE device_id=?",
                (DeviceStatus.REVOKED.value, device_id),
            )
            conn.execute(
                "INSERT INTO revoked_devices (device_id, revoked_at) VALUES (?, ?)",
                (device_id, datetime.now(UTC).isoformat()),
            )
            self._revoked_devices.add(device_id)

        self._execute_transaction(ops)
        return True

    # Road operations
    def add_road(self, road: Road) -> None:
        def ops(conn):
            conn.execute(
                """
                INSERT INTO roads (road_id, name, description, latitude, longitude,
                                 devices, created_at, active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    road.road_id,
                    road.name,
                    road.description,
                    road.latitude,
                    road.longitude,
                    json.dumps(list(road.devices)),
                    road.created_at,
                    int(road.active),
                ),
            )

        self._execute_transaction(ops)

    def get_road(self, road_id: str) -> Road | None:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM roads WHERE road_id=?", (road_id,))
            row = cursor.fetchone()
            return self._row_to_road(row) if row else None

    def update_road(self, road: Road) -> None:
        def ops(conn):
            conn.execute(
                """
                UPDATE roads SET name=?, description=?, latitude=?, longitude=?,
                               devices=?, active=? WHERE road_id=?
            """,
                (
                    road.name,
                    road.description,
                    road.latitude,
                    road.longitude,
                    json.dumps(list(road.devices)),
                    int(road.active),
                    road.road_id,
                ),
            )

        self._execute_transaction(ops)

    def list_roads(self) -> list[Road]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM roads WHERE active=1")
            return [self._row_to_road(row) for row in cursor]

    # Reading operations
    def save_reading(self, reading: Reading) -> None:
        def ops(conn):
            conn.execute(
                """
                INSERT INTO readings (reading_id, device_id, road_id, timestamp, reading_type,
                                    vehicle_count, average_speed, speed_vehicle_count,
                                    signal_phase, fault_status, nonce, signature,
                                    received_at, processed, encrypted_data, archived)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    reading.reading_id,
                    reading.device_id,
                    reading.road_id,
                    reading.timestamp.isoformat(),
                    reading.reading_type.value,
                    reading.vehicle_count,
                    reading.average_speed,
                    reading.speed_vehicle_count,
                    reading.signal_phase,
                    (
                        int(reading.fault_status)
                        if reading.fault_status is not None
                        else None
                    ),
                    reading.nonce,
                    reading.signature,
                    reading.received_at.isoformat(),
                    int(reading.processed),
                    reading.encrypted_data,
                    0,
                ),
            )

        self._execute_transaction(ops)

    def get_reading(self, reading_id: str) -> Reading | None:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM readings WHERE reading_id=?", (reading_id,)
            )
            row = cursor.fetchone()
            return self._row_to_reading(row) if row else None

    def get_road_readings(
        self, road_id: str, since: datetime | None = None, limit: int = 100
    ) -> list[Reading]:
        with self._get_connection() as conn:
            if since:
                cursor = conn.execute(
                    """
                    SELECT * FROM readings WHERE road_id=? AND timestamp >= ? AND archived=0
                    ORDER BY timestamp DESC LIMIT ?
                """,
                    (road_id, since.isoformat(), limit),
                )
            else:
                cursor = conn.execute(
                    """
                    SELECT * FROM readings WHERE road_id=? AND archived=0
                    ORDER BY timestamp DESC LIMIT ?
                """,
                    (road_id, limit),
                )
            return [self._row_to_reading(row) for row in cursor]

    def get_device_readings(
        self, device_id: str, since: datetime | None = None, limit: int = 100
    ) -> list[Reading]:
        with self._get_connection() as conn:
            if since:
                cursor = conn.execute(
                    """
                    SELECT * FROM readings WHERE device_id=? AND timestamp >= ? AND archived=0
                    ORDER BY timestamp DESC LIMIT ?
                """,
                    (device_id, since.isoformat(), limit),
                )
            else:
                cursor = conn.execute(
                    """
                    SELECT * FROM readings WHERE device_id=? AND archived=0
                    ORDER BY timestamp DESC LIMIT ?
                """,
                    (device_id, limit),
                )
            return [self._row_to_reading(row) for row in cursor]

    def get_latest_reading_per_device(
        self, road_id: str, since: datetime | None = None
    ) -> dict[str, Reading]:
        with self._get_connection() as conn:
            if since:
                cursor = conn.execute(
                    """
                    SELECT r.* FROM readings r
                    JOIN (
                        SELECT device_id, MAX(timestamp) as max_ts
                        FROM readings
                        WHERE road_id=? AND timestamp >= ? AND archived=0
                        GROUP BY device_id
                    ) latest ON r.device_id = latest.device_id AND r.timestamp = latest.max_ts
                """,
                    (road_id, since.isoformat()),
                )
            else:
                cursor = conn.execute(
                    """
                    SELECT r.* FROM readings r
                    JOIN (
                        SELECT device_id, MAX(timestamp) as max_ts
                        FROM readings
                        WHERE road_id=? AND archived=0
                        GROUP BY device_id
                    ) latest ON r.device_id = latest.device_id AND r.timestamp = latest.max_ts
                """,
                    (road_id,),
                )
            result = {}
            for row in cursor:
                reading = self._row_to_reading(row)
                result[reading.device_id] = reading
            return result

    # Advisory operations
    def save_advisory(self, advisory: Advisory) -> None:
        def ops(conn):
            conn.execute(
                """
                INSERT INTO advisories (advisory_id, road_id, status, message,
                                      average_speed, vehicle_count, created_at, expires_at,
                                      signature, source_reading_ids)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    advisory.advisory_id,
                    advisory.road_id,
                    advisory.status.value,
                    advisory.message,
                    advisory.average_speed,
                    advisory.vehicle_count,
                    advisory.created_at.isoformat(),
                    advisory.expires_at.isoformat() if advisory.expires_at else None,
                    advisory.signature,
                    json.dumps(list(advisory.source_reading_ids)),
                ),
            )

        self._execute_transaction(ops)

    def get_advisory(self, advisory_id: str) -> Advisory | None:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM advisories WHERE advisory_id=?", (advisory_id,)
            )
            row = cursor.fetchone()
            return self._row_to_advisory(row) if row else None

    def get_latest_advisory(self, road_id: str) -> Advisory | None:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM advisories WHERE road_id=?
                ORDER BY created_at DESC LIMIT 1
            """,
                (road_id,),
            )
            row = cursor.fetchone()
            return self._row_to_advisory(row) if row else None

    def get_road_advisories(self, road_id: str, limit: int = 100) -> list[Advisory]:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM advisories WHERE road_id=?
                ORDER BY created_at DESC LIMIT ?
            """,
                (road_id, limit),
            )
            return [self._row_to_advisory(row) for row in cursor]

    # Audit event operations
    def add_event(self, event: AuditEvent) -> None:
        def ops(conn):
            conn.execute(
                """
                INSERT INTO audit_events (event_id, event_type, timestamp, actor_id, actor_type,
                                        severity, description, road_id, device_id, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    event.event_id,
                    event.event_type.value,
                    event.timestamp.isoformat(),
                    event.actor_id,
                    event.actor_type,
                    event.severity.value,
                    event.description,
                    event.road_id,
                    event.device_id,
                    json.dumps(dict(event.metadata)),
                ),
            )
            self._audit_events.append(event)

        self._execute_transaction(ops)

    def get_event(self, event_id: str) -> AuditEvent | None:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM audit_events WHERE event_id=?", (event_id,)
            )
            row = cursor.fetchone()
            return self._row_to_audit_event(row) if row else None

    def get_events(
        self,
        limit: int = 100,
        offset: int = 0,
        event_type: AuditEventType | None = None,
        actor_id: str | None = None,
        since: datetime | None = None,
    ) -> list[AuditEvent]:
        with self._get_connection() as conn:
            query = "SELECT * FROM audit_events WHERE 1=1"
            params = []
            if event_type:
                query += " AND event_type=?"
                params.append(event_type.value)
            if actor_id:
                query += " AND actor_id=?"
                params.append(actor_id)
            if since:
                query += " AND timestamp >= ?"
                params.append(since.isoformat())
            query += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            cursor = conn.execute(query, params)
            return [self._row_to_audit_event(row) for row in cursor]

    def get_events_count(
        self,
        event_type: AuditEventType | None = None,
        actor_id: str | None = None,
        since: datetime | None = None,
    ) -> int:
        with self._get_connection() as conn:
            query = "SELECT COUNT(*) as count FROM audit_events WHERE 1=1"
            params = []
            if event_type:
                query += " AND event_type=?"
                params.append(event_type.value)
            if actor_id:
                query += " AND actor_id=?"
                params.append(actor_id)
            if since:
                query += " AND timestamp >= ?"
                params.append(since.isoformat())
            cursor = conn.execute(query, params)
            return cursor.fetchone()["count"]

    # Nonce operations
    def add_used_nonce(self, nonce: str) -> None:
        def ops(conn):
            conn.execute(
                "INSERT INTO used_nonces (nonce, used_at) VALUES (?, ?)",
                (nonce, datetime.now(UTC).isoformat()),
            )

        self._execute_transaction(ops)

    def is_nonce_used(self, nonce: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT 1 FROM used_nonces WHERE nonce=?", (nonce,))
            return cursor.fetchone() is not None

    def get_all_used_nonces(self) -> set[str]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT nonce FROM used_nonces")
            return {row["nonce"] for row in cursor}

    # Retention operations
    def archive_old_readings(self, before_date: datetime) -> int:
        def ops(conn):
            cursor = conn.execute(
                """
                UPDATE readings SET archived=1
                WHERE timestamp < ? AND archived=0
            """,
                (before_date.isoformat(),),
            )
            return cursor.rowcount

        return self._execute_transaction(ops)

    def delete_archived_readings(self, before_date: datetime) -> int:
        def ops(conn):
            cursor = conn.execute(
                """
                DELETE FROM readings WHERE timestamp < ? AND archived=1
            """,
                (before_date.isoformat(),),
            )
            return cursor.rowcount

        return self._execute_transaction(ops)

    def get_reading_count_by_age(self, days: int) -> int:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT COUNT(*) as count FROM readings
                WHERE timestamp < datetime('now', ? || ' days')
            """,
                (f"-{days}",),
            )
            return cursor.fetchone()["count"]

    def get_archived_reading_count(self) -> int:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) as count FROM readings WHERE archived=1"
            )
            return cursor.fetchone()["count"]

    def get_raw_reading_count(self) -> int:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) as count FROM readings WHERE archived=0"
            )
            return cursor.fetchone()["count"]

    # In-memory structure accessors (for the dictionary, list, set pattern)
    def get_users_dict(self) -> dict[str, User]:
        """Get the in-memory users dictionary."""
        return self._users.copy()

    def get_audit_events_list(self) -> list[AuditEvent]:
        """Get the in-memory audit events list."""
        return self._audit_events.copy()

    def get_revoked_devices_set(self) -> set[str]:
        """Get the in-memory revoked devices set."""
        return self._revoked_devices.copy()
