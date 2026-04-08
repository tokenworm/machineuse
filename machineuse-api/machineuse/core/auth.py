"""Authentication system for Machineuse v2.0."""

import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple

import bcrypt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from .storage import (
    AccessSession,
    InstanceData,
    InstanceNotFoundError,
    InvalidInstanceKeyError,
    StorageProvider,
)


class InstanceKeyManager:
    """Manages instance-specific authentication keys."""

    def __init__(self, secret_key: bytes):
        """Initialize with master secret key."""
        self.secret_key = secret_key
        self.cipher = Fernet(secret_key)

    @classmethod
    def generate_secret_key(cls) -> bytes:
        """Generate a new master secret key."""
        return Fernet.generate_key()

    @classmethod
    def from_password(cls, password: str, salt: Optional[bytes] = None) -> "InstanceKeyManager":
        """Create key manager from password."""
        if salt is None:
            salt = b"machineuse_v2_salt"  # Use consistent salt for reproducibility

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(password.encode()))
        return cls(key)

    def generate_instance_key(
        self, instance_id: str, additional_data: Optional[Dict] = None
    ) -> str:
        """Generate secure instance key."""
        key_data = {
            "instance_id": instance_id,
            "created_at": datetime.now().isoformat(),
            "nonce": secrets.token_hex(16),
            "version": "v2.0",
        }

        if additional_data:
            key_data["data"] = additional_data

        # Encrypt the key data
        payload = json.dumps(key_data).encode()
        encrypted = self.cipher.encrypt(payload)

        # Create URL-safe base64 encoded key with prefix
        encoded = base64.urlsafe_b64encode(encrypted).decode().rstrip("=")
        return f"mkey_{encoded}"

    def validate_instance_key(self, key: str) -> Tuple[bool, Optional[Dict]]:
        """Validate instance key and return decoded data."""
        try:
            if not key.startswith("mkey_"):
                return False, None

            # Remove prefix and decode
            encoded_data = key[5:]  # Remove "mkey_" prefix

            # Add padding if necessary
            padding = 4 - (len(encoded_data) % 4)
            if padding != 4:
                encoded_data += "=" * padding

            encrypted = base64.urlsafe_b64decode(encoded_data)

            # Decrypt and parse
            decrypted = self.cipher.decrypt(encrypted)
            key_data = json.loads(decrypted.decode())

            # Validate structure
            required_fields = ["instance_id", "created_at", "nonce", "version"]
            if not all(field in key_data for field in required_fields):
                return False, None

            # Validate version
            if key_data["version"] != "v2.0":
                return False, None

            return True, key_data

        except Exception:
            return False, None

    def extract_instance_id(self, key: str) -> Optional[str]:
        """Extract instance ID from key without full validation."""
        valid, data = self.validate_instance_key(key)
        if valid and data:
            return data["instance_id"]
        return None

    def generate_session_id(self, instance_id: str, ip_address: str) -> str:
        """Generate session ID for tracking."""
        data = f"{instance_id}:{ip_address}:{datetime.now().isoformat()}:{secrets.token_hex(8)}"
        return hashlib.sha256(data.encode()).hexdigest()[:16]


class AuthenticationManager:
    """Manages authentication for instances and sessions."""

    def __init__(self, storage: StorageProvider, key_manager: InstanceKeyManager):
        """Initialize authentication manager."""
        self.storage = storage
        self.key_manager = key_manager

    async def authenticate_instance_key(self, key: str) -> Optional[InstanceData]:
        """Authenticate instance key and return instance data."""
        try:
            # Validate key format and extract data
            valid, key_data = self.key_manager.validate_instance_key(key)
            if not valid or not key_data:
                raise InvalidInstanceKeyError("Invalid key format")

            instance_id = key_data["instance_id"]

            # Get instance from storage
            instance = await self.storage.get_instance_by_key(key)
            if not instance:
                raise InstanceNotFoundError(f"Instance not found for key")

            # Verify instance_id matches
            if instance.instance_id != instance_id:
                raise InvalidInstanceKeyError("Key instance ID mismatch")

            return instance

        except (InvalidInstanceKeyError, InstanceNotFoundError):
            raise
        except Exception as e:
            raise InvalidInstanceKeyError(f"Authentication failed: {e}")

    async def create_session(
        self, instance_id: str, instance_key: str, ip_address: str, user_agent: Optional[str] = None
    ) -> AccessSession:
        """Create authenticated session."""
        # Generate session ID
        session_id = self.key_manager.generate_session_id(instance_id, ip_address)

        # Create session record
        session = AccessSession(
            session_id=session_id,
            instance_id=instance_id,
            instance_key=instance_key,
            created_at=datetime.now(),
            last_seen=datetime.now(),
            ip_address=ip_address,
            user_agent=user_agent,
            active=True,
        )

        # Store session
        await self.storage.create_session(session)
        return session

    async def update_session_activity(self, session_id: str) -> bool:
        """Update session last seen timestamp."""
        return await self.storage.update_session(session_id, {"last_seen": datetime.now()})

    async def get_active_sessions(self, instance_id: str) -> list[AccessSession]:
        """Get active sessions for instance."""
        sessions = await self.storage.list_sessions(instance_id)
        return [s for s in sessions if s.active]

    async def revoke_session(self, session_id: str) -> bool:
        """Revoke (deactivate) a session."""
        return await self.storage.update_session(session_id, {"active": False})

    async def cleanup_old_sessions(self, max_age_hours: int = 24) -> int:
        """Clean up old inactive sessions."""
        return await self.storage.cleanup_sessions(max_age_hours)


class RateLimiter:
    """Simple in-memory rate limiter for authentication attempts."""

    def __init__(self, max_attempts: int = 10, window_minutes: int = 15):
        """Initialize rate limiter."""
        self.max_attempts = max_attempts
        self.window_minutes = window_minutes
        self.attempts = {}  # ip_address -> list of attempt timestamps

    def is_rate_limited(self, ip_address: str) -> bool:
        """Check if IP address is rate limited."""
        now = datetime.now()
        window_start = now - timedelta(minutes=self.window_minutes)

        # Clean up old attempts
        if ip_address in self.attempts:
            self.attempts[ip_address] = [
                attempt for attempt in self.attempts[ip_address] if attempt > window_start
            ]

        # Check current attempt count
        current_attempts = len(self.attempts.get(ip_address, []))
        return current_attempts >= self.max_attempts

    def record_attempt(self, ip_address: str):
        """Record authentication attempt."""
        if ip_address not in self.attempts:
            self.attempts[ip_address] = []

        self.attempts[ip_address].append(datetime.now())

    def reset_attempts(self, ip_address: str):
        """Reset attempts for IP address (on successful auth)."""
        if ip_address in self.attempts:
            del self.attempts[ip_address]


class SecurityHeaders:
    """Security headers for API responses."""

    @staticmethod
    def get_security_headers() -> Dict[str, str]:
        """Get recommended security headers."""
        return {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
            "Content-Security-Policy": "default-src 'self'",
            "Referrer-Policy": "strict-origin-when-cross-origin",
        }


# Utility functions for FastAPI integration
def create_auth_manager(
    storage: StorageProvider, secret_key: Optional[bytes] = None
) -> AuthenticationManager:
    """Create authentication manager with default configuration."""
    if secret_key is None:
        # In production, this should come from environment variables
        secret_key = InstanceKeyManager.generate_secret_key()

    key_manager = InstanceKeyManager(secret_key)
    return AuthenticationManager(storage, key_manager)


def hash_password(password: str) -> str:
    """Hash password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """Verify password against hash."""
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
