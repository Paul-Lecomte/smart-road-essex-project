"""
Security utilities for SmartRoad.

Provides encryption, HMAC signing, password hashing, and nonce management.
"""

import hashlib
import hmac
import secrets
import time

from cryptography.fernet import Fernet, InvalidToken
from passlib.hash import bcrypt

from app.core.config import get_settings
from app.core.exceptions import EncryptionError, SignatureError


class SecurityManager:
    """
    Central security manager for cryptographic operations.

    Handles:
    - Fernet encryption/decryption for readings
    - HMAC-SHA256 signing/verification for device messages and advisories
    - Password hashing with bcrypt
    - Nonce management for replay protection
    """

    def __init__(self):
        self._settings = get_settings()
        self._fernet: Fernet | None = None
        self._used_nonces: set[str] = set()

    def _get_fernet(self) -> Fernet:
        """Get or create Fernet cipher instance."""
        if self._fernet is None:
            if not self._settings.encryption_key:
                raise EncryptionError("Encryption key not configured")
            self._fernet = Fernet(self._settings.encryption_key.encode())
        return self._fernet

    def encrypt_reading(self, data: bytes) -> bytes:
        """
        Encrypt a reading using Fernet.

        Args:
            data: The plaintext data to encrypt.

        Returns:
            The encrypted data.

        Raises:
            EncryptionError: If encryption fails.
        """
        try:
            fernet = self._get_fernet()
            return fernet.encrypt(data)
        except (ValueError, KeyError, RuntimeError) as e:
            raise EncryptionError(f"Failed to encrypt reading: {e}") from e

    def decrypt_reading(self, encrypted_data: bytes) -> bytes:
        """
        Decrypt a reading using Fernet.

        Args:
            encrypted_data: The encrypted data to decrypt.

        Returns:
            The decrypted plaintext data.

        Raises:
            EncryptionError: If decryption fails.
        """
        try:
            fernet = self._get_fernet()
            return fernet.decrypt(encrypted_data)
        except InvalidToken as e:
            raise EncryptionError(
                "Invalid encryption token - data may be corrupted or key mismatch"
            ) from e
        except (ValueError, KeyError, RuntimeError) as e:
            raise EncryptionError(f"Failed to decrypt reading: {e}") from e

    def generate_hmac(self, payload: bytes, secret: bytes) -> str:
        """
        Generate HMAC-SHA256 signature for a payload.

        Args:
            payload: The data to sign.
            secret: The secret key.

        Returns:
            Hex-encoded HMAC signature.
        """
        return hmac.new(secret, payload, hashlib.sha256).hexdigest()

    def verify_hmac(self, payload: bytes, secret: bytes, signature: str) -> bool:
        """
        Verify HMAC-SHA256 signature using constant-time comparison.

        Args:
            payload: The data that was signed.
            secret: The secret key.
            signature: The hex-encoded signature to verify.

        Returns:
            True if signature is valid, False otherwise.
        """
        expected = self.generate_hmac(payload, secret)
        return hmac.compare_digest(expected, signature)

    def sign_advisory(self, advisory_data: bytes) -> str:
        """
        Sign an advisory with the advisory signing key.

        Args:
            advisory_data: The advisory data to sign.

        Returns:
            Hex-encoded HMAC signature.

        Raises:
            SignatureError: If signing key is not configured.
        """
        if not self._settings.advisory_signing_key:
            raise SignatureError("Advisory signing key not configured")
        secret = self._settings.advisory_signing_key.encode()
        return self.generate_hmac(advisory_data, secret)

    def verify_advisory_signature(self, advisory_data: bytes, signature: str) -> bool:
        """
        Verify an advisory signature.

        Args:
            advisory_data: The advisory data that was signed.
            signature: The hex-encoded signature to verify.

        Returns:
            True if signature is valid, False otherwise.
        """
        if not self._settings.advisory_signing_key:
            return False
        secret = self._settings.advisory_signing_key.encode()
        return self.verify_hmac(advisory_data, secret, signature)

    def hash_password(self, password: str) -> str:
        """
        Hash a password using bcrypt.

        Args:
            password: The plaintext password.

        Returns:
            The bcrypt hash.
        """
        return bcrypt.hash(password)

    def verify_password(self, password: str, password_hash: str) -> bool:
        """
        Verify a password against a bcrypt hash.

        Args:
            password: The plaintext password.
            password_hash: The bcrypt hash to verify against.

        Returns:
            True if password matches, False otherwise.
        """
        try:
            return bcrypt.verify(password, password_hash)
        except (ValueError, KeyError, RuntimeError):
            return False

    def generate_device_secret(self) -> str:
        """
        Generate a secure random secret for a device.

        Returns:
            Hex-encoded 32-byte secret.
        """
        return secrets.token_hex(32)

    def generate_nonce(self) -> str:
        """
        Generate a secure random nonce.

        Returns:
            Hex-encoded 16-byte nonce.
        """
        return secrets.token_hex(16)

    def check_and_store_nonce(self, nonce: str) -> bool:
        """
        Check if nonce has been used and store it atomically.

        Args:
            nonce: The nonce to check.

        Returns:
            True if nonce is new (not used before), False if already used.
        """
        if nonce in self._used_nonces:
            return False
        self._used_nonces.add(nonce)
        return True

    def is_nonce_used(self, nonce: str) -> bool:
        """
        Check if a nonce has been used.

        Args:
            nonce: The nonce to check.

        Returns:
            True if nonce has been used, False otherwise.
        """
        return nonce in self._used_nonces

    def load_used_nonces(self, nonces: set[str]) -> None:
        """
        Load previously used nonces (e.g., from database on startup).

        Args:
            nonces: Set of previously used nonces.
        """
        self._used_nonces.update(nonces)

    def get_used_nonces(self) -> set[str]:
        """
        Get the set of used nonces (for persistence).

        Returns:
            Set of used nonces.
        """
        return self._used_nonces.copy()

    def validate_timestamp(self, timestamp: float) -> bool:
        """
        Validate that a timestamp is within the freshness window.

        Args:
            timestamp: Unix timestamp to validate.

        Returns:
            True if timestamp is within freshness window, False otherwise.
        """
        now = time.time()
        window = self._settings.reading_freshness_window
        return abs(now - timestamp) <= window

    def canonicalize_payload(self, data: dict) -> bytes:
        """
        Create a canonical representation of a payload for signing.

        Args:
            data: Dictionary payload to canonicalize.

        Returns:
            Canonical byte representation.
        """
        # Sort keys for deterministic ordering
        import json

        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


# Global security manager instance
_security_manager: SecurityManager | None = None


def get_security_manager() -> SecurityManager:
    """Get the global security manager instance."""
    global _security_manager
    if _security_manager is None:
        _security_manager = SecurityManager()
    return _security_manager
