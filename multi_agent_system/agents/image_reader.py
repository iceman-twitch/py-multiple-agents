"""Image Reading agent: extracts text from / describes images.

Demonstrates the vision side of the AIBackend interface. It tries OCR via
pytesseract when available, and otherwise defers to the backend's
``analyze_image`` (which cloud backends implement, and the stub answers
gracefully).
"""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from .base_skills import DEFAULT_SKILLS


class ImageReaderAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        image_path = message.payload.get("image_path", "")
        question = message.payload.get("question", "Describe this image.")

        text = self._ocr(image_path)
        if text is None:
            # Fall back to the AI backend's vision method.
            text = await self.backend.analyze_image(image_path, question)

        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": message.payload.get("task_type", "read_image"),
             "image_path": image_path, "result": text},
            reply_to=message.id,
        )

    @staticmethod
    def _ocr(image_path: str):
        try:
            import pytesseract
            from PIL import Image

            return pytesseract.image_to_string(Image.open(image_path))
        except Exception:  # noqa: BLE001 - OCR is optional
            return None
