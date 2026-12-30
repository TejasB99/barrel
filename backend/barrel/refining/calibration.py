"""How close the process model comes to EIA's refinery yields, by region, year and product.

For each region and year the model gets what EIA reports as input: the crude run, the feed of the catalytic crackers,
hydrocrackers, cokers and reformers, the gravity and sulfur of the crude, and the feeds that refineries bought. It returns
product yields. EIA's own yields say how right they are. This tests the yields and the routing. It does not test a
forecast, because nobody knows next year's unit feeds.

Three kinds of year:

- ``set``: 2025. The process file takes averages of 2025, and five of its settings were chosen on it. Errors here flatter the model.
- ``earlier``: years before 2025, with the 2025 settings unchanged.
- ``later``: months after 2025. No setting was tuned on them, so this is the test to judge the model by.

A model needs a yardstick. ``US average`` is the error of someone who uses the US yields for every region.
``Year before`` is the error of someone who uses the region's own yields of the year before.

EIA publishes no yields for one refinery. Six owners' tables do (``owner_yields.json``), and ``against_owners`` compares them
with the model. That is the only direct test of the estimates for a single site.

No setting is ever moved out of its range to fit better. ``misfits`` names each lasting miss of a region, and says whether
any setting could close it inside the range that the process file gives.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Mapping

import numpy as np
import pandas as pd

from ..core.calendar import EASTERN
from ..store.repo import Repo
from . import inputs, process
from .cache import remembered
from .process import listed

SET_YEAR = 2025
FIRST_YEAR = 2011               # the stored inputs start in January 2010, and the first year needs a year before it
PADDS = ("P1", "P2", "P3", "P4", "P5")
REGIONS = ("US", *PADDS, *(r for r in inputs.REGIONS if r.startswith("RD_")))
FED = ("FCC", "HCU", "COKER", "REFORMER")       # units whose feed EIA reports

#: Line: name, and the EIA yields that it adds up.
LINES: dict[str, tuple[str, tuple[str, ...]]] = {
    "GASOLINE": ("Gasoline", ("GASOLINE_FIN",)),
    "DISTILLATE": ("Diesel and heating oil", ("DISTILLATE",)),
    "JET": ("Jet fuel and kerosene", ("JET", "KEROSENE")),
    "MIDDLE": ("Diesel and jet together", ("DISTILLATE", "JET", "KEROSENE")),
    "COKE": ("Petroleum coke", ("PETROLEUM_COKE",)),
    "ASPHALT": ("Asphalt", ("ASPHALT_AND_ROAD_OIL",)),
    "RESID": ("Residual fuel oil", ("RESID",)),
    "LPG": ("Propane, propylene and butanes", ("HYDROCARBON_GAS_LIQUIDS",)),
    "FUEL_GAS": ("Fuel gas", ("STILL_GAS",)),
    "GAIN": ("Processing gain", ("PROCESSING_GAIN",)),
}
MAIN = ("GASOLINE", "DISTILLATE", "JET")
SHORT = {"GASOLINE": "gasoline", "DISTILLATE": "diesel", "JET": "jet"}      # for lists of the three
LIGHT_FEEDS = ("isobutane", "normal_butane", "natural_gasoline")
BOUGHT = ("heavy_gasoils", *LIGHT_FEEDS)
FLOWS = ("crude", *FED, *BOUGHT)
ALWAYS = frozenset({"GASOLINE_FIN", "DISTILLATE"})      # a month without these is a month without data. A blank in the others means none made
GOOD, FAIR = 1.5, 3.0           # points. BARREL's own limits for the words "close" and "fair"
LASTING = 1.0                   # points. A miss of this size over several years is worth an explanation
SMALL = 0.2                     # points. Less than this is no help
MISFITS_NOTE = "BARREL moves no setting to fit this test, not even inside its range. A model fitted to its own test proves nothing."

#: Why the model can miss a line, by the sign of the miss. From the simplifications that the process file lists.
REASONS: dict[tuple[str, int], str] = {
    ("GASOLINE", -1): "How much naphtha fits into gasoline is uncertain, because the model mixes octane in a straight line and makes one average grade.",
    ("GASOLINE", 1): "How much naphtha fits into gasoline is uncertain, because the model mixes octane in a straight line and makes one average grade.",
    ("DISTILLATE", -1): "The model keeps fixed cuts and unit yields. Refiners move oil into diesel when diesel pays more.",
    ("JET", -1): "The model keeps the share of jet of 2025.", ("JET", 1): "The model keeps the share of jet of 2025.",
    ("RESID", -1): "The model runs a region as one plant, so its cokers also take the residue of sites that sell it as fuel oil.",
    ("RESID", 1): "The model sells most slurry oil of the catalytic crackers as fuel oil. Some of it goes to cokers.",
    ("LPG", 1): "The model sells propane and butanes that real plants burn, because its units make too little fuel gas.",
    ("FUEL_GAS", -1): "The published yields of the units make too little gas.",
}

METHOD = (
    "For each region and year, the model gets EIA's crude input, the feed of each cracker, coker and reformer, the gravity and sulfur of the crude, and the feeds that refineries bought.",
    "The crude starts as the region's blend of 2025. Its parts then move by the smallest amount that gives EIA's gravity and sulfur of that year.",
    "The other units keep their size of 1 January 2026 against the crude unit. All other settings stay at their usual values.",
    "Yields use EIA's definition: output as a share of crude, hydrogen and net unfinished oils, with bought butane and natural gasoline taken out of gasoline. Jet includes kerosene. Coke includes the coke that catalytic crackers burn.",
    "The gap is the model's yield minus EIA's yield, in percentage points.",
)
LIMITATIONS = (
    "The process file was made from 2025 data, so 2025 is not a test. The months after 2025 are.",
    "The test gives the model the real unit feeds. A what-if run also has to assume them, so its error is larger.",
    "EIA publishes yields for regions only. For single refineries there are two weaker tests: all sites added together, and six refineries whose owners publish yields.",
    "EIA revises its monthly data once a year. The last months can still change.",
)


@dataclass(frozen=True)
class Case:
    """What EIA reports for one region and year."""

    region: str
    year: int
    months: int
    last_month: pd.Timestamp
    crude: float                        # kb/d
    feeds: Mapping[str, float]          # kb/d by unit
    bought: Mapping[str, float]         # percent of crude, net
    gravity: float | None
    sulfur: float | None
    basis: float                        # EIA's denominator over crude input
    eia: Mapping[str, float]            # yields by line, percent
    year_before: Mapping[str, float] | None     # EIA's yields in the same months a year earlier


@dataclass(frozen=True)
class Row:
    """One line of the check, in percent and percentage points."""

    region: str
    year: int
    line: str
    eia: float
    model: float
    year_before: float | None           # EIA's yield a year earlier
    us_average: float | None            # EIA's yield for the whole US in the same year

    @property
    def gap(self) -> float:
        return self.model - self.eia


def role(year: int) -> str:
    return "set" if year == SET_YEAR else "earlier" if year < SET_YEAR else "later"


# ---------------------------------------------------------------------------
# What EIA reports
# ---------------------------------------------------------------------------
def reported(repo: Repo, part: str, region: str) -> pd.Series:
    """EIA's monthly yield of one product. One district is not in the dataset, because EIA codes it in its own way. Its yields are with the stored inputs."""
    s, stored = repo.get(f"M.yield_pct.{part}.{region}", start=inputs.FIRST_MONTH), inputs.load()
    return s if len(s) or stored is None else stored.get(f"yield.{part}", region, repo.as_of)


@remembered(128)
def cases(repo: Repo, region: str) -> dict[int, Case]:
    """Every year of a region that has at least three months of inputs and yields in this view of the data."""
    stored = inputs.load()
    if stored is None:
        return {}
    items = {i: stored.get(i, region, repo.as_of) for i in inputs.ITEMS}
    yields = {part: reported(repo, part, region) for part in sorted({c for _, parts in LINES.values() for c in parts})}
    months = items["crude"].index
    for part in ALWAYS:
        months = months.intersection(yields[part].index)
    if not len(months):
        return {}

    def get(s: pd.Series) -> np.ndarray:
        """The values of these months, NaN where EIA has none. Faster than a reindex."""
        out = np.full(len(months), np.nan)
        if len(s):
            at = np.minimum(np.searchsorted(s.index.to_numpy(), months.to_numpy()), len(s) - 1)
            hit = s.index.to_numpy()[at] == months.to_numpy()
            out[hit] = s.to_numpy(dtype=float)[at[hit]]
        return out

    x = {i: get(s) for i, s in items.items()}
    flow = {i: np.nan_to_num(v) for i, v in x.items() if i not in ("gravity", "sulfur")}            # EIA leaves a month blank when a region bought or ran none
    made = {part: np.nan_to_num(get(s)) for part, s in yields.items()}
    flows = np.array([flow[i] for i in FLOWS])
    lines = np.array([sum(made[part] for part in parts) * (-1 if line == "GAIN" else 1) for line, (_, parts) in LINES.items()])     # EIA shows a gain as a negative loss
    days, year, number = months.days_in_month.to_numpy(dtype=float), months.year.to_numpy(), months.month.to_numpy()
    barrels = flow["crude"] * days
    base = (flow["crude"] + flow["unfinished_oils"] + flow["hydrogen"]) * days
    density = 141.5 / (131.5 + x["gravity"])
    tested = np.isfinite(density) & np.isfinite(x["sulfur"])
    average = lambda rows, weight, pick: (rows[..., pick] @ weight[pick] / weight[pick].sum()).tolist()

    out = {}
    for this in np.unique(year).tolist():
        now = year == this
        if now.sum() < 3 or not barrels[now].sum() > 0:
            continue
        same, known = (year == this - 1) & np.isin(number, number[now]), now & tested
        run = dict(zip(FLOWS, average(flows, days, now)))
        heavy = average(density, barrels, known) if known.any() else None
        out[this] = Case(
            region, this, int(now.sum()), months[now][-1], run["crude"], {u: run[u] for u in FED}, {f: 100 * run[f] / run["crude"] for f in BOUGHT},
            141.5 / heavy - 131.5 if heavy else None, average(x["sulfur"], barrels * density, known) if heavy else None, float(base[now].sum() / barrels[now].sum()),
            dict(zip(LINES, average(lines, base, now))), dict(zip(LINES, average(lines, base, same))) if same.sum() == now.sum() else None)
    return out


def behind(repo: Repo) -> str | None:
    """A sentence if a refresh has brought newer yields than the stored inputs, so that the check stops too early. None in a past view."""
    stored, last = inputs.load(), repo.latest("M.yield_pct.GASOLINE_FIN.US")
    if repo.as_of is not None or stored is None or last is None:
        return None
    crude = stored.get("crude", "US")
    if crude.empty or crude.index[-1] >= last[0]:
        return None
    return f"EIA has published yields up to {last[0]:%B %Y}, but BARREL's stored refinery inputs end in {crude.index[-1]:%B %Y}. So the check stops there. To bring it up to date, run: {inputs.COMMAND}"


# ---------------------------------------------------------------------------
# What the model makes of it
# ---------------------------------------------------------------------------
MOVERS = ("light_sweet", "light_sweet_spr", "medium_sweet", "medium_sour_spr", "alaska_north_slope", "medium_sour", "heavy_canadian")


def moved_crude(crude: dict, gravity: float, sulfur: float) -> dict[str, float]:
    """Cuts of a crude blend after the smallest change of its parts that gives this gravity and sulfur. Returns process settings."""
    lib = process.library()
    others = [lib.crudes[c] for c in MOVERS]
    density = lambda api: 141.5 / (131.5 + api)
    of = lambda c: (density(c["api_gravity"]["mid"]), density(c["api_gravity"]["mid"]) * c["sulfur_wt_pct"]["mid"])
    start, rows = np.array(of(crude)), np.array([of(c) for c in others]).T
    a = rows - start[:, None]                                  # what one unit of each crude does when it replaces the blend
    move = a.T @ np.linalg.solve(a @ a.T, np.array([density(gravity), density(gravity) * sulfur]) - start)
    mix = lambda get: get(crude) + float(sum(m * (get(c) - get(crude)) for m, c in zip(move, others)))
    cuts = {f"cut.{k}": max(0.0, mix(lambda c: c["yields"][k]["mid"])) for k in process.CUTS}
    total = sum(cuts.values())
    out = {k: 100 * v / total for k, v in cuts.items()}
    out |= {f"swing.{k}": max(0.0, mix(lambda c: c["swing_cuts"][k]["mid"])) for k in crude["swing_cuts"]}
    residue = mix(lambda c: c["yields"]["vacuum_residue"]["mid"])
    carbon = mix(lambda c: c["residue_carbon_wt_pct"]["mid"] * c["yields"]["vacuum_residue"]["mid"]) / residue
    made = process.coker_yields(carbon)
    return out | {f"yield.COKER.{k}": v for k, v in made.items()} | {"gain.COKER": sum(made.values()) - 100}


def case_run(plant: process.Plant, case: Case) -> tuple[process.Plant, dict[str, float]]:
    """A region sized and fed as EIA reports it for one year: the plant and its settings."""
    value = {k: p.value for k, p in process.parameters(plant).items()}
    crude_unit = case.crude / (value["load.CDU"] / 100)
    size = crude_unit / plant.stream_kbd
    capacity = {u: c * size for u, c in plant.capacity.items()} | {u: x / (value[f"load.{u}"] / 100) for u, x in case.feeds.items()}
    sized = replace(plant, capacity=capacity, calendar_kbd=plant.calendar_kbd * size, asphalt_kbd=plant.asphalt_kbd * size)
    given = {f"buy.{f}": x for f, x in case.bought.items()}
    if case.gravity is not None and case.sulfur is not None:
        given |= moved_crude(process.crude_record(plant), case.gravity, case.sulfur)
    return sized, given


def run_case(plant: process.Plant, case: Case) -> process.Result:
    """Run a region with the inputs that EIA reports for one year."""
    sized, given = case_run(plant, case)
    return process.run(sized, process.Settings(overrides=given))


def on_eia_basis(results: list[process.Result], basis: float, bought: float | None = None) -> dict[str, float]:
    """Yields as EIA defines them, from one run or from many added together. ``bought`` is the butane and natural gasoline that refineries usually buy, in percent of crude."""
    share = 100 / sum(r.balance.feed for r in results)
    made = {p: share * sum(r.products[p] for r in results) for p in ("GASOLINE", "DISTILLATE", "JET", "COKE", "ASPHALT", "RESID", "LPG")}
    burnt = {m: share * sum(s.kbd for r in results for s in r.streams if s.target == "FUEL" and s.material == m) for m in ("catalyst_coke", "fuel_gas")}
    made["GASOLINE"] -= share * sum(r.purchased[f] for r in results for f in LIGHT_FEEDS) if bought is None else bought
    made["COKE"] += burnt["catalyst_coke"]
    made |= {"MIDDLE": made["DISTILLATE"] + made["JET"], "FUEL_GAS": burnt["fuel_gas"], "GAIN": share * sum(r.balance.gain for r in results)}
    return {line: float(made[line] / basis) for line in LINES}


@remembered(1024)
def check(repo: Repo, region: str, year: int) -> tuple[Row, ...]:
    """The model against EIA for one region and year. Empty if EIA's data does not cover it."""
    case, us = cases(repo, region).get(year), cases(repo, "US").get(year)
    if case is None:
        return ()
    try:
        plant = process.Plant.from_region(repo, region, as_listed=True)
    except LookupError:
        return ()
    made = on_eia_basis([run_case(plant, case)], case.basis, sum(case.bought[f] for f in LIGHT_FEEDS))
    return tuple(Row(region, year, line, case.eia[line], made[line], case.year_before[line] if case.year_before else None, us.eia[line] if us and region != "US" else None) for line in LINES)


HISTORY_MONTHS = 120


@remembered(64)
def usual_range(repo: Repo, region: str) -> dict[str, tuple[float, float, float]]:
    """EIA's monthly yields of gasoline, diesel and jet in the last ten years: the middle month, and the range that held nine months in ten."""
    out = {}
    for line in MAIN:
        parts = [s for part in LINES[line][1] if len(s := reported(repo, part, region).tail(HISTORY_MONTHS))]
        if parts and len(parts[0]) >= 60:
            total = sum(p.reindex(parts[0].index).fillna(0.0) for p in parts)
            out[line] = tuple(float(total.quantile(q)) for q in (0.5, 0.05, 0.95))
    return out


@dataclass(frozen=True)
class Usual:
    """A yield of one run, next to what EIA has reported for the region. Both by EIA's definition, in percent."""

    line: str
    value: float
    low: float                          # nine months in ten of the last ten years lie between low and high
    middle: float
    high: float

    @property
    def outside(self) -> bool:
        return not self.low <= self.value <= self.high


def against_history(repo: Repo, result: process.Result) -> tuple[Usual, ...]:
    """Gasoline, diesel and jet of a run against the monthly yields of its region. Empty without the stored inputs, and for a plant that runs no crude."""
    region = result.plant.region
    known, usual = years(repo, region), usual_range(repo, region)
    if not known or not usual or not result.balance.feed > 0:           # a plant without crude has no yields
        return ()
    made = on_eia_basis([result], cases(repo, region)[known[-1]].basis)
    return tuple(Usual(line, made[line], low, middle, high) for line, (middle, low, high) in usual.items())


def years(repo: Repo, region: str = "US") -> list[int]:
    return [y for y in cases(repo, region) if y >= FIRST_YEAR]


@remembered(8)
def sites_added(repo: Repo) -> tuple[Row, ...]:
    """Every refinery run on its own with its usual settings, added up by PADD, against EIA's yields of 2025."""
    if SET_YEAR not in cases(repo, "US"):
        return ()
    runs, rows = [process.run(p) for p in process.sites(repo).values()], []
    for region in ("US", *PADDS):
        own, case = [r for r in runs if region in ("US", r.plant.padd)], cases(repo, region).get(SET_YEAR)
        if own and case:
            made = on_eia_basis(own, case.basis)
            rows += [Row(region, SET_YEAR, line, case.eia[line], made[line], None, None) for line in LINES]
    return tuple(rows)


# ---------------------------------------------------------------------------
# Refineries whose owners publish yields
# ---------------------------------------------------------------------------
OWNER_FILE = Path(__file__).with_name("owner_yields.json")

#: Parts of an owner's table.
OWNER_PARTS = {"gasoline": "Gasoline and blending components", "distillate": "Diesel, jet fuel and other distillates", "asphalt": "Asphalt", "fuel_oil": "Fuel oil", "chemicals": "Chemicals", "other": "Other products"}
#: What can be compared: name, products of the model, parts of the owner's table. Naphtha is a blending component of gasoline, and the model keeps chemicals in its gasoline.
OWNER_LINES: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "LIGHT": ("Gasoline and naphtha", ("GASOLINE", "PETCHEM_NAPHTHA"), ("gasoline", "chemicals")),
    "MIDDLE": ("Diesel and jet together", ("DISTILLATE", "JET"), ("distillate",)),
}
#: Feeds of an owner's table, in the owner's own classes.
OWNER_FEEDS = {"heavy": "heavy crude", "medium": "medium crude", "light": "light crude", "other_feeds": "other feeds"}
RAN_AS_USUAL = 0.9              # share of the usual throughput. A year below it had a long stop, which spreads the same cost over fewer barrels


@dataclass(frozen=True)
class OwnerYear:
    """One year of one refinery, as its owner publishes it."""

    year: int
    throughput: float                   # crude and other feeds, kb/d
    yields: Mapping[str, float]         # by part of the table, percent of throughput. Only the parts that the owner lists
    cost: float | None = None           # cash operating cost, $/bbl of throughput
    margin: float | None = None         # products less crude, other feeds and renewable fuel credits, $/bbl of throughput
    feeds: Mapping[str, float] = field(default_factory=dict)        # crude by class and other feeds, percent of throughput. Few owners publish it


@dataclass(frozen=True)
class OwnerReport:
    refinery_id: str
    owner: str
    source_id: str                      # in the process file
    locator: str                        # where in the document
    note: str | None
    years: tuple[OwnerYear, ...]        # newest first

    @property
    def usual_year(self) -> OwnerYear | None:
        """The newest year with a cost in which the refinery ran about as much as in the others."""
        usual = float(np.median([y.throughput for y in self.years]))
        return next((y for y in self.years if y.cost is not None and y.throughput >= RAN_AS_USUAL * usual), None)


@dataclass(frozen=True)
class OwnerRow:
    """The model against an owner's figure for one refinery, in percent of throughput."""

    refinery_id: str
    owner: str
    year: int
    line: str                           # id in OWNER_LINES
    reported: float
    model: float

    @property
    def gap(self) -> float:
        return self.model - self.reported


@lru_cache(maxsize=2)
def _owners(path: Path, changed: int) -> tuple[OwnerReport, ...]:
    return tuple(
        OwnerReport(r["refinery_id"], r["owner"], r["source_id"], r["locator"], r.get("note"),
                    tuple(OwnerYear(int(y), float(v["throughput"]), {p: float(v[p]) for p in OWNER_PARTS if p in v}, v.get("cost"), v.get("margin"), v.get("slate", {})) for y, v in sorted(r["years"].items(), reverse=True)))
        for r in json.loads(path.read_text(encoding="utf-8"))["reports"])


def was_out(repo: Repo, source_id: str) -> bool:
    """Whether a source of the process file had appeared at the date of this view. A source may give only the month, so it counts from the end of it."""
    return repo.as_of is None or pd.Period(process.library().sources[source_id]["published"]).end_time <= pd.Timestamp(repo.as_of).tz_convert(EASTERN).tz_localize(None)


def owner_reports(repo: Repo) -> dict[str, OwnerReport]:
    """What owners publish about one refinery, by refinery. A past view holds only what was out by then."""
    return {r.refinery_id: r for r in _owners(OWNER_FILE, OWNER_FILE.stat().st_mtime_ns) if was_out(repo, r.source_id)}


def crude_note(repo: Repo, refinery_id: str, note: str | None) -> str | None:
    """The note on an estimated crude. A few owners publish how heavy their crude is, and then it is not true that BARREL has no source."""
    report = owner_reports(repo).get(refinery_id)
    if not note or report is None or not report.years[0].feeds:
        return note
    told = listed([f"{x:.0f}% {OWNER_FEEDS[k]}" for k, x in report.years[0].feeds.items()])
    return note.replace(process.NO_CRUDE_SOURCE, f"{report.owner} does not name the crude. It reports {told} for {report.years[0].year}.")


def doubts(repo: Repo, normal: process.Result) -> tuple[str, ...]:
    """The doubts of the process model about one plant, without one that the owner's own figures answer."""
    told = (report := owner_reports(repo).get(normal.plant.id)) and report.years[0].yields.get("fuel_oil", 0.0)
    return tuple(x for x in process.doubts(normal) if not (told and told > 10 and "as residual fuel oil" in x))


@remembered(8)
def against_owners(repo: Repo) -> tuple[OwnerRow, ...]:
    """The model at its usual settings against the latest year of each owner's table."""
    plants, rows = process.sites(repo), []
    for i, report in owner_reports(repo).items():
        if i in plants:
            made, last = process.run(plants[i]), report.years[0]
            share = 100 / process.total_feed(made)
            rows += [OwnerRow(i, report.owner, last.year, line, sum(last.yields.get(p, 0.0) for p in parts), share * sum(made.products[p] for p in products)) for line, (_, products, parts) in OWNER_LINES.items()]
    return tuple(rows)


def owner_miss(repo: Repo) -> dict[str, tuple[float, float]]:
    """Average and largest size of the miss at these refineries, by line, in points of throughput."""
    rows = against_owners(repo)
    return {line: (float(np.mean(own)), max(own)) for line in OWNER_LINES if (own := [abs(r.gap) for r in rows if r.line == line])}


def owner_text(repo: Repo) -> str | None:
    """The same in words, for every place that shows an estimate of one refinery."""
    miss, n = owner_miss(repo), len({r.refinery_id for r in against_owners(repo)})
    if not miss:
        return None
    return (f"For {count(n)} refineries, the owner publishes yields. There the model missed diesel and jet together by {miss['MIDDLE'][0]:.1f} points of throughput on average and by {miss['MIDDLE'][1]:.1f} at worst, "
            f"and gasoline with naphtha by {miss['LIGHT'][0]:.1f} and {miss['LIGHT'][1]:.1f}. Expect an error of this size or more for any single site.")


# ---------------------------------------------------------------------------
# Scores
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Score:
    """Average size of the error over several regions or years, in percentage points."""

    line: str
    model: float
    bias: float                         # average error with its sign
    year_before: float | None
    us_average: float | None


def score(rows: Iterable[Row]) -> dict[str, Score]:
    """Average the errors of these rows, line by line."""
    rows, out = list(rows), {}
    mean = lambda values: float(np.mean(values)) if values else None
    for line in LINES:
        own = [r for r in rows if r.line == line]
        if own:
            out[line] = Score(line, mean([abs(r.gap) for r in own]), mean([r.gap for r in own]), mean([abs(r.year_before - r.eia) for r in own if r.year_before is not None]), mean([abs(r.us_average - r.eia) for r in own if r.us_average is not None]))
    return out


def padd_score(repo: Repo, year: int) -> dict[str, Score]:
    return score(row for region in PADDS for row in check(repo, region, year))


@remembered(64)
def fit(repo: Repo, region: str) -> tuple[str, float, tuple[int, ...]] | None:
    """How well the model fits a region: a word, the largest average error among gasoline, diesel and jet, and the years behind it. 2025 does not count."""
    tested = tuple(y for y in years(repo, region) if y >= SET_YEAR - 3 and y != SET_YEAR)
    scores = score(row for y in tested for row in check(repo, region, y))
    if not scores:
        return None
    worst = max(scores[line].model for line in MAIN)
    return "close" if worst <= GOOD else "fair" if worst <= FAIR else "poor", worst, tested


def recent(repo: Repo, region: str) -> list[Row]:
    """The rows from the year before the settings to the latest."""
    return [r for y in years(repo, region) if y >= SET_YEAR - 1 for r in check(repo, region, y)]


#: Settings that EIA's data already fix in this test, so that nobody could move them to fit better.
_FIXED = ("load.", "most.", "gain.", "hydrogen.", "yield.COKER.", "asphalt_load", "hydrocracker_distillate_feed")


@dataclass(frozen=True)
class Misfit:
    """A lasting miss of one region, and the setting that would bring it closest to zero inside its range. BARREL leaves the setting alone."""

    line: str
    gap: float                              # average miss since the year before the settings, points
    setting: process.Parameter | None       # None: no setting moves it by 0.2 points
    at: float | None                        # the value that would do it
    left: float                             # what would be left of the miss
    side: tuple[str, float, float] | None   # the other main product that would get worse most: line, its miss now and then
    text: str

    @property
    def closes(self) -> bool:
        return abs(self.left) < 0.05


def _moves(repo: Repo, region: str) -> list[tuple[process.Parameter, float, dict[str, float]]]:
    """How far each uncertain setting moves each yield at the two ends of its range, with the inputs of the latest months."""
    plant, case = process.Plant.from_region(repo, region, as_listed=True), cases(repo, region)[years(repo, region)[-1]]
    sized, given = case_run(plant, case)
    bought, out = sum(case.bought[f] for f in LIGHT_FEEDS), []

    def made(own: dict[str, float]) -> dict[str, float]:
        return on_eia_basis([process.run(sized, process.Settings(overrides=given | own))], case.basis, bought)

    start = made({})
    for p in process.parameters(sized).values():
        if p.group not in ("operation", "yields", "blending") or p.id.startswith(_FIXED):
            continue
        for end in sorted({p.low, p.high} - {None, p.value}):
            try:
                then = made({p.id: end})
            except ValueError:              # the ranges of two settings can exclude each other
                continue
            out.append((p, end, {line: then[line] - start[line] for line in LINES}))
    return out


@remembered(32)
def misfits(repo: Repo, region: str) -> tuple[Misfit, ...]:
    """Every yield of a region that has missed EIA's by a point or more on average since the year before the settings, largest first."""
    rows = recent(repo, region)
    gap = {line: float(np.mean(own)) for line in LINES if line not in ("MIDDLE", "GAIN") and (own := [r.gap for r in rows if r.line == line])}
    lasting = sorted((line for line, x in gap.items() if abs(x) >= LASTING), key=lambda line: -abs(gap[line]))
    if not lasting:
        return ()
    moves, out = _moves(repo, region), []
    for line in lasting:
        best, rank = (None, None, gap[line], None), (round(abs(gap[line]) - SMALL, 1), 0.0)
        for p, end, moved in moves:
            if moved[line] * gap[line] >= 0:
                continue                    # the wrong way
            part = min(1.0, -gap[line] / moved[line])                       # between the usual value and the end of the range, yields move almost in a straight line
            left = gap[line] + part * moved[line]
            worse = {k: (gap[k], gap[k] + part * moved[k]) for k in MAIN if k != line and k in gap}
            harm = sum(max(0.0, abs(then) - abs(now)) for now, then in worse.values())
            if (round(abs(left), 1), harm) < rank:
                most = max(worse, key=lambda k: abs(worse[k][1]) - abs(worse[k][0]), default=None)
                side = (most, *worse[most]) if most and abs(worse[most][1]) - abs(worse[most][0]) >= 0.5 else None
                best, rank = (p, p.value + part * (end - p.value), left, side), (round(abs(left), 1), harm)
        helps: dict[str, float] = {}
        for p, _, moved in moves:           # the end of each range that helps most
            helps[p.id] = max(helps.get(p.id, 0.0), -moved[line] if gap[line] > 0 else moved[line])
        together = max(0.0, abs(gap[line]) - sum(helps.values()))
        out.append(Misfit(line, gap[line], *best, _explained(repo, region, line, gap[line], *best, together)))
    return tuple(out)


def _size(gap: float) -> str:
    return f"{abs(gap):.1f} points too {'high' if gap > 0 else 'low'}"


def _explained(repo: Repo, region: str, line: str, gap: float, p: process.Parameter | None, at: float | None, left: float, side: tuple[str, float, float] | None, together: float) -> str:
    """The miss, its likely reason, and whether a setting could close it. ``together`` is what all settings would leave, each at its most helpful end."""
    text = " ".join(x for x in (f"{_size(gap)} on average since {SET_YEAR - 1}.", REASONS.get((line, 1 if gap > 0 else -1)), _fuel_oil_seen(repo, region) if (line, gap < 0) == ("RESID", True) else None) if x)
    if p is None:
        return f"{text} No single setting moves this by {SMALL} points inside its range." + (f" All settings together, each at its most helpful end, would still leave {together:.1f} points." if together >= 0.05 else "")
    value = lambda x: f"{x:.1f}".removesuffix(".0") + ("%" if p.unit.startswith("%") else "")
    name = p.name if p.group != "yields" else f"{process.UNITS[p.process]}, yield of {p.name if p.name[1:2].isupper() else p.name[0].lower() + p.name[1:]}"
    if abs(left) >= 0.05:
        return f"{text} No single setting closes this inside its range. The best one, \"{name}\", would leave {abs(left):.1f} points at {value(at)} in place of {value(p.value)}."
    text += f" A setting could close this inside its range: \"{name}\" at {value(at)} in place of {value(p.value)}."
    return text + (f" But {SHORT[side[0]]} would then be {_size(side[2])}, against {_size(side[1])} now." if side else "")


def _fuel_oil_seen(repo: Repo, region: str) -> str | None:
    """The largest fuel oil output that an owner reports in a region. It shows that a real site does not send its residue to a coker elsewhere."""
    plants, crude = process.sites(repo), cases(repo, region).get(SET_YEAR)
    made = {i: r.years[0].throughput * r.years[0].yields.get("fuel_oil", 0.0) / 100 for i, r in owner_reports(repo).items() if i in plants and region in (plants[i].padd, plants[i].region)}
    most = max(made, key=made.get, default=None)
    if crude is None or most is None or 100 * made[most] / crude.crude < 0.5:
        return None
    year = owner_reports(repo)[most].years[0].year
    return f"{plants[most].name} alone made {made[most]:.0f} thousand b/d of fuel oil in {year}, by its owner's report. That is {100 * made[most] / crude.crude:.1f}% of the region's crude."


@dataclass(frozen=True)
class Verdict:
    """What the test says, in words made from its own numbers."""

    headline: str
    points: tuple[str, ...]             # what holds
    weak: tuple[str, ...]               # what does not


def verdict(repo: Repo) -> Verdict | None:
    """Judge the model by the months after the year on which it was set."""
    after = [y for y in years(repo) if y > SET_YEAR]
    if not after:
        return None
    year = after[-1]
    now, us, name = padd_score(repo, year), {r.line: r for r in check(repo, "US", year)}, lambda line: LINES[line][0].lower()
    months = cases(repo, "US")[year].months
    period = f"the first {count(months)} months of {year}" if months < 12 else str(year)
    main = {line: now[line] for line in MAIN}
    points = [
        f"In {period}, the model missed EIA's yields by " + listed([f"{x.model:.1f} points for {SHORT[line]}" for line, x in main.items()]) + ", averaged over the five PADDs. No setting was tuned on these months.",
        "For the whole US it was " + listed([f"{_off(us[line].gap)} for {SHORT[line]}" for line in MAIN]) + ".",
        "With the US average yields for every PADD, the misses would be " + listed([f"{x.us_average:.1f} for {SHORT[line]}" for line, x in main.items()]) + ".",
    ]
    if single := owner_text(repo):
        points.append(single)
    better = [line for line, x in main.items() if x.year_before is not None and x.year_before < x.model]
    if better:
        points.append(f"Last year's own yields come closer for {listed([SHORT[line] for line in better])}. To guess next month's yields, use those. Use the model to see what a change in units, crude or runs does.")
    rows, told = [r for region in PADDS for r in recent(repo, region)], set()

    def why(line: str, gap: float) -> str:
        """The likely reason for a miss, once for each reason."""
        reason = REASONS.get((line, 1 if gap > 0 else -1))
        if not reason or reason in told:
            return ""
        told.add(reason)
        return f" {reason}"

    weak = [f"{LINES[line][0]}: the model is {abs(mean):.1f} points too {'high' if mean > 0 else 'low'} on average since {SET_YEAR - 1}, with the same sign in every PADD.{why(line, mean)}"
            for line in LINES if line != "GAIN" and (gaps := [np.mean([r.gap for r in rows if r.line == line and r.region == g]) for g in PADDS]) and (min(gaps) > 0 or max(gaps) < 0) and abs(mean := float(np.mean(gaps))) >= 0.5]
    for region in PADDS:
        for line in (*MAIN, "RESID"):
            gap = float(np.mean([r.gap for r in rows if r.region == region and r.line == line]))
            if abs(gap) >= 1.5:
                weak.append(f"{process.REGION_NAMES[region]}, {name(line)}: {abs(gap):.1f} points too {'high' if gap > 0 else 'low'} on average since {SET_YEAR - 1}.{why(line, gap)}")
    poor = [process.REGION_NAMES[g] for g in REGIONS if (f := fit(repo, g)) and f[0] == "poor"]
    if poor:
        weak.append(f"The model fits {count(len(poor))} small districts poorly: {'; '.join(g.removesuffix(' district') for g in poor)}. A few sites set their yields, and they trade unfinished oil with each other.")
    return Verdict(f"Good enough to compare changes, not to state the output of one refinery. In {period}, the average miss was {np.mean([x.model for x in main.values()]):.1f} points of crude for the three main products.", tuple(points), tuple(weak))


def _off(gap: float) -> str:
    """A miss in words: "0.8 points too low"."""
    return "right to a tenth of a point" if abs(gap) < 0.05 else f"{abs(gap):.1f} points too {'high' if gap > 0 else 'low'}"


def count(n: int) -> str:
    """A small number as a word."""
    return ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")[n] if n <= 12 else str(n)
