"""What a tool is, and how the parts of a question become its inputs.

A tool takes identifiers from fixed lists, numbers, dates and yes-or-no values. No input is free
text. Each input remembers where it came from: the question, a button, the screen, the answer
before, or a default. Defaults are stated in the answer.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any, Callable, Iterable, Literal, Sequence

import pandas as pd
from pydantic import AfterValidator, BaseModel, ConfigDict

from ..config import get_settings
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, REGIONS, SUBPADDS
from ..store.repo import Repo
from . import lexicon as L
from .answer import CannotAnswer, Findings, day, place_text, product_text, upper
from .reader import Period, Reading

ProductChoice = Literal[tuple(PRODUCTS)]                # type: ignore[valid-type]
CoreProduct = Literal[tuple(CORE_PRODUCTS)]             # type: ignore[valid-type]
RegionChoice = Literal[tuple(REGIONS)]                  # type: ignore[valid-type]
MainRegion = Literal[("US", *PADDS)]                    # type: ignore[valid-type]
Padd = Literal[tuple(PADDS)]                            # type: ignore[valid-type]
FreqChoice = Literal["W", "M"]
Origin = Literal["question", "choice", "screen", "previous", "default"]

MAIN_REGIONS = ("US", *PADDS)
#: Products offered as buttons when a tool takes many. The others still work when they are typed.
MAIN_PRODUCTS = ("GASOLINE", "DISTILLATE", "ULSD", "JET", "CRUDE", "RESID")
#: Where a product is part of a larger one that a tool does cover.
PART_OF = {"ULSD": "DISTILLATE", "DIST_LS": "DISTILLATE", "DIST_HS": "DISTILLATE", "GASOLINE_FIN": "GASOLINE", "GASOLINE_BC": "GASOLINE", "RBOB": "GASOLINE", "CBOB": "GASOLINE",
           "GASOLINE_RFG": "GASOLINE", "GASOLINE_CONV": "GASOLINE"}


def _known_refinery(value: str) -> str:
    """The id of a refinery in EIA's capacity report. Nothing else is accepted."""
    from ..store.repo import get_repo

    if value in set(get_repo().table("refineries").refinery_id):
        return value
    raise ValueError("That is not a refinery in EIA's capacity report.")


RefineryId = Annotated[str, AfterValidator(_known_refinery)]


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


@dataclass(frozen=True)
class Tool:
    id: str
    title: str
    about: str
    kind: Literal["query", "series", "balance", "scenario", "history", "chart", "source"]
    inputs: type[Inputs]
    fill: Callable[["Draft"], None]
    run: Callable[[Repo, Any], Findings]
    needs: tuple[str, ...] = ()                         # modules it binds when it runs
    ready: Callable[[], str | None] = lambda: None      # why it cannot run yet, beyond a missing module
    stamp: Callable[[], str] = lambda: ""               # changes when files the tool reads change, so cached answers expire
    examples: tuple[str, ...] = ()
    public_examples: tuple[str, ...] | None = None      # the same for the public edition, which has no spot prices

    def asks(self) -> tuple[str, ...]:
        """Questions that show what the tool does."""
        return self.public_examples if self.public_examples is not None and get_settings().public else self.examples

    def missing(self) -> str | None:
        """Why the tool is not offered now, or None when it is."""
        for name in self.needs:
            try:
                found = importlib.util.find_spec(name) is not None
            except (ImportError, ValueError):
                found = False
            if not found:
                return f"This installation of BARREL does not have the part that would {self.title[0].lower()}{self.title[1:]}."
        return self.ready()


@dataclass
class Ask:
    """A choice to put to the user as buttons."""

    input: str
    question: str
    options: list[tuple[str, str]]
    required: bool
    named: bool = False
    part: bool = False                                  # the question names these options, and the answer leaves them out


@dataclass(frozen=True)
class Context:
    """What is on screen when the question is asked, and the tool run before it."""

    product: str | None = None
    region: str | None = None
    at: date | None = None
    scenario: str | None = None
    previous_tool: str | None = None
    previous: dict[str, Any] = field(default_factory=dict)


LABELS = {"product": "Product", "region": "Region", "measure": "Measure", "at": "Date", "freq": "Frequency"}
#: Inputs that hold a date from the question in another form: an event has dates of its own, and a day ahead becomes a number of weeks.
_TIMES = {"event", "weeks"}


class Draft:
    """Fills the inputs of one tool."""

    def __init__(self, reading: Reading, context: Context, choices: dict[str, str], repo: Repo):
        self.r, self.context, self.choices, self.repo = reading, context, choices, repo
        self.values: dict[str, Any] = {}
        self.origins: dict[str, Origin] = {}
        self.asks: list[Ask] = []
        self.covers: set[str] = set()                       # regions that another input stands for, such as the one around a port
        self.others: list[str] = []                         # parts of the question that a tool found and does not use, in words
        self._offers: dict[str, Sequence[str]] = {}         # the products and regions that the tool takes
        self._assumed: list[tuple[str | None, str]] = [(None, x) for x in reading.notes]
        self._caveats: list[tuple[str | None, str]] = []

    @property
    def missing(self) -> list[Ask]:
        return [a for a in self.asks if a.required]

    @property
    def assumptions(self) -> list[str]:
        return [text for _, text in self._assumed]

    @property
    def caveats(self) -> list[str]:
        return [text for _, text in self._caveats]

    def put(self, name: str, value: Any, origin: Origin = "question") -> None:
        self.values[name], self.origins[name] = value, origin

    def ask(self, name: str, question: str, options: Iterable[tuple[str, str]], required: bool = True, named: bool = False, part: bool = False) -> None:
        """``named`` means that the question itself points at these options, so the answer before must not settle it. ``part`` means that the answer leaves them out."""
        self.asks.append(Ask(name, question, list(options), required, named, part))

    def assume(self, text: str, about: str | None = None) -> None:
        """Say how a gap was filled. ``about`` names the input, so the note goes when the input changes."""
        if text not in self.assumptions:
            self._assumed.append((about, text))

    def caution(self, text: str, about: str | None = None) -> None:
        """Say which part of the question the answer does not cover. The screen shows this right under the direct sentence, because it changes what that sentence means."""
        if text not in self.caveats:
            self._caveats.append((about, text))

    def keep(self, names: Iterable[str]) -> None:
        """Carry over inputs from the answer before, unless the new question or a button set them."""
        settled = {a.input for a in self.asks if a.named}
        other_time = bool(self.r.periods or self.r.back or self.r.has("previous_week", "previous_month"))
        for name in names:
            value = self.context.previous.get(name)
            if name == "asked" and other_time and str(value).startswith("year"):               # "and in December 2022?" no longer asks about the year before
                continue
            if value is not None and name not in settled and self.origins.get(name) in {None, "default", "screen"}:
                self.put(name, value, "previous")
                self.asks = [a for a in self.asks if a.input != name or not a.required]
                self._assumed = [(about, text) for about, text in self._assumed if about != name]
                self._caveats = [(about, text) for about, text in self._caveats if about != name]

    def chosen(self, name: str, options: Sequence[str]) -> str | None:
        """The button the user pressed, if it is one that was on offer."""
        value = self.choices.get(name)
        return value if value in options else None

    def left_out(self, inputs: Iterable[str]) -> list[str]:
        """What the question names and this tool did not use, in words. An answer about one market must never pass for an answer about two."""
        r, inputs = self.r, set(inputs)
        used = {x for x in _flat(self.values) if isinstance(x, str)} | self.covers
        products, regions, countries = [], [], []
        if inputs & {"product", "products"} and used & set(PRODUCTS):
            products = [p for p in r.products if not used & {p, PART_OF.get(p)} and p not in {PART_OF.get(u) for u in used}]
        if inputs & {"region", "regions", "origin"} and used & set(REGIONS):
            covered = used | {L.padd_of(u) for u in used if u in REGIONS}
            regions = [x for x in r.regions if x != "US" and not covered & {x, L.padd_of(x)}]
        if inputs & {"region", "regions", "origin"}:
            countries = [c for c in r.countries if c not in used]
        fields = [] if inputs & {"basins", "crude"} else [L.BASIN_TEXT[b] for b in r.names.get("basin", []) if b not in {"GULF", "ALASKA"}]          # "Permian crude stocks". Those two are places here as well
        if r.names.get("crude_grade") and not fields and not inputs & {"basins", "crude", "unit"} and "product" in inputs:              # "how much sour crude do we import"
            fields = ["the grade of the crude"]
        for name, rest, words in (("product", products, product_text), ("region", regions, place_text)):
            fits = [x for x in rest if x in self._offers.get(name, ())]
            if fits and not any(a.input == name for a in self.asks):
                self.ask(name, "The other part of your question?", [(x, upper(words(x).removeprefix("the "))) for x in fits], required=False, part=True)
        return list(dict.fromkeys([*map(product_text, products), *map(place_text, regions), *countries, *fields, *self.others, *self._times_left()]))

    def _times_left(self) -> list[str]:
        """Dates in the question that no input holds. A note may already say what became of one."""
        r, said = self.r, " ".join([*self.assumptions, *self.caveats])
        asked = {k: v for k, v in self.values.items() if v is not None and self.origins.get(k) == "question"}
        dates = [v for v in _flat(asked) if isinstance(v, date)]
        if {"start", "end"} & {k for k, v in asked.items() if isinstance(v, date)} and "change" not in asked or not dates and _TIMES & set(asked):
            return []                                       # a stretch of time holds them all, and an event has dates of its own
        held = lambda p: any(x.month in {p.start.month, p.end.month} if p.bare else p.start <= x <= p.end for x in dates)
        left = [p.text for p in r.periods if not held(p) and p.text not in said and day(p.start) not in said]
        return left + ([f"the time since {day(r.since)}"] if r.since and not dates else [])

    # -- the two inputs nearly every tool has --------------------------------
    def product(self, options: Sequence[str] = tuple(CORE_PRODUCTS), *, default: str | None = None, optional: bool = False, what: str = "This tool") -> str | None:
        """The product to use. ``optional`` means that no product is a fair reading: the tool then covers all of them."""
        found = self._pick("product", self.r.product, self.context.product, options, PART_OF, optional)
        if found is None and self.r.product and not self.chosen("product", options):
            raise CannotAnswer(f"{what} covers {_either(product_text(p) for p in options)}, not {product_text(self.r.product)}.")
        return self._settle("product", found, default, optional, options, product_text, "Which product?")

    def region(self, options: Sequence[str] = MAIN_REGIONS, *, default: str | None = None, optional: bool = False, what: str = "This tool") -> str | None:
        said = self.r.region or {"NYH": "P1B", "CUSHING": "P2"}.get(self.r.hubs[0] if self.r.hubs else "")
        found = self._pick("region", said, self.context.region, options, {r: "P1" for r in SUBPADDS}, optional)
        if found is None and said and not self.chosen("region", options):
            raise CannotAnswer(f"{what} covers {_either(place_text(r) for r in options)}, not {place_text(said)}.")
        for state in self.r.states:
            if found and self.origins.get("region") != "choice":
                self.assume(f"EIA reports regions, not states, so {L.STATE_WORDS[state].split(',')[0].title()} is read as {place_text(found[0])}.")
        for town in self.r.names.get("town", []):
            if found and found[1] == "question":
                self.assume(f"EIA reports regions, not cities, so {town.replace('_', ' ').title()} is read as {place_text(found[0])}.")
        return self._settle("region", found, default, optional, options, place_text, "Which region?")

    def _pick(self, name: str, said: str | None, screen: str | None, options: Sequence[str], wider: dict[str, str], optional: bool) -> tuple[str, Origin] | None:
        self._offers[name] = options
        if pressed := self.chosen(name, options):
            return pressed, "choice"
        previous = self.context.previous.get(name)
        for value, origin in ((said, "question"), (previous if not optional else None, "previous"), (screen if not optional else None, "screen")):
            if value in options:
                return value, origin                                                    # type: ignore[return-value]
            if value and wider.get(value) in options:
                if origin == "question":
                    words = product_text if name == "product" else place_text
                    self.assume(f"This covers {words(wider[value])} as a whole, which includes {words(value)}.")
                return wider[value], origin                                             # type: ignore[return-value]
            if value and origin == "question":
                return None
        return None

    def _settle(self, name: str, found: tuple[str, Origin] | None, default: str | None, optional: bool, options: Sequence[str], words: Callable[[str], str], question: str) -> str | None:
        if found is None and optional:
            return None
        shown = [o for o in MAIN_PRODUCTS if o in options] if name == "product" and len(options) > len(MAIN_PRODUCTS) else options
        buttons = [(o, upper(words(o).removeprefix("the "))) for o in shown]
        if found is None and default is None:
            self.ask(name, question, buttons)
            return None
        value, origin = found or (default, "default")
        self.put(name, value, origin)
        if origin != "question":
            if origin == "default":
                self.assume(f"The question did not name a {name}, so this uses {words(value)}.", name)
            elif origin == "screen":
                screen = getattr(self.context, name)                    # a part of a region on screen stands for the whole region here
                self.assume(f"The question did not name a {name}, so this uses " + (f"the one on screen: {words(value)}." if screen == value else f"{words(value)}, which includes {words(screen)} on screen."), name)
            elif origin == "previous":
                self.assume(f"This keeps the {name} of the answer before: {words(value)}.")
            self.ask(name, f"Another {name}?", [b for b in buttons if b[0] != value], required=False)
        return value

    # -- dates ---------------------------------------------------------------
    def back_from(self, freq: str) -> date | None:
        """"Three weeks ago", counted back from the latest figure of that frequency. Weeks fall on EIA's own weeks, and months on their last day."""
        if self.r.ago is None:
            return None
        (n, unit), last = self.r.ago, self.repo.latest_period(freq)
        if freq == "D":
            return (last - pd.DateOffset(**{f"{'month' if unit == 'quarter' else unit}s": 3 * n if unit == "quarter" else n})).date()
        weeks = {"day": n / 7, "week": n, "month": n * 52.18 / 12, "quarter": n * 52.18 / 4, "year": n * 52.18}[unit]
        if freq == "W":
            return (last - pd.Timedelta(weeks=max(1, round(weeks)))).date()
        months = round(weeks * 12 / 52.18)
        if not months:
            self.caution(f"EIA publishes this by month, so the latest month, {last:%B %Y}, stands for the time in your question.", "at")
        return (last - pd.offsets.MonthEnd(months)).date() if months else last.date()

    def at(self, freq: str = "M") -> date | None:
        """The date asked for. None means the latest. ``freq`` is that of the tool's data, for "a month ago"."""
        if self.r.ago:
            self.put("at", self.back_from(freq))
            return self.values["at"]
        p = self.r.period
        if p:
            self.put("at", p.end)
            if p.kind in {"quarter", "year"}:
                self.assume(f"This shows the end of the {p.kind} you named: {p.end:%B %Y}, or the latest month before it.", "at")
            return p.end
        if self.r.has("previous_week"):
            self.put("at", (self.repo.latest_period("W") - pd.Timedelta(days=7)).date())
        elif self.r.has("previous_month"):
            self.put("at", (self.repo.latest_period("M") - pd.offsets.MonthEnd(1)).date())
        elif self.context.at and not self.r.has("present", "last_week", "last_month"):          # "this week" is the week on screen. "Now" is not
            self.put("at", self.context.at, "screen")
            self.assume(f"This uses the date on screen: {day(self.context.at)}.", "at")
        elif self.context.at:
            self.caution(f"This uses the latest figures, not those of the date on screen, {day(self.context.at)}.", "at")
        return self.values.get("at")

    def start(self, latest: date) -> date | None:
        """The first day of "this year" or "since 2020". In the first days of January there is next to nothing for the new year, so the year before comes with it."""
        first = self.r.since
        if first is None or (latest - first).days >= 14:
            return first
        first = first.replace(year=first.year - 1)
        self.caution(f"There are hardly any figures for {self.r.since.year} yet, so this starts on {day(first)}.")
        return first

    def freq(self) -> str | None:
        """Monthly when a month, a quarter or a year was asked for, weekly when a week was. Otherwise the tool decides."""
        p: Period | None = self.r.period
        monthly = (p is not None and p.kind in {"month", "quarter", "year"}) or self.r.has("monthly", "previous_month")
        found = "M" if monthly else "W" if self.r.has("weekly", "previous_week") else None
        if found:
            self.put("freq", found)
        return found


def _flat(value: Any) -> Iterable[Any]:
    """Every single value inside the inputs, also those of a second change in the same scenario."""
    if isinstance(value, dict):
        value = tuple(value.values())
    return [x for v in value for x in _flat(v)] if isinstance(value, (tuple, list)) else [value]


def _either(items: Iterable[str]) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def not_yet_published(repo: Repo, freq: str, at: date | None) -> str | None:
    """Says so when a period was asked for that EIA has not published."""
    if at is None:
        return None
    last = repo.latest_period(freq)
    asked = pd.Timestamp(at)
    if freq == "M" and asked.to_period("M") > last.to_period("M"):
        return f"EIA has not published {asked:%B %Y} yet. The latest month is {last:%B %Y}."
    if freq == "W" and asked > last + pd.Timedelta(days=6):
        return f"EIA has not published the week of {day(asked)} yet. The latest week ended on {day(last)}."
    return None
