"""Who supplies whom: movements between regions, imports by origin and exports by destination.

EIA publishes monthly movements between PADDs (all modes, pipeline, tanker and barge, and rail
for crude and biofuels), imports by country of origin and exports by country of destination.
This module turns all of them into one normalised edge: origin, destination, product, mode,
volume, data class, the EIA series behind it, its seasonal context and its highest month in the
last five years.

Five rules hold everywhere:

* Movements are between regions. EIA does not say which pipeline, tanker or train carried the
  barrels, so an edge is never attached to a named line.
* The highest month observed is not a capacity. Flows also stop rising when the economics do.
* Missing is not zero. A corridor that EIA does not report stays empty. Trade by country is the one
  exception: when the listed countries add up to the published total, the others had no trade that
  month. When they fall short, a country that is not listed stays empty too. An average over several
  months or years counts a blank month as nothing moved, because EIA leaves out what it has nothing to
  report for. Skipping those months would overstate every corridor that runs now and then.
* A past view knows nothing about later months: no volume, no new country and no new corridor.
* Every total that can be checked is checked. ``conservation`` compares receipts, shipments and
  net receipts, and the Sankey balances to the last barrel.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from ..core.calendar import EASTERN
from ..core.taxonomy import PADDS, PRODUCTS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import balances as B
from . import seasonality as S
from .flow_data import (
    CANADA_NOTE, COMPONENT_GASOLINE, CORE, HIGH_MONTHS, HIGH_NOTE, LIMITATIONS, METHOD, MODE_NAMES, MODES, NO_SPLIT, NOT_LISTED_LINE, NOT_LISTED_NOTE, OWN, SOURCE, SPEC,
    TRADE_REGIONS, TYPICAL, UNAVAILABLE, UNIT, UNSURE_NOTE, abroad_in_text, conservation, context, cover_text, Edge, Grid, balance_of, demand_name, demand_rows, edge_stats, ended_note,
    grid, highest, in_text, iso, kbd, month_of, no_countries, num, parse_day, partner_table, percent, period_text, plot_line, published, published_lines, published_total, quantity,
    region_name, release_info, remainder, row_total, seasonal_of, share_text, shares_text, short_list_note, supply_frame, text_name, trade_hubs, trade_level, trailing, window_mean,
)
from .flow_routes import in_short, routes
from .flow_sankey import sankey  # noqa: F401  (part of this module's interface)
from .lineage import balance_ref


# ---------------------------------------------------------------------------
# The network: nodes and edges for one month
# ---------------------------------------------------------------------------
@dataclass
class _Selection:
    """Edges to show, with their monthly values."""

    edges: list[Edge] = field(default_factory=list)
    columns: list[np.ndarray] = field(default_factory=list)         # one column for each edge, blank where EIA reported nothing
    counted: list[np.ndarray] = field(default_factory=list)         # the same for averages: a blank month counts as nothing moved
    members: list[list[int]] = field(default_factory=list)          # grid columns that a grouped edge adds up

    def add(self, e: Edge, members: list[int], column: np.ndarray, counted: np.ndarray) -> None:
        self.edges.append(e)
        self.columns.append(column)
        self.counted.append(counted)
        self.members.append(members)

    def only(self, region: str) -> _Selection:
        """The edges that start or end in one region."""
        keep = [i for i, e in enumerate(self.edges) if region in (e.origin, e.destination)]
        return _Selection(*([part[i] for i in keep] for part in (self.edges, self.columns, self.counted, self.members)))


def _select(g: Grid, scope: str, mode: str, by_mode: bool, group: str) -> _Selection:
    sel, tables = _Selection(), (g.table(1), g.table(2))
    if scope in {"domestic", "all"}:
        for o, d in ((o, d) for o in PADDS for d in PADDS if f"{o}>{d}" in g.column):
            whole = g.column[f"{o}>{d}"]
            split = [g.column[f"{o}>{d}:{m}"] for m in MODES if f"{o}>{d}:{m}" in g.column]
            for j in split if by_mode or mode != "all" else [whole]:
                if mode in {"all", g.edges[j].mode}:
                    sel.add(g.edges[j], [j], *(t[:, j] for t in tables))
            if by_mode and mode == "all":
                columns = [whole, *split]
                keys = tuple(k for j in columns for k in g.edges[j].keys)
                sel.add(Edge(f"{o}>{d}:other", "domestic", o, d, "other", d, keys, DataClass.DERIVED), columns, *(remainder(g, whole, split, t) for t in tables))
    for kind in ("import", "export") if mode == "all" else ():
        if scope not in {f"{kind}s", "trade", "all"}:
            continue
        level = PADDS if trade_level(g, kind) == "PADD" else ("US",)
        together: dict[tuple[str, str], list[int]] = {}
        for j, e in enumerate(g.edges):
            if e.kind == kind and e.region in level:
                if group == "country":
                    sel.add(e, [j], *(t[:, j] for t in tables))
                else:
                    together.setdefault((f"TR:{e.partner.trade_region}", e.region), []).append(j)
        for (place, region), columns in together.items():
            o, d = (place, region) if kind == "import" else (region, place)
            keys = tuple(k for j in columns for k in g.edges[j].keys)
            sel.add(Edge(f"{o}>{d}", kind, o, d, "trade", region, keys, DataClass.DERIVED), columns, *(row_total(t[:, columns]) for t in tables))
    return sel


def select(g: Grid) -> _Selection:
    """Every route between regions, and trade by world region: the same set that ``network`` shows by default."""
    return _select(g, "all", "all", False, "region")


def network(repo: Repo, product: str, at: str | None = None, *, scope: str = "all", mode: str = "all", by_mode: bool = False,
            region: str | None = None, group: str = "region", months: int = 1) -> dict:
    """Nodes and edges for one month, or for the average of the last ``months`` months."""
    g = grid(repo, product)
    period = month_of(repo, at, g)
    sel, one = _select(g, scope, mode, by_mode, group), None if region == "US" else region             # the whole country is every movement
    if one:
        sel = sel.only(one)
    edges = _edges(repo, g, sel, product, period, months) if sel.edges else []
    return {
        "product": product, "period": iso(period), "months": months, "scope": scope, "mode": mode, "by_mode": by_mode, "region": region, "group": group,
        **release_info(period), "source": SOURCE, "headline": _network_headline(g, product, period, months, one),
        "nodes": _nodes(repo, product, period, months, edges), "edges": edges,
        "conservation": conservation(repo, product, period) if scope in {"domestic", "all"} else None,
        "unavailable": [{**u, "reason": _IN_DETAIL.get(u["field"], u["reason"])} for u in unavailable()], "notes": ended_note(repo, g) + _network_notes(g, scope, mode, period, months, one, edges), "method": METHOD, "limitations": LIMITATIONS,
    }


#: EIA's raw file has 104 rail series with Canada at one end. The series map does not load them.
NO_TRADE_MODES = "EIA does not split imports and exports by mode, except rail to and from Canada, which BARREL does not hold."


#: All corridors at once have no cost, time or capacity. One corridor can have typical ones, so the reasons point there.
_IN_DETAIL = {
    "capacity": "EIA does not publish how much each corridor can carry, and the highest observed month is not a capacity. "
                "The detail of a corridor gives the published capacity of its pipelines, where BARREL has one.",
    "transportation cost": "EIA reports no costs with these movements. The detail of a corridor gives the tariff or freight of a typical trip, where BARREL has one.",
    "transit time": "EIA reports no travel times. The detail of a corridor gives the time of a typical trip, where BARREL has one.",
}


def unavailable(domestic: bool = True, known: list[dict] | None = None) -> list[dict]:
    """What a trader would want to see on an edge and public data cannot give, with the reason.

    ``known`` holds the routes on public record for a corridor. A gap they fill is not listed again. What they cannot tell is listed instead.
    """
    filled = {f for f, part in _FILLS.items() if any(r[part] for r in known or ())}
    gaps = [(f, r) for f, r in UNAVAILABLE if f not in filled and (domestic or f != "truck movements")]
    return [{"field": f, "data_class": DataClass.UNAVAILABLE, "reason": r} for f, r in (TYPICAL if known else []) + gaps]


#: The part of a route on record that answers each gap.
_FILLS = {"capacity": "capacity", "transportation cost": "cost", "transit time": "days", "product compatibility": "carries"}


def _edges(repo: Repo, g: Grid, sel: _Selection, product: str, period: pd.Timestamp, months: int) -> list[dict]:
    pos, table, monthly = g.row(period), g.table(months), np.column_stack(sel.columns)
    past = trailing(np.column_stack(sel.counted), g.days, months)
    ctx = context(monthly if months == 1 else past, pos, past=past)
    top, top_month = highest(monthly, pos, g.index)
    listed = g.listed[max(0, pos - months + 1): pos + 1]
    supply = {}
    for r in {e.destination for e in sel.edges} & {"US", *PADDS}:
        frame = supply_frame(repo, product, r)
        supply[r] = None if frame is None else window_mean(frame["supply"], period, months)
    out, view = [], _day_of_view(repo)
    for i, e in enumerate(sel.edges):
        value = num(ctx["value"][i])
        if e.kind != "domestic" and not value:
            continue                                      # a country with no trade would only clutter the map
        if not value and not num(top[i]):
            continue                                      # nothing reported in five years
        cls, ref = published(e.keys, period, months)
        members = []
        if e.id.startswith("TR:") or e.destination.startswith("TR:"):
            now = trailing(table[:, sel.members[i]], g.days, months)[pos]
            members = [{"id": g.edges[j].partner.id, "name": g.edges[j].partner.name, "value": float(x), "data_class": published(g.edges[j].keys, period, months)[0]} for j, x in zip(sel.members[i], now) if x > 0]
        out.append({
            "id": e.id, "kind": e.kind, "origin": e.origin, "destination": e.destination, "origin_name": end_name(e, e.origin), "destination_name": end_name(e, e.destination),
            "product": product, "mode": e.mode, "mode_name": MODE_NAMES[e.mode], "volume": edge_stats(ctx, i, cls, period, ref),
            "high": _high(value, top[i], top_month[i]), "destination_share": percent(value, supply.get(e.destination)),
            "keys": list(e.keys), "members": sorted(members, key=lambda m: -m["value"]), "months_reported": int(listed[:, sel.members[i]].any(axis=1).sum()),
            "ways": _ways(e, product, view),
        })
    return sorted(out, key=lambda e: -(e["volume"]["value"] or 0))


def _day_of_view(repo: Repo) -> date | None:
    """The day the reader is looking from, where EIA works. None for today."""
    return None if repo.as_of is None else repo.as_of.astimezone(EASTERN).date()


def _ways(e: Edge, product: str, view: date | None) -> list[dict]:
    """What public sources say about a trip along this movement. A movement by one mode gets the entry of that mode, and the total gets all of them."""
    home, other = (e.origin, e.destination) if e.kind == "domestic" else (e.region, e.partner.trade_region if e.partner else (e.origin if e.kind == "import" else e.destination).removeprefix("TR:"))
    return [in_short(w) for w in routes(product, e.kind, home, other, view) if e.mode in {"all", "trade", w["mode"]}]


def _high(value: float | None, top: float, month: str | None) -> dict:
    return {"value": num(top), "month": month, "share": percent(value, top), "months": HIGH_MONTHS, "note": HIGH_NOTE}


def end_name(e: Edge, id: str) -> str:
    return region_name(id) if id in REGIONS or id.startswith("TR:") or e.partner is None else e.partner.name


def _nodes(repo: Repo, product: str, period: pd.Timestamp, months: int, edges: list[dict]) -> list[dict]:
    """The places at the ends of the edges. Regions carry their published totals."""
    ids = {x for e in edges for x in (e["origin"], e["destination"])}
    partners, hubs, out = {p.id: p for p in partner_table().values()}, trade_hubs(), []
    empty = dict.fromkeys(("long_name", "place", "iso3", "trade_region", "note", "receipts", "shipments", "net_receipts", "imports", "exports"))
    totals = _totals(repo, product, period, months)
    for id in ("US", *PADDS) if "US" in ids else PADDS:
        r = REGIONS[id]
        note = "This point stands for the whole region." if id != "US" else "EIA gives this trade for the country as a whole, so lines end at one point."
        out.append({**empty, "id": id, "kind": "region", "name": r.short, "long_name": r.name, "lon": r.centroid[0], "lat": r.centroid[1], "note": note,
                    **totals[id]})
    for id in sorted(ids - set(REGIONS)):
        group = id.removeprefix("TR:") if id.startswith("TR:") else None
        p = hubs.get(group) if group else partners.get(id)
        if group:
            note = "These countries are spread around the world, so they have no single point on the map."
            if p:
                note = f"The point marks {p.place}. It stands for every country in {group}."
        else:
            note = (p.note or None) if p else "BARREL has no position for this country yet, so it is not on the map."
        where = {"lon": p.lon, "lat": p.lat, "place": p.place} if p else {"lon": None, "lat": None}
        out.append({**empty, "id": id, "kind": "trade_region" if group else "partner", "name": group or (p.name if p else id.removeprefix("EIA:")), **where,
                    "iso3": p.iso3 if p and not group else None, "trade_region": group or (p.trade_region if p else "Other"), "note": note})
    return out


def _totals(repo: Repo, product: str, period: pd.Timestamp, months: int) -> dict[str, dict]:
    """Published totals of every region. A window longer than a month is an average that BARREL calculated."""
    out: dict[str, dict] = {r: {} for r in ("US", *PADDS)}
    for name in ("receipts", "shipments", "net_receipts", "imports", "exports"):
        lines, counted = published_lines(repo, product, name)
        for r, (keys, line) in lines.items():
            if r == "US" and name in {"receipts", "shipments"}:
                continue
            cls, ref = published(keys, period, months)
            if months == 1:
                out[r][name] = quantity(line.get(period), UNIT, cls, period, ref or _balance_link(balance_of(repo, product, r), name, period))
            else:
                out[r][name] = quantity(window_mean(counted[r], period, months), UNIT, cls, period)
    return out


def _balance_link(b: B.Balance | None, row: str, period: pd.Timestamp) -> str | None:
    """Reference to a balance line. It shows how the two parts of total gasoline were added."""
    return balance_ref(b, row, period) if b is not None and row in b.values and period in b.values.index else None


def _network_headline(g: Grid, product: str, period: pd.Timestamp, months: int, region: str | None) -> str | None:
    """One sentence a trader can check. It always covers every mode, whatever the filters show."""
    pos = g.row(period)
    name = text_name(product)
    now = trailing(g.table(months), g.days, months)[pos]
    moves = {(e.origin, e.destination): float(now[j]) for j, e in enumerate(g.edges) if e.kind == "domestic" and e.mode == "all" and now[j] > 0}
    if region in PADDS:
        came = {o: v for (o, d), v in moves.items() if d == region}
        went = {d: v for (o, d), v in moves.items() if o == region}
        if not came and not went:
            return None
        got, sent = (kbd(sum(x.values())) for x in (came, went))
        text = f"In {period_text(period, months)}, {in_text(region)} "
        if came and went:
            text += f"received {got} kb/d of {name} from other regions and shipped {sent} kb/d to them."
        elif came:
            text += f"received {got} kb/d of {name} from other regions. EIA reported no shipments to them."
        else:
            text += f"shipped {sent} kb/d of {name} to other regions. EIA reported no receipts from them."
        if came:
            o = max(came, key=came.get)
            text += f" Its largest supplier was {in_text(o)}, with {kbd(came[o])} kb/d."
        return text
    if not moves:
        return None
    total = sum(moves.values())
    by_origin: dict[str, float] = {}
    for (o, _), v in moves.items():
        by_origin[o] = by_origin.get(o, 0.0) + v
    top = max(by_origin, key=by_origin.get)
    (o, d), v = max(moves.items(), key=lambda x: x[1])
    return (f"In {period_text(period, months)}, regions moved {kbd(total)} kb/d of {name} between themselves. "
            f"{in_text(top, start=True)} shipped {share_text(100 * by_origin[top] / total)} of it. "
            f"The largest corridor ran from {in_text(o)} to {in_text(d)}, with {kbd(v)} kb/d.")


def _network_notes(g: Grid, scope: str, mode: str, period: pd.Timestamp, months: int, region: str | None, edges: list[dict]) -> list[str]:
    notes = []
    if mode != "all" and scope in {"imports", "exports", "trade", "all"}:
        notes.append(f"{NO_TRADE_MODES} So trade is hidden while a mode is selected.")
    if scope in {"imports", "trade", "all"} and trade_level(g, "import") == "US" and any(e["kind"] == "import" for e in edges):
        notes.append(f"EIA lists {text_name(g.product)} imports by country for the whole United States, not for the region where they entered. "
                     "Each region's total imports are shown on its node.")
    gaps = {k: g.short_by(*k, g.row(period), months) for k in g.missing if mode == "all" and scope in {f"{k[0]}s", "trade", "all"}
            and (k[1] == region if region else (k[1] == "US") == (trade_level(g, k[0]) == "US"))}
    held, short = {e.kind for e in g.edges}, []
    for (kind, r), gap in gaps.items():
        if gap >= 1 and kind in held:
            short.append(f"{kbd(gap)} kb/d of {kind}s {'into' if kind == 'import' else 'from'} {in_text(r)}")
        elif gap >= 1:                                     # BARREL has no list at all, so the reason comes first
            notes.append(f"{no_countries(g.product, kind, r)} This leaves {kbd(gap)} kb/d of {kind}s off the map.")
    if short:
        notes.append(f"Some trade is missing from the map, because no country is listed for it: {', '.join(short)}.")
    ends = {x for e in edges for x in (e["origin"], e["destination"])}
    if ends & {"CAN-E", "CAN-W", "TR:Eastern Canada", "TR:Western Canada"}:
        notes.append(CANADA_NOTE)
    if months > 1:
        notes.append(f"Volumes are the average of the {months} months to the month shown, weighted by days. A month that EIA left blank counts as nothing moved. "
                     "Months before EIA began to list a flow are left out.")
    if g.product == "TOTAL" and any(e["mode"] == "other" for e in edges):
        notes.append("EIA does not itemise rail for total petroleum, so rail appears as not itemised by mode.")
    return notes


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------
DEPENDENCY_METHOD = [
    "Supply is own production, ethanol blended into gasoline, imports, and gross receipts from other regions. Gross receipts include barrels that the region passes on. "
    "Stock draws and EIA's balancing adjustment are left out, because neither is a source of barrels. "
    "For crude, the unfinished oils and gas liquids that EIA counts as transfers are left out too.",
    "Own production cover is production divided by implied demand (refinery runs for crude). "
    "Ethanol is not counted as production, so for gasoline the figure leaves it out.",
    "Concentration is the Herfindahl index: square the share of each source and add them up. 10,000 means one source. "
    "Divide 10,000 by the index to get the number of equal-sized sources that would give the same figure.",
    "The outside index covers imports and receipts from other regions. The full index counts own production, and ethanol for gasoline, as further sources. "
    "Imports from countries that are not listed count as one source.",
]
CRUDE_ORIGINS = ("BARREL holds crude imports by country for the United States only. "
                 "EIA's lists of countries by region go by where the refinery is, not by where the crude entered.")
BELOW_ZERO = "EIA works this out as what is left after every other line. So late or missing reports can push it below zero."
SOURCES = {"production": "Own production", "ethanol": "Ethanol blended", "imports": "Imports", "receipts": "Other US regions"}
_OWN_SOURCES = {"production", "ethanol"}
#: All imports of a region, where BARREL holds no list of countries for it.
NOT_KNOWN = "Imports, country not known"


def _no_origins(product: str, kind: str, region: str) -> str:
    """Why there is no list of countries for this region."""
    return CRUDE_ORIGINS if (product, kind) == ("CRUDE", "import") and region != "US" else no_countries(product, kind, region)


@dataclass
class _Supply:
    """Monthly supply of one region, split into separate sources."""

    table: pd.DataFrame             # shares, cover, concentration, supply and demand by month
    volumes: np.ndarray             # months of the grid by source
    sources: list[tuple[str, str]]  # id and name of each source
    known: bool                     # False where EIA does not name the countries


def _supply(repo: Repo, g: Grid, product: str, region: str) -> _Supply:
    frame = supply_frame(repo, product, region)
    if frame is None:
        raise ValueError(NO_SPLIT.get(product, f"EIA publishes no balance for {REGIONS[region].name}."))
    cols = [frame[p].clip(lower=0).reindex(g.index).to_numpy() for p in SOURCES if p in _OWN_SOURCES and p in frame]
    names = [(p, SOURCES[p]) for p in SOURCES if p in _OWN_SOURCES and p in frame]
    countries = False
    for j, e in enumerate(g.edges):
        if (e.kind == "domestic" and e.mode == "all" or e.kind == "import") and e.destination == region:
            cols.append(g.values[:, j])
            names.append((e.id, end_name(e, e.origin)))
            countries = countries or e.kind == "import"
    known = countries or not frame["imports"].fillna(0).max() > 0
    if not known:                                          # BARREL holds the total but not the countries, so imports stay one block
        cols.append(frame["imports"].reindex(g.index).to_numpy())
        names.append(("imports", NOT_KNOWN))
    else:                                                  # barrels in EIA's total that no listed country supplied count as one more source
        cols.append(g.missing["import", region])
        names.append(("imports", "Imports, country not listed"))
    volumes = np.column_stack(cols)

    s, out = frame["supply"], pd.DataFrame(index=frame.index)
    for part in SOURCES:
        if part in frame:
            out[f"{part}_share"] = (100 * frame[part].clip(lower=0) / s).where(s > 0)
    out["production_cover"] = (100 * frame["production"] / frame["demand"]).where(frame["demand"] > 0)
    if known:
        outside = [i for i, (id, _) in enumerate(names) if id not in _OWN_SOURCES]
        blind = _before_list(g, region)
        for name, columns in (("hhi_outside", outside), ("hhi", list(range(len(names))))):
            out[name] = pd.Series(np.where(blind, np.nan, _herfindahl(volumes[:, columns])), index=g.index).reindex(out.index)
    out["supply"], out["demand"] = s, frame["demand"]
    return _Supply(out, volumes, names, known)


def _before_list(g: Grid, region: str) -> np.ndarray:
    """Months with imports before EIA began to list the countries. Nobody can say how concentrated supply was then."""
    return (g.missing["import", region] > 0) & ~g.covered["import", region]


def _herfindahl(volumes: np.ndarray) -> np.ndarray:
    """10,000 times the sum of squared shares in each month. Empty where there was no supply."""
    v = np.nan_to_num(volumes, nan=0.0)
    total = v.sum(axis=1)
    return np.where(total > 0, 10000 * (v**2).sum(axis=1) / np.where(total > 0, total, 1.0)**2, np.nan)


def _largest(s: _Supply, pos: int, supply: float | None) -> dict | None:
    """The largest single corridor into the region, from another region or from a country."""
    best = max(((num(s.volumes[pos, i]) or 0.0, i) for i, (id, _) in enumerate(s.sources) if id not in _OWN_SOURCES), default=(0.0, 0))
    if best[0] <= 0:
        return None
    id, name = s.sources[best[1]]
    kind = "imports" if id == "imports" else "region" if id.split(">")[0] in REGIONS else "country"
    return {"id": id, "kind": kind, "name": name, "value": best[0], "share": percent(best[0], supply)}


def dependency(repo: Repo, product: str, region: str, at: str | None = None, *, start: str = "2010-01-01") -> dict:
    """How a region is supplied, how much it could cover itself, and how concentrated its outside supply is."""
    if product in NO_SPLIT:
        raise ValueError(NO_SPLIT[product])
    if region in SUBPADDS:
        raise ValueError(f"EIA publishes too little about {REGIONS[region].name} to say how it is supplied. Choose East Coast (P1) instead.")
    g = grid(repo, product)
    period = month_of(repo, at, g)
    pos, this = g.row(period), _supply(repo, g, product, region)
    t = this.table
    if period not in t.index or num(t.loc[period, "supply"]) is None:
        raise LookupError(f"EIA has not reported the {text_name(product)} balance for {in_text(region)} in {period:%B %Y}.")
    now, shown = t.loc[period], t.loc[parse_day(start): period]

    def metric(name: str, unit: str) -> dict:
        if name not in t:
            return quantity(None, unit, DataClass.UNAVAILABLE, period, note=_no_origins(product, "import", region))
        source = name.endswith("_share")                       # in an average, a source that EIA left blank supplied nothing
        return (seasonal_of(t[name], period, unit, DataClass.DERIVED, counted=t[name].fillna(0.0).where(t["supply"] > 0) if source else None)
                or quantity(None, unit, DataClass.UNAVAILABLE, period, note=_why_empty(name, now, product, bool(_before_list(g, region)[pos]))))

    b, lines = balance_of(repo, product, region), {"production": OWN, "ethanol": ("ethanol_blended",), "imports": ("imports",)}

    def volume(part: str) -> dict:
        v = now[f"{part}_share"] * now["supply"] / 100
        if part == "receipts":                             # gross receipts are not a line of the balance, which has them net
            cls, ref = published(published_total(repo, product, region, "receipts")[0], period)
            return quantity(v, UNIT, cls, period, ref)
        return _from_balance(b, lines[part], v, period)

    names = {f"{p}_share": f"{SOURCES[p]}, share of supply" for p in SOURCES}
    names |= {"production_cover": f"Own production as a share of {demand_name(product)}", "hhi_outside": "Concentration of outside supply", "hhi": "Concentration of all supply"}
    history = [plot_line(k, name, shown[k], DataClass.DERIVED, "index" if k.startswith("hhi") else "%") for k, name in names.items() if k in shown]
    compare = []
    for r in ("US", *PADDS):
        s = _supply(repo, g, product, r)
        if period in s.table.index:
            x = s.table.loc[period]
            compare.append({"region": r, "name": REGIONS[r].short, **{k: num(x.get(k)) for k in ("supply", "demand", *names)}, "largest": _largest(s, pos, x["supply"]),
                            "lines": _published_parts(repo, product, r, period)})
    largest, outside = _largest(this, pos, now["supply"]), metric("hhi_outside", "index")
    notes = ([] if outside["value"] else [outside["note"]]) + ended_note(repo, g)       # the screen shows the first note in place of the concentration
    if region == "US":
        notes.append("Movements between regions cancel out for the whole country, so outside supply means imports.")
    text = _dependency_text(product, region, period, now, largest)
    return {
        "product": product, "region": region, "period": iso(period), **release_info(period), "source": SOURCE,
        "headline": " ".join(x for x in text.values() if x), "text": text,
        "supply": quantity(now["supply"], UNIT, DataClass.DERIVED, period), "demand_name": demand_name(product),
        "demand": {**_from_balance(b, demand_rows(product), now["demand"], period), "note": BELOW_ZERO if now["demand"] < 0 else None},
        "shares": [{"id": p, "name": SOURCES[p], "share": metric(f"{p}_share", "%"), "volume": volume(p)}
                   for p in SOURCES if f"{p}_share" in t],
        "production_cover": metric("production_cover", "%"), "hhi": metric("hhi", "index"), "hhi_outside": outside,
        "equal_sources": 10000 / outside["value"] if outside["value"] else None, "largest": largest, "history": history, "regions": compare,
        "notes": notes, "method": DEPENDENCY_METHOD, "limitations": LIMITATIONS,
    }


def _from_balance(b: B.Balance | None, rows: tuple[str, ...], value, period: pd.Timestamp) -> dict:
    """A volume with a link to the balance line behind it. A sum of several lines has no single line to open."""
    used = [] if b is None or period not in b.values.index else [r for r in rows if r in b.values and num(b.values.at[period, r])]
    one = used[0] if len(used) == 1 and num(value) is not None and abs(b.values.at[period, used[0]] - value) < 1e-6 else None
    return quantity(value, UNIT, DataClass.REPORTED if one and b.status.at[period, one] == "reported" else DataClass.DERIVED, period, _balance_link(b, one, period) if one else None)


def _published_parts(repo: Repo, product: str, region: str, period: pd.Timestamp) -> list[dict]:
    """The lines of the balance that add up to a region's supply, and those of the use it is compared with. Each one opens its own source.

    A source that nets out below zero counts as nothing in supply, so none of its lines are here.
    """
    b, out = balance_of(repo, product, region), []
    if b is None or period not in b.values.index:
        return out
    for source, rows in {"production": OWN, "ethanol": ("ethanol_blended",), "imports": ("imports",), "receipts": ("receipts",), "demand": demand_rows(product)}.items():
        found = {r: v for r in rows if r in b.values and (v := num(b.values.at[period, r]))}
        if source == "demand" or sum(found.values()) > 0:
            out += [{"source": source, "name": b.row(r).label, "volume": _from_balance(b, (r,), v, period)} for r, v in found.items()]
    return out


def _why_empty(name: str, now: pd.Series, product: str, unlisted: bool) -> str:
    """Why one line of the dependency answer has no figure for the month. ``unlisted`` is true before EIA began to list the countries."""
    if name.startswith("hhi"):
        return f"EIA did not list {text_name(product)} imports by country at that time." if unlisted else "EIA reported no supply from outside for the month."
    if name == "production_cover" and now["demand"] <= 0:
        return f"EIA's figures put {demand_name(product)} at zero or below for the month, so there is nothing to compare production with."
    return "EIA did not report this source for the month." if name.endswith("_share") else "EIA did not report both production and demand for the month."


def _dependency_text(product: str, region: str, period: pd.Timestamp, now: pd.Series, largest: dict | None) -> dict[str, str | None]:
    """One sentence for each view: where supply came from, how far own production goes, and the largest outside source. Together they are the headline."""
    where = in_text(region, start=True)
    names = {"production": "own production", "ethanol": "ethanol blended in", "imports": "imports", "receipts": "other US regions"}
    parts = [(n, num(now.get(f"{p}_share")) or 0.0) for p, n in names.items() if f"{p}_share" in now.index]
    text = (f"{where} got its {text_name(product)} supply in {period:%B %Y} from these sources: {shares_text(parts)}." if any(v > 0 for _, v in parts)
            else f"EIA reported no {text_name(product)} supply for {in_text(region)} in {period:%B %Y}.")
    cover, outside = None if num(now["production_cover"]) is None else cover_text(now["production_cover"], product), None
    if largest and largest["share"] is not None:
        source, share = largest["name"], share_text(largest["share"])
        if largest["kind"] == "imports":
            source = "imports from countries that are not listed" if source != NOT_KNOWN else None
        else:
            source = in_text(largest["id"].split(">")[0]) if largest["kind"] == "region" else abroad_in_text(source)
        # All imports together are not one source.
        outside = f"Its largest outside source was {source}, with {share} of supply." if source else "BARREL cannot say which countries its imports came from."
    return {"split": text, "cover": cover, "source": outside}


# ---------------------------------------------------------------------------
# Trade partners of one region
# ---------------------------------------------------------------------------
def trade(repo: Repo, product: str, region: str, direction: str = "imports", at: str | None = None, *, top: int = 8, start: str | None = None) -> dict:
    """Imports by origin or exports by destination for one region: this month, the last 12 months and history."""
    if region in SUBPADDS:
        raise ValueError(f"EIA publishes trade for {REGIONS[region].name} only inside the East Coast total. Choose East Coast (P1) instead.")
    g = grid(repo, product)
    period = month_of(repo, at, g)
    pos = g.row(period)
    since = parse_day(start) if start else pd.Timestamp(f"{period.year - 9}-01-01")
    kind = "import" if direction == "imports" else "export"
    columns = [j for j, e in enumerate(g.edges) if e.kind == kind and e.region == region]
    lines, counted = published_lines(repo, product, direction)
    keys, official = lines.get(region, ((), None))
    total, whole, year, before = None, [], None, None
    if official is not None:
        cls, ref = published(keys, period)
        year, before = (window_mean(counted[region], end, 12) for end in (period, period - pd.offsets.MonthEnd(12)))
        total = seasonal_of(official, period, UNIT, cls, ref or _balance_link(balance_of(repo, product, region), direction, period), counted=counted[region])
        whole = [plot_line("total", f"All {direction}, published total", official.loc[since:period].asfreq("ME"), cls)]
    if not columns:
        reason = _no_origins(product, kind, region)
        if total is None:
            raise LookupError(reason)
        rows, groups, history, check, notes = [], [], whole, None, [reason]
    else:
        values = g.values[:, columns]
        rows = _partner_rows(g, columns, values, pos)
        groups = _group_rows(g, columns, values, pos)
        leaders = {r["id"] for r in rows[:top]}
        window = (g.index >= since) & (g.index <= period)
        history = []
        for r in rows[:top]:
            j = g.column[r["id"]]
            history.append(_line(r["id"], r["name"], pd.Series(g.values[window, j], index=g.index[window]), g.edges[j].keys, g.listed[window, j]))
        rest = [i for i, j in enumerate(columns) if g.edges[j].id not in leaders]
        if rest:
            history.append(plot_line("other", "All other countries", pd.Series(row_total(values[window][:, rest]), index=g.index[window]), DataClass.DERIVED))
        history += whole
        check = _reconcile(g, columns, pos, official)
        notes = [CANADA_NOTE] if any(r["partner"] in {"CAN-E", "CAN-W"} for r in rows) else []
        if not g.covered[kind, region][max(0, pos - 11): pos + 1].all():
            began = g.index[np.flatnonzero(g.listed[:, columns].any(axis=1))[0]]
            notes.insert(0, f"EIA lists {text_name(product)} {direction} by country from {began:%B %Y} on. Before that, the countries are not known.")
    return {
        "product": product, "region": region, "direction": direction, "period": iso(period), **release_info(period), "source": SOURCE,
        "headline": _trade_headline(product, region, direction, period, rows, groups, total, g.short_by(kind, region, pos, 12)),
        "total": total, "average_12": quantity(year, UNIT, DataClass.DERIVED, period), "previous_12": quantity(before, UNIT, DataClass.DERIVED, period),
        "change_12": None if year is None or before is None else year - before, "partners": rows, "trade_regions": groups, "history": history,
        "reconciliation": check, "unmapped": sorted({r["name"] for r in rows if r["basis"] == "unmapped"}),
        "notes": ended_note(repo, g) + notes, "method": METHOD,
        "limitations": [*LIMITATIONS, TRADE_ENDS[kind]],
    }


TRADE_ENDS = {"import": "The country is the origin reported for the cargo. A cargo blended or stored on the way can hold oil from other countries.",
              "export": "The country is the destination reported when the cargo left. Cargoes can be resold or diverted at sea, so the final destination may differ."}


def _all_trade(g: Grid, columns: list[int], listed: np.ndarray, pos: int, months: int = 1) -> float:
    """What the listed countries add up to, plus what EIA's total has on top of the list. Shares are a percentage of this."""
    e = g.edges[columns[0]]
    return float(np.nansum(listed)) + g.short_by(e.kind, e.region, pos, months)


def _seen(keys: tuple[str, ...], period: pd.Timestamp, listed: bool, value: float) -> tuple[DataClass, str | None, str | None]:
    """Class, reference and note of one country's month. EIA did not publish a zero that BARREL worked out from the rest of the list."""
    if not listed and num(value) is not None:
        return DataClass.DERIVED, None, NOT_LISTED_NOTE
    return *published(keys, period), None


def _line(id: str, name: str, s: pd.Series, keys: tuple[str, ...], listed: np.ndarray) -> dict:
    """The history of one series or several. It counts as reported only when EIA published every point of it."""
    filled = bool((s.notna().to_numpy() & ~listed).any())
    cls = DataClass.REPORTED if len(keys) == 1 and not filled else DataClass.DERIVED
    return plot_line(id, name, s, cls, key=keys[0] if len(keys) == 1 else None, note=NOT_LISTED_LINE if filled else None)


def _partner_rows(g: Grid, columns: list[int], values: np.ndarray, pos: int) -> list[dict]:
    """One row per country with any trade in the last 12 months, largest 12-month average first."""
    counted = g.table(12)[:, columns]
    period, ctx, year = g.index[pos], context(values, pos, past=counted), trailing(counted, g.days, 12)
    before = year[pos - 12] if pos >= 12 else np.full(len(columns), np.nan)
    month_total, year_total = _all_trade(g, columns, values[pos], pos), _all_trade(g, columns, year[pos], pos, 12)
    rows = []
    for i, j in enumerate(columns):
        if not np.nan_to_num(year[pos, i]) > 0:
            continue
        e, p = g.edges[j], g.edges[j].partner
        cls, ref, note = _seen(e.keys, period, bool(g.listed[pos, j]), values[pos, i])
        rows.append({
            "id": e.id, "partner": p.id, "name": p.name, "iso3": p.iso3, "trade_region": p.trade_region,
            "lon": p.lon, "lat": p.lat, "place": p.place, "basis": p.basis, "note": p.note or None,
            "volume": edge_stats(ctx, i, cls, period, ref, UNSURE_NOTE if g.unsure[pos, j] else note), "average_12": quantity(year[pos, i], UNIT, DataClass.DERIVED, period),
            "previous_12": quantity(before[i], UNIT, DataClass.DERIVED, period), "change_12": num(year[pos, i] - before[i]),
            "share": percent(values[pos, i], month_total), "share_12": percent(year[pos, i], year_total),
            "months_active": int((values[max(0, pos - 11): pos + 1, i] > 0).sum()), "last_month": iso(g.index[np.flatnonzero(values[: pos + 1, i] > 0)[-1]]), "keys": list(e.keys),
        })
    rows.sort(key=lambda r: -r["average_12"]["value"])
    return [{**r, "rank": k} for k, r in enumerate(rows, 1)]


def _group_rows(g: Grid, columns: list[int], values: np.ndarray, pos: int) -> list[dict]:
    """The same trade added up by trade region, largest 12-month average first."""
    found: dict[str, list[int]] = {}
    for i, j in enumerate(columns):
        found.setdefault(g.edges[j].partner.trade_region, []).append(i)
    names = sorted(found, key=lambda n: TRADE_REGIONS.index(n) if n in TRADE_REGIONS else len(TRADE_REGIONS))
    counted = g.table(12)[:, columns]
    summed, averaged = (np.column_stack([row_total(v[:, found[n]]) for n in names]) for v in (values, counted))
    period, ctx, rolling = g.index[pos], context(summed, pos, past=averaged), trailing(averaged, g.days, 12)
    year, before = rolling[pos], rolling[pos - 12] if pos >= 12 else np.full(len(names), np.nan)
    month_total, year_total = _all_trade(g, columns, summed[pos], pos), _all_trade(g, columns, year, pos, 12)
    rows = [{
        "id": f"TR:{n}", "name": n, "volume": edge_stats(ctx, k, DataClass.DERIVED, period), "average_12": quantity(year[k], UNIT, DataClass.DERIVED, period),
        "previous_12": quantity(before[k], UNIT, DataClass.DERIVED, period),
        "share": percent(summed[pos, k], month_total), "share_12": percent(year[k], year_total), "countries": int((values[pos, found[n]] > 0).sum()),
        "months_active": int((summed[max(0, pos - 11): pos + 1, k] > 0).sum()),
    } for k, n in enumerate(names) if np.nan_to_num(year[k]) > 0]
    return sorted(rows, key=lambda r: -r["average_12"]["value"])


def _reconcile(g: Grid, columns: list[int], pos: int, official: pd.Series | None) -> dict | None:
    """Do the countries add up to EIA's total? Gaps are in thousand barrels for a month."""
    if official is None:
        return None
    lo = max(0, pos - HIGH_MONTHS + 1)
    values = np.where(g.unsure, 0.0, g.values)[lo: pos + 1][:, columns]
    listed = pd.Series(row_total(values), index=g.index[lo: pos + 1])
    gap = (listed - official.reindex(listed.index)) * g.days[lo: pos + 1]
    now, size = num(gap.iloc[-1]), gap.abs().dropna()
    match = text = None
    if now is not None and abs(now) <= B.TOLERANCE_KB:
        text = "The countries add up to EIA's published total."
    elif now is not None and now < 0:
        text = (f"The countries add up to {-now:,.0f} thousand barrels less than EIA's published total for the month. "
                "So at least one country is missing from the list, and a country that is not listed may still have traded.")
    elif now is not None:
        text = f"The countries add up to {now:,.0f} thousand barrels more than EIA's published total for the month."
        same = np.flatnonzero(np.abs(values[pos - lo] * g.days[pos] - now) <= 1.0)
        if len(same):
            match = g.edges[columns[same[0]]].partner.name
            text += f" The gap equals the volume listed for {match}, so EIA may have revised one table and not yet the other."
    worst = size.idxmax() if len(size) and size.max() > B.TOLERANCE_KB else None
    return {"gap_kb": now, "passed": None if now is None else abs(now) <= B.TOLERANCE_KB, "matches_partner": match, "largest_kb": num(size.max()) if len(size) else None,
            "largest_month": iso(worst) if worst is not None else None, "months_checked": len(size), "months_passed": int((size <= B.TOLERANCE_KB).sum()),
            "tolerance_kb": B.TOLERANCE_KB, "text": text}


def _trade_headline(product: str, region: str, direction: str, period: pd.Timestamp, rows: list[dict], groups: list[dict], total: dict | None, unlisted: float) -> str | None:
    """``unlisted`` is the trade of the last 12 months, in kb/d, that EIA counts but no listed country explains."""
    if total is None and not rows:
        return None
    came, name = direction == "imports", text_name(product)
    known = [r["volume"]["value"] for r in rows if r["volume"]["value"] is not None]
    volume = total["value"] if total else sum(known) if known else None
    if volume is None:                                     # a blank is not a zero, so the sentence says who left it blank
        text = f"EIA reported no {name} {direction} for {in_text(region)} in {period:%B %Y}."
    else:
        text = f"{in_text(region, start=True)} {'imported' if came else 'exported'} {f'{kbd(volume)} kb/d of' if volume > 0 else 'no'} {name} in {period:%B %Y}."
    lead = max(rows, key=lambda r: r["volume"]["value"] or 0, default=None)
    if lead and lead["share"]:
        text += f" {abroad_in_text(lead['name'], start=True)} {'supplied' if came else 'took'} {share_text(lead['share'])} of it."
    if groups:
        first, second = (groups[i]["average_12"]["value"] if i < len(groups) else 0.0 for i in (0, 1))
        if first > second + unlisted and groups[0]["name"] == "Other":      # what is left after the trade regions is not one of them
            text += f" Over the last 12 months {share_text(groups[0]['share_12'])} {'came from' if came else 'went to'} countries outside the main trade regions."
        elif first > second + unlisted:
            text += f" Over the last 12 months the largest trade region was {abroad_in_text(groups[0]['name'])} with {share_text(groups[0]['share_12'])}."
        else:                                              # the unlisted barrels could put another region first
            share = 100 * unlisted / (sum(x["average_12"]["value"] for x in groups) + unlisted)
            text += f" Over the last 12 months the list of countries leaves out {share_text(share)} of the trade, so the largest trade region is not known." if share >= 1 else ""
    return text


# ---------------------------------------------------------------------------
# One corridor
# ---------------------------------------------------------------------------
End = tuple[str, str]                                    # ("region", "P3"), ("partner", "NLD") or ("trade_region", "Northwest Europe")


def _resolve(text: str) -> End:
    """The place a caller named, by id, EIA name, display name or trade region."""
    t = text.strip().removeprefix("TR:")
    low = t.casefold()
    for r in REGIONS.values():
        if low in {r.id.casefold(), r.short.casefold(), r.name.casefold()}:
            if r.id in SUBPADDS:
                raise ValueError(f"EIA gives movements by origin only for whole regions. {r.name} appears in the detail of a corridor into the East Coast (P1).")
            return "region", r.id
    for name in TRADE_REGIONS:
        if name.casefold() == low and name != "Canada":
            return "trade_region", name
    for (eia, _), p in partner_table().items():
        if low in {p.id.casefold(), eia.casefold(), p.name.casefold()}:
            return "partner", "CAN" if p.id.startswith("CAN") else p.id
    raise LookupError(f"BARREL does not know '{text}'. Use a region such as P3 or Gulf Coast, a country such as Netherlands, or a trade region such as Northwest Europe.")


def _place(end: End, article: bool = False) -> str:
    """Display name of a place. ``article`` gives the form used inside a sentence, such as "the Netherlands"."""
    kind, id = end
    if kind == "region":
        return in_text(id) if article else REGIONS[id].name if id == "US" else REGIONS[id].short
    name = next((p.name for p in partner_table().values() if p.id == id), id) if kind == "partner" else id
    return abroad_in_text(name) if article else name


def _trade_region(g: Grid, kind: str, region: str, end: End) -> str | None:
    """The trade region of a country as one US region sees it: Canada is east or west depending on who trades with it."""
    if end[0] == "trade_region":
        return end[1]
    return next((e.partner.trade_region for e in g.edges if e.kind == kind and e.region == region and _is_partner(end, e.partner.id, e.partner.trade_region)), None)


def _is_partner(end: End, id: str, trade_region: str) -> bool:
    if end[0] == "trade_region":
        return trade_region == end[1]
    return id.startswith("CAN") if end[1] == "CAN" else id == end[1]


@dataclass
class _Mode:
    """One line of a corridor."""

    mode: str
    values: np.ndarray
    counted: np.ndarray             # the same for averages: a blank month counts as nothing moved
    keys: tuple[str, ...]
    listed: np.ndarray              # True where EIA published a figure


def _corridor_modes(g: Grid, origin: End, destination: End) -> tuple[list[_Mode], list[str]] | None:
    """All movement first, then each mode that EIA itemises. The second part names the countries added up."""
    v, counted = g.table(1), g.table(2)
    if origin[0] == destination[0] == "region":
        ids = {m: g.column.get(f"{origin[1]}>{destination[1]}" + ("" if m == "all" else f":{m}")) for m in ("all", *MODES)}
        whole = ids.pop("all")
        if whole is None:
            return None
        split = {m: j for m, j in ids.items() if j is not None and np.nansum(v[:, j]) > 0}
        lines = [_Mode(m, v[:, j], counted[:, j], g.edges[j].keys, g.listed[:, j]) for m, j in (("all", whole), *split.items())]
        rest, rest_counted = (remainder(g, whole, list(split.values()), t) for t in (v, counted))
        if split and np.nansum(rest) > 0:
            lines.append(_Mode("other", rest, rest_counted, tuple(k for x in lines for k in x.keys), g.listed[:, whole]))
        return lines, []
    kind, end, region = ("export", destination, origin[1]) if origin[0] == "region" else ("import", origin, destination[1])
    columns = [j for j, e in enumerate(g.edges) if e.kind == kind and e.region == region and _is_partner(end, e.partner.id, e.partner.trade_region) and np.nansum(v[:, j]) > 0]
    if not columns:
        return None
    names = sorted({g.edges[j].partner.name for j in columns}) if len(columns) > 1 else []
    keys = tuple(k for j in columns for k in g.edges[j].keys)
    return [_Mode("trade", row_total(v[:, columns]), row_total(counted[:, columns]), keys, g.listed[:, columns].any(axis=1))], names


def corridor(repo: Repo, product: str, origin: str, destination: str, at: str | None = None, *, start: str | None = None) -> dict:
    """One corridor in full: history by mode, seasonal pattern, highest month, share of supply, and the way back."""
    a, b = _resolve(origin), _resolve(destination)
    if a == b:
        raise ValueError("Choose two different places.")
    if "region" not in (a[0], b[0]):
        raise ValueError("BARREL covers movements inside the United States and its imports and exports. Choose at least one US region.")
    domestic = a[0] == b[0] == "region"
    if domestic and "US" in (a[1], b[1]):
        raise ValueError("Movements between regions cancel out for the whole country. Choose two regions, or a region and a country.")
    kind = "domestic" if domestic else "export" if a[0] == "region" else "import"
    g = grid(repo, product)
    period = month_of(repo, at, g)
    pos = g.row(period)
    found = _corridor_modes(g, a, b)
    if found is None:
        raise LookupError(_no_corridor(g, product, kind, a, b))
    lines, countries = found
    since = parse_day(start) if start else pd.Timestamp(f"{period.year - 10}-01-01")
    window = (g.index >= since) & (g.index <= period)

    def cut(v: np.ndarray) -> pd.Series:
        return pd.Series(v[window], index=g.index[window])

    matrix = np.column_stack([x.values for x in lines])
    ctx, (top, when) = context(matrix, pos, past=np.column_stack([x.counted for x in lines])), highest(matrix, pos, g.index)
    modes, history = [], []
    for k, x in enumerate(lines):
        name = MODE_NAMES[x.mode]
        cls, ref, seen = _seen(x.keys, period, bool(x.listed[pos]), x.values[pos])
        modes.append({"mode": x.mode, "name": name, "volume": edge_stats(ctx, k, cls, period, ref, seen), "high": _high(num(matrix[pos, k]), top[k], when[k]),
                      "share_of_corridor": percent(matrix[pos, k], matrix[pos, 0]), "keys": list(x.keys)})
        history.append(_line(x.mode, name if domestic else "All movements", cut(x.values), x.keys, x.listed[window]))
    s, counted = (pd.Series(x, index=g.index).loc[:period] for x in (lines[0].values, lines[0].counted))
    share_of, share, share_history = _corridor_share(repo, product, kind, a, b, s, counted, since, period)
    chart = _chart(s, counted, period, modes[0]["volume"]["data_class"])
    back = _corridor_modes(g, b, a)
    reverse = None
    if back:
        x = back[0][0]
        cls, ref, seen = _seen(x.keys, period, bool(x.listed[pos]), x.values[pos])
        reverse = {"origin_name": _place(b), "destination_name": _place(a), "volume": quantity(x.values[pos], UNIT, cls, period, ref, seen)}
    note = ("Every mode that EIA measures is included. Trucks are not measured, so they are missing." if domestic
            else f"{NO_TRADE_MODES} So there is no split by mode.")
    home, abroad = (b[1], a) if kind == "import" else (a[1], b)
    gap = 0.0 if domestic else g.short_by(kind, home, pos)
    short = [short_list_note(kind, home, gap)] if gap else []
    known = routes(product, kind, home, b[1] if domestic else _trade_region(g, kind, home, abroad), _day_of_view(repo))
    return {
        "product": product, "kind": kind, "origin": a[1], "destination": b[1], "origin_name": _place(a), "destination_name": _place(b),
        "period": iso(period), **release_info(period), "source": SOURCE,
        "headline": _corridor_headline(product, a, b, period, modes[0]["volume"], share, share_of), "modes": modes, "history": history,
        "seasonal": chart, "typical": _pattern(chart), "share": share, "share_of": share_of, "share_history": share_history, "reverse": reverse,
        "countries": countries, "detail": _east_coast_detail(g, a, b, cut), "other_products": _others(repo, product, kind, a, b, period), "routes": known,
        "unavailable": unavailable(domestic, known), "notes": [*ended_note(repo, g), *short, note], "method": METHOD, "limitations": LIMITATIONS,
    }


def _no_corridor(g: Grid, product: str, kind: str, a: End, b: End) -> str:
    """Why there is nothing to show."""
    region = b[1] if kind == "import" else a[1]
    if kind != "domestic" and not any(e.kind == kind and e.region == region for e in g.edges):
        text = no_countries(product, kind, region)
        national = any(e.kind == kind and e.region == "US" for e in g.edges)
        return text + (f" Choose the United States as the {'destination' if kind == 'import' else 'origin'} instead." if national else "")
    return f"In BARREL's data, EIA has never reported {text_name(product)} moving from {_place(a, True)} to {_place(b, True)}."


def _corridor_share(repo: Repo, product: str, kind: str, a: End, b: End, s: pd.Series, counted: pd.Series, since: pd.Timestamp,
                    period: pd.Timestamp) -> tuple[str, dict | None, dict | None]:
    """Share of the destination region's supply. For an export, share of the region's exports."""
    region = a[1] if kind == "export" else b[1]
    name = f"{REGIONS[region].short} {'exports' if kind == 'export' else 'supply'}"
    if kind == "export":
        balance = balance_of(repo, product, region)
        whole = balance.values["exports"] if balance is not None and "exports" in balance.values else None
    else:
        frame = supply_frame(repo, product, region)
        whole = None if frame is None else frame["supply"]
    if whole is None:
        return name, None, None
    whole = whole.reindex(s.index)
    share, past = ((100 * x / whole).where(whole > 0) for x in (s, counted))
    return name, seasonal_of(share, period, "%", DataClass.DERIVED, counted=past), plot_line("share", f"Share of {name}", share.loc[since:], DataClass.DERIVED, "%")


def _east_coast_detail(g: Grid, a: End, b: End, cut) -> list[dict]:
    """Movements into the three parts of the East Coast, where EIA publishes them."""
    out = []
    for r in SUBPADDS if b == ("region", "P1") else ():
        for m in ("all", *MODES):
            j = g.column.get(f"{a[1]}>{r}" + ("" if m == "all" else f":{m}"))
            if j is not None and cut(g.values[:, j]).sum() > 0:
                e = g.edges[j]
                out.append(plot_line(e.id, f"Into {REGIONS[r].short}, {MODE_NAMES[m].lower()}", cut(g.values[:, j]), e.data_class, key=e.keys[0] if len(e.keys) == 1 else None))
    return out


def _others(repo: Repo, product: str, kind: str, a: End, b: End, period: pd.Timestamp) -> list[dict]:
    """Other products between the same two places this month, largest first."""
    region, end = (a[1], b) if kind == "export" else (b[1], a)
    out = []
    for p in CORE:
        if p == product or (p == "GASOLINE" and product in COMPONENT_GASOLINE):
            continue
        parts = B._GAS if p == "GASOLINE" else (p,)
        if kind == "domestic":
            keys = [f"M.move_all.{x}.{b[1]}.{a[1]}" for x in parts]
        else:
            countries = sorted({eia for (eia, only), q in partner_table().items() if only in {"", region} and _is_partner(end, q.id, q.trade_region)})
            keys = [f"M.{'exports_to' if kind == 'export' else 'imports_from'}.{x}.{region}.{n}" for x in parts for n in countries]
        values = {k: s.iloc[-1] for k in keys if repo.has(k) and len(s := repo.get(k, start=period, end=period))}
        if values:
            cls, ref = published(tuple(values), period)
            out.append({"product": p, "name": PRODUCTS[p].name, "volume": quantity(sum(values.values()), UNIT, cls, period, ref)})
    return sorted(out, key=lambda x: -(x["volume"]["value"] or 0))


def _chart(s: pd.Series, counted: pd.Series, period: pd.Timestamp, cls: DataClass) -> dict | None:
    """The seasonal chart. Its average and range count a blank month as nothing moved, and the lines of single years leave it open.

    The average and the five-year range stay empty for a month with fewer than three years, as in every other comparison here.
    """
    if s.isna().all():
        return None
    chart, lines = S.seasonal_chart(counted, "M", period), S.seasonal_chart(s, "M", period)
    past = [chart["years"][str(y)] for y in chart["history_years"]]
    enough = [sum(v[m] is not None for v in past) >= SPEC.min_years for m in range(12)]
    return {**chart, **{k: [x if ok else None for x, ok in zip(chart[k], enough)] for k in ("avg", "min", "max")},
            "current": lines["current"], "previous": lines["previous"], "years": {y: lines["years"].get(y, [None] * 12) for y in chart["years"]},
            "other_classes": dict.fromkeys(("current", "previous", "years"), cls)}


def _pattern(chart: dict | None) -> dict | None:
    """The average shape of the year, with its highest and lowest month.

    A single busy month is not a season. So the highest month must have had some movement in at least three of the years.
    """
    if chart is None or any(x is None for x in chart["avg"]):
        return None
    avg = chart["avg"]
    mean, hi, lo = sum(avg) / 12, max(avg), min(avg)
    if mean < 1:                                           # under 1 kb/d the shape of the year is noise
        return None
    peak, low, swing = avg.index(hi), avg.index(lo), 100 * (hi - lo) / mean
    if sum((chart["years"][str(y)][peak] or 0) > 0 for y in chart["history_years"]) < SPEC.min_years:
        return None
    years = f"{chart['history_years'][0]} to {chart['history_years'][-1]}"
    text = f"On average over {years}, {calendar.month_name[peak + 1]} was the highest month"
    idle = sum(x == 0 for x in avg)
    if idle > 1:                                           # no single month is the lowest
        text += f". In {idle} of the 12 months nothing moved in any of these years."
    else:
        text += f" and {calendar.month_name[low + 1]} the lowest."
        text += f" The gap between them was {swing:.0f}% of the average." if swing >= 15 else " The seasonal swing was small."
    return {"average": avg, "peak_month": peak + 1, "low_month": low + 1, "swing_pct": swing, "text": text}


def _corridor_headline(product: str, a: End, b: End, period: pd.Timestamp, volume: dict, share: dict | None, share_of: str) -> str:
    what = f"{text_name(product)} moved from {_place(a, True)} to {_place(b, True)} in {period:%B %Y}"
    if volume["value"] is None:
        return f"EIA did not report how much {what}."
    if volume["value"] <= 0:
        return f"No {what}."
    size, gap, usual = kbd(volume["value"]), volume["deviation_pct"], volume["avg"]
    text = f"{size[0].upper()}{size[1:]} kb/d of {what}"
    if usual is not None and usual < 0.5:
        text += ", after almost none in the same month of the last five years"
    elif gap is not None and abs(gap) < 0.5:
        text += ", in line with the five-year average for the month"
    elif gap is not None and abs(gap) <= 200:
        text += f", {abs(gap):.0f}% {'above' if gap >= 0 else 'below'} the five-year average for the month"
    elif usual is not None:
        text += f", against a five-year average of {kbd(usual)} kb/d for the month"
    return text + "." + (f" It was {share_text(share['value'])} of {share_of}." if share and share["value"] is not None else "")
