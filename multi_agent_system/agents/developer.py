"""Software Developer agent.

A single reusable agent covers both the Backend and Frontend roles; which set of
modules it writes is driven by the ``specialty`` config key ("backend" or
"frontend"). This demonstrates configuring behaviour without new classes.

It is also a general-purpose developer: for any other task type it falls back to
asking the AI backend to generate code and writing it to the workspace.
"""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from . import game_assets
from .base_skills import DEFAULT_SKILLS


class DeveloperAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)
        self.specialty = self.config.get("specialty", "backend")

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        task_type = message.payload.get("task_type", self.specialty)
        # Use the AI backend to "reason" about the implementation (logged), then
        # commit the concrete, known-good module templates so the game runs.
        await self.think(
            f"Outline the implementation for the {task_type} of a Python text "
            f"adventure, then write clean, working code."
        )

        if task_type == "backend":
            artifacts = [
                await self.use_skill("write_file", "game_project/world.py", game_assets.WORLD_PY),
                await self.use_skill("write_file", "game_project/engine.py", game_assets.ENGINE_PY),
            ]
            rel = ["game_project/world.py", "game_project/engine.py"]
        elif task_type == "frontend":
            artifacts = [
                await self.use_skill("write_file", "game_project/main.py", game_assets.MAIN_PY),
            ]
            rel = ["game_project/main.py"]
        else:
            # Generic path: generate code via the backend for an arbitrary task.
            code = await self.think(
                f"Write a Python module fulfilling: {message.payload.get('description')}"
            )
            fname = f"game_project/{task_type}.py"
            artifacts = [await self.use_skill("write_file", fname, code)]
            rel = [fname]

        self.logger.info("%s implemented %s", self.name, rel)
        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": task_type, "artifacts": rel, "paths": artifacts},
            reply_to=message.id,
        )
