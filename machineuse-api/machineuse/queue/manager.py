"""Queue Manager for Machineuse v2.0 using FastQueue."""

import asyncio
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastqueue import Client, Worker
from fastqueue.tasks.models import TaskPriority, TaskResult

from ..core.activity import ActivityMonitor
from ..core.auth import InstanceKeyManager
from ..core.lifecycle import InstanceLifecycleManager
from ..core.snapshots import SnapshotManager
from ..core.storage import StorageProvider
from ..models.v2 import (
    BatchOperationRequest,
    BatchOperationResponse,
    InstanceCreationRequest,
    RevivalRequest,
    SnapshotRequest,
)
from .tasks import initialize_task_components


class QueueManager:
    """Manages FastQueue integration for Machineuse v2.0."""

    def __init__(
        self,
        storage_provider: StorageProvider,
        key_manager: InstanceKeyManager,
        activity_monitor: ActivityMonitor,
        snapshot_manager: SnapshotManager,
        lifecycle_manager: InstanceLifecycleManager,
        worker_id: Optional[str] = None,
        discovery_address: Optional[str] = None,
    ):

        self.storage_provider = storage_provider
        self.key_manager = key_manager
        self.activity_monitor = activity_monitor
        self.snapshot_manager = snapshot_manager
        self.lifecycle_manager = lifecycle_manager

        # FastQueue components
        self.client: Optional[Client] = None
        self.worker: Optional[Worker] = None

        # Configuration
        self.worker_id = worker_id or f"machineuse-worker-{os.getpid()}"
        self.discovery_address = discovery_address or "tcp://127.0.0.1:6001"
        self.base_address = f"tcp://127.0.0.1:{6000 + (os.getpid() % 1000)}"

        # Background tasks
        self._background_tasks: List[asyncio.Task] = []
        self._running = False

    async def initialize(self):
        """Initialize FastQueue client and worker."""
        try:
            # Initialize task components
            initialize_task_components(
                self.storage_provider,
                self.key_manager,
                self.activity_monitor,
                self.snapshot_manager,
                self.lifecycle_manager,
            )

            # Create and start client
            self.client = Client(
                discovery_address=self.discovery_address,
                timeout=300,  # 5 minutes timeout for long operations
                retries=3,
            )
            await self.client.start()
            print(f"FastQueue client started with discovery address: {self.discovery_address}")

            # Create and start worker
            self.worker = Worker(
                worker_id=self.worker_id,
                base_address=self.base_address,
                discovery_address=self.discovery_address,
                task_modules=["machineuse.queue.tasks"],
            )
            await self.worker.start()
            print(f"FastQueue worker '{self.worker_id}' started at {self.base_address}")

            self._running = True

            # Start background monitoring tasks
            await self._start_background_tasks()

        except Exception as e:
            print(f"Failed to initialize QueueManager: {e}")
            raise

    async def shutdown(self):
        """Shutdown FastQueue components."""
        self._running = False

        # Cancel background tasks
        for task in self._background_tasks:
            task.cancel()

        if self._background_tasks:
            await asyncio.gather(*self._background_tasks, return_exceptions=True)

        # Shutdown client and worker
        if self.client:
            self.client.stop()
            print("FastQueue client stopped")

        if self.worker:
            await self.worker.stop()
            print("FastQueue worker stopped")

    async def _start_background_tasks(self):
        """Start background monitoring and maintenance tasks."""
        # Resource monitoring task (every 30 seconds)
        self._background_tasks.append(asyncio.create_task(self._resource_monitoring_loop()))

        # Cleanup task (every hour)
        self._background_tasks.append(asyncio.create_task(self._cleanup_loop()))

        # Health check task (every 5 minutes)
        self._background_tasks.append(asyncio.create_task(self._health_check_loop()))

        print(f"Started {len(self._background_tasks)} background tasks")

    async def _resource_monitoring_loop(self):
        """Background task to monitor instance resources."""
        while self._running:
            try:
                # Get all active instances
                active_instances = await self.storage_provider.list_instances({"status": "active"})

                # Submit monitoring tasks for each instance
                for instance in active_instances:
                    await self.client.delay(
                        "monitor_instance_resources_task",
                        instance.instance_id,
                        priority=TaskPriority.LOW,
                    )

                await asyncio.sleep(30)  # Monitor every 30 seconds

            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error in resource monitoring loop: {e}")
                await asyncio.sleep(60)  # Wait longer on error

    async def _cleanup_loop(self):
        """Background task for system cleanup."""
        while self._running:
            try:
                # Run cleanup every hour
                await asyncio.sleep(3600)

                if not self._running:
                    break

                # Submit cleanup task
                await self.client.delay(
                    "cleanup_old_data_task",
                    30,  # Clean data older than 30 days
                    priority=TaskPriority.LOW,
                )

            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error in cleanup loop: {e}")
                await asyncio.sleep(300)  # Wait 5 minutes on error

    async def _health_check_loop(self):
        """Background task for system health checks."""
        while self._running:
            try:
                await asyncio.sleep(300)  # Check every 5 minutes

                if not self._running:
                    break

                # Submit health check task
                await self.client.delay("system_health_check_task", priority=TaskPriority.NORMAL)

            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"Error in health check loop: {e}")
                await asyncio.sleep(300)

    # High-level queue operations for API endpoints

    async def queue_instance_creation(self, request: InstanceCreationRequest) -> TaskResult:
        """Queue instance creation task."""
        return await self.client.delay(
            "create_instance_task", request.dict(), priority=TaskPriority.HIGH
        )

    async def queue_instance_revival(self, instance_id: str, request: RevivalRequest) -> TaskResult:
        """Queue instance revival task."""
        return await self.client.delay(
            "revive_instance_task", instance_id, request.dict(), priority=TaskPriority.CRITICAL
        )

    async def queue_snapshot_creation(
        self, instance_id: str, request: SnapshotRequest
    ) -> TaskResult:
        """Queue snapshot creation task."""
        return await self.client.delay(
            "create_snapshot_task", instance_id, request.dict(), priority=TaskPriority.NORMAL
        )

    async def queue_dormant_transition(self, instance_id: str) -> TaskResult:
        """Queue transition to dormant state."""
        return await self.client.delay(
            "transition_to_dormant_task", instance_id, priority=TaskPriority.NORMAL
        )

    async def queue_instance_deletion(self, instance_id: str) -> TaskResult:
        """Queue instance deletion task."""
        return await self.client.delay(
            "delete_instance_task", instance_id, priority=TaskPriority.HIGH
        )

    async def queue_batch_operation(self, request: BatchOperationRequest) -> TaskResult:
        """Queue batch operation on multiple instances."""
        return await self.client.delay(
            "batch_operation_task",
            request.instance_ids,
            request.operation,
            request.parameters or {},
            priority=TaskPriority.NORMAL,
        )

    # Queue status and management

    async def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get status of a queued task (if supported by FastQueue)."""
        # Note: This depends on FastQueue's task status tracking capabilities
        # May need to implement custom task tracking if not available
        try:
            # This is a placeholder - actual implementation depends on FastQueue API
            return {
                "task_id": task_id,
                "status": "unknown",
                "message": "Task status tracking not yet implemented",
            }
        except Exception as e:
            return {"task_id": task_id, "error": str(e)}

    async def get_queue_statistics(self) -> Dict[str, Any]:
        """Get queue statistics and health information."""
        try:
            # Get worker statistics (if available from FastQueue)
            stats = {
                "worker_id": self.worker_id,
                "worker_address": self.base_address,
                "discovery_address": self.discovery_address,
                "client_connected": self.client is not None,
                "worker_running": self.worker is not None,
                "background_tasks": len(self._background_tasks),
                "running": self._running,
                "timestamp": datetime.now().isoformat(),
            }

            return stats

        except Exception as e:
            return {"error": str(e), "timestamp": datetime.now().isoformat()}

    # Queue-only architecture - no fallback methods


async def create_queue_manager(
    storage_provider: StorageProvider,
    key_manager: InstanceKeyManager,
    activity_monitor: ActivityMonitor,
    snapshot_manager: SnapshotManager,
    lifecycle_manager: InstanceLifecycleManager,
    worker_id: Optional[str] = None,
    discovery_address: Optional[str] = None,
) -> QueueManager:
    """Create and initialize queue manager."""
    manager = QueueManager(
        storage_provider,
        key_manager,
        activity_monitor,
        snapshot_manager,
        lifecycle_manager,
        worker_id,
        discovery_address,
    )

    await manager.initialize()
    return manager
