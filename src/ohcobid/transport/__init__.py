"""传输层：可插拔的 Agent 间通信后端。"""

from .base import (
    MalformedMessage,
    Message,
    MessageKind,
    SendResult,
    Transport,
    TransportClosed,
    TransportError,
    TransportStats,
    TransportTimeout,
)
from .loopback import LoopbackNetwork, LoopbackTransport

__all__ = [
    "MalformedMessage",
    "Message",
    "MessageKind",
    "SendResult",
    "Transport",
    "TransportClosed",
    "TransportError",
    "TransportStats",
    "TransportTimeout",
    "LoopbackNetwork",
    "LoopbackTransport",
]
