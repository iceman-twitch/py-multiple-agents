"""Project Manager agent.

The PM owns the overall workflow. It breaks the "build a video game" goal into a
pipeline of stages, assigns each stage to the responsible specialist, waits for
the artifact, records progress on the shared board, and moves to the next stage.
When the pipeline completes it writes a final project summary.
"""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from .base_skills import DEFAULT_SKILLS


class ProjectManagerAgent(Agent):
    """Coordinates the 8-agent game-development pipeline."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)
        # Ordered pipeline: (assignee name, task type, description).
        self.pipeline = [
            ("Game Designer", "design", "Write the game design document."),
            ("Architect", "architecture", "Produce the technical architecture."),
            ("Backend Developer", "backend", "Implement engine + world modules."),
            ("Frontend Developer", "frontend", "Implement the UI / main entry point."),
            ("Sound Designer", "sound", "Create the audio module (stub)."),
            ("QA Tester", "qa", "Write and run the test suite."),
            ("DevOps", "devops", "Write README, run scripts, and package."),
        ]
        self.stage = 0
        self.completed: list[str] = []

    async def on_start(self) -> None:
        # Publish a project brief everyone can see, then kick off stage 0.
        brief = (
            "PROJECT: Build 'Cavern Escape', a small but complete playable game.\n"
            "Pipeline: design -> architecture -> backend -> frontend -> sound "
            "-> qa -> devops. Each agent stores artifacts in the shared "
            "workspace and reports back to the Project Manager."
        )
        await self.use_skill("write_file", "game_project/PLAN.md", brief)
        self.workspace.set_state("pipeline", [p[1] for p in self.pipeline])
        self.workspace.set_state("progress", {})
        self.logger.info("Kicking off project pipeline.")
        await self._dispatch_stage()

    async def _dispatch_stage(self) -> None:
        if self.stage >= len(self.pipeline):
            await self._finish()
            return
        assignee, task_type, desc = self.pipeline[self.stage]
        self.logger.info("Stage %d -> %s: %s", self.stage + 1, assignee, desc)
        progress = self.workspace.get_state("progress", {})
        progress[task_type] = "assigned"
        self.workspace.set_state("progress", progress)
        await self.send(
            assignee,
            MessageType.TASK,
            {"task_type": task_type, "description": desc, "stage": self.stage + 1},
        )

    async def handle_message(self, message: Message) -> None:
        if message.type == MessageType.RESPONSE:
            task_type = message.payload.get("task_type", "?")
            artifacts = message.payload.get("artifacts", [])
            self.completed.append(task_type)
            progress = self.workspace.get_state("progress", {})
            progress[task_type] = "done"
            self.workspace.set_state("progress", progress)
            self.logger.info(
                "Stage complete: %s (artifacts: %s)", task_type, artifacts
            )
            self.stage += 1
            await self._dispatch_stage()
        elif message.type == MessageType.QUESTION:
            # Answer specialist questions using the AI backend.
            answer = await self.think(
                f"As project manager, answer this question briefly: "
                f"{message.payload.get('question')}"
            )
            await self.send(message.sender, MessageType.RESPONSE,
                            {"answer": answer}, reply_to=message.id)
        else:
            await super().handle_message(message)

    async def _finish(self) -> None:
        summary = (
            "# Cavern Escape - Build Report\n\n"
            "All pipeline stages completed by the agent team:\n\n"
            + "\n".join(f"- [x] {stage}" for stage in self.completed)
            + "\n\nArtifacts in `game_project/`:\n"
            + "\n".join(f"- {f}" for f in self.workspace.list_files("game_project"))
            + "\n\nRun the game with `python game_project/main.py` "
            "or `game_project/run.bat`.\n"
        )
        await self.use_skill("write_file", "game_project/BUILD_REPORT.md", summary)
        self.workspace.set_state("status", "complete")
        self.logger.info("PROJECT COMPLETE. Build report written.")
        # Let everyone know we're done.
        await self.send("broadcast", MessageType.STATUS,
                        {"status": "project_complete"})
