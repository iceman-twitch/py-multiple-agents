"""Base :class:`Agent` class.

An agent is an autonomous unit with:

* a unique id, human name and role description,
* a mailbox (``asyncio.Queue``) it reads messages from,
* a set of *skills* (plain callables) it can invoke,
* an :class:`~core.ai_backend.AIBackend` used for "intelligent" reasoning,
* a :meth:`run` coroutine that processes messages until stopped.

Concrete agents subclass this and override :meth:`handle_message` (and usually
register skills). The base class provides the plumbing: mailbox handling,
message sending via the orchestrator, logging, and a convenience
:meth:`think` wrapper around the AI backend.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Callable, Dict, List, Optional, TYPE_CHECKING

from .ai_backend import AIBackend, StubBackend
from .message import Message, MessageType

if TYPE_CHECKING:  # avoid a runtime circular import
    from .orchestrator import Orchestrator
    from .workspace import Workspace


class Agent:
    """Base class for all agents."""

    def __init__(
        self,
        name: str,
        role: str,
        agent_id: Optional[str] = None,
        backend: Optional[AIBackend] = None,
        skills: Optional[Dict[str, Callable[..., Any]]] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.id = agent_id or f"{name.lower().replace(' ', '_')}-{uuid.uuid4().hex[:6]}"
        self.name = name
        self.role = role
        self.backend: AIBackend = backend or StubBackend()
        self.skills: Dict[str, Callable[..., Any]] = dict(skills or {})
        self.config: Dict[str, Any] = dict(config or {})

        self.mailbox: "asyncio.Queue[Message]" = asyncio.Queue()
        self.orchestrator: Optional["Orchestrator"] = None
        self.workspace: Optional["Workspace"] = None

        self._running = False
        self._task: Optional[asyncio.Task] = None
        self.logger = logging.getLogger(f"mas.agent.{self.name}")

    # ------------------------------------------------------------------
    # Wiring (called by the orchestrator when the agent is registered)
    # ------------------------------------------------------------------
    def bind(self, orchestrator: "Orchestrator", workspace: "Workspace") -> None:
        self.orchestrator = orchestrator
        self.workspace = workspace

    def register_skill(self, name: str, func: Callable[..., Any]) -> None:
        self.skills[name] = func

    async def use_skill(self, name: str, *args: Any, **kwargs: Any) -> Any:
        """Invoke a registered skill, awaiting it if it is a coroutine."""
        if name not in self.skills:
            raise KeyError(f"Agent '{self.name}' has no skill '{name}'.")
        result = self.skills[name](self, *args, **kwargs)
        if asyncio.iscoroutine(result):
            result = await result
        return result

    # ------------------------------------------------------------------
    # Messaging
    # ------------------------------------------------------------------
    async def send(
        self,
        to: str,
        mtype: MessageType | str,
        payload: Dict[str, Any],
        reply_to: Optional[int] = None,
    ) -> None:
        """Send a message to another agent (or ``"broadcast"``)."""
        if self.orchestrator is None:
            raise RuntimeError(f"Agent '{self.name}' is not bound to an orchestrator.")
        msg = Message(
            sender=self.id,
            to=to,
            type=MessageType(mtype),
            payload=payload,
            reply_to=reply_to,
        )
        await self.orchestrator.route(msg)

    async def deliver(self, message: Message) -> None:
        """Called by the orchestrator to place a message in this mailbox."""
        await self.mailbox.put(message)

    # ------------------------------------------------------------------
    # AI convenience
    # ------------------------------------------------------------------
    async def think(self, prompt: str, extra_context: Optional[Dict[str, Any]] = None) -> str:
        """Ask the configured AI backend to reason / generate content."""
        context = {"agent": self.name, "role": self.role}
        if extra_context:
            context.update(extra_context)
        self.logger.debug("think(): %s", prompt[:120].replace("\n", " "))
        return await self.backend.generate(prompt, context)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    async def run(self) -> None:
        """Continuously process incoming messages until stopped."""
        self._running = True
        self.logger.info("%s (%s) online.", self.name, self.role)
        await self.on_start()
        try:
            while self._running:
                try:
                    message = await asyncio.wait_for(self.mailbox.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                if message.payload.get("__shutdown__"):
                    break
                if self.orchestrator is not None:
                    self.orchestrator.busy += 1
                try:
                    await self.handle_message(message)
                except Exception:  # noqa: BLE001 - keep the agent alive
                    self.logger.exception("Error handling %s", message)
                finally:
                    if self.orchestrator is not None:
                        self.orchestrator.busy -= 1
                    self.mailbox.task_done()
        finally:
            self._running = False
            await self.on_stop()
            self.logger.info("%s offline.", self.name)

    def start(self) -> asyncio.Task:
        self._task = asyncio.create_task(self.run(), name=f"agent:{self.name}")
        return self._task

    async def stop(self) -> None:
        self._running = False
        # Nudge the mailbox so a blocked `get` wakes promptly.
        await self.mailbox.put(
            Message(sender="system", to=self.id, type=MessageType.STATUS,
                    payload={"__shutdown__": True})
        )
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except asyncio.TimeoutError:
                self._task.cancel()

    # ------------------------------------------------------------------
    # Overridable hooks
    # ------------------------------------------------------------------
    async def on_start(self) -> None:
        """Optional hook run once when the agent comes online."""

    async def on_stop(self) -> None:
        """Optional hook run once when the agent shuts down."""

    async def handle_message(self, message: Message) -> None:
        """Process a single message. Subclasses should override this.

        The default implementation simply logs the message and, for tasks,
        replies with an acknowledgement produced by the AI backend.
        """
        self.logger.info("received %s from %s", message.type.value, message.sender)
        if message.type == MessageType.TASK:
            result = await self.think(
                f"You are {self.role}. Handle this task: {message.payload}"
            )
            await self.send(
                message.sender,
                MessageType.RESPONSE,
                {"result": result, "task": message.payload},
                reply_to=message.id,
            )

    # Convenience list of skill names (used by orchestrator logging/config).
    @property
    def skill_names(self) -> List[str]:
        return sorted(self.skills.keys())

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"<{self.__class__.__name__} {self.name} ({self.id})>"
