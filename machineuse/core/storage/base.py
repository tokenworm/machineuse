"""Abstract storage interfaces for flexible backend support."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from ..storage import AccessSession, InstanceData, InstanceStatus, SnapshotRecord


@dataclass
class MetricsData:
    """Time-series metrics data point."""

    node_id: str
    instance_id: Optional[str]
    timestamp: datetime
    metric_type: str  # "cpu", "memory", "network", "disk"
    value: float
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class MetricsQuery:
    """Query parameters for metrics retrieval."""

    node_id: Optional[str] = None
    instance_id: Optional[str] = None
    metric_types: Optional[List[str]] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    limit: Optional[int] = None


@dataclass
class NodeData:
    """Node registration and status data."""

    node_id: str
    address: str
    capabilities: Dict[str, Any]
    status: str  # "healthy", "unhealthy", "offline"
    registered_at: datetime
    last_heartbeat: Optional[datetime] = None
    current_load: Optional[Dict[str, float]] = None
    instance_count: int = 0


@dataclass
class InstanceAssignment:
    """Maps instances to nodes."""

    instance_id: str
    node_id: str
    assigned_at: datetime
    status: str  # "assigned", "migrating", "failed"


class StorageProvider(ABC):
    """Abstract storage interface for operational data."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the storage backend (create tables, etc.)."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close storage connections."""
        pass

    # Instance management
    @abstractmethod
    async def store_instance(self, instance: InstanceData) -> str:
        """Store instance data, return instance_id."""
        pass

    @abstractmethod
    async def get_instance(self, instance_id: str) -> Optional[InstanceData]:
        """Retrieve instance by ID."""
        pass

    @abstractmethod
    async def get_instance_by_key(self, instance_key: str) -> Optional[InstanceData]:
        """Retrieve instance by access key."""
        pass

    @abstractmethod
    async def update_instance(self, instance_id: str, updates: Dict[str, Any]) -> bool:
        """Update instance data."""
        pass

    @abstractmethod
    async def list_instances(self, filters: Optional[Dict[str, Any]] = None) -> List[InstanceData]:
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
        """Create access session."""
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
        """List sessions for instance."""
        pass

    @abstractmethod
    async def cleanup_sessions(self, max_age_hours: int = 24) -> int:
        """Clean up old sessions."""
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
        """List snapshots for instance."""
        pass

    @abstractmethod
    async def delete_snapshot_record(self, snapshot_id: str) -> bool:
        """Delete snapshot record."""
        pass

    # Health and stats
    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """Check storage health."""
        pass

    @abstractmethod
    async def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        pass


class DistributedStorageProvider(StorageProvider):
    """Extended storage interface for distributed systems."""

    # Node management
    @abstractmethod
    async def register_node(self, node: NodeData) -> bool:
        """Register a new node."""
        pass

    @abstractmethod
    async def update_node(self, node_id: str, updates: Dict[str, Any]) -> bool:
        """Update node status/metadata."""
        pass

    @abstractmethod
    async def get_node(self, node_id: str) -> Optional[NodeData]:
        """Get node information."""
        pass

    @abstractmethod
    async def list_nodes(self, filters: Optional[Dict[str, Any]] = None) -> List[NodeData]:
        """List nodes with optional filtering."""
        pass

    @abstractmethod
    async def remove_node(self, node_id: str) -> bool:
        """Remove node registration."""
        pass

    # Instance assignment management
    @abstractmethod
    async def assign_instance(self, instance_id: str, node_id: str) -> bool:
        """Assign instance to node."""
        pass

    @abstractmethod
    async def get_instance_assignment(self, instance_id: str) -> Optional[InstanceAssignment]:
        """Get instance assignment."""
        pass

    @abstractmethod
    async def list_node_instances(self, node_id: str) -> List[InstanceAssignment]:
        """List instances assigned to node."""
        pass

    @abstractmethod
    async def reassign_instance(self, instance_id: str, new_node_id: str) -> bool:
        """Reassign instance to different node."""
        pass

    @abstractmethod
    async def cleanup_assignments(self, node_id: str) -> int:
        """Clean up assignments for removed node."""
        pass


class AnalyticsProvider(ABC):
    """Abstract interface for analytics/metrics storage."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize analytics storage."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close analytics connections."""
        pass

    @abstractmethod
    async def record_metrics(self, metrics: List[MetricsData]) -> None:
        """Store multiple metrics data points."""
        pass

    @abstractmethod
    async def record_metric(self, metric: MetricsData) -> None:
        """Store single metrics data point."""
        pass

    @abstractmethod
    async def query_metrics(self, query: MetricsQuery) -> List[MetricsData]:
        """Query metrics with filters."""
        pass

    @abstractmethod
    async def aggregate_metrics(
        self,
        node_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        group_by: str = "hour",
    ) -> Dict[str, Any]:
        """Get aggregated metrics."""
        pass

    @abstractmethod
    async def cleanup_old_metrics(self, days: int = 30) -> int:
        """Clean up old metrics data."""
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """Check analytics storage health."""
        pass


class StorageFactory:
    """Factory for creating storage providers."""

    _providers = {
        "sqlite": "machineuse.core.storage.sqlite_provider.SQLiteProvider",
        "postgresql": "machineuse.core.storage.postgresql_provider.PostgreSQLProvider",
        "distributed_sqlite": "machineuse.core.storage.sqlite_provider.DistributedSQLiteProvider",
        "distributed_postgresql": "machineuse.core.storage.postgresql_provider.PostgreSQLProvider",
    }

    _analytics_providers = {
        "duckdb": "machineuse.core.storage.duckdb_provider.DuckDBAnalyticsProvider",
        "postgresql": "machineuse.core.storage.postgresql_provider.PostgreSQLAnalyticsProvider",
    }

    @classmethod
    def create_storage(
        cls, provider_type: str, connection_string: str, distributed: bool = False
    ) -> StorageProvider:
        """Create operational storage provider."""
        key = f"distributed_{provider_type}" if distributed else provider_type

        if key not in cls._providers:
            raise ValueError(f"Unknown storage provider: {key}")

        # Dynamic import to avoid circular dependencies
        module_path, class_name = cls._providers[key].rsplit(".", 1)
        module = __import__(module_path, fromlist=[class_name])
        provider_class = getattr(module, class_name)

        return provider_class(connection_string)

    @classmethod
    def create_analytics(cls, provider_type: str, connection_string: str) -> AnalyticsProvider:
        """Create analytics storage provider."""
        if provider_type not in cls._analytics_providers:
            raise ValueError(f"Unknown analytics provider: {provider_type}")

        # Dynamic import
        module_path, class_name = cls._analytics_providers[provider_type].rsplit(".", 1)
        module = __import__(module_path, fromlist=[class_name])
        provider_class = getattr(module, class_name)

        return provider_class(connection_string)

    @classmethod
    def create_control_plane_storage(cls, config: Dict[str, Any]) -> Dict[str, Any]:
        """Create storage for control plane (both operational and analytics)."""
        storage_type = config.get("type", "sqlite")
        connection_string = config.get("connection_string")
        analytics_type = config.get("analytics_type", "duckdb")
        analytics_connection = config.get(
            "analytics_connection_string", f"{connection_string}_analytics.db"
        )

        return {
            "operational": cls.create_storage(storage_type, connection_string, distributed=True),
            "analytics": cls.create_analytics(analytics_type, analytics_connection),
        }

    @classmethod
    def create_worker_storage(
        cls, node_id: str, data_dir: str = "/var/lib/machineuse"
    ) -> Dict[str, Any]:
        """Create storage for worker node (always SQLite + DuckDB)."""
        import os

        operational_path = os.path.join(data_dir, f"{node_id}.db")
        analytics_path = os.path.join(data_dir, f"{node_id}_analytics.db")

        return {
            "operational": cls.create_storage("sqlite", operational_path, distributed=False),
            "analytics": cls.create_analytics("duckdb", analytics_path),
        }


# Storage exceptions
class StorageError(Exception):
    """Base storage error."""

    pass


class InstanceNotFoundError(StorageError):
    """Instance not found error."""

    pass


class NodeNotFoundError(StorageError):
    """Node not found error."""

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


class NodeRegistrationError(StorageError):
    """Node registration error."""

    pass
