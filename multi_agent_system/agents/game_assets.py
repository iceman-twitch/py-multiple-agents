"""Source templates for the collaboratively-built game.

These strings are the actual game source that the developer / QA / devops agents
write into the shared workspace. Keeping them here (rather than inline in each
agent) keeps the agent logic readable while still producing a real, runnable
game: "Cavern Escape", a pure-standard-library text adventure.
"""

WORLD_PY = '''"""World data for Cavern Escape: rooms, items and connections.

The world is a small directed graph of rooms. Each room has a description, a set
of exits (direction -> room id) and optional items the player can pick up.
"""

# Each room: description, exits, items available in the room.
ROOMS = {
    "entrance": {
        "desc": "You stand at the mouth of a damp cavern. Faint light leaks in "
                "from behind you, but the path ahead is dark.",
        "exits": {"north": "hall", "east": "alcove"},
        "items": ["torch"],
    },
    "alcove": {
        "desc": "A cramped alcove. Something metallic glints in the gravel.",
        "exits": {"west": "entrance"},
        "items": ["key"],
    },
    "hall": {
        "desc": "A long echoing hall. Water drips somewhere in the blackness.",
        "exits": {"south": "entrance", "north": "gate"},
        "items": [],
    },
    "gate": {
        "desc": "A rusted iron gate blocks the way out. It has a heavy keyhole.",
        "exits": {"south": "hall", "north": "exit"},
        "items": [],
        "locked": True,        # requires the key to pass north
    },
    "exit": {
        "desc": "Sunlight! You scramble out of the cavern and into the open air.",
        "exits": {},
        "items": [],
        "win": True,
    },
}

START_ROOM = "entrance"

# How many turns the torch lasts once lit; running out ends the game.
TORCH_TURNS = 30
'''


ENGINE_PY = '''"""Game engine for Cavern Escape: state and rules, no I/O.

Separating the rules from the interface (see main.py) keeps the logic testable:
the QA agent exercises this module directly without any console interaction.
"""

from dataclasses import dataclass, field
from typing import List, Optional

import world


@dataclass
class GameState:
    room: str = world.START_ROOM
    inventory: List[str] = field(default_factory=list)
    torch_lit: bool = False
    turns_remaining: int = world.TORCH_TURNS
    won: bool = False
    lost: bool = False
    message: str = ""


class Engine:
    """Pure game-logic engine. Call :meth:`command` to advance the game."""

    def __init__(self) -> None:
        self.state = GameState()

    # -- queries ------------------------------------------------------------
    def room_data(self) -> dict:
        return world.ROOMS[self.state.room]

    def describe(self) -> str:
        room = self.room_data()
        lines = [room["desc"]]
        if room.get("items"):
            lines.append("You see: " + ", ".join(room["items"]) + ".")
        exits = ", ".join(room["exits"].keys()) or "none"
        lines.append("Exits: " + exits + ".")
        if self.state.torch_lit:
            lines.append(f"(Torch light: {self.state.turns_remaining} turns left)")
        return "\\n".join(lines)

    # -- commands -----------------------------------------------------------
    def command(self, raw: str) -> str:
        """Process a single command and return the resulting message."""
        if self.state.won or self.state.lost:
            return "The game is over. Restart to play again."

        parts = raw.strip().lower().split()
        if not parts:
            return "Say something. Try: look, go north, take key, light torch, inventory."
        verb, arg = parts[0], (parts[1] if len(parts) > 1 else "")

        if verb in ("look", "l"):
            return self.describe()
        if verb in ("go", "move", "north", "south", "east", "west"):
            direction = verb if verb in ("north", "south", "east", "west") else arg
            return self._go(direction)
        if verb in ("take", "get", "grab"):
            return self._take(arg)
        if verb in ("light",):
            return self._light()
        if verb in ("inventory", "inv", "i"):
            return "You are carrying: " + (", ".join(self.state.inventory) or "nothing") + "."
        if verb in ("help", "?"):
            return "Commands: look, go <dir>, take <item>, light torch, inventory, quit."
        return f"You can't '{raw.strip()}'."

    def _tick(self) -> None:
        if self.state.torch_lit and not self.state.won:
            self.state.turns_remaining -= 1
            if self.state.turns_remaining <= 0:
                self.state.lost = True

    def _go(self, direction: str) -> str:
        room = self.room_data()
        exits = room["exits"]
        if direction not in exits:
            return f"You can't go {direction or '<nowhere>'} from here."
        target = exits[direction]
        target_data = world.ROOMS[target]
        # Locked gate: need the key to pass north into it (the exit).
        if room.get("locked") and direction == "north" and "key" not in self.state.inventory:
            return "The gate is locked. You need a key to open it."
        # Moving into darkness without a lit torch is dangerous.
        self.state.room = target
        self._tick()
        if self.state.lost:
            return "Your torch sputters out and darkness swallows you. You are lost. (GAME OVER)"
        if target_data.get("win"):
            self.state.won = True
            return self.describe() + "\\n\\nYOU ESCAPED! You win!"
        return self.describe()

    def _take(self, item: str) -> str:
        room = self.room_data()
        if item and item in room.get("items", []):
            room["items"].remove(item)
            self.state.inventory.append(item)
            return f"You take the {item}."
        return f"There is no '{item or '<nothing>'}' here to take."

    def _light(self) -> str:
        if "torch" not in self.state.inventory:
            return "You have no torch to light."
        if self.state.torch_lit:
            return "The torch is already lit."
        self.state.torch_lit = True
        return "The torch flares to life, pushing back the darkness."
'''


MAIN_PY = '''"""Cavern Escape - console front end.

Run with:  python main.py
"""

import sys

from engine import Engine

try:
    import audio
except Exception:  # audio is optional / a stub
    audio = None


BANNER = r"""
   ____                              _____
  / ___|__ ___   _____ _ __ _ __   | ____|___  ___ __ _ _ __   ___
 | |   / _` \\ \\ / / _ \\ '__| '_ \\  |  _| / __|/ __/ _` | '_ \\ / _ \\
 | |__| (_| |\\ V /  __/ |  | | | | | |___\\__ \\ (_| (_| | |_) |  __/
  \\____\\__,_| \\_/ \\___|_|  |_| |_| |_____|___/\\___\\__,_| .__/ \\___|
                                                       |_|
"""


def main() -> None:
    print(BANNER)
    print("Escape the cavern before your torch burns out. Type 'help' for commands.\\n")
    if audio:
        audio.play("intro")
    engine = Engine()
    print(engine.describe())
    while True:
        try:
            raw = input("\\n> ")
        except (EOFError, KeyboardInterrupt):
            print("\\nGoodbye!")
            return
        if raw.strip().lower() in ("quit", "exit", "q"):
            print("Goodbye!")
            return
        print(engine.command(raw))
        if engine.state.won:
            if audio:
                audio.play("victory")
            print("\\nThanks for playing!")
            return
        if engine.state.lost:
            if audio:
                audio.play("defeat")
            print("\\nBetter luck next time!")
            return


if __name__ == "__main__":
    sys.exit(main())
'''


AUDIO_PY = '''"""Audio module (stub).

The Sound/Music designer agent produced this as a stub so the game runs with no
audio dependencies. Swap the body of :func:`play` for a real backend (e.g.
``pygame.mixer``) and drop matching files in ./assets/ to enable sound.
"""

# Named cues the game triggers. In the stub we just print a caption so players
# on machines without audio still get feedback.
CUES = {
    "intro": "[music] a low, echoing drone...",
    "victory": "[sfx] triumphant fanfare!",
    "defeat": "[sfx] a mournful tone.",
}


def play(cue: str) -> None:
    caption = CUES.get(cue, f"[audio] {cue}")
    print(caption)
'''


TEST_GAME_PY = '''"""QA test suite for Cavern Escape (pure stdlib unittest)."""

import os
import sys
import unittest

# Ensure the game package directory is importable when run from anywhere.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import world  # noqa: E402
from engine import Engine  # noqa: E402


class TestWorld(unittest.TestCase):
    def test_start_room_exists(self):
        self.assertIn(world.START_ROOM, world.ROOMS)

    def test_all_exits_point_to_real_rooms(self):
        for name, room in world.ROOMS.items():
            for direction, target in room["exits"].items():
                self.assertIn(target, world.ROOMS,
                              f"{name}.{direction} -> missing {target}")

    def test_exit_is_reachable_in_principle(self):
        # There is a path entrance -> hall -> gate -> exit.
        self.assertIn("exit", world.ROOMS)
        self.assertTrue(world.ROOMS["exit"].get("win"))


class TestEngine(unittest.TestCase):
    def setUp(self):
        # Fresh engine; reset item lists which are module-level mutable state.
        import importlib
        importlib.reload(world)
        self.engine = Engine()

    def test_invalid_command_does_not_crash(self):
        out = self.engine.command("flibbertigibbet")
        self.assertIn("can't", out.lower())

    def test_full_winning_playthrough(self):
        e = self.engine
        e.command("take torch")
        e.command("light torch")
        e.command("go east")     # alcove
        e.command("take key")
        e.command("go west")     # entrance
        e.command("go north")    # hall
        e.command("go north")    # gate
        out = e.command("go north")  # exit (needs key)
        self.assertTrue(e.state.won, msg=out)

    def test_gate_locked_without_key(self):
        e = self.engine
        e.command("take torch")
        e.command("light torch")
        e.command("go north")    # hall
        e.command("go north")    # gate
        out = e.command("go north")  # try exit without key
        self.assertFalse(e.state.won)
        self.assertIn("locked", out.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
'''


def run_script(python_cmd: str = "python") -> str:
    return f'''@echo off
REM Auto-generated by the DevOps agent. Launches Cavern Escape.
cd /d "%~dp0"
{python_cmd} main.py
pause
'''


RUN_SH = '''#!/usr/bin/env bash
# Auto-generated by the DevOps agent. Launches Cavern Escape.
cd "$(dirname "$0")"
python3 main.py
'''
