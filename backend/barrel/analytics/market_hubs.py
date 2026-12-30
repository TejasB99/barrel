"""Places where barrels trade, each with the public spot price that fits it and the gap to the Gulf Coast.

``data/reference/market_hubs.json`` says what each place is, and which of EIA's daily prices covers it. Most hubs have none:
commercial agencies publish the others, and BARREL may not copy those. Such a hub says so. It never borrows the price of
another market without naming it.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..config import get_settings
from ..core.taxonomy import DataClass
from ..store.repo import Repo
from . import pricing as P
from .flow_data import COMPONENT_GASOLINE
from .lineage import series_ref

#: The products of the hub file, and of the price list, that belong to a product on screen.
_GASOLINE = dict.fromkeys(["GASOLINE", *COMPONENT_GASOLINE], ("GASOLINE",))
TRADED = {**_GASOLINE, "DISTILLATE": ("DISTILLATE", "ULSD"), "ULSD": ("DISTILLATE", "ULSD"), "DIST_LS": ("DISTILLATE",), "DIST_HS": ("DISTILLATE",)}
PRICED = {**_GASOLINE, "DISTILLATE": ("ULSD", "DISTILLATE"), "ULSD": ("ULSD",), "DIST_HS": ("DISTILLATE",)}

_BY_KEY = {d.key: d for d in P.PRICES.values()}
#: What traders hold a price against: the Gulf Coast for products, Brent for WTI. The definitions are those of the spread table.
_AGAINST = {d.legs[0][0]: d for d in P.SPREADS.values() if d.group == "location" or d.id == "WTI_BRENT"}


@lru_cache(maxsize=2)
def _load(path: Path, changed: int) -> dict:
    found = json.loads(path.read_text(encoding="utf-8"))
    return {**found, "sources": {s["id"]: s for s in found["sources"]}}


def reference() -> dict:
    """The file of hubs. An edit to it is picked up at once."""
    path = get_settings().reference_dir / "market_hubs.json"
    return _load(path, path.stat().st_mtime_ns)


def _quantity(value: float, unit: str, data_class: DataClass, day, ref: str | None = None, note: str | None = None) -> dict:
    return {"value": value, "unit": unit, "data_class": data_class, "ref": ref, "period": f"{day:%Y-%m-%d}", "note": note or None}


def _is_of(entry: dict, wanted: tuple[str, ...]) -> bool:
    d = _BY_KEY.get(entry["key"])
    return d is not None and d.product in wanted


def _price(repo: Repo, entry: dict, wanted: tuple[str, ...]) -> dict | None:
    """One price of a hub on its last day, or None if it is of another product or did not exist yet."""
    if not _is_of(entry, wanted):
        return None
    d = _BY_KEY[entry["key"]]
    s = P.price(repo, d.id)
    if s.empty:
        return None
    day, gap = s.index[-1], None
    # A place that only lies in the area of a price has no gap of its own.
    if entry["fit"] == "hub" and (against := _AGAINST.get(d.id)):
        g = P.spread(repo, against.id)
        if len(g):
            gap = {"name": against.formula, "difference": _quantity(float(g.iloc[-1]), against.unit, DataClass.DERIVED, g.index[-1], note=against.note)}
    return {"id": d.id, "name": d.name, "fit": entry["fit"], "gap": gap, "change": float(s.iloc[-1] - s.iloc[-2]) if len(s) > 1 else None,
            "price": _quantity(float(s.iloc[-1]), d.unit, DataClass.REPORTED, day, series_ref(d.key, day), P.note_on(d, day))}


def hubs(repo: Repo, product: str) -> list[dict]:
    """The hubs where a product trades, those with a price of their own first.

    ``left_out`` marks a hub whose price EIA shows, but which the public edition may not pass on. It would be wrong to say that it has none.
    """
    book, traded, wanted, is_public = reference(), TRADED.get(product, (product,)), PRICED.get(product, (product,)), repo.edition == "public"
    out = []
    for h in book["hubs"]:
        if not set(traded) & set(h["products"]):
            continue
        source = book["sources"][h["source_ids"][0]]
        out.append({"id": h["id"], "name": h["name"], "kind": h["type"], "lat": h["lat"], "lon": h["lon"], "region": h["region"], "about": h["what_it_is"],
                    "price_basis": h.get("price_basis"), "place_note": h.get("location_note"), "source": f"{source['publisher']}, {source['title']}", "source_url": source["url"],
                    "prices": [x for e in h["price_series"] if (x := _price(repo, e, wanted))], "left_out": is_public and any(_is_of(e, wanted) for e in h["price_series"])})
    return sorted(out, key=lambda h: not any(p["fit"] == "hub" for p in h["prices"]))
