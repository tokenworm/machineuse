#!/usr/bin/env python3
"""Migration script from Machineuse v1.0 to v2.0."""

import asyncio
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from machineuse.core.storage import StorageProviderFactory, InstanceData, InstanceStatus
from machineuse.core.auth import InstanceKeyManager
from machineuse.core.activity import create_activity_monitor


class V1ToV2Migrator:
    """Handles migration from v1.0 to v2.0."""

    def __init__(self, v1_data_path: str = "/var/lib/container-manager",
                 v2_data_path: str = "/var/lib/machineuse"):
        self.v1_data_path = Path(v1_data_path)
        self.v2_data_path = Path(v2_data_path)
        self.v1_instances_file = self.v1_data_path / "instances.json"
        self.backup_path = self.v2_data_path / "migration_backup"

    async def migrate(self, dry_run: bool = False) -> Dict[str, any]:
        """Perform complete migration from v1.0 to v2.0."""
        migration_report = {
            "started_at": datetime.now().isoformat(),
            "dry_run": dry_run,
            "steps": [],
            "errors": [],
            "statistics": {}
        }

        try:
            # Step 1: Validate prerequisites
            step_result = await self._validate_prerequisites()
            migration_report["steps"].append(step_result)
            if not step_result["success"]:
                return migration_report

            # Step 2: Create backup
            if not dry_run:
                step_result = await self._create_backup()
                migration_report["steps"].append(step_result)

            # Step 3: Initialize v2.0 storage
            storage_provider = await self._initialize_v2_storage(dry_run)
            step_result = {"step": "initialize_v2_storage", "success": True}
            migration_report["steps"].append(step_result)

            # Step 4: Load v1.0 data
            v1_instances = await self._load_v1_instances()
            step_result = {
                "step": "load_v1_instances",
                "success": True,
                "instances_found": len(v1_instances)
            }
            migration_report["steps"].append(step_result)

            # Step 5: Create key manager
            key_manager = await self._create_key_manager()
            step_result = {"step": "create_key_manager", "success": True}
            migration_report["steps"].append(step_result)

            # Step 6: Migrate instances
            migration_stats = await self._migrate_instances(
                v1_instances, storage_provider, key_manager, dry_run
            )
            step_result = {
                "step": "migrate_instances",
                "success": True,
                **migration_stats
            }
            migration_report["steps"].append(step_result)

            # Step 7: Migrate configuration files
            config_stats = await self._migrate_configurations(dry_run)
            step_result = {
                "step": "migrate_configurations",
                "success": True,
                **config_stats
            }
            migration_report["steps"].append(step_result)

            # Step 8: Initialize activity monitoring
            if not dry_run:
                await self._initialize_activity_monitoring(storage_provider)
                step_result = {"step": "initialize_activity_monitoring", "success": True}
                migration_report["steps"].append(step_result)

            # Step 9: Generate migration summary
            migration_report["statistics"] = {
                "total_v1_instances": len(v1_instances),
                "migrated_instances": migration_stats.get("migrated_count", 0),
                "failed_migrations": migration_stats.get("failed_count", 0),
                "config_files_migrated": config_stats.get("migrated_configs", 0)
            }

            if not dry_run:
                await storage_provider.close()

            migration_report["completed_at"] = datetime.now().isoformat()
            migration_report["success"] = True

        except Exception as e:
            migration_report["errors"].append({
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            migration_report["success"] = False

        return migration_report

    async def _validate_prerequisites(self) -> Dict[str, any]:
        """Validate that migration can proceed."""
        step_result = {"step": "validate_prerequisites", "success": True, "checks": []}

        # Check if v1.0 data exists
        if not self.v1_instances_file.exists():
            step_result["checks"].append({
                "check": "v1_instances_file",
                "success": False,
                "message": f"v1.0 instances file not found: {self.v1_instances_file}"
            })
            step_result["success"] = False
        else:
            step_result["checks"].append({
                "check": "v1_instances_file",
                "success": True,
                "message": "v1.0 instances file found"
            })

        # Check write permissions for v2.0 directory
        try:
            self.v2_data_path.mkdir(parents=True, exist_ok=True)
            test_file = self.v2_data_path / ".write_test"
            test_file.write_text("test")
            test_file.unlink()
            step_result["checks"].append({
                "check": "v2_write_permissions",
                "success": True,
                "message": "Write permissions OK"
            })
        except Exception as e:
            step_result["checks"].append({
                "check": "v2_write_permissions",
                "success": False,
                "message": f"Cannot write to v2.0 directory: {e}"
            })
            step_result["success"] = False

        # Check for existing v2.0 data
        v2_db_path = self.v2_data_path / "machineuse.db"
        if v2_db_path.exists():
            step_result["checks"].append({
                "check": "v2_data_exists",
                "success": True,
                "message": "Warning: v2.0 database already exists - will merge data",
                "warning": True
            })

        return step_result

    async def _create_backup(self) -> Dict[str, any]:
        """Create backup of existing data."""
        step_result = {"step": "create_backup", "success": True}

        try:
            self.backup_path.mkdir(parents=True, exist_ok=True)

            # Backup v1.0 instances file
            if self.v1_instances_file.exists():
                backup_file = self.backup_path / f"v1_instances_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                shutil.copy2(self.v1_instances_file, backup_file)
                step_result["v1_backup"] = str(backup_file)

            # Backup existing v2.0 data if it exists
            v2_db_path = self.v2_data_path / "machineuse.db"
            if v2_db_path.exists():
                backup_db = self.backup_path / f"v2_machineuse_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
                shutil.copy2(v2_db_path, backup_db)
                step_result["v2_backup"] = str(backup_db)

            step_result["backup_location"] = str(self.backup_path)

        except Exception as e:
            step_result["success"] = False
            step_result["error"] = str(e)

        return step_result

    async def _initialize_v2_storage(self, dry_run: bool):
        """Initialize v2.0 storage provider."""
        if dry_run:
            # Use temporary database for dry run
            import tempfile
            temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
            db_path = temp_db.name
            temp_db.close()
        else:
            db_path = self.v2_data_path / "machineuse.db"

        storage_provider = StorageProviderFactory.create_provider(
            "sqlite", database_path=str(db_path)
        )
        await storage_provider.initialize()
        return storage_provider

    async def _load_v1_instances(self) -> List[Dict]:
        """Load v1.0 instance data."""
        if not self.v1_instances_file.exists():
            return []

        try:
            with open(self.v1_instances_file, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading v1.0 instances: {e}")
            return []

    async def _create_key_manager(self) -> InstanceKeyManager:
        """Create key manager for v2.0."""
        # In production, this key should be loaded from secure storage
        secret_key = InstanceKeyManager.generate_secret_key()
        return InstanceKeyManager(secret_key)

    async def _migrate_instances(self, v1_instances: List[Dict],
                               storage_provider, key_manager: InstanceKeyManager,
                               dry_run: bool) -> Dict[str, int]:
        """Migrate instances from v1.0 to v2.0 format."""
        migrated_count = 0
        failed_count = 0
        migration_details = []

        for v1_instance in v1_instances:
            try:
                # Convert v1.0 instance to v2.0 format
                v2_instance = await self._convert_v1_to_v2_instance(v1_instance, key_manager)

                if not dry_run:
                    # Check if instance already exists
                    existing = await storage_provider.get_instance(v2_instance.instance_id)
                    if existing:
                        print(f"Instance {v2_instance.instance_id} already exists, skipping...")
                        continue

                    # Create instance in v2.0 storage
                    await storage_provider.create_instance(v2_instance)

                migrated_count += 1
                migration_details.append({
                    "v1_id": v1_instance.get("id"),
                    "v2_id": v2_instance.instance_id,
                    "status": "migrated"
                })

            except Exception as e:
                failed_count += 1
                migration_details.append({
                    "v1_id": v1_instance.get("id"),
                    "error": str(e),
                    "status": "failed"
                })
                print(f"Failed to migrate instance {v1_instance.get('id')}: {e}")

        return {
            "migrated_count": migrated_count,
            "failed_count": failed_count,
            "migration_details": migration_details
        }

    async def _convert_v1_to_v2_instance(self, v1_instance: Dict,
                                       key_manager: InstanceKeyManager) -> InstanceData:
        """Convert v1.0 instance format to v2.0."""
        # Map v1.0 status to v2.0 status
        status_mapping = {
            "running": InstanceStatus.ACTIVE,
            "creating": InstanceStatus.CREATING,
            "stopped": InstanceStatus.DORMANT,
            "failed": InstanceStatus.FAILED
        }

        v1_status = v1_instance.get("status", "stopped")
        v2_status = status_mapping.get(v1_status, InstanceStatus.DORMANT)

        # Generate instance key
        instance_id = v1_instance["id"]
        instance_key = key_manager.generate_instance_key(instance_id)

        # Extract ports information
        ports = {
            "browser": v1_instance.get("http_port", 8080),
            "debug": v1_instance.get("debug_port", 9222),
            "stream": v1_instance.get("stream_port", 5000)
        }

        # Create v2.0 instance data
        return InstanceData(
            instance_id=instance_id,
            instance_key=instance_key,
            subdomain=v1_instance.get("subdomain", f"migrated-{instance_id[:8]}"),
            status=v2_status,
            created_at=datetime.fromisoformat(v1_instance["created_at"]) if "created_at" in v1_instance else datetime.now(),
            last_activity=datetime.now() if v2_status == InstanceStatus.ACTIVE else None,
            idle_timeout_minutes=30,  # Default value
            auto_snapshot=True,  # Default enabled
            container_name=v1_instance.get("name"),
            ports=ports,
            config={
                "migrated_from_v1": True,
                "original_v1_data": v1_instance
            },
            revival_count=0
        )

    async def _migrate_configurations(self, dry_run: bool) -> Dict[str, int]:
        """Migrate configuration files and nginx configs."""
        migrated_configs = 0

        try:
            # Migrate nginx configurations
            nginx_sites_path = Path("/etc/nginx/sites-available")
            if nginx_sites_path.exists():
                # Look for existing machineuse nginx configs
                for config_file in nginx_sites_path.glob("*"):
                    if self._is_machineuse_nginx_config(config_file):
                        if not dry_run:
                            # Update nginx config for v2.0 (add new endpoints)
                            await self._update_nginx_config_for_v2(config_file)
                        migrated_configs += 1

        except Exception as e:
            print(f"Error migrating configurations: {e}")

        return {"migrated_configs": migrated_configs}

    def _is_machineuse_nginx_config(self, config_file: Path) -> bool:
        """Check if nginx config file is related to machineuse."""
        try:
            content = config_file.read_text()
            return "debug_port" in content or "stream_port" in content or "machineuse" in content.lower()
        except Exception:
            return False

    async def _update_nginx_config_for_v2(self, config_file: Path):
        """Update nginx config to support v2.0 API endpoints."""
        try:
            content = config_file.read_text()

            # Add v2.0 API routes if not present
            if "/v2/" not in content:
                # Insert v2.0 routes before the default location block
                v2_routes = """
    # Machineuse v2.0 API routes
    location /v2/ {
        proxy_pass http://127.0.0.1:8000/v2/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
"""
                # Find the location / block and insert before it
                content = content.replace("    location / {", v2_routes + "\n    location / {")

                config_file.write_text(content)
                print(f"Updated nginx config: {config_file}")

        except Exception as e:
            print(f"Failed to update nginx config {config_file}: {e}")

    async def _initialize_activity_monitoring(self, storage_provider):
        """Initialize activity monitoring for migrated instances."""
        try:
            # Create activity monitor
            analytics_db_path = self.v2_data_path / "analytics.db"
            activity_monitor = await create_activity_monitor(storage_provider, str(analytics_db_path))

            # Get all active instances and start monitoring
            instances = await storage_provider.list_instances({"status": InstanceStatus.ACTIVE.value})

            for instance in instances:
                await activity_monitor.start_monitoring_instance(instance.instance_id)
                # Record migration activity
                await activity_monitor.record_activity(
                    instance.instance_id,
                    "api_access",  # Use string instead of enum for simplicity
                    1.0,
                    {"event": "migrated_from_v1", "migration_time": datetime.now().isoformat()}
                )

            print(f"Started monitoring {len(instances)} migrated instances")

        except Exception as e:
            print(f"Failed to initialize activity monitoring: {e}")

    async def rollback(self) -> Dict[str, any]:
        """Rollback migration if something went wrong."""
        rollback_report = {
            "started_at": datetime.now().isoformat(),
            "steps": [],
            "success": False
        }

        try:
            # Restore v1.0 data from backup
            if self.backup_path.exists():
                # Find latest backup
                backup_files = list(self.backup_path.glob("v1_instances_*.json"))
                if backup_files:
                    latest_backup = max(backup_files, key=lambda f: f.stat().st_mtime)
                    shutil.copy2(latest_backup, self.v1_instances_file)
                    rollback_report["steps"].append({
                        "step": "restore_v1_data",
                        "success": True,
                        "backup_used": str(latest_backup)
                    })

                # Remove v2.0 database
                v2_db_path = self.v2_data_path / "machineuse.db"
                if v2_db_path.exists():
                    v2_db_path.unlink()
                    rollback_report["steps"].append({
                        "step": "remove_v2_database",
                        "success": True
                    })

            rollback_report["success"] = True

        except Exception as e:
            rollback_report["steps"].append({
                "step": "rollback_error",
                "success": False,
                "error": str(e)
            })

        rollback_report["completed_at"] = datetime.now().isoformat()
        return rollback_report


async def main():
    """Main migration function."""
    import argparse

    parser = argparse.ArgumentParser(description="Migrate Machineuse from v1.0 to v2.0")
    parser.add_argument("--dry-run", action="store_true", help="Perform dry run without making changes")
    parser.add_argument("--rollback", action="store_true", help="Rollback previous migration")
    parser.add_argument("--v1-path", default="/var/lib/container-manager", help="Path to v1.0 data")
    parser.add_argument("--v2-path", default="/var/lib/machineuse", help="Path to v2.0 data")
    parser.add_argument("--report-file", help="Save migration report to file")

    args = parser.parse_args()

    migrator = V1ToV2Migrator(args.v1_path, args.v2_path)

    if args.rollback:
        print("Starting migration rollback...")
        report = await migrator.rollback()
        print("Rollback completed.")
    else:
        print(f"Starting migration from v1.0 to v2.0 (dry_run={args.dry_run})...")
        report = await migrator.migrate(dry_run=args.dry_run)
        print("Migration completed.")

    # Print report
    print(f"\nMigration Report:")
    print(f"Success: {report['success']}")
    print(f"Started: {report['started_at']}")
    print(f"Completed: {report.get('completed_at', 'N/A')}")

    if "statistics" in report:
        print(f"\nStatistics:")
        for key, value in report["statistics"].items():
            print(f"  {key}: {value}")

    if report.get("errors"):
        print(f"\nErrors:")
        for error in report["errors"]:
            print(f"  {error['timestamp']}: {error['error']}")

    # Save report to file if requested
    if args.report_file:
        with open(args.report_file, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        print(f"\nDetailed report saved to: {args.report_file}")

    # Exit with appropriate code
    sys.exit(0 if report["success"] else 1)


if __name__ == "__main__":
    asyncio.run(main())