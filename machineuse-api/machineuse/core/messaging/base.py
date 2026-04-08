"""Base messaging types and abstractions for NNG communication."""

import json
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Awaitable, Callable, Dict, List, Optional, Union


class MessageType(Enum):
    """Message types for different communication patterns."""

    REQUEST = "request"
    RESPONSE = "response"
    EVENT = "event"
    HEARTBEAT = "heartbeat"


@dataclass
class BaseMessage:
    """Base message structure for all NNG communications."""

    message_id: str
    message_type: MessageType
    timestamp: float
    source_node: str
    data: Dict[str, Any]
    correlation_id: Optional[str] = None

    @classmethod
    def create(
        cls,
        message_type: MessageType,
        source_node: str,
        data: Dict[str, Any],
        correlation_id: Optional[str] = None,
    ) -> "BaseMessage":
        """Create a new message with auto-generated ID and timestamp."""
        return cls(
            message_id=str(uuid.uuid4()),
            message_type=message_type,
            timestamp=time.time(),
            source_node=source_node,
            data=data,
            correlation_id=correlation_id,
        )

    def to_bytes(self) -> bytes:
        """Serialize message to bytes for NNG transmission."""
        message_dict = asdict(self)
        message_dict["message_type"] = self.message_type.value
        return json.dumps(message_dict).encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> "BaseMessage":
        """Deserialize message from bytes."""
        message_dict = json.loads(data.decode("utf-8"))
        message_dict["message_type"] = MessageType(message_dict["message_type"])
        return cls(**message_dict)

    def is_expired(self, timeout_seconds: float) -> bool:
        """Check if message has expired based on timestamp."""
        return time.time() - self.timestamp > timeout_seconds


@dataclass
class RequestMessage(BaseMessage):
    """Request message for REQ/REP pattern."""

    endpoint: str
    method: str = "GET"

    @classmethod
    def create_request(
        cls, source_node: str, endpoint: str, data: Dict[str, Any], method: str = "GET"
    ) -> "RequestMessage":
        """Create a request message."""
        base_msg = BaseMessage.create(MessageType.REQUEST, source_node, data)
        return cls(
            message_id=base_msg.message_id,
            message_type=base_msg.message_type,
            timestamp=base_msg.timestamp,
            source_node=base_msg.source_node,
            data=base_msg.data,
            correlation_id=base_msg.correlation_id,
            endpoint=endpoint,
            method=method,
        )


@dataclass
class ResponseMessage(BaseMessage):
    """Response message for REQ/REP pattern."""

    status_code: int
    error: Optional[str] = None

    @classmethod
    def create_response(
        cls,
        source_node: str,
        correlation_id: str,
        data: Dict[str, Any],
        status_code: int = 200,
        error: Optional[str] = None,
    ) -> "ResponseMessage":
        """Create a response message."""
        base_msg = BaseMessage.create(MessageType.RESPONSE, source_node, data, correlation_id)
        return cls(
            message_id=base_msg.message_id,
            message_type=base_msg.message_type,
            timestamp=base_msg.timestamp,
            source_node=base_msg.source_node,
            data=base_msg.data,
            correlation_id=base_msg.correlation_id,
            status_code=status_code,
            error=error,
        )

    @property
    def is_success(self) -> bool:
        """Check if response indicates success."""
        return 200 <= self.status_code < 300

    @property
    def is_error(self) -> bool:
        """Check if response indicates an error."""
        return self.status_code >= 400


@dataclass
class EventMessage(BaseMessage):
    """Event message for PUB/SUB pattern."""

    topic: str
    priority: int = 0

    @classmethod
    def create_event(
        cls, source_node: str, topic: str, data: Dict[str, Any], priority: int = 0
    ) -> "EventMessage":
        """Create an event message."""
        base_msg = BaseMessage.create(MessageType.EVENT, source_node, data)
        return cls(
            message_id=base_msg.message_id,
            message_type=base_msg.message_type,
            timestamp=base_msg.timestamp,
            source_node=base_msg.source_node,
            data=base_msg.data,
            correlation_id=base_msg.correlation_id,
            topic=topic,
            priority=priority,
        )


MessageHandler = Callable[[BaseMessage], Awaitable[Optional[BaseMessage]]]


class MessagingError(Exception):
    """Base exception for messaging errors."""

    pass


class ConnectionError(MessagingError):
    """Connection-related messaging error."""

    pass


class TimeoutError(MessagingError):
    """Timeout-related messaging error."""

    pass


class MessageRouter:
    """Routes messages to appropriate handlers."""

    def __init__(self) -> None:
        self._handlers: Dict[str, MessageHandler] = {}
        self._topic_handlers: Dict[str, List[MessageHandler]] = {}

    def register_handler(self, endpoint: str, handler: MessageHandler) -> None:
        """Register a handler for a specific endpoint."""
        self._handlers[endpoint] = handler

    def register_topic_handler(self, topic: str, handler: MessageHandler) -> None:
        """Register a handler for a specific topic."""
        if topic not in self._topic_handlers:
            self._topic_handlers[topic] = []
        self._topic_handlers[topic].append(handler)

    async def route_request(self, message: RequestMessage) -> Optional[ResponseMessage]:
        """Route a request message to its handler."""
        handler = self._handlers.get(message.endpoint)
        if not handler:
            return ResponseMessage.create_response(
                source_node="router",
                correlation_id=message.message_id,
                data={"error": f"No handler for endpoint: {message.endpoint}"},
                status_code=404,
                error="Endpoint not found",
            )

        try:
            response = await handler(message)
            if response and isinstance(response, ResponseMessage):
                return response
            elif response:
                return ResponseMessage.create_response(
                    source_node="router",
                    correlation_id=message.message_id,
                    data=(
                        asdict(response) if hasattr(response, "__dict__") else {"result": response}
                    ),
                    status_code=200,
                )
            else:
                return ResponseMessage.create_response(
                    source_node="router",
                    correlation_id=message.message_id,
                    data={},
                    status_code=204,
                )
        except Exception as e:
            return ResponseMessage.create_response(
                source_node="router",
                correlation_id=message.message_id,
                data={"error": str(e)},
                status_code=500,
                error="Internal server error",
            )

    async def route_event(self, message: EventMessage) -> None:
        """Route an event message to all topic handlers."""
        handlers = self._topic_handlers.get(message.topic, [])
        for handler in handlers:
            try:
                await handler(message)
            except Exception:
                pass


class MessageValidator:
    """Validates messages according to protocol specifications."""

    @staticmethod
    def validate_request(message: RequestMessage) -> bool:
        """Validate a request message."""
        return bool(
            message.endpoint and message.method and message.source_node and message.message_id
        )

    @staticmethod
    def validate_response(message: ResponseMessage) -> bool:
        """Validate a response message."""
        return bool(
            message.correlation_id
            and message.status_code is not None
            and message.source_node
            and message.message_id
        )

    @staticmethod
    def validate_event(message: EventMessage) -> bool:
        """Validate an event message."""
        return bool(message.topic and message.source_node and message.message_id)
