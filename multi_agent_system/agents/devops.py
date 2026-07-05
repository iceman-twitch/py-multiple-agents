"""DevOps / Documentation agent: README, run scripts, packaging."""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from . import game_assets
from .base_skills import DEFAULT_SKILLS


class DevOpsAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        blurb = await self.think(
            "Write a short, friendly README intro for 'Cavern Escape', a Python "
            "text-adventure built by a team of AI agents."
        )
        files = self.workspace.list_files("game_project")
        readme = (
            "# Cavern Escape\n\n"
            + blurb + "\n\n"
            "## How to play\n\n"
            "```bash\n"
            "cd game_project\n"
            "python main.py\n"
            "```\n\n"
            "Windows users can double-click `run.bat`.\n\n"
            "### Commands\n"
            "`look`, `go <direction>`, `take <item>`, `light torch`, "
            "`inventory`, `help`, `quit`.\n\n"
            "### Goal\n"
            "Grab the torch and the key, then escape through the gate before "
            "your torch burns out.\n\n"
            "## Running the tests\n\n"
            "```bash\n"
            "cd game_project\n"
            "python -m unittest discover -s tests -v\n"
            "```\n\n"
            "## Project files\n"
            + "\n".join(f"- `{f}`" for f in files) + "\n\n"
            "---\n"
            "*Built autonomously by an 8-agent multi-agent system.*\n"
        )
        await self.use_skill("write_file", "game_project/README.md", readme)
        await self.use_skill("write_file", "game_project/run.bat", game_assets.run_script())
        await self.use_skill("write_file", "game_project/run.sh", game_assets.RUN_SH)
        self.workspace.make_executable("game_project/run.sh")

        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": message.payload.get("task_type"),
             "artifacts": ["game_project/README.md", "game_project/run.bat",
                           "game_project/run.sh"]},
            reply_to=message.id,
        )
