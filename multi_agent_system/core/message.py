"""Message schema used for all inter-agent communication.

Every piece of communication in the system is a :class:`Message`. Messages are
placed on an agent's mailbox (an ``asyncio.Queue``) by the orchestrator, which
is responsible for routing them based on the ``to`` field.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, Optional


class MessageType(str, Enum):
    """The kind of message being sent between agents."""

    TASK = "task"            # A unit of work assigned to an agent.
    QUESTION = "question"    # A request for information / clarification.
    RESPONSE = "response"    # A reply to a question.
    STATUS = "status"        # A progress / lifecycle update.
    ARTIFACT = "artifact"    # Notification that an artifact was produced.


# A process-wide monotonically increasing counter used to give each message a
# stable, human-readable identifier (useful when reading logs).
_counter = itertools.count(1)


@dataclass
class Message:
    """A single message exchanged between agents.

    Attributes
    ----------
    sender:
        The ``agent_id`` of the sender. Serialized as ``from`` to match the
        schema in the specification (``from`` is a reserved keyword in Python).
    to:
        The ``agent_id`` of the recipient, or the literal string ``"broadcast"``
        to deliver the message to every agent except the sender.
    type:
        One of :class:`MessageType`.
    payload:
        Arbitrary JSON-serialisable dictionary carrying the message content.
    timestamp:
        Unix epoch seconds at creation time.
    id:
        A monotonically increasing message identifier.
    reply_to:
        Optional id of the message this one responds to (for question/response
        correlation).
    """

    sender: str
    to: str
    type: MessageType
    payload: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    id: int = field(default_factory=lambda: next(_counter))
    reply_to: Optional[int] = None

    def __post_init__(self) -> None:
        # Allow callers to pass a plain string for `type` and coerce it.
        if not isinstance(self.type, MessageType):
            self.type = MessageType(self.type)

    # ------------------------------------------------------------------
    # Serialisation helpers
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return the wire-format dictionary described in the specification."""
        data = asdict(self)
        # Rename `sender` -> `from` to match the documented schema.
        data["from"] = data.pop("sender")
        data["type"] = self.type.value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Message":
        """Reconstruct a :class:`Message` from its dictionary form."""
        data = dict(data)
        sender = data.pop("from", None) or data.pop("sender")
        return cls(
            sender=sender,
            to=data["to"],
            type=MessageType(data["type"]),
            payload=data.get("payload", {}),
            timestamp=data.get("timestamp", time.time()),
            id=data.get("id", next(_counter)),
            reply_to=data.get("reply_to"),
        )

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return (
            f"Message(#{self.id} {self.sender} -> {self.to} "
            f"[{self.type.value}])"
        )
