"""Comprehensive integration tests for Machineuse v2.0."""

import pytest
import asyncio
import tempfile
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from machineuse.core.storage import StorageProviderFactory, InstanceData, InstanceStatus
from machineuse.core.auth import InstanceKeyManager, AuthenticationManager
from machineuse.core.activity import ActivityMonitor, ActivityType
from machineuse.core.snapshots import SnapshotManager
from machineuse.core.lifecycle import InstanceLifecycleManager
from machineuse.models.v2 import (
    InstanceConfig, InstanceCreationRequest, RevivalRequest, RevivalMethod,
    SnapshotRequest
)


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
async def auth_manager(temp_storage, key_manager):
    """Create auth manager for testing."""
    return AuthenticationManager(temp_storage, key_manager)


@pytest.fixture
async def activity_monitor(temp_storage):
    """Create activity monitor for testing."""
    with tempfile.TemporaryDirectory() as temp_dir:
        duckdb_path = Path(temp_dir) / "analytics.db"
        monitor = ActivityMonitor(temp_storage, str(duckdb_path))
        await monitor.initialize()
        yield monitor
        await monitor.close()


@pytest.fixture
async def snapshot_manager(temp_storage):
    """Create snapshot manager for testing."""
    with tempfile.TemporaryDirectory() as temp_dir:
        manager = SnapshotManager(temp_storage, temp_dir, max_snapshots_per_instance=3)
        yield manager


@pytest.fixture
async def lifecycle_manager(temp_storage, key_manager, activity_monitor, snapshot_manager):
    """Create lifecycle manager for testing."""
    with patch('machineuse.core.lifecycle.ContainerManager'):
        manager = InstanceLifecycleManager(
            temp_storage, key_manager, activity_monitor, snapshot_manager, "test.local"
        )
        # Mock container operations
        manager.container_manager.create_container = AsyncMock(
            return_value=("test-container", "test-subdomain", {"browser": 8080, "debug": 9222, "api": 8081})
        )
        manager.container_manager.stop_container = AsyncMock(return_value=True)
        manager.container_manager.remove_container = AsyncMock(return_value=True)
        manager.container_manager.is_container_running = MagicMock(return_value=True)
        yield manager


class TestStorageProvider:
    """Test storage provider functionality."""

    async def test_instance_crud(self, temp_storage):
        """Test basic instance CRUD operations."""
        # Create instance
        instance_data = InstanceData(
            instance_id="test-123",
            instance_key="test-key",
            subdomain="test-sub",
            status=InstanceStatus.ACTIVE,
            created_at=datetime.now(),
            last_activity=datetime.now()
        )

        instance_id = await temp_storage.create_instance(instance_data)
        assert instance_id == "test-123"

        # Read instance
        retrieved = await temp_storage.get_instance("test-123")
        assert retrieved is not None
        assert retrieved.instance_id == "test-123"
        assert retrieved.status == InstanceStatus.ACTIVE

        # Update instance
        success = await temp_storage.update_instance("test-123", {
            "status": InstanceStatus.IDLE.value
        })
        assert success

        updated = await temp_storage.get_instance("test-123")
        assert updated.status == InstanceStatus.IDLE

        # List instances
        instances = await temp_storage.list_instances()
        assert len(instances) == 1

        # Count instances
        count = await temp_storage.count_instances()
        assert count == 1

        # Delete instance
        success = await temp_storage.delete_instance("test-123")
        assert success

        deleted = await temp_storage.get_instance("test-123")
        assert deleted is None

    async def test_instance_filtering(self, temp_storage):
        """Test instance filtering and pagination."""
        # Create multiple instances
        for i in range(5):
            instance_data = InstanceData(
                instance_id=f"test-{i}",
                instance_key=f"key-{i}",
                subdomain=f"sub-{i}",
                status=InstanceStatus.ACTIVE if i % 2 == 0 else InstanceStatus.IDLE,
                created_at=datetime.now() - timedelta(hours=i),
                last_activity=datetime.now()
            )
            await temp_storage.create_instance(instance_data)

        # Filter by status
        active_instances = await temp_storage.list_instances({"status": InstanceStatus.ACTIVE.value})
        assert len(active_instances) == 3

        idle_instances = await temp_storage.list_instances({"status": InstanceStatus.IDLE.value})
        assert len(idle_instances) == 2

        # Test pagination
        paginated = await temp_storage.list_instances(limit=2, offset=1)
        assert len(paginated) == 2

        # Count with filters
        active_count = await temp_storage.count_instances({"status": InstanceStatus.ACTIVE.value})
        assert active_count == 3


class TestAuthentication:
    """Test authentication system."""

    def test_key_generation_and_validation(self, key_manager):
        """Test instance key generation and validation."""
        # Generate key
        instance_id = "test-instance"
        key = key_manager.generate_instance_key(instance_id)

        assert key.startswith("mkey_")
        assert len(key) > 20

        # Validate key
        valid, data = key_manager.validate_instance_key(key)
        assert valid
        assert data["instance_id"] == instance_id
        assert data["version"] == "v2.0"

        # Test invalid key
        valid, data = key_manager.validate_instance_key("invalid-key")
        assert not valid
        assert data is None

        # Test extract instance ID
        extracted_id = key_manager.extract_instance_id(key)
        assert extracted_id == instance_id

    async def test_session_management(self, auth_manager, temp_storage, key_manager):
        """Test session creation and management."""
        # Create instance first
        instance_data = InstanceData(
            instance_id="test-session",
            instance_key=key_manager.generate_instance_key("test-session"),
            subdomain="test-sub",
            status=InstanceStatus.ACTIVE,
            created_at=datetime.now()
        )
        await temp_storage.create_instance(instance_data)

        # Create session
        session = await auth_manager.create_session(
            "test-session",
            instance_data.instance_key,
            "192.168.1.1",
            "test-agent"
        )

        assert session.instance_id == "test-session"
        assert session.ip_address == "192.168.1.1"
        assert session.active

        # Update session activity
        success = await auth_manager.update_session_activity(session.session_id)
        assert success

        # Get active sessions
        sessions = await auth_manager.get_active_sessions("test-session")
        assert len(sessions) == 1

        # Revoke session
        success = await auth_manager.revoke_session(session.session_id)
        assert success

        sessions = await auth_manager.get_active_sessions("test-session")
        assert len(sessions) == 0


class TestActivityMonitoring:
    """Test activity monitoring system."""

    async def test_activity_recording(self, activity_monitor):
        """Test recording and retrieving activity data."""
        instance_id = "test-activity"

        # Record various activities
        await activity_monitor.record_activity(
            instance_id, ActivityType.BROWSER_REQUEST, 1.0
        )
        await activity_monitor.record_activity(
            instance_id, ActivityType.CONTAINER_CPU, 75.5
        )
        await activity_monitor.record_activity(
            instance_id, ActivityType.API_ACCESS, 1.0, {"endpoint": "status"}
        )

        # Get activity summary
        summary = await activity_monitor.get_instance_activity_summary(instance_id, 1)

        assert summary["instance_id"] == instance_id
        assert "activity_events" in summary
        assert "resource_usage" in summary

    async def test_resource_usage_recording(self, activity_monitor):
        """Test resource usage tracking."""
        from machineuse.models.v2 import ResourceUsage

        instance_id = "test-resources"
        usage = ResourceUsage(
            cpu_percent=45.2,
            memory_mb=512.0,
            disk_mb=1024.0,
            network_active=True
        )

        await activity_monitor.record_resource_usage(instance_id, usage)

        # Get summary should include resource data
        summary = await activity_monitor.get_instance_activity_summary(instance_id, 1)
        assert "resource_usage" in summary

    async def test_monitoring_lifecycle(self, activity_monitor, temp_storage):
        """Test monitoring start/stop lifecycle."""
        instance_id = "test-lifecycle"

        # Create mock instance
        instance_data = InstanceData(
            instance_id=instance_id,
            instance_key="test-key",
            subdomain="test-sub",
            status=InstanceStatus.ACTIVE,
            created_at=datetime.now(),
            container_name="test-container"
        )
        await temp_storage.create_instance(instance_data)

        # Start monitoring
        await activity_monitor.start_monitoring_instance(instance_id)
        assert instance_id in activity_monitor._monitoring_tasks

        # Stop monitoring
        await activity_monitor.stop_monitoring_instance(instance_id)
        assert instance_id not in activity_monitor._monitoring_tasks


class TestSnapshotManagement:
    """Test snapshot management system."""

    async def test_snapshot_metadata_operations(self, snapshot_manager, temp_storage):
        """Test snapshot metadata operations without actual filesystem operations."""
        # Create instance
        instance_data = InstanceData(
            instance_id="test-snapshot",
            instance_key="test-key",
            subdomain="test-sub",
            status=InstanceStatus.ACTIVE,
            created_at=datetime.now(),
            container_name="test-container"
        )
        await temp_storage.create_instance(instance_data)

        # Mock the container snapshot operations
        with patch.object(snapshot_manager.container_snapshot, 'create_snapshot') as mock_create:
            mock_create.return_value = ("/fake/path/snapshot.tar.gz", 1024, "fake-checksum")

            # Create snapshot request
            request = SnapshotRequest(
                snapshot_type="manual",
                description="Test snapshot",
                compress=True
            )

            # Create snapshot
            response = await snapshot_manager.create_manual_snapshot("test-snapshot", request)

            assert response.instance_id == "test-snapshot"
            assert response.snapshot_type == "manual"
            assert response.size_bytes == 1024

            # List snapshots
            snapshots = await snapshot_manager.list_instance_snapshots("test-snapshot")
            assert len(snapshots) == 1

            # Delete snapshot
            success = await snapshot_manager.delete_snapshot(response.snapshot_id)
            assert success

    async def test_snapshot_statistics(self, snapshot_manager):
        """Test snapshot statistics collection."""
        stats = await snapshot_manager.get_snapshot_statistics()

        assert "total_snapshots" in stats
        assert "total_size_bytes" in stats
        assert "snapshots_by_type" in stats
        assert "disk_total_bytes" in stats


class TestLifecycleManagement:
    """Test instance lifecycle management."""

    async def test_instance_creation(self, lifecycle_manager):
        """Test instance creation flow."""
        config = InstanceConfig(
            idle_timeout_minutes=30,
            auto_snapshot=True,
            tags={"env": "test"}
        )
        request = InstanceCreationRequest(config=config)

        response = await lifecycle_manager.create_instance(request)

        assert response.instance_id.startswith("inst_")
        assert response.instance_key.startswith("mkey_")
        assert response.status == InstanceStatus.ACTIVE
        assert response.config.idle_timeout_minutes == 30

    async def test_instance_revival(self, lifecycle_manager, temp_storage):
        """Test instance revival flow."""
        # Create dormant instance
        instance_data = InstanceData(
            instance_id="test-revival",
            instance_key="test-key",
            subdomain="test-sub",
            status=InstanceStatus.DORMANT,
            created_at=datetime.now() - timedelta(hours=1),
            dormant_since=datetime.now() - timedelta(minutes=30),
            container_name="test-container",
            snapshot_path="/fake/snapshot.tar.gz"
        )
        await temp_storage.create_instance(instance_data)

        # Mock snapshot restoration
        with patch.object(lifecycle_manager.snapshot_manager, 'restore_from_snapshot') as mock_restore:
            mock_restore.return_value = True

            # Test revival
            request = RevivalRequest(method=RevivalMethod.QUICK_START)
            response = await lifecycle_manager.revive_instance("test-revival", request)

            assert response.instance_id == "test-revival"
            assert response.status == InstanceStatus.REVIVING
            assert response.estimated_seconds <= 30

    async def test_system_statistics(self, lifecycle_manager, temp_storage):
        """Test system statistics collection."""
        # Create some test instances
        for i in range(3):
            instance_data = InstanceData(
                instance_id=f"stats-{i}",
                instance_key=f"key-{i}",
                subdomain=f"sub-{i}",
                status=InstanceStatus.ACTIVE if i % 2 == 0 else InstanceStatus.DORMANT,
                created_at=datetime.now()
            )
            await temp_storage.create_instance(instance_data)

        stats = await lifecycle_manager.get_system_statistics()

        assert "instance_counts" in stats
        assert "total_instances" in stats
        assert "system_load" in stats
        assert stats["total_instances"] == 3

    async def test_dormant_transition(self, lifecycle_manager, temp_storage):
        """Test transition to dormant state."""
        # Create active instance
        instance_data = InstanceData(
            instance_id="test-dormant",
            instance_key="test-key",
            subdomain="test-sub",
            status=InstanceStatus.ACTIVE,
            created_at=datetime.now(),
            container_name="test-container",
            auto_snapshot=True
        )
        await temp_storage.create_instance(instance_data)

        # Mock snapshot creation
        with patch.object(lifecycle_manager.snapshot_manager, 'create_auto_snapshot') as mock_snapshot:
            mock_snapshot.return_value = MagicMock()

            # Transition to dormant
            success = await lifecycle_manager.transition_to_dormant("test-dormant")
            assert success

            # Verify status changed
            instance = await temp_storage.get_instance("test-dormant")
            assert instance.status == InstanceStatus.DORMANT
            assert instance.dormant_since is not None


class TestEndToEndWorkflow:
    """Test complete end-to-end workflows."""

    async def test_complete_instance_lifecycle(self, lifecycle_manager, temp_storage):
        """Test complete instance lifecycle from creation to deletion."""
        # 1. Create instance
        config = InstanceConfig(idle_timeout_minutes=5, auto_snapshot=True)
        request = InstanceCreationRequest(config=config)

        creation_response = await lifecycle_manager.create_instance(request)
        instance_id = creation_response.instance_id

        # Verify instance exists and is active
        instance = await temp_storage.get_instance(instance_id)
        assert instance.status == InstanceStatus.ACTIVE

        # 2. Simulate idle transition
        await temp_storage.update_instance(instance_id, {
            "status": InstanceStatus.IDLE.value,
            "last_activity": datetime.now() - timedelta(minutes=10)
        })

        # 3. Transition to dormant with snapshot
        with patch.object(lifecycle_manager.snapshot_manager, 'create_auto_snapshot') as mock_snapshot:
            mock_snapshot.return_value = MagicMock()

            success = await lifecycle_manager.transition_to_dormant(instance_id)
            assert success

            instance = await temp_storage.get_instance(instance_id)
            assert instance.status == InstanceStatus.DORMANT

        # 4. Revive instance
        with patch.object(lifecycle_manager.snapshot_manager, 'restore_from_snapshot') as mock_restore:
            mock_restore.return_value = True

            revival_request = RevivalRequest(method=RevivalMethod.QUICK_START)
            revival_response = await lifecycle_manager.revive_instance(instance_id, revival_request)

            assert revival_response.instance_id == instance_id

        # 5. Delete instance
        success = await lifecycle_manager.delete_instance(instance_id)
        assert success

        # Verify instance is gone
        instance = await temp_storage.get_instance(instance_id)
        assert instance is None

    async def test_authentication_workflow(self, auth_manager, temp_storage, key_manager):
        """Test complete authentication workflow."""
        # 1. Create instance with key
        instance_key = key_manager.generate_instance_key("auth-test")
        instance_data = InstanceData(
            instance_id="auth-test",
            instance_key=instance_key,
            subdomain="test-sub",
            status=InstanceStatus.ACTIVE,
            created_at=datetime.now()
        )
        await temp_storage.create_instance(instance_data)

        # 2. Authenticate with key
        authenticated_instance = await auth_manager.authenticate_instance_key(instance_key)
        assert authenticated_instance.instance_id == "auth-test"

        # 3. Create session
        session = await auth_manager.create_session(
            "auth-test", instance_key, "192.168.1.100", "test-browser"
        )
        assert session.active

        # 4. Validate session workflow
        success = await auth_manager.update_session_activity(session.session_id)
        assert success

        # 5. Clean up
        await auth_manager.revoke_session(session.session_id)
        sessions = await auth_manager.get_active_sessions("auth-test")
        assert len(sessions) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])