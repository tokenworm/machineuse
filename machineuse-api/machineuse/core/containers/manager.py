"""Container manager for systemd-nspawn instances."""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..storage import InstanceData, InstanceStatus
from ..storage.base import StorageProvider
from .runtime import SystemdNspawnRuntime
from .snapshot import SnapshotManager

logger = logging.getLogger(__name__)


class ContainerManager:
    """Manages container lifecycle using systemd-nspawn."""

    def __init__(
        self, storage_provider: StorageProvider, node_id: str, data_dir: str = "/var/lib/machineuse"
    ):
        self.storage_provider = storage_provider
        self.node_id = node_id
        self.data_dir = data_dir
        self.runtime = SystemdNspawnRuntime(data_dir)
        self.snapshot_manager = SnapshotManager(data_dir)

    async def initialize(self) -> None:
        """Initialize the container manager."""
        await self.runtime.initialize()
        await self.snapshot_manager.initialize()
        logger.info("Container manager initialized")

    async def create_instance(self, instance_data: InstanceData) -> str:
        """Create a new container instance."""
        try:
            # Store instance in database
            instance_id = await self.storage_provider.store_instance(instance_data)

            # Create container using runtime
            await self.runtime.create_container(
                instance_id, instance_data.image, instance_data.config
            )

            # Update status to created
            await self.storage_provider.update_instance(
                instance_id, {"status": InstanceStatus.CREATED.value, "updated_at": datetime.now()}
            )

            logger.info(f"Created instance {instance_id}")
            return instance_id

        except Exception as e:
            logger.error(f"Failed to create instance: {e}")
            # Update status to failed if instance was stored
            if "instance_id" in locals():
                await self.storage_provider.update_instance(
                    instance_id,
                    {
                        "status": InstanceStatus.FAILED.value,
                        "error_message": str(e),
                        "updated_at": datetime.now(),
                    },
                )
            raise

    async def start_instance(self, instance_id: str) -> bool:
        """Start a container instance."""
        try:
            # Get instance data
            instance = await self.storage_provider.get_instance(instance_id)
            if not instance:
                raise ValueError(f"Instance {instance_id} not found")

            # Start container
            await self.runtime.start_container(instance_id)

            # Update status to running
            await self.storage_provider.update_instance(
                instance_id,
                {
                    "status": InstanceStatus.RUNNING.value,
                    "started_at": datetime.now(),
                    "updated_at": datetime.now(),
                },
            )

            logger.info(f"Started instance {instance_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to start instance {instance_id}: {e}")
            await self.storage_provider.update_instance(
                instance_id,
                {
                    "status": InstanceStatus.FAILED.value,
                    "error_message": str(e),
                    "updated_at": datetime.now(),
                },
            )
            return False

    async def stop_instance(self, instance_id: str, graceful: bool = True) -> bool:
        """Stop a container instance."""
        try:
            # Stop container
            await self.runtime.stop_container(instance_id, graceful)

            # Update status to stopped
            await self.storage_provider.update_instance(
                instance_id,
                {
                    "status": InstanceStatus.STOPPED.value,
                    "stopped_at": datetime.now(),
                    "updated_at": datetime.now(),
                },
            )

            logger.info(f"Stopped instance {instance_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to stop instance {instance_id}: {e}")
            return False

    async def delete_instance(self, instance_id: str, force: bool = False) -> bool:
        """Delete a container instance."""
        try:
            # Stop if running
            instance = await self.storage_provider.get_instance(instance_id)
            if instance and instance.status == InstanceStatus.RUNNING:
                await self.stop_instance(instance_id, graceful=not force)

            # Remove container
            await self.runtime.remove_container(instance_id)

            # Remove from database
            await self.storage_provider.delete_instance(instance_id)

            logger.info(f"Deleted instance {instance_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete instance {instance_id}: {e}")
            return False

    async def make_dormant(self, instance_id: str) -> str:
        """Make instance dormant by creating snapshot and stopping."""
        try:
            # Create snapshot
            snapshot_id = await self.snapshot_manager.create_snapshot(instance_id)

            # Stop instance
            await self.stop_instance(instance_id, graceful=True)

            # Update status to dormant
            await self.storage_provider.update_instance(
                instance_id,
                {
                    "status": InstanceStatus.DORMANT.value,
                    "dormant_at": datetime.now(),
                    "updated_at": datetime.now(),
                },
            )

            logger.info(f"Made instance {instance_id} dormant with snapshot {snapshot_id}")
            return snapshot_id

        except Exception as e:
            logger.error(f"Failed to make instance {instance_id} dormant: {e}")
            raise

    async def revive_instance(self, instance_id: str, snapshot_id: Optional[str] = None) -> bool:
        """Revive dormant instance from snapshot."""
        try:
            # Restore from snapshot
            if snapshot_id:
                await self.snapshot_manager.restore_snapshot(instance_id, snapshot_id)
            else:
                # Find latest snapshot
                snapshots = await self.storage_provider.list_snapshots(instance_id)
                if not snapshots:
                    raise ValueError(f"No snapshots found for instance {instance_id}")
                latest_snapshot = max(snapshots, key=lambda s: s.created_at)
                await self.snapshot_manager.restore_snapshot(
                    instance_id, latest_snapshot.snapshot_id
                )

            # Start instance
            await self.start_instance(instance_id)

            logger.info(f"Revived instance {instance_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to revive instance {instance_id}: {e}")
            return False

    async def get_instance_info(self, instance_id: str) -> Dict[str, Any]:
        """Get runtime information about an instance."""
        try:
            runtime_info = await self.runtime.get_container_info(instance_id)
            return runtime_info
        except Exception as e:
            logger.error(f"Failed to get instance info for {instance_id}: {e}")
            return {"error": str(e)}

    async def list_running_instances(self) -> List[str]:
        """List all running instance IDs."""
        try:
            return await self.runtime.list_running_containers()
        except Exception as e:
            logger.error(f"Failed to list running instances: {e}")
            return []

    async def cleanup(self) -> None:
        """Cleanup container manager resources."""
        try:
            await self.runtime.cleanup()
            await self.snapshot_manager.cleanup()
            logger.info("Container manager cleanup completed")
        except Exception as e:
            logger.error(f"Error during container manager cleanup: {e}")

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check of container manager."""
        health_data = {"status": "healthy", "runtime": {}, "snapshots": {}}

        # Check runtime health
        try:
            runtime_health = await self.runtime.health_check()
            health_data["runtime"] = runtime_health
        except Exception as e:
            health_data["runtime"] = {"status": "unhealthy", "error": str(e)}
            health_data["status"] = "unhealthy"

        # Check snapshot manager health
        try:
            snapshot_health = await self.snapshot_manager.health_check()
            health_data["snapshots"] = snapshot_health
        except Exception as e:
            health_data["snapshots"] = {"status": "unhealthy", "error": str(e)}
            health_data["status"] = "unhealthy"

        return health_data
