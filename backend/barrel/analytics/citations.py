"""The public pages behind the facts that somebody collected by hand, such as filed tariffs, gasoline rules and events.

The register of datasets lists what BARREL downloads. These facts have no file to download: a person or an AI agent read them on
public pages and wrote them into a file of ``data/reference``, and each fact names its page. This module lists the files
with all their pages, so that no source is left out on the screen.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Callable

from ..config import Settings
from ..store import edition

#: The file, what a reader would call it, and where BARREL uses it.
FILES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("logistics", "Pipelines, routes and tariffs", ("Cost and time of each route in the marginal barrel", "Filed tariffs in the arbitrage worksheet", "Limits of the network model")),
    ("market_hubs", "Market hubs", ("Place of each hub on the map", "Which public price stands for which place")),
    ("gasoline_specs", "Gasoline rules and pipeline grades", ("Which gasoline can be sold where, and from which day",)),
    ("events", "Market events", ("Events in the replay and beside the charts",)),
    ("refinery_events", "Refinery events", ("Status of a plant, with its evidence", "Outages in the replay")),
    ("refining_process", "Refinery processes", ("Yields, limits and costs of the process model",)),
    ("definition_changes", "Changes in EIA's definitions", ("Notes beside averages, balances and coverage",)),
)


def _routes(d: dict) -> str:
    cost = Counter((r.get("cost") or {}).get("basis") for r in d["routes"])
    pipelines = sum(s["kind"] in ("crude", "refined_products") for s in d["systems"])
    return (f"{len(d['routes'])} routes with their distance, travel time and cost, and {pipelines} pipelines with the capacity and the rates that are public. "
            f"{cost['tariff']} of the route costs are filed tariffs, {cost['derived']} are worked out from public figures, and {cost['assumption']} are BARREL's own estimates")


def _years(events: list[dict]) -> str:
    years = [e["start"][:4] for e in events]
    return f"{min(years)} to {max(years)}"


#: What each file holds, counted in the file itself, so that the words stay right when somebody adds a fact.
HOLDS: dict[str, Callable[[dict], str]] = {
    "logistics": _routes,
    "market_hubs": lambda d: f"{len(d['hubs'])} places where oil is priced or stored, {sum(bool(h.get('price_series')) for h in d['hubs'])} of them linked to a public price",
    "gasoline_specs": lambda d: (f"{len(d['programs'])} federal and state fuel programs with their limits, dates and areas, {len(d['waivers'])} waivers, "
                                 f"and the gasoline grades of {sum(p['status'] == 'published' for p in d['pipeline_specs'])} pipeline operators"),
    "events": lambda d: f"{len(d['events'])} storms, cold snaps, pipeline outages, policy changes and other shocks from {_years(d['events'])}",
    "refinery_events": lambda d: f"{len(d['events'])} fires, outages, closures, sales and planned works at refineries from {_years(d['events'])}",
    "refining_process": lambda d: f"Yields, limits and costs for {len(d['units'])} process units and {len(d['crudes'])} crudes",
    "definition_changes": lambda d: f"{len(d['changes'])} dates on which EIA changed what a series holds, and {len(d['wrong_weeks'])} period{'s' * (len(d['wrong_weeks']) != 1)} whose figures it calls wrong",
}


def collections(settings: Settings) -> list[dict]:
    """Each file with its pages, by publisher. A file that this edition does not have is left out."""
    return [_collection(settings, *f) for f in FILES if _path(settings, f[0])]


def _path(settings: Settings, name: str) -> Path | None:
    """The file, or the edition of it that everybody may have."""
    full = settings.reference_dir / f"{name}.json"
    return next((p for p in (full, full.with_suffix(".public.json")) if p.exists()), None)


def _collection(settings: Settings, name: str, title: str, used_for: tuple[str, ...]) -> dict:
    path = _path(settings, name)
    (pages, holds), rule = _read(name, path, path.stat().st_mtime_ns), edition.rule_for(f"reference/{name}.json", settings) if (settings.reference_dir / edition.FILE).exists() else None
    return {
        "id": name, "name": title, "used_for": list(used_for), "holds": holds, "public": rule.public if rule else None, "terms": rule.reason if rule else None,
        "read_on": max((p["accessed"] for p in pages if p["accessed"]), default=None), "publishers": len({p["publisher"] for p in pages}), "pages": pages,
    }


@lru_cache(maxsize=16)
def _read(name: str, path: Path, changed: int) -> tuple[list[dict], str]:
    """Every page once, because several facts can rest on different parts of one page. And what the file holds, in words."""
    data = json.loads(path.read_text(encoding="utf-8"))
    listed = data["sources"]
    found: dict[str, dict] = {}
    for s in listed.values() if isinstance(listed, dict) else listed:
        url = s.get("human_url") or s["url"]        # some rules were read in a file for programs; people get the page that shows the same text
        found.setdefault(url, {"publisher": s.get("publisher") or "Not named", "title": s["title"], "url": url, "published": s.get("published") or s.get("date"), "accessed": s.get("accessed")})
    return sorted(found.values(), key=lambda p: (p["publisher"].lower(), p["title"].lower())), HOLDS[name](data)
