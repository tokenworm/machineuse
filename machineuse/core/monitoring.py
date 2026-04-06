"""System monitoring and load tracking with DuckDB time series storage."""

import asyncio
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import duckdb
import pandas as pd
import psutil
from pydantic import BaseModel

# Configure logging
logger = logging.getLogger(__name__)


class SystemMetrics(BaseModel):
    """System metrics data model."""

    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    memory_available_gb: float
    disk_percent: float
    disk_free_gb: float
    load_avg_1m: float
    load_avg_5m: float
    load_avg_15m: float
    network_bytes_sent: int
    network_bytes_recv: int
    active_containers: int


class LoadThresholds(BaseModel):
    """Load thresholds for instance scaling decisions."""

    cpu_max: float = 80.0  # Max CPU % before scaling down
    memory_max: float = 85.0  # Max memory % before scaling down
    load_avg_max: float = 4.0  # Max load average before scaling down
    cpu_min: float = 30.0  # Min CPU % to allow new instances
    memory_min: float = 40.0  # Min memory % to allow new instances
    load_avg_min: float = 1.0  # Min load average to allow new instances


class SystemMonitor:
    """System monitoring with DuckDB time series storage."""

    def __init__(self, db_path: str = "/var/lib/container-manager/metrics.db"):
        """Initialize the system monitor."""
        self.db_path = Path(db_path)
        self.thresholds = LoadThresholds()
        self._last_network_stats = None
        # Only create directory and init database when needed
        self._db_initialized = False

    def _ensure_database(self):
        """Ensure database is initialized."""
        if not self._db_initialized:
            try:
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            except PermissionError:
                # Fallback to temp directory for testing
                import tempfile

                temp_dir = Path(tempfile.gettempdir()) / "machineuse"
                temp_dir.mkdir(exist_ok=True)
                self.db_path = temp_dir / "metrics.db"
            self._init_database()
            self._db_initialized = True

    def _init_database(self):
        """Initialize DuckDB database and create tables."""
        # Remove existing file if it exists but is invalid
        if self.db_path.exists():
            try:
                # Test if file is valid
                with duckdb.connect(str(self.db_path)) as test_conn:
                    test_conn.execute("SELECT 1")
            except duckdb.IOException:
                # File exists but is invalid, remove it
                self.db_path.unlink()

        with duckdb.connect(str(self.db_path)) as conn:
            # Create metrics table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS system_metrics (
                    timestamp TIMESTAMP PRIMARY KEY,
                    cpu_percent DOUBLE,
                    memory_percent DOUBLE,
                    memory_available_gb DOUBLE,
                    disk_percent DOUBLE,
                    disk_free_gb DOUBLE,
                    load_avg_1m DOUBLE,
                    load_avg_5m DOUBLE,
                    load_avg_15m DOUBLE,
                    network_bytes_sent BIGINT,
                    network_bytes_recv BIGINT,
                    active_containers INTEGER
                )
            """
            )

            # Create container events table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS container_events (
                    timestamp TIMESTAMP,
                    event_type VARCHAR,
                    container_id VARCHAR,
                    details JSON
                )
            """
            )

            # Create scaling decisions table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scaling_decisions (
                    timestamp TIMESTAMP,
                    decision VARCHAR,
                    reason VARCHAR,
                    metrics JSON,
                    containers_before INTEGER,
                    containers_after INTEGER
                )
            """
            )

            # Create indexes for better query performance
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_metrics_timestamp
                ON system_metrics(timestamp)
            """
            )

            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_events_timestamp
                ON container_events(timestamp)
            """
            )

    def collect_metrics(self, active_containers: int = 0) -> SystemMetrics:
        """Collect current system metrics."""
        # CPU metrics
        cpu_percent = psutil.cpu_percent(interval=1)

        # Memory metrics
        memory = psutil.virtual_memory()
        memory_percent = memory.percent
        memory_available_gb = memory.available / (1024**3)

        # Disk metrics
        disk = psutil.disk_usage("/")
        disk_percent = disk.percent
        disk_free_gb = disk.free / (1024**3)

        # Load average
        load_avg = psutil.getloadavg()

        # Network metrics
        network = psutil.net_io_counters()
        bytes_sent = network.bytes_sent
        bytes_recv = network.bytes_recv

        return SystemMetrics(
            timestamp=datetime.now(),
            cpu_percent=cpu_percent,
            memory_percent=memory_percent,
            memory_available_gb=memory_available_gb,
            disk_percent=disk_percent,
            disk_free_gb=disk_free_gb,
            load_avg_1m=load_avg[0],
            load_avg_5m=load_avg[1],
            load_avg_15m=load_avg[2],
            network_bytes_sent=bytes_sent,
            network_bytes_recv=bytes_recv,
            active_containers=active_containers,
        )

    def store_metrics(self, metrics: SystemMetrics):
        """Store metrics in DuckDB."""
        self._ensure_database()
        with duckdb.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO system_metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                [
                    metrics.timestamp,
                    metrics.cpu_percent,
                    metrics.memory_percent,
                    metrics.memory_available_gb,
                    metrics.disk_percent,
                    metrics.disk_free_gb,
                    metrics.load_avg_1m,
                    metrics.load_avg_5m,
                    metrics.load_avg_15m,
                    metrics.network_bytes_sent,
                    metrics.network_bytes_recv,
                    metrics.active_containers,
                ],
            )

    def get_recent_metrics(self, minutes: int = 30) -> pd.DataFrame:
        """Get recent metrics as a pandas DataFrame."""
        self._ensure_database()
        with duckdb.connect(str(self.db_path)) as conn:
            query = """
                SELECT * FROM system_metrics
                WHERE timestamp >= ?
                ORDER BY timestamp DESC
            """
            cutoff_time = datetime.now() - timedelta(minutes=minutes)
            return conn.execute(query, [cutoff_time]).df()

    def get_average_metrics(self, minutes: int = 10) -> Optional[Dict]:
        """Get average metrics over the specified time period."""
        self._ensure_database()
        with duckdb.connect(str(self.db_path)) as conn:
            query = """
                SELECT
                    AVG(cpu_percent) as avg_cpu,
                    AVG(memory_percent) as avg_memory,
                    AVG(load_avg_1m) as avg_load_1m,
                    AVG(load_avg_5m) as avg_load_5m,
                    MAX(active_containers) as max_containers,
                    COUNT(*) as sample_count
                FROM system_metrics
                WHERE timestamp >= ?
            """
            cutoff_time = datetime.now() - timedelta(minutes=minutes)
            result = conn.execute(query, [cutoff_time]).fetchone()

            if result and result[5] > 0:  # sample_count > 0
                return {
                    "avg_cpu": result[0],
                    "avg_memory": result[1],
                    "avg_load_1m": result[2],
                    "avg_load_5m": result[3],
                    "max_containers": result[4],
                    "sample_count": result[5],
                }
            return None

    def can_create_instance(self) -> Tuple[bool, str]:
        """Determine if system can handle a new container instance."""
        current_metrics = self.collect_metrics()
        avg_metrics = self.get_average_metrics(minutes=5)

        # Check current metrics
        if current_metrics.cpu_percent > self.thresholds.cpu_max:
            return False, f"CPU usage too high: {current_metrics.cpu_percent:.1f}%"

        if current_metrics.memory_percent > self.thresholds.memory_max:
            return False, f"Memory usage too high: {current_metrics.memory_percent:.1f}%"

        if current_metrics.load_avg_5m > self.thresholds.load_avg_max:
            return False, f"Load average too high: {current_metrics.load_avg_5m:.2f}"

        # Check available resources for new instance
        if current_metrics.memory_available_gb < 1.0:  # Need at least 1GB free
            return (
                False,
                f"Insufficient memory: {current_metrics.memory_available_gb:.1f}GB available",
            )

        if current_metrics.disk_free_gb < 2.0:  # Need at least 2GB free
            return False, f"Insufficient disk space: {current_metrics.disk_free_gb:.1f}GB available"

        # Check average metrics if available
        if avg_metrics:
            if avg_metrics["avg_cpu"] > self.thresholds.cpu_max:
                return False, f"Average CPU too high: {avg_metrics['avg_cpu']:.1f}%"

            if avg_metrics["avg_memory"] > self.thresholds.memory_max:
                return False, f"Average memory too high: {avg_metrics['avg_memory']:.1f}%"

        return True, "System resources available"

    def should_scale_down(self, current_containers: int) -> Tuple[bool, str]:
        """Determine if we should scale down instances."""
        if current_containers <= 1:
            return False, "Minimum container count reached"

        avg_metrics = self.get_average_metrics(minutes=15)
        if not avg_metrics:
            return False, "Insufficient metrics data"

        # Scale down if resources are underutilized
        if (
            avg_metrics["avg_cpu"] < self.thresholds.cpu_min
            and avg_metrics["avg_memory"] < self.thresholds.memory_min
            and avg_metrics["avg_load_1m"] < self.thresholds.load_avg_min
        ):
            return True, "System resources underutilized"

        return False, "System resources within normal range"

    def log_container_event(self, event_type: str, container_id: str, details: Dict):
        """Log a container lifecycle event."""
        self._ensure_database()
        with duckdb.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO container_events VALUES (?, ?, ?, ?)
            """,
                [datetime.now(), event_type, container_id, details],
            )

    def log_scaling_decision(
        self,
        decision: str,
        reason: str,
        metrics: Dict,
        containers_before: int,
        containers_after: int,
    ):
        """Log a scaling decision."""
        self._ensure_database()
        with duckdb.connect(str(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO scaling_decisions VALUES (?, ?, ?, ?, ?, ?)
            """,
                [datetime.now(), decision, reason, metrics, containers_before, containers_after],
            )

    def get_scaling_history(self, hours: int = 24) -> pd.DataFrame:
        """Get scaling decision history."""
        self._ensure_database()
        with duckdb.connect(str(self.db_path)) as conn:
            query = """
                SELECT * FROM scaling_decisions
                WHERE timestamp >= ?
                ORDER BY timestamp DESC
            """
            cutoff_time = datetime.now() - timedelta(hours=hours)
            return conn.execute(query, [cutoff_time]).df()

    def cleanup_old_data(self, days: int = 7):
        """Clean up old metrics data to prevent database bloat."""
        self._ensure_database()
        cutoff_time = datetime.now() - timedelta(days=days)

        with duckdb.connect(str(self.db_path)) as conn:
            # Clean up old metrics
            conn.execute(
                """
                DELETE FROM system_metrics WHERE timestamp < ?
            """,
                [cutoff_time],
            )

            # Clean up old events (keep longer history)
            event_cutoff = datetime.now() - timedelta(days=days * 2)
            conn.execute(
                """
                DELETE FROM container_events WHERE timestamp < ?
            """,
                [event_cutoff],
            )

            # Clean up old scaling decisions (keep longer history)
            conn.execute(
                """
                DELETE FROM scaling_decisions WHERE timestamp < ?
            """,
                [event_cutoff],
            )

    def get_metrics_summary(self) -> Dict:
        """Get a summary of current system state and metrics."""
        current = self.collect_metrics()
        recent_avg = self.get_average_metrics(minutes=10)

        return {
            "current_metrics": current.model_dump(),
            "recent_average": recent_avg,
            "thresholds": self.thresholds.model_dump(),
            "can_create_instance": self.can_create_instance(),
            "database_path": str(self.db_path),
            "database_size_mb": (
                self.db_path.stat().st_size / (1024**2) if self.db_path.exists() else 0
            ),
        }


class LoadAwareInstanceManager:
    """Instance manager with load-aware scaling capabilities."""

    def __init__(self, monitor: SystemMonitor):
        """Initialize with a system monitor."""
        self.monitor = monitor
        self.scaling_cooldown = timedelta(minutes=5)  # Minimum time between scaling decisions
        self._last_scaling_action = None

    async def evaluate_scaling(self, current_instances: int) -> Tuple[str, str, Dict]:
        """Evaluate if scaling action is needed."""
        # Check cooldown period
        if (
            self._last_scaling_action
            and datetime.now() - self._last_scaling_action < self.scaling_cooldown
        ):
            return "no_action", "Scaling cooldown active", {}

        # Collect current metrics
        metrics = self.monitor.collect_metrics(current_instances)
        self.monitor.store_metrics(metrics)

        # Check if we can create new instances
        can_create, create_reason = self.monitor.can_create_instance()
        should_scale_down, scale_down_reason = self.monitor.should_scale_down(current_instances)

        decision_data = {
            "current_metrics": metrics.model_dump(),
            "can_create": can_create,
            "create_reason": create_reason,
            "should_scale_down": should_scale_down,
            "scale_down_reason": scale_down_reason,
        }

        if should_scale_down:
            self._last_scaling_action = datetime.now()
            return "scale_down", scale_down_reason, decision_data
        elif can_create and current_instances == 0:
            # Always allow creating the first instance
            self._last_scaling_action = datetime.now()
            return "scale_up", "No active instances", decision_data
        elif not can_create and current_instances > 0:
            return "at_capacity", create_reason, decision_data
        else:
            return "optimal", "System resources within optimal range", decision_data

    def log_instance_created(self, instance_id: str, details: Dict):
        """Log instance creation event."""
        self.monitor.log_container_event("created", instance_id, details)

    def log_instance_deleted(self, instance_id: str, details: Dict):
        """Log instance deletion event."""
        self.monitor.log_container_event("deleted", instance_id, details)

    def log_scaling_decision(
        self, decision: str, reason: str, metrics: Dict, before: int, after: int
    ):
        """Log scaling decision."""
        self.monitor.log_scaling_decision(decision, reason, metrics, before, after)
