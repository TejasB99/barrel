"""Run a data refresh in a separate process and report on it.

A separate process keeps the application responsive and returns its memory when it ends.
The build itself decides what goes live, so stopping the server mid-refresh is safe.
"""

from __future__ import annotations

import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT, Settings


class Busy(ValueError):
    """A refresh is already running."""


class RefreshJob:
    def __init__(self, settings: Settings, command: list[str] | None = None):
        self.settings = settings
        self.command = command or [sys.executable, "-X", "utf8", "-m", "barrel.ingest.build"]
        self.log = settings.data_dir / "work" / "refresh.log"
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self.started_at: str | None = None
        self.finished_at: str | None = None
        self.exit_code: int | None = None

    @property
    def running(self) -> bool:
        return self._process is not None and self.finished_at is None

    def start(self) -> None:
        if self.settings.offline:
            raise ValueError("BARREL is in offline mode, so it cannot download data. Set BARREL_OFFLINE=0 in .env and restart.")
        with self._lock:
            if self.running:
                raise Busy("A refresh is already running.")
            self.log.parent.mkdir(parents=True, exist_ok=True)
            out = self.log.open("w", encoding="utf-8")
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            self._process = subprocess.Popen(self.command, cwd=PROJECT_ROOT / "backend", stdout=out, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL, creationflags=flags)
            self.started_at, self.finished_at, self.exit_code = _now(), None, None
            threading.Thread(target=self._wait, args=(self._process, out), daemon=True).start()

    def _wait(self, process: subprocess.Popen, out) -> None:
        code = process.wait()
        out.close()
        self.exit_code, self.finished_at = code, _now()

    def tail(self, lines: int = 14) -> list[str]:
        if self.started_at is None or not self.log.exists():
            return []
        text = self.log.read_text(encoding="utf-8", errors="replace")
        return [self.settings.redact(x) for x in text.splitlines() if x.strip()][-lines:]


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
