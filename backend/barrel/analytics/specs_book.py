"""What the gasoline rule files say, read once and kept as plain records.

``data/reference/gasoline_specs.json`` holds the rules. ``gasoline_spec_areas.csv`` says which counties each
rule covers. This module reads them and answers one question: what was written down, and was it public yet?
How the rules combine on a day is in ``specs_engine.py``.

The file explains its own conventions. The ones that matter here:

* Month-day windows, waivers and state answers include both ends. ``effective_to`` is the first day without a rule.
* 02-29 means the last day of February.
* Null means "not found". It never means zero.
"""

from __future__ import annotations

import csv
import json
import re
from calendar import month_name, monthrange
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from functools import cached_property, lru_cache
from pathlib import Path

from ..config import get_settings
from ..core.calendar import EASTERN
from ..core.taxonomy import STATE_TO_PADD
from ..store.repo import Repo

#: Where a seller stands in the chain. Retail means a filling station.
LEVELS = ("refinery", "terminal", "retail")
#: Limits come in threes: no ethanol (or less than 9%), 9 to 10% ethanol, over 10 and up to 15% ethanol.
Triple = tuple[float | None, float | None, float | None]
ONE_DAY = timedelta(days=1)
#: A change counts as known from the first official notice in the 18 months before it. An older source is about something else.
NOTICE = timedelta(days=550)
#: Four waivers did not reach the whole chain. The file says so in their notes: "At retail only", and twice "Refiners could not make more of it".
#: The last one let winter gasoline that was "already on its way" be delivered, so it is no help to a refiner either.
WAIVER_LEVELS = {"REG_2024_AZ": ("retail",), "REG_2023_BROWARD": ("terminal", "retail"), "REG_2020_COVID": ("terminal", "retail"), "NAT_2026_03M": ("terminal", "retail")}
#: These letters allow "winter gasoline" and give no number for it.
WINTER_LETTERS = frozenset({"REG_2017_PADD123", "REG_2017_TEXAS", "REG_2020_COVID", "REG_2023_BROWARD"})
#: These letters give a pressure "before any ethanol goes in" and none for the finished blend. With the day from which that holds: after Hurricane Ida a second letter changed it.
BEFORE_ETHANOL = {"REG_2018_CAROLINAS": date(2018, 9, 11), "REG_2018_GA_VA": date(2018, 9, 12), "REG_2018_VA": date(2018, 9, 12), "REG_2019_FL": date(2019, 8, 30),
                  "REG_2021_IDA": date(2021, 9, 2)}
#: EPA replaced these letters before they ran out: the last day that each one printed, and the day of the new letter. Until then nobody knew better.
REPLACED = {"REG_2024_JOLIET_1": (date(2024, 8, 20), date(2024, 8, 13)), "REG_2024_JOLIET_2": (date(2024, 9, 1), date(2024, 8, 28))}
#: What came in under these waivers may be sold after they end, "until used up". The file says so in their notes, and a test compares the two.
SOLD_LATER = frozenset({"STATE_2026_15A"})
#: A day, a month or a year in a text of the file.
NAMED_DAY = re.compile(rf"(?:({'|'.join(month_name[1:])}) (?:(\d{{1,2}}), )?)?\b(20\d\d)\b")
#: Names of the counties and states, and how many people live in each county. The file names its sources.
COUNTIES = Path(__file__).with_name("specs_counties.json")


def day_text(d: date) -> str:
    return f"{d.day} {d:%B %Y}"


def month_day(text: str) -> int:
    """05-01 as the number 501, so that days of the year compare quickly."""
    return int(text[:2]) * 100 + int(text[3:])


def on_year(year: int, month_and_day: int) -> date:
    """A month and day in one year. 229 stands for the last day of February."""
    month, day = divmod(month_and_day, 100)
    return date(year, month, min(day, monthrange(year, month)[1]))


@dataclass(frozen=True)
class Window:
    """A part of every year, as month and day. Both ends count. It crosses the new year when the start is later than the end."""

    start: int                      # 501 is May 1
    end: int

    def holds(self, d: date) -> bool:
        day = d.month * 100 + d.day
        return self.start <= day <= self.end if self.start <= self.end else day >= self.start or day <= self.end

    def turns(self, year: int) -> tuple[date, date]:
        """The two days of a year on which something changes: the first day inside, and the first day outside again."""
        return on_year(year, self.start), on_year(year, self.end) + ONE_DAY

    def around(self, d: date) -> tuple[date, date]:
        """First and last day of the window that holds ``d``, or of the next one."""
        for year in (d.year - 1, d.year, d.year + 1):
            first = on_year(year, self.start)
            last = on_year(year if self.start <= self.end else year + 1, self.end)
            if last >= d:
                return first, last
        raise AssertionError("A window comes round every year.")

    @staticmethod
    def read(raw: dict | None) -> Window | None:
        return Window(month_day(raw["start_mmdd"]), month_day(raw["end_mmdd"])) if raw and raw["start_mmdd"] else None


def triple(raw: dict, prefix: str = "rvp_max_psi") -> Triple:
    return raw[prefix], raw[f"{prefix}_e10"], raw.get(f"{prefix}_e15")


@dataclass(frozen=True)
class Step:
    """A limit for a part of the year. ``at`` is ``all``, ``terminal`` or ``pump``."""

    window: Window
    limits: Triple
    at: str


@dataclass(frozen=True)
class Past:
    start: date
    end: date | None
    psi: float | None


@dataclass(frozen=True)
class Need:
    """Something a blend must hold in a season, apart from meeting a pressure limit."""

    kind: str                       # ethanol, in percent by volume, or oxygen, in percent by weight
    minimum: float
    window: Window
    program_id: str
    instead: str | None = None


@dataclass(frozen=True)
class Program:
    """One rule: who it binds, when, and how low the pressure must be."""

    id: str
    name: str
    kind: str                       # FEDERAL_90, FEDERAL_78, RFG, STATE_LOW_RVP, CARB, AZ_CBG, NV_CBG, OTHER
    layer: str                      # federal or state
    in_federal_plan: bool | None
    status: str
    base: float | None
    e10: float | None
    maker: float | None             # flat limit for California refiners and importers
    floor: float | None             # lowest pressure allowed
    steps: tuple[Step, ...]
    history: tuple[Past, ...]
    seasons: tuple[Window | None, Window | None, Window | None]     # refinery, terminal, retail, as in LEVELS
    e15_rule: str | None
    needs: tuple[Need, ...]
    start: date | None
    end: date | None
    suspended: tuple[date, date] | None
    pool: str | None
    warning: str | None
    notes: str | None
    source_ids: tuple[str, ...]

    @property
    def sets_limit(self) -> bool:
        return self.base is not None or bool(self.steps)

    def season(self, level: str) -> Window | None:
        """The season that binds one level. A rule that dates only stations, or only terminals, dates the other level too."""
        _, terminal, retail = self.seasons
        return retail or terminal if level == "retail" else terminal or retail


@dataclass(frozen=True)
class Cover:
    """A rule over some counties for a time. ``partial``: it covers only a part of each of them."""

    program_id: str
    start: date | None
    end: date | None
    area: str
    partial: bool
    note: str
    source_id: str

    def on(self, d: date) -> bool:
        return (self.start is None or self.start <= d) and (self.end is None or d < self.end)

    def in_year(self, year: int) -> bool:
        return (self.start is None or self.start <= date(year, 12, 31)) and (self.end is None or self.end > date(year, 1, 1))


@dataclass(frozen=True)
class Waiver:
    """EPA set a limit aside for a time. An override without numbers means that the new limit is not public."""

    id: str
    name: str
    effect: str
    issued: date
    start: date
    end: date
    states: frozenset[str]
    counties: frozenset[str]        # empty: the whole of each state
    overrides: tuple[tuple[frozenset[str], Triple], ...]
    left_out: frozenset[str]
    notes: str | None
    source_ids: tuple[str, ...]

    def on(self, d: date, level: str) -> bool:
        return self.start <= d <= self.end and level in WAIVER_LEVELS.get(self.id, LEVELS)

    @cached_property
    def lifts(self) -> dict[str, Triple]:
        """The new limits for each rule that EPA set aside."""
        return {id_: limits for ids, limits in self.overrides for id_ in ids}

    @property
    def winter(self) -> bool:
        """Did the letter let winter gasoline in, without a number for it?"""
        return self.effect == "EARLY_WINTER" or self.id in WINTER_LETTERS

    def before_ethanol(self, d: date) -> bool:
        """Does the number in the letter count for the base, whatever the blend reaches?"""
        return BEFORE_ETHANOL.get(self.id, date.max) <= d


@dataclass(frozen=True)
class Answer:
    """What a state did about its own rule while EPA's waivers ran."""

    state: str
    program_ids: tuple[str, ...]
    response: str                   # KEPT, LIFTED, FOLLOWS_BY_RULE or UNKNOWN
    start: date
    end: date
    limits: Triple
    notes: str | None
    source_ids: tuple[str, ...]


@dataclass(frozen=True)
class County:
    fips: str
    name: str                       # as on the map, such as Kern
    long_name: str                  # Kern County, Orleans Parish
    state: str
    people: int | None


def county_name(fips: str, name: str, state: str) -> str:
    """The full name of a county that no rule names. Codes from 510 up are cities that belong to no county, and Alaska has several kinds of borough."""
    return name if state in ("AK", "DC") or fips[2:] >= "510" else f"{name} {'Parish' if state == 'LA' else 'County'}"


def public_day(text: str | None) -> date | None:
    """The day a source came out. "Current to" and "updated" dates tell when a page was read, not when a rule was announced."""
    if not text or not re.fullmatch(r"\d{4}(-\d\d){0,2}", text):
        return None
    year, month, day = [int(x) for x in text.split("-")] + [12, 31][text.count("-"):]
    return date(year, month, min(day, monthrange(year, month)[1]))


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def days_named(text: str) -> list[date]:
    """The first day that each date in a text can mean: 1 January for a bare year."""
    return [date(int(year), list(month_name).index(month) if month else 1, int(day or 1)) for month, day, year in NAMED_DAY.findall(text)]


def _program(raw: dict) -> Program:
    needs = []
    if e := raw["ethanol_requirement"]:
        needs.append(Need("ethanol", e["min_ethanol_vol_pct"], Window.read(e["season"]), raw["id"], e.get("alternative")))
    if (o := raw["oxygen_requirement"]) and not o.get("where"):                 # a rule for a part of the area has its own programme, with its own counties
        needs.append(Need("oxygen", o["min_oxygen_wt_pct"], Window.read(o["season"]), raw["id"]))
    steps = tuple(Step(Window.read(s), triple(s), s["applies_at"]) for s in raw["rvp_schedule"] or ())
    history = tuple(Past(date.fromisoformat(h["effective_from"]), _day(h["effective_to"]), h["summer_rvp_max_psi"]) for h in raw["limit_history"] or ())
    suspended = (date.fromisoformat(raw["suspended_from"]), date.fromisoformat(raw["suspended_to"])) if raw["suspended_from"] else None
    return Program(
        raw["id"], raw["name"], raw["kind"], raw["layer"], raw["in_federal_plan"], raw["status"], raw["summer_rvp_max_psi"], raw["summer_rvp_max_psi_e10"],
        raw["producer_rvp_max_psi"], raw["rvp_min_psi"], steps, history, tuple(Window.read(raw[f"{k}_season"]) for k in ("production", "terminal", "retail")),
        raw["e15_rule"], tuple(needs), _day(raw["effective_from"]), _day(raw["effective_to"]), suspended, raw["pool_id"], raw["warning"], raw["notes"], tuple(raw["source_ids"]))


class RuleFile:
    """Both reference files, before anybody asks what was public when."""

    def __init__(self, raw: dict, rows: list[dict], places: dict):
        self.raw, self.checked_on = raw, date.fromisoformat(raw["as_of"])
        self.sources: dict[str, dict] = raw["sources"]
        self.programs = {p["id"]: _program(p) for p in raw["programs"]}
        self.exempt = frozenset(raw["federal"]["exempt_state_codes"])
        long_names = {r["fips"]: r["county"] for r in rows}
        self.counties = {fips: County(fips, name, long_names.get(fips) or county_name(fips, name, state), state, people) for fips, (name, state, people) in places["counties"].items()}
        self.state_names: dict[str, str] = places["states"]
        self.waivers = tuple(self._waiver(w) for w in raw["waivers"])
        self.answers = tuple(Answer(s["state"], tuple(s["program_ids"]), s["response"], date.fromisoformat(s["start"]), date.fromisoformat(s["end"]), triple(s), s["notes"],
                                    tuple(s["source_ids"])) for s in raw["state_responses"])
        #: EPA's summer waivers for 15% ethanol are in ``waivers`` too, one by one. Reading them there keeps a view of the past from seeing a later renewal.
        self.allowance = tuple((date.fromisoformat(a["start"]), _day(a["end"])) for a in raw["e15"]["allowance_periods"] if a["basis"] != "Emergency waivers")
        self.covers: dict[str, list[Cover]] = defaultdict(list)
        for r in rows:
            self.covers[r["fips"]].append(Cover(r["program_id"], _day(r["effective_from"]), _day(r["effective_to"]), r["area"], r["partial"] == "true", r["note"], r["source_id"]))

    def _waiver(self, w: dict) -> Waiver:
        states = {s for token in w["states"] for s in self._states(token)}
        overrides = tuple((frozenset(o["program_ids"]), triple(o)) for o in w["overrides"])
        return Waiver(w["id"], w["name"], w["effect"], *(date.fromisoformat(w[k]) for k in ("issued", "start", "end")), frozenset(states), frozenset(w["county_fips"] or ()),
                      overrides, frozenset(w["left_out_program_ids"]), w["notes"], tuple(w["source_ids"]))

    def _states(self, token: str) -> list[str]:
        if token == "US48":
            return [s for s in STATE_TO_PADD if s not in self.exempt]
        return [s for s, p in STATE_TO_PADD.items() if p == f"P{token[4:]}"] if token.startswith("PADD") else [token]

    # -- when each thing became public ------------------------------------------
    def dated(self, source_ids: tuple[str, ...]) -> list[date]:
        return [d for d in (public_day(self.sources[s].get("date")) for s in source_ids) if d]

    def start_known(self, c: Cover) -> date | None:
        """The first day on which people knew that a rule would start. ``None``: it has always applied, as far as the file knows."""
        if c.start is None:
            return None
        return min([c.start, *(d for d in self.dated((c.source_id, *self.programs[c.program_id].source_ids)) if c.start - NOTICE <= d <= c.start)])

    def end_known(self, c: Cover) -> date | None:
        """The first day on which people knew that a rule would end. Only the row's own source can say that."""
        if c.end is None:
            return None
        return min([c.end, *(d for d in self.dated((c.source_id,)) if c.end - NOTICE <= d <= c.end)])

    def change_known(self, p: Program, start: date, known: date | None) -> bool:
        """Did people know by then that a rule would get another limit on this day?"""
        return known is None or min([start, *(d for d in self.dated(p.source_ids) if start - NOTICE <= d <= start)]) <= known

    def answer_known(self, a: Answer) -> date:
        """A state's answer counts as known from the day it took effect, or from an earlier notice."""
        return min([a.start, *self.dated(a.source_ids)])

    @cached_property
    def news_days(self) -> tuple[date, ...]:
        """Every day on which something in the file became public. Views of the past between two such days are the same."""
        rows = {c for covers in self.covers.values() for c in covers}
        found = {w.issued for w in self.waivers} | {self.answer_known(a) for a in self.answers} | {d for a in self.allowance for d in a if d}
        found |= {p.suspended[0] for p in self.programs.values() if p.suspended}
        found |= {d for c in rows for d in (self.start_known(c), self.end_known(c)) if d} | {d for ids in ((k,) for k in self.sources) for d in self.dated(ids)}
        return tuple(sorted(found))


class Book:
    """The rules as they were known on one day. ``known`` is ``None`` for everything the file holds."""

    def __init__(self, file: RuleFile, known: date | None):
        self.file, self.known, self.raw, self.checked_on = file, known, file.raw, file.checked_on
        self.programs, self.sources, self.counties, self.exempt = file.programs, file.sources, file.counties, file.exempt
        self.default = file.programs["FED_90"]
        out = (lambda d: True) if known is None else (lambda d: d is None or d <= known)
        planned = lambda w: known is not None and w.id in REPLACED and known < REPLACED[w.id][1]                   # noqa: E731
        whole = lambda w: replace(w, end=REPLACED[w.id][0], notes=re.sub(r" ?[^.]*replaced[^.]*\.", "", w.notes))                    # noqa: E731
        self.waivers = tuple(whole(w) if planned(w) else w for w in file.waivers if out(w.issued))
        self.answers = tuple(a for a in file.answers if out(file.answer_known(a)))
        self._answers = {id_: [a for a in self.answers if id_ in a.program_ids] for id_ in file.programs}
        self.allowance = tuple((a, b if b is None or out(b) else None) for a, b in file.allowance if out(a))
        shown = {}
        for c in {c for covers in file.covers.values() for c in covers}:
            if out(file.start_known(c)):
                shown[c] = c if out(file.end_known(c)) else Cover(c.program_id, c.start, None, c.area, c.partial, c.note, c.source_id)
        self.covers = {fips: tuple(shown[c] for c in file.covers.get(fips, ()) if c in shown) for fips in file.counties}
        self.cache: dict = {}

    def is_public(self, d: date | None) -> bool:
        return self.known is None or d is None or d <= self.known

    def told(self, text: str | None, until: date | None = None) -> str | None:
        """A text of the file as somebody could have read it at this point in time: without the sentences about later days. ``None`` if nothing is left.

        ``until`` is a later day that was public already, such as the last day of a waiver in force.
        """
        if self.known is None or not text:
            return text
        law, last = date.fromisoformat(self.raw["e15"]["statute"]["signed"]), max(self.known, until or self.known)
        early = lambda s: all(d <= last for d in days_named(s)) and (law <= self.known or "new law" not in s)                       # noqa: E731
        return " ".join(s for s in re.split(r"(?<=[.!?]) (?=[A-Z0-9])", text) if early(s)) or None

    def caution(self, p: Program, d: date) -> str | None:
        """The file's warning about a rule. A warning about a suspension counts only while it lasts, and only once it was known."""
        if p.suspended:
            return p.warning if p.suspended[0] <= d < p.suspended[1] and self.is_public(p.suspended[0]) else None
        return self.told(p.warning)

    def e15_allowed(self, d: date) -> bool:
        """Does federal law give 10 to 15% ethanol the same extra pressure as 10%? Waivers are counted apart."""
        return any(a <= d and (b is None or d <= b) for a, b in self.allowance)

    def answer(self, program_id: str, d: date) -> Answer | None:
        return next((a for a in self._answers[program_id] if a.start <= d <= a.end), None)

    def state_name(self, state: str) -> str:
        return self.file.state_names[state]

    @cached_property
    def states(self) -> dict[str, tuple[str, ...]]:
        """The counties of each state."""
        found = defaultdict(list)
        for c in self.counties.values():
            found[c.state].append(c.fips)
        return {s: tuple(sorted(v)) for s, v in sorted(found.items())}


@lru_cache(maxsize=2)
def _rule_file(rules: Path, areas: Path, changed: tuple[int, ...]) -> RuleFile:
    with areas.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return RuleFile(json.loads(rules.read_text(encoding="utf-8")), rows, json.loads(COUNTIES.read_text(encoding="utf-8")))


@lru_cache(maxsize=2)                  # 4 MB each: the rules as they are, and as they were known on one past date
def _book(file: RuleFile, known: date | None) -> Book:
    return Book(file, known)


def _paths() -> tuple[Path, Path]:
    folder = get_settings().reference_dir
    return folder / "gasoline_specs.json", folder / "gasoline_spec_areas.csv"


def stamp() -> tuple[int, ...]:
    """Another value after every edit to a rule file. A cache of answers has to hold it, or it outlives the rules."""
    return tuple(p.stat().st_mtime_ns for p in _paths())


def rule_file() -> RuleFile:
    """The reference files. An edit to one of them is picked up at once."""
    return _rule_file(*_paths(), stamp())


def book(repo: Repo) -> Book:
    """The rules as they were known at the repo's point in time."""
    file = rule_file()
    if repo.as_of is None:
        return _book(file, None)
    seen = repo.as_of.astimezone(EASTERN).date()
    if seen >= file.checked_on:
        return _book(file, None)
    return _book(file, max((d for d in file.news_days if d <= seen), default=date.min))


__all__ = ["Answer", "Book", "Cover", "County", "LEVELS", "Need", "ONE_DAY", "Program", "Step", "Triple", "Waiver", "Window", "book", "day_text", "days_named", "month_day",
           "on_year", "rule_file", "stamp"]
