"""End-to-end test of the orchestrator running the full game pipeline."""

import asyncio
import tempfile
import unittest
from pathlib import Path

from multi_agent_system.core.orchestrator import Orchestrator

CONFIG = Path(__file__).resolve().parents[1] / "config" / "agents_config.json"


class TestOrchestrator(unittest.TestCase):
    def test_config_spawns_eight_agents(self):
        with tempfile.TemporaryDirectory() as d:
            orch = Orchestrator(d)
            agents = orch.spawn_from_config(CONFIG)
            self.assertEqual(len(agents), 8)
            self.assertIsNotNone(orch.resolve("Project Manager"))

    def test_full_game_build(self):
        # Collect assertions inside the coroutine, before the temp workspace is
        # torn down by the TemporaryDirectory context manager.
        async def scenario():
            with tempfile.TemporaryDirectory() as d:
                orch = Orchestrator(d)
                orch.spawn_from_config(CONFIG)
                await orch.start()
                await orch.wait_idle(quiet_period=1.0, timeout=60)
                await orch.stop()
                return orch.workspace.list_files("game_project"), \
                    orch.workspace.get_state("status")

        files, status = asyncio.run(scenario())
        # Core game files must all have been produced by the agents.
        for expected in ("game_project/main.py", "game_project/engine.py",
                         "game_project/world.py", "game_project/README.md"):
            self.assertIn(expected, files, msg=f"missing {expected}")
        self.assertEqual(status, "complete")


if __name__ == "__main__":
    unittest.main(verbosity=2)
