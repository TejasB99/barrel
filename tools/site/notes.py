"""What one step of the update leaves for the next one, and what it tells GitHub. See ``update.py``.

Nothing here needs more than Python itself. No text leaves this module with a key in it.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "output" / "update"


class Failed(RuntimeError):
    """A step that failed, with the reason in plain words."""

    def __init__(self, step: str, reason: str):
        super().__init__(reason)
        self.step, self.reason = step, reason


def note(name: str, value: Any) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    draft = WORK / f"{name}.new"
    draft.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(draft, WORK / f"{name}.json")


def noted(name: str, otherwise: Any = None) -> Any:
    path = WORK / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else otherwise


def tell(**answers: Any) -> None:
    """Hand answers to the later steps of a workflow. On a laptop they only appear on the screen."""
    text = {k: str(v).lower() if isinstance(v, bool) else redact(str(v or "")) for k, v in answers.items()}
    if path := os.environ.get("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            for k, v in text.items():
                end = secrets.token_hex(8)              # a text can have several lines, and must not be able to end itself
                f.write(f"{k}<<{end}\n{v}\n{end}\n")
    for k, v in text.items():
        print(f"  {k}: {v}")


def summary(text: str) -> None:
    """Add a paragraph to the page of the run."""
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{redact(text)}\n\n")


def redact(text: str) -> str:
    """Take keys out of a text. GitHub hides them in its logs, but not in a message or on the site."""
    hidden = [v for k, v in os.environ.items() if re.search(r"KEY|TOKEN|SECRET|PASSWORD|ACCOUNT_ID", k) and len(v) >= 8]
    for value in sorted(hidden, key=len, reverse=True):
        text = text.replace(value, "***")
    return text


def day(text: str) -> str:
    """"25 December 2026", from a date in the form 2026-12-25."""
    d = date.fromisoformat(text[:10])
    return f"{d.day} {d:%B %Y}"


def month(text: str) -> str:
    return f"{date.fromisoformat(text[:10]):%B %Y}"


def utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def on_github() -> bool:
    return os.environ.get("GITHUB_ACTIONS") == "true"


def run_address() -> str | None:
    server, repository, number = (os.environ.get(k) for k in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
    return f"{server}/{repository}/actions/runs/{number}" if server and repository and number else None
