"""Game Designer agent: produces the game design document."""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from .base_skills import DEFAULT_SKILLS


class GameDesignerAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        # Consult the AI backend for the creative concept.
        concept = await self.think(
            "Write a concise game design document for a small text adventure "
            "titled 'Cavern Escape'. Cover concept, core loop, win/lose "
            "conditions and controls."
        )
        doc = (
            "# Cavern Escape - Game Design Document\n\n"
            "## Concept\n" + concept + "\n\n"
            "## Core Loop\n"
            "Read the current room -> choose an action (move, take, light) -> "
            "the world state updates -> repeat.\n\n"
            "## Objective\n"
            "Find the torch and the key, then escape through the locked gate "
            "before the torch burns out.\n\n"
            "## Controls\n"
            "`look`, `go <direction>`, `take <item>`, `light torch`, "
            "`inventory`, `quit`.\n\n"
            "## Win / Lose\n"
            "- **Win:** reach the `exit` room with the key.\n"
            "- **Lose:** the torch burns out before you escape.\n"
        )
        path = await self.use_skill("write_file", "game_project/design.md", doc)
        await self.use_skill("record_decision", "genre", "text adventure")
        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": message.payload.get("task_type"),
             "artifacts": ["game_project/design.md"], "path": path},
            reply_to=message.id,
        )
