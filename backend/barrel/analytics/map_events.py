"""What is out of the ordinary, for the map: documented events and weather alerts, each with a place, a date and a source.

``events`` gives the events of the library that were going on in the period on screen. ``events.py`` decides what
was public in a past view. Some events have no end date, because no source names one. Such an event leaves the map
when it began more than six weeks ago and no source has said anything new since.

``weather`` groups the alerts of the National Weather Service by state and kind of hazard. They are live, so a past
date has none.

A mark never claims a finer place than its source gives. The place of a plant and the track of a storm are known. An
event that touches a whole region has no place of its own: the map puts its mark beside the region's figure.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import pandas as pd

from ..config import get_settings
from ..connectors.hazards import NOTE as WEATHER_NOTE
from ..core.calendar import EASTERN
from ..core.taxonomy import PRODUCTS, REGIONS, STATE_TO_PADD, STATE_TO_SUBPADD
from ..store.repo import Repo
from . import brief_text as X
from . import events as E
from . import flow_data as F
from . import map_data as M
from .brief_events import PRICES, REFINERY, WEEKS

QUIET = pd.Timedelta(weeks=WEEKS)
#: An announced event shows this long before it begins.
AHEAD = pd.Timedelta(weeks=6)
LATER = "BARREL's sources on this event came out later, so this view quotes none of them."
LIVE_ONLY = "Weather alerts are live. BARREL has none for a past date."

_LEVELS = {name: rank for rank, name in enumerate(("warning", "watch", "advisory"))}
_SEVERITY = {name: rank for rank, name in enumerate(("Extreme", "Severe", "Moderate", "Minor"))}


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------
def shown_days(repo: Repo, at: str | None = None, freq: str = "W", now: datetime | None = None) -> tuple[pd.Timestamp, pd.Timestamp]:
    """First and last day on screen. Without a date it is the week that ends today, or on the day of a past view."""
    today = pd.Timestamp(E.last_day(repo.as_of) if repo.as_of is not None else f"{(now or datetime.now(timezone.utc)).astimezone(EASTERN):%Y-%m-%d}")
    if at is None:
        return today - pd.Timedelta(days=6), today
    if freq == "M":
        month = F.parse_day(at).to_period("M")
        first, last = month.start_time.normalize(), month.end_time.normalize()
    else:
        last = M.week_of(repo, at)
        first = last - pd.Timedelta(days=6)
    return min(first, today), min(last, today)


def events(repo: Repo, at: str | None = None, freq: str = "W", now: datetime | None = None) -> dict:
    """Events that were going on in the period on screen, or were announced and close. The newest news comes first."""
    first, last = shown_days(repo, at, freq, now)
    since = min(M.week_of(repo, at), last) - QUIET
    library = E.library()
    found = {e.id: row for e in library.events if (row := _event(repo, e, first, last, since)) is not None}
    # The library tells some events twice, as a market event and as an event at one plant. The market event says more; the plant has the place.
    for e in library.events:
        twin = next((x for x in library.events if x.id in e.related and x.category == "refinery" and x.start == e.start), None) if e.kind == "refinery" else None
        if e.id in found and twin and twin.id in found:
            plant = found.pop(e.id)
            found[twin.id] |= {k: plant[k] for k in ("place", "lon", "lat", "basis", "place_note", "refinery_id")}
    rows = sorted(found.values(), key=lambda r: (r["fact"]["date"] if r["fact"] else r["start"] or "", r["start"] or ""), reverse=True)
    return {"start": F.iso(first), "end": F.iso(last), "events": rows, "note": E.NOTE if repo.as_of is None else f"{E.NOTE} {E.PAST_NOTE}"}


def _event(repo: Repo, e: E.Event, first: pd.Timestamp, last: pd.Timestamp, since: pd.Timestamp) -> dict | None:
    past, day, plant = repo.as_of is not None, F.iso(last), e.kind == "refinery"
    told = E.known(e, E.last_day(repo.as_of)) if past else None
    if (past and told is None) or min(e.start, e.first_public or e.start) > day or e.start > F.iso(last + AHEAD):
        return None
    if plant and e.category not in REFINERY:                    # a sale or a conversion disturbs nothing on one day
        return None
    if e.end is not None and e.end < F.iso(first):
        return None
    facts = [f for f in (told.facts if told else e.facts) if f.unit not in PRICES]
    newest = max((f for f in facts if f.date <= day), key=lambda f: f.date, default=None)
    if e.end is None and max(e.start, newest.date if newest and not plant else "") < F.iso(since):
        return None
    fact = newest or (None if past else min(facts, key=lambda f: f.date, default=None))
    region = e.region if e.region in REGIONS else None
    ended = e.end if e.end and not past else None               # a past view never names an end: nobody knew it was one
    return {
        "id": e.code if past else e.id, "title": e.blind_title if past else e.name, "kind": e.kind, "category": e.category, "category_name": e.label, "start": e.first_public if past and _unknown(e, day) else e.start, "end": ended,
        "state": "ahead" if e.start > day else "over" if ended and ended <= day else "on", "when": _when(e, ended, F.iso(shown_days(repo)[1])),
        "region": region, "regions": [r for r in ((e.region,) if past else e.regions) if r in REGIONS], "products": [p for p in e.products if p in PRODUCTS],
        "product_names": [PRODUCTS[p].short for p in e.products if p in PRODUCTS],
        **_place(repo, e, last, region),
        "fact": {"text": E.say(fact), "date": fact.date, "source": fact.source.publisher, "url": fact.source.url} if fact else None, "note": LATER if fact is None else None,
    }


def _unknown(e: E.Event, day: str) -> bool:
    """True for a storm that had not come ashore by ``day``. Nobody knew then when it would."""
    return bool(e.storm and e.first_public and e.start > day)


def _when(e: E.Event, end: str | None, today: str) -> str:
    """The dates in words, as finely as the source gives the start: "Since 28 February 2026", "26 August to 20 October 2017"."""
    d, to = pd.Timestamp(e.start), None if end is None else pd.Timestamp(end)
    start = {"week": f"the week of {X.day(d)}", "month": f"{d:%B %Y}", "quarter": f"the {('first', 'second', 'third', 'fourth')[d.quarter - 1]} quarter of {d.year}", "year": str(d.year)}.get(
        e.start_precision, X.day(d))
    if _unknown(e, today):
        return f"Warnings since {X.day(pd.Timestamp(e.first_public))}"
    if e.start > today:
        return f"Expected {'in' if e.start_precision in {'month', 'quarter', 'year'} else 'from'} {start}"
    if to is None:
        return f"Since {start}{' or earlier' if e.start_precision == 'by' else ''}"
    if e.start_precision in {"day", "by"}:
        if d == to:
            return start
        start = f"{d.day}" if (d.year, d.month) == (to.year, to.month) else f"{d.day} {d:%B}" if d.year == to.year else start
    return f"{X.capital(start)} to {X.day(to)}"


# ---------------------------------------------------------------------------
# Places
# ---------------------------------------------------------------------------
def _place(repo: Repo, e: E.Event, last: pd.Timestamp, region: str | None) -> dict:
    """Where the mark stands, and how exact that is: a plant, a storm, a town, a state, or only a region."""
    def at(lon: float | None, lat: float | None, basis: str, place: str | None, note: str | None = None, refinery: str | None = None) -> dict:
        return {"place": place, "lon": lon, "lat": lat, "basis": basis, "place_note": note, "refinery_id": refinery}

    plants = repo.table("refineries").set_index("refinery_id")
    if known := [i for i in e.refinery_ids if i in plants.index]:
        return at(float(plants.lon[known[0]]), float(plants.lat[known[0]]), "plant", e.place, refinery=known[0])
    if e.storm and (track := _storm(e, last)):
        return at(*track)
    if e.place:
        town, _, state = e.place.rpartition(", ")
        if spot := _towns().get((town, state)):
            return at(*spot, "town", e.place, "BARREL has no exact position for this plant, so the mark stands at its town.")
        if spot := _states().get(state):
            return at(spot["label_lon"], spot["label_lat"], "state", e.place, f"BARREL has no exact position for this plant, so the mark stands in the middle of {spot['name']}.")
    if region in {None, "US"}:                                  # war and policy have no place on a map of the United States
        return at(None, None, "region", None)
    return at(None, None, "region", REGIONS[region].name, "The event touches a whole region, so its mark stands beside the region's figure.")


def _storm(e: E.Event, last: pd.Timestamp) -> tuple[float, float, str, str, str] | None:
    """Where a storm came ashore with the strongest wind, or its centre while it was still at sea. Nothing from after ``last``."""
    from .replay import storm_file

    doc = storm_file()
    track = next((f for f in doc["features"] if f["properties"]["name"] == e.storm and f["properties"]["year"] == e.season), None)
    if track is None:
        return None
    p, until = track["properties"], (last.tz_localize(EASTERN) + pd.Timedelta(days=1)).tz_convert("UTC").strftime("%Y-%m-%dT%H:%MZ")
    source = "The position comes from the National Hurricane Center's final track."
    if ashore := max((x for x in p["landfalls"] if x["region"] and x["time"] <= until), key=lambda x: x["wind_kt"], default=None):
        return ashore["lon"], ashore["lat"], "storm", f"Landfall in {_states().get(ashore['state'], {'name': ashore['state']})['name']}", source
    if not (seen := sum(t <= until for t in p["times"])):
        return None
    lon, lat = track["geometry"]["coordinates"][seen - 1]
    return lon, lat, "storm", "At sea", source


def _towns() -> dict[tuple[str, str], tuple[float, float]]:
    rows = _features("cities.geojson")
    return {(p["name"], p["state"]): tuple(at) for p, at in rows if p.get("state")}


def _states() -> dict[str, dict]:
    return {p["postal"]: p for p, _ in _features("us_states.geojson")}


def state_middles() -> dict[str, tuple[float, float]]:
    """Longitude and latitude where the name of each state stands."""
    return {code: (p["label_lon"], p["label_lat"]) for code, p in _states().items()}


def _features(name: str) -> tuple:
    path = get_settings().geo_dir / "base" / name
    return _read(path, path.stat().st_mtime_ns) if path.exists() else ()


@lru_cache(maxsize=4)
def _read(path: Path, changed: int) -> tuple:
    """Properties of each feature, with the position of a point. Outlines are left out: nothing here needs them."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    return tuple((f["properties"], f["geometry"]["coordinates"] if f["geometry"]["type"] == "Point" else None) for f in doc["features"])


# ---------------------------------------------------------------------------
# Weather
# ---------------------------------------------------------------------------
def weather(feed, past: bool = False) -> dict:
    """Live alerts by state and kind of hazard, the most serious first. ``feed`` comes from ``connectors.hazards.active_alerts``."""
    head = {"source": "National Weather Service", "source_url": "https://www.weather.gov/alerts", "note": WEATHER_NOTE}
    if past:
        return {**head, "available": False, "stale": False, "retrieved_at": None, "reason": LIVE_ONLY, "total": 0, "marks": [], "at_sea": []}
    states, groups, sea = _states(), {}, Counter()
    for a in feed.records:
        for state in a.states:
            if state in states:
                groups.setdefault((state, a.hazard), []).append(a)
        if not a.states:
            sea.update((w, a.event) for w in a.waters)
    marks = [_mark(states[state], hazard, sorted(alerts, key=_rank)) for (state, hazard), alerts in groups.items()]
    marks.sort(key=lambda m: (_LEVELS.get(m["level"], 9), _SEVERITY.get(m["severity"], 9), -m["count"], m["id"]))
    return {**head, "available": feed.available, "stale": feed.stale, "retrieved_at": feed.retrieved_at, "reason": None if feed.available else feed.error or "The weather service did not answer.",
            "total": len(feed.records), "marks": marks, "at_sea": [{"waters": w, "name": name, "count": n} for (w, name), n in sorted(sea.items(), key=lambda x: (-x[1], x[0]))]}


def _rank(a) -> tuple:
    return _LEVELS.get(a.level, 9), _SEVERITY.get(a.severity, 9), a.starts_at or "9999"


def _mark(state: dict, hazard: str, alerts: list) -> dict:
    """All alerts of one kind in one state. The weather service outlines floods and storms; for the rest it only names zones."""
    from shapely.geometry import shape

    worst, middles = alerts[0], [shape(a.geometry).centroid for a in alerts if a.geometry]
    lon, lat = (sum(p.x for p in middles) / len(middles), sum(p.y for p in middles) / len(middles)) if middles else (state["label_lon"], state["label_lat"])
    postal, starts, ends, issued = state["postal"], [a.starts_at for a in alerts if a.starts_at], [a.ends_at for a in alerts if a.ends_at], [a.issued_at for a in alerts if a.issued_at]
    return {
        "id": f"{postal}.{hazard}", "state": postal, "state_name": state["name"], "region": STATE_TO_SUBPADD.get(postal) or STATE_TO_PADD.get(postal), "hazard": hazard, "level": worst.level,
        "severity": worst.severity, "name": worst.event, "count": len(alerts), "kinds": [{"name": name, "count": n} for name, n in Counter(a.event for a in alerts).most_common()],
        "area": "; ".join(dict.fromkeys(part.strip() for part in worst.area.split(";"))), "starts_at": min(starts, key=_moment, default=None), "ends_at": max(ends, key=_moment, default=None), "issued_at": max(issued, key=_moment, default=None),
        "office": worst.office, "url": worst.source_url, "lon": round(lon, 3), "lat": round(lat, 3), "is_outlined": bool(middles),
    }


def _moment(text: str) -> datetime:
    """Alert times carry the offset of their own office, so their texts do not sort."""
    return datetime.fromisoformat(text)
