"""Control plane coordinator for distributed Machineuse system."""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..core.messaging import (
    HealthCheckProtocol,
    InstanceLifecycleProtocol,
    MessagingClient,
    MessagingServer,
    MetricsProtocol,
    NodeManagementProtocol,
)
from ..core.metrics import MetricsAggregator
from ..core.storage import AnalyticsProvider, DistributedStorageProvider, StorageFactory
from ..core.storage.base import InstanceAssignment, MetricsData, NodeData
from ..scheduling import InstanceScheduler, LoadBalancer

logger = logging.getLogger(__name__)


class ControlPlaneNode:
    """Control plane coordinator for distributed container management."""

    def __init__(
        self,
        node_id: str = "control-plane",
        bind_address: str = "tcp://*:5000",
        pub_address: str = "tcp://*:5001",
        storage_config: Optional[Dict[str, Any]] = None,
        heartbeat_timeout: int = 120,
    ):
        self.node_id = node_id
        self.bind_address = bind_address
        self.pub_address = pub_address
        self.storage_config = storage_config or {
            "type": "postgresql",
            "connection_string": "postgresql://localhost/machineuse",
        }
        self.heartbeat_timeout = heartbeat_timeout

        # Components
        self.messaging_client: Optional[MessagingClient] = None
        self.messaging_server: Optional[MessagingServer] = None
        self.storage_provider: Optional[DistributedStorageProvider] = None
        self.analytics_provider: Optional[AnalyticsProvider] = None

        # Protocols
        self.instance_protocol: Optional[InstanceLifecycleProtocol] = None
        self.node_protocol: Optional[NodeManagementProtocol] = None
        self.metrics_protocol: Optional[MetricsProtocol] = None
        self.health_protocol: Optional[HealthCheckProtocol] = None

        # Services
        self.load_balancer: Optional[LoadBalancer] = None
        self.scheduler: Optional[InstanceScheduler] = None
        self.metrics_aggregator: Optional[MetricsAggregator] = None

        # State
        self._running = False
        self._node_health_task: Optional[asyncio.Task] = None
        self._metrics_aggregation_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None

    async def initialize(self) -> None:
        """Initialize the control plane coordinator."""
        logger.info(f"Initializing control plane coordinator: {self.node_id}")

        # Initialize storage
        storage_config = StorageFactory.create_control_plane_storage(self.storage_config)
        self.storage_provider = storage_config["operational"]
        self.analytics_provider = storage_config["analytics"]

        await self.storage_provider.initialize()
        await self.analytics_provider.initialize()

        # Initialize messaging
        self.messaging_client = MessagingClient(self.node_id)
        self.messaging_server = MessagingServer(self.node_id)

        # Setup messaging sockets
        await self.messaging_server.start_reply_server(self.bind_address)
        await self.messaging_client.connect_publisher_socket(self.pub_address)

        # Initialize protocols with custom handlers
        self._setup_protocols()

        # Initialize services
        self.load_balancer = LoadBalancer(self.storage_provider)
        self.scheduler = InstanceScheduler(self.storage_provider, self.load_balancer)
        self.metrics_aggregator = MetricsAggregator(self.analytics_provider)

        logger.info(f"Control plane coordinator initialized: {self.node_id}")

    def _setup_protocols(self) -> None:
        """Setup messaging protocols with control plane specific handlers."""
        self.instance_protocol = InstanceLifecycleProtocol(
            self.messaging_client, self.messaging_server
        )
        self.node_protocol = NodeManagementProtocol(self.messaging_client, self.messaging_server)
        self.metrics_protocol = MetricsProtocol(self.messaging_client, self.messaging_server)
        self.health_protocol = HealthCheckProtocol(self.messaging_client, self.messaging_server)

        # Override handlers with control plane implementations
        self._register_control_plane_handlers()

    def _register_control_plane_handlers(self) -> None:
        """Register control plane specific message handlers."""
        # Instance lifecycle handlers
        self.messaging_server.register_handler("/instances/create", self._handle_create_instance)
        self.messaging_server.register_handler("/instances/list", self._handle_list_instances)
        self.messaging_server.register_handler("/instances/assign", self._handle_assign_instance)
        self.messaging_server.register_handler(
            "/instances/reassign", self._handle_reassign_instance
        )

        # Node management handlers
        self.messaging_server.register_handler("/nodes/register", self._handle_register_node)
        self.messaging_server.register_handler("/nodes/heartbeat", self._handle_node_heartbeat)
        self.messaging_server.register_handler("/nodes/list", self._handle_list_nodes)
        self.messaging_server.register_handler("/nodes/status", self._handle_node_status)

        # Metrics handlers
        self.messaging_server.register_handler("/metrics/report", self._handle_metrics_report)
        self.messaging_server.register_handler("/metrics/query", self._handle_metrics_query)
        self.messaging_server.register_handler("/metrics/aggregate", self._handle_metrics_aggregate)

        # Analytics handlers
        self.messaging_server.register_handler("/analytics/summary", self._handle_analytics_summary)
        self.messaging_server.register_handler("/analytics/cluster", self._handle_cluster_analytics)

    async def start(self) -> None:
        """Start the control plane coordinator."""
        if self._running:
            return

        self._running = True
        await self.messaging_server.start()

        # Start background tasks
        self._node_health_task = asyncio.create_task(self._node_health_monitor())
        self._metrics_aggregation_task = asyncio.create_task(self._metrics_aggregation_loop())
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

        logger.info(f"Control plane coordinator started: {self.node_id}")

    async def stop(self) -> None:
        """Stop the control plane coordinator."""
        if not self._running:
            return

        self._running = False

        # Cancel background tasks
        tasks = [self._node_health_task, self._metrics_aggregation_task, self._cleanup_task]

        for task in tasks:
            if task and not task.done():
                task.cancel()

        # Wait for tasks to complete
        completed_tasks = [t for t in tasks if t is not None]
        if completed_tasks:
            await asyncio.gather(*completed_tasks, return_exceptions=True)

        # Stop components
        if self.messaging_server:
            await self.messaging_server.stop()

        if self.messaging_client:
            await self.messaging_client.close()

        if self.storage_provider:
            await self.storage_provider.close()

        if self.analytics_provider:
            await self.analytics_provider.close()

        logger.info(f"Control plane coordinator stopped: {self.node_id}")

    # Message handlers

    async def _handle_create_instance(self, message) -> Any:
        """Handle instance creation request with scheduling."""
        try:
            data = message.data
            image = data.get("image")
            config = data.get("config", {})
            preferred_node = data.get("node_id")

            # Use scheduler to find optimal node
            selected_node = await self.scheduler.schedule_instance(
                image=image, config=config, preferred_node=preferred_node
            )

            if not selected_node:
                return self._error_response(message, "No suitable node available", 503)

            # Create instance record
            from ..core.storage import InstanceData, InstanceStatus

            instance_data = InstanceData(
                instance_id="",  # Will be generated
                instance_key=f"key_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                image=image,
                config=config,
                status=InstanceStatus.PENDING,
                created_at=datetime.now(),
                node_id=selected_node,
            )

            instance_id = await self.storage_provider.store_instance(instance_data)

            # Assign to node
            await self.storage_provider.assign_instance(instance_id, selected_node)

            # Publish creation event
            await self.messaging_client.publish_event(
                topic="instance.scheduled",
                data={"instance_id": instance_id, "node_id": selected_node, "image": image},
            )

            result = {
                "instance_id": instance_id,
                "node_id": selected_node,
                "status": "scheduled",
                "created_at": datetime.now().isoformat(),
            }

            return self._success_response(message, result, 201)

        except Exception as e:
            logger.error(f"Failed to create instance: {e}")
            return self._error_response(message, str(e), 500)

    async def _handle_list_instances(self, message) -> Any:
        """Handle list instances request."""
        try:
            filters = message.data.get("filters", {})
            instances = await self.storage_provider.list_instances(filters)

            result = {
                "instances": [
                    {
                        "instance_id": inst.instance_id,
                        "status": inst.status.value,
                        "image": inst.image,
                        "node_id": inst.node_id,
                        "created_at": inst.created_at.isoformat(),
                    }
                    for inst in instances
                ],
                "count": len(instances),
            }

            return self._success_response(message, result)

        except Exception as e:
            return self._error_response(message, str(e), 500)

    async def _handle_register_node(self, message) -> Any:
        """Handle node registration."""
        try:
            data = message.data
            node_data = NodeData(
                node_id=data["node_id"],
                address=data["address"],
                capabilities=data["capabilities"],
                status="healthy",
                registered_at=datetime.now(),
                last_heartbeat=datetime.now(),
                current_load=data.get("current_load"),
                instance_count=data.get("instance_count", 0),
            )

            success = await self.storage_provider.register_node(node_data)

            if success:
                logger.info(f"Registered node: {node_data.node_id}")
                await self.messaging_client.publish_event(
                    topic="node.registered",
                    data={
                        "node_id": node_data.node_id,
                        "address": node_data.address,
                        "capabilities": node_data.capabilities,
                    },
                )

                result = {
                    "node_id": node_data.node_id,
                    "registered": True,
                    "registered_at": node_data.registered_at.isoformat(),
                }
                return self._success_response(message, result, 201)
            else:
                return self._error_response(message, "Node registration failed", 409)

        except Exception as e:
            logger.error(f"Failed to register node: {e}")
            return self._error_response(message, str(e), 500)

    async def _handle_node_heartbeat(self, message) -> Any:
        """Handle node heartbeat."""
        try:
            node_id = message.source_node
            heartbeat_data = message.data

            # Update node heartbeat
            updates = {
                "last_heartbeat": datetime.now(),
                "status": heartbeat_data.get("status", "healthy"),
                "current_load": heartbeat_data.get("load"),
                "instance_count": heartbeat_data.get("instances", {}).get("count", 0),
            }

            success = await self.storage_provider.update_node(node_id, updates)

            if success:
                result = {"acknowledged": True, "timestamp": datetime.now().isoformat()}
                return self._success_response(message, result)
            else:
                return self._error_response(message, "Node not found", 404)

        except Exception as e:
            logger.error(f"Failed to process heartbeat from {message.source_node}: {e}")
            return self._error_response(message, str(e), 500)

    async def _handle_list_nodes(self, message) -> Any:
        """Handle list nodes request."""
        try:
            filters = message.data.get("filters", {})
            nodes = await self.storage_provider.list_nodes(filters)

            result = {
                "nodes": [
                    {
                        "node_id": node.node_id,
                        "address": node.address,
                        "status": node.status,
                        "capabilities": node.capabilities,
                        "instance_count": node.instance_count,
                        "last_heartbeat": (
                            node.last_heartbeat.isoformat() if node.last_heartbeat else None
                        ),
                        "registered_at": node.registered_at.isoformat(),
                    }
                    for node in nodes
                ],
                "count": len(nodes),
            }

            return self._success_response(message, result)

        except Exception as e:
            return self._error_response(message, str(e), 500)

    async def _handle_metrics_report(self, message) -> Any:
        """Handle metrics report from nodes."""
        try:
            metrics_data = message.data.get("metrics", [])

            # Convert to MetricsData objects
            metrics = []
            for metric_dict in metrics_data:
                metric = MetricsData(
                    node_id=metric_dict["node_id"],
                    instance_id=metric_dict.get("instance_id"),
                    timestamp=datetime.fromisoformat(metric_dict["timestamp"]),
                    metric_type=metric_dict["metric_type"],
                    value=metric_dict["value"],
                    metadata=metric_dict.get("metadata"),
                )
                metrics.append(metric)

            # Store metrics
            await self.analytics_provider.record_metrics(metrics)

            result = {"received": len(metrics), "processed_at": datetime.now().isoformat()}

            return self._success_response(message, result)

        except Exception as e:
            logger.error(f"Failed to process metrics report: {e}")
            return self._error_response(message, str(e), 500)

    async def _handle_analytics_summary(self, message) -> Any:
        """Handle analytics summary request."""
        try:
            hours = message.data.get("hours", 24)
            node_id = message.data.get("node_id")

            if node_id:
                summary = await self.metrics_aggregator.get_node_summary(node_id, hours)
            else:
                summary = await self.metrics_aggregator.get_cluster_summary(hours)

            return self._success_response(message, summary)

        except Exception as e:
            return self._error_response(message, str(e), 500)

    # Background tasks

    async def _node_health_monitor(self) -> None:
        """Monitor node health and handle offline nodes."""
        while self._running:
            try:
                await self._check_node_health()
                await asyncio.sleep(60)  # Check every minute
            except Exception as e:
                logger.error(f"Node health monitor error: {e}")
                await asyncio.sleep(30)

    async def _check_node_health(self) -> None:
        """Check health of all registered nodes."""
        try:
            nodes = await self.storage_provider.list_nodes()
            cutoff_time = datetime.now() - timedelta(seconds=self.heartbeat_timeout)

            for node in nodes:
                if node.last_heartbeat and node.last_heartbeat < cutoff_time:
                    if node.status != "offline":
                        # Mark node as offline
                        await self.storage_provider.update_node(node.node_id, {"status": "offline"})

                        # Publish offline event
                        await self.messaging_client.publish_event(
                            topic="node.offline",
                            data={
                                "node_id": node.node_id,
                                "last_seen": node.last_heartbeat.isoformat(),
                            },
                        )

                        logger.warning(f"Node {node.node_id} marked as offline")

                        # Reassign instances if needed
                        await self._handle_offline_node(node.node_id)

        except Exception as e:
            logger.error(f"Failed to check node health: {e}")

    async def _handle_offline_node(self, node_id: str) -> None:
        """Handle instances on an offline node."""
        try:
            # Get instances assigned to the offline node
            assignments = await self.storage_provider.list_node_instances(node_id)

            for assignment in assignments:
                # Try to reassign to another node
                new_node = await self.scheduler.find_alternative_node(
                    assignment.instance_id, excluded_nodes=[node_id]
                )

                if new_node:
                    await self.storage_provider.reassign_instance(assignment.instance_id, new_node)
                    logger.info(
                        f"Reassigned instance {assignment.instance_id} from {node_id} to {new_node}"
                    )

        except Exception as e:
            logger.error(f"Failed to handle offline node {node_id}: {e}")

    async def _metrics_aggregation_loop(self) -> None:
        """Periodically aggregate metrics for analytics."""
        while self._running:
            try:
                await self._aggregate_metrics()
                await asyncio.sleep(300)  # Aggregate every 5 minutes
            except Exception as e:
                logger.error(f"Metrics aggregation error: {e}")
                await asyncio.sleep(60)

    async def _aggregate_metrics(self) -> None:
        """Aggregate recent metrics."""
        try:
            end_time = datetime.now()
            start_time = end_time - timedelta(hours=1)

            # Aggregate cluster metrics
            cluster_summary = await self.metrics_aggregator.aggregate_cluster_metrics(
                start_time, end_time, group_by="minute"
            )

            logger.debug(f"Aggregated cluster metrics: {len(cluster_summary)} data points")

        except Exception as e:
            logger.error(f"Failed to aggregate metrics: {e}")

    async def _cleanup_loop(self) -> None:
        """Periodic cleanup of old data."""
        while self._running:
            try:
                await self._cleanup_old_data()
                await asyncio.sleep(3600)  # Cleanup every hour
            except Exception as e:
                logger.error(f"Cleanup error: {e}")
                await asyncio.sleep(1800)

    async def _cleanup_old_data(self) -> None:
        """Clean up old sessions, metrics, and assignments."""
        try:
            # Clean up old sessions
            session_count = await self.storage_provider.cleanup_sessions(max_age_hours=24)
            if session_count > 0:
                logger.info(f"Cleaned up {session_count} old sessions")

            # Clean up old metrics
            metrics_count = await self.analytics_provider.cleanup_old_metrics(days=30)
            if metrics_count > 0:
                logger.info(f"Cleaned up {metrics_count} old metrics")

        except Exception as e:
            logger.error(f"Failed to cleanup old data: {e}")

    # Helper methods

    def _success_response(self, message, data: Dict[str, Any], status_code: int = 200):
        """Create a success response message."""
        from ..core.messaging import ResponseMessage

        return ResponseMessage.create_response(
            source_node=self.node_id,
            correlation_id=message.message_id,
            data=data,
            status_code=status_code,
        )

    def _error_response(self, message, error: str, status_code: int = 400):
        """Create an error response message."""
        from ..core.messaging import ResponseMessage

        return ResponseMessage.create_response(
            source_node=self.node_id,
            correlation_id=message.message_id,
            data={"error": error},
            status_code=status_code,
            error=error,
        )

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check of the control plane."""
        health_data = {
            "node_id": self.node_id,
            "status": "healthy" if self._running else "stopped",
            "components": {},
        }

        # Check storage health
        try:
            storage_health = await self.storage_provider.health_check()
            health_data["components"]["storage"] = storage_health
        except Exception as e:
            health_data["components"]["storage"] = {"status": "unhealthy", "error": str(e)}
            health_data["status"] = "unhealthy"

        # Check analytics health
        try:
            analytics_health = await self.analytics_provider.health_check()
            health_data["components"]["analytics"] = analytics_health
        except Exception as e:
            health_data["components"]["analytics"] = {"status": "unhealthy", "error": str(e)}
            health_data["status"] = "unhealthy"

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
            health_data["status"] = "unhealthy"

        return health_data
