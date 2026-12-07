"""
Unit tests for SmartRoad security module.
"""

import pytest

from app.core.config import Settings
from app.core.exceptions import EncryptionError, SignatureError
from app.core.security import SecurityManager


class TestSecurityManager:
    """Tests for SecurityManager class."""

    def setup_method(self):
        """Set up test configuration."""
        # Create settings with encryption and signing keys
        self.settings = Settings(
            encryption_key="yEShfxT9U_0CfbBFfIWPar1Iwk1GshSZQAg5m3dK8Ns=",
            advisory_signing_key="7a987b6b4a24839dd7125dd3823f6919543c7321022bce6a6c07269322c3e2ad",
        )
        self.security = SecurityManager()
        # Override the settings in security manager
        self.security._settings = self.settings
        self.security._fernet = None  # Force re-initialization

    def test_generate_nonce(self):
        nonce1 = self.security.generate_nonce()
        nonce2 = self.security.generate_nonce()
        assert len(nonce1) == 32  # 16 bytes = 32 hex chars
        assert nonce1 != nonce2

    def test_check_and_store_nonce(self):
        nonce = "test_nonce_123"
        assert self.security.check_and_store_nonce(nonce) is True
        assert self.security.check_and_store_nonce(nonce) is False
        assert self.security.is_nonce_used(nonce) is True

    def test_load_used_nonces(self):
        nonces = {"nonce1", "nonce2", "nonce3"}
        self.security.load_used_nonces(nonces)
        assert self.security.is_nonce_used("nonce1") is True
        assert self.security.is_nonce_used("nonce4") is False

    def test_generate_device_secret(self):
        secret1 = self.security.generate_device_secret()
        secret2 = self.security.generate_device_secret()
        assert len(secret1) == 64  # 32 bytes = 64 hex chars
        assert secret1 != secret2

    def test_hash_password(self):
        password = "test_password_123"
        hash1 = self.security.hash_password(password)
        hash2 = self.security.hash_password(password)
        # bcrypt generates different hashes each time
        assert hash1 != hash2
        assert self.security.verify_password(password, hash1) is True
        assert self.security.verify_password(password, hash2) is True
        assert self.security.verify_password("wrong_password", hash1) is False

    def test_encrypt_decrypt_reading(self):
        data = b'{"speed": 35, "vehicles": 42}'
        encrypted = self.security.encrypt_reading(data)
        assert encrypted != data
        assert len(encrypted) > len(data)
        decrypted = self.security.decrypt_reading(encrypted)
        assert decrypted == data

    def test_encrypt_without_key_raises_error(self):
        security = SecurityManager()
        security._settings = Settings(encryption_key="")
        security._fernet = None
        with pytest.raises(EncryptionError):
            security.encrypt_reading(b"test")

    def test_decrypt_invalid_token_raises_error(self):
        with pytest.raises(EncryptionError):
            self.security.decrypt_reading(b"invalid_token")

    def test_hmac_generate_verify(self):
        payload = b"test payload"
        secret = b"secret_key"
        signature = self.security.generate_hmac(payload, secret)
        assert self.security.verify_hmac(payload, secret, signature) is True
        assert self.security.verify_hmac(payload, b"wrong_secret", signature) is False
        assert (
            self.security.verify_hmac(b"different_payload", secret, signature) is False
        )

    def test_sign_verify_advisory(self):
        advisory_data = b"advisory_001|ROAD_A|CONGESTION_REVIEW"
        signature = self.security.sign_advisory(advisory_data)
        assert self.security.verify_advisory_signature(advisory_data, signature) is True
        assert self.security.verify_advisory_signature(b"different", signature) is False

    def test_sign_advisory_without_key_raises_error(self):
        security = SecurityManager()
        security._settings = Settings(advisory_signing_key="")
        with pytest.raises(SignatureError):
            security.sign_advisory(b"test")

    def test_validate_timestamp(self):
        import time

        now = time.time()
        # Within window (default 300 seconds)
        assert self.security.validate_timestamp(now) is True
        assert self.security.validate_timestamp(now - 100) is True
        assert self.security.validate_timestamp(now + 100) is True
        # Outside window
        assert self.security.validate_timestamp(now - 400) is False
        assert self.security.validate_timestamp(now + 400) is False

    def test_canonicalize_payload(self):
        data = {"b": 2, "a": 1, "c": 3}
        canonical = self.security.canonicalize_payload(data)
        # Keys should be sorted
        assert canonical == b'{"a":1,"b":2,"c":3}'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
