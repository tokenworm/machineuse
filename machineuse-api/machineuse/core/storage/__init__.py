"""Storage module for Machineuse distributed system."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Dict, Optional, Any


class InstanceStatus(Enum):
    """Container instance status."""
    PENDING = "pending"
    CREATED = "created"
    RUNNING = "running"
    STOPPED = "stopped"
    DORMANT = "dormant"
    FAILED = "failed"
    DELETED = "deleted"


@dataclass
class InstanceData:
    """Container instance data."""
    instance_id: str
    instance_key: str
    image: str
    config: Dict[str, Any]
    status: InstanceStatus
    created_at: datetime
    updated_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    stopped_at: Optional[datetime] = None
    dormant_at: Optional[datetime] = None
    node_id: Optional[str] = None
    subdomain: Optional[str] = None
    debug_port: Optional[int] = None
    stream_port: Optional[int] = None
    error_message: Optional[str] = None


@dataclass
class AccessSession:
    """User access session data."""
    session_id: str
    instance_id: str
    user_id: Optional[str]
    created_at: datetime
    expires_at: datetime
    last_activity: Optional[datetime] = None
    session_data: Optional[Dict[str, Any]] = None


@dataclass
class SnapshotRecord:
    """Container snapshot record."""
    snapshot_id: str
    instance_id: str
    created_at: datetime
    file_path: str
    size_bytes: int
    compression: str
    metadata: Optional[Dict[str, Any]] = None


# Re-export from base module for convenience
from .base import (
    StorageProvider,
    DistributedStorageProvider,
    AnalyticsProvider,
    StorageFactory,
    MetricsData,
    MetricsQuery,
    NodeData,
    InstanceAssignment,
    # Exceptions
    StorageError,
    InstanceNotFoundError,
    NodeNotFoundError,
    DuplicateInstanceError,
    InvalidInstanceKeyError,
    StorageConnectionError,
    NodeRegistrationError,
)

__all__ = [
    # Data classes
    "InstanceStatus",
    "InstanceData",
    "AccessSession",
    "SnapshotRecord",
    "MetricsData",
    "MetricsQuery",
    "NodeData",
    "InstanceAssignment",
    # Provider interfaces
    "StorageProvider",
    "DistributedStorageProvider",
    "AnalyticsProvider",
    "StorageFactory",
    # Exceptions
    "StorageError",
    "InstanceNotFoundError",
    "NodeNotFoundError",
    "DuplicateInstanceError",
    "InvalidInstanceKeyError",
    "StorageConnectionError",
    "NodeRegistrationError",
]