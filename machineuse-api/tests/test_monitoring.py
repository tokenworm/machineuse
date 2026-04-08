"""Test suite for monitoring and load awareness functionality."""

import pytest
import tempfile
import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock
import pandas as pd

from machineuse.core.monitoring import (
    SystemMonitor, LoadAwareInstanceManager, SystemMetrics, LoadThresholds
)


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db_path = f.name
    yield db_path
    # Cleanup
    Path(db_path).unlink(missing_ok=True)


@pytest.fixture
def system_monitor(temp_db):
    """Create a SystemMonitor with temporary database."""
    return SystemMonitor(db_path=temp_db)


@pytest.fixture
def load_aware_manager(system_monitor):
    """Create a LoadAwareInstanceManager."""
    return LoadAwareInstanceManager(system_monitor)


@pytest.fixture
def sample_metrics():
    """Create sample system metrics."""
    return SystemMetrics(
        timestamp=datetime.now(),
        cpu_percent=45.5,
        memory_percent=60.2,
        memory_available_gb=8.5,
        disk_percent=35.0,
        disk_free_gb=120.0,
        load_avg_1m=1.2,
        load_avg_5m=1.5,
        load_avg_15m=1.8,
        network_bytes_sent=1000000,
        network_bytes_recv=2000000,
        active_containers=2
    )


class TestSystemMetrics:
    """Test SystemMetrics model."""

    def test_system_metrics_creation(self, sample_metrics):
        """Test creating SystemMetrics instance."""
        assert sample_metrics.cpu_percent == 45.5
        assert sample_metrics.memory_percent == 60.2
        assert sample_metrics.active_containers == 2

    def test_system_metrics_validation(self):
        """Test SystemMetrics validation."""
        # Test with valid data
        metrics = SystemMetrics(
            timestamp=datetime.now(),
            cpu_percent=50.0,
            memory_percent=70.0,
            memory_available_gb=4.0,
            disk_percent=40.0,
            disk_free_gb=80.0,
            load_avg_1m=1.0,
            load_avg_5m=1.2,
            load_avg_15m=1.5,
            network_bytes_sent=500000,
            network_bytes_recv=1000000,
            active_containers=1
        )
        assert metrics.cpu_percent == 50.0


class TestLoadThresholds:
    """Test LoadThresholds model."""

    def test_default_thresholds(self):
        """Test default threshold values."""
        thresholds = LoadThresholds()
        assert thresholds.cpu_max == 80.0
        assert thresholds.memory_max == 85.0
        assert thresholds.load_avg_max == 4.0
        assert thresholds.cpu_min == 30.0
        assert thresholds.memory_min == 40.0
        assert thresholds.load_avg_min == 1.0

    def test_custom_thresholds(self):
        """Test custom threshold values."""
        thresholds = LoadThresholds(
            cpu_max=90.0,
            memory_max=95.0,
            load_avg_max=6.0
        )
        assert thresholds.cpu_max == 90.0
        assert thresholds.memory_max == 95.0
        assert thresholds.load_avg_max == 6.0


class TestSystemMonitor:
    """Test SystemMonitor functionality."""

    def test_init_database(self, system_monitor):
        """Test database initialization."""
        # Ensure database is initialized
        system_monitor._ensure_database()

        # Database should be created and tables should exist
        assert system_monitor.db_path.exists()

        # Test that we can connect and query
        import duckdb
        with duckdb.connect(str(system_monitor.db_path)) as conn:
            tables = conn.execute("SHOW TABLES").fetchall()
            table_names = [table[0] for table in tables]
            assert 'system_metrics' in table_names
            assert 'container_events' in table_names
            assert 'scaling_decisions' in table_names

    @patch('psutil.cpu_percent')
    @patch('psutil.virtual_memory')
    @patch('psutil.disk_usage')
    @patch('psutil.getloadavg')
    @patch('psutil.net_io_counters')
    def test_collect_metrics(self, mock_net, mock_load, mock_disk, mock_memory, mock_cpu, system_monitor):
        """Test metrics collection."""
        # Mock psutil functions
        mock_cpu.return_value = 45.5
        mock_memory.return_value = MagicMock(percent=60.2, available=8500000000)  # 8.5GB
        mock_disk.return_value = MagicMock(percent=35.0, free=120000000000)  # 120GB
        mock_load.return_value = (1.2, 1.5, 1.8)
        mock_net.return_value = MagicMock(bytes_sent=1000000, bytes_recv=2000000)

        metrics = system_monitor.collect_metrics(active_containers=2)

        assert metrics.cpu_percent == 45.5
        assert metrics.memory_percent == 60.2
        assert abs(metrics.memory_available_gb - 7.9) < 0.1  # Allow for rounding
        assert metrics.disk_percent == 35.0
        assert abs(metrics.disk_free_gb - 111.8) < 0.1  # Allow for rounding
        assert metrics.load_avg_1m == 1.2
        assert metrics.load_avg_5m == 1.5
        assert metrics.load_avg_15m == 1.8
        assert metrics.network_bytes_sent == 1000000
        assert metrics.network_bytes_recv == 2000000
        assert metrics.active_containers == 2

    def test_store_and_retrieve_metrics(self, system_monitor, sample_metrics):
        """Test storing and retrieving metrics."""
        # Store metrics
        system_monitor.store_metrics(sample_metrics)

        # Retrieve recent metrics
        df = system_monitor.get_recent_metrics(minutes=60)
        assert len(df) == 1
        assert df.iloc[0]['cpu_percent'] == 45.5
        assert df.iloc[0]['memory_percent'] == 60.2
        assert df.iloc[0]['active_containers'] == 2

    def test_average_metrics(self, system_monitor):
        """Test average metrics calculation."""
        # Store multiple metrics
        base_time = datetime.now()
        for i in range(5):
            metrics = SystemMetrics(
                timestamp=base_time - timedelta(minutes=i),
                cpu_percent=40.0 + i * 2,  # 40, 42, 44, 46, 48
                memory_percent=50.0 + i * 3,  # 50, 53, 56, 59, 62
                memory_available_gb=8.0,
                disk_percent=30.0,
                disk_free_gb=100.0,
                load_avg_1m=1.0 + i * 0.1,  # 1.0, 1.1, 1.2, 1.3, 1.4
                load_avg_5m=1.2,
                load_avg_15m=1.5,
                network_bytes_sent=1000000,
                network_bytes_recv=2000000,
                active_containers=i + 1  # 1, 2, 3, 4, 5
            )
            system_monitor.store_metrics(metrics)

        avg_metrics = system_monitor.get_average_metrics(minutes=10)
        assert avg_metrics is not None
        assert abs(avg_metrics['avg_cpu'] - 44.0) < 0.1  # Average of 40,42,44,46,48
        assert abs(avg_metrics['avg_memory'] - 56.0) < 0.1  # Average of 50,53,56,59,62
        assert avg_metrics['max_containers'] == 5
        assert avg_metrics['sample_count'] == 5

    @patch('psutil.cpu_percent')
    @patch('psutil.virtual_memory')
    @patch('psutil.disk_usage')
    @patch('psutil.getloadavg')
    @patch('psutil.net_io_counters')
    def test_can_create_instance_success(self, mock_net, mock_load, mock_disk, mock_memory, mock_cpu, system_monitor):
        """Test successful instance creation check."""
        # Mock good system conditions
        mock_cpu.return_value = 30.0  # Low CPU
        mock_memory.return_value = MagicMock(percent=40.0, available=4000000000)  # 4GB available
        mock_disk.return_value = MagicMock(percent=30.0, free=10000000000)  # 10GB free
        mock_load.return_value = (0.5, 0.7, 1.0)  # Low load
        mock_net.return_value = MagicMock(bytes_sent=1000000, bytes_recv=2000000)

        can_create, reason = system_monitor.can_create_instance()
        assert can_create is True
        assert "available" in reason.lower()

    @patch('psutil.cpu_percent')
    @patch('psutil.virtual_memory')
    @patch('psutil.disk_usage')
    @patch('psutil.getloadavg')
    @patch('psutil.net_io_counters')
    def test_can_create_instance_high_cpu(self, mock_net, mock_load, mock_disk, mock_memory, mock_cpu, system_monitor):
        """Test instance creation blocked by high CPU."""
        # Mock high CPU condition
        mock_cpu.return_value = 90.0  # High CPU
        mock_memory.return_value = MagicMock(percent=40.0, available=4000000000)
        mock_disk.return_value = MagicMock(percent=30.0, free=10000000000)
        mock_load.return_value = (0.5, 0.7, 1.0)
        mock_net.return_value = MagicMock(bytes_sent=1000000, bytes_recv=2000000)

        can_create, reason = system_monitor.can_create_instance()
        assert can_create is False
        assert "CPU usage too high" in reason

    @patch('psutil.cpu_percent')
    @patch('psutil.virtual_memory')
    @patch('psutil.disk_usage')
    @patch('psutil.getloadavg')
    @patch('psutil.net_io_counters')
    def test_can_create_instance_low_memory(self, mock_net, mock_load, mock_disk, mock_memory, mock_cpu, system_monitor):
        """Test instance creation blocked by low memory."""
        # Mock low memory condition
        mock_cpu.return_value = 30.0
        mock_memory.return_value = MagicMock(percent=40.0, available=500000000)  # 0.5GB available
        mock_disk.return_value = MagicMock(percent=30.0, free=10000000000)
        mock_load.return_value = (0.5, 0.7, 1.0)
        mock_net.return_value = MagicMock(bytes_sent=1000000, bytes_recv=2000000)

        can_create, reason = system_monitor.can_create_instance()
        assert can_create is False
        assert "Insufficient memory" in reason

    def test_should_scale_down(self, system_monitor):
        """Test scale down decision logic."""
        # Store metrics showing low resource usage
        base_time = datetime.now()
        for i in range(10):
            metrics = SystemMetrics(
                timestamp=base_time - timedelta(minutes=i),
                cpu_percent=20.0,  # Low CPU
                memory_percent=25.0,  # Low memory
                memory_available_gb=10.0,
                disk_percent=30.0,
                disk_free_gb=100.0,
                load_avg_1m=0.5,  # Low load
                load_avg_5m=0.6,
                load_avg_15m=0.7,
                network_bytes_sent=1000000,
                network_bytes_recv=2000000,
                active_containers=3
            )
            system_monitor.store_metrics(metrics)

        should_scale, reason = system_monitor.should_scale_down(current_containers=3)
        assert should_scale is True
        assert "underutilized" in reason.lower()

    def test_should_not_scale_down_minimum(self, system_monitor):
        """Test that we don't scale down below minimum."""
        should_scale, reason = system_monitor.should_scale_down(current_containers=1)
        assert should_scale is False
        assert "minimum" in reason.lower()

    def test_log_container_event(self, system_monitor):
        """Test logging container events."""
        event_details = {"port": 9222, "subdomain": "test123"}
        system_monitor.log_container_event("created", "container-123", event_details)

        # Verify event was stored
        import duckdb
        with duckdb.connect(str(system_monitor.db_path)) as conn:
            events = conn.execute("SELECT * FROM container_events").fetchall()
            assert len(events) == 1
            assert events[0][1] == "created"  # event_type
            assert events[0][2] == "container-123"  # container_id

    def test_cleanup_old_data(self, system_monitor):
        """Test cleanup of old metrics data."""
        # Store old metrics
        old_time = datetime.now() - timedelta(days=10)
        old_metrics = SystemMetrics(
            timestamp=old_time,
            cpu_percent=50.0,
            memory_percent=60.0,
            memory_available_gb=8.0,
            disk_percent=30.0,
            disk_free_gb=100.0,
            load_avg_1m=1.0,
            load_avg_5m=1.2,
            load_avg_15m=1.5,
            network_bytes_sent=1000000,
            network_bytes_recv=2000000,
            active_containers=1
        )
        system_monitor.store_metrics(old_metrics)

        # Store recent metrics
        recent_metrics = SystemMetrics(
            timestamp=datetime.now(),
            cpu_percent=40.0,
            memory_percent=50.0,
            memory_available_gb=8.0,
            disk_percent=30.0,
            disk_free_gb=100.0,
            load_avg_1m=1.0,
            load_avg_5m=1.2,
            load_avg_15m=1.5,
            network_bytes_sent=1000000,
            network_bytes_recv=2000000,
            active_containers=1
        )
        system_monitor.store_metrics(recent_metrics)

        # Cleanup old data (7 days)
        system_monitor.cleanup_old_data(days=7)

        # Check that old data was removed but recent data remains
        df = system_monitor.get_recent_metrics(minutes=60)
        assert len(df) == 1  # Only recent metrics should remain


class TestLoadAwareInstanceManager:
    """Test LoadAwareInstanceManager functionality."""

    @pytest.mark.asyncio
    async def test_evaluate_scaling_no_action(self, load_aware_manager):
        """Test scaling evaluation with no action needed."""
        # Mock normal conditions
        with patch.object(load_aware_manager.monitor, 'collect_metrics') as mock_collect, \
             patch.object(load_aware_manager.monitor, 'store_metrics') as mock_store, \
             patch.object(load_aware_manager.monitor, 'can_create_instance') as mock_can_create, \
             patch.object(load_aware_manager.monitor, 'should_scale_down') as mock_should_scale:

            mock_collect.return_value = SystemMetrics(
                timestamp=datetime.now(),
                cpu_percent=50.0,
                memory_percent=60.0,
                memory_available_gb=8.0,
                disk_percent=30.0,
                disk_free_gb=100.0,
                load_avg_1m=1.0,
                load_avg_5m=1.2,
                load_avg_15m=1.5,
                network_bytes_sent=1000000,
                network_bytes_recv=2000000,
                active_containers=2
            )
            mock_can_create.return_value = (True, "Resources available")
            mock_should_scale.return_value = (False, "Resources within range")

            decision, reason, data = await load_aware_manager.evaluate_scaling(current_instances=2)

            assert decision == "optimal"
            assert "optimal" in reason.lower()
            assert data['can_create'] is True
            assert data['should_scale_down'] is False

    @pytest.mark.asyncio
    async def test_evaluate_scaling_scale_down(self, load_aware_manager):
        """Test scaling evaluation recommending scale down."""
        with patch.object(load_aware_manager.monitor, 'collect_metrics') as mock_collect, \
             patch.object(load_aware_manager.monitor, 'store_metrics') as mock_store, \
             patch.object(load_aware_manager.monitor, 'can_create_instance') as mock_can_create, \
             patch.object(load_aware_manager.monitor, 'should_scale_down') as mock_should_scale:

            mock_collect.return_value = SystemMetrics(
                timestamp=datetime.now(),
                cpu_percent=20.0,  # Low usage
                memory_percent=30.0,
                memory_available_gb=12.0,
                disk_percent=25.0,
                disk_free_gb=150.0,
                load_avg_1m=0.3,
                load_avg_5m=0.4,
                load_avg_15m=0.5,
                network_bytes_sent=1000000,
                network_bytes_recv=2000000,
                active_containers=3
            )
            mock_can_create.return_value = (True, "Resources available")
            mock_should_scale.return_value = (True, "Resources underutilized")

            decision, reason, data = await load_aware_manager.evaluate_scaling(current_instances=3)

            assert decision == "scale_down"
            assert "underutilized" in reason.lower()

    @pytest.mark.asyncio
    async def test_evaluate_scaling_at_capacity(self, load_aware_manager):
        """Test scaling evaluation at capacity."""
        with patch.object(load_aware_manager.monitor, 'collect_metrics') as mock_collect, \
             patch.object(load_aware_manager.monitor, 'store_metrics') as mock_store, \
             patch.object(load_aware_manager.monitor, 'can_create_instance') as mock_can_create, \
             patch.object(load_aware_manager.monitor, 'should_scale_down') as mock_should_scale:

            mock_collect.return_value = SystemMetrics(
                timestamp=datetime.now(),
                cpu_percent=90.0,  # High usage
                memory_percent=90.0,
                memory_available_gb=1.0,
                disk_percent=80.0,
                disk_free_gb=5.0,
                load_avg_1m=4.5,
                load_avg_5m=4.2,
                load_avg_15m=4.0,
                network_bytes_sent=1000000,
                network_bytes_recv=2000000,
                active_containers=5
            )
            mock_can_create.return_value = (False, "CPU usage too high: 90.0%")
            mock_should_scale.return_value = (False, "Resources within range")

            decision, reason, data = await load_aware_manager.evaluate_scaling(current_instances=5)

            assert decision == "at_capacity"
            assert "CPU usage too high" in reason

    @pytest.mark.asyncio
    async def test_evaluate_scaling_cooldown(self, load_aware_manager):
        """Test scaling cooldown prevention."""
        # Set recent scaling action
        load_aware_manager._last_scaling_action = datetime.now() - timedelta(minutes=2)

        decision, reason, data = await load_aware_manager.evaluate_scaling(current_instances=2)

        assert decision == "no_action"
        assert "cooldown" in reason.lower()

    def test_log_instance_events(self, load_aware_manager):
        """Test logging instance lifecycle events."""
        # Test creation event
        create_details = {"port": 9222, "subdomain": "test123"}
        load_aware_manager.log_instance_created("instance-123", create_details)

        # Test deletion event
        delete_details = {"reason": "user_requested"}
        load_aware_manager.log_instance_deleted("instance-123", delete_details)

        # Verify events were logged
        import duckdb
        with duckdb.connect(str(load_aware_manager.monitor.db_path)) as conn:
            events = conn.execute("SELECT * FROM container_events ORDER BY timestamp").fetchall()
            assert len(events) == 2
            assert events[0][1] == "created"
            assert events[1][1] == "deleted"


class TestIntegrationScenarios:
    """Integration tests for complete monitoring workflows."""

    @pytest.mark.integration
    def test_full_monitoring_cycle(self, system_monitor):
        """Test a complete monitoring cycle."""
        # Simulate a full monitoring cycle
        with patch('psutil.cpu_percent') as mock_cpu, \
             patch('psutil.virtual_memory') as mock_memory, \
             patch('psutil.disk_usage') as mock_disk, \
             patch('psutil.getloadavg') as mock_load, \
             patch('psutil.net_io_counters') as mock_net:

            # Mock system conditions
            mock_cpu.return_value = 55.0
            mock_memory.return_value = MagicMock(percent=65.0, available=6000000000)
            mock_disk.return_value = MagicMock(percent=40.0, free=80000000000)
            mock_load.return_value = (1.5, 1.8, 2.0)
            mock_net.return_value = MagicMock(bytes_sent=5000000, bytes_recv=10000000)

            # Collect and store metrics
            metrics = system_monitor.collect_metrics(active_containers=3)
            system_monitor.store_metrics(metrics)

            # Check decision making
            can_create, create_reason = system_monitor.can_create_instance()
            should_scale, scale_reason = system_monitor.should_scale_down(3)

            # Verify results
            assert metrics.cpu_percent == 55.0
            assert metrics.active_containers == 3
            assert isinstance(can_create, bool)
            assert isinstance(create_reason, str)
            assert isinstance(should_scale, bool)
            assert isinstance(scale_reason, str)

            # Verify data persistence
            df = system_monitor.get_recent_metrics(minutes=5)
            assert len(df) >= 1

    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_load_aware_manager_workflow(self, load_aware_manager):
        """Test complete load-aware manager workflow."""
        # Test instance creation workflow
        load_aware_manager.log_instance_created("test-instance-1", {
            "subdomain": "abc123",
            "ports": {"debug": 9222, "stream": 5000, "http": 8080}
        })

        # Test scaling evaluation
        with patch.object(load_aware_manager.monitor, 'collect_metrics') as mock_collect, \
             patch.object(load_aware_manager.monitor, 'store_metrics'), \
             patch.object(load_aware_manager.monitor, 'can_create_instance') as mock_can_create, \
             patch.object(load_aware_manager.monitor, 'should_scale_down') as mock_should_scale:

            mock_collect.return_value = SystemMetrics(
                timestamp=datetime.now(),
                cpu_percent=45.0,
                memory_percent=55.0,
                memory_available_gb=7.0,
                disk_percent=35.0,
                disk_free_gb=90.0,
                load_avg_1m=1.2,
                load_avg_5m=1.4,
                load_avg_15m=1.6,
                network_bytes_sent=2000000,
                network_bytes_recv=4000000,
                active_containers=2
            )
            mock_can_create.return_value = (True, "Resources available")
            mock_should_scale.return_value = (False, "Resources within range")

            decision, reason, data = await load_aware_manager.evaluate_scaling(current_instances=2)

            assert decision in ["optimal", "scale_up", "scale_down", "at_capacity", "no_action"]
            assert isinstance(reason, str)
            assert isinstance(data, dict)

        # Test instance deletion workflow
        load_aware_manager.log_instance_deleted("test-instance-1", {
            "reason": "scaling_down"
        })

        # Verify all events were logged
        import duckdb
        with duckdb.connect(str(load_aware_manager.monitor.db_path)) as conn:
            events = conn.execute("SELECT * FROM container_events").fetchall()
            assert len(events) >= 2


class TestPerformance:
    """Test monitoring system performance."""

    @pytest.mark.slow
    def test_large_dataset_performance(self, system_monitor):
        """Test performance with large datasets."""
        import time

        # Store many metrics
        start_time = time.time()
        base_time = datetime.now()

        for i in range(1000):
            metrics = SystemMetrics(
                timestamp=base_time - timedelta(seconds=i * 30),
                cpu_percent=40.0 + (i % 20),
                memory_percent=50.0 + (i % 30),
                memory_available_gb=8.0,
                disk_percent=30.0,
                disk_free_gb=100.0,
                load_avg_1m=1.0 + (i % 10) * 0.1,
                load_avg_5m=1.2,
                load_avg_15m=1.5,
                network_bytes_sent=1000000 + i * 1000,
                network_bytes_recv=2000000 + i * 2000,
                active_containers=(i % 5) + 1
            )
            system_monitor.store_metrics(metrics)

        store_time = time.time() - start_time

        # Test query performance
        start_time = time.time()
        df = system_monitor.get_recent_metrics(minutes=60)
        query_time = time.time() - start_time

        # Performance assertions (adjust based on system capabilities)
        assert store_time < 30.0  # Should store 1000 records in under 30 seconds
        assert query_time < 5.0   # Should query in under 5 seconds
        assert len(df) > 0       # Should return some results