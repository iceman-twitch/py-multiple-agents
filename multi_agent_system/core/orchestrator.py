"""The Orchestrator: manages agents, routes messages, owns the workspace.

Responsibilities
----------------
* **Lifecycle** – start / stop / monitor every agent.
* **Routing** – deliver messages to the addressed agent, or fan out broadcasts.
* **Workspace** – own the single shared :class:`~core.workspace.Workspace`.
* **State** – keep a project board (task assignments, progress, log).
* **Spawning** – build agents dynamically from a JSON/YAML configuration.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .agent import Agent
from .ai_backend import AIBackend, create_backend
from .message import Message, MessageType
from .workspace import Workspace

logger = logging.getLogger("mas.orchestrator")


class Orchestrator:
    """Coordinates a fleet of agents working on a shared project."""

    def __init__(self, workspace_dir: str | Path = "workspace") -> None:
        self.workspace = Workspace(workspace_dir)
        self.agents: Dict[str, Agent] = {}
        self._name_index: Dict[str, str] = {}  # name -> id
        self._backends: Dict[str, AIBackend] = {}  # shared backend pool
        self.message_log: List[Message] = []
        # Number of agents currently executing handle_message(); used together
        # with mailbox sizes to decide when the whole system is truly idle.
        self.busy = 0
        self._running = False
        self._tasks: List[asyncio.Task] = []

    # ------------------------------------------------------------------
    # Registration & backend management
    # ------------------------------------------------------------------
    def get_backend(self, config: Optional[Dict[str, Any]]) -> AIBackend:
        """Return a backend for ``config``, sharing by a ``shared`` key.

        If the backend config contains ``"shared": "<name>"`` the same backend
        instance is reused across every agent that references that name.
        """
        config = dict(config or {})
        shared = config.pop("shared", None)
        if shared and shared in self._backends:
            return self._backends[shared]
        backend = create_backend(config)
        if shared:
            self._backends[shared] = backend
        return backend

    def register(self, agent: Agent) -> Agent:
        if agent.name in self._name_index:
            raise ValueError(f"Duplicate agent name: {agent.name}")
        agent.bind(self, self.workspace)
        self.agents[agent.id] = agent
        self._name_index[agent.name] = agent.id
        logger.info("Registered %s [%s] skills=%s", agent.name, agent.id, agent.skill_names)
        return agent

    def resolve(self, ident: str) -> Optional[Agent]:
        """Resolve an agent by id or by name."""
        if ident in self.agents:
            return self.agents[ident]
        if ident in self._name_index:
            return self.agents[self._name_index[ident]]
        return None

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------
    async def route(self, message: Message) -> None:
        """Route a single message to its recipient(s)."""
        self.message_log.append(message)
        logger.info(
            "ROUTE #%s %s -> %s [%s]",
            message.id,
            self._label(message.sender),
            message.to if message.to == "broadcast" else self._label(message.to),
            message.type.value,
        )
        if message.to == "broadcast":
            for agent in self.agents.values():
                if agent.id != message.sender:
                    await agent.deliver(message)
            return
        target = self.resolve(message.to)
        if target is None:
            logger.warning("No agent found for recipient '%s' (dropping #%s)",
                           message.to, message.id)
            return
        await target.deliver(message)

    async def send(self, to: str, mtype: MessageType | str, payload: Dict[str, Any],
                   sender: str = "orchestrator") -> None:
        """Inject a message into the system from the orchestrator itself."""
        target = self.resolve(to) if to != "broadcast" else None
        to_id = target.id if target else to
        await self.route(Message(sender=sender, to=to_id, type=MessageType(mtype),
                                 payload=payload))

    def _label(self, ident: str) -> str:
        agent = self.resolve(ident)
        return agent.name if agent else ident

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    async def start(self) -> None:
        self._running = True
        logger.info("Starting %d agents...", len(self.agents))
        self._tasks = [agent.start() for agent in self.agents.values()]

    async def stop(self) -> None:
        logger.info("Stopping agents...")
        await asyncio.gather(*(a.stop() for a in self.agents.values()),
                             return_exceptions=True)
        self._running = False
        self.workspace.set_state("message_count", len(self.message_log))
        self.workspace.save_state()

    async def wait_idle(self, quiet_period: float = 1.0, timeout: float = 120.0) -> None:
        """Block until all mailboxes have been empty for ``quiet_period`` sec.

        This is how the demo detects that the collaborative workflow has settled
        (no more messages in flight) and it is safe to shut down.
        """
        # Give agents' on_start hooks a moment to inject the first messages so
        # we don't mistake the pre-launch lull for completion. `busy` (agents
        # currently inside handle_message) is counted alongside mailbox sizes so
        # a long-running handler -- e.g. QA launching a test subprocess -- keeps
        # the system "active" even when no message is queued.
        await asyncio.sleep(0.3)
        start = time.time()
        idle_since: Optional[float] = None
        while time.time() - start < timeout:
            total_pending = sum(a.mailbox.qsize() for a in self.agents.values())
            total_pending += self.busy
            if total_pending == 0:
                idle_since = idle_since or time.time()
                if time.time() - idle_since >= quiet_period:
                    logger.info("System idle; workflow complete.")
                    return
            else:
                idle_since = None
            await asyncio.sleep(0.1)
        logger.warning("wait_idle timed out after %.0fs", timeout)

    # ------------------------------------------------------------------
    # Configuration-driven spawning
    # ------------------------------------------------------------------
    def load_config(self, path: str | Path) -> Dict[str, Any]:
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        if path.suffix in (".yaml", ".yml"):
            import yaml  # optional dependency

            return yaml.safe_load(text)
        return json.loads(text)

    def spawn_from_config(self, config: Dict[str, Any] | str | Path) -> List[Agent]:
        """Instantiate and register agents described by a config dict/file.

        Each agent entry looks like::

            {
              "name": "Backend Developer",
              "role": "Implements game logic",
              "class": "agents.developer.DeveloperAgent",
              "backend": {"type": "stub"},
              "config": {"specialty": "backend"}
            }

        The ``class`` is imported dynamically, so new agent types require no
        changes to the core framework.
        """
        if isinstance(config, (str, Path)):
            config = self.load_config(config)

        spawned: List[Agent] = []
        for entry in config.get("agents", []):
            agent = self._build_agent(entry)
            self.register(agent)
            spawned.append(agent)
            # Seed any initial tasks onto the workspace board.
            for task in entry.get("initial_tasks", []):
                self.workspace.state.setdefault("initial_tasks", []).append(
                    {"agent": agent.name, "task": task}
                )
        return spawned

    def _build_agent(self, entry: Dict[str, Any]) -> Agent:
        cls = self._import_class(entry.get("class", "core.agent.Agent"))
        backend = self.get_backend(entry.get("backend"))
        return cls(
            name=entry["name"],
            role=entry.get("role", ""),
            agent_id=entry.get("id"),
            backend=backend,
            config=entry.get("config", {}),
        )

    @staticmethod
    def _import_class(dotted: str):
        """Import ``pkg.module.ClassName`` supporting the project layout."""
        module_name, _, cls_name = dotted.rpartition(".")
        # Allow both "agents.developer" and "multi_agent_system.agents.developer".
        candidates = [module_name, f"multi_agent_system.{module_name}"]
        last_exc: Optional[Exception] = None
        for name in candidates:
            try:
                module = importlib.import_module(name)
                return getattr(module, cls_name)
            except (ImportError, AttributeError) as exc:  # try next candidate
                last_exc = exc
        raise ImportError(f"Cannot import agent class '{dotted}': {last_exc}")
