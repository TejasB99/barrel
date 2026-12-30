"""What BARREL did, how long it took and how it ended: one line of JSON for each request and each step of a refresh.

    data/work/logs/requests.jsonl    {"time": "2026-12-29T22:15:01.204+00:00", "name": "GET /api/balance", "ms": 84, "result": 200, "product": "JET"}
    data/work/logs/refresh.jsonl     {"time": "2026-12-29T22:20:44.010+00:00", "name": "refresh weather", "ms": 5210, "result": "ok"}

The result of a request is its status. 499 means that the reader went to another page before the answer began.

A line never holds a question, the contents of a file or a key. The files stay on this computer and never grow beyond
a few megabytes: a full file becomes ``requests.1.jsonl``, takes the place of the one before, and a new file starts.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("barrel.journal")
LIMIT = 4_000_000           # bytes: about 30,000 requests. There are at most two files of each kind


class Journal:
    """Appends to one file. Several servers may share it, so the file is open only while a line is written."""

    def __init__(self, path: Path, limit: int = LIMIT):
        self.path, self.limit, self._lock = path, limit, threading.Lock()

    def write(self, name: str, seconds: float, result: int | str, **more: str) -> None:
        """Add a line. A full disk or a locked file costs the line, never the request or the refresh."""
        line = {"time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "name": name, "ms": round(seconds * 1000), "result": result, **more}
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self._make_room()
                with self.path.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(line, ensure_ascii=False) + "\n")
            except OSError as e:
                log.debug("a line for %s was not written: %s", name, e)

    def _make_room(self) -> None:
        if self.path.exists() and self.path.stat().st_size >= self.limit:
            try:
                os.replace(self.path, self.path.with_suffix(f".1{self.path.suffix}"))
            except PermissionError:         # another server is writing at this moment. The next line tries again
                pass
