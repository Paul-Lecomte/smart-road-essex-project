"""
SmartRoad - Secure Traffic Advisory Dashboard

Main application entry point.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.core.config import get_settings, settings
from app.core.security import get_security_manager
from app.repositories.sqlite_repository import SQLiteRepository
from app.models.user import User, UserRole, UserStatus
from app.models.device import Device, DeviceType, DeviceStatus
from app.models.road import Road


def main():
    """Main entry point for SmartRoad application."""
    print("=" * 60)
    print("SmartRoad - Secure Traffic Advisory Dashboard")
    print("=" * 60)

    # Load and validate configuration
    config = get_settings()
    print(f"\nApplication: {config.app_name}")
    print(f"Environment: {config.app_env}")
    print(f"Debug mode: {config.debug}")
    print(f"Database: {config.database_url}")

    # Validate secrets
    warnings = config.validate_secrets()
    if warnings:
        print("\nConfiguration warnings:")
        for warning in warnings:
            print(f"  - {warning}")

    # Initialize security manager
    security = get_security_manager()
    print("\nSecurity manager initialized")

    # Initialize repository
    repo = SQLiteRepository()
    repo.initialize()
    print("Repository initialized")

    # Verify the three roads exist
    roads = repo.list_roads()
    print(f"\nLoaded {len(roads)} roads:")
    for road in roads:
        print(f"  - {road.road_id}: {road.name} ({road.latitude}, {road.longitude})")

    # Test in-memory structures (dictionary, list, set pattern)
    users_dict = repo.get_users_dict()
    events_list = repo.get_audit_events_list()
    revoked_set = repo.get_revoked_devices_set()

    print(f"\nIn-memory structures:")
    print(f"  - Users dictionary: {len(users_dict)} entries")
    print(f"  - Audit events list: {len(events_list)} entries")
    print(f"  - Revoked devices set: {len(revoked_set)} entries")

    # Demonstrate security operations
    print("\nSecurity operations demo:")
    nonce = security.generate_nonce()
    print(f"  - Generated nonce: {nonce}")
    print(f"  - Nonce check (new): {security.check_and_store_nonce(nonce)}")
    print(f"  - Nonce check (reused): {security.check_and_store_nonce(nonce)}")

    device_secret = security.generate_device_secret()
    print(f"  - Generated device secret: {device_secret[:16]}...")

    # Test password hashing
    password = "test_password_123"
    hashed = security.hash_password(password)
    print(f"  - Password hashed: {hashed[:20]}...")
    print(f"  - Password verified: {security.verify_password(password, hashed)}")
    print(f"  - Wrong password rejected: {not security.verify_password('wrong', hashed)}")

    # Test encryption
    test_data = b'{"speed": 35, "vehicles": 42}'
    encrypted = security.encrypt_reading(test_data)
    print(f"  - Data encrypted: {len(encrypted)} bytes")
    decrypted = security.decrypt_reading(encrypted)
    print(f"  - Data decrypted: {decrypted == test_data}")

    # Test advisory signing
    advisory_data = b'advisory_001|ROAD_A|CONGESTION_REVIEW|2026-01-01T00:00:00'
    advisory_sig = security.sign_advisory(advisory_data)
    print(f"  - Advisory signed: {advisory_sig[:16]}...")
    print(f"  - Advisory verified: {security.verify_advisory_signature(advisory_data, advisory_sig)}")

    repo.close()
    print("\n" + "=" * 60)
    print("SmartRoad initialization complete!")
    print("=" * 60)


if __name__ == "__main__":
    main()