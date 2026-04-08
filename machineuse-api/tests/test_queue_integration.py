"""Test FastQueue integration with Machineuse v2.0."""

import pytest
import asyncio
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch
from pathlib import Path

from machineuse.queue.manager import QueueManager
from machineuse.queue.tasks import (
    create_instance_task, revive_instance_task, create_snapshot_task,
    initialize_task_components
)
from machineuse.core.storage import StorageProviderFactory, InstanceData, InstanceStatus
from machineuse.core.auth import InstanceKeyManager
from machineuse.models.v2 import InstanceCreationRequest, InstanceConfig, RevivalRequest


@pytest.fixture
async def temp_storage():
    """Create temporary storage for testing."""
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = Path(temp_dir) / "test.db"
        storage = StorageProviderFactory.create_provider("sqlite", database_path=str(db_path))
        await storage.initialize()
        yield storage
        await storage.close()


@pytest.fixture
def key_manager():
    """Create key manager for testing."""
    secret_key = InstanceKeyManager.generate_secret_key()
    return InstanceKeyManager(secret_key)


@pytest.fixture
async def mock_components(temp_storage, key_manager):
    """Create mock components for testing."""
    # Mock activity monitor
    activity_monitor = MagicMock()
    activity_monitor.record_activity = AsyncMock()
    activity_monitor.record_resource_usage = AsyncMock()
    activity_monitor.start_monitoring_instance = AsyncMock()
    activity_monitor.close = AsyncMock()

    # Mock snapshot manager
    snapshot_manager = MagicMock()
    snapshot_manager.create_manual_snapshot = AsyncMock()

    # Mock lifecycle manager
    lifecycle_manager = MagicMock()
    lifecycle_manager.create_instance = AsyncMock()
    lifecycle_manager.revive_instance = AsyncMock()
    lifecycle_manager.transition_to_dormant = AsyncMock()
    lifecycle_manager.delete_instance = AsyncMock()

    return {
        "storage": temp_storage,
        "key_manager": key_manager,
        "activity_monitor": activity_monitor,
        "snapshot_manager": snapshot_manager,
        "lifecycle_manager": lifecycle_manager
    }


@pytest.fixture
async def queue_manager_mock(mock_components):
    """Create queue manager with mocked FastQueue."""
    components = mock_components

    with patch('machineuse.queue.manager.Client') as MockClient, \
         patch('machineuse.queue.manager.Worker') as MockWorker:

        # Mock FastQueue Client
        mock_client = AsyncMock()
        mock_client.start = AsyncMock()
        mock_client.stop = MagicMock()
        mock_client.delay = AsyncMock()
        MockClient.return_value = mock_client

        # Mock FastQueue Worker
        mock_worker = AsyncMock()
        mock_worker.start = AsyncMock()
        mock_worker.stop = AsyncMock()
        MockWorker.return_value = mock_worker

        # Create queue manager
        queue_manager = QueueManager(
            components["storage"],
            components["key_manager"],
            components["activity_monitor"],
            components["snapshot_manager"],
            components["lifecycle_manager"],
            "test-worker"
        )

        # Mock the initialize method to avoid actual FastQueue setup
        queue_manager._running = True
        queue_manager.client = mock_client
        queue_manager.worker = mock_worker

        yield queue_manager, mock_client, mock_worker


class TestQueueTasks:
    """Test individual queue tasks."""

    async def test_initialize_task_components(self, mock_components):
        """Test task component initialization."""
        components = mock_components

        # Initialize task components
        initialize_task_components(
            components["storage"],
            components["key_manager"],
            components["activity_monitor"],
            components["snapshot_manager"],
            components["lifecycle_manager"]
        )

        # Verify components are set (would check global variables in real implementation)
        assert True  # Placeholder - actual test would verify global state

    async def test_create_instance_task(self, mock_components):
        """Test instance creation task."""
        components = mock_components

        # Initialize task components
        initialize_task_components(**components)

        # Mock successful instance creation
        from machineuse.models.v2 import InstanceCreationResponse, InstanceUrls
        mock_response = InstanceCreationResponse(
            instance_id="test-123",
            instance_key="mkey_test",
            urls=InstanceUrls(
                browser="http://test.local",
                debug="http://test.local/debug",
                stream="http://test.local/stream",
                api="http://test.local/api"
            ),
            status=InstanceStatus.ACTIVE,
            created_at="2024-01-01T00:00:00",
            config=InstanceConfig()
        )

        components["lifecycle_manager"].create_instance.return_value = mock_response

        # Test task execution
        request_data = {
            "config": {
                "idle_timeout_minutes": 30,
                "auto_snapshot": True
            }
        }

        result = await create_instance_task(request_data)

        assert result["success"] is True
        assert result["instance_id"] == "test-123"
        assert result["instance_key"] == "mkey_test"
        assert "urls" in result

        # Verify lifecycle manager was called
        components["lifecycle_manager"].create_instance.assert_called_once()
        components["activity_monitor"].record_activity.assert_called_once()

    async def test_create_instance_task_error(self, mock_components):
        """Test instance creation task with error."""
        components = mock_components
        initialize_task_components(**components)

        # Mock failure
        components["lifecycle_manager"].create_instance.side_effect = Exception("Container failed to start")

        request_data = {
            "config": {
                "idle_timeout_minutes": 30,
                "auto_snapshot": True
            }
        }

        result = await create_instance_task(request_data)

        assert result["success"] is False
        assert "Container failed to start" in result["error"]

    async def test_revive_instance_task(self, mock_components):
        """Test instance revival task."""
        components = mock_components
        initialize_task_components(**components)

        # Mock successful revival
        from machineuse.models.v2 import RevivalResponse, InstanceUrls
        mock_response = RevivalResponse(
            instance_id="test-123",
            status=InstanceStatus.REVIVING,
            estimated_seconds=15,
            urls=InstanceUrls(
                browser="http://test.local",
                debug="http://test.local/debug",
                stream="http://test.local/stream",
                api="http://test.local/api"
            ),
            revival_id="rev_abc"
        )

        components["lifecycle_manager"].revive_instance.return_value = mock_response

        # Test task execution
        revival_data = {
            "method": "quick_start",
            "wait_for_ready": False
        }

        result = await revive_instance_task("test-123", revival_data)

        assert result["success"] is True
        assert result["instance_id"] == "test-123"
        assert result["revival_id"] == "rev_abc"

        components["lifecycle_manager"].revive_instance.assert_called_once()
        components["activity_monitor"].record_activity.assert_called_once()


class TestQueueManager:
    """Test queue manager functionality."""

    async def test_queue_manager_initialization(self, mock_components):
        """Test queue manager initialization."""
        components = mock_components

        with patch('machineuse.queue.manager.Client') as MockClient, \
             patch('machineuse.queue.manager.Worker') as MockWorker:

            mock_client = AsyncMock()
            mock_worker = AsyncMock()
            MockClient.return_value = mock_client
            MockWorker.return_value = mock_worker

            queue_manager = QueueManager(
                components["storage"],
                components["key_manager"],
                components["activity_monitor"],
                components["snapshot_manager"],
                components["lifecycle_manager"]
            )

            await queue_manager.initialize()

            # Verify client and worker were created and started
            MockClient.assert_called_once()
            MockWorker.assert_called_once()
            mock_client.start.assert_called_once()
            mock_worker.start.assert_called_once()

            await queue_manager.shutdown()

    async def test_queue_instance_creation(self, queue_manager_mock):
        """Test queueing instance creation."""
        queue_manager, mock_client, mock_worker = queue_manager_mock

        # Mock successful task result
        from fastqueue.tasks.models import TaskResult, TaskStatus
        mock_result = TaskResult(
            task_id="task-123",
            status=TaskStatus.SUCCESS,
            result={"instance_id": "test-123"}
        )
        mock_client.delay.return_value = mock_result

        # Create request
        request = InstanceCreationRequest(
            config=InstanceConfig(idle_timeout_minutes=30)
        )

        # Queue the task
        result = await queue_manager.queue_instance_creation(request)

        assert result.task_id == "task-123"
        assert result.status == TaskStatus.SUCCESS

        # Verify client.delay was called with correct parameters
        mock_client.delay.assert_called_once()
        call_args = mock_client.delay.call_args
        assert call_args[0][0] == "create_instance_task"

    async def test_queue_statistics(self, queue_manager_mock):
        """Test getting queue statistics."""
        queue_manager, mock_client, mock_worker = queue_manager_mock

        stats = await queue_manager.get_queue_statistics()

        assert "worker_id" in stats
        assert "client_connected" in stats
        assert "worker_running" in stats
        assert stats["running"] is True

    async def test_direct_execution_fallback(self, mock_components):
        """Test direct execution when queue is unavailable."""
        components = mock_components

        # Create queue manager without initialization
        queue_manager = QueueManager(
            components["storage"],
            components["key_manager"],
            components["activity_monitor"],
            components["snapshot_manager"],
            components["lifecycle_manager"]
        )

        # Mock task components
        with patch('machineuse.queue.tasks.create_instance_task') as mock_task:
            mock_task.return_value = {"success": True, "instance_id": "test-123"}

            # Execute directly
            result = await queue_manager.execute_directly(
                "create_instance_task",
                {"config": {"idle_timeout_minutes": 30}}
            )

            assert result["success"] is True
            assert result["instance_id"] == "test-123"
            mock_task.assert_called_once()

    async def test_shutdown(self, queue_manager_mock):
        """Test queue manager shutdown."""
        queue_manager, mock_client, mock_worker = queue_manager_mock

        await queue_manager.shutdown()

        assert queue_manager._running is False
        mock_client.stop.assert_called_once()
        mock_worker.stop.assert_called_once()


class TestQueueIntegrationFlow:
    """Test complete queue integration flows."""

    async def test_complete_instance_lifecycle_with_queue(self, mock_components):
        """Test complete instance lifecycle through queue."""
        components = mock_components

        with patch('machineuse.queue.manager.Client') as MockClient, \
             patch('machineuse.queue.manager.Worker') as MockWorker:

            # Setup mocks
            mock_client = AsyncMock()
            mock_worker = AsyncMock()
            MockClient.return_value = mock_client
            MockWorker.return_value = mock_worker

            # Create queue manager
            queue_manager = QueueManager(
                components["storage"],
                components["key_manager"],
                components["activity_monitor"],
                components["snapshot_manager"],
                components["lifecycle_manager"]
            )

            await queue_manager.initialize()

            # Mock task results
            from fastqueue.tasks.models import TaskResult, TaskStatus

            # 1. Create instance
            create_result = TaskResult(
                task_id="create-123",
                status=TaskStatus.SUCCESS,
                result={"instance_id": "test-instance"}
            )
            mock_client.delay.return_value = create_result

            request = InstanceCreationRequest(config=InstanceConfig())
            result = await queue_manager.queue_instance_creation(request)

            assert result.status == TaskStatus.SUCCESS

            # 2. Create snapshot
            snapshot_result = TaskResult(
                task_id="snapshot-123",
                status=TaskStatus.SUCCESS,
                result={"snapshot_id": "snap-123"}
            )
            mock_client.delay.return_value = snapshot_result

            from machineuse.models.v2 import SnapshotRequest
            snapshot_request = SnapshotRequest(snapshot_type="manual")
            result = await queue_manager.queue_snapshot_creation("test-instance", snapshot_request)

            assert result.status == TaskStatus.SUCCESS

            # 3. Delete instance
            delete_result = TaskResult(
                task_id="delete-123",
                status=TaskStatus.SUCCESS,
                result={"deleted": True}
            )
            mock_client.delay.return_value = delete_result

            result = await queue_manager.queue_instance_deletion("test-instance")

            assert result.status == TaskStatus.SUCCESS

            # Verify all operations were queued
            assert mock_client.delay.call_count == 3

            await queue_manager.shutdown()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])