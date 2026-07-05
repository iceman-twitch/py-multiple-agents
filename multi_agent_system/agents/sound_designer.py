"""Sound/Music Designer agent: produces the audio module (a stub)."""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from . import game_assets
from .base_skills import DEFAULT_SKILLS


class SoundDesignerAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        # Ask the backend to describe an audio direction (recorded in the log).
        await self.think(
            "Describe an audio direction for a tense cavern-escape text game: "
            "intro drone, victory fanfare, defeat tone."
        )
        path = await self.use_skill("write_file", "game_project/audio.py", game_assets.AUDIO_PY)
        # Also drop an assets folder placeholder so packaging has a home for real audio.
        await self.use_skill(
            "write_file", "game_project/assets/README.txt",
            "Drop real audio files here and wire them up in audio.py.\n",
        )
        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": message.payload.get("task_type"),
             "artifacts": ["game_project/audio.py", "game_project/assets/README.txt"],
             "path": path},
            reply_to=message.id,
        )
