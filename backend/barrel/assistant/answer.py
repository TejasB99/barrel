"""What an answer is made of, and the writer that builds one.

A tool never types a number into a sentence. It asks the ``Writer`` for a figure and puts the
figure in the sentence. So every number on screen can be opened, in one of three ways:

* ``ref`` opens the lineage panel (``/api/lineage``);
* ``source`` names the endpoint that owns the figure and the field that holds it;
* ``working`` says which other figures it was worked out from, and how.

A test opens every one of them and compares the values.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal, Sequence

import pandas as pd
from pydantic import Field, model_validator

from ..analytics.lineage import series_ref
from ..api.schemas import Line, Model, Number, OtherClasses
from ..core.taxonomy import PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo
from . import links

MINUS = "\u2212"
NOT_REPORTED = "not reported"


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class AssistantSource(Model):
    """The endpoint that shows a figure, and where in its response the figure is."""

    method: Literal["GET", "POST"] = "GET"
    path: str                               # /api/seasonal?key=W.stocks_end.DISTILLATE.P1
    body: dict[str, Any] | None = None      # for a POST
    field: str | None = None                # stats.deviation_pct, or regions[region=P1].receipts_share
    data_class: DataClass | None = None     # what the endpoint says about that field


Rule = Literal["percent_of", "percent_change", "ratio", "difference", "sum", "average", "volume", "count", "product", "given"]


class AssistantWorking(Model):
    """A figure worked out from others."""

    rule: Rule
    text: str                               # "Exports divided by production"
    of: list[str]                           # in order: ids of figures in this answer, or references that /api/lineage opens. Empty when ``source`` opens the list itself
    values: list[Number] = []               # the numbers behind ``of``, in the same order, when the answer does not show them one by one


class AssistantFigure(Model):
    id: str
    label: str
    text: str                               # "27.5 MMbbl"
    value: Number
    unit: str
    digits: int | None = None               # decimals, where the usual rule is too rough
    data_class: DataClass
    period: str | None = None
    freq: str | None = None                 # W, M or D: how to show the period
    ref: str | None = None
    source: AssistantSource | None = None
    working: AssistantWorking | None = None


class AssistantPart(Model):
    """A piece of a sentence. ``figure`` is set when the piece is a number that opens."""

    text: str
    figure: str | None = None


class AssistantPassage(Model):
    parts: list[AssistantPart]
    source: AssistantSource | None = None   # set when the sentence is quoted from another part of BARREL

    @property
    def plain(self) -> str:
        return "".join(p.text for p in self.parts)


class AssistantColumn(Model):
    id: str
    label: str
    unit: str | None = None
    kind: Literal["text", "number", "change", "date"] = "number"        # a change always shows its sign


class AssistantCell(Model):
    text: str | None = None                 # shown as it stands. With a value beside it, this is that value in words, with its own unit
    value: Number = None
    data_class: DataClass | None = None
    ref: str | None = None
    field: str | None = None                # where the source of the row or the table holds this value
    figure: str | None = None               # id of the same number in ``figures``, which says how it was worked out


class AssistantRow(Model):
    id: str
    cells: list[AssistantCell]
    source: AssistantSource | None = None
    to: str | None = None                   # the screen that shows this row


class AssistantTable(Model):
    title: str
    columns: list[AssistantColumn]
    rows: list[AssistantRow]
    source: AssistantSource | None = None
    note: str | None = None


class _Chart(Model):
    title: str
    unit: str
    source: AssistantSource | None = None
    note: str | None = None
    data_class: DataClass = DataClass.DERIVED       # of every value that has none of its own. The endpoint behind the chart decides

    @model_validator(mode="after")
    def _as_its_source_says(self) -> "_Chart":
        if "data_class" not in self.model_fields_set and self.source and self.source.data_class:
            self.data_class = self.source.data_class
        return self


class AssistantBand(Model):
    id: str
    name: str
    dates: list[str]
    low: list[Number]
    high: list[Number]
    data_class: DataClass = DataClass.DERIVED


class AssistantLineChart(_Chart):
    kind: Literal["line"] = "line"
    lines: list[Line]
    bands: list[AssistantBand] = []


class AssistantBars(Model):
    id: str
    name: str
    values: list[Number]


class AssistantBarChart(_Chart):
    kind: Literal["bars"] = "bars"
    categories: list[str]
    freq: str | None = None                 # set when the categories are dates
    series: list[AssistantBars]
    horizontal: bool = False
    diverging: bool = False
    stacked: bool = False


class AssistantSeasonalChart(_Chart):
    kind: Literal["seasonal"] = "seasonal"
    freq: str
    year: int
    slots: list[int]
    dates: list[str]
    current: list[Number]
    previous: list[Number]
    avg: list[Number]
    min: list[Number]
    max: list[Number]
    min10: list[Number]
    max10: list[Number]
    history_years: list[int]


class AssistantStep(Model):
    id: str
    label: str
    value: Number
    type: Literal["total", "step", "residual"]


class AssistantWaterfallChart(_Chart):
    kind: Literal["waterfall"] = "waterfall"
    steps: list[AssistantStep]


class AssistantFan(Model):
    dates: list[str]
    median: list[Number]
    low80: list[Number]
    high80: list[Number]
    low95: list[Number]
    high95: list[Number]
    data_class: DataClass = DataClass.FORECAST


class AssistantFanChart(_Chart):
    kind: Literal["fan"] = "fan"
    dates: list[str]                        # observed, up to the last report
    values: list[Number]
    other_classes: OtherClasses = {"values": DataClass.REPORTED}
    forecast: AssistantFan
    season: AssistantBand | None = None


AssistantChart = Annotated[AssistantLineChart | AssistantBarChart | AssistantSeasonalChart | AssistantWaterfallChart | AssistantFanChart, Field(discriminator="kind")]


class AssistantLink(Model):
    """A screen that shows more."""

    label: str
    to: str


class AssistantReference(Model):
    """One source behind the answer. ``ref`` opens the lineage panel, ``source`` is an endpoint."""

    label: str
    ref: str | None = None
    source: AssistantSource | None = None
    url: str | None = None                  # public page, when the source is outside BARREL


class Findings(Model):
    """What a tool returns. The engine adds the question's side: inputs, choices and spelling."""

    headline: AssistantPassage
    evidence: list[AssistantPassage]
    figures: list[AssistantFigure]
    table: AssistantTable | None = None
    charts: list[AssistantChart] = []
    links: list[AssistantLink] = []
    references: list[AssistantReference] = []
    assumptions: list[str] = []
    limits: list[str] = []
    suggestions: list[str] = []


class CannotAnswer(LookupError):
    """The data does not hold the answer. ``closest`` are questions that do have one."""

    def __init__(self, reason: str, closest: Sequence[str] = ()):
        super().__init__(reason)
        self.reason, self.closest = reason, list(closest)


# ---------------------------------------------------------------------------
# Numbers and dates in words
# ---------------------------------------------------------------------------
def decimals(value: float, unit: str) -> int:
    """The same rules as ``frontend/src/ui/format.ts``. In a sentence, a percentage from 10 up has no decimals."""
    size = abs(value)
    if unit == "kb/d":
        return 0 if size >= 100 else 1
    if unit == "MMbbl":
        return 1 if size >= 10 else 2
    if unit in {"%", "points"}:
        return 0 if size >= 10 else 1
    if unit in {"days", "times", "degrees"}:
        return 0 if float(value).is_integer() else 1
    if unit in {"gallons", "barrels"}:
        return 0 if size >= 1000 or float(value).is_integer() else 1
    if unit in {"percentile", "score", "weeks", "years", "markets", "refineries", "bbl/d", "months", "areas"} or (unit == "" and float(value).is_integer()):
        return 0
    return {"$/gal": 4, "$/bbl": 2, "c/gal": 2}.get(unit, 0 if size >= 100 else 1 if size >= 10 else 2)


def number(value: float | None, unit: str, sign: bool = False, digits: int | None = None) -> str:
    """The number alone, with a true minus sign. The unit "share" is a part of one, such as 0.82."""
    if value is None or pd.isna(value):
        return NOT_REPORTED
    if unit == "share":
        value, unit = 100 * value, "%"
    digits = decimals(value, unit) if digits is None else digits
    rounded = Decimal(float(value)).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP)
    text = f"{abs(rounded):,.{digits}f}"
    return text if rounded == 0 else (MINUS if rounded < 0 else "+" if sign else "") + text


def with_unit(value: float | None, unit: str, sign: bool = False, digits: int | None = None) -> str:
    text = number(value, unit, sign, digits)
    if text == NOT_REPORTED or not unit:
        return text
    if unit in {"%", "share"}:
        return f"{text}%"
    if unit in {"$/bbl", "$/gal"}:
        mark = text[0] if text[0] in f"{MINUS}+" else ""
        return f"{mark}${text.lstrip(MINUS + '+')}/{unit[2:]}"
    if unit == "percentile":
        return ordinal(value)
    if unit == "score":
        return f"{text} out of 100"
    if unit == "times":
        return f"{text} times"
    one = text.lstrip(MINUS + "+") in {"1", "1.0"} and unit in {"points", "weeks", "days", "years", "markets", "refineries", "months", "areas"}
    return f"{text} {'¢/gal' if unit == 'c/gal' else {'refineries': 'refinery'}.get(unit, unit[:-1]) if one else unit}"


def as_typed(value: float | None, unit: str) -> str:
    """A size as a person would type it: "50 kb/d", not "50.0 kb/d"."""
    return re.sub(r"\.0+(?!\d)", "", with_unit(None if value is None else abs(value), unit))


def ordinal(n: float) -> str:
    r = int(Decimal(float(n)).quantize(Decimal(1), ROUND_HALF_UP))
    tail = "th" if 11 <= r % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(r % 10, "th")
    return f"{r}{tail}"


def day(d) -> str:
    d = pd.Timestamp(d)
    return f"{d.day} {d:%B %Y}"


def when(period, freq: str) -> str:
    """A period inside a sentence: "September 2026", "the week ending 18 December 2026", "22 December 2026"."""
    d = pd.Timestamp(period)
    return f"{d:%B %Y}" if freq == "M" else f"the week ending {day(d)}" if freq == "W" else day(d)


def listed(items: Sequence[str], word: str = "and") -> str:
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {word} {items[-1]}" if items else ""


def upper(text: str) -> str:
    return text[:1].upper() + text[1:]


#: Names that read well inside a sentence.
PRODUCT_TEXT = {"GASOLINE": "gasoline", "DISTILLATE": "distillate", "ULSD": "ULSD", "JET": "jet fuel", "CRUDE": "crude", "RESID": "residual fuel oil", "GASOLINE_FIN": "finished gasoline",
                "GASOLINE_BC": "gasoline blending components", "RBOB": "RBOB", "CBOB": "CBOB", "GASOLINE_RFG": "reformulated gasoline", "GASOLINE_CONV": "conventional gasoline",
                "DIST_LS": "low-sulfur distillate", "DIST_HS": "high-sulfur distillate", "ETHANOL": "ethanol", "RENEWABLE_DIESEL": "renewable diesel", "BIODIESEL": "biodiesel",
                "OTHER_BIOFUELS": "other biofuels", "TOTAL": "total petroleum"}
REGION_TEXT = {"US": "US", "P4": "Rocky Mountain", "CUSHING": "Cushing"}
PLACE_TEXT = {"US": "the United States", "P1A": "New England", "P4": "the Rocky Mountains", "CUSHING": "Cushing"}


def product_text(product: str) -> str:
    return PRODUCT_TEXT.get(product, PRODUCTS[product].name.lower() if product in PRODUCTS else product)


def region_text(region: str) -> str:
    """Before a noun: "East Coast distillate stocks"."""
    return REGION_TEXT.get(region) or REGIONS[region].short


def place_text(region: str) -> str:
    """On its own: "the East Coast"."""
    return PLACE_TEXT.get(region) or f"the {REGIONS[region].short}"


def in_place(region: str) -> str:
    """Where something is: "on the East Coast", "in the Midwest", "at Cushing"."""
    return f"{'at' if region == 'CUSHING' else 'on' if region in {'P1', 'P3', 'P5'} else 'in'} {place_text(region)}"


def market_text(product: str, region: str) -> str:
    return f"{region_text(region)} {product_text(product)}"


# ---------------------------------------------------------------------------
# The writer
# ---------------------------------------------------------------------------
_OPEN, _CLOSE = "\ue000", "\ue001"          # private characters; ``reader.clean`` removes them from every question
_MARK = re.compile(f"{_OPEN}(\\w+)\\|(\\w+){_CLOSE}")


class Shown:
    """A figure on its way into a sentence. Put it in an f-string."""

    def __init__(self, figure: AssistantFigure):
        self.figure = figure

    @property
    def value(self) -> float | None:
        return self.figure.value

    def _as(self, view: str) -> str:
        return f"{_OPEN}{self.figure.id}|{view}{_CLOSE}"

    def __str__(self) -> str:
        return self._as("plain")

    @property
    def size(self) -> str:
        """Without its sign, for "fell 1.2 MMbbl"."""
        return self._as("size")

    @property
    def typed(self) -> str:
        """For a size that came from the question."""
        return self._as("typed")

    @property
    def signed(self) -> str:
        return self._as("signed")

    @property
    def bare(self) -> str:
        """Without its unit."""
        return self._as("bare")


def work_out(rule: Rule, values: Sequence[float | None]) -> float | None:
    """The arithmetic behind ``AssistantWorking``. None if any part is missing: missing is never zero."""
    if rule == "count":
        return float(len(values))
    if rule == "given":                                 # a number from the question, or a fixed one such as 42 gallons in a barrel
        return None if not values or values[0] is None else float(values[0])
    if not values or any(v is None for v in values):
        return None
    v = [float(x) for x in values]
    if rule in {"percent_of", "percent_change", "ratio"} and v[1] == 0:
        return None
    return {"percent_of": lambda: 100 * v[0] / v[1], "percent_change": lambda: 100 * (v[0] / v[1] - 1), "ratio": lambda: v[0] / v[1], "difference": lambda: v[0] - v[1],
            "sum": lambda: sum(v), "average": lambda: sum(v) / len(v), "volume": lambda: v[0] * v[1] / 1000, "product": lambda: v[0] * v[1]}[rule]()


class Writer:
    """Collects figures, sentences and references while a tool works."""

    def __init__(self, repo: Repo):
        self.repo = repo
        self.figures: dict[str, AssistantFigure] = {}
        self._same: dict[tuple, Shown] = {}
        self.headline: AssistantPassage | None = None
        self.evidence: list[AssistantPassage] = []
        self.table: AssistantTable | None = None
        self.charts: list = []
        self.links: list[AssistantLink] = []
        self.assumptions: list[str] = []
        self.limits: list[str] = []
        self.suggestions: list[str] = []
        self._references: dict[str, AssistantReference] = {}

    # -- figures -----------------------------------------------------------
    def figure(self, label: str, value: float | None, unit: str, cls: DataClass | str, *, period: Any = None, freq: str | None = None, ref: str | None = None,
               source: AssistantSource | None = None, working: AssistantWorking | None = None, digits: int | None = None) -> Shown:
        if not (ref or source or working):
            raise ValueError(f"{label} has no reference.")
        same = (ref, source and (source.path, source.field, str(source.body)), working and (working.rule, tuple(working.of), "" if working.of else label), unit)
        if same in self._same:
            return self._same[same]
        value = None if value is None or pd.isna(value) else float(value)
        fig = AssistantFigure(id=f"f{len(self.figures) + 1}", label=label, text=with_unit(value, unit, digits=digits), value=value, unit=unit, digits=digits, data_class=DataClass.UNAVAILABLE if value is None else DataClass(cls),
                              period=None if period is None else f"{pd.Timestamp(period):%Y-%m-%d}", freq=freq, ref=ref, source=source, working=working)
        self.figures[fig.id] = fig
        self._refer(fig)
        self._same[same] = Shown(fig)
        return self._same[same]

    def observation(self, key: str, period: Any, label: str = "") -> Shown:
        """One published value."""
        info = self.repo.info(key)
        s = self.repo.get(key, start=period, end=period)
        return self.figure(label or info.source_name, None if s.empty else s.iloc[0], info.unit, DataClass.REPORTED, period=period, freq=key[0], ref=series_ref(key, period))

    def work(self, label: str, rule: Rule, of: Sequence[Shown], unit: str, text: str, *, period: Any = None, freq: str | None = None, cls: DataClass = DataClass.DERIVED) -> Shown:
        """A figure worked out from other figures."""
        return self.figure(label, work_out(rule, [x.value for x in of]), unit, cls, period=period or of[0].figure.period, freq=freq or of[0].figure.freq,
                           working=AssistantWorking(rule=rule, text=text, of=[x.figure.id for x in of]))

    def average(self, label: str, refs: Sequence[str], values: Sequence[float | None], unit: str, text: str, *, period: Any, freq: str) -> Shown:
        """The mean of several published or balance figures that the answer does not show one by one."""
        numbers = [None if v is None or pd.isna(v) else float(v) for v in values]
        return self.figure(label, work_out("average", numbers), unit, DataClass.DERIVED, period=period, freq=freq, working=AssistantWorking(rule="average", text=text, of=list(refs), values=numbers))

    def given(self, label: str, value: float, unit: str, text: str, cls: DataClass = DataClass.SCENARIO, digits: int | None = None) -> Shown:
        """A number from the question, or a fixed one. ``text`` says which."""
        return self.figure(label, value, unit, cls, digits=digits, working=AssistantWorking(rule="given", text=text, of=[], values=[float(value)]))

    def count(self, label: str, of: Sequence[Shown], unit: str, text: str) -> Shown:
        return self.work(label, "count", of, unit, text) if of else self.figure(label, 0, unit, DataClass.DERIVED, working=AssistantWorking(rule="count", text=text, of=[]))

    # -- sentences ---------------------------------------------------------
    def passage(self, text: str, source: AssistantSource | None = None) -> AssistantPassage:
        parts, end = [], 0
        for m in _MARK.finditer(text):
            if m.start() > end:
                parts.append(AssistantPart(text=text[end:m.start()]))
            f = self.figures[m[1]]
            view = {"plain": lambda: with_unit(f.value, f.unit, digits=f.digits), "size": lambda: with_unit(None if f.value is None else abs(f.value), f.unit, digits=f.digits),
                    "typed": lambda: as_typed(f.value, f.unit), "signed": lambda: with_unit(f.value, f.unit, sign=True, digits=f.digits), "bare": lambda: number(f.value, f.unit, digits=f.digits)}[m[2]]
            parts.append(AssistantPart(text=view(), figure=f.id))
            end = m.end()
        if end < len(text):
            parts.append(AssistantPart(text=text[end:]))
        return AssistantPassage(parts=parts, source=source)

    def lead(self, text: str, source: AssistantSource | None = None) -> None:
        """The direct answer, in one sentence."""
        self.headline = self.passage(text, source)
        if source:
            self._refer_source(source)

    def say(self, text: str, source: AssistantSource | None = None) -> None:
        self.evidence.append(self.passage(text, source))
        if source:
            self._refer_source(source)

    def link(self, label: str, workspace: str, **state: Any) -> None:
        to = links.screen(workspace, as_of=self.repo.as_of, **state)
        if all(x.to != to for x in self.links):
            self.links.append(AssistantLink(label=label, to=to))

    # -- references --------------------------------------------------------
    def _refer(self, f: AssistantFigure) -> None:
        if f.source:
            self._refer_source(f.source)
        for ref in [f.ref] if f.ref else f.working.of if f.working else []:
            if ":" in ref:
                label = self._ref_name(ref.split("@")[0])
                self._references.setdefault(label, AssistantReference(label=label, ref=ref))

    def _ref_name(self, body: str) -> str:
        kind, key = body.split(":", 1)
        if kind == "series":
            info = self.repo.info(key)
            return f"{info.source_name} ({info.source}, {info.source_series_id})" if info else key
        freq, product, region, _ = key.split(".", 3)
        return f"{'Weekly' if freq == 'W' else 'Monthly'} balance, {market_text(product, region)} (BARREL, from EIA)"

    def _refer_source(self, s: AssistantSource) -> None:
        """One line for each endpoint. The figures keep their own addresses."""
        label = _endpoint_name(s.path)
        self._references.setdefault(label, AssistantReference(label=label, source=AssistantSource(method=s.method, path=s.path, body=s.body)))

    def refer(self, label: str, *, url: str | None = None, ref: str | None = None) -> None:
        """A source that is not behind one figure, such as a page of definitions."""
        self._references.setdefault(url or ref or label, AssistantReference(label=label, url=url, ref=ref))

    def done(self) -> Findings:
        if self.headline is None:
            raise RuntimeError("The tool wrote no answer.")
        return Findings(headline=self.headline, evidence=self.evidence, figures=list(self.figures.values()), table=self.table, charts=self.charts, links=self.links,
                        references=list(self._references.values()), assumptions=self.assumptions, limits=self.limits, suggestions=self.suggestions)


#: What each endpoint is called in the list of references.
ENDPOINTS = {
    "/api/seasonal": "Comparison with earlier years", "/api/inventory/reading": "Pace of stocks", "/api/inventory/same-week": "The same week in earlier years", "/api/inventory/changes": "Weekly builds and draws",
    "/api/inventory/heatmap": "Stocks against normal, every market", "/api/balance/attribution": "Which lines moved", "/api/balance/waterfall": "From opening to closing stocks", "/api/balance": "Supply and demand balance",
    "/api/flows/dependency": "Where a region gets its supply", "/api/flows/trade": "Trade by country", "/api/flows/corridor": "One corridor", "/api/flows/network": "Movements between regions",
    "/api/signals/tightness": "Tightness score", "/api/signals/tightness/board": "Tightness, every market", "/api/signals/anomalies": "Alerts", "/api/signals/regimes": "Market regime",
    "/api/signals/analogs": "Similar periods", "/api/prices/detail": "Price history and context", "/api/prices/board": "Price board", "/api/prices/fair-value": "Fair value",
    "/api/forecast/fan": "Forecast with ranges", "/api/forecast/targets": "What BARREL forecasts", "/api/forecast/forward-balance": "Balance for the months ahead", "/api/nowcast": "Estimate of the next report", "/api/scenario/run": "Scenario run",
    "/api/scenario/reverse": "Reverse stress test", "/api/scenario/templates": "Scenario templates", "/api/meta": "Release calendar and vocabulary", "/api/lineage": "Source of a figure",
    "/api/refineries": "Refinery list", "/api/data/sources": "Data sources", "/api/data/checks": "Data checks", "/api/marginal/run": "Marginal barrel", "/api/network/optimize": "Least-cost flows",
    "/api/refining/run": "Refinery model", "/api/refining/economics": "Refining margin", "/api/refining/compare": "Kinds of refinery side by side", "/api/refining/calibration": "Test of the refinery model",
    "/api/prices/average": "EIA's averages by month", "/api/prices/arbitrage": "Arbitrage worksheet", "/api/prices/arbitrage/tariffs": "Pipeline tariffs on file", "/api/prices/history": "Price history", "/api/scenario/compare": "Scenarios side by side",
    "/api/data/coverage": "What EIA publishes", "/api/ledger": "Ledger of the estimates", "/api/brief": "Morning brief", "/api/map/refineries": "Refinery map",
    "/api/specs/compatibility": "Gasoline delivery check", "/api/specs/calendar": "Gasoline specification calendar", "/api/specs/map": "Gasoline limits on one day", "/api/specs/area": "Gasoline rules of one area",
    "/api/specs/fragmentation": "Gasoline grades by region", "/api/events": "Event library", "/api/events/moves": "Unusual moves on record",
    "/api/autopsy": "Autopsy of one event", "/api/forecast/validation": "Record of the weekly forecasts", "/api/nowcast/history": "Record of the estimates before each report", "/api/monitoring": "Check of the forecast models",
    "/api/data/revisions": "What EIA revised",
}


def _endpoint_name(path: str) -> str:
    base = path.split("?")[0]
    if base in ENDPOINTS:
        return f"{ENDPOINTS[base]} (BARREL)"
    close = max((k for k in ENDPOINTS if base.startswith(k + "/")), key=len, default=None)
    return f"{ENDPOINTS[close]} (BARREL)" if close else f"BARREL, {base}"
