# Multi-Agent System

An extensible, asyncio-based **multi-agent orchestration framework** in Python
3.10+. Create custom agents for any domain, give each one a pluggable AI backend
(cloud API, local model, or a deterministic stub), and let the orchestrator
coordinate them to complete complex tasks collaboratively.

The included example has **8 developer agents build a complete, playable video
game** ("Cavern Escape", a text adventure) fully autonomously — with **no API
keys or model downloads required**, thanks to the offline stub backend.

---

## Table of contents
- [Quick start](#quick-start)
- [Architecture](#architecture)
- [Message flow](#message-flow)
- [The video-game example](#the-video-game-example)
- [AI backends](#ai-backends)
- [Writing a custom agent](#writing-a-custom-agent)
- [Configuration](#configuration)
- [Project layout](#project-layout)
- [Testing](#testing)

---

## Quick start

### Windows (batch files)
```bat
cd multi_agent_system
setup_venv.bat        REM creates ..\venv and installs requirements
run_example.bat       REM runs the 8-agent game build
```

### Any platform (manual)
```bash
python -m venv venv
# Windows:  venv\Scripts\activate
# Unix:     source venv/bin/activate
pip install -r multi_agent_system/requirements.txt   # PyYAML only; rest optional

python -m multi_agent_system.examples.run_game_dev
```

When it finishes, play the game the agents built:
```bash
python workspace/game_project/main.py
```

> The base framework and the demo need **only the standard library**. PyYAML is
> only required for YAML config files; all AI SDKs are optional extras.

---

## Architecture

```
+-------------------------------------------------------------+
|                        Orchestrator                         |
|  - lifecycle (start/stop/monitor)   - message routing       |
|  - shared Workspace (files+state)   - spawn from config     |
+----------------+--------------------------+-----------------+
                 |  routes Messages         |
        +--------v--------+        +---------v--------+
        |     Agent A     |  ....  |     Agent N      |
        |  mailbox (Queue)|        |  mailbox (Queue) |
        |  skills{}       |        |  skills{}        |
        |  AIBackend  ----+---+    |  AIBackend       |
        +-----------------+   |    +------------------+
                              v
            +----------------------------------+
            |            AIBackend             |
            |  Stub | OpenAI | Claude | Local  |
            +----------------------------------+
```

- **`core/message.py`** — the `Message` schema (`from`, `to`, `type`, `payload`,
  `timestamp`) and `MessageType` (`task`/`question`/`response`/`status`/`artifact`).
- **`core/agent.py`** — base `Agent`: unique id, mailbox (`asyncio.Queue`),
  pluggable skills, an AI backend, and a `run()` coroutine that processes
  messages forever. `think()` wraps the backend for reasoning/generation.
- **`core/ai_backend.py`** — the `AIBackend` abstraction and its
  implementations, plus a `create_backend()` factory that **falls back to the
  stub** whenever a real backend can't be built (missing key/dependency).
- **`core/workspace.py`** — a sandboxed, thread-safe shared file system plus a
  key/value project-state store.
- **`core/orchestrator.py`** — registers agents, routes messages (direct or
  `broadcast`), owns the workspace, and spawns agents from config via dynamic
  imports (so **new agent types need no core changes**).

---

## Message flow

Every interaction is a `Message` placed on a recipient's mailbox by the
orchestrator:

```python
{
  "from": "<agent_id>",
  "to":   "<agent_id>" or "broadcast",
  "type": "task" | "question" | "response" | "status" | "artifact",
  "payload": { ... },
  "timestamp": 1720000000.0
}
```

In the game demo the **Project Manager** drives a pipeline. Each stage is a
`task` to a specialist, who does the work, writes artifacts to the workspace, and
returns a `response`. The PM records progress and dispatches the next stage:

```
PM --task--> Game Designer  --response--> PM
PM --task--> Architect      --response--> PM
PM --task--> Backend Dev    --response--> PM   (writes engine.py, world.py)
PM --task--> Frontend Dev   --response--> PM   (writes main.py)
PM --task--> Sound Designer --response--> PM   (writes audio.py)
PM --task--> QA Tester      --response--> PM   (writes + RUNS tests)
PM --task--> DevOps         --response--> PM   (writes README, run scripts)
PM --broadcast--> "project_complete"
```

---

## The video-game example

The 8 agents (see `config/agents_config.json`):

| # | Agent | Responsibility |
|---|-------|----------------|
| 1 | Project Manager | Breaks down work, assigns tasks, tracks progress |
| 2 | Game Designer | Gameplay, story, rules, balance (writes `design.md`) |
| 3 | Architect | System design & tech choices (`architecture.md`) |
| 4 | Backend Developer | Game logic/state (`engine.py`, `world.py`) |
| 5 | Frontend Developer | UI / input loop (`main.py`) |
| 6 | Sound Designer | Audio module stub (`audio.py`) |
| 7 | QA Tester | Writes **and runs** `tests/test_game.py` |
| 8 | DevOps | `README.md`, `run.bat`/`run.sh`, packaging |

All artifacts land in `workspace/game_project/`. The QA agent actually launches
the test suite in a subprocess and records a `test_report.txt`.

---

## AI backends

Every agent's intelligence is a pluggable `AIBackend`:

| Backend | Class | Requires |
|---------|-------|----------|
| Stub (default) | `StubBackend` | nothing (deterministic, offline) |
| OpenAI | `OpenAIBackend` | `openai`, `OPENAI_API_KEY` |
| Anthropic | `ClaudeBackend` | `anthropic`, `ANTHROPIC_API_KEY` |
| Local model | `LocalModelBackend` | `transformers`, `torch` |

Interface:
```python
await backend.generate(prompt, context) -> str
await backend.analyze_image(image_path, question) -> str
```

Switch a backend purely in config — no code changes:
```json
{ "name": "Game Designer",
  "backend": {"type": "openai", "model": "gpt-4o-mini",
              "api_key_env": "OPENAI_API_KEY", "temperature": 0.7,
              "shared": "team-llm"} }
```
`"shared": "team-llm"` makes several agents reuse **one** backend instance. If a
backend can't be constructed (missing key/dep), the framework logs a warning and
**falls back to the stub** so the run never breaks.

---

## Writing a custom agent

```python
from multi_agent_system.core.agent import Agent
from multi_agent_system.core.message import Message, MessageType
from multi_agent_system.agents.base_skills import DEFAULT_SKILLS

class ResearcherAgent(Agent):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.skills.update(DEFAULT_SKILLS)

    async def handle_message(self, message: Message) -> None:
        if message.type == MessageType.TASK:
            findings = await self.think(f"Research: {message.payload['topic']}")
            await self.use_skill("write_file", "research/notes.md", findings)
            await self.send(message.sender, MessageType.RESPONSE,
                            {"artifacts": ["research/notes.md"]},
                            reply_to=message.id)
```

Then add it to `agents_config.json`:
```json
{ "name": "Researcher",
  "role": "Investigates topics and writes notes.",
  "class": "multi_agent_system.agents.researcher.ResearcherAgent",
  "backend": {"type": "stub"} }
```
No core edits needed — the orchestrator imports the class dynamically.

**Skills** are just callables `func(agent, *args)` registered by name and invoked
with `await agent.use_skill("name", ...)`. See `agents/base_skills.py`.

---

## Configuration

- `config/agents_config.json` — agent definitions: name, role, `class`, backend,
  and optional per-agent `config`. JSON or YAML are both accepted by
  `Orchestrator.load_config()`.
- `config/skills_config.yaml` — optional catalogue documenting available skills.

---

## Project layout

```
multi_agent_system/
  core/        message, ai_backend, workspace, agent, orchestrator
  agents/      base_skills + 8 game agents + data_learner + image_reader
  config/      agents_config.json, skills_config.yaml
  examples/    run_game_dev.py
  tests/       test_agents.py, test_orchestrator.py
  requirements.txt, setup_venv.bat, run_example.bat, README.md
workspace/     auto-generated: the built game lives in game_project/
```

---

## Testing

```bash
python -m unittest discover -s multi_agent_system/tests -v
```

`test_orchestrator.py` runs the **entire** 8-agent pipeline in a temp workspace
and asserts the game files were produced. `test_agents.py` covers messages,
backends, the sandboxed workspace, and two-agent message exchange.
```
