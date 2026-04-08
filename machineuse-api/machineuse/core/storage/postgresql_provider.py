"""PostgreSQL storage provider for distributed Machineuse system."""

import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import asyncpg
from asyncpg import Pool

from . import (
    AccessSession,
    InstanceData,
    InstanceStatus,
    SnapshotRecord,
)
from .base import (
    AnalyticsProvider,
    DistributedStorageProvider,
    InstanceAssignment,
    MetricsData,
    MetricsQuery,
    NodeData,
    StorageConnectionError,
    StorageError,
)

logger = logging.getLogger(__name__)


class PostgreSQLProvider(DistributedStorageProvider):
    """PostgreSQL-based storage provider for distributed operations."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.pool: Optional[Pool] = None

    async def initialize(self) -> None:
        """Initialize PostgreSQL connection pool and create tables."""
        try:
            self.pool = await asyncpg.create_pool(
                self.connection_string,
                min_size=5,
                max_size=20,
                command_timeout=60
            )

            # Create tables
            await self._create_tables()
            logger.info("PostgreSQL storage provider initialized")

        except Exception as e:
            raise StorageConnectionError(f"Failed to connect to PostgreSQL: {e}")

    async def close(self) -> None:
        """Close database connections."""
        if self.pool:
            await self.pool.close()
            self.pool = None

    async def _create_tables(self) -> None:
        """Create database tables."""
        async with self.pool.acquire() as conn:
            # Instances table
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS instances (
                    instance_id VARCHAR(255) PRIMARY KEY,
                    instance_key VARCHAR(255) UNIQUE NOT NULL,
                    image VARCHAR(255) NOT NULL,
                    config JSONB NOT NULL DEFAULT '{}',
                    status VARCHAR(50) NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    updated_at TIMESTAMP WITH TIME ZONE,
                    started_at TIMESTAMP WITH TIME ZONE,
                    stopped_at TIMESTAMP WITH TIME ZONE,
                    dormant_at TIMESTAMP WITH TIME ZONE,
                    node_id VARCHAR(255),
                    subdomain VARCHAR(255),
                    debug_port INTEGER,
                    stream_port INTEGER,
                    error_message TEXT
                )
            """)

            # Access sessions table
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS access_sessions (
                    session_id VARCHAR(255) PRIMARY KEY,
                    instance_id VARCHAR(255) NOT NULL,
                    user_id VARCHAR(255),
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    last_activity TIMESTAMP WITH TIME ZONE,
                    session_data JSONB DEFAULT '{}'
                )
            """)

            # Snapshots table
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    snapshot_id VARCHAR(255) PRIMARY KEY,
                    instance_id VARCHAR(255) NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    file_path VARCHAR(500) NOT NULL,
                    size_bytes BIGINT NOT NULL,
                    compression VARCHAR(50) NOT NULL,
                    metadata JSONB DEFAULT '{}'
                )
            """)

            # Nodes table (distributed)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS nodes (
                    node_id VARCHAR(255) PRIMARY KEY,
                    address VARCHAR(255) NOT NULL,
                    capabilities JSONB NOT NULL DEFAULT '{}',
                    status VARCHAR(50) NOT NULL,
                    registered_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    last_heartbeat TIMESTAMP WITH TIME ZONE,
                    current_load JSONB DEFAULT '{}',
                    instance_count INTEGER DEFAULT 0
                )
            """)

            # Instance assignments table (distributed)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS instance_assignments (
                    instance_id VARCHAR(255) PRIMARY KEY,
                    node_id VARCHAR(255) NOT NULL,
                    assigned_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    status VARCHAR(50) NOT NULL DEFAULT 'assigned'
                )
            """)

            # Create indexes
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_instances_status ON instances(status)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_instances_node_id ON instances(node_id)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_instance ON access_sessions(instance_id)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_instance ON snapshots(instance_id)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_status ON nodes(status)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_assignments_node ON instance_assignments(node_id)")

    # Instance management methods
    async def store_instance(self, instance: InstanceData) -> str:
        """Store instance data and return generated ID."""
        instance_id = f"inst_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]}"

        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO instances (
                    instance_id, instance_key, image, config, status, created_at,
                    node_id, subdomain, debug_port, stream_port
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
            """, instance_id, instance.instance_key, instance.image,
                json.dumps(instance.config), instance.status.value, instance.created_at,
                instance.node_id, instance.subdomain, instance.debug_port, instance.stream_port)

        return instance_id

    async def get_instance(self, instance_id: str) -> Optional[InstanceData]:
        """Retrieve instance by ID."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM instances WHERE instance_id = $1", instance_id)

        if not row:
            return None

        return self._row_to_instance(row)

    async def get_instance_by_key(self, instance_key: str) -> Optional[InstanceData]:
        """Retrieve instance by access key."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM instances WHERE instance_key = $1", instance_key)

        if not row:
            return None

        return self._row_to_instance(row)

    async def update_instance(self, instance_id: str, updates: Dict[str, Any]) -> bool:
        """Update instance data."""
        if not updates:
            return True

        # Build dynamic update query
        set_clauses = []
        values = []
        param_count = 1

        for key, value in updates.items():
            if key == "config":
                set_clauses.append(f"config = ${param_count}")
                values.append(json.dumps(value))
            else:
                set_clauses.append(f"{key} = ${param_count}")
                values.append(value)
            param_count += 1

        set_clauses.append(f"updated_at = ${param_count}")
        values.append(datetime.now())
        values.append(instance_id)

        query = f"UPDATE instances SET {', '.join(set_clauses)} WHERE instance_id = ${param_count + 1}"

        async with self.pool.acquire() as conn:
            result = await conn.execute(query, *values)

        return result.split()[-1] == "1"

    async def list_instances(self, filters: Optional[Dict[str, Any]] = None) -> List[InstanceData]:
        """List instances with optional filtering."""
        query = "SELECT * FROM instances"
        values = []

        if filters:
            conditions = []
            param_count = 1

            for key, value in filters.items():
                conditions.append(f"{key} = ${param_count}")
                values.append(value)
                param_count += 1

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY created_at DESC"

        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, *values)

        return [self._row_to_instance(row) for row in rows]

    async def delete_instance(self, instance_id: str) -> bool:
        """Delete instance record."""
        async with self.pool.acquire() as conn:
            # Delete related records first
            await conn.execute("DELETE FROM access_sessions WHERE instance_id = $1", instance_id)
            await conn.execute("DELETE FROM snapshots WHERE instance_id = $1", instance_id)
            await conn.execute("DELETE FROM instance_assignments WHERE instance_id = $1", instance_id)

            # Delete instance
            result = await conn.execute("DELETE FROM instances WHERE instance_id = $1", instance_id)

        return result.split()[-1] == "1"

    async def count_instances(self, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count instances matching filters."""
        query = "SELECT COUNT(*) FROM instances"
        values = []

        if filters:
            conditions = []
            param_count = 1

            for key, value in filters.items():
                conditions.append(f"{key} = ${param_count}")
                values.append(value)
                param_count += 1

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

        async with self.pool.acquire() as conn:
            count = await conn.fetchval(query, *values)

        return count

    # Session management methods
    async def create_session(self, session: AccessSession) -> str:
        """Create access session."""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO access_sessions (
                    session_id, instance_id, user_id, created_at, expires_at,
                    last_activity, session_data
                ) VALUES ($1, $2, $3, $4, $5, $6, $7)
            """, session.session_id, session.instance_id, session.user_id,
                session.created_at, session.expires_at, session.last_activity,
                json.dumps(session.session_data or {}))

        return session.session_id

    async def get_session(self, session_id: str) -> Optional[AccessSession]:
        """Get session by ID."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM access_sessions WHERE session_id = $1", session_id)

        if not row:
            return None

        return AccessSession(
            session_id=row["session_id"],
            instance_id=row["instance_id"],
            user_id=row["user_id"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            last_activity=row["last_activity"],
            session_data=json.loads(row["session_data"])
        )

    async def update_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update session data."""
        if not updates:
            return True

        set_clauses = []
        values = []
        param_count = 1

        for key, value in updates.items():
            if key == "session_data":
                set_clauses.append(f"session_data = ${param_count}")
                values.append(json.dumps(value))
            else:
                set_clauses.append(f"{key} = ${param_count}")
                values.append(value)
            param_count += 1

        values.append(session_id)
        query = f"UPDATE access_sessions SET {', '.join(set_clauses)} WHERE session_id = ${param_count}"

        async with self.pool.acquire() as conn:
            result = await conn.execute(query, *values)

        return result.split()[-1] == "1"

    async def list_sessions(self, instance_id: str) -> List[AccessSession]:
        """List sessions for instance."""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM access_sessions WHERE instance_id = $1", instance_id)

        return [
            AccessSession(
                session_id=row["session_id"],
                instance_id=row["instance_id"],
                user_id=row["user_id"],
                created_at=row["created_at"],
                expires_at=row["expires_at"],
                last_activity=row["last_activity"],
                session_data=json.loads(row["session_data"])
            )
            for row in rows
        ]

    async def cleanup_sessions(self, max_age_hours: int = 24) -> int:
        """Clean up old sessions."""
        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)

        async with self.pool.acquire() as conn:
            result = await conn.execute(
                "DELETE FROM access_sessions WHERE expires_at < $1 OR created_at < $2",
                datetime.now(), cutoff_time
            )

        return int(result.split()[-1])

    # Snapshot management methods
    async def create_snapshot_record(self, snapshot: SnapshotRecord) -> str:
        """Create snapshot record."""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO snapshots (
                    snapshot_id, instance_id, created_at, file_path,
                    size_bytes, compression, metadata
                ) VALUES ($1, $2, $3, $4, $5, $6, $7)
            """, snapshot.snapshot_id, snapshot.instance_id, snapshot.created_at,
                snapshot.file_path, snapshot.size_bytes, snapshot.compression,
                json.dumps(snapshot.metadata or {}))

        return snapshot.snapshot_id

    async def get_snapshot(self, snapshot_id: str) -> Optional[SnapshotRecord]:
        """Get snapshot by ID."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM snapshots WHERE snapshot_id = $1", snapshot_id)

        if not row:
            return None

        return SnapshotRecord(
            snapshot_id=row["snapshot_id"],
            instance_id=row["instance_id"],
            created_at=row["created_at"],
            file_path=row["file_path"],
            size_bytes=row["size_bytes"],
            compression=row["compression"],
            metadata=json.loads(row["metadata"])
        )

    async def list_snapshots(self, instance_id: str) -> List[SnapshotRecord]:
        """List snapshots for instance."""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM snapshots WHERE instance_id = $1 ORDER BY created_at DESC",
                instance_id
            )

        return [
            SnapshotRecord(
                snapshot_id=row["snapshot_id"],
                instance_id=row["instance_id"],
                created_at=row["created_at"],
                file_path=row["file_path"],
                size_bytes=row["size_bytes"],
                compression=row["compression"],
                metadata=json.loads(row["metadata"])
            )
            for row in rows
        ]

    async def delete_snapshot_record(self, snapshot_id: str) -> bool:
        """Delete snapshot record."""
        async with self.pool.acquire() as conn:
            result = await conn.execute("DELETE FROM snapshots WHERE snapshot_id = $1", snapshot_id)

        return result.split()[-1] == "1"

    # Distributed node management methods
    async def register_node(self, node: NodeData) -> bool:
        """Register a new node."""
        try:
            async with self.pool.acquire() as conn:
                await conn.execute("""
                    INSERT INTO nodes (
                        node_id, address, capabilities, status, registered_at,
                        last_heartbeat, current_load, instance_count
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    ON CONFLICT (node_id) DO UPDATE SET
                        address = EXCLUDED.address,
                        capabilities = EXCLUDED.capabilities,
                        status = EXCLUDED.status,
                        last_heartbeat = EXCLUDED.last_heartbeat
                """, node.node_id, node.address, json.dumps(node.capabilities),
                    node.status, node.registered_at, node.last_heartbeat,
                    json.dumps(node.current_load or {}), node.instance_count)
            return True
        except Exception as e:
            logger.error(f"Failed to register node {node.node_id}: {e}")
            return False

    async def update_node(self, node_id: str, updates: Dict[str, Any]) -> bool:
        """Update node status/metadata."""
        if not updates:
            return True

        set_clauses = []
        values = []
        param_count = 1

        for key, value in updates.items():
            if key in ["capabilities", "current_load"]:
                set_clauses.append(f"{key} = ${param_count}")
                values.append(json.dumps(value))
            else:
                set_clauses.append(f"{key} = ${param_count}")
                values.append(value)
            param_count += 1

        values.append(node_id)
        query = f"UPDATE nodes SET {', '.join(set_clauses)} WHERE node_id = ${param_count}"

        async with self.pool.acquire() as conn:
            result = await conn.execute(query, *values)

        return result.split()[-1] == "1"

    async def get_node(self, node_id: str) -> Optional[NodeData]:
        """Get node information."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM nodes WHERE node_id = $1", node_id)

        if not row:
            return None

        return NodeData(
            node_id=row["node_id"],
            address=row["address"],
            capabilities=json.loads(row["capabilities"]),
            status=row["status"],
            registered_at=row["registered_at"],
            last_heartbeat=row["last_heartbeat"],
            current_load=json.loads(row["current_load"]),
            instance_count=row["instance_count"]
        )

    async def list_nodes(self, filters: Optional[Dict[str, Any]] = None) -> List[NodeData]:
        """List nodes with optional filtering."""
        query = "SELECT * FROM nodes"
        values = []

        if filters:
            conditions = []
            param_count = 1

            for key, value in filters.items():
                conditions.append(f"{key} = ${param_count}")
                values.append(value)
                param_count += 1

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY registered_at"

        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, *values)

        return [
            NodeData(
                node_id=row["node_id"],
                address=row["address"],
                capabilities=json.loads(row["capabilities"]),
                status=row["status"],
                registered_at=row["registered_at"],
                last_heartbeat=row["last_heartbeat"],
                current_load=json.loads(row["current_load"]),
                instance_count=row["instance_count"]
            )
            for row in rows
        ]

    async def remove_node(self, node_id: str) -> bool:
        """Remove node registration."""
        async with self.pool.acquire() as conn:
            result = await conn.execute("DELETE FROM nodes WHERE node_id = $1", node_id)

        return result.split()[-1] == "1"

    # Instance assignment methods
    async def assign_instance(self, instance_id: str, node_id: str) -> bool:
        """Assign instance to node."""
        try:
            async with self.pool.acquire() as conn:
                await conn.execute("""
                    INSERT INTO instance_assignments (instance_id, node_id, assigned_at, status)
                    VALUES ($1, $2, $3, 'assigned')
                    ON CONFLICT (instance_id) DO UPDATE SET
                        node_id = EXCLUDED.node_id,
                        assigned_at = EXCLUDED.assigned_at,
                        status = 'assigned'
                """, instance_id, node_id, datetime.now())

                # Update instance node_id
                await conn.execute("UPDATE instances SET node_id = $1 WHERE instance_id = $2", node_id, instance_id)

            return True
        except Exception as e:
            logger.error(f"Failed to assign instance {instance_id} to node {node_id}: {e}")
            return False

    async def get_instance_assignment(self, instance_id: str) -> Optional[InstanceAssignment]:
        """Get instance assignment."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM instance_assignments WHERE instance_id = $1", instance_id)

        if not row:
            return None

        return InstanceAssignment(
            instance_id=row["instance_id"],
            node_id=row["node_id"],
            assigned_at=row["assigned_at"],
            status=row["status"]
        )

    async def list_node_instances(self, node_id: str) -> List[InstanceAssignment]:
        """List instances assigned to node."""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM instance_assignments WHERE node_id = $1", node_id)

        return [
            InstanceAssignment(
                instance_id=row["instance_id"],
                node_id=row["node_id"],
                assigned_at=row["assigned_at"],
                status=row["status"]
            )
            for row in rows
        ]

    async def reassign_instance(self, instance_id: str, new_node_id: str) -> bool:
        """Reassign instance to different node."""
        return await self.assign_instance(instance_id, new_node_id)

    async def cleanup_assignments(self, node_id: str) -> int:
        """Clean up assignments for removed node."""
        async with self.pool.acquire() as conn:
            result = await conn.execute("DELETE FROM instance_assignments WHERE node_id = $1", node_id)

        return int(result.split()[-1])

    # Health and stats methods
    async def health_check(self) -> Dict[str, Any]:
        """Check storage health."""
        try:
            async with self.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")

            return {
                "status": "healthy",
                "backend": "postgresql",
                "pool_size": self.pool.get_size(),
                "pool_free": self.pool.get_idle_size()
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "backend": "postgresql",
                "error": str(e)
            }

    async def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        async with self.pool.acquire() as conn:
            instance_count = await conn.fetchval("SELECT COUNT(*) FROM instances")
            session_count = await conn.fetchval("SELECT COUNT(*) FROM access_sessions")
            snapshot_count = await conn.fetchval("SELECT COUNT(*) FROM snapshots")
            node_count = await conn.fetchval("SELECT COUNT(*) FROM nodes")

        return {
            "total_instances": instance_count,
            "total_sessions": session_count,
            "total_snapshots": snapshot_count,
            "total_nodes": node_count,
            "backend": "postgresql"
        }

    def _row_to_instance(self, row) -> InstanceData:
        """Convert database row to InstanceData."""
        return InstanceData(
            instance_id=row["instance_id"],
            instance_key=row["instance_key"],
            image=row["image"],
            config=json.loads(row["config"]),
            status=InstanceStatus(row["status"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=row["started_at"],
            stopped_at=row["stopped_at"],
            dormant_at=row["dormant_at"],
            node_id=row["node_id"],
            subdomain=row["subdomain"],
            debug_port=row["debug_port"],
            stream_port=row["stream_port"],
            error_message=row["error_message"]
        )


class PostgreSQLAnalyticsProvider(AnalyticsProvider):
    """PostgreSQL-based analytics provider for metrics storage."""

    def __init__(self, connection_string: str):
        self.connection_string = connection_string
        self.pool: Optional[Pool] = None

    async def initialize(self) -> None:
        """Initialize PostgreSQL connection and create metrics tables."""
        try:
            self.pool = await asyncpg.create_pool(
                self.connection_string,
                min_size=3,
                max_size=10,
                command_timeout=60
            )

            await self._create_metrics_tables()
            logger.info("PostgreSQL analytics provider initialized")

        except Exception as e:
            raise StorageConnectionError(f"Failed to connect to PostgreSQL analytics: {e}")

    async def close(self) -> None:
        """Close database connections."""
        if self.pool:
            await self.pool.close()
            self.pool = None

    async def _create_metrics_tables(self) -> None:
        """Create metrics tables."""
        async with self.pool.acquire() as conn:
            # Main metrics table
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS metrics (
                    id BIGSERIAL PRIMARY KEY,
                    node_id VARCHAR(255) NOT NULL,
                    instance_id VARCHAR(255),
                    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
                    metric_type VARCHAR(100) NOT NULL,
                    value DOUBLE PRECISION NOT NULL,
                    metadata JSONB DEFAULT '{}'
                )
            """)

            # Create indexes for query performance
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_metrics_node_time ON metrics(node_id, timestamp)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_metrics_instance_time ON metrics(instance_id, timestamp)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_metrics_type_time ON metrics(metric_type, timestamp)")

    async def record_metrics(self, metrics: List[MetricsData]) -> None:
        """Store multiple metrics data points."""
        if not metrics:
            return

        async with self.pool.acquire() as conn:
            await conn.executemany("""
                INSERT INTO metrics (node_id, instance_id, timestamp, metric_type, value, metadata)
                VALUES ($1, $2, $3, $4, $5, $6)
            """, [
                (
                    metric.node_id,
                    metric.instance_id,
                    metric.timestamp,
                    metric.metric_type,
                    metric.value,
                    json.dumps(metric.metadata or {})
                )
                for metric in metrics
            ])

    async def record_metric(self, metric: MetricsData) -> None:
        """Store single metrics data point."""
        await self.record_metrics([metric])

    async def query_metrics(self, query: MetricsQuery) -> List[MetricsData]:
        """Query metrics with filters."""
        sql = "SELECT * FROM metrics WHERE 1=1"
        values = []
        param_count = 1

        # Add filters
        if query.node_id:
            sql += f" AND node_id = ${param_count}"
            values.append(query.node_id)
            param_count += 1

        if query.instance_id:
            sql += f" AND instance_id = ${param_count}"
            values.append(query.instance_id)
            param_count += 1

        if query.metric_types:
            placeholders = ",".join([f"${i}" for i in range(param_count, param_count + len(query.metric_types))])
            sql += f" AND metric_type IN ({placeholders})"
            values.extend(query.metric_types)
            param_count += len(query.metric_types)

        if query.start_time:
            sql += f" AND timestamp >= ${param_count}"
            values.append(query.start_time)
            param_count += 1

        if query.end_time:
            sql += f" AND timestamp <= ${param_count}"
            values.append(query.end_time)
            param_count += 1

        sql += " ORDER BY timestamp DESC"

        if query.limit:
            sql += f" LIMIT ${param_count}"
            values.append(query.limit)

        async with self.pool.acquire() as conn:
            rows = await conn.fetch(sql, *values)

        return [
            MetricsData(
                node_id=row["node_id"],
                instance_id=row["instance_id"],
                timestamp=row["timestamp"],
                metric_type=row["metric_type"],
                value=row["value"],
                metadata=json.loads(row["metadata"])
            )
            for row in rows
        ]

    async def aggregate_metrics(
        self,
        node_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        group_by: str = "hour"
    ) -> Dict[str, Any]:
        """Get aggregated metrics."""
        # Determine time grouping
        if group_by == "minute":
            time_group = "date_trunc('minute', timestamp)"
        elif group_by == "hour":
            time_group = "date_trunc('hour', timestamp)"
        elif group_by == "day":
            time_group = "date_trunc('day', timestamp)"
        else:
            time_group = "date_trunc('hour', timestamp)"

        sql = f"""
            SELECT
                {time_group} as time_bucket,
                metric_type,
                AVG(value) as avg_value,
                MIN(value) as min_value,
                MAX(value) as max_value,
                COUNT(*) as sample_count
            FROM metrics
            WHERE 1=1
        """

        values = []
        param_count = 1

        if node_id:
            sql += f" AND node_id = ${param_count}"
            values.append(node_id)
            param_count += 1

        if start_time:
            sql += f" AND timestamp >= ${param_count}"
            values.append(start_time)
            param_count += 1

        if end_time:
            sql += f" AND timestamp <= ${param_count}"
            values.append(end_time)
            param_count += 1

        sql += " GROUP BY time_bucket, metric_type ORDER BY time_bucket, metric_type"

        async with self.pool.acquire() as conn:
            rows = await conn.fetch(sql, *values)

        # Organize results
        aggregated = {}
        for row in rows:
            time_key = row["time_bucket"].isoformat()
            if time_key not in aggregated:
                aggregated[time_key] = {}

            aggregated[time_key][row["metric_type"]] = {
                "avg": float(row["avg_value"]),
                "min": float(row["min_value"]),
                "max": float(row["max_value"]),
                "samples": row["sample_count"]
            }

        return {
            "aggregated_data": aggregated,
            "group_by": group_by,
            "total_time_buckets": len(aggregated)
        }

    async def cleanup_old_metrics(self, days: int = 30) -> int:
        """Clean up old metrics data."""
        cutoff_time = datetime.now() - timedelta(days=days)

        async with self.pool.acquire() as conn:
            result = await conn.execute("DELETE FROM metrics WHERE timestamp < $1", cutoff_time)

        return int(result.split()[-1])

    async def health_check(self) -> Dict[str, Any]:
        """Check analytics storage health."""
        try:
            async with self.pool.acquire() as conn:
                count = await conn.fetchval("SELECT COUNT(*) FROM metrics")

            return {
                "status": "healthy",
                "backend": "postgresql_analytics",
                "total_metrics": count,
                "pool_size": self.pool.get_size()
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "backend": "postgresql_analytics",
                "error": str(e)
            }