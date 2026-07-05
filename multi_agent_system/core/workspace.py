"""Shared workspace abstraction.

The workspace is a real directory on disk that every agent can read from and
write to. It is the single source of truth for all artifacts the agents
produce (design docs, source code, assets, test reports, ...). Path handling is
sandboxed so agents cannot accidentally (or maliciously) write outside the
workspace root.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger("mas.workspace")


class Workspace:
    """A sandboxed, thread-safe view over a project directory."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        # A simple in-memory record of shared state (task board, decisions...).
        self.state: Dict[str, Any] = {}
        logger.info("Workspace initialised at %s", self.root)

    # ------------------------------------------------------------------
    # Path helpers
    # ------------------------------------------------------------------
    def _resolve(self, relative: str | Path) -> Path:
        """Resolve ``relative`` inside the workspace, preventing escapes."""
        target = (self.root / Path(relative)).resolve()
        if self.root != target and self.root not in target.parents:
            raise ValueError(
                f"Refusing to access path outside workspace: {relative}"
            )
        return target

    def path(self, relative: str | Path) -> Path:
        """Public accessor for a resolved in-workspace path."""
        return self._resolve(relative)

    # ------------------------------------------------------------------
    # File operations
    # ------------------------------------------------------------------
    def write_file(self, relative: str | Path, content: str) -> Path:
        with self._lock:
            target = self._resolve(relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            logger.debug("Wrote %d bytes to %s", len(content), target)
            return target

    def read_file(self, relative: str | Path) -> str:
        with self._lock:
            return self._resolve(relative).read_text(encoding="utf-8")

    def exists(self, relative: str | Path) -> bool:
        return self._resolve(relative).exists()

    def list_files(self, subdir: str | Path = ".") -> List[str]:
        with self._lock:
            base = self._resolve(subdir)
            if not base.exists():
                return []
            return sorted(
                str(p.relative_to(self.root).as_posix())
                for p in base.rglob("*")
                if p.is_file()
            )

    def append_file(self, relative: str | Path, content: str) -> Path:
        with self._lock:
            target = self._resolve(relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as fh:
                fh.write(content)
            return target

    def make_executable(self, relative: str | Path) -> None:
        """Best-effort chmod +x (no-op / harmless on Windows)."""
        try:
            import os
            import stat

            target = self._resolve(relative)
            mode = target.stat().st_mode
            target.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------
    # Shared state (project board, decisions, etc.)
    # ------------------------------------------------------------------
    def set_state(self, key: str, value: Any) -> None:
        with self._lock:
            self.state[key] = value

    def get_state(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return self.state.get(key, default)

    def save_state(self, relative: str | Path = "project_state.json") -> Path:
        with self._lock:
            return self.write_file(relative, json.dumps(self.state, indent=2, default=str))
