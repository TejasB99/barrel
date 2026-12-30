"""The tables behind the flows workspace: partners, the grid of edges, seasonal context, supply and conservation.

``flows.py`` and ``flow_sankey.py`` turn these into answers. ``flows.py`` states the rules that hold everywhere.
"""

from __future__ import annotations

import csv
import math
import re
import threading
import warnings
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.calendar import release_for
from ..core.taxonomy import PADDS, PRODUCTS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import balances as B
from . import seasonality as S
from .lineage import series_ref

UNIT = "kb/d"
SPEC = S.Spec()                      # five years, same month, as everywhere else in BARREL
HIGH_MONTHS = 60
MODES = ("pipeline", "marine", "rail")
MODE_NAMES = {"all": "All modes", "pipeline": "Pipeline", "marine": "Tanker and barge", "rail": "Rail",
              "other": "Not itemised by mode", "trade": "Not split by mode"}
#: Order used in every list of trade regions.
TRADE_REGIONS = ("Canada", "Eastern Canada", "Western Canada", "Mexico", "Central America", "Caribbean", "South America", "Northwest Europe",
                 "Mediterranean", "West Africa", "Middle East", "India", "Singapore and Southeast Asia", "Northeast Asia", "Other")
CORE = ("GASOLINE", "DISTILLATE", "JET", "CRUDE", "RESID", "ETHANOL")
OWN = ("field_production", "refinery_production", "biofuel_production")
BIOFUELS = ("ETHANOL", "RENEWABLE_DIESEL", "BIODIESEL", "OTHER_BIOFUELS")
_STATS = ("value", "previous", "change", "change_4", "yoy", "avg", "min", "max", "deviation", "deviation_pct", "percentile", "z", "robust_z")

#: Product names inside a sentence. Lower-casing the full names would spoil ULSD, RBOB and CBOB.
_IN_TEXT = {
    "GASOLINE": "gasoline", "DISTILLATE": "distillate", "ULSD": "ULSD", "JET": "jet fuel", "CRUDE": "crude oil", "RESID": "residual fuel oil",
    "GASOLINE_FIN": "finished gasoline", "GASOLINE_BC": "gasoline blending components", "RBOB": "RBOB", "CBOB": "CBOB",
    "GASOLINE_RFG": "reformulated gasoline", "GASOLINE_CONV": "conventional gasoline", "DIST_LS": "distillate with 15 to 500 ppm sulfur",
    "DIST_HS": "distillate above 500 ppm sulfur", "ETHANOL": "fuel ethanol", "RENEWABLE_DIESEL": "renewable diesel", "BIODIESEL": "biodiesel",
    "OTHER_BIOFUELS": "other biofuels", "TOTAL": "crude oil and petroleum products",
}

SOURCE = "U.S. Energy Information Administration, Petroleum Supply Monthly"
HIGH_NOTE = "Highest month observed in the last five years. This is not a capacity."

NOT_LISTED_NOTE = "EIA did not list this country for the month, and BARREL found no gap in the list. So it counts as no trade."
NOT_LISTED_LINE = "BARREL counts a month in which EIA did not list the country as no trade, unless the list falls short of EIA's total."
UNSURE_NOTE = "The countries listed for this month do not add up to EIA's total, and this country is not on the list. So its volume is not known."

METHOD = [
    "Volumes are monthly averages in thousand barrels per day (kb/d), using the actual number of days in each month.",
    "The supply of a region is its own production, its imports, its receipts from other regions and the ethanol blended in, and shares of supply are shares of that. "
    "The diagram also counts stock draws, transfers and EIA's adjustment, but its percentages leave them out. The balance takes shipments to other regions off receipts, so its supply can be lower.",
    "Seasonal comparisons use the same month in the five years before it. At least three of those years must have data.",
    "Total motor gasoline is finished gasoline plus blending components, so its figures are calculated, not published.",
    "A country that is not listed for a month counts as no trade, as long as the listed countries add up to EIA's published total. When they fall short, "
    "its volume is unknown and left blank.",
    "EIA leaves a month blank when it has nothing to report, and the volumes it does list still add up to its totals. So one blank month shows as not reported, "
    "and in an average it counts as nothing moved.",
]
LIMITATIONS = [
    "Movements are between regions. EIA does not say which pipeline, vessel or train carried them, so lines on a map are not routes.",
    "EIA counts a barrel at every regional border it crosses. Gulf Coast products for Tennessee count as Gulf Coast to East Coast, and again as East Coast to Midwest. "
    "So a corridor does not always show where a barrel was made, and a sum over all regions counts some barrels twice.",
    "The highest month observed is not a capacity. A flow can stop rising because the economics do.",
    "These figures are monthly. EIA publishes no weekly movements between regions. Its only weekly trade by country is US crude imports, which is not shown here.",
    "EIA revises these figures. BARREL shows the latest version, with the date each month first became public.",
]
UNAVAILABLE = [
    ("capacity", "EIA does not publish how much each corridor between regions can carry. The highest observed month is shown instead, and it is not a capacity."),
    ("transportation cost", "EIA reports no costs with these movements. Pipelines publish tariffs, but EIA does not say which line carried the barrels. "
                            "BARREL has no public source for the rates of tankers, barges and crude by rail on each route."),
    ("transit time", "Transit times depend on the pipeline or ship, and EIA does not say which one carried the barrels."),
    ("product compatibility", "EIA reports the product moved, but not whether the same line could carry another product."),
    ("truck movements", "EIA does not measure trucks between regions, so they are missing from every total here."),
    ("estimated movement", "BARREL estimates no volumes of its own. A corridor that EIA does not report is left empty."),
]
#: Why a list is missing, where the reason is known. EIA's own file was checked for it.
_NO_COUNTRIES = {("DIST_HS", "export"): " EIA gives them only for narrower sulfur grades. Choose distillate instead."}


#: What stays unknown on a corridor for which BARREL has typical figures (see ``flow_routes.py``).
TYPICAL = [
    ("price paid for transport", "The costs shown are for typical trips. What shippers paid on these movements is private."),
    ("name of the carrier", "EIA does not name the pipeline, ship or train that carried the barrels. Where BARREL names a pipeline, it gives no volume for it."),
]


def text_name(product: str) -> str:
    return _IN_TEXT.get(product) or PRODUCTS[product].name


def no_countries(product: str, kind: str, region: str) -> str:
    """Said when there is no list of countries. ``kind`` is "import" or "export"."""
    return f"BARREL has no {text_name(product)} {kind}s by country for {in_text(region)}." + _NO_COUNTRIES.get((product, kind), "")


#: Countries and trade regions that take "the" inside a sentence.
_WITH_THE = re.compile(r"^(Netherlands|Republic of) ?|(Islands|Republic|Territory|Lands|Emirates|Kingdom|Bahamas|Philippines|Maldives|Comoros|Caribbean|Mediterranean|Middle East)$")


def abroad_in_text(name: str, start: bool = False) -> str:
    """A country or trade region inside a sentence, or at its start: "the Netherlands", "Norway", "other countries"."""
    text = "other countries" if name == "Other" else f"the {name}" if _WITH_THE.search(name) else name
    return text[0].upper() + text[1:] if start else text


def kbd(x: float) -> str:
    """A volume inside a sentence, with the digits that the tables beside it show: none from 100 kb/d up, one below, and halves rounded up."""
    size = abs(x)
    if 0 < size < 0.05:
        return "less than 0.1"
    if size >= 99.95 or abs(size - round(size)) < 1e-6:
        return f"{math.floor(size + 0.5 + 1e-9):,}"
    return f"{math.floor(10 * size + 0.5 + 1e-9) / 10:.1f}"


def share_text(x: float) -> str:
    """A share in whole percent. A small one reads "less than 1%", because "0%" would say there was none. A large one never reads as everything."""
    return "less than 1%" if 0 < x < 0.5 else "more than 99%" if 99.5 <= x < 99.995 else f"{math.floor(x + 0.5 + 1e-9)}%"


# ---------------------------------------------------------------------------
# Trade partners
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Partner:
    """A country in EIA's trade tables, placed at its main oil port or hub."""

    id: str
    name: str
    trade_region: str
    iso2: str | None = None
    iso3: str | None = None
    lon: float | None = None
    lat: float | None = None
    place: str | None = None
    hub: bool = False
    basis: str = "unmapped"         # how the map point was set: reference | assumption | unmapped
    note: str = ""


@lru_cache(maxsize=4)
def _partner_table(path: Path) -> dict[tuple[str, str], Partner]:
    """Partner rows keyed by EIA's name and the US region they apply to ("" for every region)."""
    out: dict[tuple[str, str], Partner] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            p = Partner(id=r["id"], name=r["name"], trade_region=r["trade_region"], iso2=r["iso2"] or None, iso3=r["iso3"] or None,
                        lon=float(r["lon"]) if r["lon"] else None, lat=float(r["lat"]) if r["lat"] else None, place=r["place"] or None,
                        hub=r["map_hub"] == "yes", basis=r["basis"], note=r["note"])
            for region in r["us_regions"].split() or [""]:
                out[(r["partner"], region)] = p
    return out


def partner_table() -> dict[tuple[str, str], Partner]:
    return _partner_table(get_settings().reference_dir / "trade_partners.csv")


def partner_for(name: str, region: str, table: dict[tuple[str, str], Partner] | None = None) -> Partner:
    """The partner for one of EIA's country names, as seen from one US region. Who asks for hundreds of them passes the ``partner_table``."""
    table = partner_table() if table is None else table
    return table.get((name, region)) or table.get((name, "")) or Partner(id=f"EIA:{name}", name=name, trade_region="Other", note="This name is not in BARREL's partner table yet.")


def trade_hubs() -> dict[str, Partner]:
    """One place per trade region, used to draw a whole trade region as a single point."""
    return {p.trade_region: p for p in partner_table().values() if p.hub}


# ---------------------------------------------------------------------------
# The grid: every edge for one product, month by month
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Edge:
    id: str                         # "P3>P1", "P3>P1:pipeline", "NLD>P1", "P3>MEX"
    kind: str                       # domestic | detail | import | export
    origin: str                     # region id or partner id
    destination: str
    mode: str                       # all | pipeline | marine | rail | other | trade
    region: str                     # the US region whose table reports the edge
    keys: tuple[str, ...]
    data_class: DataClass
    partner: Partner | None = None


@dataclass(frozen=True)
class Grid:
    product: str
    index: pd.DatetimeIndex         # month ends with no gaps
    days: np.ndarray
    edges: list[Edge]
    values: np.ndarray              # months by edges in kb/d, NaN where the volume is not known
    listed: np.ndarray              # True where EIA published a figure for that edge and month
    unsure: np.ndarray              # True for a country missing from a list that falls short of EIA's total
    quiet: np.ndarray               # True for a blank that counts as nothing moved in an average, because EIA was collecting the data by then
    missing: dict[tuple[str, str], np.ndarray]      # kb/d by which each list falls short, by kind ("import"), region and month. Before a list began, that is all of the trade
    covered: dict[tuple[str, str], np.ndarray]      # True for the months that an average by country includes
    began: dict[str, int]           # month number of the first figure, by EIA series
    column: dict[str, int] = field(default_factory=dict)

    def table(self, months: int = 1) -> np.ndarray:
        """Monthly values to show, or to average over several months.

        EIA leaves a month blank when it has nothing to report. One such month shows as "not reported", but an average
        counts it as nothing moved. Averaging only the months with a figure would give far too much for a corridor that
        runs now and then. Months before EIA began to collect the data stay out of every average.
        """
        return self.values if months <= 1 else np.where(self.quiet, 0.0, self.values)

    def short_by(self, kind: str, region: str, pos: int, months: int = 1) -> float:
        """Average kb/d that EIA's total has and the country list does not, over the same months as the averages by country."""
        w = slice(max(0, pos - months + 1), pos + 1)
        gap, days, counted = self.missing[kind, region][w], self.days[w], self.covered[kind, region][w]
        if counted.any():
            gap, days = gap[counted], days[counted]
        return float((gap * days).sum() / days.sum())

    def row(self, period: pd.Timestamp) -> int:
        i = month_number(pd.DatetimeIndex([period]))[0] - month_number(self.index[:1])[0]
        if i < 0 or i >= len(self.index):
            span = f"{self.index[0]:%B %Y} to {self.index[-1]:%B %Y}"
            raise LookupError(f"No {text_name(self.product)} movements for {period:%B %Y}. The data covers {span}.")
        return int(i)

    def series(self, edge_id: str) -> pd.Series:
        j = self.column.get(edge_id)
        return pd.Series(dtype=float, index=pd.DatetimeIndex([])) if j is None else pd.Series(self.values[:, j], index=self.index)


def month_number(periods: pd.DatetimeIndex | np.ndarray) -> np.ndarray:
    """Months since January 1970."""
    return np.asarray(periods, dtype="datetime64[M]").astype(np.int64)


def month_ends(first: int, last: int) -> pd.DatetimeIndex:
    """The last day of every month, from one month number to another. ``pd.date_range`` walks from month to month and takes a hundred times as long."""
    return pd.DatetimeIndex((np.arange(first + 1, last + 2).astype("datetime64[M]").astype("datetime64[D]") - 1).astype("datetime64[ns]"))


def _observations(base: Repo, key: str) -> tuple[np.ndarray, np.ndarray]:
    """Month numbers and values of one series, read straight from the table."""
    return _all_observations(base, [key])[1:]


def _all_observations(base: Repo, keys: list[str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Every figure of many series: the position of its series in ``keys``, its month number and its value.

    A product can have 1,700 series. One after the other they take a fifth of a second, and together a hundredth.
    """
    tables = {id(t): t for t in map(base._table, keys)}.values()                # the main table, or the one for trade by country, or both
    found = []
    for table in tables:
        mine = [(i, table.slices[k]) for i, k in enumerate(keys) if k in table.slices]
        if mine:
            rows = np.concatenate([np.arange(s.start, s.stop) for _, s in mine])
            owner, values = np.repeat([i for i, _ in mine], [s.stop - s.start for _, s in mine]), table.value[rows]
            have = ~np.isnan(values)
            found.append((owner[have], month_number(table.dates(rows[have])), values[have]))
    return tuple(map(np.concatenate, zip(*found))) if found else (np.zeros(0, int), np.zeros(0, np.int64), np.zeros(0))


_GRID_LOCK = threading.Lock()
GRIDS = 4                   # products to keep at 2 to 6 MB each: the four main ones, which the brief reads together. Another one takes 0.1 seconds to build


def grid(repo: Repo, product: str) -> Grid:
    """Every edge for one product, as far as ``repo`` can see. The full grid is built once per dataset, and a past view gets a cut of it."""
    if product not in PRODUCTS:
        raise LookupError(f"Unknown product: {product}. Choose from {', '.join(PRODUCTS)}.")
    base = repo._base()
    with _GRID_LOCK:
        per = base.worked_out("movements")
        if product not in per:
            per[product] = _build(base, product)
        per.move_to_end(product)
        while len(per) > GRIDS:
            per.popitem(last=False)
        full = per[product]
    return full if repo.as_of is None else _known_by(full, repo.latest_period("M"))


def _known_by(g: Grid, latest: pd.Timestamp) -> Grid:
    """The grid as it stood when ``latest`` was the newest month out.

    No row depends on a later one, so a cut is enough. The later months go, and so do the corridors, countries and
    series that had not appeared yet. A list of countries must not give away who starts to trade next year.
    """
    rows = int(g.index.searchsorted(latest, side="right"))
    if rows >= len(g.index):
        return g
    end = int(month_number(g.index[:1])[0]) + rows
    edges, kept = [], []
    for j, e in enumerate(g.edges):
        keys = tuple(k for k in e.keys if g.began[k] < end)
        if keys:
            edges.append(e if len(keys) == len(e.keys) else replace(e, keys=keys, data_class=_class_of(keys)))
            kept.append(j)
    if not edges:
        raise LookupError(f"EIA had not reported any {text_name(g.product)} movements by {latest:%B %Y}.")
    rows = int(np.flatnonzero(g.listed[:rows, kept].any(axis=1))[-1]) + 1                # a product can pause before the cut
    return Grid(g.product, g.index[:rows], g.days[:rows], edges, g.values[:rows, kept], g.listed[:rows, kept], g.unsure[:rows, kept], g.quiet[:rows, kept],
                {k: v[:rows] for k, v in g.missing.items()}, {k: v[:rows] for k, v in g.covered.items()}, g.began, {e.id: j for j, e in enumerate(edges)})


def _class_of(keys: tuple[str, ...]) -> DataClass:
    """One series is what EIA published. A sum of several is worked out."""
    return DataClass.REPORTED if len(keys) == 1 else DataClass.DERIVED


def _build(base: Repo, product: str) -> Grid:
    parts, partners = B._GAS if product == "GASOLINE" else (product,), partner_table()
    found: dict[str, dict] = {}
    for p in parts:
        for info in base.find(freq="M", product=p):
            if not info.component.startswith("move_") or info.partner not in PADDS or info.region not in (*PADDS, *SUBPADDS):
                continue
            mode = info.component.removeprefix("move_")
            eid = f"{info.partner}>{info.region}" + ("" if mode == "all" else f":{mode}")
            kind = "domestic" if info.region in PADDS else "detail"
            found.setdefault(eid, dict(kind=kind, origin=info.partner, destination=info.region, mode=mode, region=info.region, keys=[], partner=None))["keys"].append(info.key)
        for info in base.find(freq="M", product=p, trade=True):
            if info.region != "US" and info.region not in PADDS:
                continue
            who = partner_for(info.partner, info.region, partners)
            importing = info.component == "imports_from"
            origin, destination = (who.id, info.region) if importing else (info.region, who.id)
            found.setdefault(f"{origin}>{destination}", dict(kind="import" if importing else "export", origin=origin, destination=destination, mode="trade", region=info.region,
                                                             keys=[], partner=who))["keys"].append(info.key)
    if not found:
        raise LookupError(f"BARREL has no movements or trade by country for {text_name(product)}.")
    every = [k for m in found.values() for k in m["keys"]]
    owner, months, figures = _all_observations(base, every)
    if not len(owner):
        raise LookupError(f"EIA has not reported any {text_name(product)} movements.")
    starts = np.flatnonzero(np.r_[True, owner[1:] != owner[:-1]])               # the first figure of each series
    began = {every[i]: int(month) for i, month in zip(owner[starts], months[starts])}
    edges = [Edge(id=i, kind=m["kind"], origin=m["origin"], destination=m["destination"], mode=m["mode"], region=m["region"], keys=keys, data_class=_class_of(keys),
                  partner=m["partner"]) for i, m in sorted(found.items()) if (keys := tuple(k for k in m["keys"] if k in began))]
    first, last = int(months.min()), int(months.max())
    index = month_ends(first, last)
    days = index.days_in_month.to_numpy(dtype=float)
    columns, shape = {k: j for j, e in enumerate(edges) for k in e.keys}, (len(index), len(edges))
    cell = (months - first) * shape[1] + np.array([columns.get(k, 0) for k in every])[owner]
    listed = np.bincount(cell, minlength=shape[0] * shape[1]).reshape(shape) > 0
    values = np.where(listed, np.bincount(cell, weights=figures, minlength=shape[0] * shape[1]).reshape(shape), np.nan)         # the sum of all series of an edge
    # EIA collects a kind of movement from the first month in which it lists one, by that mode, for any place. Its regional lists can begin years after the national one.
    groups: dict[tuple[str, str, bool], list[int]] = {}
    for j, e in enumerate(edges):
        groups.setdefault((e.kind, e.mode, e.region == "US"), []).append(j)
    begun, collected = {k: np.logical_or.accumulate(listed[:, js].any(axis=1)) for k, js in groups.items()}, np.zeros_like(listed)
    for k, js in groups.items():
        collected[:, js] = begun[k][:, None]
    unsure, missing, covered = np.zeros_like(listed), {}, {}
    for kind in ("import", "export"):
        for region in ("US", *PADDS):
            js = [j for j, e in enumerate(edges) if (e.kind, e.region) == (kind, region)]
            total = _add_up([_observations(base, f"M.{kind}s.{p}.{region}") for p in parts], first, len(index))
            values[:, js], unsure[:, js], missing[kind, region], early = _unlisted(values[:, js], total, days)
            collected[:, js] &= ~early[:, None]
            covered[kind, region] = begun.get((kind, "trade", region == "US"), np.zeros(len(index), dtype=bool)) & ~early
    quiet = np.isnan(values) & (collected | unsure)
    return Grid(product, index, days, edges, values, listed, unsure, quiet, missing, covered, began, {e.id: j for j, e in enumerate(edges)})


def _add_up(series: list[tuple[np.ndarray, np.ndarray]], first: int, size: int) -> np.ndarray:
    """The sum of several series for ``size`` months from month number ``first``. Blank where none of them has a figure."""
    out = np.full(size, np.nan)
    for months, v in series:
        inside = (months >= first) & (months < first + size)
        at = months[inside] - first
        out[at] = np.where(np.isnan(out[at]), v[inside], out[at] + v[inside])
    return out


def _unlisted(values: np.ndarray, total: np.ndarray, days: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Decide what a blank means in one country list: no trade, or not known. A month is judged on its own figures, never on later ones.

    In nearly every month the listed countries add up to EIA's total, so the others had no trade. When the list
    falls short, somebody is missing from it, so a country that is not listed stays blank. When EIA left both the
    list and the total blank, every country stays blank too. Returns the values, the cells that stay blank because
    the list is short, the shortfall in kb/d for each month, and the months with trade before the list began.
    """
    blank = np.isnan(values)
    some = ~blank.all(axis=1)
    began = np.logical_or.accumulate(some)
    gap = np.nan_to_num(total - np.nansum(values, axis=1))  # a total that EIA left blank cannot show a shortfall
    short = gap * days > B.TOLERANCE_KB
    no_trade = began & ~short & (some | ~np.isnan(total))
    return np.where(blank & no_trade[:, None], 0.0, values), blank & (began & short)[:, None], np.where(short, gap, 0.0), ~began & short


def month_of(repo: Repo, at: str | pd.Timestamp | None = None, g: Grid | None = None) -> pd.Timestamp:
    """The month to show: the one that contains ``at`` if it is complete, never one that is not yet public.

    For a product EIA has stopped reporting, the last reported month is the latest one there is.
    """
    latest = repo.latest_period("M")
    if g is not None:
        latest = min(latest, g.index[-1])
    if at is None or at == "":
        return latest
    if isinstance(at, str) and re.fullmatch(r"\d{4}-\d{2}", at):
        end = parse_day(f"{at}-01") + pd.offsets.MonthEnd(0)
    else:
        t = parse_day(at)
        end = t if t == t + pd.offsets.MonthEnd(0) else t - pd.offsets.MonthEnd(1)      # the last month that had ended by this date
    return min(end, latest)


def parse_day(text: str | pd.Timestamp) -> pd.Timestamp:
    try:
        day = pd.Timestamp(text)
    except (ValueError, TypeError):
        day = pd.NaT
    if pd.isna(day):
        raise ValueError(f"'{text}' is not a date. Use YYYY-MM-DD or YYYY-MM.")
    return day.tz_localize(None).normalize()


# ---------------------------------------------------------------------------
# Seasonal context and averages, for every edge at once
# ---------------------------------------------------------------------------
def context(values: np.ndarray, pos: int, spec: S.Spec = SPEC, past: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Seasonal statistics for every column at row ``pos``.

    The numbers match ``seasonality.snapshot``. Doing all columns at once keeps
    a product with a thousand edges fast enough to use on screen. ``past`` is what earlier
    years are taken from, when blank months count as nothing moved there (see ``Grid.table``).
    """
    past = values if past is None else past
    v = values[pos]
    n = values.shape[1]
    hist = np.full((n, spec.years), np.nan)
    for k in range(1, spec.years + 1):
        if pos >= 12 * k:
            hist[:, k - 1] = past[pos - 12 * k]
    years = np.sum(~np.isnan(hist), axis=1)
    same = np.where((years >= spec.min_years)[:, None], hist, np.nan)
    size = np.sum(~np.isnan(same), axis=1)
    before = values[pos - 1] if pos >= 1 else np.full(n, np.nan)
    a_year_ago = values[pos - 12] if pos >= 12 else np.full(n, np.nan)
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore", RuntimeWarning)
        avg, lo, hi = np.nanmean(same, axis=1), np.nanmin(same, axis=1), np.nanmax(same, axis=1)
        middle = S.row_percentiles(same, (50,))[0]
        spread = np.nanstd(same, axis=1, ddof=1)
        mad = S.row_percentiles(np.abs(same - middle[:, None]), (50,))[0] * S.MAD_TO_SIGMA
        rank = np.nansum(same < v[:, None], axis=1) + 0.5 * np.nansum(same == v[:, None], axis=1)
        return {
            "value": v, "previous": before, "change": v - before, "change_4": v - before, "yoy": v - a_year_ago,
            "avg": avg, "min": lo, "max": hi, "deviation": v - avg,
            "deviation_pct": np.where(np.abs(avg) > 1e-9, 100 * (v - avg) / np.abs(avg), np.nan),
            "percentile": np.where((size > 0) & ~np.isnan(v), 100 * rank / np.maximum(size, 1), np.nan),
            "z": np.where(spread > 0, (v - avg) / spread, np.nan), "robust_z": np.where(mad > 0, (v - middle) / mad, np.nan),
            "years": years,
        }


def trailing(values: np.ndarray, days: np.ndarray, months: int) -> np.ndarray:
    """Average daily rate over the last ``months`` months, weighted by days, over the months that have data."""
    if months <= 1:
        return values
    have = ~np.isnan(values)
    volume = np.vstack([np.zeros((1, values.shape[1])), np.cumsum(np.where(have, values, 0.0) * days[:, None], axis=0)])
    weight = np.vstack([np.zeros((1, values.shape[1])), np.cumsum(have * days[:, None], axis=0)])
    out = np.full_like(values, np.nan)
    if len(values) >= months:
        v, w = volume[months:] - volume[:-months], weight[months:] - weight[:-months]
        with np.errstate(all="ignore"):
            out[months - 1:] = np.where(w > 0, v / np.where(w > 0, w, 1), np.nan)
    return out


def highest(values: np.ndarray, pos: int, index: pd.DatetimeIndex) -> tuple[np.ndarray, list[str | None]]:
    """The highest month in the five years up to and including ``pos``, for every column."""
    window = values[max(0, pos - HIGH_MONTHS + 1): pos + 1]
    empty = np.isnan(window).all(axis=0)
    top = np.where(empty, np.nan, np.nan_to_num(window, nan=-np.inf).max(axis=0))
    where = np.nan_to_num(window, nan=-np.inf).argmax(axis=0) + max(0, pos - HIGH_MONTHS + 1)
    return top, [None if e else f"{index[i]:%Y-%m-%d}" for e, i in zip(empty, where)]


def num(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def iso(d: pd.Timestamp) -> str:
    return f"{d:%Y-%m-%d}"


def edge_stats(ctx: dict[str, np.ndarray], j: int, data_class: DataClass, period: pd.Timestamp, ref: str | None = None, note: str | None = None) -> dict:
    """One column of :func:`context` in the shape of the API's ``Seasonal`` model."""
    out = {k: num(ctx[k][j]) for k in _STATS}
    missing = out["value"] is None
    return {**out, "years": int(ctx["years"][j]), "streak": None, "unit": UNIT, "data_class": DataClass.UNAVAILABLE if missing else data_class,
            "ref": None if missing else ref, "period": iso(period), "note": note or ("EIA did not report this movement for the month." if missing else None)}


def seasonal_of(s: pd.Series, period: pd.Timestamp, unit: str, data_class: DataClass, ref: str | None = None, note: str | None = None,
                counted: pd.Series | None = None) -> dict | None:
    """Seasonal context for one series, in the shape of the API's ``Seasonal`` model.

    ``counted`` is the same series with blank months as nothing moved. The comparison with earlier years uses it.
    """
    stats = S.snapshot(s, "M", period)
    if not stats or stats["date"] != iso(period):
        return None
    before = num(s.get(period - pd.offsets.MonthEnd(1)))       # the month before, not the last month that had a figure
    change = None if before is None else stats["value"] - before
    kept = {"previous": before, "change": change, "change_4": change, "yoy": stats["yoy"], "streak": stats["streak"]}
    if counted is not None:
        stats = S.snapshot(counted, "M", period)
    return {**{k: stats.get(k) for k in (*_STATS, "years")}, **kept, "unit": unit, "data_class": data_class, "ref": ref, "period": iso(period), "note": note}


def quantity(value, unit: str, data_class: DataClass, period: pd.Timestamp, ref: str | None = None, note: str | None = None) -> dict:
    v = num(value)
    if v is None:
        data_class, ref = DataClass.UNAVAILABLE, None
    return {"value": v, "unit": unit, "data_class": data_class, "ref": ref, "period": iso(period), "note": note}


def published(keys: tuple[str, ...], period: pd.Timestamp, months: int = 1, listed: bool = True) -> tuple[DataClass, str | None]:
    """Class and reference of a volume built from these EIA series. One series for one month is what EIA published, unless
    EIA did not list it for the month (``listed`` is false): then BARREL worked out the zero from the rest of the list."""
    if months > 1 or not listed:
        return DataClass.DERIVED, None
    return _class_of(keys), series_ref(keys[0], period) if len(keys) == 1 else None


def plot_line(id: str, name: str, s: pd.Series, data_class: DataClass, unit: str = UNIT, key: str | None = None, note: str | None = None) -> dict:
    """A series ready to plot, in the shape of the API's ``Line`` model."""
    return {"id": id, "name": name, "unit": unit, "data_class": data_class, "dates": [iso(d) for d in s.index], "values": [num(x) for x in s],
            "key": key, "note": note}


def ended_note(repo: Repo, g: Grid) -> list[str]:
    """Say so when EIA has stopped reporting a product, so an old month is not mistaken for the latest."""
    if g.index[-1] >= repo.latest_period("M"):
        return []
    return [f"EIA's movement and trade data for {text_name(g.product)} ends in {g.index[-1]:%B %Y}, so this is the latest month available."]


def release_info(period: pd.Timestamp) -> dict:
    r = release_for("M", period.date())
    return {"released_at": r.at.isoformat(), "release_basis": r.basis}


# ---------------------------------------------------------------------------
# Small helpers the flow files share
# ---------------------------------------------------------------------------
def region_name(id: str) -> str:
    """Name of a region or trade region as a label."""
    return REGIONS[id].short if id in REGIONS else id.removeprefix("TR:")


def in_text(region: str, start: bool = False) -> str:
    """A US region inside a sentence, or at its start: "the East Coast", "The Rocky Mountain region"."""
    name = REGIONS["US"].name if region == "US" else REGIONS[region].short + (" region" if region == "P4" else "")
    return f"{'The' if start else 'the'} {name}"


def trade_level(g: Grid, kind: str) -> str:
    """Regional tables where EIA publishes them, otherwise the national table (crude imports)."""
    return "PADD" if any(e.kind == kind and e.region in PADDS for e in g.edges) else "US"


def row_total(block: np.ndarray) -> np.ndarray:
    """Row sums, empty where every column is empty."""
    return np.where(np.isnan(block).all(axis=1), np.nan, np.nansum(block, axis=1))


def remainder(g: Grid, whole: int, split: list[int], table: np.ndarray | None = None) -> np.ndarray:
    """Movement by modes EIA does not itemise. Under a thousand barrels a month is rounding, so it counts as zero."""
    v = g.values if table is None else table
    itemised = np.nansum(v[:, split], axis=1) if split else 0.0
    rest = v[:, whole] - itemised
    return np.where(np.isnan(v[:, whole]), np.nan, np.where(rest * g.days < 1.0, 0.0, rest))


def percent(top, bottom) -> float | None:
    a, b = num(top), num(bottom)
    return None if a is None or b is None or b <= 0 else 100 * a / b


def period_text(period: pd.Timestamp, months: int) -> str:
    return f"{period:%B %Y}" if months <= 1 else f"the {months} months to {period:%B %Y}"


def short_list_note(kind: str, region: str, gap: float) -> str:
    """For a month in which the listed countries do not add up to EIA's total."""
    return (f"The countries listed for this period fall {kbd(gap)} kb/d short of EIA's total {kind}s for {in_text(region)}. "
            "So a country that is not listed may still have traded.")


CANADA_NOTE = "EIA names Canada, not the province. BARREL puts it in the east or the west by the US region that borders it."


# ---------------------------------------------------------------------------
# Supply of a region, used for shares and dependency
# ---------------------------------------------------------------------------
COMPONENT_GASOLINE = {"GASOLINE_FIN", "GASOLINE_BC", "RBOB", "CBOB", "GASOLINE_RFG", "GASOLINE_CONV"}
NO_SPLIT = {
    **{p: "Shares of supply are not shown for parts of gasoline. Refiners turn blending components into finished gasoline, so the same barrel would be "
          "counted twice. Choose total motor gasoline instead." for p in COMPONENT_GASOLINE},
    "TOTAL": "Shares of supply are not shown for total petroleum. Refineries turn crude into products, so the same barrel would be counted twice. Choose one product instead.",
}


def balance_of(repo: Repo, product: str, region: str) -> B.Balance | None:
    """The monthly balance, or ``None`` where EIA does not publish one for this product and region."""
    if not B.supported(product, region, "M"):
        return None
    try:
        return B.get_balance(repo, product, region, "M")
    except LookupError:
        return None


def published_total(repo: Repo, product: str, region: str, name: str) -> tuple[tuple[str, ...], pd.Series | None]:
    """EIA's published line for one region ("imports", "receipts"), with its series. Total gasoline adds its two parts.

    The balance has the same figures, but it does not exist for every product and every month.
    """
    parts = {k: s for p in (B._GAS if product == "GASOLINE" else (product,)) if len(s := repo.get(k := f"M.{name}.{p}.{region}"))}
    return tuple(parts), pd.concat(list(parts.values()), axis=1).sum(axis=1, min_count=1) if parts else None


def published_lines(repo: Repo, product: str, name: str) -> tuple[dict[str, tuple[tuple[str, ...], pd.Series]], pd.DataFrame]:
    """:func:`published_total` for every region that has one, and the same lines for averages.

    EIA leaves a region blank in a month with nothing to report. So from the first month in which any region has a
    figure, a blank counts as nothing moved in an average, as it does for a corridor. The national line can begin decades earlier.
    Every month on screen needs the same lines, so the dataset keeps them. A past view sees fewer months and works out its own.
    """
    if repo.as_of is not None:
        return _published_lines(repo, product, name)
    kept = repo.worked_out("published lines")
    if (product, name) not in kept:
        kept[product, name] = _published_lines(repo, product, name)
    return kept[product, name]


def _published_lines(repo: Repo, product: str, name: str) -> tuple[dict[str, tuple[tuple[str, ...], pd.Series]], pd.DataFrame]:
    found = {r: published_total(repo, product, r, name) for r in ("US", *PADDS)}
    lines = {r: (keys, s.set_axis(B.calendar(s.index))) for r, (keys, s) in found.items() if s is not None}
    counted = pd.DataFrame({r: s for r, (_, s) in lines.items()})
    if lines:
        counted = counted.reindex(month_ends(*month_number(pd.DatetimeIndex([counted.index[0], repo.latest_period("M")]))))
        for level in filter(None, ([r for r in lines if r == "US"], [r for r in lines if r != "US"])):
            begun = counted[level].notna().any(axis=1).cummax().to_numpy()
            counted[level] = counted[level].mask(counted[level].isna().to_numpy() & begun[:, None], 0.0)
    return lines, counted


def supply_frame(repo: Repo, product: str, region: str) -> pd.DataFrame | None:
    """Monthly supply of one region by source, plus implied demand. ``None`` where the split makes no sense.

    Supply is own production, ethanol blended (gasoline only), imports and **gross** receipts from
    other regions. Stock draws and EIA's balancing adjustment are left out: neither is a source of barrels.
    """
    b = None if product in NO_SPLIT else balance_of(repo, product, region)
    if b is None:
        return None
    v = b.values
    out = pd.DataFrame(index=v.index)
    out["production"] = v[[r for r in OWN if r in v]].sum(axis=1, min_count=1)
    if "ethanol_blended" in v:
        out["ethanol"] = v["ethanol_blended"]
    out["imports"] = v["imports"]
    if region != "US":
        parts = [repo.series("M", "receipts", p, region) for p in (B._GAS if product == "GASOLINE" else (product,))]
        out["receipts"] = pd.concat(parts, axis=1).reindex(v.index).sum(axis=1, min_count=1)
    out["supply"] = out.clip(lower=0).sum(axis=1, min_count=1)
    out["demand"] = v[[r for r in demand_rows(product) if r in v]].sum(axis=1, min_count=1)
    return out


def demand_rows(product: str) -> tuple[str, ...]:
    """Balance lines that count as use: refinery runs for crude, blending and other use for biofuels, implied demand for the rest."""
    if product == "CRUDE":
        return ("refinery_inputs",)
    return ("refinery_inputs", "product_supplied") if product in BIOFUELS else ("product_supplied",)


def window_mean(s: pd.Series, period: pd.Timestamp, months: int) -> float | None:
    """Day-weighted average over the last ``months`` months ending at ``period``, over the months that have data."""
    w = s[(s.index <= period) & (s.index > period - pd.offsets.MonthEnd(months))].dropna()
    if w.empty:
        return None
    d = w.index.days_in_month.to_numpy(dtype=float)
    return float((w.to_numpy(dtype=float) * d).sum() / d.sum())


def shares_text(parts: list[tuple[str, float]]) -> str:
    """Shares with the same decimal as the figures beside the sentence, largest first: "67.9% other US regions, 23.5% own production".

    Whole numbers that are made to add up to 100 can differ by one from the figure they stand beside. One source is all of it only if there was no other.
    """
    total = sum(v for _, v in parts)
    if total <= 0:
        return "none"
    def text(x: float) -> str:
        return "100%" if x == 100 else "less than 0.1%" if x < 0.05 else "more than 99.9%" if x >= 99.95 else f"{math.floor(10 * x + 0.5 + 1e-9) / 10:.1f}%"
    return ", ".join(f"{text(100 * v / total)} {n}" for n, v in sorted(parts, key=lambda p: -p[1]) if v > 0)


def demand_name(product: str) -> str:
    if product == "CRUDE":
        return "refinery crude runs"
    return "blending and other use" if product in BIOFUELS else "implied demand"


def cover_text(cover: float, product: str) -> str:
    """How far own production would go. When demand is close to zero, a percentage in the thousands reads like a mistake."""
    if cover <= 0:
        return f"Its own production would cover none of {demand_name(product)}."
    if cover >= 1000:
        return f"Its own production was {cover / 100:,.0f} times {demand_name(product)}."
    return f"Its own production would cover {share_text(cover)} of {demand_name(product)}."


# ---------------------------------------------------------------------------
# Conservation
# ---------------------------------------------------------------------------
CONSERVATION_NOTE = ("EIA works out receipts and shipments from the same survey reports. So a pass shows that the data is complete and mapped correctly. "
                     "It does not prove that every barrel was measured.")


def conservation(repo: Repo, product: str, period: pd.Timestamp, months: int = HIGH_MONTHS) -> dict:
    """Do receipts equal shipments, and do net receipts equal the balance? Gaps are in thousand barrels for a month.

    A total EIA left blank cannot be checked, so it is skipped rather than counted as a pass.
    """
    g = grid(repo, product)
    pos = g.row(period)
    lo = max(0, pos - months + 1)
    idx, days = g.index[lo: pos + 1], g.days[lo: pos + 1]
    parts = B._GAS if product == "GASOLINE" else (product,)

    def total(component: str) -> pd.DataFrame:
        return pd.DataFrame({r: pd.concat([repo.series("M", component, p, r) for p in parts], axis=1).reindex(idx).sum(axis=1, min_count=1) for r in PADDS})

    def itemised(end: str) -> pd.DataFrame:
        out = pd.DataFrame(0.0, index=idx, columns=list(PADDS))
        for j, e in enumerate(g.edges):
            if e.kind == "domestic" and e.mode == "all":
                out[getattr(e, end)] += np.nan_to_num(g.values[lo: pos + 1, j], nan=0.0)
        return out

    received, shipped = total("receipts"), total("shipments")
    if received.isna().all(axis=None) and shipped.isna().all(axis=None):
        return {"checks": [], "passed": None, "tolerance_kb": B.TOLERANCE_KB, "note": "EIA does not publish receipts and shipments for this product."}
    net = pd.DataFrame(np.nan, index=idx, columns=list(PADDS))
    for r in PADDS:
        b = balance_of(repo, product, r)
        if b is not None and "net_receipts" in b.values:
            net[r] = b.values["net_receipts"].reindex(idx)
    kb = pd.Series(days, index=idx)
    gaps = [
        ("national", "Receipts into all regions equal shipments out of all regions", (received.sum(axis=1, min_count=1) - shipped.sum(axis=1, min_count=1)).to_frame("US")),
        ("receipts", "Movements into each region add up to its published receipts", itemised("destination") - received),
        ("shipments", "Movements out of each region add up to its published shipments", itemised("origin") - shipped),
        ("net", "Net receipts in the balance equal receipts minus shipments", net - (received - shipped)),
    ]
    checks = []
    for id, name, d in gaps:
        size = (d.mul(kb, axis=0)).abs()
        now = size.iloc[-1]
        worst = size.stack()
        top = worst.idxmax() if len(worst) else None
        shown = top is not None and worst[top] >= 0.5          # a gap of nothing has no month
        checks.append({
            "id": id, "name": name, "passed": None if now.isna().all() else bool(now.max() <= B.TOLERANCE_KB),
            "gap_kb": num(now.max()), "gap_region": None if now.isna().all() or now.max() < 0.5 else REGIONS[now.idxmax()].short,
            "largest_kb": None if top is None else float(worst[top]), "largest_month": iso(top[0]) if shown else None, "largest_region": REGIONS[top[1]].short if shown else None,
            "months_checked": int(size.notna().any(axis=1).sum()),
        })
    done = [c["passed"] for c in checks if c["passed"] is not None]
    return {"checks": checks, "passed": all(done) if done else None, "tolerance_kb": B.TOLERANCE_KB, "note": CONSERVATION_NOTE}
