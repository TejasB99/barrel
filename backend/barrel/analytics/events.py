"""The event library: storms, outages, closures, policy and war, each fact with its source.

``data/reference/events.json`` holds market events. ``refinery_events.json`` holds events at one
refinery. People wrote both files years later, from public sources, so BARREL keeps three things apart:

* **Facts**: a dated statement, often with a number, and the source that says it.
* **Causal statements**: a source that says one thing caused another.
* **Hindsight**: the name, the summary, the end date and the caveats.

``known`` gives only what was public at the end of one day, for blind replay and for past views:

1. An event exists from the day it became public. Without such a date it stays hidden.
2. A fact shows once its own date and the publication date of its source have passed.
3. The name, the end, the summary, the causal statements and the caveats stay hidden, because some
   of them give away the result. A plain title takes the place of the name, and it says no more than
   the first news did.
4. Some sources give only a month, a quarter or "by" a day. The files then hold the last day that fits,
   so a blind view never tells a start or an end too early. ``when`` puts such a date into words.

The library itself is hindsight: somebody chose these events because they turned out to matter.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import pandas as pd

from ..config import get_settings
from ..core.calendar import EASTERN
from ..core.taxonomy import PRODUCTS, find_region
from . import brief_text as X

FILES = {"events.json": "market", "refinery_events.json": "refinery"}
#: Every category with its name in the library, and the plain title that a blind replay shows instead of the event's name.
CATEGORIES: dict[str, tuple[str, str]] = {
    "hurricane": ("Hurricane", "Storm"), "winter_storm": ("Winter storm", "Severe cold"), "pipeline": ("Pipeline", "Pipeline event"),
    "refinery": ("Refinery", "Refinery event"), "policy": ("Policy", "Policy event"), "geopolitical": ("Geopolitical", "Geopolitical event"),
    "demand": ("Demand", "Market event"), "logistics": ("Shipping", "Shipping event"),
    "fire": ("Refinery fire", "Refinery fire"), "outage": ("Refinery outage", "Refinery outage"), "closure": ("Refinery closure", "Refinery closure"),
    "planned_maintenance": ("Planned maintenance", "Planned refinery maintenance"), "sale": ("Refinery sale", "Refinery sale"),
    "conversion": ("Refinery conversion", "Refinery conversion"), "restart": ("Refinery restart", "Refinery restart"),
}
#: The library files an event under how it ended. Where the first news said something else, a blind view uses that.
FIRST_NEWS = {
    "limetree-bay-closure-2021": "outage",                        # on 14 May 2021 EPA stopped the plant for 60 days; two months later its owner gave up the restart
    "martinez-marathon-conversion-2020": "closure",               # on 3 August 2020 the owner idled the plant with no plan to restart it; renewable diesel came later
    "distillate-shortage-2022": "demand",                         # the first article, on 10 March 2022, was about low stocks and high prices
}
#: The case studies that the application opens with, in this order.
CASES: tuple[str, ...] = ("hurricane-harvey-2017", "texas-freeze-2021-02", "distillate-shortage-2022", "colonial-line1-leak-2016-09")
#: A replay of an event always runs this long. A length that followed the event would give away how long it lasted.
WEEKS_BEFORE, WEEKS_AFTER = 12, 52
#: The library states a plant's condition only from a source this recent. After that the condition is unknown.
STATUS_DAYS = 45
NOTE = ("People built this library later, from public sources. So the choice of events is itself hindsight, and some events are missing. "
        "BARREL does not say that an event caused a move unless a source says so.")

PAST_NOTE = "This view stands at an earlier date. It leaves out the event's name, its end and everything that its sources said later."
CAPACITY_NOTES = {"sale": "Size of the refinery that changed hands. No capacity was lost.", "other": "Refining capacity that the event touched, as the source gives it."}

#: The first day that each kind of inexact date can mean. "By" a day has none.
_SPANS = {"week": lambda d: d - pd.Timedelta(days=6), "month": lambda d: d.replace(day=1), "quarter": lambda d: d.to_period("Q").start_time, "year": lambda d: d.replace(month=1, day=1)}
_QUARTERS = ("first", "second", "third", "fourth")
#: The files speak about their own fields. On screen the same thing is said in words.
_FIELD_WORDS = tuple((re.compile(pattern), words) for pattern, words in (
    (r"\bso first_public is empty\b", "so a blind replay never shows this event"), (r"\bso end is empty\b", "so the event has no end date here"),
    (r"\bso current_status is empty\b", "so BARREL states no current condition"), (r"\bso refinery_ids is empty\b", "so BARREL links the event to no plant"),
    (r"\bso products shows TOTAL\b", "so the event is filed under all products"), (r"\bThe end date is null because\b", "There is no end date, because"),
    (r"(^|\. )first_public\b", r"\1The first public date"), (r"\bfirst_public\b", "the first public date"), (r"(^|\. )capacity_affected_kbd\b", r"\1The capacity shown"),
))
_HEDGE = re.compile(r"^(.*\S) \((about|almost|at least|estimate|just below|just over|less than|more than|near|nearly)\)$")


@dataclass(frozen=True)
class Source:
    id: str
    publisher: str
    title: str
    url: str
    published: str | None
    quote: str | None


@dataclass(frozen=True)
class Fact:
    statement: str
    value: float | None
    unit: str | None
    date: str
    source: Source

    @property
    def public(self) -> str | None:
        """The day on which both the fact and its source were in the past. None when the source has no publication date."""
        return max(self.date, self.source.published) if self.source.published else None


@dataclass(frozen=True)
class Claim:
    """A source that says one thing caused another."""

    statement: str
    source: Source


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    kind: str                           # market | refinery
    category: str
    start: str
    end: str | None
    first_public: str | None
    regions: tuple[str, ...]
    products: tuple[str, ...]
    summary: str
    facts: tuple[Fact, ...]
    causes: tuple[Claim, ...]
    caveats: tuple[str, ...]
    watch: tuple[str, ...]
    storm: str | None = None
    season: int | None = None
    place: str | None = None            # city and state of the refinery
    operator: str | None = None
    refinery_ids: tuple[str, ...] = ()
    capacity_kbd: float | None = None
    start_precision: str = "day"        # day | week | month | quarter | year | by. ``start`` is the last day that fits
    end_precision: str = "day"          # the same for ``end``
    related: tuple[str, ...] = ()
    status: str | None = None
    status_source: Source | None = None

    @property
    def code(self) -> str:
        """An id that gives nothing away. Real ids say things like "explosion" and "closure"."""
        return f"event-{hashlib.sha1(self.id.encode()).hexdigest()[:10]}"

    @property
    def region(self) -> str | None:
        """Where it happened, or US for an event without a place in one region, such as a war abroad. The other regions are places that felt it later."""
        return self.regions[0] if self.regions else None

    @property
    def opens(self) -> str:
        """The first day on which it can have begun. What came before this day holds nothing of the event."""
        return first_day(self.start, self.start_precision)

    @property
    def period(self) -> str:
        """Its dates in words, no more exact than the sources: "26 August 2017 to 20 October 2017", "the first quarter of 2026"."""
        start, end = said_day(self.start, self.start_precision), None if self.end is None else said_day(self.end, self.end_precision)
        return f"{start}, no end on record" if end is None else start if start == end else f"{start} to {end}"

    @property
    def label(self) -> str:
        return CATEGORIES[self.category][0]

    @property
    def first_category(self) -> str:
        """The category for a blind view, which must not tell that a stopped plant never came back."""
        return FIRST_NEWS.get(self.id, self.category)

    @property
    def blind_title(self) -> str:
        """The category and the place, and the name of a storm. The event's own name can say how it ended.

        US names no place: the library also files a war abroad or a rule for all oceans under it.
        """
        what, area = CATEGORIES[self.first_category][1], find_region(self.region) if self.region and self.region != "US" else None
        if self.storm:
            what = f"{what} {self.storm}"
        where = self.place or (area.short if area else None)
        return f"{what}, {where}" if where else what


@dataclass(frozen=True)
class Library:
    events: tuple[Event, ...]           # newest first
    as_of: str                          # the day on which people last checked the files

    def find(self, id: str) -> Event:
        """An event by its id or its blind code."""
        for e in self.events:
            if id in (e.id, e.code):
                return e
        raise LookupError(f"The event library has no event called {id[:60]}.")


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def stamp(folder: Path | None = None) -> tuple:
    """Changes when a file does, so an answer built on the old file is dropped."""
    folder = folder or get_settings().reference_dir
    return tuple((path.stat().st_mtime_ns if (path := _file(folder, name)).exists() else None) for name in FILES)


def _file(folder: Path, name: str) -> Path:
    """The full file, or the copy without market prices where only that one is installed. The repository carries the copy."""
    full = folder / name
    return full if full.exists() else full.with_suffix(".public.json")


def library(folder: Path | None = None) -> Library:
    folder = folder or get_settings().reference_dir
    return _read(folder, stamp(folder))


@lru_cache(maxsize=4)
def _read(folder: Path, changed: tuple) -> Library:
    docs = [(kind, json.loads(path.read_text(encoding="utf-8"))) for name, kind in FILES.items() if (path := _file(folder, name)).exists()]
    if not docs:
        raise LookupError("The event library is not installed yet.")
    events = [_event(raw, kind, {i: Source(i, **{k: s.get(k) for k in ("publisher", "title", "url", "published", "quote")}) for i, s in doc["sources"].items()})
              for kind, doc in docs for raw in doc["events"]]
    return Library(tuple(sorted(events, key=lambda e: (e.start, e.id), reverse=True)), max(doc["as_of"] for _, doc in docs))


def _event(raw: dict, kind: str, sources: dict[str, Source]) -> Event:
    place = f"{raw['city']}, {raw['state']}" if raw.get("city") else None
    return Event(
        id=raw["id"], name=raw["name"], kind=kind, category=raw.get("type") or raw["category"], start=raw["start"], end=raw["end"], first_public=raw["first_public"],
        regions=tuple(raw["regions"]), products=tuple(raw["products"]), summary=raw["summary"],
        facts=tuple(sorted((Fact(f["statement"], f["value"], f["unit"], f["date"], sources[f["source_id"]]) for f in raw["facts"] if f["date"]), key=lambda f: f.date)),
        causes=tuple(Claim(c["statement"], sources[c["source_id"]]) for c in raw.get("causal_evidence", [])),
        caveats=tuple(_in_words(c) for c in raw["caveats"]), watch=tuple(raw.get("watch_series", [])), storm=raw.get("storm_name"), season=raw.get("season"), place=place,
        operator=raw.get("operator"), refinery_ids=tuple(raw.get("refinery_ids", [])), capacity_kbd=raw.get("capacity_affected_kbd"),
        start_precision=(raw.get("date_precision") or {}).get("start") or "day", end_precision=(raw.get("date_precision") or {}).get("end") or "day",
        related=tuple(raw.get("related_event_ids", [])),
        status=raw.get("current_status"), status_source=sources.get(raw.get("current_status_source_id") or ""))


# ---------------------------------------------------------------------------
# What was public
# ---------------------------------------------------------------------------
def last_day(moment: datetime) -> str:
    """The last day that had ended at ``moment``. A page with a date but no hour counts as public when its day ends."""
    local = moment.astimezone(EASTERN)
    return (local.date() if local.time() >= time(23, 59) else local.date() - timedelta(days=1)).isoformat()


@dataclass(frozen=True)
class Known:
    """An event as somebody could have read about it at the end of one day."""

    event: Event
    title: str
    region: str | None
    start: str | None                   # None while the event was announced but had not begun
    facts: tuple[Fact, ...]


def known(e: Event, day: str) -> Known | None:
    """What was public about an event at the end of ``day``, or None if nothing was."""
    if e.first_public is None or e.first_public > day:
        return None
    return Known(e, e.blind_title, e.region, e.start if e.start <= day else None, tuple(f for f in e.facts if f.public and f.public <= day))


def status(e: Event, today: str) -> tuple[str, Source | None]:
    """The plant's condition, if a recent source states it."""
    published = e.status_source.published if e.status_source else None
    if e.status and published and published <= today <= (pd.Timestamp(published) + pd.Timedelta(days=STATUS_DAYS)).date().isoformat():
        return e.status, e.status_source
    return "Unknown. No source from the last 45 days states the plant's condition.", None


# ---------------------------------------------------------------------------
# Choosing
# ---------------------------------------------------------------------------
def concerns(e: Event, product: str) -> bool:
    """Whether the library links the event to a product, to the product it is part of, or to all products together."""
    return concerned(product, e.products)


def concerned(product: str, products: Iterable[str]) -> bool:
    wanted = {product, "TOTAL"}
    while (parent := PRODUCTS[product].parent if product in PRODUCTS else None) is not None:
        wanted.add(parent)
        product = parent
    return not wanted.isdisjoint(products)


def week_of(day: str | pd.Timestamp) -> pd.Timestamp:
    """The Friday that ends the week of a day."""
    d = pd.Timestamp(day)
    return d + pd.Timedelta(days=(4 - d.weekday()) % 7)


def window(e: Event, latest: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """The weeks to replay: twelve before the event and a year after it, as far as the data goes. None if it lies ahead."""
    week, before = week_of(e.start), pd.Timedelta(weeks=WEEKS_BEFORE)
    last = min(week + pd.Timedelta(weeks=WEEKS_AFTER), latest)
    return (week_of(e.opens) - before, last) if week - before < last else None


# ---------------------------------------------------------------------------
# One event for a list or a page
# ---------------------------------------------------------------------------
def card(e: Event, latest: pd.Timestamp, day: str | None = None) -> dict | None:
    """One line of the library. With ``day`` it holds only what was public by then, and None means nothing was.

    ``code`` and ``blind_title`` are there for a blind replay, which must not show a name such as "refinery explosion and closure".
    """
    told = known(e, day) if day else None
    if day and told is None:
        return None
    weeks = None if told and told.start is None else window(e, latest)      # the weeks would give away a start that lies ahead
    out = {"id": e.id, "code": e.code, "title": e.name, "blind_title": e.blind_title, "kind": e.kind, "category": e.category, "category_name": e.label, "start": e.start,
           "start_precision": e.start_precision, "end": e.end, "end_precision": e.end_precision if e.end else None, "first_public": e.first_public, "regions": list(e.regions),
           "products": list(e.products), "summary": e.summary,
           "place": e.place, "facts": len(e.facts), "causes": len(e.causes), "case": e.id in CASES,
           "replay_start": f"{weeks[0]:%Y-%m-%d}" if weeks else None, "replay_end": f"{weeks[1]:%Y-%m-%d}" if weeks else None}
    if told:
        out |= {"id": e.code, "title": told.title, "category": e.first_category, "category_name": CATEGORIES[e.first_category][0], "start": told.start, "end": None,
                "start_precision": e.start_precision if told.start else "day", "end_precision": None,
                "regions": [told.region] if told.region else [], "summary": None, "facts": len(told.facts), "causes": 0, "case": False}
    return out


def cards(library: Library, latest: pd.Timestamp, day: str | None = None) -> list[dict]:
    """Every card, the newest event first. An earlier view puts events that were only announced on top, the latest news first: their order must not tell which one began sooner."""
    out = [c for e in library.events if (c := card(e, latest, day)) is not None]
    return out if day is None else sorted(out, key=lambda c: (c["start"] or "9999", c["first_public"], c["code"]), reverse=True)


def record(library: Library, e: Event, latest: pd.Timestamp, today: str, day: str | None = None) -> dict | None:
    """Everything about one event. With ``day``, only what was public by then."""
    head, told = card(e, latest, day), known(e, day) if day else None
    if head is None:
        return None
    condition, source = status(e, day or today)
    linked = [card(found, latest, day) for id in e.related if (found := next((x for x in library.events if x.id == id), None))]
    return {**head, "facts": [{"date": f.date, "public": f.public, "text": say(f), "value": f.value, "unit": f.unit, "source": f.source}
                              for f in (told.facts if told else e.facts)],
            "causes": [] if told else [{"text": c.statement, "source": c.source} for c in e.causes],
            "caveats": [] if told else list(e.caveats), "watch": [] if told else list(e.watch),
            "operator": e.operator, "refinery_ids": list(e.refinery_ids), "capacity_kbd": None if told else e.capacity_kbd,
            "capacity_note": None if told or e.capacity_kbd is None else CAPACITY_NOTES["sale" if e.category == "sale" else "other"],
            "status": condition if e.kind == "refinery" else None, "status_source": source,
            "related": [{"id": x["id"], "title": x["title"], "start": x["start"]} for x in linked if x is not None],
            "note": f"{NOTE} {PAST_NOTE}" if told else NOTE}


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------
def first_day(day: str, precision: str) -> str:
    """The first day that an inexact date can mean: 1 March for "March". A date "by" a day has no first one, so it stays as it is."""
    return f"{_SPANS[precision](pd.Timestamp(day)):%Y-%m-%d}" if precision in _SPANS else day


def said_day(day: str, precision: str = "day") -> str:
    """A date as exactly as its source gives it: "8 May 2026", "March 2026", "the first quarter of 2026", "22 May 2026 or earlier"."""
    d = pd.Timestamp(day)
    return {"week": f"the week to {X.day(d)}", "month": f"{d:%B %Y}", "quarter": f"the {_QUARTERS[d.quarter - 1]} quarter of {d.year}", "year": f"{d.year}",
            "by": f"{X.day(d)} or earlier"}.get(precision, X.day(d))


def when(day: str, precision: str = "day") -> str:
    """The same inside a sentence: "on 8 May 2026", "in March 2026", "by 22 May 2026"."""
    return f"by {X.day(pd.Timestamp(day))}" if precision == "by" else f"{'on' if precision == 'day' else 'in'} {said_day(day, precision)}"


def _in_words(text: str) -> str:
    for pattern, words in _FIELD_WORDS:
        text = pattern.sub(words, text)
    return text


def say(fact: Fact) -> str:
    """One fact as a sentence: "Refineries shut: 10."."""
    text = fact.statement.rstrip(".")
    if fact.value is None:
        return f"{text}."
    found = _HEDGE.match(text)
    text, how = (found[1], f"{found[2]} ") if found else (text, "")
    return f"{text}: {how}{amount(fact.value, fact.unit or '', text)}."


def amount(value: float, unit: str, said: str = "") -> str:
    """A figure as its source gives it. The unit is left out when the sentence has named it already."""
    minus, size = X.MINUS if value < 0 else "", f"{abs(value):,.10g}"
    if unit.startswith("$/"):
        return f"{minus}${abs(value):,.{2 if round(abs(value), 2) == abs(value) else 3}f}/{unit[2:]}"
    if unit.startswith("$ "):
        return f"{minus}${size} {unit[2:]}"
    if unit == "%":
        return f"{minus}{size}%"
    if not unit or unit.lower() in said.lower():
        return f"{minus}{size}"
    return f"{minus}{size} {'knots' if unit == 'kt' else unit}"
