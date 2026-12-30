"""The refinery directory: who runs each site, what it can process, what stands nearby, and what has been reported about it.

Four kinds of number stay apart:

- **Reported capacity**: from EIA's yearly list.
- **Estimated throughput**: capacity times the weekly utilization of the PADD. A regional average, applied to one site.
- **Estimated output**: the process model at that throughput.
- **Observed output**: EIA publishes it for regions only, never for one site.

The status of a site comes only from a cited source of the last 45 days. Without one it is unknown. BARREL never works it
out from capacity or from regional utilization. EIA's own label, operating or idle, describes one day in the past, so it is
a separate field. A reported closure and a reported sale are dated facts with a source, and they stay visible.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..analytics import events
from ..config import get_settings
from ..core.calendar import EASTERN
from ..scenario import logistics
from ..store.repo import Repo
from . import process
from .cache import remembered
from .process import Plant, Settings

LIST_NAME = "EIA Refinery Capacity Report"
LIST_URL = "https://www.eia.gov/petroleum/refinerycapacity/"
MILES = 1 / 1.609344
KM_PER_DEGREE = 111.32

#: Unit id of EIA's list: plain name. The first eight are the main units that a table shows.
UNITS: dict[str, str] = {
    "CDU": "Crude unit", "VDU": "Vacuum unit", "COKER": "Coker", "FCC": "Catalytic cracker", "HCU": "Hydrocracker", "REFORMER": "Reformer", "ALKY": "Alkylation unit", "ISOM": "Isomerization unit",
    "SDA": "Solvent deasphalting unit", "VISBREAKER": "Visbreaker", "THERMAL_OTHER": "Other thermal cracker", "HDT_NAPHTHA": "Naphtha hydrotreater", "HDT_GASOLINE": "Gasoline desulfurization unit",
    "HDT_KEROSENE": "Kerosene hydrotreater", "HDT_DISTILLATE": "Diesel hydrotreater", "HDT_GASOIL": "Gasoil hydrotreater", "HDT_RESID": "Residue hydrotreater", "HDT_OTHER": "Other hydrotreater",
    "AROMATICS": "Aromatics unit", "ISOM_C4": "Butane isomerization unit", "ASPHALT": "Asphalt plant", "LUBES": "Lubricants plant", "PETCOKE": "Petroleum coke output", "HYDROGEN": "Hydrogen plant", "SULFUR": "Sulfur plant",
}
MAIN_UNITS = ("VDU", "COKER", "FCC", "HCU", "REFORMER", "ALKY", "ISOM")
MEASURES = {"b/sd": "barrels per stream day", "MMcf/d": "million cubic feet per day", "st/d": "short tons per day"}

#: Class: name and rule. The rules are those of the process file.
CLASSES: dict[str, tuple[str, str]] = {
    "topping": ("Topping", "Splits crude only. No reformer, cracker or coker."),
    "hydroskimming": ("Hydroskimming", "Has a reformer, but no cracker or coker."),
    "cracking": ("Cracking", "Has a catalytic cracker or a hydrocracker, but no coker."),
    "coking": ("Coking", "Has a coker."),
    "no_crude_unit": ("No crude unit", "EIA lists other units here, but no crude capacity."),
}
STATUSES = {"normal": "Running normally", "partial": "Partly shut", "shutdown": "Shut", "unknown": "No public status report"}
NOT_CLEAR = "Condition not clear"       # a recent report exists, but it does not say how much the site runs
NO_REPORT = "No public source of the last 45 days states the condition of this site. BARREL does not guess it from capacity or regional utilization."
NO_LINKS = "These stand near the refinery. No free source in BARREL says which of them it uses, so distance is not proof of a connection."
SALES_NOTE = "BARREL's sales start in 2020, and some may be missing. Earlier changes of ownership are not in it."
EIA_CLASSES = {"operating": "Operating", "idle": "Idle"}      # EIA's label on the day of its list. It is not a present status


@dataclass(frozen=True)
class Site:
    """One refinery as EIA lists it. Capacities are thousand barrels a day."""

    id: str
    name: str
    operator: str
    parent: str
    site: str
    state: str
    padd: str
    district: str
    lat: float
    lon: float
    location_basis: str
    capacity: float                     # crude, calendar day
    operating: float
    idle: float
    stream: float                       # crude, stream day
    kind: str                           # id in CLASSES
    complexity: float | None
    not_scored: tuple[str, ...]         # units that the complexity index leaves out
    units: dict[str, float]             # EIA's units by id, stream day. Hydrogen in MMcf/d, sulfur in short tons a day
    capacity_date: pd.Timestamp
    released: pd.Timestamp
    eia_class: str                      # operating | idle, on the day of the list
    closed: str | None                  # month in which it closed, after EIA's list

    @property
    def open(self) -> bool:
        return self.closed is None and self.capacity > 0


@remembered(4)  # 0.2 MB each: the present and a few past dates
def sites(repo: Repo) -> dict[str, Site]:
    """Every refinery in EIA's list, largest first."""
    try:
        listed, units = repo.table("refineries"), repo.table("refinery_units")
    except (KeyError, OSError, FileNotFoundError) as exc:
        raise LookupError("This dataset has no refinery list. Refresh the data first.") from exc
    now = units[(units["year_basis"] == "current") & units["unit"].isin(list(MEASURES)) & (units["value"] > 0)]
    scale = np.where(now["unit"] == "b/sd", 1000.0, 1.0)
    held: dict[str, dict[str, float]] = {}
    for i, u, v in zip(now["refinery_id"], now["unit_id"], now["value"] / scale):
        own = held.setdefault(str(i), {})
        own[str(u)] = own.get(str(u), 0.0) + float(v)
    gone = process.closures(repo)
    out = {}
    for r in listed.sort_values(["cdu_operable_bcd", "refinery_id"], ascending=[False, True]).itertuples():
        own = held.get(r.refinery_id, {})
        capacity = float(r.cdu_operable_bcd or 0) / 1000
        kind = "no_crude_unit" if not capacity > 0 else "coking" if own.get("COKER") else "cracking" if own.get("FCC") or own.get("HCU") else "hydroskimming" if own.get("REFORMER") else "topping"
        out[r.refinery_id] = Site(
            r.refinery_id, r.name, r.operator, r.parent, r.site, r.state, r.padd, r.district, float(r.lat), float(r.lon), r.location_basis, capacity, float(r.cdu_operating_bcd or 0) / 1000, float(r.cdu_idle_bcd or 0) / 1000,
            float(r.cdu_bsd or 0) / 1000, kind, float(r.complexity_index) if pd.notna(r.complexity_index) else None, tuple(UNITS.get(u, u) for u in str(r.complexity_unscored or "").replace(" ", "").split(",") if u),
            {u: own[u] for u in UNITS if own.get(u)}, pd.Timestamp(r.capacity_date), pd.Timestamp(r.released), str(r.operating_classification), gone[r.refinery_id]["date"] if r.refinery_id in gone else None)
    return out


def find(repo: Repo, refinery_id: str) -> Site:
    site = sites(repo).get(refinery_id)
    if site is None:
        raise LookupError("BARREL has no refinery with this id. Choose one from the refinery list.")
    return site


@remembered(64)
def totals(repo: Repo) -> dict[str, dict[str, float]]:
    """Capacity of all open sites, by region and unit. ``crude`` is the calendar-day crude capacity."""
    out: dict[str, dict[str, float]] = {}
    for s in sites(repo).values():
        if s.closed is None:
            for region in ("US", s.padd):
                total = out.setdefault(region, {"crude": 0.0})
                total["crude"] += s.capacity
                for u, v in s.units.items():
                    total[u] = total.get(u, 0.0) + v
    return out


def share(repo: Repo, site: Site, region: str) -> float | None:
    """Crude capacity as a percentage of all open sites in the region. None for a closed site or one without crude capacity."""
    return 100 * site.capacity / totals(repo)[region]["crude"] if site.open else None


def late_edition(repo: Repo) -> bool:
    """Whether a past view has to use a list that EIA published later."""
    first = next(iter(sites(repo).values()), None)
    return first is not None and repo.as_of is not None and first.released > pd.Timestamp(repo.as_of).tz_convert(EASTERN).tz_localize(None)


def edition(repo: Repo) -> str:
    """Which list this is."""
    first = next(iter(sites(repo).values()), None)
    if first is None:
        return "This dataset has no refinery."
    text = f"EIA's list of {_day(first.capacity_date)}, published on {_day(first.released)}."
    return f"{text} That is after the date you chose. BARREL has no earlier list." if late_edition(repo) else text


def edition_note(repo: Repo) -> str:
    """Which list this is, and which sites have closed since."""
    gone = [s.name for s in sites(repo).values() if s.closed]
    return f"{edition(repo)} Closed since then, and left out of all totals: {', '.join(gone)}." if gone else edition(repo)


def _day(d: pd.Timestamp) -> str:
    return f"{d.day} {d:%B %Y}"


# ---------------------------------------------------------------------------
# Status and events
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Status:
    code: str                           # normal | partial | shutdown | unknown
    text: str                           # what the source says
    publisher: str | None = None
    title: str | None = None
    url: str | None = None
    published: str | None = None
    until: str | None = None            # last day on which BARREL still uses the source

    @property
    def label(self) -> str:
        return NOT_CLEAR if self.code == "unknown" and self.url else STATUSES[self.code]


#: Words in the event library that settle a condition. Anything else stays unknown, and the panel shows the text.
_SAYS = (
    (re.compile(r"^closed\b", re.I), "shutdown"),
    (re.compile(r"\b(shut|halted|idled|stopped)\b.*\b(several|some|part|units?|equipment)\b", re.I), "partial"),
    (re.compile(r"\b(normal|full) (operations?|rates?|runs?|output)\b", re.I), "normal"),
)
#: "Not yet back at normal rates" and "expects full rates in January" hold the words of a normal plant, and the plant is not one.
_NOT_NOW = re.compile(r"\b(not|no|never|nor|cannot|without|until|before|below|yet|will|would|could|may|might|plans?|planned|expects?|expected|hopes?|aims?|toward|towards)\b|n't\b", re.I)


def _condition(text: str) -> str:
    """The condition that a report states. A sentence only makes a plant normal if it says so of the present, without a "not" or a "will"."""
    code = next((c for pattern, c in _SAYS if pattern.search(text)), "unknown")
    if code == "normal" and not any(_SAYS[-1][0].search(part) and not _NOT_NOW.search(part) for part in re.split(r"(?<=[.!?;])\s+", text)):
        return "unknown"
    return code


def today(repo: Repo) -> str:
    """The day that this view stands at."""
    return events.last_day(repo.as_of) if repo.as_of is not None else datetime.now(EASTERN).date().isoformat()


def linked(refinery_id: str) -> list[events.Event]:
    """Every event in the library that names this site, newest first."""
    try:
        return [e for e in events.library().events if refinery_id in e.refinery_ids]
    except LookupError:
        return []


def status(repo: Repo, site: Site) -> Status:
    """The condition of a site from its newest unexpired source, or unknown."""
    day, best = today(repo), None
    for e in linked(site.id):
        text, source = events.status(e, day)
        if source is not None and (best is None or source.published > best.published):
            code = _condition(text)
            until = (pd.Timestamp(source.published) + pd.Timedelta(days=events.STATUS_DAYS)).date().isoformat()
            best = Status(code, text, source.publisher, source.title, source.url, source.published, until)
    return best or Status("unknown", NO_REPORT)


@dataclass(frozen=True)
class Closure:
    """A site that stopped for good after EIA's list. BARREL leaves it out of all totals from the month after."""

    month: pd.Timestamp
    text: str
    publisher: str | None
    title: str | None
    url: str | None
    published: str | None


def closure(repo: Repo, site: Site) -> Closure | None:
    change = process.closures(repo).get(site.id)
    if change is None:
        return None
    source, month = process.library().sources[change["source_id"]], pd.Timestamp(change["date"])
    published = source.get("published") or source.get("accessed")
    if repo.as_of is not None and published > today(repo):         # a past view must not quote what came out later
        return Closure(month, f"The site stopped for good in {month:%B %Y}. The report that BARREL cites came out after the date of this view.", None, None, None, None)
    text = re.sub(r"\s*Take its capacity out of [^.]*\.", "", change["text"])            # the file tells its users what to do. A reader wants to know what BARREL did
    return Closure(month, f"{text} BARREL leaves its capacity out of all totals from the month after.", source.get("publisher"), source.get("title"), source.get("url"), published)


@dataclass(frozen=True)
class Sale:
    """One change of ownership."""

    date: str
    precision: str
    seller: str | None
    buyer: str | None
    text: str
    after_list: bool                    # EIA's list still names the old owner
    source: events.Source | None


_DEAL = re.compile(r"^(?P<seller>.+?) \(seller(?: of (?P<part>[\d.]+%))?[^)]*\), (?P<buyer>.+?) \(buyer(?:, now (?P<now>[^)]+))?\)$")


def sales(repo: Repo, site: Site) -> list[Sale]:
    """Changes of ownership that were complete and public on the day of this view, newest first."""
    day, out = today(repo), []
    for e in linked(site.id):
        if e.category != "sale" or e.start > day or (repo.as_of is not None and not (e.first_public and e.first_public <= day)):
            continue
        told = next((f for f in e.facts if f.date == e.start and (repo.as_of is None or (f.public and f.public <= day))), None)
        deal = _DEAL.match(e.operator or "")
        seller, buyer, part = (deal["seller"], deal["buyer"], deal["part"]) if deal else (None, None, None)
        text = f"{seller} sold {'its share of ' + part if part else 'the refinery'} to {buyer}." if deal else "The refinery changed hands."
        if deal and deal["now"]:
            text += f" {buyer} is now {deal['now']}."
        out.append(Sale(e.start, e.start_precision, seller, buyer, text, e.start > site.capacity_date.date().isoformat(), told.source if told else None))
    return out


@dataclass(frozen=True)
class Story:
    """One event at a site."""

    id: str
    title: str
    category: str
    category_name: str
    start: str | None
    start_precision: str
    end: str | None
    timing: str                         # ahead | open | past
    summary: str | None
    capacity: float | None              # kb/d
    capacity_note: str | None
    facts: tuple[dict, ...]
    caveats: tuple[str, ...]


def stories(repo: Repo, site: Site) -> list[Story]:
    """The events of a site. A past view shows only what was public by then, without names and endings."""
    day = today(repo) if repo.as_of is not None else None
    now, out = today(repo), []
    for e in linked(site.id):
        latest = pd.Timestamp(now)
        r = events.record(events.library(), e, latest, now, day)
        if r is None:
            continue
        start = r["start"]
        timing = "ahead" if start is None or start > now else "past" if r["end"] and r["end"] < now or e.category in ("sale", "restart") else "open"
        if timing == "open" and pd.Timestamp(start) < pd.Timestamp(now) - pd.DateOffset(years=1) and e.category != "closure":
            timing = "past"             # an old event whose end no source gives
        out.append(Story(r["id"], r["title"], e.category, e.label, start, e.start_precision, r["end"], timing, r["summary"], r["capacity_kbd"], r["capacity_note"], tuple(r["facts"]), tuple(r["caveats"])))
    return out


def when(start: str | None, precision: str = "day", end: str | None = None, timing: str = "past") -> str:
    """Dates in words, as finely as the source gives the start: "Since 28 February 2026", "April 2026"."""
    if start is None:
        return "No date yet"
    d = pd.Timestamp(start)
    text = {"week": f"the week of {_day(d)}", "month": f"{d:%B %Y}", "quarter": f"the {('first', 'second', 'third', 'fourth')[d.quarter - 1]} quarter of {d.year}", "year": str(d.year), "by": f"{_day(d)} or earlier"}.get(precision, _day(d))
    if timing != "past":
        return f"Expected: {text}" if timing == "ahead" else f"Since {text}"
    return text[0].upper() + text[1:] + (f" to {_day(pd.Timestamp(end))}" if end is not None and end != start else "")


def owner_note(repo: Repo, site: Site) -> str:
    """Which day the owner's name describes, and whether the site changed hands since."""
    text = f"Owner and operator are those of EIA's list of {_day(site.capacity_date)}."
    after = [x for x in sales(repo, site) if x.after_list]
    return f"{text} Since then, the refinery changed hands. {after[0].text}" if after else text


# ---------------------------------------------------------------------------
# Estimates
# ---------------------------------------------------------------------------
TROUBLE = {"outage": "an outage", "planned_maintenance": "planned maintenance"}         # events that hold a site back until they end
RECENT_DAYS = 183               # an older event without a reported end says little about today


def _unfinished(repo: Repo, site: Site) -> str | None:
    """The newest outage or maintenance at a site that has no reported end, in words."""
    since = pd.Timestamp(today(repo)) - pd.Timedelta(days=RECENT_DAYS)
    found = next((x for x in stories(repo, site) if x.timing == "open" and x.category in TROUBLE and pd.Timestamp(x.start) >= since), None)
    return f"BARREL's events show {TROUBLE[found.category]} here s{when(found.start, found.start_precision, None, 'open')[1:]}, with no reported end." if found else None


@dataclass(frozen=True)
class Throughput:
    """Capacity times the utilization of the PADD."""

    kbd: float
    utilization: float                  # percent
    week: pd.Timestamp
    key: str                            # series of the utilization
    note: str


def throughput(repo: Repo, site: Site) -> tuple[Throughput | None, str | None]:
    """An estimate of the crude that a site runs, or the reason why there is none."""
    if site.closed:
        return None, f"The site closed in {process.month(site.closed)}."
    if not site.capacity > 0:
        return None, "EIA lists no crude capacity here."
    if site.idle >= site.capacity:
        return None, f"EIA listed all crude capacity here as idle on {_day(site.capacity_date)}."
    week, pct, key = process.utilization(repo, site.padd)
    note = f"Regional average applied to this site: {site.capacity:,.1f} thousand b/d times the {pct:.1f}% that refineries {process.in_place(site.padd)} ran in the week to {_day(week)}. BARREL has no weekly rate for the site itself."
    if status(repo, site).code in ("partial", "shutdown"):
        note += " A recent report says that part of the site is shut, so the real rate is probably lower."
    elif trouble := _unfinished(repo, site):
        note += f" {trouble} So the real rate may be lower."
    return Throughput(site.capacity * pct / 100, pct, week, key, note), None


@remembered(2)  # 3 MB each: the present and one past date
def estimates(repo: Repo) -> dict[str, process.Result]:
    """The process model for every site that runs, at the latest weekly utilization of its PADD."""
    listed = sites(repo)
    return {i: process.run(p, Settings(process.usual_utilization(repo, p))) for i, p in process.sites(repo).items() if listed[i].open and listed[i].idle < listed[i].capacity}


def yields(run: process.Result) -> dict[str, float]:
    """Products in percent of crude."""
    return {p: 100 * x / run.balance.feed for p, x in run.products.items()}


def main_product(run: process.Result) -> str:
    """The product that a run makes most of."""
    return max(run.products, key=lambda p: run.products[p])


#: Product of the process model: its series in EIA's regional demand. Only these have a share of the region, because the
#: model's split of naphtha, fuel oil and gasoil at one site is too weak to compare with others.
DEMAND = {"GASOLINE": "GASOLINE_FIN", "DISTILLATE": "DISTILLATE", "JET": "JET"}


@dataclass(frozen=True)
class Output:
    """What the process model makes of the estimated throughput."""

    product: str
    kbd: float
    percent_of_crude: float
    share_of_output: float | None       # percent of the model's output for the whole PADD at the same utilization
    share_of_demand: float | None       # percent of what the PADD used, average of the last 12 months


def outputs(repo: Repo, site: Site) -> tuple[list[Output], process.Result | None, str | None]:
    """Estimated output at the estimated throughput, the run behind it, and the 12 months of the demand figures. Empty for a site that does not run."""
    made = estimates(repo).get(site.id)
    if made is None:
        return [], None, None
    region, demand, months = process.run(Plant.from_region(repo, site.padd), Settings(made.settings.utilization)), {}, None
    for product, series in DEMAND.items():
        used = repo.get(f"M.product_supplied.{series}.{site.padd}").tail(12)
        if len(used) == 12 and used.mean() > 0:
            demand[product], months = float(used.mean()), f"{used.index[0]:%B %Y} to {used.index[-1]:%B %Y}"
    share = yields(made)
    return [Output(p, x, share[p], 100 * x / region.products[p] if p in DEMAND and region.products[p] > 1e-9 else None, 100 * x / demand[p] if p in demand else None) for p, x in made.products.items()], made, months


# ---------------------------------------------------------------------------
# What stands nearby
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Layer:
    """One map file: how far to look, and how many to show."""

    id: str                             # name of the file
    name: str
    miles: float
    most: int
    line: bool = False
    folder: str = "infra"

    @property
    def path(self) -> str:
        return f"{self.folder}/{self.id}.geojson"


LAYERS = (
    Layer("product_pipelines", "Product pipelines", 10, 8, line=True), Layer("crude_pipelines", "Crude pipelines", 10, 8, line=True), Layer("hgl_pipelines", "Pipelines for propane and butanes", 10, 5, line=True),
    Layer("product_terminals", "Product terminals", 10, 8), Layer("crude_terminals", "Crude terminals", 25, 5), Layer("crude_rail_terminals", "Crude rail terminals", 25, 4),
    Layer("principal_ports", "Ports that handle petroleum", 50, 4, folder="water"), Layer("petroleum_docks", "Docks that handle petroleum", 5, 6, folder="water"),
)


LITTLE_OIL = 0.5            # million short tons of petroleum a year


@dataclass(frozen=True)
class _Shapes:
    points: np.ndarray                  # rows of x1, y1, x2, y2 in degrees. A point has the same start and end
    owner: np.ndarray                   # which feature each row belongs to
    about: tuple[dict, ...]
    source: dict


@dataclass(frozen=True)
class Neighbour:
    name: str
    operator: str | None
    miles: float
    detail: str | None


@dataclass(frozen=True)
class Nearby:
    layer: Layer
    count: int                          # all within the distance, also those not listed
    rows: tuple[Neighbour, ...]
    source: str | None
    url: str | None
    vintage: str | None
    note: str | None


@lru_cache(maxsize=16)
def _shapes(path: Path, changed: int, manifest_changed: int) -> _Shapes:
    rows, owner, about = [], [], []
    for f in json.loads(path.read_text(encoding="utf-8"))["features"]:
        kind, at = f["geometry"]["type"], f["geometry"]["coordinates"]
        for line in [[at]] if kind == "Point" else [at] if kind == "LineString" else at:
            pairs = zip(line, line[1:]) if len(line) > 1 else [(line[0], line[0])]
            for a, b in pairs:
                rows.append((a[0], a[1], b[0], b[1]))
                owner.append(len(about))
        about.append(f["properties"])
    manifest = json.loads((path.parent.parent / "manifest.json").read_text(encoding="utf-8"))
    source = next((x for x in manifest["layers"] if x["path"] == f"{path.parent.name}/{path.name}"), {})
    return _Shapes(np.array(rows, dtype=float).reshape(-1, 4), np.array(owner, dtype=int), tuple(about), source)


def _miles(shapes: _Shapes, lat: float, lon: float) -> np.ndarray:
    """Distance from a place to each feature. A flat map around the place is right to within 1% at these distances."""
    squeeze = np.cos(np.radians(lat))
    x1, y1, x2, y2 = (shapes.points - np.array([lon, lat, lon, lat])).T * KM_PER_DEGREE
    x1, x2 = x1 * squeeze, x2 * squeeze
    dx, dy = x2 - x1, y2 - y1
    length = dx * dx + dy * dy
    along = np.clip(np.divide(-(x1 * dx + y1 * dy), length, out=np.zeros_like(length), where=length > 0), 0, 1)
    away = np.hypot(x1 + along * dx, y1 + along * dy)
    nearest = np.full(len(shapes.about), np.inf)
    np.minimum.at(nearest, shapes.owner, away)
    return nearest * MILES


def nearby(site: Site, geo_dir: Path | None = None) -> list[Nearby]:
    """Pipelines, terminals and ports around a site, nearest first."""
    folder, out = geo_dir or get_settings().geo_dir, []
    for layer in LAYERS:
        path, manifest = folder / layer.path, folder / "manifest.json"
        if not path.exists() or not manifest.exists():
            continue
        shapes = _shapes(path, path.stat().st_mtime_ns, manifest.stat().st_mtime_ns)
        away = _miles(shapes, site.lat, site.lon)
        seen, rows = set(), []
        for i in np.argsort(away, kind="stable"):
            if away[i] > layer.miles:
                break
            p = shapes.about[i]
            if layer.id == "principal_ports" and not (p.get("petroleum_docks") or (p.get("petroleum_channel_mst") or 0) >= LITTLE_OIL):
                continue                # the list holds every large port, also those with little or no oil
            key = p.get("system") or int(i)         # one pipeline system has many pieces
            if key not in seen:
                seen.add(key)
                rows.append(Neighbour(p["name"], p.get("operator"), float(away[i]), _detail(p, layer)))
        out.append(Nearby(layer, len(rows), tuple(rows[:layer.most]), shapes.source.get("source"), shapes.source.get("source_url"), shapes.source.get("vintage"), shapes.source.get("notes")))
    return out


def _detail(p: dict, layer: Layer) -> str | None:
    if layer.line:
        return f"{p['system_miles']:,.0f} miles in all" if p.get("system_miles") else None
    if layer.id == "principal_ports":
        docks, tons = p.get("petroleum_docks"), p.get("petroleum_channel_mst")
        return ". ".join(x for x in (f"{docks} dock{'' if docks == 1 else 's'} for petroleum" if docks else None, f"{tons:,.0f} million short tons of petroleum a year on its busiest channel" if tons and tons >= LITTLE_OIL else None) if x) or None
    if layer.id == "petroleum_docks":
        return ". ".join(x for x in (p.get("trade"), f"Water {p['depth_ft']:.0f} feet deep" if p.get("depth_ft") else None) if x) or None
    parts = [", ".join(x for x in (p.get("town"), p.get("state")) if x)]
    if p.get("capacity_bbl"):
        parts.append(f"{p['capacity_bbl'] / 1e6:.1f} million barrels of storage")
    if p.get("products"):
        parts.append(str(p["products"]))
    if p.get("modes") or p.get("handling"):
        parts.append(f"by {p['modes']}" if p.get("modes") else str(p["handling"]))
    return ". ".join(x[0].upper() + x[1:] for x in parts if x) or None


# ---------------------------------------------------------------------------
# Documented transport
# ---------------------------------------------------------------------------
ROUTE_MILES = 40
FUELS = frozenset({"GASOLINE", "DISTILLATE", "ULSD", "JET"})
ROUTES_NOTE = "Routes from public tariffs and freight figures that start or end near the site. They show what is possible in the area. They do not prove that this site uses them."
NO_ROUTES = f"BARREL's transport file has no route that starts or ends within {ROUTE_MILES} miles of this site."


@dataclass(frozen=True)
class Option:
    """A documented way to bring crude to the area of a site, or to take products away."""

    route: logistics.Route
    brings: bool                        # True: crude comes in. False: products go out
    near: str                           # the end that lies near the site
    miles: float                        # from the site to that end


def options(repo: Repo, site: Site) -> tuple[Option, ...]:
    """Routes of the transport file whose near end lies within 40 miles: crude in first, then products out, cheapest first."""
    book, squeeze = logistics.book(), np.cos(np.radians(site.lat))
    away = {i: float(np.hypot((p["lon"] - site.lon) * squeeze, p["lat"] - site.lat) * KM_PER_DEGREE * MILES) for i, p in book.places.items() if p.get("lat") is not None and p.get("lon") is not None}
    waiver, out = book.waiver_in((pd.Timestamp(today(repo)) + pd.offsets.MonthEnd(0)).date()), []
    for r in book.routes.values():
        start, end = away.get(r.origin, np.inf), away.get(r.destination, np.inf)
        if r.flag == "waiver" and not waiver:
            continue                    # foreign ships could not take this trip then
        if "CRUDE" in r.products and end <= ROUTE_MILES < start:
            out.append(Option(r, True, r.destination, end))
        elif FUELS & set(r.products) and start <= ROUTE_MILES < end:
            out.append(Option(r, False, r.origin, start))
    return tuple(sorted(out, key=lambda x: (not x.brings, x.route.cost.span.mid, x.route.id)))
