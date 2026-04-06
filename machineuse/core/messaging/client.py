"""NNG client for sending requests and publishing events."""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import pynng

from .base import (
    BaseMessage,
    ConnectionError,
    EventMessage,
    MessageType,
    MessagingError,
    RequestMessage,
    ResponseMessage,
    TimeoutError,
)

logger = logging.getLogger(__name__)


class MessagingClient:
    """NNG-based messaging client for distributed communication."""

    def __init__(self, node_id: str, default_timeout: float = 30.0):
        self.node_id = node_id
        self.default_timeout = default_timeout
        self._req_socket: Optional[pynng.Req0] = None
        self._pub_socket: Optional[pynng.Pub0] = None
        self._push_socket: Optional[pynng.Push0] = None
        self._connections: Dict[str, str] = {}
        self._is_connected = False

    async def connect_request_socket(self, address: str) -> None:
        """Connect REQ socket for request/response communication."""
        try:
            if self._req_socket:
                self._req_socket.close()

            self._req_socket = pynng.Req0()
            self._req_socket.dial(address)
            self._connections["req"] = address
            self._is_connected = True
            logger.info(f"Connected REQ socket to {address}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect REQ socket to {address}: {e}")

    async def connect_publisher_socket(self, address: str) -> None:
        """Connect PUB socket for publishing events."""
        try:
            if self._pub_socket:
                self._pub_socket.close()

            self._pub_socket = pynng.Pub0()
            self._pub_socket.listen(address)
            self._connections["pub"] = address
            logger.info(f"Connected PUB socket to {address}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect PUB socket to {address}: {e}")

    async def connect_push_socket(self, address: str) -> None:
        """Connect PUSH socket for work distribution."""
        try:
            if self._push_socket:
                self._push_socket.close()

            self._push_socket = pynng.Push0()
            self._push_socket.dial(address)
            self._connections["push"] = address
            logger.info(f"Connected PUSH socket to {address}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect PUSH socket to {address}: {e}")

    async def send_request(
        self,
        endpoint: str,
        data: Dict[str, Any],
        method: str = "GET",
        timeout: Optional[float] = None,
    ) -> ResponseMessage:
        """Send a request and wait for response."""
        if not self._req_socket:
            raise ConnectionError("REQ socket not connected")

        timeout = timeout or self.default_timeout
        request = RequestMessage.create_request(
            source_node=self.node_id, endpoint=endpoint, data=data, method=method
        )

        try:
            # Send request
            await asyncio.get_event_loop().run_in_executor(
                None, self._req_socket.send, request.to_bytes()
            )

            # Wait for response with timeout
            response_bytes = await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(None, self._req_socket.recv),
                timeout=timeout,
            )

            response = BaseMessage.from_bytes(response_bytes)
            if not isinstance(response, ResponseMessage):
                raise MessagingError(f"Expected ResponseMessage, got {type(response)}")

            return response

        except asyncio.TimeoutError:
            raise TimeoutError(f"Request to {endpoint} timed out after {timeout}s")
        except Exception as e:
            raise MessagingError(f"Failed to send request to {endpoint}: {e}")

    async def publish_event(self, topic: str, data: Dict[str, Any], priority: int = 0) -> None:
        """Publish an event to subscribers."""
        if not self._pub_socket:
            raise ConnectionError("PUB socket not connected")

        event = EventMessage.create_event(
            source_node=self.node_id, topic=topic, data=data, priority=priority
        )

        try:
            await asyncio.get_event_loop().run_in_executor(
                None, self._pub_socket.send, event.to_bytes()
            )
            logger.debug(f"Published event to topic {topic}")
        except Exception as e:
            raise MessagingError(f"Failed to publish event to {topic}: {e}")

    async def push_work(self, data: Dict[str, Any]) -> None:
        """Push work to worker nodes."""
        if not self._push_socket:
            raise ConnectionError("PUSH socket not connected")

        message = BaseMessage.create(
            message_type=MessageType.REQUEST, source_node=self.node_id, data=data
        )

        try:
            await asyncio.get_event_loop().run_in_executor(
                None, self._push_socket.send, message.to_bytes()
            )
            logger.debug("Pushed work to workers")
        except Exception as e:
            raise MessagingError(f"Failed to push work: {e}")

    async def close(self) -> None:
        """Close all connections."""
        try:
            if self._req_socket:
                self._req_socket.close()
                self._req_socket = None

            if self._pub_socket:
                self._pub_socket.close()
                self._pub_socket = None

            if self._push_socket:
                self._push_socket.close()
                self._push_socket = None

            self._connections.clear()
            self._is_connected = False
            logger.info("Messaging client closed")
        except Exception as e:
            logger.error(f"Error closing messaging client: {e}")

    @asynccontextmanager
    async def request_context(self, address: str):
        """Context manager for request operations."""
        await self.connect_request_socket(address)
        try:
            yield self
        finally:
            if self._req_socket:
                self._req_socket.close()
                self._req_socket = None

    @asynccontextmanager
    async def publisher_context(self, address: str):
        """Context manager for publisher operations."""
        await self.connect_publisher_socket(address)
        try:
            yield self
        finally:
            if self._pub_socket:
                self._pub_socket.close()
                self._pub_socket = None

    @property
    def is_connected(self) -> bool:
        """Check if client has active connections."""
        return self._is_connected

    @property
    def connections(self) -> Dict[str, str]:
        """Get current connection addresses."""
        return self._connections.copy()

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check of messaging client."""
        return {
            "node_id": self.node_id,
            "connected": self._is_connected,
            "connections": self._connections,
            "sockets": {
                "req": self._req_socket is not None,
                "pub": self._pub_socket is not None,
                "push": self._push_socket is not None,
            },
        }
