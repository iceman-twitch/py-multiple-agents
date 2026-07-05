"""Core framework package for the multi-agent system."""

from .message import Message, MessageType
from .ai_backend import (
    AIBackend,
    StubBackend,
    OpenAIBackend,
    ClaudeBackend,
    LocalModelBackend,
    create_backend,
)
from .workspace import Workspace
from .agent import Agent
from .orchestrator import Orchestrator

__all__ = [
    "Message",
    "MessageType",
    "AIBackend",
    "StubBackend",
    "OpenAIBackend",
    "ClaudeBackend",
    "LocalModelBackend",
    "create_backend",
    "Workspace",
    "Agent",
    "Orchestrator",
]
