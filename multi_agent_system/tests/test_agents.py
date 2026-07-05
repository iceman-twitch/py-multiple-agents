"""Tests for agents, messaging, backends and the workspace."""

import asyncio
import tempfile
import unittest
from pathlib import Path

from multi_agent_system.core.agent import Agent
from multi_agent_system.core.ai_backend import StubBackend, create_backend
from multi_agent_system.core.message import Message, MessageType
from multi_agent_system.core.orchestrator import Orchestrator
from multi_agent_system.core.workspace import Workspace


class TestMessage(unittest.TestCase):
    def test_roundtrip(self):
        m = Message(sender="a", to="b", type=MessageType.TASK, payload={"x": 1})
        d = m.to_dict()
        self.assertEqual(d["from"], "a")
        self.assertEqual(d["type"], "task")
        m2 = Message.from_dict(d)
        self.assertEqual(m2.sender, "a")
        self.assertEqual(m2.type, MessageType.TASK)


class TestBackends(unittest.TestCase):
    def test_stub_generates(self):
        out = asyncio.run(StubBackend().generate("write a game design document"))
        self.assertIn("Cavern Escape", out)

    def test_factory_falls_back_to_stub(self):
        # Unknown type and missing key both fall back gracefully.
        self.assertIsInstance(create_backend({"type": "does-not-exist"}), StubBackend)
        b = create_backend({"type": "openai"})  # no API key present
        self.assertIsInstance(b, StubBackend)


class TestWorkspace(unittest.TestCase):
    def test_sandbox(self):
        with tempfile.TemporaryDirectory() as d:
            ws = Workspace(d)
            ws.write_file("sub/a.txt", "hi")
            self.assertEqual(ws.read_file("sub/a.txt"), "hi")
            self.assertIn("sub/a.txt", ws.list_files())
            with self.assertRaises(ValueError):
                ws.write_file("../escape.txt", "nope")


class _Echo(Agent):
    async def handle_message(self, message: Message) -> None:
        if message.type == MessageType.TASK:
            await self.send(message.sender, MessageType.RESPONSE,
                            {"echo": message.payload}, reply_to=message.id)


class TestMessaging(unittest.TestCase):
    def test_two_agents_exchange(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as d:
                orch = Orchestrator(d)
                a = orch.register(_Echo("A", "sender", backend=StubBackend()))
                b = orch.register(_Echo("B", "responder", backend=StubBackend()))
                await orch.start()
                await a.send(b.id, MessageType.TASK, {"ping": 1})
                await orch.wait_idle(quiet_period=0.3, timeout=5)
                await orch.stop()
                # A should have received a RESPONSE echoing the payload.
                responses = [m for m in orch.message_log
                             if m.type == MessageType.RESPONSE]
                self.assertTrue(responses)
                self.assertEqual(responses[0].payload["echo"], {"ping": 1})

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main(verbosity=2)
