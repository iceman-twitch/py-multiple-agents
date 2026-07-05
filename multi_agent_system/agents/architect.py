"""Architect agent: high-level system design and technology choices."""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from .base_skills import DEFAULT_SKILLS


class ArchitectAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        rationale = await self.think(
            "Recommend an architecture for a small Python text adventure with "
            "clean separation between game rules and I/O. Keep it stdlib-only."
        )
        doc = (
            "# Cavern Escape - Architecture\n\n"
            + rationale + "\n\n"
            "## Modules\n"
            "- `world.py` - static room/item data (the world graph).\n"
            "- `engine.py` - pure game logic and state (no I/O, fully testable).\n"
            "- `main.py` - console front-end / input loop.\n"
            "- `audio.py` - audio cue stub (optional).\n"
            "- `tests/test_game.py` - QA test suite.\n\n"
            "## Technology\n"
            "Python 3.10+, standard library only. No external dependencies so it "
            "runs anywhere. The rules/I-O split lets QA test `engine.py` directly.\n"
        )
        path = await self.use_skill("write_file", "game_project/architecture.md", doc)
        await self.use_skill("record_decision", "tech_stack", "Python stdlib only")
        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": message.payload.get("task_type"),
             "artifacts": ["game_project/architecture.md"], "path": path},
            reply_to=message.id,
        )
