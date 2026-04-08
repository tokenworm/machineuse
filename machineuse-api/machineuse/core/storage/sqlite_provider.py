"""SQLite storage provider with single-node and distributed support."""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiosqlite

from ..storage import InstanceStatus
from .base import (
    AccessSession,
    DistributedStorageProvider,
    DuplicateInstanceError,
    InstanceAssignment,
    InstanceData,
    InstanceNotFoundError,
    MetricsData,
    NodeData,
    NodeNotFoundError,
    SnapshotRecord,
    StorageError,
    StorageProvider,
)


class SQLiteProvider(StorageProvider):
    """SQLite storage provider for single-node deployments."""

    def __init__(self, database_path: str):
        self.database_path = database_path
        self._connection = None
        self._connection_lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Initialize SQLite database and create tables."""
        # Ensure directory exists
        db_path = Path(self.database_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        conn = await self._get_connection()

        # Enable WAL mode and foreign keys
        await conn.execute("PRAGMA journal_mode=WAL")
        await conn.execute("PRAGMA foreign_keys=ON")

        # Create instances table
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS instances (
                instance_id TEXT PRIMARY KEY,
                instance_key TEXT UNIQUE NOT NULL,
                subdomain TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_activity TEXT,
                idle_timeout_minutes INTEGER DEFAULT 30,
                auto_snapshot BOOLEAN DEFAULT TRUE,
                container_name TEXT,
                ports TEXT,
                config TEXT,
                snapshot_path TEXT,
                revival_count INTEGER DEFAULT 0,
                dormant_since TEXT,
                tags TEXT
            )
        """
        )

        # Create sessions table
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                instance_id TEXT NOT NULL,
                instance_key TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                ip_address TEXT,
                user_agent TEXT,
                active BOOLEAN DEFAULT TRUE,
                FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
            )
        """
        )

        # Create snapshots table
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS snapshots (
                snapshot_id TEXT PRIMARY KEY,
                instance_id TEXT NOT NULL,
                snapshot_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                file_path TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                metadata TEXT,
                FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
            )
        """
        )

        # Create indices
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_instances_status ON instances(status)")
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_instances_created_at ON instances(created_at)"
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sessions_instance_id ON sessions(instance_id)"
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_snapshots_instance_id ON snapshots(instance_id)"
        )

        await conn.commit()

    async def close(self) -> None:
        """Close database connection."""
        if self._connection:
            await self._connection.close()
            self._connection = None

    async def _get_connection(self) -> aiosqlite.Connection:
        """Get or create database connection."""
        if self._connection is None:
            async with self._connection_lock:
                if self._connection is None:
                    self._connection = await aiosqlite.connect(self.database_path)
                    self._connection.row_factory = aiosqlite.Row
        return self._connection

    async def store_instance(self, instance: InstanceData) -> str:
        """Store instance data."""
        conn = await self._get_connection()

        try:
            await conn.execute(
                """
                INSERT INTO instances (
                    instance_id, instance_key, subdomain, status, created_at,
                    last_activity, idle_timeout_minutes, auto_snapshot, container_name,
                    ports, config, snapshot_path, revival_count, dormant_since, tags
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    instance.instance_id,
                    instance.instance_key,
                    instance.subdomain,
                    instance.status.value,
                    instance.created_at.isoformat(),
                    instance.last_activity.isoformat() if instance.last_activity else None,
                    instance.idle_timeout_minutes,
                    instance.auto_snapshot,
                    instance.container_name,
                    json.dumps(instance.ports) if instance.ports else None,
                    json.dumps(instance.config) if instance.config else None,
                    instance.snapshot_path,
                    instance.revival_count,
                    instance.dormant_since.isoformat() if instance.dormant_since else None,
                    json.dumps(instance.tags) if instance.tags else None,
                ),
            )

            await conn.commit()
            return instance.instance_id

        except aiosqlite.IntegrityError as e:
            if "UNIQUE constraint failed" in str(e):
                raise DuplicateInstanceError(
                    f"Instance or key already exists: {instance.instance_id}"
                )
            raise StorageError(f"Failed to store instance: {e}")

    async def get_instance(self, instance_id: str) -> Optional[InstanceData]:
        """Retrieve instance by ID."""
        conn = await self._get_connection()

        cursor = await conn.execute("SELECT * FROM instances WHERE instance_id = ?", (instance_id,))
        row = await cursor.fetchone()

        if not row:
            return None

        return self._row_to_instance(row)

    async def get_instance_by_key(self, instance_key: str) -> Optional[InstanceData]:
        """Retrieve instance by access key."""
        conn = await self._get_connection()

        cursor = await conn.execute(
            "SELECT * FROM instances WHERE instance_key = ?", (instance_key,)
        )
        row = await cursor.fetchone()

        if not row:
            return None

        return self._row_to_instance(row)

    async def update_instance(self, instance_id: str, updates: Dict[str, Any]) -> bool:
        """Update instance data."""
        if not updates:
            return False

        conn = await self._get_connection()

        # Build update query dynamically
        set_clauses = []
        values = []

        for key, value in updates.items():
            if key in ["ports", "config", "tags"] and value is not None:
                set_clauses.append(f"{key} = ?")
                values.append(json.dumps(value))
            elif key in ["last_activity", "dormant_since"] and value is not None:
                set_clauses.append(f"{key} = ?")
                values.append(value.isoformat() if isinstance(value, datetime) else value)
            else:
                set_clauses.append(f"{key} = ?")
                values.append(value)

        values.append(instance_id)

        query = f"UPDATE instances SET {', '.join(set_clauses)} WHERE instance_id = ?"

        cursor = await conn.execute(query, values)
        await conn.commit()

        return cursor.rowcount > 0

    async def list_instances(self, filters: Optional[Dict[str, Any]] = None) -> List[InstanceData]:
        """List instances with optional filtering."""
        conn = await self._get_connection()

        query = "SELECT * FROM instances"
        params = []

        if filters:
            conditions = []
            for key, value in filters.items():
                if key == "status" and isinstance(value, list):
                    placeholders = ",".join("?" * len(value))
                    conditions.append(f"status IN ({placeholders})")
                    params.extend(value)
                elif key in ["created_after", "created_before"]:
                    if key == "created_after":
                        conditions.append("created_at >= ?")
                    else:
                        conditions.append("created_at <= ?")
                    params.append(value.isoformat() if isinstance(value, datetime) else value)
                else:
                    conditions.append(f"{key} = ?")
                    params.append(value)

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY created_at DESC"

        cursor = await conn.execute(query, params)
        rows = await cursor.fetchall()

        return [self._row_to_instance(row) for row in rows]

    async def delete_instance(self, instance_id: str) -> bool:
        """Delete instance record."""
        conn = await self._get_connection()

        cursor = await conn.execute("DELETE FROM instances WHERE instance_id = ?", (instance_id,))
        await conn.commit()

        return cursor.rowcount > 0

    async def count_instances(self, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count instances matching filters."""
        conn = await self._get_connection()

        query = "SELECT COUNT(*) FROM instances"
        params = []

        if filters:
            conditions = []
            for key, value in filters.items():
                if key == "status" and isinstance(value, list):
                    placeholders = ",".join("?" * len(value))
                    conditions.append(f"status IN ({placeholders})")
                    params.extend(value)
                else:
                    conditions.append(f"{key} = ?")
                    params.append(value)

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

        cursor = await conn.execute(query, params)
        result = await cursor.fetchone()
        return result[0] if result else 0

    async def create_session(self, session: AccessSession) -> str:
        """Create access session."""
        conn = await self._get_connection()

        await conn.execute(
            """
            INSERT INTO sessions (
                session_id, instance_id, instance_key, created_at,
                last_seen, ip_address, user_agent, active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                session.session_id,
                session.instance_id,
                session.instance_key,
                session.created_at.isoformat(),
                session.last_seen.isoformat(),
                session.ip_address,
                session.user_agent,
                session.active,
            ),
        )

        await conn.commit()
        return session.session_id

    async def get_session(self, session_id: str) -> Optional[AccessSession]:
        """Get session by ID."""
        conn = await self._get_connection()

        cursor = await conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,))
        row = await cursor.fetchone()

        if not row:
            return None

        return AccessSession(
            session_id=row["session_id"],
            instance_id=row["instance_id"],
            instance_key=row["instance_key"],
            created_at=datetime.fromisoformat(row["created_at"]),
            last_seen=datetime.fromisoformat(row["last_seen"]),
            ip_address=row["ip_address"],
            user_agent=row["user_agent"],
            active=bool(row["active"]),
        )

    async def update_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update session data."""
        if not updates:
            return False

        conn = await self._get_connection()

        set_clauses = []
        values = []

        for key, value in updates.items():
            if key in ["created_at", "last_seen"] and isinstance(value, datetime):
                set_clauses.append(f"{key} = ?")
                values.append(value.isoformat())
            else:
                set_clauses.append(f"{key} = ?")
                values.append(value)

        values.append(session_id)

        query = f"UPDATE sessions SET {', '.join(set_clauses)} WHERE session_id = ?"

        cursor = await conn.execute(query, values)
        await conn.commit()

        return cursor.rowcount > 0

    async def list_sessions(self, instance_id: str) -> List[AccessSession]:
        """List sessions for instance."""
        conn = await self._get_connection()

        cursor = await conn.execute(
            "SELECT * FROM sessions WHERE instance_id = ? ORDER BY created_at DESC", (instance_id,)
        )
        rows = await cursor.fetchall()

        sessions = []
        for row in rows:
            sessions.append(
                AccessSession(
                    session_id=row["session_id"],
                    instance_id=row["instance_id"],
                    instance_key=row["instance_key"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    last_seen=datetime.fromisoformat(row["last_seen"]),
                    ip_address=row["ip_address"],
                    user_agent=row["user_agent"],
                    active=bool(row["active"]),
                )
            )

        return sessions

    async def cleanup_sessions(self, max_age_hours: int = 24) -> int:
        """Clean up old sessions."""
        conn = await self._get_connection()

        cutoff_time = datetime.now() - timedelta(hours=max_age_hours)

        cursor = await conn.execute(
            "DELETE FROM sessions WHERE last_seen < ? AND active = FALSE",
            (cutoff_time.isoformat(),),
        )
        await conn.commit()

        return cursor.rowcount

    async def create_snapshot_record(self, snapshot: SnapshotRecord) -> str:
        """Create snapshot record."""
        conn = await self._get_connection()

        await conn.execute(
            """
            INSERT INTO snapshots (
                snapshot_id, instance_id, snapshot_type, created_at,
                file_path, size_bytes, metadata
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
            (
                snapshot.snapshot_id,
                snapshot.instance_id,
                snapshot.snapshot_type,
                snapshot.created_at.isoformat(),
                snapshot.file_path,
                snapshot.size_bytes,
                json.dumps(snapshot.metadata) if snapshot.metadata else None,
            ),
        )

        await conn.commit()
        return snapshot.snapshot_id

    async def get_snapshot(self, snapshot_id: str) -> Optional[SnapshotRecord]:
        """Get snapshot by ID."""
        conn = await self._get_connection()

        cursor = await conn.execute("SELECT * FROM snapshots WHERE snapshot_id = ?", (snapshot_id,))
        row = await cursor.fetchone()

        if not row:
            return None

        return SnapshotRecord(
            snapshot_id=row["snapshot_id"],
            instance_id=row["instance_id"],
            snapshot_type=row["snapshot_type"],
            created_at=datetime.fromisoformat(row["created_at"]),
            file_path=row["file_path"],
            size_bytes=row["size_bytes"],
            metadata=json.loads(row["metadata"]) if row["metadata"] else None,
        )

    async def list_snapshots(self, instance_id: str) -> List[SnapshotRecord]:
        """List snapshots for instance."""
        conn = await self._get_connection()

        cursor = await conn.execute(
            "SELECT * FROM snapshots WHERE instance_id = ? ORDER BY created_at DESC", (instance_id,)
        )
        rows = await cursor.fetchall()

        snapshots = []
        for row in rows:
            snapshots.append(
                SnapshotRecord(
                    snapshot_id=row["snapshot_id"],
                    instance_id=row["instance_id"],
                    snapshot_type=row["snapshot_type"],
                    created_at=datetime.fromisoformat(row["created_at"]),
                    file_path=row["file_path"],
                    size_bytes=row["size_bytes"],
                    metadata=json.loads(row["metadata"]) if row["metadata"] else None,
                )
            )

        return snapshots

    async def delete_snapshot_record(self, snapshot_id: str) -> bool:
        """Delete snapshot record."""
        conn = await self._get_connection()

        cursor = await conn.execute("DELETE FROM snapshots WHERE snapshot_id = ?", (snapshot_id,))
        await conn.commit()

        return cursor.rowcount > 0

    async def health_check(self) -> Dict[str, Any]:
        """Check storage health."""
        try:
            conn = await self._get_connection()
            cursor = await conn.execute("SELECT COUNT(*) FROM instances")
            instance_count = (await cursor.fetchone())[0]

            return {
                "status": "healthy",
                "database_path": self.database_path,
                "instance_count": instance_count,
                "provider": "sqlite",
            }
        except Exception as e:
            return {"status": "unhealthy", "error": str(e), "provider": "sqlite"}

    async def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        conn = await self._get_connection()

        # Instance stats
        cursor = await conn.execute("SELECT status, COUNT(*) FROM instances GROUP BY status")
        status_counts = {row[0]: row[1] for row in await cursor.fetchall()}

        # Session stats
        cursor = await conn.execute("SELECT COUNT(*) FROM sessions WHERE active = TRUE")
        active_sessions = (await cursor.fetchone())[0]

        # Snapshot stats
        cursor = await conn.execute("SELECT COUNT(*), SUM(size_bytes) FROM snapshots")
        snapshot_row = await cursor.fetchone()
        snapshot_count = snapshot_row[0] or 0
        total_snapshot_size = snapshot_row[1] or 0

        return {
            "instances_by_status": status_counts,
            "active_sessions": active_sessions,
            "snapshot_count": snapshot_count,
            "total_snapshot_size_bytes": total_snapshot_size,
        }

    def _row_to_instance(self, row) -> InstanceData:
        """Convert database row to InstanceData."""
        return InstanceData(
            instance_id=row["instance_id"],
            instance_key=row["instance_key"],
            subdomain=row["subdomain"],
            status=InstanceStatus(row["status"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            last_activity=(
                datetime.fromisoformat(row["last_activity"]) if row["last_activity"] else None
            ),
            idle_timeout_minutes=row["idle_timeout_minutes"],
            auto_snapshot=bool(row["auto_snapshot"]),
            container_name=row["container_name"],
            ports=json.loads(row["ports"]) if row["ports"] else None,
            config=json.loads(row["config"]) if row["config"] else None,
            snapshot_path=row["snapshot_path"],
            revival_count=row["revival_count"],
            dormant_since=(
                datetime.fromisoformat(row["dormant_since"]) if row["dormant_since"] else None
            ),
            tags=json.loads(row["tags"]) if row["tags"] else None,
        )


class DistributedSQLiteProvider(SQLiteProvider, DistributedStorageProvider):
    """SQLite provider with distributed system extensions."""

    async def initialize(self) -> None:
        """Initialize SQLite with distributed tables."""
        await super().initialize()

        conn = await self._get_connection()

        # Create nodes table
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS nodes (
                node_id TEXT PRIMARY KEY,
                address TEXT NOT NULL,
                capabilities TEXT NOT NULL,
                status TEXT NOT NULL,
                registered_at TEXT NOT NULL,
                last_heartbeat TEXT,
                current_load TEXT,
                instance_count INTEGER DEFAULT 0
            )
        """
        )

        # Create instance assignments table
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS instance_assignments (
                instance_id TEXT PRIMARY KEY,
                node_id TEXT NOT NULL,
                assigned_at TEXT NOT NULL,
                status TEXT NOT NULL,
                FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE,
                FOREIGN KEY (node_id) REFERENCES nodes(node_id) ON DELETE CASCADE
            )
        """
        )

        # Create indices
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_status ON nodes(status)")
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_assignments_node_id ON instance_assignments(node_id)"
        )

        await conn.commit()

    async def register_node(self, node: NodeData) -> bool:
        """Register a new node."""
        conn = await self._get_connection()

        try:
            await conn.execute(
                """
                INSERT INTO nodes (
                    node_id, address, capabilities, status, registered_at,
                    last_heartbeat, current_load, instance_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    node.node_id,
                    node.address,
                    json.dumps(node.capabilities),
                    node.status,
                    node.registered_at.isoformat(),
                    node.last_heartbeat.isoformat() if node.last_heartbeat else None,
                    json.dumps(node.current_load) if node.current_load else None,
                    node.instance_count,
                ),
            )

            await conn.commit()
            return True

        except aiosqlite.IntegrityError:
            # Node already exists, update it
            return await self.update_node(
                node.node_id,
                {
                    "address": node.address,
                    "capabilities": node.capabilities,
                    "status": node.status,
                    "last_heartbeat": node.last_heartbeat,
                    "current_load": node.current_load,
                    "instance_count": node.instance_count,
                },
            )

    async def update_node(self, node_id: str, updates: Dict[str, Any]) -> bool:
        """Update node status/metadata."""
        if not updates:
            return False

        conn = await self._get_connection()

        set_clauses = []
        values = []

        for key, value in updates.items():
            if key in ["capabilities", "current_load"] and value is not None:
                set_clauses.append(f"{key} = ?")
                values.append(json.dumps(value))
            elif key in ["registered_at", "last_heartbeat"] and value is not None:
                set_clauses.append(f"{key} = ?")
                values.append(value.isoformat() if isinstance(value, datetime) else value)
            else:
                set_clauses.append(f"{key} = ?")
                values.append(value)

        values.append(node_id)

        query = f"UPDATE nodes SET {', '.join(set_clauses)} WHERE node_id = ?"

        cursor = await conn.execute(query, values)
        await conn.commit()

        return cursor.rowcount > 0

    async def get_node(self, node_id: str) -> Optional[NodeData]:
        """Get node information."""
        conn = await self._get_connection()

        cursor = await conn.execute("SELECT * FROM nodes WHERE node_id = ?", (node_id,))
        row = await cursor.fetchone()

        if not row:
            return None

        return NodeData(
            node_id=row["node_id"],
            address=row["address"],
            capabilities=json.loads(row["capabilities"]),
            status=row["status"],
            registered_at=datetime.fromisoformat(row["registered_at"]),
            last_heartbeat=(
                datetime.fromisoformat(row["last_heartbeat"]) if row["last_heartbeat"] else None
            ),
            current_load=json.loads(row["current_load"]) if row["current_load"] else None,
            instance_count=row["instance_count"],
        )

    async def list_nodes(self, filters: Optional[Dict[str, Any]] = None) -> List[NodeData]:
        """List nodes with optional filtering."""
        conn = await self._get_connection()

        query = "SELECT * FROM nodes"
        params = []

        if filters:
            conditions = []
            for key, value in filters.items():
                conditions.append(f"{key} = ?")
                params.append(value)

            if conditions:
                query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY registered_at"

        cursor = await conn.execute(query, params)
        rows = await cursor.fetchall()

        nodes = []
        for row in rows:
            nodes.append(
                NodeData(
                    node_id=row["node_id"],
                    address=row["address"],
                    capabilities=json.loads(row["capabilities"]),
                    status=row["status"],
                    registered_at=datetime.fromisoformat(row["registered_at"]),
                    last_heartbeat=(
                        datetime.fromisoformat(row["last_heartbeat"])
                        if row["last_heartbeat"]
                        else None
                    ),
                    current_load=json.loads(row["current_load"]) if row["current_load"] else None,
                    instance_count=row["instance_count"],
                )
            )

        return nodes

    async def remove_node(self, node_id: str) -> bool:
        """Remove node registration."""
        conn = await self._get_connection()

        cursor = await conn.execute("DELETE FROM nodes WHERE node_id = ?", (node_id,))
        await conn.commit()

        return cursor.rowcount > 0

    async def assign_instance(self, instance_id: str, node_id: str) -> bool:
        """Assign instance to node."""
        conn = await self._get_connection()

        try:
            await conn.execute(
                """
                INSERT INTO instance_assignments (instance_id, node_id, assigned_at, status)
                VALUES (?, ?, ?, ?)
            """,
                (instance_id, node_id, datetime.now().isoformat(), "assigned"),
            )

            await conn.commit()
            return True

        except aiosqlite.IntegrityError:
            return False

    async def get_instance_assignment(self, instance_id: str) -> Optional[InstanceAssignment]:
        """Get instance assignment."""
        conn = await self._get_connection()

        cursor = await conn.execute(
            "SELECT * FROM instance_assignments WHERE instance_id = ?", (instance_id,)
        )
        row = await cursor.fetchone()

        if not row:
            return None

        return InstanceAssignment(
            instance_id=row["instance_id"],
            node_id=row["node_id"],
            assigned_at=datetime.fromisoformat(row["assigned_at"]),
            status=row["status"],
        )

    async def list_node_instances(self, node_id: str) -> List[InstanceAssignment]:
        """List instances assigned to node."""
        conn = await self._get_connection()

        cursor = await conn.execute(
            "SELECT * FROM instance_assignments WHERE node_id = ? ORDER BY assigned_at", (node_id,)
        )
        rows = await cursor.fetchall()

        assignments = []
        for row in rows:
            assignments.append(
                InstanceAssignment(
                    instance_id=row["instance_id"],
                    node_id=row["node_id"],
                    assigned_at=datetime.fromisoformat(row["assigned_at"]),
                    status=row["status"],
                )
            )

        return assignments

    async def reassign_instance(self, instance_id: str, new_node_id: str) -> bool:
        """Reassign instance to different node."""
        conn = await self._get_connection()

        cursor = await conn.execute(
            """
            UPDATE instance_assignments
            SET node_id = ?, assigned_at = ?, status = ?
            WHERE instance_id = ?
        """,
            (new_node_id, datetime.now().isoformat(), "assigned", instance_id),
        )

        await conn.commit()
        return cursor.rowcount > 0

    async def cleanup_assignments(self, node_id: str) -> int:
        """Clean up assignments for removed node."""
        conn = await self._get_connection()

        cursor = await conn.execute(
            "DELETE FROM instance_assignments WHERE node_id = ?", (node_id,)
        )
        await conn.commit()

        return cursor.rowcount
