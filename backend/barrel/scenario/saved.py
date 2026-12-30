"""Scenarios that the user keeps, one JSON file each in ``data/user/scenarios``.

The file name is an id that BARREL makes up. A name typed by the user is only ever text inside the
file, so it can never point outside the folder. A write replaces the whole file in one step, so a
power cut leaves the old version or the new one, never half of each. A file that cannot be read is
reported and left alone.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from ..config import get_settings
from ..store.raw import atomic_write_json
from .baseline import MAX_DAYS, Baseline
from .evidence import plain_date
from .shocks import Scenario, check, default_start

FORMAT = 1
MAX_SAVED = 200
MAX_BYTES = 1_000_000
_ID = re.compile(r"[0-9a-f]{12}")
_lock = threading.RLock()


@dataclass(frozen=True)
class Saved:
    id: str
    created: str                    # ISO time, UTC
    updated: str
    stocks_to: str                  # date of the latest stocks when the user saved it
    scenario: Scenario


def folder() -> Path:
    return get_settings().user_dir / "scenarios"


def _path(id: str) -> Path:
    """The file for an id. Anything that is not an id made by BARREL is refused before it touches the disk."""
    if not _ID.fullmatch(id):
        raise LookupError("There is no saved scenario with this id.")
    return folder() / f"{id}.json"


def _read(path: Path) -> Saved:
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("the file is too large")
        data = json.loads(path.read_text(encoding="utf-8"))
        return Saved(path.stem, str(data["created"]), str(data["updated"]), str(data["stocks_to"]), Scenario.model_validate(data["scenario"]))
    except FileNotFoundError:
        raise LookupError("There is no saved scenario with this id. It may have been deleted.") from None
    except (OSError, ValueError, KeyError, TypeError, ValidationError) as exc:
        raise ValueError(f"BARREL cannot read the saved scenario file {path.name}. It is damaged, or another version of BARREL wrote it. BARREL has left the file as it is.") from exc


def everything() -> tuple[list[Saved], list[str]]:
    """Every saved scenario, latest change first, and a sentence for each file that cannot be read."""
    items, problems = [], []
    with _lock:
        for path in sorted(folder().glob("*.json")) if folder().is_dir() else []:
            if not _ID.fullmatch(path.stem):
                continue                                    # not a file of ours
            try:
                items.append(_read(path))
            except (LookupError, ValueError) as exc:
                problems.append(str(exc))
    return sorted(items, key=lambda x: x.updated, reverse=True), problems


def get(id: str) -> Saved:
    with _lock:
        return _read(_path(id))


def create(scenario: Scenario, base: Baseline) -> Saved:
    with _lock:
        items, problems = everything()
        if len(items) + len(problems) >= MAX_SAVED:
            raise ValueError(f"You have {MAX_SAVED} saved scenarios, which is the most BARREL keeps. Delete one first.")
        scenario = _ready(scenario, items, None)
        now = _now()
        return _write(Saved(secrets.token_hex(6), now, now, f"{base.origin:%Y-%m-%d}", scenario))


def update(id: str, scenario: Scenario, base: Baseline) -> Saved:
    """Replace a saved scenario. A new name in it renames it."""
    with _lock:
        old = get(id)
        return _write(Saved(id, old.created, _now(), f"{base.origin:%Y-%m-%d}", _ready(scenario, everything()[0], id)))


def delete(id: str) -> None:
    with _lock:
        path = _path(id)
        if not path.is_file():
            raise LookupError("There is no saved scenario with this id. It may have been deleted already.")
        path.unlink()


def _ready(scenario: Scenario, others: list[Saved], own: str | None) -> Scenario:
    """A checked scenario whose name no other one has."""
    scenario = check(scenario)
    if any(x.scenario.name.casefold() == scenario.name.casefold() and x.id != own for x in others):
        raise ValueError(f"You already have a scenario called “{scenario.name}”. Choose another name, or open that one and save your changes there.")
    return scenario


def _write(item: Saved) -> Saved:
    atomic_write_json(_path(item.id), {"format": FORMAT, "id": item.id, "created": item.created, "updated": item.updated, "stocks_to": item.stocks_to, "scenario": item.scenario.model_dump(mode="json")})
    return item


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def moved(scenario: Scenario, base: Baseline, stocks_to: str | None = None) -> tuple[Scenario, str] | None:
    """The scenario on other dates, if its own do not fit this baseline, with a sentence that says so. Every shock moves by the same number of days.

    It moves later if it now starts in the past. In a view of the past, whose stocks end before ``stocks_to``, it moves
    earlier, so that it starts as many days after the latest stocks as before.
    """
    starts = [s.start for s in scenario.shocks if s.start]
    if not starts:
        return None
    first, back = base.dates[1].date(), pd.Timestamp(stocks_to) - base.origin if stocks_to else pd.Timedelta(0)
    if back.days > 0 and min(starts) - back >= first:
        note = (f"In this view, stocks are known to {plain_date(base.origin)} only. BARREL offers the same scenario {back.days:,} days earlier, so that it starts as long after the latest stocks as before.")
        return scenario.model_copy(update={"shocks": [s.model_copy(update={"start": s.start - back}) if s.start else s for s in scenario.shocks]}), note
    if min(starts) >= first:
        return None
    latest = MAX_DAYS - (max(starts) - min(starts)).days        # the last day on which the first shock can start, so that the last one still fits the longest horizon
    shift = min(default_start(base), base.dates[max(latest, 1)].date()) - min(starts)
    shocks = [s.model_copy(update={"start": s.start + shift}) if s.start else s for s in scenario.shocks]
    last = max((pd.Timestamp(s.start) - base.origin).days for s in shocks if s.start)
    note = (f"The first shock started on {plain_date(min(starts))}, but stocks are now known to {plain_date(base.origin)}. A scenario must start after that, so BARREL offers the same scenario {shift.days} days later.")
    return scenario.model_copy(update={"shocks": shocks, "horizon_days": min(max(scenario.horizon_days, last + 1), MAX_DAYS)}), note
