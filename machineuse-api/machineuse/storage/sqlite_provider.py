"""SQLite storage provider implementation for Machineuse v2.0."""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiosqlite

from ..core.storage import (
    AccessSession,
    ConnectionMixin,
    DuplicateInstanceError,
    InstanceData,
    InstanceNotFoundError,
    InstanceStatus,
    SnapshotRecord,
    StorageConnectionError,
    StorageError,
    StorageProvider,
)

logger = logging.getLogger(__name__)


class SQLiteStorageProvider(StorageProvider, ConnectionMixin):
    """SQLite-based storage provider for operational data."""

    def __init__(self, db_path: str = "/var/lib/machineuse/instances.db"):
        """Initialize SQLite storage provider."""
        super().__init__()
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    async def _create_connection(self):
        """Create SQLite connection."""
        try:
            connection = await aiosqlite.connect(str(self.db_path))
            # Enable foreign keys and WAL mode for better performance
            await connection.execute("PRAGMA foreign_keys = ON")
            await connection.execute("PRAGMA journal_mode = WAL")
            await connection.execute("PRAGMA synchronous = NORMAL")
            return connection
        except Exception as e:
            raise StorageConnectionError(f"Failed to connect to SQLite database: {e}")

    async def _close_connection(self, connection):
        """Close SQLite connection."""
        await connection.close()

    async def initialize(self) -> None:
        """Initialize SQLite database with required tables."""
        conn = await self._get_connection()

        try:
            # Create instances table
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS instances (
                    instance_id TEXT PRIMARY KEY,
                    instance_key TEXT UNIQUE NOT NULL,
                    subdomain TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_activity TEXT,
                    idle_timeout_minutes INTEGER DEFAULT 30,
                    auto_snapshot INTEGER DEFAULT 1,
                    container_name TEXT,
                    ports TEXT,  -- JSON
                    config TEXT,  -- JSON
                    snapshot_path TEXT,
                    revival_count INTEGER DEFAULT 0,
                    dormant_since TEXT,
                    tags TEXT  -- JSON
                )
            """
            )

            # Create access sessions table
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS access_sessions (
                    session_id TEXT PRIMARY KEY,
                    instance_id TEXT NOT NULL,
                    instance_key TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    ip_address TEXT,
                    user_agent TEXT,
                    active INTEGER DEFAULT 1,
                    FOREIGN KEY (instance_id) REFERENCES instances (instance_id) ON DELETE CASCADE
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
                    metadata TEXT,  -- JSON
                    FOREIGN KEY (instance_id) REFERENCES instances (instance_id) ON DELETE CASCADE
                )
            """
            )

            # Create indexes for better performance
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_instances_status ON instances (status)"
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_instances_last_activity ON instances (last_activity)"
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_instance_id ON access_sessions (instance_id)"
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_active ON access_sessions (active)"
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_snapshots_instance_id ON snapshots (instance_id)"
            )

            await conn.commit()
            logger.info("SQLite database initialized successfully")

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to initialize database: {e}")

    # Instance management methods
    async def create_instance(self, instance_data: InstanceData) -> str:
        """Create instance record."""
        conn = await self._get_connection()

        try:
            await conn.execute(
                """
                INSERT INTO instances (
                    instance_id, instance_key, subdomain, status, created_at,
                    last_activity, idle_timeout_minutes, auto_snapshot,
                    container_name, ports, config, snapshot_path,
                    revival_count, dormant_since, tags
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    instance_data.instance_id,
                    instance_data.instance_key,
                    instance_data.subdomain,
                    instance_data.status.value,
                    instance_data.created_at.isoformat(),
                    (
                        instance_data.last_activity.isoformat()
                        if instance_data.last_activity
                        else None
                    ),
                    instance_data.idle_timeout_minutes,
                    1 if instance_data.auto_snapshot else 0,
                    instance_data.container_name,
                    json.dumps(instance_data.ports) if instance_data.ports else None,
                    json.dumps(instance_data.config) if instance_data.config else None,
                    instance_data.snapshot_path,
                    instance_data.revival_count,
                    (
                        instance_data.dormant_since.isoformat()
                        if instance_data.dormant_since
                        else None
                    ),
                    json.dumps(instance_data.tags) if instance_data.tags else None,
                ),
            )

            await conn.commit()
            logger.info(f"Created instance: {instance_data.instance_id}")
            return instance_data.instance_id

        except aiosqlite.IntegrityError as e:
            await conn.rollback()
            if "instance_key" in str(e):
                raise DuplicateInstanceError(f"Instance key already exists")
            elif "subdomain" in str(e):
                raise DuplicateInstanceError(f"Subdomain already exists")
            else:
                raise DuplicateInstanceError(f"Instance ID already exists")
        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to create instance: {e}")

    async def get_instance(self, instance_id: str) -> Optional[InstanceData]:
        """Get instance by ID."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "SELECT * FROM instances WHERE instance_id = ?", (instance_id,)
            )
            row = await cursor.fetchone()

            if row:
                return self._row_to_instance_data(row)
            return None

        except Exception as e:
            raise StorageError(f"Failed to get instance: {e}")

    async def get_instance_by_key(self, instance_key: str) -> Optional[InstanceData]:
        """Get instance by access key."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "SELECT * FROM instances WHERE instance_key = ?", (instance_key,)
            )
            row = await cursor.fetchone()

            if row:
                return self._row_to_instance_data(row)
            return None

        except Exception as e:
            raise StorageError(f"Failed to get instance by key: {e}")

    async def update_instance(self, instance_id: str, updates: Dict[str, Any]) -> bool:
        """Update instance data."""
        conn = await self._get_connection()

        if not updates:
            return True

        # Convert status enum to string if present
        if "status" in updates and isinstance(updates["status"], InstanceStatus):
            updates["status"] = updates["status"].value

        # Convert datetime objects to ISO strings
        for field in ["last_activity", "dormant_since"]:
            if field in updates and isinstance(updates[field], datetime):
                updates[field] = updates[field].isoformat()

        # Convert dictionaries to JSON strings
        for field in ["ports", "config", "tags"]:
            if field in updates and updates[field] is not None:
                updates[field] = json.dumps(updates[field])

        # Convert boolean to integer for SQLite
        if "auto_snapshot" in updates:
            updates["auto_snapshot"] = 1 if updates["auto_snapshot"] else 0

        try:
            # Build UPDATE query dynamically
            set_clause = ", ".join([f"{key} = ?" for key in updates.keys()])
            values = list(updates.values()) + [instance_id]

            cursor = await conn.execute(
                f"UPDATE instances SET {set_clause} WHERE instance_id = ?", values
            )

            if cursor.rowcount == 0:
                return False

            await conn.commit()
            logger.debug(f"Updated instance {instance_id}: {list(updates.keys())}")
            return True

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to update instance: {e}")

    async def list_instances(
        self,
        filters: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[InstanceData]:
        """List instances with optional filtering."""
        conn = await self._get_connection()

        try:
            query = "SELECT * FROM instances"
            params = []

            # Build WHERE clause from filters
            if filters:
                where_clauses = []
                for key, value in filters.items():
                    if key == "status" and isinstance(value, InstanceStatus):
                        value = value.value
                    where_clauses.append(f"{key} = ?")
                    params.append(value)

                if where_clauses:
                    query += " WHERE " + " AND ".join(where_clauses)

            # Add ordering
            query += " ORDER BY created_at DESC"

            # Add pagination
            if limit:
                query += " LIMIT ?"
                params.append(limit)

            if offset:
                query += " OFFSET ?"
                params.append(offset)

            cursor = await conn.execute(query, params)
            rows = await cursor.fetchall()

            return [self._row_to_instance_data(row) for row in rows]

        except Exception as e:
            raise StorageError(f"Failed to list instances: {e}")

    async def delete_instance(self, instance_id: str) -> bool:
        """Delete instance record."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "DELETE FROM instances WHERE instance_id = ?", (instance_id,)
            )

            if cursor.rowcount == 0:
                return False

            await conn.commit()
            logger.info(f"Deleted instance: {instance_id}")
            return True

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to delete instance: {e}")

    async def count_instances(self, filters: Optional[Dict[str, Any]] = None) -> int:
        """Count instances matching filters."""
        conn = await self._get_connection()

        try:
            query = "SELECT COUNT(*) FROM instances"
            params = []

            if filters:
                where_clauses = []
                for key, value in filters.items():
                    if key == "status" and isinstance(value, InstanceStatus):
                        value = value.value
                    where_clauses.append(f"{key} = ?")
                    params.append(value)

                if where_clauses:
                    query += " WHERE " + " AND ".join(where_clauses)

            cursor = await conn.execute(query, params)
            result = await cursor.fetchone()
            return result[0] if result else 0

        except Exception as e:
            raise StorageError(f"Failed to count instances: {e}")

    # Session management methods
    async def create_session(self, session: AccessSession) -> str:
        """Create access session record."""
        conn = await self._get_connection()

        try:
            await conn.execute(
                """
                INSERT INTO access_sessions (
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
                    1 if session.active else 0,
                ),
            )

            await conn.commit()
            return session.session_id

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to create session: {e}")

    async def get_session(self, session_id: str) -> Optional[AccessSession]:
        """Get session by ID."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "SELECT * FROM access_sessions WHERE session_id = ?", (session_id,)
            )
            row = await cursor.fetchone()

            if row:
                return self._row_to_session(row)
            return None

        except Exception as e:
            raise StorageError(f"Failed to get session: {e}")

    async def update_session(self, session_id: str, updates: Dict[str, Any]) -> bool:
        """Update session data."""
        conn = await self._get_connection()

        if not updates:
            return True

        # Convert datetime objects to ISO strings
        for field in ["last_seen", "created_at"]:
            if field in updates and isinstance(updates[field], datetime):
                updates[field] = updates[field].isoformat()

        # Convert boolean to integer
        if "active" in updates:
            updates["active"] = 1 if updates["active"] else 0

        try:
            set_clause = ", ".join([f"{key} = ?" for key in updates.keys()])
            values = list(updates.values()) + [session_id]

            cursor = await conn.execute(
                f"UPDATE access_sessions SET {set_clause} WHERE session_id = ?", values
            )

            if cursor.rowcount == 0:
                return False

            await conn.commit()
            return True

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to update session: {e}")

    async def list_sessions(self, instance_id: str) -> List[AccessSession]:
        """List sessions for an instance."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "SELECT * FROM access_sessions WHERE instance_id = ? ORDER BY created_at DESC",
                (instance_id,),
            )
            rows = await cursor.fetchall()

            return [self._row_to_session(row) for row in rows]

        except Exception as e:
            raise StorageError(f"Failed to list sessions: {e}")

    async def cleanup_sessions(self, max_age_hours: int = 24) -> int:
        """Clean up old sessions."""
        conn = await self._get_connection()

        try:
            cutoff_time = (datetime.now() - timedelta(hours=max_age_hours)).isoformat()

            cursor = await conn.execute(
                "DELETE FROM access_sessions WHERE last_seen < ? AND active = 0", (cutoff_time,)
            )

            await conn.commit()
            return cursor.rowcount

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to cleanup sessions: {e}")

    # Snapshot management methods
    async def create_snapshot_record(self, snapshot: SnapshotRecord) -> str:
        """Create snapshot record."""
        conn = await self._get_connection()

        try:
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

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to create snapshot record: {e}")

    async def get_snapshot(self, snapshot_id: str) -> Optional[SnapshotRecord]:
        """Get snapshot by ID."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "SELECT * FROM snapshots WHERE snapshot_id = ?", (snapshot_id,)
            )
            row = await cursor.fetchone()

            if row:
                return self._row_to_snapshot(row)
            return None

        except Exception as e:
            raise StorageError(f"Failed to get snapshot: {e}")

    async def list_snapshots(self, instance_id: str) -> List[SnapshotRecord]:
        """List snapshots for an instance."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "SELECT * FROM snapshots WHERE instance_id = ? ORDER BY created_at DESC",
                (instance_id,),
            )
            rows = await cursor.fetchall()

            return [self._row_to_snapshot(row) for row in rows]

        except Exception as e:
            raise StorageError(f"Failed to list snapshots: {e}")

    async def delete_snapshot_record(self, snapshot_id: str) -> bool:
        """Delete snapshot record."""
        conn = await self._get_connection()

        try:
            cursor = await conn.execute(
                "DELETE FROM snapshots WHERE snapshot_id = ?", (snapshot_id,)
            )

            if cursor.rowcount == 0:
                return False

            await conn.commit()
            return True

        except Exception as e:
            await conn.rollback()
            raise StorageError(f"Failed to delete snapshot record: {e}")

    # Utility methods
    async def health_check(self) -> Dict[str, Any]:
        """Check storage provider health."""
        try:
            conn = await self._get_connection()
            cursor = await conn.execute("SELECT 1")
            await cursor.fetchone()

            # Get basic stats
            stats = await self.get_stats()

            return {
                "status": "healthy",
                "provider": "sqlite",
                "database_path": str(self.db_path),
                "stats": stats,
            }

        except Exception as e:
            return {"status": "unhealthy", "provider": "sqlite", "error": str(e)}

    async def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        conn = await self._get_connection()

        try:
            # Get instance counts by status
            cursor = await conn.execute(
                """
                SELECT status, COUNT(*) as count
                FROM instances
                GROUP BY status
            """
            )
            status_counts = {row[0]: row[1] for row in await cursor.fetchall()}

            # Get total counts
            cursor = await conn.execute("SELECT COUNT(*) FROM instances")
            total_instances = (await cursor.fetchone())[0]

            cursor = await conn.execute("SELECT COUNT(*) FROM access_sessions WHERE active = 1")
            active_sessions = (await cursor.fetchone())[0]

            cursor = await conn.execute("SELECT COUNT(*) FROM snapshots")
            total_snapshots = (await cursor.fetchone())[0]

            # Get database size
            db_size = self.db_path.stat().st_size if self.db_path.exists() else 0

            return {
                "total_instances": total_instances,
                "instances_by_status": status_counts,
                "active_sessions": active_sessions,
                "total_snapshots": total_snapshots,
                "database_size_bytes": db_size,
            }

        except Exception as e:
            raise StorageError(f"Failed to get stats: {e}")

    # Helper methods for converting database rows to objects
    def _row_to_instance_data(self, row) -> InstanceData:
        """Convert database row to InstanceData object."""
        # SQLite rows can be accessed by index or by column name
        # Get column names from the row description
        columns = [
            "instance_id",
            "instance_key",
            "subdomain",
            "status",
            "created_at",
            "last_activity",
            "idle_timeout_minutes",
            "auto_snapshot",
            "container_name",
            "ports",
            "config",
            "snapshot_path",
            "revival_count",
            "dormant_since",
            "tags",
        ]

        data = dict(zip(columns, row))

        return InstanceData(
            instance_id=data["instance_id"],
            instance_key=data["instance_key"],
            subdomain=data["subdomain"],
            status=InstanceStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            last_activity=(
                datetime.fromisoformat(data["last_activity"]) if data["last_activity"] else None
            ),
            idle_timeout_minutes=data["idle_timeout_minutes"],
            auto_snapshot=bool(data["auto_snapshot"]),
            container_name=data["container_name"],
            ports=json.loads(data["ports"]) if data["ports"] else None,
            config=json.loads(data["config"]) if data["config"] else None,
            snapshot_path=data["snapshot_path"],
            revival_count=data["revival_count"],
            dormant_since=(
                datetime.fromisoformat(data["dormant_since"]) if data["dormant_since"] else None
            ),
            tags=json.loads(data["tags"]) if data["tags"] else None,
        )

    def _row_to_session(self, row) -> AccessSession:
        """Convert database row to AccessSession object."""
        columns = [
            "session_id",
            "instance_id",
            "instance_key",
            "created_at",
            "last_seen",
            "ip_address",
            "user_agent",
            "active",
        ]

        data = dict(zip(columns, row))

        return AccessSession(
            session_id=data["session_id"],
            instance_id=data["instance_id"],
            instance_key=data["instance_key"],
            created_at=datetime.fromisoformat(data["created_at"]),
            last_seen=datetime.fromisoformat(data["last_seen"]),
            ip_address=data["ip_address"],
            user_agent=data["user_agent"],
            active=bool(data["active"]),
        )

    def _row_to_snapshot(self, row) -> SnapshotRecord:
        """Convert database row to SnapshotRecord object."""
        columns = [
            "snapshot_id",
            "instance_id",
            "snapshot_type",
            "created_at",
            "file_path",
            "size_bytes",
            "metadata",
        ]

        data = dict(zip(columns, row))

        return SnapshotRecord(
            snapshot_id=data["snapshot_id"],
            instance_id=data["instance_id"],
            snapshot_type=data["snapshot_type"],
            created_at=datetime.fromisoformat(data["created_at"]),
            file_path=data["file_path"],
            size_bytes=data["size_bytes"],
            metadata=json.loads(data["metadata"]) if data["metadata"] else None,
        )
