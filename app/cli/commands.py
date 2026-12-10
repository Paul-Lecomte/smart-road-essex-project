"""
SmartRoad Command-Line Interface.

Provides terminal access using the same authentication and permissions as the dashboard.
"""

import json
import sys
from datetime import UTC, datetime, timedelta

import click
from tabulate import tabulate

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.models.audit_event import AuditEventType
from app.models.user import User, UserRole
from app.repositories.sqlite_repository import SQLiteRepository
from app.services.advisory_service import get_advisory_service
from app.services.authentication import get_authentication_service
from app.services.authorization import get_authorization_service
from app.services.retention_service import get_retention_service
from app.services.traffic_engine import get_traffic_engine


class CLIContext:
    """Holds CLI state."""

    def __init__(self):
        self.repository: SQLiteRepository | None = None
        self.auth_service = None
        self.authz_service = None
        self.current_user: User | None = None
        self.current_token: str | None = None


ctx = CLIContext()


def init_repository() -> SQLiteRepository:
    """Initialize and return the repository."""
    if ctx.repository is None:
        settings = get_settings()
        ctx.repository = SQLiteRepository(settings.database_url)
        ctx.repository.initialize()
        ctx.auth_service = get_authentication_service(ctx.repository)
        ctx.authz_service = get_authorization_service(ctx.repository)
    return ctx.repository


def require_login() -> bool:
    """Check if user is logged in."""
    if ctx.current_user is None or ctx.current_token is None:
        click.echo("Error: Not logged in. Use 'smartroad login' first.")
        return False
    return True


def require_permission(permission: str, road_id: str | None = None) -> bool:
    """Check if current user has permission."""
    if not require_login():
        return False

    if not ctx.authz_service.check_permission(ctx.current_user, permission, road_id):
        click.echo(f"Error: Permission denied. Required: {permission}")
        return False
    return True


def require_road_access(road_id: str) -> bool:
    """Check if current user can access a road."""
    if not require_login():
        return False

    if not ctx.authz_service.can_access_road(ctx.current_user, road_id):
        click.echo(f"Error: Access denied to road {road_id}")
        return False
    return True


@click.group()
def main():
    """SmartRoad CLI - Secure Traffic Advisory System"""


@main.command()
@click.option("--username", prompt="Username", help="Username")
@click.option("--password", prompt="Password", hide_input=True, help="Password")
def login(username: str, password: str):
    """Log in to SmartRoad."""
    init_repository()

    try:
        user, token = ctx.auth_service.authenticate_user(username, password)
        ctx.current_user = user
        ctx.current_token = token
        click.echo(
            f"[OK] Login successful. Welcome, {user.username} ({user.role.value})"
        )
    except (ValueError, KeyError, RuntimeError, AuthenticationError) as e:
        click.echo(f"[ERROR] Login failed: {e}")
        sys.exit(1)


@main.command()
def logout():
    """Log out from SmartRoad."""
    if ctx.current_token:
        ctx.auth_service.logout(ctx.current_token)

    ctx.current_user = None
    ctx.current_token = None
    click.echo("[OK] Logged out successfully.")


@main.command()
def roads():
    """List all roads (accessible to current user)."""
    if not require_login():
        return

    repo = init_repository()
    all_roads = repo.list_roads()

    if ctx.current_user.role == UserRole.ADMIN:
        accessible_roads = all_roads
    else:
        accessible_roads = [
            r
            for r in all_roads
            if ctx.authz_service.can_access_road(ctx.current_user, r.road_id)
        ]

    if not accessible_roads:
        click.echo("No accessible roads.")
        return

    table = []
    for road in accessible_roads:
        table.append(
            [
                road.road_id,
                road.name,
                len(road.devices),
            ]
        )

    click.echo(
        tabulate(table, headers=["Road ID", "Name", "Devices"], tablefmt="simple")
    )


@main.command()
@click.argument("road_id")
def road(road_id: str):
    """Show details for a specific road."""
    if not require_road_access(road_id):
        return

    repo = init_repository()
    road = repo.get_road(road_id)

    if not road:
        click.echo(f"Road {road_id} not found.")
        return

    traffic_engine = get_traffic_engine(repo)
    status_str = traffic_engine.evaluate_road(road_id)
    road_data = traffic_engine.get_road_data(road_id)

    status_config = {
        "NORMAL": ("🟢", "Normal"),
        "CONGESTION_REVIEW": ("🔴", "Congestion Review"),
        "NO_DATA": ("🟡", "No Data"),
    }
    icon, label = status_config.get(status_str, ("⚪", "Unknown"))

    click.echo(f"\n[ROAD] {road.name} ({road.road_id})")
    click.echo(f"Status: {icon} {label}")

    if road_data.average_speed is not None:
        click.echo(f"Average Speed: {road_data.average_speed:.1f} km/h")
    if road_data.total_vehicle_count is not None:
        click.echo(f"Vehicle Count: {road_data.total_vehicle_count}")

    latest_readings = road_data.latest_readings
    click.echo(f"\nSensors ({len(latest_readings)}):")
    for device_id, reading in latest_readings.items():
        click.echo(f"  - {device_id} ({reading.reading_type.value}): ", nl=False)
        if reading.reading_type.value == "camera":
            click.echo(f"Vehicle Count: {reading.vehicle_count}")
        elif reading.reading_type.value == "speed_sensor":
            click.echo(
                f"Avg Speed: {reading.average_speed:.1f} km/h, Vehicles: {reading.vehicle_count}"
            )
        elif reading.reading_type.value == "traffic_light":
            click.echo(f"Phase: {reading.signal_phase}, Fault: {reading.fault_status}")
    if not latest_readings:
        click.echo("  No recent readings")


@main.command()
@click.argument("road_id")
def advisory(road_id: str):
    """Get current advisory for a road."""
    if not require_road_access(road_id):
        return

    repo = init_repository()
    advisory_service = get_advisory_service(repo)
    advisory = advisory_service.get_latest_advisory(road_id)

    if not advisory:
        click.echo(f"No advisory available for {road_id}.")
        return

    click.echo(f"\n[ADVISORY] Advisory for {road_id}")
    click.echo(f"Advisory ID: {advisory.advisory_id}")
    click.echo(f"Status: {advisory.status.value}")
    click.echo(f"Message: {advisory.message}")

    if advisory.average_speed is not None:
        click.echo(f"Average Speed: {advisory.average_speed:.1f} km/h")
    if advisory.vehicle_count is not None:
        click.echo(f"Vehicle Count: {advisory.vehicle_count}")

    click.echo(f"Created: {advisory.created_at}")
    click.echo(f"Expires: {advisory.expires_at}")

    if advisory.signature:
        click.echo(f"Signature: {advisory.signature}")


@main.command()
@click.argument("road_id")
@click.option("--limit", default=20, help="Maximum number of readings")
def readings(road_id: str, limit: int):
    """Get recent readings for a road."""
    if not require_road_access(road_id):
        return

    repo = init_repository()
    readings = repo.get_road_readings(road_id, limit=limit)

    if not readings:
        click.echo(f"No readings found for {road_id}.")
        return

    table = []
    for r in readings:
        table.append(
            [
                r.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                r.device_id,
                r.reading_type.value,
                r.vehicle_count if r.vehicle_count is not None else "N/A",
                f"{r.average_speed:.1f}" if r.average_speed is not None else "N/A",
            ]
        )

    click.echo(
        tabulate(
            table,
            headers=["Time", "Device", "Type", "Vehicles", "Speed (km/h)"],
            tablefmt="simple",
        )
    )


@main.command()
def devices():
    """List all devices (Admin only)."""
    if not require_permission("manage_devices"):
        return

    repo = init_repository()
    devices = repo.list_devices()

    if not devices:
        click.echo("No devices registered.")
        return

    table = []
    for d in devices:
        table.append(
            [
                d.device_id,
                d.device_type.value,
                d.road_id,
                d.status.value,
                d.registered_at.strftime("%Y-%m-%d") if d.registered_at else "N/A",
                d.last_seen.strftime("%Y-%m-%d %H:%M") if d.last_seen else "Never",
            ]
        )

    click.echo(
        tabulate(
            table,
            headers=["Device ID", "Type", "Road", "Status", "Registered", "Last Seen"],
            tablefmt="simple",
        )
    )


@main.command()
@click.option("--limit", default=50, help="Maximum number of events")
@click.option("--hours", default=24, help="Hours back to search")
@click.option("--type", "event_type", help="Filter by event type")
@click.option("--actor", help="Filter by actor ID")
def events(limit: int, hours: int, event_type: str, actor: str):
    """View audit events (Admin/Auditor)."""
    if not require_permission("view_events"):
        return

    repo = init_repository()
    since = datetime.now(UTC) - timedelta(hours=hours)

    event_type_enum = None
    if event_type:
        try:
            event_type_enum = AuditEventType(event_type)
        except ValueError:
            click.echo(f"Invalid event type: {event_type}")
            return

    events = repo.get_events(
        limit=limit,
        event_type=event_type_enum,
        actor_id=actor if actor else None,
        since=since,
    )

    if not events:
        click.echo("No events found.")
        return

    table = []
    for e in events:
        severity_icon = {"INFO": "ℹ️", "WARNING": "⚠️", "CRITICAL": "🚨"}.get(
            e.severity.value, ""
        )
        table.append(
            [
                e.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                e.event_type.value,
                f"{severity_icon} {e.severity.value}",
                f"{e.actor_id} ({e.actor_type})",
                (
                    e.description[:60] + "..."
                    if len(e.description) > 60
                    else e.description
                ),
            ]
        )

    click.echo(
        tabulate(
            table,
            headers=["Time", "Type", "Severity", "Actor", "Description"],
            tablefmt="simple",
        )
    )


@main.command()
@click.argument("user_id")
def export_user_data(user_id: str):
    """Export user data (GDPR Article 15) - Admin only."""
    if not require_permission("manage_users"):
        return

    repo = init_repository()
    retention_service = get_retention_service(repo)

    try:
        data = retention_service.export_user_data(user_id)
        click.echo(json.dumps(data, indent=2, default=str))
    except (ValueError, KeyError, RuntimeError) as e:
        click.echo(f"Error: {e}")
        sys.exit(1)


@main.command()
@click.argument("user_id")
@click.option("--confirm", is_flag=True, help="Confirm deletion")
def delete_user_data(user_id: str, confirm: bool):
    """Delete user data (GDPR Article 17) - Admin only."""
    if not require_permission("manage_users"):
        return

    if not confirm:
        click.echo("Error: This operation requires --confirm flag.")
        sys.exit(1)

    repo = init_repository()
    retention_service = get_retention_service(repo)

    try:
        deleted = retention_service.delete_user_data(user_id, confirm=True)
        if deleted:
            click.echo(f"User {user_id} data deleted.")
        else:
            click.echo(f"User {user_id} not found.")
    except (ValueError, KeyError, RuntimeError) as e:
        click.echo(f"Error: {e}")
        sys.exit(1)


@main.command()
def purge_expired_data():
    """Purge expired sessions and run retention job - Admin only."""
    if not require_permission("manage_users"):
        return

    repo = init_repository()
    retention_service = get_retention_service(repo)

    click.echo("Running retention job...")
    results = retention_service.run_retention_job()

    click.echo(f"Archived: {results['archived_count']} readings")
    click.echo(f"Deleted: {results['deleted_count']} archived readings")

    if results["errors"]:
        for error in results["errors"]:
            click.echo(f"Error: {error}")

    click.echo("Purging expired sessions...")
    purged = retention_service.purge_expired_sessions()
    click.echo(f"Purged: {purged} expired sessions")


@main.command()
def status():
    """Show system status overview."""
    if not require_login():
        return

    repo = init_repository()
    traffic_engine = get_traffic_engine(repo)
    advisory_service = get_advisory_service(repo)

    all_roads = repo.list_roads()
    if ctx.current_user.role == UserRole.ADMIN:
        accessible_roads = all_roads
    else:
        accessible_roads = [
            r
            for r in all_roads
            if ctx.authz_service.can_access_road(ctx.current_user, r.road_id)
        ]

    click.echo(
        f"\n🚦 SmartRoad Status - User: {ctx.current_user.username} ({ctx.current_user.role.value})"
    )
    click.echo(f"Accessible Roads: {len(accessible_roads)}")

    congestion = 0
    normal = 0
    no_data = 0

    for road in accessible_roads:
        status = traffic_engine.evaluate_road(road.road_id)
        if status == "CONGESTION_REVIEW":
            congestion += 1
        elif status == "NORMAL":
            normal += 1
        elif status == "NO_DATA":
            no_data += 1

    click.echo(f"  🚨 Congestion Review: {congestion}")
    click.echo(f"  [OK] Normal: {normal}")
    click.echo(f"  [NONE] No Data: {no_data}")

    # Show advisories
    click.echo("\nCurrent Advisories:")
    for road in accessible_roads:
        advisory = advisory_service.get_latest_advisory(road.road_id)
        if advisory:
            expired = " ⚠️ EXPIRED" if advisory.is_expired() else ""
            click.echo(
                f"  {road.road_id}: {advisory.status.value}{expired} - {advisory.message}"
            )
        else:
            click.echo(f"  {road.road_id}: No advisory")


if __name__ == "__main__":
    main()
