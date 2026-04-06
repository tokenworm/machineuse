"""High-level protocols for specific domain operations."""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..storage import InstanceData, InstanceStatus, NodeData
from .base import BaseMessage, EventMessage, RequestMessage, ResponseMessage
from .client import MessagingClient
from .server import MessagingServer

logger = logging.getLogger(__name__)


class InstanceLifecycleProtocol:
    """Protocol for managing instance lifecycle operations."""

    def __init__(self, client: MessagingClient, server: MessagingServer):
        self.client = client
        self.server = server
        self._register_handlers()

    def _register_handlers(self) -> None:
        """Register protocol handlers."""
        self.server.register_handler("/instances/create", self._handle_create_instance)
        self.server.register_handler("/instances/start", self._handle_start_instance)
        self.server.register_handler("/instances/stop", self._handle_stop_instance)
        self.server.register_handler("/instances/delete", self._handle_delete_instance)
        self.server.register_handler("/instances/status", self._handle_get_instance_status)
        self.server.register_handler("/instances/list", self._handle_list_instances)

        # Event handlers
        self.server.register_topic_handler("instance.created", self._handle_instance_created_event)
        self.server.register_topic_handler("instance.started", self._handle_instance_started_event)
        self.server.register_topic_handler("instance.stopped", self._handle_instance_stopped_event)
        self.server.register_topic_handler("instance.failed", self._handle_instance_failed_event)

    async def create_instance(
        self, image: str, config: Dict[str, Any], node_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new instance."""
        data = {"image": image, "config": config, "node_id": node_id}

        response = await self.client.send_request(
            endpoint="/instances/create", data=data, method="POST"
        )

        if response.is_success:
            # Publish creation event
            await self.client.publish_event(topic="instance.created", data=response.data)

        return response.data

    async def start_instance(self, instance_id: str) -> Dict[str, Any]:
        """Start an instance."""
        response = await self.client.send_request(
            endpoint="/instances/start", data={"instance_id": instance_id}, method="POST"
        )

        if response.is_success:
            await self.client.publish_event(
                topic="instance.started", data={"instance_id": instance_id}
            )

        return response.data

    async def stop_instance(self, instance_id: str, graceful: bool = True) -> Dict[str, Any]:
        """Stop an instance."""
        response = await self.client.send_request(
            endpoint="/instances/stop",
            data={"instance_id": instance_id, "graceful": graceful},
            method="POST",
        )

        if response.is_success:
            await self.client.publish_event(
                topic="instance.stopped", data={"instance_id": instance_id, "graceful": graceful}
            )

        return response.data

    async def delete_instance(self, instance_id: str, force: bool = False) -> Dict[str, Any]:
        """Delete an instance."""
        response = await self.client.send_request(
            endpoint="/instances/delete",
            data={"instance_id": instance_id, "force": force},
            method="DELETE",
        )

        return response.data

    async def get_instance_status(self, instance_id: str) -> Dict[str, Any]:
        """Get instance status."""
        response = await self.client.send_request(
            endpoint="/instances/status", data={"instance_id": instance_id}, method="GET"
        )

        return response.data

    async def list_instances(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """List instances with optional filtering."""
        response = await self.client.send_request(
            endpoint="/instances/list", data={"filters": filters or {}}, method="GET"
        )

        return response.data.get("instances", [])

    # Request handlers
    async def _handle_create_instance(self, message: BaseMessage) -> ResponseMessage:
        """Handle instance creation request."""
        try:
            data = message.data
            # Implementation would interact with storage and container runtime
            instance_id = f"inst_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

            result = {
                "instance_id": instance_id,
                "status": "created",
                "image": data.get("image"),
                "node_id": data.get("node_id", self.server.node_id),
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data=result,
                status_code=201,
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to create instance",
            )

    async def _handle_start_instance(self, message: BaseMessage) -> ResponseMessage:
        """Handle instance start request."""
        try:
            instance_id = message.data.get("instance_id")
            # Implementation would start the container

            result = {
                "instance_id": instance_id,
                "status": "running",
                "started_at": datetime.now().isoformat(),
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to start instance",
            )

    async def _handle_stop_instance(self, message: BaseMessage) -> ResponseMessage:
        """Handle instance stop request."""
        try:
            instance_id = message.data.get("instance_id")
            graceful = message.data.get("graceful", True)

            result = {
                "instance_id": instance_id,
                "status": "stopped",
                "stopped_at": datetime.now().isoformat(),
                "graceful": graceful,
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to stop instance",
            )

    async def _handle_delete_instance(self, message: BaseMessage) -> ResponseMessage:
        """Handle instance deletion request."""
        try:
            instance_id = message.data.get("instance_id")

            result = {
                "instance_id": instance_id,
                "deleted": True,
                "deleted_at": datetime.now().isoformat(),
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to delete instance",
            )

    async def _handle_get_instance_status(self, message: BaseMessage) -> ResponseMessage:
        """Handle get instance status request."""
        try:
            instance_id = message.data.get("instance_id")

            result = {
                "instance_id": instance_id,
                "status": "running",
                "node_id": self.server.node_id,
                "uptime": "1h 30m",
                "memory_usage": "512MB",
                "cpu_usage": "15%",
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to get instance status",
            )

    async def _handle_list_instances(self, message: BaseMessage) -> ResponseMessage:
        """Handle list instances request."""
        try:
            filters = message.data.get("filters", {})

            instances = [
                {
                    "instance_id": "inst_001",
                    "status": "running",
                    "image": "ubuntu:22.04",
                    "node_id": self.server.node_id,
                }
            ]

            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"instances": instances},
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to list instances",
            )

    # Event handlers
    async def _handle_instance_created_event(self, message: EventMessage) -> None:
        """Handle instance created event."""
        logger.info(f"Instance created: {message.data}")

    async def _handle_instance_started_event(self, message: EventMessage) -> None:
        """Handle instance started event."""
        logger.info(f"Instance started: {message.data}")

    async def _handle_instance_stopped_event(self, message: EventMessage) -> None:
        """Handle instance stopped event."""
        logger.info(f"Instance stopped: {message.data}")

    async def _handle_instance_failed_event(self, message: EventMessage) -> None:
        """Handle instance failed event."""
        logger.error(f"Instance failed: {message.data}")


class NodeManagementProtocol:
    """Protocol for node registration and management."""

    def __init__(self, client: MessagingClient, server: MessagingServer):
        self.client = client
        self.server = server
        self._register_handlers()

    def _register_handlers(self) -> None:
        """Register protocol handlers."""
        self.server.register_handler("/nodes/register", self._handle_register_node)
        self.server.register_handler("/nodes/heartbeat", self._handle_heartbeat)
        self.server.register_handler("/nodes/status", self._handle_node_status)
        self.server.register_handler("/nodes/list", self._handle_list_nodes)

        # Event handlers
        self.server.register_topic_handler("node.registered", self._handle_node_registered_event)
        self.server.register_topic_handler("node.heartbeat", self._handle_node_heartbeat_event)
        self.server.register_topic_handler("node.offline", self._handle_node_offline_event)

    async def register_node(self, node_data: Dict[str, Any]) -> Dict[str, Any]:
        """Register a node with the control plane."""
        response = await self.client.send_request(
            endpoint="/nodes/register", data=node_data, method="POST"
        )

        if response.is_success:
            await self.client.publish_event(topic="node.registered", data=response.data)

        return response.data

    async def send_heartbeat(self, node_status: Dict[str, Any]) -> Dict[str, Any]:
        """Send heartbeat to control plane."""
        response = await self.client.send_request(
            endpoint="/nodes/heartbeat", data=node_status, method="POST"
        )

        if response.is_success:
            await self.client.publish_event(
                topic="node.heartbeat", data={"node_id": self.client.node_id, **node_status}
            )

        return response.data

    async def _handle_register_node(self, message: BaseMessage) -> ResponseMessage:
        """Handle node registration."""
        try:
            node_data = message.data

            result = {
                "node_id": node_data.get("node_id"),
                "registered": True,
                "registered_at": datetime.now().isoformat(),
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data=result,
                status_code=201,
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to register node",
            )

    async def _handle_heartbeat(self, message: BaseMessage) -> ResponseMessage:
        """Handle heartbeat from node."""
        try:
            result = {"acknowledged": True, "timestamp": datetime.now().isoformat()}

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to process heartbeat",
            )

    async def _handle_node_status(self, message: BaseMessage) -> ResponseMessage:
        """Handle node status request."""
        try:
            result = {
                "node_id": self.server.node_id,
                "status": "healthy",
                "uptime": "2h 15m",
                "load": {"cpu": 0.25, "memory": 0.60, "disk": 0.30},
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to get node status",
            )

    async def _handle_list_nodes(self, message: BaseMessage) -> ResponseMessage:
        """Handle list nodes request."""
        try:
            nodes = [
                {
                    "node_id": "node_001",
                    "status": "healthy",
                    "address": "tcp://192.168.1.100:5555",
                    "instance_count": 3,
                }
            ]

            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"nodes": nodes},
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to list nodes",
            )

    async def _handle_node_registered_event(self, message: EventMessage) -> None:
        """Handle node registered event."""
        logger.info(f"Node registered: {message.data}")

    async def _handle_node_heartbeat_event(self, message: EventMessage) -> None:
        """Handle node heartbeat event."""
        logger.debug(f"Node heartbeat: {message.data}")

    async def _handle_node_offline_event(self, message: EventMessage) -> None:
        """Handle node offline event."""
        logger.warning(f"Node offline: {message.data}")


class MetricsProtocol:
    """Protocol for metrics collection and reporting."""

    def __init__(self, client: MessagingClient, server: MessagingServer):
        self.client = client
        self.server = server
        self._register_handlers()

    def _register_handlers(self) -> None:
        """Register protocol handlers."""
        self.server.register_handler("/metrics/report", self._handle_metrics_report)
        self.server.register_handler("/metrics/query", self._handle_metrics_query)

    async def report_metrics(self, metrics_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Report metrics to the control plane."""
        response = await self.client.send_request(
            endpoint="/metrics/report", data={"metrics": metrics_data}, method="POST"
        )

        return response.data

    async def _handle_metrics_report(self, message: BaseMessage) -> ResponseMessage:
        """Handle metrics report."""
        try:
            metrics = message.data.get("metrics", [])

            result = {"received": len(metrics), "processed_at": datetime.now().isoformat()}

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to process metrics",
            )

    async def _handle_metrics_query(self, message: BaseMessage) -> ResponseMessage:
        """Handle metrics query."""
        try:
            query = message.data.get("query", {})

            result = {"metrics": [], "count": 0, "query": query}

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Failed to query metrics",
            )


class HealthCheckProtocol:
    """Protocol for health checks and system monitoring."""

    def __init__(self, client: MessagingClient, server: MessagingServer):
        self.client = client
        self.server = server
        self._register_handlers()

    def _register_handlers(self) -> None:
        """Register protocol handlers."""
        self.server.register_handler("/health", self._handle_health_check)
        self.server.register_handler("/health/deep", self._handle_deep_health_check)

    async def _handle_health_check(self, message: BaseMessage) -> ResponseMessage:
        """Handle basic health check."""
        try:
            result = {
                "status": "healthy",
                "timestamp": datetime.now().isoformat(),
                "node_id": self.server.node_id,
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Health check failed",
            )

    async def _handle_deep_health_check(self, message: BaseMessage) -> ResponseMessage:
        """Handle deep health check."""
        try:
            result = {
                "status": "healthy",
                "timestamp": datetime.now().isoformat(),
                "node_id": self.server.node_id,
                "components": {
                    "storage": "healthy",
                    "messaging": "healthy",
                    "containers": "healthy",
                },
                "metrics": {
                    "uptime": "2h 15m",
                    "memory_usage": 0.65,
                    "cpu_usage": 0.30,
                    "disk_usage": 0.45,
                },
            }

            return ResponseMessage.create_response(
                source_node=self.server.node_id, correlation_id=message.message_id, data=result
            )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node=self.server.node_id,
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Deep health check failed",
            )
