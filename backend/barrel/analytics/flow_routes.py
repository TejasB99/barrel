"""What the public record says about the ways to move a product along one corridor.

EIA reports how much moved between two places. It does not name the pipeline, ship or train. The
reference file ``logistics.json`` has the other half: the lines that run along the corridor, a typical
tariff or freight, days in transit and, for a few corridors, a published capacity.

This module sets the two side by side and keeps them apart:

* No volume is ever given to a named line, because no public source supports it.
* Every figure keeps its class, its date, its method and its sources.
* A figure that was not public on the day of a past view is left out, and the entry says so. The same goes for a
  line without a record from before that day: it may have been built, or have changed direction, later.
"""

from __future__ import annotations

import calendar
import re
from datetime import date

from ..core.taxonomy import PRODUCTS
from ..scenario import logistics as L
from .flow_data import CORE, MODE_NAMES, text_name

NAMES = {**MODE_NAMES, "truck": "Truck"}
#: Kinds of system in the file that are not a pipeline with a name.
_NOT_A_LINE = {"network", "waterway"}
LATER = "Some public figures for this corridor are newer than the date you are looking from, so they are left out."
LATER_LINES = "Pipelines without a record from before the date you are looking from are left out. They may have opened or changed direction later."
NOTHING = "BARREL found no public cost or travel time for this product here."


def family(product: str) -> str:
    """The product whose lines and costs apply. A part of gasoline or distillate moves on the same lines as the whole."""
    while PRODUCTS[product].parent:
        product = PRODUCTS[product].parent
    return product


def _corridor(b: L.Book, kind: str, region: str, other: str) -> dict | None:
    """The file's entry for a corridor. ``other`` is the second region, or the trade region of the country."""
    if kind == "domestic":
        return b.corridor(region, other)
    if kind == "import":
        return b.import_corridor(other, region)
    found = (b.corridor(region, place) for place in b.regions)
    return next((c for c in found if c and other in c["trade_regions"]), None)


def _dated(as_of: str | None) -> str | None:
    """"2016-02 and 2021-05" as a reader would write it: "February 2016 and May 2021"."""
    return as_of and re.sub(r"(\d{4})-(\d{2})(?:-\d{2})?", lambda m: f"{calendar.month_name[int(m[2])]} {m[1]}", as_of)


def _public(text: str, view: date | None) -> bool:
    """Was this on record on ``view``? "2014" can mean any day of 2014, so it counts from the last one. With several dates, the latest counts."""
    ends = [date(int(y), int(m or 12), int(d) if d else calendar.monthrange(int(y), int(m or 12))[1]) for y, m, d in re.findall(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", text)]
    return view is None or not ends or max(ends) <= view


def _on_record(line: dict, view: date | None) -> bool:
    """Does the file have a record of this line from before ``view``? It has no opening dates, so the oldest capacity, tariff or transit time has to do."""
    return view is None or any(_public(str(x[k]), view) for part in ("capacity", "transit", "tariffs", "fees") for x in line.get(part) or () for k in ("as_of", "issued", "effective") if x.get(k))


def _figure(b: L.Book, d: dict | None, unit: str) -> dict | None:
    """One cost, travel time or capacity with everything needed to check it."""
    value = None if d is None else d.get("mid", d.get("value_kbd"))
    if value is None:
        return None
    return {"value": float(value), "low": float(d.get("low", value)), "high": float(d.get("high", value)), "unit": unit, "data_class": L.CLASS[d["basis"]],
            "basis": L.BASIS[d["basis"]], "as_of": d.get("as_of"), "dated": _dated(d.get("as_of")), "how": " ".join(x for x in (d.get("method"), d.get("reason")) if x),
            "sources": b.cite(d.get("source_ids") or ())}


def in_short(way: dict) -> dict:
    """One way for a card on the map: the figures with their class, date and owner. The corridor's own page has the method and the addresses."""
    brief = lambda f: f and {**{k: f[k] for k in ("value", "low", "high", "unit", "data_class", "basis", "dated")}, "source": ", ".join(dict.fromkeys(_publisher(s["publisher"]) for s in f["sources"]))}
    return {**{k: way[k] for k in ("mode", "name", "lines", "trip")}, **{k: brief(way[k]) for k in ("cost", "days", "capacity")}}


def _publisher(name: str) -> str:
    """"U.S. Energy Information Administration (study by ICF)" is EIA. Other names lose what stands in brackets or after a comma."""
    return "EIA" if name.startswith("U.S. Energy Information Administration") else re.split(r" \(|, ", name)[0]


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def _about(lines: list[str], carries: list[str], status: list[str], trip: str | None, shown: dict, gaps: list[str]) -> str:
    """What a reader has to know about one way: the lines on it, which trip the figures are for, and what is left out."""
    text = []
    if lines:                                              # names have commas and "and" of their own, so semicolons divide them
        text.append(f"One pipeline on record runs along this corridor: {lines[0]}. It carries {_listed(carries)}." if len(lines) == 1 else
                    f"These pipelines run along this corridor: {'; '.join(lines)}. They carry {_listed(carries)}.")
    text += status
    figures = [name for key, name in (("cost", "cost"), ("days", "travel time")) if shown[key]]
    if figures:
        text.append(f"The {_listed(figures)} {'are' if len(figures) > 1 else 'is'} {f'for a typical trip, {trip}' if trip else 'a blend for the whole corridor'}.")
    return " ".join([*text, *gaps])


def routes(product: str, kind: str, region: str, other: str | None, view: date | None = None) -> list[dict]:
    """One entry for each way to move the product along the corridor. Empty where the file has nothing.

    ``region`` is the origin of a movement between regions, and the US side of a trade corridor.
    ``view`` is the day the reader is looking from, or None for today.
    """
    b, wanted = L.book(), family(product)
    corridor = _corridor(b, kind, region, other) if other else None
    out = []
    for m in (corridor or {"modes": ()})["modes"]:
        typical = next((d for d in m["defaults"] if wanted in d["products"]), None)
        today = [s for s in (b.systems[i] for i in m["systems"]) if s["kind"] not in _NOT_A_LINE and wanted in s["products"]]
        lines = [s for s in today if _on_record(s, view)]
        if not m["connected"] or not (typical or lines):
            continue
        figures = {"cost": _figure(b, typical and typical["cost"], "$/bbl"), "days": _figure(b, typical and typical["transit_days"], "days"),
                   "capacity": _figure(b, m.get("published_capacity") if lines else None, "kb/d")}
        shown = {k: f if f and _public(f["as_of"] or "", view) else None for k, f in figures.items()}
        route = b.routes.get(typical["route_id"]) if typical else None
        trip = None if route is None or typical.get("note") else f"{b.place_name(route.origin)} to {b.place_name(route.destination)}"      # a note marks a blend of several trips
        names, carries = [re.sub(r"\s*\([^)]*\)$", "", s["name"]) for s in lines], [text_name(p) for p in CORE if any(p in s["products"] for s in lines)]
        status = [re.sub(r"\s*\(row ID \d+\)", "", s["status"]) for s in lines if s["status"]] if view is None else []                    # what a line does now, such as a change of product
        gaps = [text for text, true in ((LATER, any(f and not shown[k] for k, f in figures.items())), (LATER_LINES, len(lines) < len(today)), (NOTHING, typical is None)) if true]
        out.append({"mode": m["mode"], "name": NAMES[m["mode"]], **shown, "lines": names, "carries": carries, "trip": trip, "about": _about(names, carries, status, trip, shown, gaps)})
    return out
