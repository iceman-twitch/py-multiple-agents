"""QA Tester agent: writes the test suite, runs it, reports results."""

from __future__ import annotations

import asyncio
import sys

from ..core.agent import Agent
from ..core.message import Message, MessageType
from . import game_assets
from .base_skills import DEFAULT_SKILLS


class QATesterAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        await self.think("Design test cases for the Cavern Escape engine.")
        await self.use_skill(
            "write_file", "game_project/tests/test_game.py", game_assets.TEST_GAME_PY
        )

        # Actually run the suite in a subprocess against the generated game.
        game_dir = self.workspace.path("game_project")
        passed, report = await self._run_tests(str(game_dir))

        await self.use_skill(
            "write_file", "game_project/tests/test_report.txt", report
        )
        self.logger.info("QA result: %s", "PASSED" if passed else "FAILED")
        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": message.payload.get("task_type"),
             "artifacts": ["game_project/tests/test_game.py",
                           "game_project/tests/test_report.txt"],
             "passed": passed},
            reply_to=message.id,
        )

    async def _run_tests(self, game_dir: str) -> tuple[bool, str]:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v",
            cwd=game_dir,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await proc.communicate()
        text = out.decode(errors="replace")
        header = f"Return code: {proc.returncode}\n{'=' * 60}\n"
        return proc.returncode == 0, header + text
