"""Launch the 8-agent collaborative video-game build.

Run from the repository root:

    python -m multi_agent_system.examples.run_game_dev

or directly:

    python multi_agent_system/examples/run_game_dev.py

The orchestrator spawns the 8 agents defined in config/agents_config.json, the
Project Manager drives the design -> ... -> devops pipeline, and the result is a
runnable game under workspace/game_project/.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

# Make the project importable whether run as a module or a script.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from multi_agent_system.core.orchestrator import Orchestrator  # noqa: E402

CONFIG = Path(__file__).resolve().parents[1] / "config" / "agents_config.json"


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(name)-28s | %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quiet down the very chatty debug loggers.
    logging.getLogger("mas.workspace").setLevel(logging.INFO)


async def main() -> int:
    configure_logging()
    log = logging.getLogger("mas.example")

    # Workspace lives at <repo>/workspace so artifacts are easy to find.
    orch = Orchestrator(workspace_dir=ROOT / "workspace")
    orch.spawn_from_config(CONFIG)

    log.info("=" * 70)
    log.info("Starting collaborative game build with %d agents.", len(orch.agents))
    log.info("=" * 70)

    await orch.start()
    # Let the pipeline run to completion (system goes idle when done).
    await orch.wait_idle(quiet_period=1.5, timeout=120)
    await orch.stop()

    game_main = orch.workspace.path("game_project/main.py")
    log.info("=" * 70)
    if game_main.exists():
        log.info("SUCCESS: game built at %s", game_main)
        log.info("Play it with:  python %s", game_main)
        log.info("Total messages exchanged: %d", len(orch.message_log))
        return 0
    log.error("Build did not produce game_project/main.py")
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
