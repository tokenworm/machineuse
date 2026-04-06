"""Snapshot management for container instances."""

import asyncio
import logging
import shutil
import tarfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class SnapshotManager:
    """Manages filesystem snapshots for container instances."""

    def __init__(self, data_dir: str = "/var/lib/machineuse"):
        self.data_dir = Path(data_dir)
        self.snapshots_dir = self.data_dir / "snapshots"
        self.containers_dir = self.data_dir / "containers"

    async def initialize(self) -> None:
        """Initialize the snapshot manager."""
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Snapshot manager initialized")

    async def create_snapshot(self, instance_id: str) -> str:
        """Create a snapshot of an instance."""
        container_path = self.containers_dir / instance_id

        if not container_path.exists():
            raise ValueError(f"Container {instance_id} does not exist")

        # Generate snapshot ID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        snapshot_id = f"{instance_id}_{timestamp}"
        snapshot_path = self.snapshots_dir / f"{snapshot_id}.tar.gz"

        try:
            logger.info(f"Creating snapshot {snapshot_id} for instance {instance_id}")

            # Create compressed archive of container filesystem
            await self._create_archive(container_path, snapshot_path)

            # Create metadata file
            metadata = {
                "snapshot_id": snapshot_id,
                "instance_id": instance_id,
                "created_at": datetime.now().isoformat(),
                "size_bytes": snapshot_path.stat().st_size,
                "compression": "gzip",
            }

            metadata_path = self.snapshots_dir / f"{snapshot_id}.json"
            with open(metadata_path, "w") as f:
                import json

                json.dump(metadata, f, indent=2)

            logger.info(f"Created snapshot {snapshot_id} ({metadata['size_bytes']} bytes)")
            return snapshot_id

        except Exception as e:
            # Clean up on failure
            if snapshot_path.exists():
                snapshot_path.unlink()
            logger.error(f"Failed to create snapshot for {instance_id}: {e}")
            raise

    async def restore_snapshot(self, instance_id: str, snapshot_id: str) -> None:
        """Restore an instance from a snapshot."""
        snapshot_path = self.snapshots_dir / f"{snapshot_id}.tar.gz"
        container_path = self.containers_dir / instance_id

        if not snapshot_path.exists():
            raise ValueError(f"Snapshot {snapshot_id} does not exist")

        try:
            logger.info(f"Restoring instance {instance_id} from snapshot {snapshot_id}")

            # Remove existing container directory if it exists
            if container_path.exists():
                shutil.rmtree(container_path)

            # Create container directory
            container_path.mkdir(parents=True, exist_ok=True)

            # Extract archive
            await self._extract_archive(snapshot_path, container_path)

            logger.info(f"Restored instance {instance_id} from snapshot {snapshot_id}")

        except Exception as e:
            logger.error(f"Failed to restore snapshot {snapshot_id}: {e}")
            # Clean up partial restoration
            if container_path.exists():
                shutil.rmtree(container_path)
            raise

    async def delete_snapshot(self, snapshot_id: str) -> bool:
        """Delete a snapshot and its metadata."""
        snapshot_path = self.snapshots_dir / f"{snapshot_id}.tar.gz"
        metadata_path = self.snapshots_dir / f"{snapshot_id}.json"

        try:
            deleted_files = 0

            if snapshot_path.exists():
                snapshot_path.unlink()
                deleted_files += 1

            if metadata_path.exists():
                metadata_path.unlink()
                deleted_files += 1

            if deleted_files > 0:
                logger.info(f"Deleted snapshot {snapshot_id}")
                return True
            else:
                logger.warning(f"Snapshot {snapshot_id} not found")
                return False

        except Exception as e:
            logger.error(f"Failed to delete snapshot {snapshot_id}: {e}")
            return False

    async def list_snapshots(self, instance_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List all snapshots or snapshots for a specific instance."""
        snapshots = []

        try:
            for metadata_file in self.snapshots_dir.glob("*.json"):
                try:
                    with open(metadata_file, "r") as f:
                        import json

                        metadata = json.load(f)

                    # Filter by instance_id if specified
                    if instance_id and metadata.get("instance_id") != instance_id:
                        continue

                    snapshots.append(metadata)

                except Exception as e:
                    logger.warning(f"Failed to read metadata from {metadata_file}: {e}")

            # Sort by creation time
            snapshots.sort(key=lambda x: x.get("created_at", ""), reverse=True)

        except Exception as e:
            logger.error(f"Failed to list snapshots: {e}")

        return snapshots

    async def get_snapshot_info(self, snapshot_id: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific snapshot."""
        metadata_path = self.snapshots_dir / f"{snapshot_id}.json"

        if not metadata_path.exists():
            return None

        try:
            with open(metadata_path, "r") as f:
                import json

                metadata = json.load(f)

            # Add current file status
            snapshot_path = self.snapshots_dir / f"{snapshot_id}.tar.gz"
            metadata["exists"] = snapshot_path.exists()

            if snapshot_path.exists():
                stat = snapshot_path.stat()
                metadata["actual_size_bytes"] = stat.st_size
                metadata["modified_at"] = datetime.fromtimestamp(stat.st_mtime).isoformat()

            return metadata

        except Exception as e:
            logger.error(f"Failed to get snapshot info for {snapshot_id}: {e}")
            return None

    async def cleanup_old_snapshots(
        self, max_age_days: int = 30, max_snapshots_per_instance: int = 5
    ) -> int:
        """Clean up old snapshots based on age and count limits."""
        cleanup_count = 0

        try:
            snapshots = await self.list_snapshots()

            # Group by instance_id
            snapshots_by_instance = {}
            for snapshot in snapshots:
                instance_id = snapshot.get("instance_id")
                if instance_id not in snapshots_by_instance:
                    snapshots_by_instance[instance_id] = []
                snapshots_by_instance[instance_id].append(snapshot)

            # Clean up old snapshots
            cutoff_date = datetime.now().timestamp() - (max_age_days * 24 * 3600)

            for instance_id, instance_snapshots in snapshots_by_instance.items():
                # Sort by creation time (newest first)
                instance_snapshots.sort(key=lambda x: x.get("created_at", ""), reverse=True)

                for i, snapshot in enumerate(instance_snapshots):
                    snapshot_id = snapshot.get("snapshot_id")
                    created_at = snapshot.get("created_at", "")

                    should_delete = False

                    # Delete if too old
                    try:
                        snapshot_timestamp = datetime.fromisoformat(
                            created_at.replace("Z", "+00:00")
                        ).timestamp()
                        if snapshot_timestamp < cutoff_date:
                            should_delete = True
                    except Exception:
                        pass

                    # Delete if exceeds max count (keep newest)
                    if i >= max_snapshots_per_instance:
                        should_delete = True

                    if should_delete and snapshot_id:
                        if await self.delete_snapshot(snapshot_id):
                            cleanup_count += 1

            if cleanup_count > 0:
                logger.info(f"Cleaned up {cleanup_count} old snapshots")

        except Exception as e:
            logger.error(f"Failed to cleanup old snapshots: {e}")

        return cleanup_count

    async def _create_archive(self, source_path: Path, archive_path: Path) -> None:
        """Create a compressed archive of a directory."""

        def _create_tar():
            with tarfile.open(archive_path, "w:gz", compresslevel=6) as tar:
                tar.add(source_path, arcname=".")

        # Run in executor to avoid blocking
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _create_tar)

    async def _extract_archive(self, archive_path: Path, destination_path: Path) -> None:
        """Extract a compressed archive to a directory."""

        def _extract_tar():
            with tarfile.open(archive_path, "r:gz") as tar:
                tar.extractall(destination_path)

        # Run in executor to avoid blocking
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _extract_tar)

    async def cleanup(self) -> None:
        """Cleanup snapshot manager resources."""
        logger.info("Snapshot manager cleanup completed")

    async def health_check(self) -> Dict[str, Any]:
        """Check snapshot manager health."""
        health = {
            "status": "healthy",
            "snapshots_dir": str(self.snapshots_dir),
            "snapshots_accessible": False,
            "total_snapshots": 0,
            "total_size_mb": 0,
        }

        try:
            # Check directory access
            health["snapshots_accessible"] = (
                self.snapshots_dir.exists() and self.snapshots_dir.is_dir()
            )

            if health["snapshots_accessible"]:
                # Count snapshots and calculate total size
                total_size = 0
                snapshot_count = 0

                for snapshot_file in self.snapshots_dir.glob("*.tar.gz"):
                    snapshot_count += 1
                    total_size += snapshot_file.stat().st_size

                health["total_snapshots"] = snapshot_count
                health["total_size_mb"] = round(total_size / (1024 * 1024), 2)

            else:
                health["status"] = "unhealthy"

        except Exception as e:
            health["status"] = "unhealthy"
            health["error"] = str(e)

        return health
