"""Database migration utilities for Machineuse v2.0."""

import asyncio
import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .storage import StorageProvider


@dataclass
class Migration:
    """Represents a database migration."""

    version: str
    name: str
    description: str
    up_sql: str
    down_sql: Optional[str] = None
    python_migration: Optional[Callable] = None


class MigrationManager:
    """Manages database schema migrations."""

    def __init__(self, storage_provider: StorageProvider):
        self.storage = storage_provider
        self.migrations: List[Migration] = []

    def add_migration(self, migration: Migration):
        """Add a migration to the list."""
        self.migrations.append(migration)

    async def initialize_migration_table(self):
        """Create the migrations tracking table."""
        # This is SQLite-specific but can be abstracted for other databases
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version VARCHAR(255) PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            checksum VARCHAR(64) NOT NULL,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            execution_time_ms INTEGER
        )
        """

        # Execute directly on the storage connection
        if hasattr(self.storage, "_get_connection"):
            conn = await self.storage._get_connection()
            await conn.execute(create_table_sql)
            await conn.commit()

    async def get_applied_migrations(self) -> List[Dict[str, Any]]:
        """Get list of applied migrations."""
        query = "SELECT version, name, checksum, applied_at FROM schema_migrations ORDER BY version"

        if hasattr(self.storage, "_get_connection"):
            conn = await self.storage._get_connection()
            cursor = await conn.execute(query)
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
        return []

    async def is_migration_applied(self, version: str) -> bool:
        """Check if a migration has been applied."""
        applied = await self.get_applied_migrations()
        return any(m["version"] == version for m in applied)

    def calculate_migration_checksum(self, migration: Migration) -> str:
        """Calculate checksum for migration integrity."""
        content = f"{migration.version}:{migration.name}:{migration.up_sql}"
        return hashlib.sha256(content.encode()).hexdigest()

    async def apply_migration(self, migration: Migration) -> bool:
        """Apply a single migration."""
        if await self.is_migration_applied(migration.version):
            print(f"Migration {migration.version} already applied, skipping...")
            return True

        print(f"Applying migration {migration.version}: {migration.name}")
        start_time = datetime.now()

        try:
            if hasattr(self.storage, "_get_connection"):
                conn = await self.storage._get_connection()

                # Start transaction
                await conn.execute("BEGIN")

                try:
                    # Execute SQL migration
                    if migration.up_sql:
                        for statement in migration.up_sql.split(";"):
                            statement = statement.strip()
                            if statement:
                                await conn.execute(statement)

                    # Execute Python migration if provided
                    if migration.python_migration:
                        await migration.python_migration(self.storage)

                    # Record migration
                    execution_time = int((datetime.now() - start_time).total_seconds() * 1000)
                    checksum = self.calculate_migration_checksum(migration)

                    await conn.execute(
                        """
                        INSERT INTO schema_migrations (version, name, checksum, execution_time_ms)
                        VALUES (?, ?, ?, ?)
                    """,
                        (migration.version, migration.name, checksum, execution_time),
                    )

                    # Commit transaction
                    await conn.commit()

                    print(
                        f"Migration {migration.version} applied successfully ({execution_time}ms)"
                    )
                    return True

                except Exception as e:
                    await conn.rollback()
                    raise e

        except Exception as e:
            print(f"Failed to apply migration {migration.version}: {e}")
            return False

    async def rollback_migration(self, migration: Migration) -> bool:
        """Rollback a single migration."""
        if not await self.is_migration_applied(migration.version):
            print(f"Migration {migration.version} not applied, cannot rollback")
            return False

        if not migration.down_sql:
            print(f"Migration {migration.version} has no rollback SQL")
            return False

        print(f"Rolling back migration {migration.version}: {migration.name}")

        try:
            if hasattr(self.storage, "_get_connection"):
                conn = await self.storage._get_connection()

                await conn.execute("BEGIN")

                try:
                    # Execute rollback SQL
                    for statement in migration.down_sql.split(";"):
                        statement = statement.strip()
                        if statement:
                            await conn.execute(statement)

                    # Remove migration record
                    await conn.execute(
                        "DELETE FROM schema_migrations WHERE version = ?", (migration.version,)
                    )

                    await conn.commit()
                    print(f"Migration {migration.version} rolled back successfully")
                    return True

                except Exception as e:
                    await conn.rollback()
                    raise e

        except Exception as e:
            print(f"Failed to rollback migration {migration.version}: {e}")
            return False

    async def migrate_up(self, target_version: Optional[str] = None) -> bool:
        """Apply all pending migrations up to target version."""
        await self.initialize_migration_table()

        # Sort migrations by version
        sorted_migrations = sorted(self.migrations, key=lambda m: m.version)

        success = True
        for migration in sorted_migrations:
            if target_version and migration.version > target_version:
                break

            if not await self.apply_migration(migration):
                success = False
                break

        return success

    async def migrate_down(self, target_version: str) -> bool:
        """Rollback migrations down to target version."""
        applied = await self.get_applied_migrations()

        # Sort applied migrations in reverse order
        applied_versions = sorted([m["version"] for m in applied], reverse=True)

        success = True
        for version in applied_versions:
            if version <= target_version:
                break

            # Find migration by version
            migration = next((m for m in self.migrations if m.version == version), None)
            if migration:
                if not await self.rollback_migration(migration):
                    success = False
                    break

        return success

    async def get_migration_status(self) -> Dict[str, Any]:
        """Get current migration status."""
        applied = await self.get_applied_migrations()
        applied_versions = {m["version"] for m in applied}

        all_versions = {m.version for m in self.migrations}
        pending = all_versions - applied_versions

        return {
            "total_migrations": len(self.migrations),
            "applied_count": len(applied),
            "pending_count": len(pending),
            "applied_versions": sorted(applied_versions),
            "pending_versions": sorted(pending),
            "latest_applied": max(applied_versions) if applied_versions else None,
        }


def create_v2_migrations() -> List[Migration]:
    """Create all v2.0 migrations."""
    migrations = []

    # Migration 001: Initial v2.0 schema
    migrations.append(
        Migration(
            version="20240101_001",
            name="initial_v2_schema",
            description="Create initial v2.0 database schema",
            up_sql="""
        -- Create instances table
        CREATE TABLE IF NOT EXISTS instances (
            instance_id VARCHAR(255) PRIMARY KEY,
            instance_key VARCHAR(512) NOT NULL UNIQUE,
            subdomain VARCHAR(255) NOT NULL,
            status VARCHAR(50) NOT NULL,
            created_at TIMESTAMP NOT NULL,
            last_activity TIMESTAMP,
            idle_timeout_minutes INTEGER DEFAULT 30,
            auto_snapshot BOOLEAN DEFAULT TRUE,
            container_name VARCHAR(255),
            ports TEXT, -- JSON
            config TEXT, -- JSON
            snapshot_path VARCHAR(512),
            revival_count INTEGER DEFAULT 0,
            dormant_since TIMESTAMP,
            tags TEXT -- JSON
        );

        -- Create sessions table
        CREATE TABLE IF NOT EXISTS sessions (
            session_id VARCHAR(255) PRIMARY KEY,
            instance_id VARCHAR(255) NOT NULL,
            instance_key VARCHAR(512) NOT NULL,
            created_at TIMESTAMP NOT NULL,
            last_seen TIMESTAMP NOT NULL,
            ip_address VARCHAR(45),
            user_agent TEXT,
            active BOOLEAN DEFAULT TRUE,
            FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
        );

        -- Create snapshots table
        CREATE TABLE IF NOT EXISTS snapshots (
            snapshot_id VARCHAR(255) PRIMARY KEY,
            instance_id VARCHAR(255) NOT NULL,
            snapshot_type VARCHAR(50) NOT NULL,
            created_at TIMESTAMP NOT NULL,
            file_path VARCHAR(512) NOT NULL,
            size_bytes BIGINT NOT NULL,
            metadata TEXT, -- JSON
            FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
        );

        -- Create indices
        CREATE INDEX IF NOT EXISTS idx_instances_status ON instances(status);
        CREATE INDEX IF NOT EXISTS idx_instances_created_at ON instances(created_at);
        CREATE INDEX IF NOT EXISTS idx_instances_last_activity ON instances(last_activity);
        CREATE INDEX IF NOT EXISTS idx_sessions_instance_id ON sessions(instance_id);
        CREATE INDEX IF NOT EXISTS idx_sessions_active ON sessions(active);
        CREATE INDEX IF NOT EXISTS idx_snapshots_instance_id ON snapshots(instance_id);
        CREATE INDEX IF NOT EXISTS idx_snapshots_created_at ON snapshots(created_at);
        """,
            down_sql="""
        DROP INDEX IF EXISTS idx_snapshots_created_at;
        DROP INDEX IF EXISTS idx_snapshots_instance_id;
        DROP INDEX IF EXISTS idx_sessions_active;
        DROP INDEX IF EXISTS idx_sessions_instance_id;
        DROP INDEX IF EXISTS idx_instances_last_activity;
        DROP INDEX IF EXISTS idx_instances_created_at;
        DROP INDEX IF EXISTS idx_instances_status;
        DROP TABLE IF EXISTS snapshots;
        DROP TABLE IF EXISTS sessions;
        DROP TABLE IF EXISTS instances;
        """,
        )
    )

    # Migration 002: Add template support
    migrations.append(
        Migration(
            version="20240101_002",
            name="add_template_support",
            description="Add support for instance templates",
            up_sql="""
        -- Create instance templates table
        CREATE TABLE IF NOT EXISTS instance_templates (
            template_id VARCHAR(255) PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            config TEXT NOT NULL, -- JSON
            created_at TIMESTAMP NOT NULL,
            is_default BOOLEAN DEFAULT FALSE
        );

        -- Add template reference to instances
        ALTER TABLE instances ADD COLUMN template_id VARCHAR(255);

        -- Create index
        CREATE INDEX IF NOT EXISTS idx_templates_is_default ON instance_templates(is_default);

        -- Insert default template
        INSERT INTO instance_templates (template_id, name, description, config, created_at, is_default)
        VALUES (
            'default',
            'Default Browser Instance',
            'Standard browser instance with default configuration',
            '{"idle_timeout_minutes": 30, "auto_snapshot": true, "browser_config": {"headless": false}, "container_config": {"memory_limit": "2G"}}',
            CURRENT_TIMESTAMP,
            TRUE
        );
        """,
            down_sql="""
        DROP INDEX IF EXISTS idx_templates_is_default;
        ALTER TABLE instances DROP COLUMN template_id;
        DROP TABLE IF EXISTS instance_templates;
        """,
        )
    )

    # Migration 003: Add activity tracking enhancements
    migrations.append(
        Migration(
            version="20240101_003",
            name="activity_tracking_enhancements",
            description="Enhance activity tracking capabilities",
            up_sql="""
        -- Add activity tracking fields to instances
        ALTER TABLE instances ADD COLUMN last_cpu_percent REAL DEFAULT 0.0;
        ALTER TABLE instances ADD COLUMN last_memory_mb REAL DEFAULT 0.0;
        ALTER TABLE instances ADD COLUMN activity_score REAL DEFAULT 0.0;

        -- Create activity events table (for SQLite integration with DuckDB)
        CREATE TABLE IF NOT EXISTS activity_events_sqlite (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            instance_id VARCHAR(255) NOT NULL,
            activity_type VARCHAR(50) NOT NULL,
            timestamp TIMESTAMP NOT NULL,
            value REAL NOT NULL,
            metadata TEXT, -- JSON
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (instance_id) REFERENCES instances(instance_id) ON DELETE CASCADE
        );

        -- Create indices for activity events
        CREATE INDEX IF NOT EXISTS idx_activity_instance_time ON activity_events_sqlite(instance_id, timestamp);
        CREATE INDEX IF NOT EXISTS idx_activity_type ON activity_events_sqlite(activity_type);
        """,
            down_sql="""
        DROP INDEX IF EXISTS idx_activity_type;
        DROP INDEX IF EXISTS idx_activity_instance_time;
        DROP TABLE IF EXISTS activity_events_sqlite;
        ALTER TABLE instances DROP COLUMN activity_score;
        ALTER TABLE instances DROP COLUMN last_memory_mb;
        ALTER TABLE instances DROP COLUMN last_cpu_percent;
        """,
        )
    )

    return migrations


async def run_migrations(
    storage_provider: StorageProvider, target_version: Optional[str] = None
) -> bool:
    """Run all migrations up to target version."""
    migration_manager = MigrationManager(storage_provider)

    # Add all v2.0 migrations
    for migration in create_v2_migrations():
        migration_manager.add_migration(migration)

    # Run migrations
    success = await migration_manager.migrate_up(target_version)

    if success:
        status = await migration_manager.get_migration_status()
        print(f"Migration completed successfully. Applied {status['applied_count']} migrations.")
    else:
        print("Migration failed.")

    return success


async def rollback_migrations(storage_provider: StorageProvider, target_version: str) -> bool:
    """Rollback migrations to target version."""
    migration_manager = MigrationManager(storage_provider)

    # Add all v2.0 migrations
    for migration in create_v2_migrations():
        migration_manager.add_migration(migration)

    # Rollback migrations
    success = await migration_manager.migrate_down(target_version)

    if success:
        print(f"Rollback to {target_version} completed successfully.")
    else:
        print("Rollback failed.")

    return success


async def get_migration_status(storage_provider: StorageProvider) -> Dict[str, Any]:
    """Get current migration status."""
    migration_manager = MigrationManager(storage_provider)

    # Add all v2.0 migrations
    for migration in create_v2_migrations():
        migration_manager.add_migration(migration)

    await migration_manager.initialize_migration_table()
    return await migration_manager.get_migration_status()
