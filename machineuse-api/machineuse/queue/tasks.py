"""Machineuse v2.0 task definitions for FastQueue integration."""

import asyncio
import json
from datetime import datetime
from typing import Any, Dict, Optional

from fastqueue import task
from fastqueue.tasks.models import TaskPriority

from ..core.activity import ActivityType
from ..core.auth import InstanceKeyManager
from ..core.lifecycle import InstanceLifecycleManager
from ..core.snapshots import SnapshotManager
from ..core.storage import InstanceStatus, StorageProviderFactory
from ..models.v2 import InstanceCreationRequest, RevivalMethod, RevivalRequest, SnapshotRequest

# Global components (initialized by the queue manager)
storage_provider = None
key_manager = None
activity_monitor = None
snapshot_manager = None
lifecycle_manager = None


def initialize_task_components(storage_prov, key_mgr, activity_mon, snapshot_mgr, lifecycle_mgr):
    """Initialize global components for task execution."""
    global storage_provider, key_manager, activity_monitor, snapshot_manager, lifecycle_manager
    storage_provider = storage_prov
    key_manager = key_mgr
    activity_monitor = activity_mon
    snapshot_manager = snapshot_mgr
    lifecycle_manager = lifecycle_mgr


@task
async def create_instance_task(request_data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new browser instance."""
    try:
        # Convert dict back to Pydantic model
        request = InstanceCreationRequest(**request_data)

        # Create instance using lifecycle manager
        response = await lifecycle_manager.create_instance(request)

        # Record creation in activity monitor
        await activity_monitor.record_activity(
            response.instance_id,
            ActivityType.API_ACCESS,
            1.0,
            {"event": "instance_created_via_queue", "template": request_data.get("template_id")},
        )

        return {
            "success": True,
            "instance_id": response.instance_id,
            "instance_key": response.instance_key,
            "urls": response.urls.dict(),
            "status": response.status.value,
        }

    except Exception as e:
        return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}


@task
async def revive_instance_task(instance_id: str, revival_data: Dict[str, Any]) -> Dict[str, Any]:
    """Revive a dormant instance."""
    try:
        # Convert dict to revival request
        revival_request = RevivalRequest(**revival_data)

        # Revive using lifecycle manager
        response = await lifecycle_manager.revive_instance(instance_id, revival_request)

        # Record revival activity
        await activity_monitor.record_activity(
            instance_id,
            ActivityType.API_ACCESS,
            1.0,
            {"event": "instance_revived_via_queue", "method": revival_data.get("method")},
        )

        return {
            "success": True,
            "instance_id": response.instance_id,
            "status": response.status.value,
            "estimated_seconds": response.estimated_seconds,
            "revival_id": response.revival_id,
            "urls": response.urls.dict(),
        }

    except Exception as e:
        return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}


@task
async def create_snapshot_task(instance_id: str, snapshot_data: Dict[str, Any]) -> Dict[str, Any]:
    """Create a snapshot of an instance."""
    try:
        # Convert dict to snapshot request
        snapshot_request = SnapshotRequest(**snapshot_data)

        # Create snapshot
        response = await snapshot_manager.create_manual_snapshot(instance_id, snapshot_request)

        # Record snapshot activity
        await activity_monitor.record_activity(
            instance_id,
            ActivityType.API_ACCESS,
            1.0,
            {"event": "snapshot_created_via_queue", "type": snapshot_data.get("snapshot_type")},
        )

        return {
            "success": True,
            "snapshot_id": response.snapshot_id,
            "instance_id": response.instance_id,
            "size_bytes": response.size_bytes,
            "file_path": response.file_path,
        }

    except Exception as e:
        return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}


@task
async def transition_to_dormant_task(instance_id: str) -> Dict[str, Any]:
    """Transition an instance to dormant state."""
    try:
        # Transition to dormant
        success = await lifecycle_manager.transition_to_dormant(instance_id)

        if success:
            # Record dormancy activity
            await activity_monitor.record_activity(
                instance_id,
                ActivityType.API_ACCESS,
                0.0,
                {"event": "transitioned_to_dormant_via_queue"},
            )

            return {
                "success": True,
                "instance_id": instance_id,
                "status": "dormant",
                "timestamp": datetime.now().isoformat(),
            }
        else:
            return {
                "success": False,
                "error": "Failed to transition to dormant",
                "instance_id": instance_id,
            }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "instance_id": instance_id,
            "timestamp": datetime.now().isoformat(),
        }


@task
async def delete_instance_task(instance_id: str) -> Dict[str, Any]:
    """Delete an instance permanently."""
    try:
        # Delete instance
        success = await lifecycle_manager.delete_instance(instance_id)

        if success:
            return {
                "success": True,
                "instance_id": instance_id,
                "message": "Instance deleted successfully",
                "timestamp": datetime.now().isoformat(),
            }
        else:
            return {
                "success": False,
                "error": "Instance not found or could not be deleted",
                "instance_id": instance_id,
            }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "instance_id": instance_id,
            "timestamp": datetime.now().isoformat(),
        }


@task
async def cleanup_old_data_task(days: int = 30) -> Dict[str, Any]:
    """Clean up old activity data and snapshots."""
    try:
        # Clean up activity data
        activity_cleanup = await activity_monitor.cleanup_old_data(days)

        # Clean up orphaned snapshots
        snapshot_cleanup = await snapshot_manager.cleanup_orphaned_snapshots()

        # Clean up failed instances
        failed_cleanup = await lifecycle_manager.cleanup_failed_instances()

        return {
            "success": True,
            "activity_cleanup": activity_cleanup,
            "snapshot_cleanup": snapshot_cleanup,
            "failed_instances_cleaned": failed_cleanup,
            "timestamp": datetime.now().isoformat(),
        }

    except Exception as e:
        return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}


@task
async def monitor_instance_resources_task(instance_id: str) -> Dict[str, Any]:
    """Monitor and record resource usage for an instance."""
    try:
        # Get instance
        instance = await storage_provider.get_instance(instance_id)
        if not instance:
            return {"success": False, "error": "Instance not found", "instance_id": instance_id}

        if not instance.container_name:
            return {
                "success": False,
                "error": "Instance has no container",
                "instance_id": instance_id,
            }

        # Get resource usage
        from ..core.activity import ContainerMonitor

        monitor = ContainerMonitor()
        is_active, usage = await monitor.is_container_active(
            instance.container_name, {"cpu_percent": 5.0, "memory_mb": 100.0}
        )

        if usage:
            # Record resource usage
            await activity_monitor.record_resource_usage(instance_id, usage)

            # Record activity if container is active
            if is_active:
                await activity_monitor.record_activity(
                    instance_id, ActivityType.CONTAINER_CPU, usage.cpu_percent
                )

        return {
            "success": True,
            "instance_id": instance_id,
            "is_active": is_active,
            "usage": usage.dict() if usage else None,
            "timestamp": datetime.now().isoformat(),
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "instance_id": instance_id,
            "timestamp": datetime.now().isoformat(),
        }


@task
async def batch_operation_task(
    instance_ids: list, operation: str, parameters: Dict[str, Any] = None
) -> Dict[str, Any]:
    """Perform batch operations on multiple instances."""
    try:
        results = []
        successful = 0
        failed = 0

        for instance_id in instance_ids:
            try:
                if operation == "transition_to_dormant":
                    success = await lifecycle_manager.transition_to_dormant(instance_id)
                    result = {"instance_id": instance_id, "success": success}

                elif operation == "delete":
                    success = await lifecycle_manager.delete_instance(instance_id)
                    result = {"instance_id": instance_id, "success": success}

                elif operation == "create_snapshot":
                    snapshot_request = SnapshotRequest(
                        snapshot_type="batch",
                        description=f"Batch snapshot for {instance_id}",
                        compress=True,
                    )
                    snapshot_response = await snapshot_manager.create_manual_snapshot(
                        instance_id, snapshot_request
                    )
                    result = {
                        "instance_id": instance_id,
                        "success": True,
                        "snapshot_id": snapshot_response.snapshot_id,
                    }

                else:
                    result = {
                        "instance_id": instance_id,
                        "success": False,
                        "error": f"Unknown operation: {operation}",
                    }

                if result.get("success"):
                    successful += 1
                else:
                    failed += 1

                results.append(result)

            except Exception as e:
                failed += 1
                results.append({"instance_id": instance_id, "success": False, "error": str(e)})

        return {
            "success": True,
            "total": len(instance_ids),
            "successful": successful,
            "failed": failed,
            "results": results,
            "operation": operation,
            "timestamp": datetime.now().isoformat(),
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "operation": operation,
            "timestamp": datetime.now().isoformat(),
        }


@task
async def system_health_check_task() -> Dict[str, Any]:
    """Perform system health check and collect metrics."""
    try:
        # Get system statistics
        stats = await lifecycle_manager.get_system_statistics()

        # Get storage health
        storage_health = await storage_provider.health_check()

        # Get snapshot statistics
        snapshot_stats = await snapshot_manager.get_snapshot_statistics()

        return {
            "success": True,
            "system_stats": stats,
            "storage_health": storage_health,
            "snapshot_stats": snapshot_stats,
            "timestamp": datetime.now().isoformat(),
        }

    except Exception as e:
        return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}
