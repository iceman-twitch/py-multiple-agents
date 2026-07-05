"""Common skills shared by many agents.

A *skill* is just a callable whose first argument is the owning agent. Agents
register skills by name and invoke them through :meth:`Agent.use_skill`. Keeping
skills as free functions (rather than methods) makes them trivially reusable and
composable across different agent types.
"""

from __future__ import annotations

import logging
from typing import Any, List

logger = logging.getLogger("mas.skills")


def read_file(agent, relative: str) -> str:
    """Read a file from the shared workspace."""
    return agent.workspace.read_file(relative)


def write_file(agent, relative: str, content: str) -> str:
    """Write a file to the shared workspace and return its path as a string."""
    path = agent.workspace.write_file(relative, content)
    agent.logger.info("wrote artifact %s (%d bytes)", relative, len(content))
    return str(path)


def list_files(agent, subdir: str = ".") -> List[str]:
    """List files currently present in the workspace."""
    return agent.workspace.list_files(subdir)


def append_log(agent, relative: str, line: str) -> str:
    """Append a single line to a log file in the workspace."""
    path = agent.workspace.append_file(relative, line.rstrip("\n") + "\n")
    return str(path)


def record_decision(agent, key: str, value: Any) -> None:
    """Record a decision / fact in the shared project state."""
    decisions = agent.workspace.get_state("decisions", {})
    decisions[key] = value
    agent.workspace.set_state("decisions", decisions)


# The default skill set installed on every agent unless overridden.
DEFAULT_SKILLS = {
    "read_file": read_file,
    "write_file": write_file,
    "list_files": list_files,
    "append_log": append_log,
    "record_decision": record_decision,
}
