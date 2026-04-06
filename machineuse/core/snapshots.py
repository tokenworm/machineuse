"""Snapshot management system for Machineuse v2.0."""

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..models.v2 import SnapshotRequest, SnapshotResponse
from .storage import InstanceData, InstanceStatus, SnapshotRecord, StorageProvider


@dataclass
class SnapshotMetadata:
    """Metadata for snapshots."""

    instance_id: str
    snapshot_type: str
    created_at: datetime
    container_name: str
    container_config: Dict[str, Any]
    filesystem_size: int
    compressed_size: int
    checksum: str
    description: Optional[str] = None


class ContainerSnapshot:
    """Handles container filesystem snapshotting."""

    def __init__(self, snapshots_dir: str = "/var/lib/machineuse/snapshots"):
        self.snapshots_dir = Path(snapshots_dir)
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

    async def create_snapshot(
        self, container_name: str, snapshot_id: str, compress: bool = True
    ) -> Tuple[str, int, str]:
        """Create filesystem snapshot of container."""
        # Container root path (systemd-nspawn containers)
        container_path = Path(f"/var/lib/machines/{container_name}")
        if not container_path.exists():
            raise ValueError(f"Container {container_name} not found")

        # Snapshot file path
        snapshot_file = self.snapshots_dir / f"{snapshot_id}.tar"
        if compress:
            snapshot_file = snapshot_file.with_suffix(".tar.gz")

        # Create snapshot using tar
        compression_flag = "z" if compress else ""
        cmd = [
            "tar",
            f"-c{compression_flag}f",
            str(snapshot_file),
            "-C",
            str(container_path.parent),
            container_name,
        ]

        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )

        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            raise RuntimeError(f"Snapshot creation failed: {stderr.decode()}")

        # Calculate checksum
        checksum = await self._calculate_checksum(snapshot_file)

        return str(snapshot_file), snapshot_file.stat().st_size, checksum

    async def restore_snapshot(self, snapshot_path: str, container_name: str) -> bool:
        """Restore container from snapshot."""
        snapshot_file = Path(snapshot_path)
        if not snapshot_file.exists():
            raise FileNotFoundError(f"Snapshot file not found: {snapshot_path}")

        container_path = Path(f"/var/lib/machines/{container_name}")

        # Remove existing container if it exists
        if container_path.exists():
            shutil.rmtree(container_path)

        # Extract snapshot
        compression_flag = "z" if snapshot_path.endswith(".gz") else ""
        cmd = [
            "tar",
            f"-x{compression_flag}f",
            str(snapshot_file),
            "-C",
            str(container_path.parent),
        ]

        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )

        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            raise RuntimeError(f"Snapshot restoration failed: {stderr.decode()}")

        return True

    async def _calculate_checksum(self, file_path: Path) -> str:
        """Calculate SHA256 checksum of file."""
        sha256_hash = hashlib.sha256()

        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                sha256_hash.update(chunk)

        return sha256_hash.hexdigest()

    async def verify_snapshot(self, snapshot_path: str, expected_checksum: str) -> bool:
        """Verify snapshot integrity."""
        actual_checksum = await self._calculate_checksum(Path(snapshot_path))
        return actual_checksum == expected_checksum

    def cleanup_snapshot(self, snapshot_path: str) -> bool:
        """Remove snapshot file."""
        try:
            Path(snapshot_path).unlink()
            return True
        except Exception:
            return False


class SnapshotManager:
    """Main snapshot management system."""

    def __init__(
        self,
        storage: StorageProvider,
        snapshots_dir: str = "/var/lib/machineuse/snapshots",
        max_snapshots_per_instance: int = 5,
    ):
        self.storage = storage
        self.snapshots_dir = snapshots_dir
        self.max_snapshots_per_instance = max_snapshots_per_instance
        self.container_snapshot = ContainerSnapshot(snapshots_dir)

    async def create_manual_snapshot(
        self, instance_id: str, request: SnapshotRequest
    ) -> SnapshotResponse:
        """Create manual snapshot of an instance."""
        # Get instance data
        instance = await self.storage.get_instance(instance_id)
        if not instance:
            raise ValueError(f"Instance {instance_id} not found")

        if not instance.container_name:
            raise ValueError(f"Instance {instance_id} has no container")

        # Generate snapshot ID
        snapshot_id = f"{instance_id}_{int(datetime.now().timestamp())}"

        # Create the snapshot
        file_path, size_bytes, checksum = await self.container_snapshot.create_snapshot(
            instance.container_name, snapshot_id, request.compress
        )

        # Create metadata
        metadata = SnapshotMetadata(
            instance_id=instance_id,
            snapshot_type=request.snapshot_type,
            created_at=datetime.now(),
            container_name=instance.container_name,
            container_config=instance.config or {},
            filesystem_size=await self._get_container_size(instance.container_name),
            compressed_size=size_bytes,
            checksum=checksum,
            description=request.description,
        )

        # Create snapshot record
        snapshot_record = SnapshotRecord(
            snapshot_id=snapshot_id,
            instance_id=instance_id,
            snapshot_type=request.snapshot_type,
            created_at=metadata.created_at,
            file_path=file_path,
            size_bytes=size_bytes,
            metadata=metadata.__dict__,
        )

        # Store in database
        await self.storage.create_snapshot_record(snapshot_record)

        # Update instance snapshot path
        await self.storage.update_instance(instance_id, {"snapshot_path": file_path})

        # Cleanup old snapshots if needed
        await self._cleanup_old_snapshots(instance_id)

        return SnapshotResponse(
            snapshot_id=snapshot_id,
            instance_id=instance_id,
            snapshot_type=request.snapshot_type,
            created_at=metadata.created_at,
            size_bytes=size_bytes,
            file_path=file_path,
        )

    async def create_auto_snapshot(self, instance_id: str) -> Optional[SnapshotResponse]:
        """Create automatic snapshot when instance goes idle."""
        instance = await self.storage.get_instance(instance_id)
        if not instance or not instance.auto_snapshot:
            return None

        request = SnapshotRequest(
            snapshot_type="auto_idle",
            description=f"Automatic snapshot on idle transition",
            compress=True,
        )

        return await self.create_manual_snapshot(instance_id, request)

    async def restore_from_snapshot(
        self, instance_id: str, snapshot_id: Optional[str] = None
    ) -> bool:
        """Restore instance from snapshot."""
        instance = await self.storage.get_instance(instance_id)
        if not instance:
            raise ValueError(f"Instance {instance_id} not found")

        # Get snapshot to restore from
        if snapshot_id:
            snapshot = await self.storage.get_snapshot(snapshot_id)
            if not snapshot or snapshot.instance_id != instance_id:
                raise ValueError(f"Snapshot {snapshot_id} not found for instance")
        else:
            # Get latest snapshot
            snapshots = await self.storage.list_snapshots(instance_id)
            if not snapshots:
                raise ValueError(f"No snapshots found for instance {instance_id}")
            snapshot = max(snapshots, key=lambda s: s.created_at)

        # Verify snapshot integrity
        if not await self.container_snapshot.verify_snapshot(
            snapshot.file_path, snapshot.metadata.get("checksum", "")
        ):
            raise RuntimeError("Snapshot integrity check failed")

        # Restore container
        container_name = instance.container_name or f"machineuse-{instance_id}"
        success = await self.container_snapshot.restore_snapshot(snapshot.file_path, container_name)

        if success:
            # Update instance status
            await self.storage.update_instance(
                instance_id,
                {
                    "status": InstanceStatus.ACTIVE.value,
                    "container_name": container_name,
                    "dormant_since": None,
                    "revival_count": instance.revival_count + 1,
                },
            )

        return success

    async def list_instance_snapshots(self, instance_id: str) -> List[SnapshotRecord]:
        """List all snapshots for an instance."""
        return await self.storage.list_snapshots(instance_id)

    async def delete_snapshot(self, snapshot_id: str) -> bool:
        """Delete a snapshot."""
        snapshot = await self.storage.get_snapshot(snapshot_id)
        if not snapshot:
            return False

        # Remove file
        self.container_snapshot.cleanup_snapshot(snapshot.file_path)

        # Remove from database
        return await self.storage.delete_snapshot_record(snapshot_id)

    async def _cleanup_old_snapshots(self, instance_id: str):
        """Clean up old snapshots, keeping only the most recent ones."""
        snapshots = await self.storage.list_snapshots(instance_id)

        # Keep only manual snapshots and most recent auto snapshots
        auto_snapshots = [s for s in snapshots if s.snapshot_type.startswith("auto")]
        manual_snapshots = [s for s in snapshots if s.snapshot_type == "manual"]

        # Sort by creation time (newest first)
        auto_snapshots.sort(key=lambda s: s.created_at, reverse=True)

        # Keep only recent auto snapshots
        snapshots_to_delete = auto_snapshots[self.max_snapshots_per_instance :]

        for snapshot in snapshots_to_delete:
            await self.delete_snapshot(snapshot.snapshot_id)

    async def _get_container_size(self, container_name: str) -> int:
        """Get container filesystem size."""
        container_path = Path(f"/var/lib/machines/{container_name}")
        if not container_path.exists():
            return 0

        # Use du command to get size
        try:
            result = subprocess.run(
                ["du", "-sb", str(container_path)], capture_output=True, text=True, check=True
            )
            return int(result.stdout.split()[0])
        except (subprocess.CalledProcessError, ValueError):
            return 0

    async def get_snapshot_statistics(self) -> Dict[str, Any]:
        """Get snapshot system statistics."""
        # Get all snapshots from database
        all_instances = await self.storage.list_instances()

        total_snapshots = 0
        total_size = 0
        snapshots_by_type = {}

        for instance in all_instances:
            snapshots = await self.storage.list_snapshots(instance.instance_id)
            total_snapshots += len(snapshots)

            for snapshot in snapshots:
                total_size += snapshot.size_bytes
                snapshots_by_type[snapshot.snapshot_type] = (
                    snapshots_by_type.get(snapshot.snapshot_type, 0) + 1
                )

        # Disk usage
        disk_usage = shutil.disk_usage(self.snapshots_dir)

        return {
            "total_snapshots": total_snapshots,
            "total_size_bytes": total_size,
            "total_size_mb": total_size / (1024 * 1024),
            "snapshots_by_type": snapshots_by_type,
            "disk_total_bytes": disk_usage.total,
            "disk_used_bytes": disk_usage.used,
            "disk_free_bytes": disk_usage.free,
            "snapshots_directory": str(self.snapshots_dir),
        }

    async def cleanup_orphaned_snapshots(self) -> Dict[str, int]:
        """Clean up snapshot files without database records."""
        snapshot_files = list(self.snapshots_dir.glob("*.tar*"))
        orphaned_files = []
        orphaned_size = 0

        for file_path in snapshot_files:
            # Extract snapshot ID from filename
            snapshot_id = file_path.stem.replace(".tar", "")

            # Check if record exists
            snapshot_record = await self.storage.get_snapshot(snapshot_id)
            if not snapshot_record:
                orphaned_files.append(file_path)
                orphaned_size += file_path.stat().st_size

        # Remove orphaned files
        removed_count = 0
        for file_path in orphaned_files:
            try:
                file_path.unlink()
                removed_count += 1
            except Exception:
                continue

        return {
            "orphaned_files_found": len(orphaned_files),
            "orphaned_files_removed": removed_count,
            "orphaned_size_bytes": orphaned_size,
        }


# Utility functions
async def create_snapshot_manager(
    storage: StorageProvider, snapshots_dir: str = None, max_snapshots: int = 5
) -> SnapshotManager:
    """Create snapshot manager with default configuration."""
    if snapshots_dir is None:
        snapshots_dir = "/var/lib/machineuse/snapshots"

    return SnapshotManager(storage, snapshots_dir, max_snapshots)
