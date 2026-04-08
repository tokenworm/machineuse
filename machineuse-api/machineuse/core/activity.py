"""Activity monitoring system for Machineuse v2.0."""

import asyncio
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import docker
import psutil

from ..models.v2 import ActivityEvent, ResourceUsage
from .storage import InstanceData, InstanceStatus, StorageProvider


class ActivityType(Enum):
    """Types of activity events."""

    BROWSER_REQUEST = "browser_request"
    CONTAINER_CPU = "container_cpu"
    CONTAINER_MEMORY = "container_memory"
    CONTAINER_NETWORK = "container_network"
    API_ACCESS = "api_access"
    SESSION_CREATE = "session_create"
    SESSION_UPDATE = "session_update"


@dataclass
class ActivityData:
    """Internal activity data structure."""

    instance_id: str
    activity_type: ActivityType
    timestamp: datetime
    value: float
    metadata: Optional[Dict[str, Any]] = None


class ContainerMonitor:
    """Monitors container resource usage and activity."""

    def __init__(self):
        self.docker_client = docker.from_env()

    async def get_container_stats(self, container_name: str) -> Optional[ResourceUsage]:
        """Get current container resource usage."""
        try:
            container = self.docker_client.containers.get(container_name)
            if container.status != "running":
                return None

            stats = container.stats(stream=False)

            # Calculate CPU percentage
            cpu_delta = (
                stats["cpu_stats"]["cpu_usage"]["total_usage"]
                - stats["precpu_stats"]["cpu_usage"]["total_usage"]
            )
            system_delta = (
                stats["cpu_stats"]["system_cpu_usage"] - stats["precpu_stats"]["system_cpu_usage"]
            )

            cpu_percent = 0.0
            if system_delta > 0:
                cpu_percent = (cpu_delta / system_delta) * 100.0

            # Memory usage in MB
            memory_usage = stats["memory_stats"]["usage"] / (1024 * 1024)

            # Disk usage in MB (estimate from container size)
            disk_usage = 0.0
            try:
                disk_usage = sum(
                    layer["Size"]
                    for layer in container.attrs["GraphDriver"]["Data"].get("LowerDir", [])
                ) / (1024 * 1024)
            except (KeyError, TypeError):
                pass

            # Network activity detection
            network_active = False
            if "networks" in stats:
                for network_stats in stats["networks"].values():
                    if network_stats["rx_bytes"] > 0 or network_stats["tx_bytes"] > 0:
                        network_active = True
                        break

            return ResourceUsage(
                cpu_percent=cpu_percent,
                memory_mb=memory_usage,
                disk_mb=disk_usage,
                network_active=network_active,
            )

        except Exception:
            return None

    async def is_container_active(
        self, container_name: str, thresholds: Dict[str, float]
    ) -> Tuple[bool, Optional[ResourceUsage]]:
        """Check if container shows signs of activity."""
        stats = await self.get_container_stats(container_name)
        if not stats:
            return False, None

        # Check against activity thresholds
        cpu_threshold = thresholds.get("cpu_percent", 5.0)
        memory_threshold = thresholds.get("memory_mb", 100.0)

        is_active = (
            stats.cpu_percent > cpu_threshold
            or stats.memory_mb > memory_threshold
            or stats.network_active
        )

        return is_active, stats


class ActivityMonitor:
    """Main activity monitoring system."""

    def __init__(self, storage: StorageProvider, duckdb_path: str = "/tmp/machineuse_analytics.db"):
        self.storage = storage
        self.duckdb_path = duckdb_path
        self.container_monitor = ContainerMonitor()
        self.activity_thresholds = {
            "cpu_percent": 5.0,
            "memory_mb": 100.0,
            "idle_threshold_minutes": 5,
            "dormant_threshold_minutes": 30,
        }
        self._monitoring_tasks = {}

    async def initialize(self):
        """Initialize activity monitoring."""
        import duckdb

        # Initialize DuckDB for analytics storage
        self.conn = duckdb.connect(self.duckdb_path)

        # Create activity events table
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS activity_events (
                id BIGINT PRIMARY KEY,
                instance_id VARCHAR,
                activity_type VARCHAR,
                timestamp TIMESTAMP,
                value DOUBLE,
                metadata JSON,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """
        )

        # Create resource usage table for time series data
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS resource_usage (
                id BIGINT PRIMARY KEY,
                instance_id VARCHAR,
                timestamp TIMESTAMP,
                cpu_percent DOUBLE,
                memory_mb DOUBLE,
                disk_mb DOUBLE,
                network_active BOOLEAN,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """
        )

        # Create indices for performance
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_activity_instance_time ON activity_events(instance_id, timestamp)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_resource_instance_time ON resource_usage(instance_id, timestamp)"
        )

    async def record_activity(
        self,
        instance_id: str,
        activity_type: ActivityType,
        value: float = 1.0,
        metadata: Optional[Dict] = None,
    ):
        """Record an activity event."""
        activity_data = ActivityData(
            instance_id=instance_id,
            activity_type=activity_type,
            timestamp=datetime.now(),
            value=value,
            metadata=metadata,
        )

        # Store in DuckDB
        self.conn.execute(
            """
            INSERT INTO activity_events (instance_id, activity_type, timestamp, value, metadata)
            VALUES (?, ?, ?, ?, ?)
        """,
            (
                activity_data.instance_id,
                activity_data.activity_type.value,
                activity_data.timestamp,
                activity_data.value,
                json.dumps(activity_data.metadata) if activity_data.metadata else None,
            ),
        )

        # Update instance last_activity in operational storage
        await self.storage.update_instance(instance_id, {"last_activity": activity_data.timestamp})

    async def record_resource_usage(self, instance_id: str, usage: ResourceUsage):
        """Record resource usage data point."""
        self.conn.execute(
            """
            INSERT INTO resource_usage (instance_id, timestamp, cpu_percent, memory_mb, disk_mb, network_active)
            VALUES (?, ?, ?, ?, ?, ?)
        """,
            (
                instance_id,
                datetime.now(),
                usage.cpu_percent,
                usage.memory_mb,
                usage.disk_mb,
                usage.network_active,
            ),
        )

    async def start_monitoring_instance(self, instance_id: str):
        """Start monitoring an instance."""
        if instance_id in self._monitoring_tasks:
            return  # Already monitoring

        task = asyncio.create_task(self._monitor_instance_loop(instance_id))
        self._monitoring_tasks[instance_id] = task

    async def stop_monitoring_instance(self, instance_id: str):
        """Stop monitoring an instance."""
        if instance_id in self._monitoring_tasks:
            task = self._monitoring_tasks[instance_id]
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            del self._monitoring_tasks[instance_id]

    async def _monitor_instance_loop(self, instance_id: str):
        """Main monitoring loop for a single instance."""
        while True:
            try:
                instance = await self.storage.get_instance(instance_id)
                if not instance or instance.status in [
                    InstanceStatus.FAILED,
                    InstanceStatus.DORMANT,
                ]:
                    break

                if instance.container_name:
                    # Check container activity
                    is_active, usage = await self.container_monitor.is_container_active(
                        instance.container_name, self.activity_thresholds
                    )

                    if usage:
                        await self.record_resource_usage(instance_id, usage)

                    # Record container activity if detected
                    if is_active and usage:
                        if usage.cpu_percent > self.activity_thresholds["cpu_percent"]:
                            await self.record_activity(
                                instance_id, ActivityType.CONTAINER_CPU, usage.cpu_percent
                            )

                        if usage.network_active:
                            await self.record_activity(
                                instance_id, ActivityType.CONTAINER_NETWORK, 1.0
                            )

                # Check if instance should transition to idle/dormant
                await self._check_idle_transition(instance)

                # Wait before next check
                await asyncio.sleep(30)  # Check every 30 seconds

            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"Error monitoring instance {instance_id}: {e}")
                await asyncio.sleep(60)  # Wait longer on error

    async def _check_idle_transition(self, instance: InstanceData):
        """Check if instance should transition to idle or dormant state."""
        if not instance.last_activity:
            return

        now = datetime.now()
        idle_minutes = (now - instance.last_activity).total_seconds() / 60

        idle_threshold = self.activity_thresholds["idle_threshold_minutes"]
        dormant_threshold = self.activity_thresholds["dormant_threshold_minutes"]

        # Transition to idle
        if instance.status == InstanceStatus.ACTIVE and idle_minutes > idle_threshold:
            await self.storage.update_instance(
                instance.instance_id, {"status": InstanceStatus.IDLE.value}
            )
            await self.record_activity(
                instance.instance_id,
                ActivityType.API_ACCESS,
                0.0,
                {"event": "transition_to_idle", "idle_minutes": idle_minutes},
            )

        # Transition to dormant (if auto_snapshot enabled)
        elif (
            instance.status == InstanceStatus.IDLE
            and instance.auto_snapshot
            and idle_minutes > dormant_threshold
        ):
            await self.storage.update_instance(
                instance.instance_id, {"status": InstanceStatus.DORMANT.value, "dormant_since": now}
            )
            await self.record_activity(
                instance.instance_id,
                ActivityType.API_ACCESS,
                0.0,
                {"event": "transition_to_dormant", "idle_minutes": idle_minutes},
            )

    async def get_instance_activity_summary(
        self, instance_id: str, hours: int = 24
    ) -> Dict[str, Any]:
        """Get activity summary for an instance."""
        since = datetime.now() - timedelta(hours=hours)

        # Get activity events
        activity_result = self.conn.execute(
            """
            SELECT activity_type, COUNT(*) as count, AVG(value) as avg_value
            FROM activity_events
            WHERE instance_id = ? AND timestamp >= ?
            GROUP BY activity_type
        """,
            (instance_id, since),
        ).fetchall()

        # Get resource usage stats
        resource_result = self.conn.execute(
            """
            SELECT
                AVG(cpu_percent) as avg_cpu,
                MAX(cpu_percent) as max_cpu,
                AVG(memory_mb) as avg_memory,
                MAX(memory_mb) as max_memory,
                COUNT(CASE WHEN network_active THEN 1 END) as network_active_count,
                COUNT(*) as total_samples
            FROM resource_usage
            WHERE instance_id = ? AND timestamp >= ?
        """,
            (instance_id, since),
        ).fetchone()

        activity_summary = {
            activity_type: {"count": count, "avg_value": avg_value}
            for activity_type, count, avg_value in activity_result
        }

        resource_summary = {}
        if resource_result:
            resource_summary = {
                "avg_cpu": resource_result[0] or 0,
                "max_cpu": resource_result[1] or 0,
                "avg_memory": resource_result[2] or 0,
                "max_memory": resource_result[3] or 0,
                "network_active_ratio": (resource_result[4] or 0) / max(resource_result[5] or 1, 1),
                "total_samples": resource_result[5] or 0,
            }

        return {
            "instance_id": instance_id,
            "period_hours": hours,
            "activity_events": activity_summary,
            "resource_usage": resource_summary,
            "generated_at": datetime.now().isoformat(),
        }

    async def get_idle_instances(self, threshold_minutes: int = None) -> List[InstanceData]:
        """Get instances that have been idle for specified duration."""
        if threshold_minutes is None:
            threshold_minutes = self.activity_thresholds["idle_threshold_minutes"]

        threshold_time = datetime.now() - timedelta(minutes=threshold_minutes)

        instances = await self.storage.list_instances(
            {"status": [InstanceStatus.ACTIVE.value, InstanceStatus.IDLE.value]}
        )

        idle_instances = []
        for instance in instances:
            if not instance.last_activity or instance.last_activity < threshold_time:
                idle_instances.append(instance)

        return idle_instances

    async def cleanup_old_data(self, days: int = 30):
        """Clean up old activity data."""
        cutoff = datetime.now() - timedelta(days=days)

        # Clean activity events
        activity_deleted = self.conn.execute(
            """
            DELETE FROM activity_events WHERE timestamp < ?
        """,
            (cutoff,),
        ).rowcount

        # Clean resource usage (keep more granular, so maybe shorter retention)
        resource_deleted = self.conn.execute(
            """
            DELETE FROM resource_usage WHERE timestamp < ?
        """,
            (cutoff,),
        ).rowcount

        return {
            "activity_events_deleted": activity_deleted,
            "resource_usage_deleted": resource_deleted,
            "cutoff_date": cutoff.isoformat(),
        }

    async def close(self):
        """Close monitoring and cleanup."""
        # Cancel all monitoring tasks
        for task in self._monitoring_tasks.values():
            task.cancel()

        # Wait for tasks to complete
        if self._monitoring_tasks:
            await asyncio.gather(*self._monitoring_tasks.values(), return_exceptions=True)

        # Close DuckDB connection
        if hasattr(self, "conn"):
            self.conn.close()


# Utility functions
async def create_activity_monitor(
    storage: StorageProvider, duckdb_path: str = None
) -> ActivityMonitor:
    """Create and initialize activity monitor."""
    if duckdb_path is None:
        duckdb_path = "/tmp/machineuse_analytics.db"

    monitor = ActivityMonitor(storage, duckdb_path)
    await monitor.initialize()
    return monitor
