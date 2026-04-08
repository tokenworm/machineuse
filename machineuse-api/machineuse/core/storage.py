"""Storage provider interface and factory for Machineuse v2.0."""

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union


class InstanceStatus(Enum):
    """Instance status enumeration."""

    CREATING = "creating"
    ACTIVE = "active"
    IDLE = "idle"
    DORMANT = "dormant"
    REVIVING = "reviving"
    FAILED = "failed"


@dataclass
class InstanceData:
    """Instance data structure."""

    instance_id: str
    instance_key: str
    subdomain: str
    status: InstanceStatus
    created_at: datetime
    last_activity: Optional[datetime] = None
    idle_timeout_minutes: int = 30
    auto_snapshot: bool = True
    container_name: Optional[str] = None
    ports: Optional[Dict[str, int]] = None
    config: Optional[Dict[str, Any]] = None
    snapshot_path: Optional[str] = None
    revival_count: int = 0
    dormant_since: Optional[datetime] = None
    tags: Optional[Dict[str, str]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "instance_id": self.instance_id,
            "instance_key": self.instance_key,
            "subdomain": self.subdomain,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat() if self.last_activity else None,
            "idle_timeout_minutes": self.idle_timeout_minutes,
            "auto_snapshot": self.auto_snapshot,
            "container_name": self.container_name,
            "ports": self.ports,
            "config": self.config,
            "snapshot_path": self.snapshot_path,
            "revival_count": self.revival_count,
            "dormant_since": self.dormant_since.isoformat() if self.dormant_since else None,
            "tags": self.tags,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "InstanceData":
        """Create from dictionary."""
        return cls(
            instance_id=data["instance_id"],
            instance_key=data["instance_key"],
            subdomain=data["subdomain"],
            status=InstanceStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            last_activity=(
                datetime.fromisoformat(data["last_activity"]) if data.get("last_activity") else None
            ),
            idle_timeout_minutes=data.get("idle_timeout_minutes", 30),
            auto_snapshot=data.get("auto_snapshot", True),
            container_name=data.get("container_name"),
            ports=data.get("ports"),
            config=data.get("config"),
            snapshot_path=data.get("snapshot_path"),
            revival_count=data.get("revival_count", 0),
            dormant_since=(
                datetime.fromisoformat(data["dormant_since"]) if data.get("dormant_since") else None
            ),
            tags=data.get("tags"),
        )


@dataclass
class AccessSession:
    """Access session data structure."""

    session_id: str
    instance_id: str
    instance_key: str
    created_at: datetime
    last_seen: datetime
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    active: bool = True


@dataclass
class SnapshotRecord:
    """Snapshot record data structure."""

    snapshot_id: str
    instance_id: str
    snapshot_type: str  # manual, auto_idle, scheduled
    created_at: datetime
    file_path: str
    size_bytes: int
    metadata: Optional[Dict[str, Any]] = None


class StorageProvider(ABC):
    """Abstract storage provider interface for instance management."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the storage provider (create tables, etc.)."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close the storage provider connection."""
        pass

    # Instance management
    @abstractmethod
    async def create_instance(self, instance_data: InstanceData) -> str:
        """Create instance record, return instance_id."""
        pass

    @abstractmethod
    async def get_instance(self, instance_id: str) -> Optional[InstanceData]:
        """Get instance by ID."""
        pass

    @abstractmethod
    async def get_instance_by_key(self, instance_key: str) -> Optional[InstanceData]:
        """Get instance by access key."""
        pass

    @abstractmethod
    async def update_instance(self, instance_id: str, updates: Dict[str, Any]) -> bool:
        """Update instance data."""
        pass

    @abstractmethod
    async def list_instances(
        self,
        filters: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[InstanceData]:
        """List instances with optional filtering."""
        pass

    @abstractmethod
    async def delete_instance(self, instance_id: str) -> bool:
        """Delete instance record."""
        pass

    @abstractmethod
    async def count_instances(self, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count instances matching filters."""
        pass

    # Session management
    @abstractmethod
    async def create_session(self, session: AccessSession) -> str:
        """Create access session record."""
        pass

    @abstractmethod
    async def get_session(self, session_id: str) -> Optional[AccessSession]:
        """Get session by ID."""
        pass

    @abstractmethod
    async def update_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update session data."""
        pass

    @abstractmethod
    async def list_sessions(self, instance_id: str) -> List[AccessSession]:
        """List sessions for an instance."""
        pass

    @abstractmethod
    async def cleanup_sessions(self, max_age_hours: int = 24) -> int:
        """Clean up old sessions, return count of cleaned sessions."""
        pass

    # Snapshot management
    @abstractmethod
    async def create_snapshot_record(self, snapshot: SnapshotRecord) -> str:
        """Create snapshot record."""
        pass

    @abstractmethod
    async def get_snapshot(self, snapshot_id: str) -> Optional[SnapshotRecord]:
        """Get snapshot by ID."""
        pass

    @abstractmethod
    async def list_snapshots(self, instance_id: str) -> List[SnapshotRecord]:
        """List snapshots for an instance."""
        pass

    @abstractmethod
    async def delete_snapshot_record(self, snapshot_id: str) -> bool:
        """Delete snapshot record."""
        pass

    # Utility methods
    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """Check storage provider health."""
        pass

    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        pass


class StorageProviderFactory:
    """Factory for creating storage provider instances."""

    _providers = {}

    @classmethod
    def register_provider(cls, name: str, provider_class: type):
        """Register a storage provider class."""
        cls._providers[name] = provider_class

    @classmethod
    def create_provider(cls, provider_type: str, **kwargs) -> StorageProvider:
        """Create a storage provider instance."""
        if provider_type not in cls._providers:
            raise ValueError(f"Unknown storage provider type: {provider_type}")

        provider_class = cls._providers[provider_type]
        return provider_class(**kwargs)

    @classmethod
    def list_providers(cls) -> List[str]:
        """List available provider types."""
        return list(cls._providers.keys())


# Connection management for providers that need it
class ConnectionMixin:
    """Mixin for storage providers that need connection management."""

    def __init__(self):
        self._connection = None
        self._connection_lock = asyncio.Lock()

    async def _get_connection(self):
        """Get or create database connection."""
        if self._connection is None:
            async with self._connection_lock:
                if self._connection is None:
                    self._connection = await self._create_connection()
        return self._connection

    @abstractmethod
    async def _create_connection(self):
        """Create a new database connection."""
        pass

    async def close(self):
        """Close the database connection."""
        if self._connection:
            await self._close_connection(self._connection)
            self._connection = None

    @abstractmethod
    async def _close_connection(self, connection):
        """Close a specific connection."""
        pass


# Storage exceptions
class StorageError(Exception):
    """Base storage error."""

    pass


class InstanceNotFoundError(StorageError):
    """Instance not found error."""

    pass


class DuplicateInstanceError(StorageError):
    """Duplicate instance error."""

    pass


class InvalidInstanceKeyError(StorageError):
    """Invalid instance key error."""

    pass


class StorageConnectionError(StorageError):
    """Storage connection error."""

    pass
