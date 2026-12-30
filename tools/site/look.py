"""Is there anything new at EIA? The first step of the update, see ``update.py``.

It downloads as little as possible. EIA says "not modified" about a file that is still the one of the last release. If the file is
another one, a fingerprint of the text of every figure shows whether anything changed that the public site shows. The calendar says
which reports are due, so a holiday week or a change of the clocks needs no special care.
"""

from __future__ import annotations

import hashlib
import re
import time
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import notes
import releases as R
from notes import Failed, day, month

if TYPE_CHECKING:
    from barrel.config import Settings
    from barrel.store.raw import RawStore

LOOK = "Look for new data at EIA"
#: What the public site shows from EIA's petroleum file, in the parts in which EIA publishes it.
GROUPS = {"weekly": "the weekly report", "retail": "weekly retail prices", "monthly": "the monthly figures", "prices": "monthly prices"}
Figures = dict[str, dict[str, Any]]
#: What the first screens show. A new week without one of these is not whole.
HEADLINES = tuple(f"W.{c}.{p}.{r}" for c, p in (("stocks_commercial", "CRUDE"), ("stocks_end", "GASOLINE"), ("stocks_end", "DISTILLATE"), ("stocks_end", "JET")) for r in ("US", "P1", "P2", "P3", "P4", "P5"))
#: A report that is late by more than this may never come: EIA can move a file or rename a series, and the old file then stays in place.
PATIENCE = {"W": timedelta(days=3), "M": timedelta(days=10)}
#: The last estimate before a report is made on the day before, when the weather of the whole week is known.
EVE, TOO_LATE = timedelta(hours=24), timedelta(hours=1)
TRIES = (0, 45, 120)                        # seconds before each try to reach EIA. All of them must fit into the 14 minutes of the job


@dataclass
class Look:
    """What a look at EIA found."""

    news: list[str] = field(default_factory=list)           # reasons for a refresh
    notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)       # nothing failed, but somebody should know
    waiting: bool = False                                   # a report is due and not there yet, so readers want to know when BARREL looked last


def group_of(freq: str, component: str) -> str | None:
    price = component.startswith("price_")
    return {"W": "retail" if price else "weekly", "M": "prices" if price else "monthly"}.get(freq)


def public_series(settings: Settings) -> dict[str, str]:
    """EIA's name of every petroleum series that the public site may show, with its group. Daily prices are not among them."""
    from barrel.ingest.normalize import kind_of, load_map
    from barrel.store import edition

    out = {}
    for row in load_map(settings.reference_dir / "eia_series_map.csv"):
        group = group_of(row.freq, row.component)
        rule = edition.rule_for(edition.series_item(row.key, kind_of(row.component).value), settings) if group else None
        if rule and rule.public != edition.NO:
            out[row.series_id] = group
    return out


NEWEST = re.compile(rb'"data":\[\["(\d+)",([^\]]*)\]')


def figures(petroleum: Path, wanted: dict[str, str]) -> Figures:
    """For each group: the end of its newest period, and a fingerprint of all its figures.

    The fingerprint covers EIA's own text of every figure, so any revision changes it. No number is worked out, which is why
    this takes ten seconds instead of a minute.
    """
    texts: dict[str, list[tuple[str, str]]] = {g: [] for g in GROUPS}
    ends: dict[str, list[str]] = {g: [] for g in GROUPS}
    with zipfile.ZipFile(petroleum) as z, z.open(z.namelist()[0]) as lines:
        for line in lines:
            if not line.startswith(b'{"series_id":"'):
                continue
            name = line[14:line.index(b'"', 14)].decode()
            group = wanted.get(name)
            if group is None:
                continue
            data = line[line.index(b'"data":'):]
            texts[group].append((name, hashlib.sha256(data).hexdigest()))
            newest = NEWEST.match(data)
            if newest and newest[2] != b"null":
                ends[group].append(newest[1].decode())
    if not any(texts.values()):
        raise zipfile.BadZipFile("the file holds none of the series that BARREL shows")
    return {g: {"to": _period_end(max(ends[g], default="")), "mark": hashlib.sha256(repr(sorted(texts[g])).encode()).hexdigest()} for g in GROUPS}


def _period_end(code: str) -> str:
    """The last day of a period that EIA writes as 20261218 or as 202609."""
    if len(code) == 6:
        following = date(int(code[:4]) + int(code[4:]) // 12, int(code[4:]) % 12 + 1, 1)
        return (following - timedelta(days=1)).isoformat()
    return f"{code[:4]}-{code[4:6]}-{code[6:]}" if code else ""


def differences(now: Figures, last: R.Release) -> list[str]:
    """What the petroleum file has that the last release did not have, in one sentence for each group."""
    out = []
    for group, name in GROUPS.items():
        new, old = now[group], last.figures.get(group, {})
        if new["mark"] == old.get("mark"):
            continue
        if new["to"] <= old.get("to", ""):
            out.append(f"EIA changed earlier figures of {name}.")
        elif group == "weekly" and new["to"] <= last.covers["week"]:
            out.append(f"EIA's petroleum file has the whole report for the week ending {day(new['to'])} now. Before, BARREL had only what EIA's API gives.")
        else:
            out.append({"weekly": f"The weekly report for the week ending {day(new['to'])} is out.", "retail": f"Retail prices of {day(new['to'])} are out.",
                        "monthly": f"The monthly figures for {month(new['to'])} are out.", "prices": f"Monthly retail prices or prices at the lease for {month(new['to'])} are out."}[group])
    return out


def series_map(settings: Settings) -> str:
    return hashlib.sha256((settings.reference_dir / "eia_series_map.csv").read_bytes()).hexdigest()


def trained(settings: Settings) -> dict[str, str]:
    """The version of every trained model that has one."""
    root = settings.models_dir
    return {p.parent.relative_to(root).as_posix(): p.read_text(encoding="utf-8").strip() for p in sorted(root.rglob("CURRENT"))}


def look(last: R.Release | None, settings: Settings, raw: RawStore, now: datetime, *, force: bool = False, base: str | None = None) -> Look:
    """Compare EIA with the last release. Raises ``Failed`` if EIA does not answer."""
    from barrel.core.calendar import psm_release, wpsr_release

    found = Look()
    if last is None:
        found.news.append("There are no public data yet, so this run makes the first.")
        return found
    if force:
        found.news.append("Somebody asked for a full refresh.")
    if base and base != last.base:
        found.news.append(f"The site moves to another address. Its folder was {last.base} and is now {base}, so it has to be built again.")
    if series_map(settings) != last.series_map:
        found.news.append("The list of series has changed.")
    if trained(settings) != last.models:
        found.news.append("There are new models.")

    wanted, folder = public_series(settings), notes.WORK / "look"
    petroleum = _ask(raw, "PET", last, folder)
    if petroleum:
        reached = _read(lambda: figures(petroleum, wanted))
        found.news += differences(reached, last)
        if reached["weekly"]["to"] > last.covers["week"]:
            return found                                    # the new week is here, so there is nothing left to wait for
    if _ask(raw, "STEO", last, folder):
        found.news.append("EIA's monthly outlook has a new edition.")

    week = (date.fromisoformat(last.covers["week"]) + timedelta(days=7)).isoformat()
    due = wpsr_release(date.fromisoformat(week)).at
    if due <= now:
        where = "EIA's petroleum file does not have it yet. EIA adds it on the morning after the report."
        if settings.eia_api_key:
            weekly = {s for s, g in wanted.items() if g == "weekly"}
            out = _in_the_api(raw, settings, weekly, week)
            if out is True:
                found.news.append(f"The weekly report for the week ending {day(week)} is out.")
                return found
            where = out
        found.waiting = True
        found.notes.append(f"The report for the week ending {day(week)} was due on {_eastern(due)}. {where}")
        if now - due > PATIENCE["W"]:
            found.warnings.append(f"The report for the week ending {day(week)} was due on {_eastern(due)}, and BARREL still does not find it. Look at https://www.eia.gov/petroleum/supply/weekly/. "
                                  "If the report is out, EIA may have moved the file or renamed a series.")
    else:
        found.notes.append(f"The next weekly report comes on {_eastern(due)}.")
        if due - EVE <= now <= due - TOO_LATE and _weather_is_missing(last, week):
            found.news.append(f"The week that the next report covers is over, so the estimate for {_eastern(due)} can use the weather of all its days.")

    following = date.fromisoformat(_period_end(f"{date.fromisoformat(last.covers['month']) + timedelta(days=1):%Y%m}"))
    if now - psm_release(following).at > PATIENCE["M"]:
        found.warnings.append(f"The monthly figures for {month(following.isoformat())} were due on {_eastern(psm_release(following).at)}, and EIA's petroleum file does not have them. Look at https://www.eia.gov/petroleum/supply/monthly/.")
    return found


def _weather_is_missing(last: R.Release, week: str) -> bool:
    """Was the newest estimate made before the weather of the whole week was known?"""
    made = last.estimate or {}
    return made.get("week") != week or (made.get("weather_to") or "") < week


def _eastern(moment: datetime) -> str:
    from barrel.core.calendar import EASTERN

    at = moment.astimezone(EASTERN)
    return f"{at:%A} {at.day} {at:%B} at {at.hour % 12 or 12}:{at:%M} {'a.m.' if at.hour < 12 else 'p.m.'} Eastern"


def _ask(raw: RawStore, which: str, last: R.Release, folder: Path) -> Path | None:
    """One of EIA's bulk files, if it is another one than the last release was made from."""
    from barrel.connectors import eia_bulk

    name = eia_bulk.FILES[which]
    mark = last.marks.get(name, {})
    for i, wait in enumerate(TRIES, 1):
        time.sleep(wait)
        try:
            data = raw.newer(f"{eia_bulk.BASE_URL}/{name}", mark.get("etag"), mark.get("last_modified"))
            break
        except Exception as e:  # noqa: BLE001 - whatever stopped it, the reader wants to know that EIA could not be asked
            if i == len(TRIES):
                raise Failed(LOOK, f"EIA did not answer, after {len(TRIES)} tries: {type(e).__name__}. The next check tries again.") from e
    if data is None:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    return folder / name


def _read(what: Callable[[], Any]) -> Any:
    try:
        return what()
    except (zipfile.BadZipFile, zlib.error, EOFError, ValueError, IndexError) as e:
        raise Failed(LOOK, f"EIA's petroleum file arrived damaged: {e}. The next check loads it again.") from e


def _in_the_api(raw: RawStore, settings: Settings, wanted: set[str], week: str) -> bool | str:
    """True if EIA's API has the whole week. Otherwise a sentence about how far it is."""
    import pandas as pd

    from barrel.connectors import eia_api
    from barrel.ingest.normalize import load_map
    from barrel.store.raw import SourceUnavailable

    try:
        there, before = eia_api.published(raw, settings, wanted, pd.Timestamp(week))
    except SourceUnavailable:
        return "EIA's API did not answer. The petroleum file has the week tomorrow morning."
    if not there:
        return "EIA's API does not have it yet."
    if len(there & before) < eia_api.COMPLETE * len(before):
        return f"EIA's API has {len(there)} of about {len(before)} series so far."
    absent = [r.key for r in load_map(settings.reference_dir / "eia_series_map.csv") if r.key in HEADLINES and r.series_id not in there]
    return f"EIA's API has it without {', '.join(absent[:4])}. The petroleum file has the whole week tomorrow morning." if absent else True
