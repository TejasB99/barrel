"""Documented events for the morning brief: storms, outages, closures, policy and war.

``events.py`` reads the library. Every fact there has a date and a source. The brief shows an event in two
cases: it began or ended in the last few weeks, or it is still open and a source has reported on it since.

A line quotes the newest dated fact and names its source. It does not use the written summaries,
because they were written with hindsight and some of them name causes.

A brief for an earlier week follows the rules for past views in ``events.py``. It gives an event a plain
title, because the name can say how it ended ("release of 180 million barrels"). It quotes only
facts whose source was already out. If every source came out later, the line says so.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

import pandas as pd

from ..core.calendar import EASTERN
from ..core.taxonomy import PRODUCTS, REGIONS
from ..store.repo import Repo
from . import brief_text as X

WEEKS = 6
#: Refinery events that change what a plant can make. A sale changes only its owner.
REFINERY = {"outage", "fire", "closure", "restart", "planned_maintenance"}
#: The price board already shows prices, so a line about an event quotes something else.
PRICES = {"$/bbl", "$/gal", "c/gal"}
NOTE = "Other events may be missing. BARREL does not say that an event caused a change."
NOT_YET = "BARREL's sources on this event came out later, so this brief quotes none of them."

_SHORT = {"U.S. Energy Information Administration": "EIA"}
_HOW = re.compile(r"^(.*\S) \((about|almost|at least|just below|just over|less than|more than|near|nearly)\)$")
_LOSS = re.compile(r"\b(cut|drop|fall|loss|lost|shut)\b", re.IGNORECASE)


def stamp() -> tuple:
    """Changes when a file does, and once a day, so a cached brief never hides a new event."""
    today = datetime.now(EASTERN).date().isoformat()
    try:
        from . import events as H
    except ImportError:                         # the brief leaves the events out and says why
        return (today,)
    return today, H.stamp()


def recent(repo: Repo, weeks: int = WEEKS, now: datetime | None = None) -> list[dict]:
    """Events to show with the latest report in ``repo``, newest fact first."""
    from . import events as H

    week, past = repo.latest_period("W"), repo.as_of is not None
    seen = H.last_day(repo.as_of) if past else (now or datetime.now(timezone.utc)).astimezone(EASTERN).date().isoformat()
    since = f"{week - pd.Timedelta(weeks=weeks):%Y-%m-%d}"
    out = []
    for e in H.library().events:
        if max(e.start, e.first_public or ("9999" if past else "")) > seen:
            continue
        plant, ended = e.kind == "refinery", e.end if e.end and e.end <= seen else None
        moved = max(e.start, ended or "") >= since
        if (plant and (e.category not in REFINERY or not moved)) or (ended and not moved):
            continue
        facts = [f for f in (H.known(e, seen).facts if past else e.facts) if f.date <= seen and f.unit not in PRICES]
        fact = max(facts, key=lambda f: f.date, default=None)
        if (fact is not None and (moved or fact.date >= since)) or (fact is None and past and moved):
            out.append(_row(e, fact, None if past else ended, week, past))
    return sorted(out, key=lambda r: (r["date"], r["start"]), reverse=True)


def _row(e, fact, ended: str | None, week: pd.Timestamp, past: bool) -> dict:
    plant, regions = e.kind == "refinery", [r for r in ((e.region,) if past else e.regions) if r in REGIONS]
    screen = {"refinery": e.refinery_ids[0]} if plant and e.refinery_ids else {} if plant else {"event": e.code if past else e.id}
    link = {"workspace": "refineries" if plant else "replay", "label": "Open the refinery" if plant else "Open in the replay", "product": next((p for p in e.products if p in PRODUCTS), "CRUDE"),
            "region": regions[0] if regions else "US", "freq": "W", "at": f"{week:%Y-%m-%d}", "params": screen}
    return {
        "id": e.code if past else e.id, "title": e.blind_title if past else e.name, "category": e.first_category if past else e.category, "start": e.start, "end": ended, "date": fact.date if fact else max(e.start, e.first_public),
        "products": [p for p in e.products if p in PRODUCTS], "regions": regions, "sentence": _said(fact) if fact else NOT_YET, "later": fact is None,
        "sources": [{"name": _SHORT.get(fact.source.publisher, fact.source.publisher), "url": fact.source.url}] if fact else [], "link": link,
    }


def _said(fact) -> str:
    """One fact as a sentence: "Oil tankers struck in 24 hours: at least 8."."""
    text, value = fact.statement.rstrip("."), fact.value
    if value is None:
        return f"{text}."
    found = _HOW.match(text)
    text, how = (found[1], f"{found[2]} ") if found else (text, "")
    return f"{text}: {how}{_size(abs(value) if _LOSS.search(text) else value, fact.unit or '', text)}."


def _size(value: float, unit: str, text: str) -> str:
    """A figure with its unit. The unit is left out when the sentence has already named it."""
    if unit in {"kb/d", "MMbbl", "%"}:
        return X.level(value, unit)
    amount, minus = f"{abs(value):,.10g}", X.MINUS if value < 0 else ""
    if unit.startswith("$ "):
        return f"{minus}${amount} {unit[2:]}"
    return f"{minus}{amount}" if unit.lower() in text.lower() else f"{minus}{amount} {'knots' if unit == 'kt' else unit}"
