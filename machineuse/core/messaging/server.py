"""NNG server for handling requests and events."""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, Set

import pynng

from .base import (
    BaseMessage,
    ConnectionError,
    EventMessage,
    MessageHandler,
    MessageRouter,
    MessageType,
    MessageValidator,
    MessagingError,
    RequestMessage,
    ResponseMessage,
)

logger = logging.getLogger(__name__)


class MessagingServer:
    """NNG-based messaging server for distributed communication."""

    def __init__(self, node_id: str):
        self.node_id = node_id
        self._router = MessageRouter()
        self._validator = MessageValidator()

        # Sockets
        self._rep_socket: Optional[pynng.Rep0] = None
        self._sub_socket: Optional[pynng.Sub0] = None
        self._pull_socket: Optional[pynng.Pull0] = None

        # Server state
        self._is_running = False
        self._tasks: Set[asyncio.Task] = set()
        self._addresses: Dict[str, str] = {}

    def register_handler(self, endpoint: str, handler: MessageHandler) -> None:
        """Register a handler for a specific endpoint."""
        self._router.register_handler(endpoint, handler)
        logger.info(f"Registered handler for endpoint: {endpoint}")

    def register_topic_handler(self, topic: str, handler: MessageHandler) -> None:
        """Register a handler for a specific topic."""
        self._router.register_topic_handler(topic, handler)
        logger.info(f"Registered handler for topic: {topic}")

    async def start_reply_server(self, address: str) -> None:
        """Start REP server for handling requests."""
        try:
            if self._rep_socket:
                self._rep_socket.close()

            self._rep_socket = pynng.Rep0()
            self._rep_socket.listen(address)
            self._addresses["rep"] = address

            # Start request handling task
            task = asyncio.create_task(self._handle_requests())
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

            logger.info(f"Started REP server on {address}")
        except Exception as e:
            raise ConnectionError(f"Failed to start REP server on {address}: {e}")

    async def start_subscriber(self, address: str, topics: List[str] = None) -> None:
        """Start SUB client for receiving events."""
        try:
            if self._sub_socket:
                self._sub_socket.close()

            self._sub_socket = pynng.Sub0()
            self._sub_socket.dial(address)

            # Subscribe to topics
            if topics:
                for topic in topics:
                    self._sub_socket.subscribe(topic.encode())
            else:
                self._sub_socket.subscribe(b"")  # Subscribe to all

            self._addresses["sub"] = address

            # Start event handling task
            task = asyncio.create_task(self._handle_events())
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

            logger.info(f"Started SUB client on {address}, topics: {topics or 'all'}")
        except Exception as e:
            raise ConnectionError(f"Failed to start SUB client on {address}: {e}")

    async def start_pull_server(self, address: str) -> None:
        """Start PULL server for receiving work."""
        try:
            if self._pull_socket:
                self._pull_socket.close()

            self._pull_socket = pynng.Pull0()
            self._pull_socket.listen(address)
            self._addresses["pull"] = address

            # Start work handling task
            task = asyncio.create_task(self._handle_work())
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

            logger.info(f"Started PULL server on {address}")
        except Exception as e:
            raise ConnectionError(f"Failed to start PULL server on {address}: {e}")

    async def _handle_requests(self) -> None:
        """Handle incoming requests on REP socket."""
        while self._is_running and self._rep_socket:
            try:
                # Receive request
                request_bytes = await asyncio.get_event_loop().run_in_executor(
                    None, self._rep_socket.recv
                )

                # Parse message
                message = BaseMessage.from_bytes(request_bytes)
                if not isinstance(message, RequestMessage):
                    logger.warning(f"Expected RequestMessage, got {type(message)}")
                    continue

                # Validate message
                if not self._validator.validate_request(message):
                    response = ResponseMessage.create_response(
                        source_node=self.node_id,
                        correlation_id=message.message_id,
                        data={"error": "Invalid request format"},
                        status_code=400,
                        error="Bad request",
                    )
                else:
                    # Route to handler
                    response = await self._router.route_request(message)

                # Send response
                if response:
                    await asyncio.get_event_loop().run_in_executor(
                        None, self._rep_socket.send, response.to_bytes()
                    )

            except Exception as e:
                logger.error(f"Error handling request: {e}")
                if self._rep_socket:
                    try:
                        error_response = ResponseMessage.create_response(
                            source_node=self.node_id,
                            correlation_id="unknown",
                            data={"error": "Internal server error"},
                            status_code=500,
                            error=str(e),
                        )
                        await asyncio.get_event_loop().run_in_executor(
                            None, self._rep_socket.send, error_response.to_bytes()
                        )
                    except Exception:
                        pass

    async def _handle_events(self) -> None:
        """Handle incoming events on SUB socket."""
        while self._is_running and self._sub_socket:
            try:
                # Receive event
                event_bytes = await asyncio.get_event_loop().run_in_executor(
                    None, self._sub_socket.recv
                )

                # Parse message
                message = BaseMessage.from_bytes(event_bytes)
                if not isinstance(message, EventMessage):
                    logger.warning(f"Expected EventMessage, got {type(message)}")
                    continue

                # Validate and route event
                if self._validator.validate_event(message):
                    await self._router.route_event(message)

            except Exception as e:
                logger.error(f"Error handling event: {e}")

    async def _handle_work(self) -> None:
        """Handle incoming work on PULL socket."""
        while self._is_running and self._pull_socket:
            try:
                # Receive work
                work_bytes = await asyncio.get_event_loop().run_in_executor(
                    None, self._pull_socket.recv
                )

                # Parse message
                message = BaseMessage.from_bytes(work_bytes)

                # Route as request to "work" endpoint
                if message.message_type == MessageType.REQUEST:
                    fake_request = RequestMessage.create_request(
                        source_node=message.source_node, endpoint="work", data=message.data
                    )
                    await self._router.route_request(fake_request)

            except Exception as e:
                logger.error(f"Error handling work: {e}")

    async def start(self) -> None:
        """Start the messaging server."""
        self._is_running = True
        logger.info(f"Messaging server started for node {self.node_id}")

    async def stop(self) -> None:
        """Stop the messaging server."""
        self._is_running = False

        # Cancel all tasks
        for task in list(self._tasks):
            task.cancel()

        # Wait for tasks to complete
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

        # Close sockets
        await self._close_sockets()

        logger.info(f"Messaging server stopped for node {self.node_id}")

    async def _close_sockets(self) -> None:
        """Close all sockets."""
        try:
            if self._rep_socket:
                self._rep_socket.close()
                self._rep_socket = None

            if self._sub_socket:
                self._sub_socket.close()
                self._sub_socket = None

            if self._pull_socket:
                self._pull_socket.close()
                self._pull_socket = None

            self._addresses.clear()
        except Exception as e:
            logger.error(f"Error closing sockets: {e}")

    @asynccontextmanager
    async def server_context(self):
        """Context manager for server lifecycle."""
        await self.start()
        try:
            yield self
        finally:
            await self.stop()

    @property
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._is_running

    @property
    def addresses(self) -> Dict[str, str]:
        """Get current server addresses."""
        return self._addresses.copy()

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check of messaging server."""
        return {
            "node_id": self.node_id,
            "running": self._is_running,
            "addresses": self._addresses,
            "active_tasks": len(self._tasks),
            "sockets": {
                "rep": self._rep_socket is not None,
                "sub": self._sub_socket is not None,
                "pull": self._pull_socket is not None,
            },
        }
