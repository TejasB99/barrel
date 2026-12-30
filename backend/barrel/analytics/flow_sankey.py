"""Sources, regions and uses as a Sankey diagram in which every node balances.

* **One region**: sources on the left, the region in the middle, uses on the right.
* **The United States**: sources, what each region supplies, what each region uses, and final uses.
  Movements between regions cross between the two middle layers, so the diagram has no loops.

The lines come from the monthly balance. Net receipts are replaced by the movements behind them, and
imports and exports by the countries behind them. Whatever is left over goes into one rounding link, so
the diagram always balances and nothing is hidden.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np
import pandas as pd

from ..core.taxonomy import PADDS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import balances as B
from .flow_data import (
    LIMITATIONS, METHOD, NO_SPLIT, OWN, SOURCE, UNIT, Edge, Grid, abroad_in_text, demand_name, demand_rows, ended_note, grid, in_text, iso, kbd, month_of, percent, period_text,
    published, quantity, region_name, release_info, shares_text, text_name, trade_level,
)
from .lineage import balance_ref

#: Node id, display name, kb/d, EIA series. The id matches the network's nodes, so a link can be found on the map.
Move = tuple[str, str, float, tuple[str, ...]]

_ADDS = {"field_production": "Field production", "refinery_production": "Refinery production", "ethanol_blended": "Ethanol blended", "biofuel_production": "Biofuel plants",
         "adjustments": "EIA adjustment", "transfers": "Transfers to crude", "stock_change": "Stock draw", "imports": "Imports",
         "refinery_inputs": "Net refinery output", "product_supplied": "Implied demand, negative"}
_TAKES = {"refinery_inputs": "Refinery runs", "product_supplied": "Implied demand", "stock_change": "Stock build", "exports": "Exports",
          "field_production": "Field production, negative", "refinery_production": "Refinery production, negative", "ethanol_blended": "Ethanol blended, negative",
          "biofuel_production": "Biofuel plants, negative", "adjustments": "EIA adjustment, negative", "transfers": "Transfers out of crude"}
#: Lines that normally sit on the left. On the right they carry a note that EIA reports them as negative.
_SUPPLY = {"field_production", "refinery_production", "ethanol_blended", "biofuel_production", "adjustments", "transfers", "imports"}
_NEGATIVE_NOTE = "EIA reports this line as negative, so it sits on the other side."
_COUNTRY_GAP = {"imports": "Imports, country not listed", "exports": "Exports, country not listed"}
_COUNTRY_OVER = {"imports": "Imports listed above the total", "exports": "Exports listed above the total"}
_COUNTRY_NOTE = "The countries EIA lists do not add up to its published total for this period. This is the difference."
_WHOLE_NOTE = "Everything that came in, with stock draws, transfers and EIA's adjustment. The balance takes shipments to other regions off receipts and lists stock draws apart, so its supply can be lower."
_ROUNDING = "Rounding and unexplained"
_ROUNDING_NOTE = "EIA rounds every line separately and revises lines at different times. This is what the lines leave over."
#: Country gaps at least this large (kb/d) get their own link. Smaller ones join the rounding link.
_SHOW_GAP = 1.0
#: The lines that are supply and the lines that are use. Movements and trade are too. Stock changes and EIA's corrections are neither.
_COUNTED = {"in": {*OWN, "ethanol_blended", "imports", "imports_gap"}, "out": {"refinery_inputs", "product_supplied", "exports", "exports_gap"}}
_MOVED = {"import", "receipts", "export", "shipments"}


# ---------------------------------------------------------------------------
# One region's month as signed contributions
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _Window:
    g: Grid
    period: pd.Timestamp
    months: int

    @cached_property                # the national diagram asks for it a thousand times
    def rows(self) -> slice:
        pos = self.g.row(self.period)
        return slice(max(0, pos - self.months + 1), pos + 1)

    def mean(self, s: pd.Series) -> float:
        """Average weighted by days. A month EIA left blank adds nothing here, and the rounding link shows the gap."""
        v, d = s.reindex(self.g.index[self.rows]).fillna(0.0).to_numpy(dtype=float), self.g.days[self.rows]
        return float((v * d).sum() / d.sum())

    def column(self, columns: list[int]) -> pd.Series:
        return pd.Series(np.nansum(self.g.values[self.rows][:, columns], axis=1), index=self.g.index[self.rows])


@dataclass
class _Position:
    region: str
    balance: B.Balance
    rows: dict[str, float]          # balance lines, positive where the line adds barrels
    gaps: dict[str, float]          # differences between EIA's own tables, with the same sign
    imports: list[Move]
    exports: list[Move]
    inbound: list[Move]             # from other regions
    outbound: list[Move]
    blank: list[str]                # lines EIA did not report


def _position(repo: Repo, w: _Window, product: str, region: str, group: str) -> _Position:
    g, b = w.g, B.get_balance(repo, product, region, "M")
    lines = b.values.reindex(g.index[w.rows])
    if lines["total_supply"].isna().all() or lines["total_disposition"].isna().all():
        raise LookupError(f"EIA has not reported the {text_name(product)} balance for {in_text(region)} in {w.period:%B %Y}.")
    edges: dict[str, list[int]] = {"import": [], "export": [], "in": [], "out": []}
    for j, e in enumerate(g.edges):
        if e.kind in {"import", "export"} and e.region == region:
            edges[e.kind].append(j)
        elif e.kind == "domestic" and e.mode == "all" and region in (e.origin, e.destination):
            edges["in" if e.destination == region else "out"].append(j)

    rows = {r.id: r.sign * w.mean(b.values[r.id]) for r in b.rows if r.sign and r.id not in {"imports", "exports", "net_receipts"}}
    rows["stock_change"] = -w.mean(b.values["stock_change"])
    imports, exports = _by_partner(w, edges["import"], group), _by_partner(w, edges["export"], group)
    inbound, outbound = _between(w, edges["in"], "origin"), _between(w, edges["out"], "destination")
    gaps = {}
    for id, columns, sign in (("imports", edges["import"], 1), ("exports", edges["export"], -1)):
        if id not in b.values:
            continue
        if columns:
            listed = w.column(columns)
            total = b.values[id].reindex(listed.index).fillna(listed)      # a total EIA left blank is not a gap
            gaps[id] = sign * (w.mean(total) - w.mean(listed))
        else:
            rows[id] = sign * w.mean(b.values[id])                         # EIA does not name the countries here, so show one line
    if "net_receipts" in b.values:
        gaps["movements"] = w.mean(b.values["net_receipts"]) - _volume(inbound) + _volume(outbound)
    # With every line reported, this equals EIA's own reconciliation residual with its sign changed.
    gaps["residual"] = -(sum(rows.values()) + sum(gaps.values()) + _volume(imports) - _volume(exports) + _volume(inbound) - _volume(outbound))
    blank = [r.label for r in b.rows if (r.sign or r.id == "stock_change") and lines[r.id].isna().any()]
    return _Position(region, b, rows, gaps, imports, exports, inbound, outbound, blank)


def _volume(moves: list[Move]) -> float:
    return sum(v for _, _, v, _ in moves)


def _by_partner(w: _Window, columns: list[int], group: str) -> list[Move]:
    """Trade by trade region or by country, largest first."""
    found: dict[str, tuple[str, list[int]]] = {}
    for j in columns:
        p = w.g.edges[j].partner
        id, name = (f"TR:{p.trade_region}", p.trade_region) if group == "region" else (p.id, p.name)
        found.setdefault(id, (name, []))[1].append(j)
    moves = [(id, name, w.mean(w.column(js)), tuple(k for j in js if np.nansum(w.g.values[w.rows, j]) > 0 for k in w.g.edges[j].keys)) for id, (name, js) in found.items()]
    return sorted((m for m in moves if m[2] > 0), key=lambda m: -m[2])


def _between(w: _Window, columns: list[int], end: str) -> list[Move]:
    """Movements to or from the other regions, largest first."""
    moves = []
    for j in columns:
        e: Edge = w.g.edges[j]
        place = getattr(e, end)
        moves.append((place, region_name(place), w.mean(w.column([j])), e.keys))
    return sorted((m for m in moves if m[2] > 0), key=lambda m: -m[2])


# ---------------------------------------------------------------------------
# Nodes and links
# ---------------------------------------------------------------------------
class _Chart:
    def __init__(self, period: pd.Timestamp, months: int):
        self.period, self.months = period, months
        self.nodes: dict[str, dict] = {}
        self.links: list[dict] = []

    def node(self, id: str, name: str, kind: str, layer: int, place: str | None = None, note: str | None = None) -> str:
        self.nodes.setdefault(id, {"id": id, "name": name, "kind": kind, "layer": layer, "place": place, "note": note})
        return id

    def link(self, source: str, target: str, value: float, name: str, data_class: DataClass = DataClass.DERIVED, *, ref: str | None = None, keys=(),
             edge: str | None = None, note: str | None = None) -> None:
        if value > 1e-9:
            volume = quantity(value, UNIT, data_class, self.period, ref, note)
            self.links.append({"source": source, "target": target, "name": name, "volume": volume, "keys": list(keys), "edge": edge, "share": None})

    def move(self, source: str, target: str, value: float, name: str, keys: tuple[str, ...], edge: str) -> None:
        """A link that EIA publishes as a movement or as trade."""
        cls, ref = published(keys, self.period, self.months)
        self.link(source, target, value, name, cls, ref=ref, keys=keys, edge=edge)

    def balance_row(self, source: str, target: str, value: float, p: _Position, id: str, name: str, note: str | None) -> None:
        """A link that is one line of the monthly balance."""
        if self.months > 1:
            self.link(source, target, value, name, note=note)
        else:
            self.link(source, target, value, name, p.balance.row(id).data_class, ref=balance_ref(p.balance, id, self.period), note=note)

    def error(self) -> float:
        """Largest imbalance at any node with links on both sides, in kb/d."""
        into: dict[str, float] = {}
        out: dict[str, float] = {}
        for x in self.links:
            into[x["target"]] = into.get(x["target"], 0.0) + x["volume"]["value"]
            out[x["source"]] = out.get(x["source"], 0.0) + x["volume"]["value"]
        return max((abs(into[n] - out[n]) for n in into.keys() & out.keys()), default=0.0)


def _lines(chart: _Chart, p: _Position, centre: dict[bool, str], last: int, skip: tuple[str, ...] = (), where: str = "") -> None:
    """Balance lines and gaps of one region. ``centre[True]`` receives what adds barrels, ``centre[False]`` gives what takes them."""
    def draw(id: str, value: float, name: str, kind: str, note: str | None, row: bool) -> None:
        adds = value > 0
        node = chart.node(f"{'in' if adds else 'out'}:{id}", name, kind, 0 if adds else last, note=note)
        ends = (node, centre[True]) if adds else (centre[False], node)
        if row:
            chart.balance_row(*ends, abs(value), p, id, name + where, note)
        else:
            chart.link(*ends, abs(value), name + where, note=note)

    for id, v in p.rows.items():
        if v and id not in skip:
            adds = v > 0
            kind = {"imports": "import", "exports": "export"}.get(id, "supply" if adds else "use")
            name = (_ADDS if adds else _TAKES).get(id, p.balance.row(id).label)
            if id == "refinery_inputs" and not adds and p.balance.product != "CRUDE":
                name = "Blended into fuel"                    # ethanol and other biofuels are not run through a refinery
            usual = adds == (id in _SUPPLY) or id == "stock_change"
            draw(id, v, name, kind, None if usual else _NEGATIVE_NOTE, True)
    small = 0.0
    for id, v in p.gaps.items():
        if id in _COUNTRY_GAP and abs(v) >= _SHOW_GAP:
            names = _COUNTRY_GAP if (v > 0) == (id == "imports") else _COUNTRY_OVER
            draw(f"{id}_gap", v, names[id], "gap", _COUNTRY_NOTE, False)
        else:
            small += v
    if small:
        draw("rounding", small, _ROUNDING, "gap", _ROUNDING_NOTE, False)


def _regional(chart: _Chart, p: _Position) -> None:
    centre = chart.node(p.region, REGIONS[p.region].short, "region", 1, p.region, note=_WHOLE_NOTE)
    _lines(chart, p, {True: centre, False: centre}, 2)
    for place, name, v, keys in p.imports:
        chart.move(chart.node(f"in:{place}", name, "import", 0, place), centre, v, f"Imports from {abroad_in_text(name)}", keys, f"{place}>{p.region}")
    for place, name, v, keys in p.inbound:
        chart.move(chart.node(f"in:{place}", name, "receipts", 0, place), centre, v, f"Receipts from {in_text(place)}", keys, f"{place}>{p.region}")
    for place, name, v, keys in p.exports:
        chart.move(centre, chart.node(f"out:{place}", name, "export", 2, place), v, f"Exports to {abroad_in_text(name)}", keys, f"{p.region}>{place}")
    for place, name, v, keys in p.outbound:
        chart.move(centre, chart.node(f"out:{place}", name, "shipments", 2, place), v, f"Shipments to {in_text(place)}", keys, f"{p.region}>{place}")
    _shares(chart, p)


def _shares(chart: _Chart, p: _Position) -> None:
    """Each source as a share of supply, and each use as a share of use, in percent.

    Supply is the same here as in ``flows.dependency`` and ``flows.corridor``, so one corridor has one share on every
    panel. The region's node also holds stock draws and corrections, and a share of that would be a second answer.
    """
    def counted(side: str, end: str, centre: str) -> list[dict]:
        return [x for x in chart.links if x[centre] == p.region and ((n := chart.nodes[x[end]])["kind"] in _MOVED or n["id"].removeprefix(f"{side}:") in _COUNTED[side])]

    came, went = counted("in", "source", "target"), counted("out", "target", "source")
    for links, whole in ((came, sum(v for _, v in _supply(p))), (went, sum(x["volume"]["value"] for x in went))):
        for x in links:
            x["share"] = percent(x["volume"]["value"], whole)


def _supply(p: _Position) -> list[tuple[str, float]]:
    """What a region had before stock changes, by source, in kb/d."""
    imports = _volume(p.imports) + p.gaps.get("imports", 0.0) + p.rows.get("imports", 0.0)      # EIA's total, also when the countries do not add up to it
    return [("own production", sum(max(0.0, p.rows.get(r, 0.0)) for r in OWN)), ("ethanol blended in", max(0.0, p.rows.get("ethanol_blended", 0.0))),
            ("imports", max(0.0, imports)), ("other US regions", _volume(p.inbound))]


def _national(chart: _Chart, positions: list[_Position], country: _Position | None) -> None:
    """``country`` is the national position when EIA names the origin of imports for the whole country only (crude)."""
    middle = 1 if country is None else 2                       # crude has one more layer: all imports together
    last = middle + 2
    if country is not None:
        hub = chart.node("hub:imports", "Imports", "import", 1, note="EIA publishes crude imports by country for the United States, and total crude imports for each region.")
        for place, name, v, keys in country.imports:
            chart.move(chart.node(f"in:{place}", name, "import", 0, place), hub, v, f"Imports from {abroad_in_text(name)}", keys, f"{place}>US")
        gap = sum(p.rows.get("imports", 0.0) for p in positions) - _volume(country.imports)
        if gap > 0:
            chart.link(chart.node("in:imports_gap", _COUNTRY_GAP["imports"], "gap", 0, note=_COUNTRY_NOTE), hub, gap, _COUNTRY_GAP["imports"], note=_COUNTRY_NOTE)
        else:
            chart.link(hub, chart.node("out:imports_gap", _COUNTRY_OVER["imports"], "gap", last, note=_COUNTRY_NOTE), -gap, _COUNTRY_OVER["imports"], note=_COUNTRY_NOTE)
    for p in positions:
        short = REGIONS[p.region].short
        sup = chart.node(f"sup:{p.region}", f"{short} supply", "region", middle, p.region)
        use = chart.node(f"use:{p.region}", f"{short} use", "region", middle + 1, p.region)
        _lines(chart, p, {True: sup, False: use}, last, ("imports",) if country else (), f", {short}")
        if country is not None:
            chart.balance_row("hub:imports", sup, p.rows.get("imports", 0.0), p, "imports", f"Imports, {short}", None)
        for place, name, v, keys in p.imports:
            chart.move(chart.node(f"in:{place}", name, "import", 0, place), sup, v, f"Imports from {abroad_in_text(name)}, {short}", keys, f"{place}>{p.region}")
        for place, name, v, keys in p.exports:
            chart.move(use, chart.node(f"out:{place}", name, "export", last, place), v, f"Exports to {abroad_in_text(name)}, {short}", keys, f"{p.region}>{place}")
    for p in positions:                                         # the middle: what stays, and what crosses to other regions
        short, sup, use = REGIONS[p.region].short, f"sup:{p.region}", f"use:{p.region}"
        own = sum(x["volume"]["value"] for x in chart.links if x["target"] == sup)
        for place, name, v, keys in p.outbound:
            chart.move(sup, f"use:{place}", v, f"{short} to {name}", keys, f"{p.region}>{place}")
        kept = own - _volume(p.outbound)
        if kept >= 0:
            chart.link(sup, use, kept, f"Stays in {in_text(p.region)}")
        else:
            note = f"{in_text(p.region, start=True)} shipped more than it made and imported, so it passed on barrels it received from other regions."
            name = f"Received and shipped on, {short}"
            chart.link(chart.node("in:passed", "Received and shipped on", "transit", 0, note=note), sup, -kept, name, note=note)
            chart.link(use, chart.node("out:passed", "Received and shipped on", "transit", last, note=note), -kept, name, note=note)


# ---------------------------------------------------------------------------
# The public function
# ---------------------------------------------------------------------------
def sankey(repo: Repo, product: str, region: str, at: str | None = None, *, group: str = "region", months: int = 1) -> dict:
    """Where one region's barrels come from and go, or the whole country as five connected regions."""
    if product in NO_SPLIT:
        raise ValueError(NO_SPLIT[product].replace("Shares of supply are not", "A supply and use diagram is not"))
    if region in SUBPADDS:
        raise ValueError(f"EIA publishes too little about {REGIONS[region].name} to draw all that comes in and goes out. Choose East Coast (P1) instead.")
    g = grid(repo, product)
    period = month_of(repo, at, g)
    w, chart = _Window(g, period, months), _Chart(period, months)
    if region == "US":
        positions = [_position(repo, w, product, r, group) for r in PADDS]
        _national(chart, positions, None if trade_level(g, "import") == "PADD" else _position(repo, w, product, "US", group))
        headline = _national_headline(product, positions, period, months)
    else:
        positions = [_position(repo, w, product, region, group)]
        _regional(chart, positions[0])
        headline = _regional_headline(product, positions[0], period, months)
    error = chart.error()
    if error > 1e-6:
        raise RuntimeError(f"The {text_name(product)} diagram for {region} in {period:%B %Y} is out of balance by {error:.6f} kb/d.")
    notes = ended_note(repo, g)
    if any(x["volume"]["note"] == _NEGATIVE_NOTE for x in chart.links):
        notes.append("EIA reports some lines as negative. They sit on the other side of the diagram.")
    if any(n["kind"] == "transit" for n in chart.nodes.values()):
        notes.append("Some regions pass on barrels they received. A pair of nodes shows those barrels, so the diagram has no loops.")
    blank = [f"{', '.join(x.lower() for x in p.blank)} ({REGIONS[p.region].short})" for p in positions if p.blank and abs(p.gaps["residual"]) >= _SHOW_GAP]
    if blank:
        notes.append(f"EIA left these lines blank, so the unexplained link is larger than usual: {'; '.join(blank)}.")
    used = {x for link in chart.links for x in (link["source"], link["target"])}
    return {
        "product": product, "region": region, "period": iso(period), "months": months, "group": group, **release_info(period), "source": SOURCE, "headline": headline,
        "nodes": [n for n in chart.nodes.values() if n["id"] in used], "links": sorted(chart.links, key=lambda x: -x["volume"]["value"]), "balance_error": error,
        "notes": notes, "method": METHOD, "limitations": LIMITATIONS,
    }


def _regional_headline(product: str, p: _Position, period: pd.Timestamp, months: int) -> str:
    parts, when = _supply(p), period_text(period, months)
    supply, taken = sum(v for _, v in parts), "shipments and stock changes" if p.outbound else "stock changes"      # the balance strip shows supply after shipments
    text = (f"In {when}, {in_text(p.region)} had {kbd(supply)} kb/d of {text_name(product)} supply before {taken}: {shares_text(parts)}." if supply > 0
            else f"EIA reported no {text_name(product)} supply for {in_text(p.region)} in {when}.")
    use = -sum(p.rows.get(r, 0.0) for r in demand_rows(product))
    return text + (f" {demand_name(product).capitalize()} took {kbd(use)} kb/d." if use > 0 else "")


def _national_headline(product: str, positions: list[_Position], period: pd.Timestamp, months: int) -> str:
    moves = [(p.region, place, v) for p in positions for place, _, v, _ in p.outbound]
    text = f"In {period_text(period, months)}, {kbd(sum(v for _, _, v in moves))} kb/d of {text_name(product)} moved between regions."
    if moves:
        o, d, v = max(moves, key=lambda m: m[2])
        text += f" The largest movement ran from {in_text(o)} to {in_text(d)}, with {kbd(v)} kb/d."
    return text
