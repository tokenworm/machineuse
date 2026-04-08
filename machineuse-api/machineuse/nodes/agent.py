"""Worker node agent for executing containers and reporting metrics."""

import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import psutil

from ..core.containers import ContainerManager
from ..core.messaging import (
    HealthCheckProtocol,
    InstanceLifecycleProtocol,
    MessagingClient,
    MessagingServer,
    MetricsProtocol,
    NodeManagementProtocol,
)
from ..core.metrics import MetricsCollector
from ..core.storage import StorageFactory

logger = logging.getLogger(__name__)


class WorkerNodeAgent:
    """Worker node agent for distributed container execution."""

    def __init__(
        self,
        node_id: str,
        control_plane_address: str,
        data_dir: str = "/var/lib/machineuse",
        bind_address: str = "tcp://*:5555",
        heartbeat_interval: int = 30,
    ):
        self.node_id = node_id
        self.control_plane_address = control_plane_address
        self.data_dir = data_dir
        self.bind_address = bind_address
        self.heartbeat_interval = heartbeat_interval

        # Components
        self.messaging_client: Optional[MessagingClient] = None
        self.messaging_server: Optional[MessagingServer] = None
        self.storage_provider = None
        self.analytics_provider = None
        self.container_manager: Optional[ContainerManager] = None
        self.metrics_collector: Optional[MetricsCollector] = None

        # Protocols
        self.instance_protocol: Optional[InstanceLifecycleProtocol] = None
        self.node_protocol: Optional[NodeManagementProtocol] = None
        self.metrics_protocol: Optional[MetricsProtocol] = None
        self.health_protocol: Optional[HealthCheckProtocol] = None

        # State
        self._running = False
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._metrics_task: Optional[asyncio.Task] = None
        self._last_heartbeat: Optional[datetime] = None

    async def initialize(self) -> None:
        """Initialize the worker node agent."""
        logger.info(f"Initializing worker node agent: {self.node_id}")

        # Create data directory
        os.makedirs(self.data_dir, exist_ok=True)

        # Initialize storage
        storage_config = StorageFactory.create_worker_storage(self.node_id, self.data_dir)
        self.storage_provider = storage_config["operational"]
        self.analytics_provider = storage_config["analytics"]

        await self.storage_provider.initialize()
        await self.analytics_provider.initialize()

        # Initialize messaging
        self.messaging_client = MessagingClient(self.node_id)
        self.messaging_server = MessagingServer(self.node_id)

        # Connect to control plane
        await self.messaging_client.connect_request_socket(self.control_plane_address)
        await self.messaging_client.connect_publisher_socket(f"tcp://*:{self._get_free_port()}")

        # Start local server
        await self.messaging_server.start_reply_server(self.bind_address)

        # Initialize protocols
        self.instance_protocol = InstanceLifecycleProtocol(
            self.messaging_client, self.messaging_server
        )
        self.node_protocol = NodeManagementProtocol(self.messaging_client, self.messaging_server)
        self.metrics_protocol = MetricsProtocol(self.messaging_client, self.messaging_server)
        self.health_protocol = HealthCheckProtocol(self.messaging_client, self.messaging_server)

        # Initialize container manager
        self.container_manager = ContainerManager(
            storage_provider=self.storage_provider, node_id=self.node_id
        )
        await self.container_manager.initialize()

        # Initialize metrics collector
        self.metrics_collector = MetricsCollector(
            node_id=self.node_id, analytics_provider=self.analytics_provider
        )

        logger.info(f"Worker node agent initialized: {self.node_id}")

    async def start(self) -> None:
        """Start the worker node agent."""
        if self._running:
            return

        self._running = True
        await self.messaging_server.start()

        # Register with control plane
        await self._register_with_control_plane()

        # Start background tasks
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        self._metrics_task = asyncio.create_task(self._metrics_loop())

        logger.info(f"Worker node agent started: {self.node_id}")

    async def stop(self) -> None:
        """Stop the worker node agent."""
        if not self._running:
            return

        self._running = False

        # Cancel background tasks
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass

        if self._metrics_task:
            self._metrics_task.cancel()
            try:
                await self._metrics_task
            except asyncio.CancelledError:
                pass

        # Stop components
        if self.messaging_server:
            await self.messaging_server.stop()

        if self.messaging_client:
            await self.messaging_client.close()

        if self.container_manager:
            await self.container_manager.cleanup()

        if self.storage_provider:
            await self.storage_provider.close()

        if self.analytics_provider:
            await self.analytics_provider.close()

        logger.info(f"Worker node agent stopped: {self.node_id}")

    async def _register_with_control_plane(self) -> None:
        """Register this node with the control plane."""
        try:
            node_data = {
                "node_id": self.node_id,
                "address": self.bind_address,
                "capabilities": await self._get_node_capabilities(),
                "status": "healthy",
            }

            response = await self.node_protocol.register_node(node_data)
            logger.info(f"Registered with control plane: {response}")

        except Exception as e:
            logger.error(f"Failed to register with control plane: {e}")
            raise

    async def _get_node_capabilities(self) -> Dict[str, Any]:
        """Get node capabilities and resources."""
        memory = psutil.virtual_memory()
        cpu_count = psutil.cpu_count()
        disk = psutil.disk_usage(self.data_dir)

        return {
            "cpu_cores": cpu_count,
            "memory_total_gb": round(memory.total / (1024**3), 2),
            "disk_total_gb": round(disk.total / (1024**3), 2),
            "supported_images": ["ubuntu", "debian", "alpine"],
            "container_runtime": "systemd-nspawn",
            "features": ["snapshots", "networking", "file_sharing"],
        }

    async def _heartbeat_loop(self) -> None:
        """Send periodic heartbeats to control plane."""
        while self._running:
            try:
                await self._send_heartbeat()
                await asyncio.sleep(self.heartbeat_interval)
            except Exception as e:
                logger.error(f"Heartbeat failed: {e}")
                await asyncio.sleep(5)  # Retry after short delay

    async def _send_heartbeat(self) -> None:
        """Send heartbeat with current node status."""
        try:
            status_data = await self._get_node_status()
            await self.node_protocol.send_heartbeat(status_data)
            self._last_heartbeat = datetime.now()
            logger.debug("Heartbeat sent successfully")

        except Exception as e:
            logger.error(f"Failed to send heartbeat: {e}")
            raise

    async def _get_node_status(self) -> Dict[str, Any]:
        """Get current node status and metrics."""
        memory = psutil.virtual_memory()
        cpu_percent = psutil.cpu_percent(interval=1)
        disk = psutil.disk_usage(self.data_dir)
        load_avg = os.getloadavg() if hasattr(os, "getloadavg") else (0, 0, 0)

        # Get instance count from storage
        instance_count = await self.storage_provider.count_instances()

        return {
            "timestamp": datetime.now().isoformat(),
            "status": "healthy",
            "uptime": self._get_uptime(),
            "load": {
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "disk_percent": (disk.used / disk.total) * 100,
                "load_avg_1m": load_avg[0],
            },
            "resources": {
                "memory_available_gb": round(memory.available / (1024**3), 2),
                "disk_free_gb": round(disk.free / (1024**3), 2),
            },
            "instances": {
                "count": instance_count,
                "capacity": 10,  # Max instances this node can handle
            },
        }

    def _get_uptime(self) -> str:
        """Get node uptime as human-readable string."""
        if not self._last_heartbeat:
            return "0m"

        uptime = datetime.now() - self._last_heartbeat
        hours = uptime.seconds // 3600
        minutes = (uptime.seconds % 3600) // 60

        if hours > 0:
            return f"{hours}h {minutes}m"
        else:
            return f"{minutes}m"

    async def _metrics_loop(self) -> None:
        """Collect and report metrics periodically."""
        while self._running:
            try:
                await self._collect_and_report_metrics()
                await asyncio.sleep(60)  # Collect metrics every minute
            except Exception as e:
                logger.error(f"Metrics collection failed: {e}")
                await asyncio.sleep(30)  # Retry after short delay

    async def _collect_and_report_metrics(self) -> None:
        """Collect current metrics and report to control plane."""
        try:
            # Collect system metrics
            metrics = await self.metrics_collector.collect_system_metrics()

            # Collect instance metrics
            instance_metrics = await self.metrics_collector.collect_instance_metrics()
            metrics.extend(instance_metrics)

            # Store locally
            await self.analytics_provider.record_metrics(metrics)

            # Report to control plane
            metrics_data = [
                {
                    "node_id": metric.node_id,
                    "instance_id": metric.instance_id,
                    "timestamp": metric.timestamp.isoformat(),
                    "metric_type": metric.metric_type,
                    "value": metric.value,
                    "metadata": metric.metadata,
                }
                for metric in metrics
            ]

            await self.metrics_protocol.report_metrics(metrics_data)
            logger.debug(f"Reported {len(metrics)} metrics to control plane")

        except Exception as e:
            logger.error(f"Failed to collect and report metrics: {e}")

    def _get_free_port(self) -> int:
        """Get a free port for publisher socket."""
        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("", 0))
            return s.getsockname()[1]

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check of the worker node."""
        health_data = {
            "node_id": self.node_id,
            "status": "healthy" if self._running else "stopped",
            "uptime": self._get_uptime(),
            "last_heartbeat": self._last_heartbeat.isoformat() if self._last_heartbeat else None,
            "components": {},
        }

        # Check storage health
        try:
            storage_health = await self.storage_provider.health_check()
            health_data["components"]["storage"] = storage_health
        except Exception as e:
            health_data["components"]["storage"] = {"status": "unhealthy", "error": str(e)}

        # Check analytics health
        try:
            analytics_health = await self.analytics_provider.health_check()
            health_data["components"]["analytics"] = analytics_health
        except Exception as e:
            health_data["components"]["analytics"] = {"status": "unhealthy", "error": str(e)}

        # Check messaging health
        try:
            client_health = await self.messaging_client.health_check()
            server_health = await self.messaging_server.health_check()
            health_data["components"]["messaging"] = {
                "client": client_health,
                "server": server_health,
            }
        except Exception as e:
            health_data["components"]["messaging"] = {"status": "unhealthy", "error": str(e)}

        # Check container manager health
        if self.container_manager:
            try:
                container_health = await self.container_manager.health_check()
                health_data["components"]["containers"] = container_health
            except Exception as e:
                health_data["components"]["containers"] = {"status": "unhealthy", "error": str(e)}

        return health_data

    async def get_instance_info(self, instance_id: str) -> Optional[Dict[str, Any]]:
        """Get information about a specific instance."""
        instance = await self.storage_provider.get_instance(instance_id)
        if not instance:
            return None

        # Get runtime information from container manager
        runtime_info = {}
        if self.container_manager:
            runtime_info = await self.container_manager.get_instance_info(instance_id)

        return {
            "instance_id": instance.instance_id,
            "status": instance.status.value,
            "created_at": instance.created_at.isoformat(),
            "image": instance.image,
            "config": instance.config,
            "node_id": self.node_id,
            "runtime": runtime_info,
        }

    async def list_instances(self) -> List[Dict[str, Any]]:
        """List all instances on this node."""
        instances = await self.storage_provider.list_instances()
        return [
            {
                "instance_id": inst.instance_id,
                "status": inst.status.value,
                "image": inst.image,
                "created_at": inst.created_at.isoformat(),
                "node_id": self.node_id,
            }
            for inst in instances
        ]
