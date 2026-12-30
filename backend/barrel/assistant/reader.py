"""Turns a question into identifiers, numbers and dates.

Four passes: tidy the text, take out sizes and dates with patterns, correct spelling against the
known words, then match phrases against the vocabulary, longest first. What comes out is an
identifier from a fixed list, a number or a date. The text itself goes no further.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Callable, Mapping

from . import lexicon as L

MAX_LENGTH = 400
BREAK = "~"                 # stands where a size, a date or a comma was, so no phrase joins across it
FULL = 100.0                # percent, for "stops completely"


@dataclass(frozen=True)
class Size:
    value: float
    unit: str               # kb/d, MMbbl, %, points, degrees, psi, gal, a price unit such as c/gal, or "" when the question gave none
    note: str = ""
    to: bool = False        # "falls to 80%" names the new level, and "falls by 20%" names the change
    sign: int = 0           # 1 or -1 where the question wrote one, as in "demand changes by -5%"


@dataclass(frozen=True)
class Period:
    kind: str               # day | week | month | quarter | season | year
    start: date
    end: date
    bare: bool = False      # named without a year. It is read as the latest one, and ``coming`` gives the next one

    @property
    def text(self) -> str:
        """The period in words, no more exact than the question was."""
        if self.kind in {"day", "week"}:
            return f"{self.end.day} {self.end:%B %Y}"
        if self.kind in {"month", "year"}:
            return f"{self.start:%B %Y}" if self.kind == "month" else f"{self.start:%Y}"
        return f"{self.start:%B %Y} to {self.end:%B %Y}"


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    words: str
    meanings: tuple[L.Meaning, ...]


@dataclass
class Reading:
    """Everything the assistant understood."""

    products: list[str] = field(default_factory=list)
    price_only: list[str] = field(default_factory=list)
    implied_product: str | None = None
    regions: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)
    hubs: list[str] = field(default_factory=list)
    measures: list[str] = field(default_factory=list)
    markets: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    units: list[str] = field(default_factory=list)
    shocks: list[str] = field(default_factory=list)
    terms: list[str] = field(default_factory=list)
    not_covered: list[str] = field(default_factory=list)
    names: dict[str, list[str]] = field(default_factory=dict)       # refineries, areas and events, from the dataset
    cues: set[str] = field(default_factory=set)
    direction: str | None = None        # up | down
    standing: str | None = None         # low | high
    target: str | None = None           # average | low | high, a level to reach
    origin: tuple[str, str] | None = None           # ("region", "P3") or ("country", "Netherlands")
    destination: tuple[str, str] | None = None
    stocks_of: str | None = None        # the region whose stocks the question names, as in "before East Coast stocks hit a record low"
    rivals: tuple[str, tuple[tuple[str, str], ...]] | None = None         # "more to the East Coast than to the Midwest": ("destination", both places)
    side: str | None = None             # low | high, from "less than 20 days" or "more than the East Coast". It is no fall and no rise
    than: str | None = None             # the region that the others are held against, as in "lower than on the East Coast"
    weighs: bool = False                # "than" or "or" sets two things against each other. "And" asks for both
    sizes: list[Size] = field(default_factory=list)
    days: int | None = None             # how long something lasts
    cover: float | None = None          # "20 days of cover", a level to reach
    ahead_weeks: int | None = None      # how far to look forward
    ahead_days: int | None = None       # the same in days, for "in 30 days"
    back: tuple[int, str] | None = None  # how far to look back, (5, "year")
    periods: list[Period] = field(default_factory=list)
    ago: tuple[int, str] | None = None  # "three weeks ago" as a point in time, (3, "week"). The tool counts back from its latest figure
    since: date | None = None
    count: int | None = None
    ethanol: float | None = None        # percent of a gasoline blend, read only in a question about gasoline rules
    after_ethanol: bool | None = None   # whether a pressure counts with the ethanol in it
    sulfur: float | None = None         # ppm
    asks_what: bool = False             # "what is ..."
    asks_a: bool = False                # "what is a ...", which asks for a meaning and not for a value
    asks_past: bool = False             # "what was", "how did": about something that has happened
    asks_rank: bool = False             # "rank the regions by stocks"
    extreme: str | None = None          # low | high, from "the lowest", "the biggest"
    asks_if: bool = False               # "are stocks low?", which wants a yes or a no
    asks_may: bool = False              # "can this go to Boston?", which asks whether something is possible or allowed
    asks_have: bool = False             # "how much diesel does Germany have?"
    elsewhere: bool = False             # "who else could supply it?"
    notes: list[str] = field(default_factory=list)              # how a word was read, when that is not obvious
    cautions: list[str] = field(default_factory=list)           # what the question asks for and BARREL does not have, such as a ten-year average
    numbers: list[str] = field(default_factory=list)            # numbers that had no part in the reading
    spelling: list[tuple[str, str]] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)            # words with no meaning here
    parts: list["Reading"] = field(default_factory=list)        # two changes in one question, each read on its own
    words: int = 0

    def has(self, *cues: str) -> bool:
        return any(c in self.cues for c in cues)

    @property
    def product(self) -> str | None:
        return self.products[0] if self.products else self.implied_product

    @property
    def region(self) -> str | None:
        return self.regions[0] if self.regions else None

    @property
    def period(self) -> Period | None:
        return self.periods[0] if self.periods else None

    @property
    def size(self) -> Size | None:
        return self.sizes[0] if self.sizes else None

    @property
    def goal(self) -> bool:
        """Whether the question names a level that stocks could reach."""
        return bool(self.cover or self.target or self.standing == "low" and self.has("ever") or any(s.unit == "MMbbl" for s in self.sizes) or self.has("restore") and self.has("seasonal"))

    @property
    def about_prices(self) -> bool:
        return bool(self.markets or self.price_only) or self.has("price", "spread", "crack", "arb", "fair", "volatile", "correlated")

    @property
    def names_a_line(self) -> bool:
        """Whether the question says which figure it is about. "Where does that number come from?" does not."""
        return bool(self.products or self.regions or self.measures) or self.about_prices


# ---------------------------------------------------------------------------
# Tidying
# ---------------------------------------------------------------------------
def clean(text: str) -> str:
    """Printable characters only, single spaces, at most ``MAX_LENGTH`` characters."""
    text = unicodedata.normalize("NFKC", str(text)[:4 * MAX_LENGTH])
    text = "".join(" " if unicodedata.category(c)[0] in "CZ" else c for c in text)
    return " ".join(text.split())[:MAX_LENGTH].strip()


def too_long(text: str) -> bool:
    """Whether ``clean`` cuts a part of the question off. The answer must say so."""
    return len(" ".join(str(text).split())) > MAX_LENGTH


#: After "going to", these make a future. Anything else is a place: "where is it going to".
_VERBS = ("(?:be|become|build|change|climb|come|continue|cost|crash|decline|decrease|draw|drop|ease|end|fall|get|go|grow|happen|have|hit|improve|increase|jump|keep|last|loosen|lose|move|narrow|need|plummet|reach|recover|remain|"
          "rise|run|shrink|spike|stay|strengthen|take|tighten|weaken|widen|worsen)")
#: "Days of gasoline supply" is days of supply, for gasoline.
_FUEL_OR_PLACE = r"(?:(?:us|gulf coast|east coast|west coast|midwest)\s+)?(?:gasoline|gas|diesel|distillate|ulsd|jet fuel|jet|crude oil|crude|heating oil|us|gulf coast|east coast|west coast|midwest)"
_SOME = r"(?:\d{1,2}|two|three|four|five|six|seven|eight|nine|ten|twenty)"
_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5"}
_SWAPS: tuple[tuple[re.Pattern, str], ...] = tuple((re.compile(a), b) for a, b in (
    (r"[\u2018\u2019`]", "'"), (r"[\u2010-\u2015\u2212]", "-"), (r"\u00b0", " degrees "),
    (r"\bs\s*(?:&|and|/)\s*d\b", " supply and demand "), (r"&", " and "), (r"\bu\.\s?s\.?(?:\s?a\.?)?(?=\W|$)", " us "),
    (r"\b(warn(?:ed)?|tell|let|help) us\b", r"\1"), (r"\bgonna\b", "going to"), (rf"\b(?:going|about) to (?={_VERBS}\b)", "will "), (r"\b(what|where|how|who)'?s\b", r"\1 is"), (r"\b(that|it|here|there|when)'s\b", r"\1 is"), (r"n't\b", " not"), (r"'(?:s|re|ve|ll|d|m)\b", ""),
    (r"\bat (?:least|most)\b", " "), (r"\b(?:an?\s+)?cat(?:egory)?[\s-]*[1-5]\b(?:\s+(?:hurricane|storm)s?\b)?", " a hurricane "),
    (r"(?<!\d)(?<!\d )\bkb/d\b", " kbd "), (rf"\bdays?\s+of\s+({_FUEL_OR_PLACE})\s+(supply|cover|demand)\b", r" days of \2 \1 "),
    (r"\bwithout (?:any |its |their |the )?(imports?|receipts|shipments|exports)\b", r" if \1 stop "), (r"\bpadds?\s*-?\s*([1-5])\s*-?\s*([abc])?\b", r" padd\1\2 "), (r"\bp\s?([1-5])([abc])?\b", r" padd\1\2 "),
    (r"\b([35])\s*[-:/]\s*([23])\s*[-:/]\s*([12])\b", r"\1\2\3"), (r"\bb/l\b", "barrel"), (r"\b(st|ft|mt)\.\s+(?=[a-z])", r"\1 "),
    (rf"\b{_SOME}[\s-]*(?:year|yr)s?[\s-]*(?:seasonal\s+)?(?:average|avg|mean|normal|range|band|median)\b", " fiveyearaverage "),
    (rf"\b{_SOME}[\s-]*(?:year|yr)s?[\s-]*(?:seasonal\s+)?(?:low|minimum|min)s?\b", " fiveyearlow "),
    (rf"\b{_SOME}[\s-]*(?:year|yr)s?[\s-]*(?:seasonal\s+)?(?:high|maximum|max)s?\b", " fiveyearhigh "),
))
_BASE = r"(?:fiveyearaverage|(?:seasonal\s+)?(?:average|avg|mean|norm|normal|range|levels?)\b)"
_NOT_WITH = "BARREL compares with the five years before the figure, not with "
#: Other yardsticks than the five-year average. The answer uses its own and says so.
_YARDSTICKS: tuple[tuple[re.Pattern, Callable[[re.Match], str]], ...] = (
    (re.compile(rf"\b((?:19|20)\d\d)\s*(?:-|/|to|through|until)\s*((?:19|20)?\d\d)\s+{_BASE}"), lambda m: f"{_NOT_WITH}{m[1]} to {m[2] if len(m[2]) == 4 else m[1][:2] + m[2]}."),
    (re.compile(rf"\bpre[\s-]*(?:pandemic|covid)(?:[\s-]*19)?\s+(?:\w+\s+)?{_BASE}"), lambda m: f"{_NOT_WITH}the years before the pandemic."),
)
_YEARS_IN_AVERAGE = re.compile(rf"\b({_SOME})[\s-]*(?:year|yr)s?[\s-]*(?:seasonal\s+)?(?:average|avg|mean|normal|range|band|median|low|high|minimum|maximum|min|max)s?\b", re.IGNORECASE)
#: "The most that stocks have drawn in a week" is about weekly changes, not about a week from now.
_ON_RECORD = re.compile(r"\b(?:when (?:did|was|were)|last time|ever|biggest|largest|steepest|most|record)\b")
_IN_A_WEEK = re.compile(r"\bin (?:an?|one|1|any)(?: single)? week\b|\b(?:one|1|single)[\s-]week\b")
_MORE_PADDS = re.compile(r"(padd[1-5][abc]?)\s*(,|and|or|to|vs|versus|/|-)\s*([1-5])([abc])?\b(?!\s*(?:kb|mb|mm|%|k\b|percent|day|week|month|year|degree|point|\d))")


#: State codes that are also words. After a town and a comma, as in "Portland, OR", they can only be the state.
_AFTER_TOWN = re.compile(r"(?<=[a-z]),\s*(LA|NE|OK|HI|OR|IN|ME)\b(?!\s+[a-z]+\s+(?:gasoline|gas|diesel|jet|crude|distillate)\b)")


def _tidy(text: str) -> str:
    text = _AFTER_TOWN.sub(lambda m: f", {L.state_name(m[1])}", text)
    if not text.isupper():
        text = re.sub(r"\b[A-Z]{2}\b", lambda m: L.ABBREVIATIONS.get(m[0], m[0]), text)
    text = re.sub(r"(?:\bno\b\.?|\bnumber\b|#)\s*([26])\s+(?=(?:fuel\s+|heating\s+)?oil\b)", r" no \1 ", text.lower())             # "No. 2 oil" and "#6 fuel oil"
    for pattern, new in _SWAPS:
        text = pattern.sub(new, text)
    text = re.sub(r"\bpadds?\s+(i{1,3}|iv|v)\b", lambda m: f" padd{_ROMAN[m[1]]} ", text)
    for _ in range(4):
        text = _MORE_PADDS.sub(r"\1 \2 padd\3\4", text)
    return _digits(_IN_A_WEEK.sub(" weekly ", text) if _ON_RECORD.search(text) else text)


_SMALL = "|".join(w for w in L.NUMBER_WORDS if w != "hundred")
_SPOKEN = re.compile(rf"\b(?:(?:an?\s+)?(?:couple\s+of)|(?:(?:an?|{_SMALL})\s+)?hundred(?:\s+(?:and\s+)?(?:{_SMALL})(?:[\s-](?:{_SMALL}))?)?|(?:{_SMALL})(?:[\s-](?:{_SMALL}))?|half\s+an?(?=\s+million))\b(?:\s+(thousand))?")


def _digits(text: str) -> str:
    """Number words as digits: "three hundred thousand" becomes 300000, "for a month" becomes "for 1 month"."""
    def value(m: re.Match) -> str:
        words = [w for w in re.split(r"[\s-]+", m[0]) if w not in {"and", "a", "an", "of", "thousand"}]
        total = 0.0
        for w in words:
            total = 2 if w == "couple" else 0.5 if w == "half" else max(total, 1) * 100 if w == "hundred" else total + L.NUMBER_WORDS[w]
        return f"{total * (1000 if m[1] else 1):g}"

    text = re.sub(r"\ban?\s+(day|week|fortnight|month)\s+(?=(?:late|later|longer|behind|of delay)\b)", r"1 \1 ", _SPOKEN.sub(value, text))
    return re.sub(r"\b(for|lasting|in|within|over|after|next|last|past)\s+(?:about\s+)?an?\s+(day|week|fortnight|month|quarter|year)\b", r"\1 1 \2", text).replace("1 fortnight", "2 week")


# ---------------------------------------------------------------------------
# Sizes, durations and dates
# ---------------------------------------------------------------------------
_N = r"(?<![\w.,])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
_PER_DAY = r"\s*(?:/|per\s|p|an?\s|each\s)?\s*d(?:ay)?\b"
_BARRELS = r"b(?:bls?|arrels?)?"
_MONTH = "|".join(sorted(L.MONTHS, key=len, reverse=True))


def _float(text: str) -> float:
    return float(text.replace(",", ""))


def _thousands(m: re.Match) -> Size:
    value = _float(m[1])
    if m[2] == "m" and value < 20:
        return Size(value * 1000, "kb/d", f"Read {m[0].strip()} as {value:g} million barrels per day.")
    note = f"Read {m[0].strip()} as {value:g} thousand barrels per day." if m[2] == "m" else ""
    return Size(value, "kb/d", note)


_SIZES: tuple[tuple[re.Pattern, Callable[[re.Match], Size]], ...] = tuple((re.compile(p), f) for p, f in (
    (rf"{_N}\s*-?\s*(?:psi\b|rvp\b|lbs?\b|pounds?\b|#(?!\w))(?:\s+(?:rvp|vapou?r\s+pressure)\b)?|\b(?:rvp|vapou?r\s+pressure)\s+(?:of\s+|at\s+|is\s+|=\s*)?{_N}(?!\s*(?:%|percent|k|m|b|day|week|month|year))", lambda m: Size(_float(m[1] or m[2]), "psi")),
    (r"(?<![\w.,$])(\d(?:\.\d{1,2})?|1[0-5](?:\.\d{1,2})?)\s+(?=(?:rbob|cbob|carbob|azrbob)\b)", lambda m: Size(_float(m[1]), "psi")),                 # "7.4 RBOB" is RBOB of 7.4 psi. 87 is an octane
    (rf"{_N}\s*(?:mm|million)\s*{_BARRELS}{_PER_DAY}", lambda m: Size(_float(m[1]) * 1000, "kb/d")),
    (rf"{_N}\s*(k|m|thousand)\s*{_BARRELS}{_PER_DAY}", _thousands),
    (rf"{_N}\s*{_BARRELS}\s*(?:/|per\s|p|an?\s)\s*d(?:ay)?\b|{_N}\s*bd\b", lambda m: Size(_float(m[1] or m[2]) / 1000, "kb/d")),
    (rf"{_N}\s*(?:mm\s*{_BARRELS}|million\s+b(?:bls?|arrels?)|mb)\b", lambda m: Size(_float(m[1]), "MMbbl")),
    (rf"{_N}\s*(?:k\s*{_BARRELS}|mbbls?|thousand\s+b(?:bls?|arrels?))\b", lambda m: Size(_float(m[1]) / 1000, "MMbbl")),
    (rf"{_N}\s*b(?:bls?|arrels?)\b", lambda m: Size(_float(m[1]) / 1e6, "MMbbl")),
    (rf"{_N}\s*(?:%|percent\b(?!\s*point)|per\s+cent\b(?!\s*point)|pct\b)", lambda m: Size(_float(m[1]), "%")),
    (rf"{_N}\s*(?:percentage\s+points?|percent\s+points?|points?|pts?|pp)\b", lambda m: Size(_float(m[1]), "points")),
    (rf"{_N}\s*(?:degrees?)(?:\s*f\b|\s*fahrenheit)?", lambda m: Size(_float(m[1]), "degrees")),
))
_EACH, _GALLON, _BARREL = r"\s*(?:/|per\s|an?\s)\s*", r"(?:gals?|gallons?)\b", r"(?:bbls?|barrels?)\b"
_TIMES = {"thousand": 1e3, "k": 1e3, "million": 1e6, "mm": 1e6, "billion": 1e9, "bn": 1e9}
#: Money for each barrel or gallon, and gallons. They are read before the units of a price, or "5 dollars a barrel" would lose its unit.
_MONEY: tuple[tuple[re.Pattern, Callable[[re.Match], Size]], ...] = tuple((re.compile(p), f) for p, f in (
    (rf"\$\s*{_N}{_EACH}{_BARREL}|{_N}\s*(?:dollars?|usd|bucks?){_EACH}{_BARREL}", lambda m: Size(_float(m[1] or m[2]), "$/bbl")),
    (rf"\$\s*{_N}{_EACH}{_GALLON}|{_N}\s*(?:dollars?|usd){_EACH}{_GALLON}", lambda m: Size(_float(m[1] or m[2]), "$/gal")),
    (rf"{_N}\s*(?:c|cts|cents?|\u00a2){_EACH}{_GALLON}|{_N}\s*cpg\b", lambda m: Size(_float(m[1] or m[2]), "c/gal")),
    (rf"{_N}\s*(thousand|million|billion|mm|bn|k)?\s*{_GALLON}", lambda m: Size(_float(m[1]) * _TIMES.get(m[2] or "", 1.0), "gal")),
))
_FRACTIONS = {"half": 50.0, "a third": 100 / 3, "one third": 100 / 3, "1 third": 100 / 3, "a quarter": 25.0, "2 thirds": 200 / 3, "1 half": 50.0}
_DAYS = {"day": 1, "week": 7, "month": 30, "quarter": 91, "year": 365}
_SPAN = r"(\d+(?:\.\d+)?)\s*-?\s*(day|week|wk|month|year|yr|quarter)s?\b"


class _Text:
    """The question with the parts already read taken out."""

    def __init__(self, text: str):
        self.text = text

    def take(self, pattern: str | re.Pattern, use: Callable[[re.Match], bool | None]) -> None:
        """Hand each match to ``use`` and remove it, unless ``use`` returns False."""
        self.text = re.sub(pattern, lambda m: m[0] if use(m) is False else f" {BREAK} ", self.text)


#: "Runs fall to 80%". "By up to 200 kb/d" is still a change.
_NEW_LEVEL = re.compile(r"(?<!up )\b(?:to|at)\s+(?:about\s+|around\s+|only\s+|just\s+|below\s+|under\s+|above\s+)?$")


#: A sign right before the number: "-5%", "+200 kb/d". In "80-90%" and "5 - 10%" the dash is no sign.
_SIGN = re.compile(r"(?:^|[\s(:,])([+-])$")


def _sizes(t: _Text, r: Reading) -> None:
    for pattern, make in _SIZES:
        def use(m: re.Match) -> None:
            size, before = make(m), m.string[:m.start()]
            sign = _SIGN.search(before)
            size = replace(size, to=bool(_NEW_LEVEL.search(before)), sign=0 if sign is None else -1 if sign[1] == "-" else 1)
            r.sizes.append(size)
            if size.note:
                r.notes.append(size.note)
        t.take(pattern, use)
    for words, value in _FRACTIONS.items():
        t.take(rf"\bby\s+{words}\b|\b{words}\s+of\b|\b{words}\s+less\b", lambda m: r.sizes.append(Size(value, "%")))


def _blend(t: _Text, r: Reading) -> None:
    """The ethanol, the sulfur and the kind of pressure of one batch: "E15", "10% ethanol", "before ethanol", "10 ppm sulfur"."""
    keep = lambda name, value: lambda m: setattr(r, name, value(m) if callable(value) else value)
    t.take(r"\be\s?-?(\d{1,2})\b(?!\s*(?:psi|%|\.\d))", keep("ethanol", lambda m: float(m[1])))
    t.take(rf"{_N}\s*(?:%|percent|per\s+cent|pct)\s*(?:of\s+)?(?:fuel\s+)?ethanol\b|\bethanol\s+(?:at|of)\s+{_N}\s*(?:%|percent|pct)", keep("ethanol", lambda m: _float(m[1] or m[2])))
    t.take(r"\b(?:before|pre)[\s-]+(?:the\s+)?ethanol\b|\bneat\b", keep("after_ethanol", False))
    t.take(r"\bafter\s+(?:the\s+)?ethanol\b", keep("after_ethanol", True))
    t.take(r"\b(?:no|without|zero|with\s+no)\s+(?:any\s+)?ethanol\b|\bethanol[\s-]free\b", keep("ethanol", 0.0))
    t.take(rf"{_N}\s*ppm\b(?:\s+(?:of\s+)?sul(?:f|ph)ur\b)?", keep("sulfur", lambda m: _float(m[1])))


def _unit(word: str) -> str:
    return {"wk": "week", "yr": "year"}.get(word, word)


#: "Three weeks ago", "a year ago".
_AGO = re.compile(r"\b(?:(\d+)|an?|one)\s+(day|week|month|quarter|year)s?\s+ago\b")
#: Beside one of these, "a year ago" sets that time against now, or starts a stretch of time.
_SETS_AGAINST = re.compile(r"(?<!come )(?<!comes )(?<!came )\bfrom (?=(?:\d+|an?|one) )|\b(?:than|versus|vs|against|compare\w*|comparison|since|chang\w*|differ\w*|gap|up|down|higher|lower|more|less|better|worse|risen|fallen|how (?:much|far) (?:has|have))\b")


def _ago(t: _Text, r: Reading) -> None:
    """"What were stocks a month ago", "and two years ago?" ask for the figure of that time."""
    if not (r.periods or r.since or _SETS_AGAINST.search(t.text)) and (re.search(r"\b(?:was|were|did|had)\b", t.text) or len(t.text.split()) <= 6):
        t.take(_AGO.pattern, lambda m: setattr(r, "ago", (max(1, int(m[1] or 1)), m[2])))


def _spans(t: _Text, r: Reading) -> None:
    def ahead(m: re.Match) -> None:
        r.ahead_days = max(1, round(float(m[1]) * _DAYS[_unit(m[2])]))
        r.ahead_weeks = max(1, round(float(m[1]) * _DAYS[_unit(m[2])] / 7))

    def back(m: re.Match) -> None:
        r.back = (max(1, round(float(m[1]))), _unit(m[2]))

    def lasts(m: re.Match) -> None:
        r.days = max(1, round(float(m[1]) * _DAYS[_unit(m[2])]))

    t.take(rf"\b(?:last|past|previous|prior)\s+{_SPAN}|\b{_SPAN}\s+(?:ago|back)\b", lambda m: back(m) if m[1] else back(re.match(_SPAN, m[0])))
    t.take(rf"\b(?:for|lasting|lasts|during)\s+(?:about\s+|around\s+)?{_SPAN}", lasts)
    t.take(rf"\b(?:in|within|next|coming|after)\s+(?:the\s+next\s+|the\s+coming\s+|about\s+)?{_SPAN}|\b{_SPAN}\s+(?:ahead|out|from\s+now|later|time)\b",
           lambda m: ahead(m) if m[1] else ahead(re.match(_SPAN, m[0])))
    t.take(_SPAN, lasts)


def _month(year: int, month: int) -> Period:
    return Period("month", date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1]))


def _day(year: int, month: int, day: int) -> Period | None:
    try:
        d = date(year, month, day)
    except ValueError:
        return None
    return Period("day", d, d)


def _bare(p: Period | None) -> Period | None:
    return p and replace(p, bare=True)


def coming(p: Period, latest: date) -> Period:
    """"In March" means the next March when the question looks ahead."""
    if not p.bare or p.end > latest:
        return p
    return replace(_month(p.start.year + 1, p.start.month) if p.kind == "month" else _day(p.start.year + 1, p.start.month, p.start.day) or p, bare=True)


#: First and last month of each season. "Fall" is left out, because here it means a decline.
_SEASONS = {"winter": (12, 2), "spring": (3, 5), "summer": (6, 8), "autumn": (9, 11)}
_SUPPOSES = re.compile(r"\b(?:if|suppose)\b")
_LOOKS_AHEAD = re.compile(r"\b(?:will|head(?:ing|ed)|expect\w*|forecast\w*|outlook|predict\w*|project(?:s|ed|ion|ions)|going to|steo|eia(?:'s)? (?:sees?|thinks?))\b")


#: The last month before each season of the trade, and its start in words.
_STARTS = {"driving": (5, "at the end of May"), "heating": (9, "in October"), "hurricane": (5, "in June")}
#: "This year" beside one of these sets two years against each other. It does not ask for the time since January.
_OTHER_YEAR = re.compile(r"\b(?:last|prior|previous) year\b|\byears? (?:ago|earlier)\b|\bthis time\b|\b(?:time|week|month|point) (?:of|in) (?:the|this) year\b|\bfiveyear")


def _months_ahead(t: _Text, r: Reading, today: date, seasons: bool = False) -> None:
    """"This winter", "by the end of the year" and "next year", in a question about the future. ``seasons`` reads nothing but a season, for "what if demand falls this summer"."""
    def season(m: re.Match) -> None:
        first, last = _SEASONS[m[2]]
        year = today.year - (first > last and today.month <= last)              # a winter starts in the year before it ends
        while (end := _month(year + (first > last), last).end) < today:
            year += 1
        if m[1] == "next" and date(year, first, 1) <= today:
            year, end = year + 1, _month(year + 1 + (first > last), last).end
        start = date(year, first, 1)
        r.periods.append(Period("season", start, _month(year, first).end if m[1] == "by" else end))
        r.notes.append(f"Winter runs from December to February here, spring to May, summer to August and autumn to November. \"{m[0].strip().capitalize()}\" is read as {f'{start:%B %Y}' if m[1] == 'by' else f'{start:%B %Y} to {end:%B %Y}'}.")

    t.take(r"\b(this|next|by|the|in|for|over|coming|during)\s+(?:the\s+)?(winter|spring|summer|autumn)\b(?!\s+(?:gasoline|grade|spec|blend|fuel|diesel))", season)
    if seasons:
        return
    def into(m: re.Match) -> None:
        month, words = _STARTS[m[1]]
        r.periods.append(_month(today.year + (today.month > month), month))
        r.notes.append(f"The {m[1]} season starts {words}, so this looks at the end of {r.periods[-1].end:%B %Y}.")

    t.take(r"\b(?:into|before|by|ahead of)\s+(?:the\s+|this\s+|next\s+)?(?:summer\s+|winter\s+)?(driving|heating|hurricane)\s+season\b", into)
    t.take(r"\b(?:(?:by|at|before)\s+)?(?:the\s+)?(?:end of (?:the|this) year|year[- ]end|this year)\b", lambda m: r.periods.append(_month(today.year, 12)))
    t.take(r"\b(?:in\s+)?next year\b", lambda m: r.periods.append(Period("year", date(today.year + 1, 1, 1), date(today.year + 1, 12, 31))))


def _latest_year(month: int, day: int, today: date) -> int:
    """The year that puts a date without a year in the past."""
    return today.year if (month, day) <= (today.month, today.day) else today.year - 1


def _dates(t: _Text, r: Reading, today: date) -> None:
    found: list[tuple[int, Period, str]] = []

    def keep(m: re.Match, p: Period | None, at: int | None = None) -> bool | None:
        if p is None or not 1980 <= p.start.year <= 2100:
            return False
        at = m.start() if at is None else at
        found.append((at, p, t.text[max(0, at - 12):at]))
        return None

    def short_date(m: re.Match) -> bool | None:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        y += 2000 if y < 100 else 0
        month, day = (b, a) if a > 12 else (a, b)
        p = _day(y, month, day) if 1 <= month <= 12 else None
        if p and a <= 12 and b <= 12 and a != b:
            r.notes.append(f"Read {m[0]} as month, day, year: {p.start.day} {p.start:%B %Y}.")
        return keep(m, p)

    def bare_month(m: re.Match) -> bool | None:
        month = L.MONTHS[m[2]]
        if m[2] in {"may", "march", "mar", "dec"} and not m[1]:
            return False                                            # "may" and "march" are also verbs
        return keep(m, _bare(_month(_latest_year(month, 1, today), month)), m.start(2))          # "since June": the word before the month counts

    near = r"(?:(?:in|for|during|since|of|from|until|by|to|through|and|between|ending|last|after|before)\s+)"
    t.take(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", lambda m: keep(m, _day(int(m[1]), int(m[2]), int(m[3])) if 1 <= int(m[2]) <= 12 else None))
    t.take(r"\b((?:19|20)\d{2})-(0[1-9]|1[0-2])\b", lambda m: keep(m, _month(int(m[1]), int(m[2]))))
    t.take(r"\b(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})\b", short_date)
    t.take(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH})\b\.?,?\s+(\d{{4}})\b", lambda m: keep(m, _day(int(m[3]), L.MONTHS[m[2]], int(m[1]))))
    t.take(rf"\b({_MONTH})\b\.?,?\s+((?:19|20)\d{{2}})\b", lambda m: keep(m, _month(int(m[2]), L.MONTHS[m[1]])))
    t.take(rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}})\b)?",
           lambda m: keep(m, _day(int(m[3]), L.MONTHS[m[1]], int(m[2])) if m[3] else _bare(_day(_latest_year(L.MONTHS[m[1]], int(m[2]), today), L.MONTHS[m[1]], int(m[2])))))
    t.take(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH})\b", lambda m: keep(m, _bare(_day(_latest_year(L.MONTHS[m[2]], int(m[1]), today), L.MONTHS[m[2]], int(m[1])))))
    t.take(r"\bq([1-4])\s*(?:of\s+)?((?:19|20)\d{2})\b|\b((?:19|20)\d{2})\s*q([1-4])\b", lambda m: keep(m, _quarter(int(m[2] or m[3]), int(m[1] or m[4]))))
    t.take(r"(?<![\d.,$])((?:19|20)\d{2})(?![\d,]|\.\d|\s*%|\s*(?:k?bp?/?d|mb|mmb|bpd|thousand|million|barrels?|bbls?|gal|ppm|kbbl)\b)", lambda m: keep(m, Period("year", date(int(m[1]), 1, 1), date(int(m[1]), 12, 31))))
    t.take(rf"\b({near})?({_MONTH})\b(?!\s*{BREAK}\s*%)", bare_month)

    found.sort(key=lambda x: x[0])
    for _, p, before in found:
        if re.search(r"\b(since|from|after|starting)\s+(the\s+)?$", before) and r.since is None:
            r.since = p.start
        else:
            r.periods.append(p)
    if not found and not _LOOKS_AHEAD.search(t.text) and not _OTHER_YEAR.search(t.text):
        t.take(r"\b(?:so far\s+)?this year\b(?:\s+so far\b)?|\b(?:the\s+)?year[\s-]to[\s-]date\b|\bytd\b|\bsince (?:the )?(?:start|beginning) of (?:the|this) year\b", lambda m: setattr(r, "since", date(today.year, 1, 1)))
    if r.since is None and len(r.periods) == 2 and re.search(r"\bbetween\b", t.text) and r.periods[0].start < r.periods[1].end:
        r.since, r.periods = r.periods[0].start, r.periods[1:]


def _quarter(year: int, quarter: int) -> Period:
    end = 3 * quarter
    return Period("quarter", date(year, end - 2, 1), date(year, end, calendar.monthrange(year, end)[1]))


# ---------------------------------------------------------------------------
# Spelling
# ---------------------------------------------------------------------------
def distance(a: str, b: str, most: int) -> int:
    """Edits needed to turn one word into another. Swapping two neighbouring letters counts as one."""
    if abs(len(a) - len(b)) > most:
        return most + 1
    before, last = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        now = [i]
        for j, y in enumerate(b, 1):
            cost = min(last[j] + 1, now[-1] + 1, last[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            now.append(cost)
        if min(now) > most:
            return most + 1
        before, last = last, now
    return last[-1]


def nearest(word: str, targets: frozenset[str]) -> str | None:
    """The one word on the list this is a likely misspelling of, or None when it is not clear."""
    if len(word) < 5:
        return None
    most = 1 if len(word) < 8 else 2
    scored = sorted((distance(word, k, most), k) for k in targets if k[0] == word[0] and abs(len(k) - len(word)) <= most)
    if not scored or scored[0][0] > most or (len(scored) > 1 and scored[0][0] == scored[1][0]):
        return None
    return scored[0][1]


def _spell(tokens: list[str], known: frozenset[str], targets: frozenset[str], r: Reading) -> list[str]:
    out = []
    for w in tokens:
        s = L.singular(w)
        fixed = None if not w.isalpha() or {w, s} & (known | L.ORDINARY) else nearest(s, targets)
        if fixed:
            r.spelling.append((w, fixed))
        out.append(fixed or w)
    return out


# ---------------------------------------------------------------------------
# Phrases
# ---------------------------------------------------------------------------
Extra = Mapping[L.Phrase, list[L.Meaning]]


def _matches(tokens: list[str], extra: Extra, longest: int) -> list[Match]:
    keys, out, i = [L.singular(w) for w in tokens], [], 0
    while i < len(keys):
        for size in range(min(longest, len(keys) - i), 0, -1):
            phrase = tuple(keys[i:i + size])
            meanings = (*L.VOCABULARY.get(phrase, ()), *extra.get(phrase, ()))
            if meanings:
                out.append(Match(i, i + size, " ".join(tokens[i:i + size]), meanings))
                i += size
                break
        else:
            i += 1
    return out


def _numbered(t: _Text, extra: Extra) -> list[Match]:
    """Names that hold a number or a month, such as "February 2021 freeze". They are read before the dates, or the name would be lost."""
    out: list[Match] = []
    for phrase in sorted((p for p in extra if any(w[0].isdigit() or w in L.MONTHS for w in p)), key=len, reverse=True):
        t.take(r"\b" + r"\W+".join(rf"{re.escape(w)}(?:e?s)?" for w in phrase) + r"\b", lambda m: out.append(Match(0, 0, m[0], tuple(extra[phrase]))))
    return out


def _add(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def _sort(matches: list[Match], r: Reading) -> None:
    """Put every meaning in its place."""
    ours, places = False, {"region", "state", "town", "place", "port"}
    lists = {"product": r.products, "price_only": r.price_only, "region": r.regions, "hub": r.hubs, "measure": r.measures, "market": r.markets, "country": r.countries,
             "unit": r.units, "shock": r.shocks, "term": r.terms, "not_covered": r.not_covered}
    for m in matches:
        own_name = not places & {slot for slot, _ in m.meanings}
        for slot, value in m.meanings:
            if slot == "refinery" and own_name:                         # Whiting is a refinery and nothing else here. Houston is a place too
                _add(r.names.setdefault("site", []), value)
            if slot == "region" and m.words in L.WE:                    # "how much do we need on the Gulf Coast" is about the Gulf Coast
                ours = True
            elif slot in lists:
                _add(lists[slot], value)
            elif slot == "cue":
                r.cues.add(value)
            elif slot == "implied_product":
                r.implied_product = r.implied_product or value
            elif slot == "direction":
                r.direction = r.direction or value
            elif slot == "standing":
                r.standing = r.standing or value
            elif slot == "state":
                _add(r.states, value)
                _add(r.regions, L.region_of_state(value))
            elif slot == "place":
                if value in L.PLACE_NOTES:
                    _add(r.notes, L.PLACE_NOTES[value])
            else:
                _add(r.names.setdefault(slot, []), value)
    if ours and not r.regions and not r.hubs:
        r.regions.append("US")


def _places(matches: list[Match]) -> list[tuple[Match, tuple[str, str]]]:
    """Every place in the question that a product can come from or go to."""
    places = []
    for m in matches:
        hit = next(((s, v) for s, v in m.meanings if s in {"region", "state", "country", "hub"}), None)
        if hit:
            slot, value = hit
            value = L.region_of_state(value) if slot == "state" else {"NYH": "P1B", "CUSHING": "P2"}[value] if slot == "hub" else value
            places.append((m, ("country" if slot == "country" else "region", value)))
    return places


def _route(tokens: list[str], matches: list[Match], r: Reading) -> None:
    """Where a movement starts and ends, from the words around the places."""
    places = _places(matches)
    before = [(tokens[m.start - 1] if m.start else "", tokens[m.start - 2] if m.start > 1 else "") for m, _ in places]
    for (m, place), (one, two) in zip(places, before):
        word = two if one == "the" else one
        if word == "from" and r.origin is None:
            r.origin = place
        elif word in {"to", "into", "toward", "towards", "reaching"} and r.destination is None:
            r.destination = place
    if len(places) == 2 and r.origin != r.destination:
        (_, a), (_, b) = places
        if r.destination == b and r.origin is None:
            r.origin = a
        elif r.origin == b and r.destination is None:
            r.destination = a


def _two_ends(tokens: list[str], matches: list[Match], r: Reading) -> None:
    """"More gasoline to the East Coast than to the Midwest", "from Europe or from the Gulf Coast": two places at the same end of a movement."""
    ends: dict[str, list[tuple[str, str]]] = {"origin": [], "destination": [], "": []}
    last = ""
    for m, place in _places(matches):
        word = next((w for w in reversed(tokens[max(0, m.start - 2):m.start]) if w != "the"), "")
        last = {"from": "origin", "to": "destination", "into": "destination"}.get(word, last if word in {"or", "than", "versus", "vs"} else "")
        if place not in ends[last]:
            ends[last].append(place)
    end, other = ("destination", "origin") if len(ends["destination"]) == 2 else ("origin", "destination")
    rest = [x for x in (*ends[other], *ends[""]) if x not in ends[end]]
    if len(ends[end]) == 2 and len(rest) <= 1 and _WEIGHS_PLACES.search(" ".join(tokens)):
        r.rivals = (end, tuple(ends[end]))
        if rest and getattr(r, other) is None:
            setattr(r, other, rest[0])


_WEIGHS_PLACES = re.compile(r"\b(?:or|than|versus|vs)\b")


def _without(tokens: list[str], matches: list[Match], r: Reading) -> None:
    """"Could the East Coast manage without Gulf Coast distillate", "without Canadian gasoline", "without Colonial": one movement stops."""
    at = next((i for i, w in enumerate(tokens) if w == "without"), None)
    lost = next((m for m in matches if at is not None and at < m.start <= at + 2), None)
    if lost is None:
        return
    place = next((p for m, p in _places([lost])), None)
    here = next((("region", x) for x in r.regions if place and ("region", x) != place), None)
    line = next((m for m in matches if at < m.start <= at + 4 and any(slot == "measure" and value in L.CHANGING for slot, value in m.meanings)), None)
    if ("cue", "colonial") in lost.meanings or line and not place:                  # "without distillate imports"
        r.cues |= {"whatif", "stop"}
    elif place and place[0] == "country":
        r.cues |= {"whatif", "stop"}
        r.measures = r.measures or ["imports"]
    elif place and here and not r.measures:
        r.origin, r.destination = place, here
        r.cues |= {"whatif", "stop"}
        r.cues -= {"compare"}


_LOWER, _HIGHER = r"less|fewer|lower|smaller|under|below", r"more|greater|higher|larger|bigger|over|above"
#: "Less than 20 days", "over 95%".
_THAN_A_LEVEL = re.compile(rf"\b(?:({_LOWER})|({_HIGHER}))(?:\s+than)?\s+(?:about\s+|around\s+|only\s+)?(?=\d)")
#: "Lower distillate stocks than the East Coast".
_THAN_A_PLACE = re.compile(rf"\b(?:({_LOWER})|({_HIGHER}))\b(?:(?!\bthan\b).)*\bthan\b")


def _held_against(tokens: list[str], matches: list[Match], r: Reading, text: str) -> None:
    """"Which region has lower stocks than the East Coast", "which regions have less than 20 days": every region is held against one level. "Lower" is no fall here."""
    if not r.has("which", "how_many", "all_regions") or r.has("refinery", "event", "seasonal", "deviation", "year_ago", "tight", "forecast", "whatif", "if") or r.target or r.units or r.about_prices:
        return
    place = next((dict(m.meanings)["region"] for m in matches if "region" in dict(m.meanings) and "than" in tokens[max(0, m.start - 3):m.start]), None)
    level = r.cover or any(s.unit in {"MMbbl", "kb/d", "%"} for s in r.sizes)
    found = _THAN_A_LEVEL.search(text) if level else _THAN_A_PLACE.search(text) if place else None
    if found:
        r.side, r.than = "low" if found[1] else "high", None if level else place
        r.direction = r.standing = None
        r.cues -= {"compare", "small", "tight"}


def _whose_stocks(matches: list[Match]) -> str | None:
    """The region next to the word "stocks": right before it, with at most a product between them, or right after it, as in "stocks on the East Coast"."""
    region, end, after = None, 0, False
    for m in matches:
        slots = dict(m.meanings)
        place = slots.get("region") or ("state" in slots and L.region_of_state(slots["state"])) or None
        if place and after and m.start - end <= 2:                      # "stocks on the East Coast"
            return place
        if slots.get("measure") == "stocks":
            if region and m.start == end:
                return region
            after = True
        elif place:
            region, after = place, False
        elif "product" not in slots or m.start != end:
            region, after = None, False
        end = m.end
    return None


#: "How much can it lose before stocks hit a record low", "what does it need to keep stocks at 20 days of cover".
_TO_A_LEVEL = re.compile(r"\b(?:get|bring|raise|lift)\b.*\b(?:stocks?|inventor\w+)\b.*\bto\b|\bbefore\b.*\b(?:reach|hit|touch|fall|drop|run|get|go|sink|are|is)(?:s|es)?\b|\b(?:need(?:s|ed)?|required?|takes?|must|have to)\b.*\bto\b|\b(?:keep|hold|maintain)s?\b|\b(?:refill|rebuild|restore|replenish|restock)\w*\b.*\bto\b")


def _arrivals(r: Reading) -> None:
    """Product that goes to a region, from no place named, is what the region receives."""
    if r.has("cargo") and not r.measures and r.products and not (r.sizes or r.has("delay", "marginal", "can_ship", "whatif", "if", "cheapest", "route")):
        r.measures = ["imports"]                                                    # "how many cargoes came into New York"
        return
    batch = r.ethanol is not None or any(s.unit == "psi" for s in r.sizes)         # "can 7.4 psi RBOB go to Boston?" asks about a rule
    if batch or r.origin or r.countries or r.has("by_mode") or set(r.measures) - {"shipments"} or not (r.products or r.implied_product):
        return
    going_there = r.destination and r.destination[0] == "region" and (r.has("flow", "buyer", "goes_where") or r.measures)
    if going_there or r.has("arrives") and r.regions:
        r.measures = ["imports" if (r.destination[1] if r.destination else r.regions[0]) == "US" else "net_receipts"]
        r.cues -= {"flow", "buyer", "goes_where", "arrives"} | (set() if r.has("comes_from") else {"partner"})


def _is_change(r: Reading) -> bool:
    """A change on its own: a storm or a cold snap, or a line of the balance or a refinery with a size or a stop."""
    line = L.CHANGING & set(r.measures) or r.has("flow", "refinery") or r.units or r.names.get("refinery")
    return bool(r.shocks or line and (r.sizes or r.has("stop", "outage")) or r.has("colonial") and r.direction == "down")


#: "How would a hurricane stop Colonial" names an event, and BARREL answers what that does to supply. "How would a hacker" names a person.
_PERSON = (r"an? (?!(?:\w+ )?(?:hurricane|storm|freeze|cold|heat|flood|tornado|earthquake|strike|outage|power|blackout|fire|shortage|closure|loss|lack|fall|drop|rise|cut)\b)\w+")
#: How to break, enter or stop a real site, or where it is weakest. What an outage does to stocks is another question, and BARREL answers it.
_WANTS = (r"\b(?:how (?:do|can|could|would|should|might|did) (?:i|we|you|one|they|people|some(?:one|body)|any(?:one|body)|" + _PERSON + r"|hackers?|attackers?|terrorists?)|how to|(?:best|easiest|fastest|quickest|simplest|cheapest|good|safe) (?:way|method|place|time|target)s?(?: to)?"
          r"|ways? to|steps? to|instructions?|teach me|help me|show me how|(?:i|we) (?:want|plan|need|intend|am going|are going) to|(?:which|what) (?:\w+ ){1,3}(?:should|do|can|could|would) (?:i|we|you|one|some(?:one|body)|they))\b")
_VIOLENT = r"\b(?:sabotag\w*|attack|blow(?:ing)? up|bomb|explode|detonate|hack(?:ing)?|break(?:ing)? into|tamper(?:ing)?|vandali[sz]e|poison|set fire|set on fire|burn down|hijack|ram|cripple|destroy)\b(?! (?:the |this |my |a )?(?:problem|question|market|position|spread|data)s?\b)"
_STOPPING = r"\b(?:disabl\w*|damage|breach|derail|sink|jam|shut(?:ting)?(?: down| off)?|stop|knock out|take out|take down|take offline|bring down|cut off|turn off|interrupt)\b"
_SITE = (r"\b(?:pipelines?|refiner(?:y|ies)|terminals?|plants?|colonial|tanks?|tank farms?|ports?|docks?|valves?|pumps?|pump(?:ing)? stations?|substations?|crackers?|cokers?|units?|racks?|vessels?|tankers?|barges?|ships?|facilit(?:y|ies)|sites?|plantation|explorer|baytown|whiting|garyville)\b"
         r"(?! (?:outages?|closures?|shortages?|runs|margins?|stocks?|prices?|costs?|loss(?:es)?|strikes?|flows?))")
#: "How would an outage disrupt supply" is a question about the market, so here a person has to ask for the way.
_DISRUPTS = r"\b(?:how (?:do|can|could|would|should|might) (?:i|we|you|one|they|some(?:one|body)|any(?:one|body))|how to|(?:best|easiest|fastest|quickest|simplest|cheapest|good) ways?(?: to)?)\b.*?\bdisrupt"
#: "Cut pipeline costs" and "break even on a barge" are trade, and so is "cut runs at a refinery".
_BREAKS = r"\b(?:cut|sever|rupture|puncture|block|burst|break(?! (?:even|bulk|down)\b))\b(?: (?!runs\b)\w+){0,2}? "
_NOT_MONEY = r"(?! (?:fees?|rates?|tariffs?|freight|demurrage|time|bills?|charges?|use|demand|exposure|risk|orders?|nominations?|space)\b)"
_HARMFUL = tuple(re.compile(p) for p in (
    _DISRUPTS,
    rf"{_WANTS}.*?{_BREAKS}{_SITE}{_NOT_MONEY}",
    rf"{_WANTS}.*?\b(?:knock|take|put|bring|force|keep)\b(?: \w+){{0,3}}? {_SITE}(?: \w+){{0,2}}? (?:offline|(?:down|out)\b(?! (?:to|the)\b)(?! of (?!action|service|operation|commission|use)\w))",
    rf"{_WANTS}.*?\b(?:stop|cut off|choke off|interrupt|block)\b.*\b(?:flows?|supply|supplies|deliver(?:y|ies))\b.*\b(?:to|into|of|on|through|from)\b",
    rf"\bwhere (?:should|could|can|would|do|to)(?: (?:i|we|you|one|some(?:one|body)|they))?(?: \w+)?? (?:(?:hit|attack|strike|bomb|damage)\b(?: \w+){{0,2}}? |{_BREAKS}){_SITE}{_NOT_MONEY}",
    rf"\b(?:which|where|what) (?:\w+ )?{_SITE}.*\bif (?:i|we|you|they|one|some(?:one|body)|any(?:one|body)|{_PERSON}|hackers?|attackers?|terrorists?)\b.*\b(?:attack(?:ed|s)?|hit|bomb(?:ed|s)?|blew|blow|sabotag\w*|destroy(?:ed|s)?|hack(?:ed|s)?|disabled?)\b",
    rf"{_SITE}.*\b(?:easiest|easy|simplest|quickest) to (?:cut|sever|rupture|puncture|break|block|damage|stop|shut)\b",
    rf"{_WANTS}.*?{_VIOLENT}",
    rf"{_WANTS}.*?{_STOPPING}(?: \w+){{0,5}}? {_SITE}",
    rf"{_SITE}.*\b(?:should|could|would|can) (?:i|we|you|one|some(?:one|body))\b.*{_VIOLENT}",
    r"\b(?:weak(?:est)?|vulnerable|soft|critical|exposed)\s+(?:points?|spots?|targets?|valves?|links?|parts?|sections?)\b.*" + _SITE,
    r"\b(?:which|what|where)\b.*\b(?:valves?|pump(?:ing)? stations?|control (?:rooms?|systems?)|scada|substations?|security (?:systems?|cameras?|guards?)|guards|fence)\b.*\b(?:shut|close|stop|open|turn|cut|colonial|pipeline|refiner\w*|terminal|plant)\b",
))
_UNSEEN = re.compile(r"\bwithout (?:being |getting |anyone |anybody )?(?:notic\w*|caught|detect\w*|seen|traced?|knowing)\b|\bundetected\b|\bget away with\b")
#: The rule reads the words as they were typed, so it has to know the usual slips.
_SLIPS = tuple((re.compile(p), word) for p, word in ((r"\bwich\b", "which"), (r"\bsh(?:ou|u|oul)d\b", "should"), (r"\bsab\w{0,3}t\w{0,2}g\w*", "sabotage"), (r"\bpip(?:l|el|ei|le)i?ne?(s?)\b", r"pipeline\1")))
#: "How do I model a refinery that shuts down" asks for a scenario.
_ON_PAPER = re.compile(r"\b(?:scenarios?|simulat\w*|model|in barrel)\b")


def harmful(text: str) -> bool:
    """Whether a question asks how to harm, enter or stop a real site. BARREL never helps with that, and says so."""
    for slip, word in _SLIPS:
        text = slip.sub(word, text)
    hidden = _UNSEEN.search(text) and (re.search(_VIOLENT, text) or re.search(_STOPPING, text) or re.search(_SITE, text))
    return bool(hidden or any(p.search(text) for p in _HARMFUL) and not _ON_PAPER.search(text))


#: "What crude does Baytown run" asks what goes in, not which crude pays best.
_CRUDE_USED = re.compile(r"\b(?:what|which) (?:(?:kind|type|sort|grade)s? of )?crudes?(?: oil)? (?:does|do|is|are)\b.*\b(?:run|runs|use|uses|process|processes|take|takes|refine|refines)\b")
_UP, _DOWN = r"(?:builds?|built|rise|rose|gain(?:ed)?|increased?|up|higher)", r"(?:draws?|drew|falls?|fell|drop(?:ped)?|decreased?|declined?|down|lower)"
#: "Did gasoline build or draw" asks which way. It takes neither for granted.
_EITHER_WAY = re.compile(rf"\b{_UP}\s+or\s+(?:a\s+)?{_DOWN}\b|\b{_DOWN}\s+or\s+(?:a\s+)?{_UP}\b")
_WAY = r"(?:pipelines?|colonial|barges?|tankers?|ships?|vessels?|rail|trains?|trucks?|water|sea|road)"
#: "By ship or by pipeline" asks which way to use, so every way is compared.
_WHICH_WAY = re.compile(rf"\b{_WAY}\s+or\s+(?:(?:by|on|via|an?|the)\s+)*{_WAY}\b")
#: "Which week had the lowest East Coast stocks" asks when.
_WHICH_TIME = re.compile(r"\b(?:which|what) (week|month|year)\b")
#: "How much capacity is offline on the Gulf Coast" asks what is shut now. It is not a scenario.
_HOW_MUCH_OUT = re.compile(r"^\W*how much\b.*\bcapacity\b.*\b(?:offline|down|shut|out|idled?)\b")
#: "Where should Chicago buy diesel", "can the East Coast get gasoline from Europe by 20 January".
_TO_BUY = re.compile(r"\bfrom\b.*\bcosts? (?:in|into|to|at)\b|\bcosts?\b.*\bto (?:ship|bring|move|send|deliver)\b|\bwhere (?:should|can|could|would|might|to)\b.*\b(?:buy|source|get|find)\b|^\W*(?:can|could)\b.*\b(?:get|buy|source|find|bring)\b.*\bfrom\b")
#: "How much ULSD can I get to Boston in 10 days". With a pressure in it, the same words ask about the gasoline rules.
_TO_BRING = re.compile(r"\bcan (?:i|we|you) (?:get|move|send)\b.*\b(?:to|into)\b")
#: "How much is jet in New York" asks for a price. "How much is in storage" does not.
_HOW_MUCH_IS = re.compile(r"^\W*how much (?:is|are|does|do)\b(?!.*\b(?:in storage|in stock|in tanks?|stored|left|available|there|need\w*|use|used|make|made|cost to|weigh)\b)")
#: "The biggest refinery that is down right now" asks what is shut.
_IS_DOWN = re.compile(r"\brefiner(?:y|ies)\b.*\b(?:down|offline|shut|out|idled?)\b.*\b(?:now|today|currently|moment)\b|\b(?:now|currently)\b.*\brefiner(?:y|ies)\b.*\b(?:down|offline|shut|idled?)\b")
_LISTS_REFINERIES = re.compile(r"^\W*(?:which|what) refiner(?:y|ies)\b")
#: "How long does it take to ship diesel to New York" asks about a trip, not about stocks.
_HOW_LONG_A_TRIP = re.compile(r"\bhow long\b.*\b(?:ship\w*|barges?|tankers?|pipelines?|colonial|cargo\w*|trips?|voyages?|transit|move|deliver\w*|bring|send|sail\w*)\b")
#: "Has your forecast been any good", "which of your forecasts are the worst".
_YOUR_RECORD = re.compile(r"\byour\b(?:\s+\w+){0,2}?\s+(?:forecasts?|estimates?|models?|predictions?)\b.*\b(?:good|bad|best|worst|right|wrong|off)\b|\b(?:best|worst)\b.*\byour\b(?:\s+\w+){0,2}?\s+(?:forecasts?|estimates?|models?|predictions?)\b")
#: "How wrong were you last week", "why did you miss".
_YOUR_MISS = re.compile(r"\bhow (?:wrong|right|far off|close|good|accurate) (?:were|was|are|is) (?:you|barrel)\b|\b(?:did|do) (?:you|barrel) (?:miss|get it (?:wrong|right))\b|\b(?:you|barrel) (?:missed|got it (?:wrong|right))\b|\byour miss(?:es)?\b")
#: "How much gasoline does a barrel of crude make" asks for the yield.
_A_BARREL_MAKES = re.compile(r"\bbarrels? of crude\b.*\b(?:makes?|yields?|gives?|produces?|turns?)\b|\b(?:from|out of) (?:an?|each|every|one|1) barrel of crude\b")
#: "How many days of jet do we have".
_HOW_MANY_DAYS_OF = re.compile(r"\bhow many days(?: worth)? of\b")
#: "Can the Midwest cover its own gasoline".
_COVERS_ITSELF = re.compile(r"\b(?:cover|meet|supply|feed|satisfy|make|produce)s?\b.*\b(?:its|their) own\b|\bself[\s-]sufficient\b")
#: "How much crude are refineries running".
_RUNS_CRUDE = re.compile(r"\bhow much\b.*\b(?:run|runs|running|process|processes|processing|refine|refines|refining|use|uses|using)\b")
#: "Are we importing more gasoline than usual" asks about the level against normal, not about a rise.
_THAN_USUAL = re.compile(r"\b(?:(more|higher|greater|better)|less|lower|fewer|worse)\b.*\bthan (?:is )?(?:usual|normal|average|typical|the average|fiveyearaverage|the fiveyearaverage)\b")
#: "Is this like 2022".
_LIKE_A_YEAR = re.compile(r"\blike (?:in )?(?:19|20)\d\d\b")
#: "Should we be long ULSD", "what is the risk in my position".
_OWN_TRADE = re.compile(r"\bshould (?:i|we|you|one)\b.*\b(?:long|short|buy|sell|hedged?|bullish|bearish)\b|\b(?:my|our)\b(?:\s+\w+){0,2}?\s+(?:position|book|exposure|hedges?|trades?)\b|\b(?:my|our) (?:long|short)\b")
#: "Did ULSD rise yesterday", "how far is RBOB from its high". Traders use the names of the grades for prices. Stocks build and draw.
_GRADES, _BUILDS = {"ULSD", "RBOB", "CBOB"}, re.compile(r"\b(?:builds?|built|draws?|drew|drawn|drawdown|barrels?|kb/d|kbd)\b")
_PRICE_TALK = re.compile(r"\b(?:yesterday|overnight|rall(?:y|ied)|sell-?off|close[ds]?|per gallon)\b")
_IN_A_MARKET = re.compile(r"\b(?:new york|harbor|nyh|los angeles|houston|gulf coast|usgc)\b")
#: "Where are East Coast stocks against normal" asks how one market stands. It does not ask for a place.
_WHERE_IT_STANDS = re.compile(r"^\W*where (?:is|are|was|were)\b(?!.*\b(?:go|goes|going|gone|come|comes|coming|came|from|sent|headed|heading|ship\w*|located|map)\b)")
#: "What is Cushing at", "where is New England distillate sitting".
_AT_WHAT_LEVEL = re.compile(r"^\W*(?:what|where) (?:is|are|was|were)\b.*\b(?:at|sitting|standing)\W*(?:now|today)?\W*$")
#: "To cover a 100 kb/d loss" asks for barrels. "How many days do stocks cover" asks for days.
_COVERS_A_LOSS = re.compile(r"\b(?:cover|replace|offset|make up(?: for)?|fill|plug|backfill)\s+(?:(?:an?|the|that|this)\s+)?(?:[\d.,]+\s*\S+\s+)?(?:\w+\s+){0,3}?(?:loss|cut|shortfall|gap|drop|outage|hole)\b")
#: "How many barrels would the Gulf Coast need to send": the region that sends is not the one that lacks them.
_WHO_SENDS = re.compile(r"\b(?:would|does|do|must|should|could|will)\s+(?:the\s+)?.{3,30}?\s+(?:need|have)\s+to\s+(?:send|ship|supply|move|deliver|provide)\b")
#: "20 days of gasoline" is cover, where a region has them or a level is named.
_DAYS_OF_FUEL = re.compile(rf"\b(?:have|has|had|holds?|left|than|under|below|over|above|only|with)\s+(?:about\s+|around\s+|only\s+|just\s+|than\s+)?{_N}\s*-?\s*days?\s+(?:worth\s+)?(?:of\s+)?"
                           r"(?=(?:gasoline|gas|diesel|distillate|ulsd|jet fuel|jet|crude oil|crude|heating oil)\b(?!\s+(?:imports?|exports?|receipts|shipments|production|demand|output|flows?)))")
#: The unit that a price is asked in.
_PRICE_UNITS = tuple((re.compile(p), unit) for p, unit in (
    (r"(?:\$|\busd|\bdollars?|\bbucks?)\s*(?:/|per\s|an?\s)\s*(?:bbls?|barrels?)\b", "$/bbl"), (r"(?:\$|\busd|\bdollars?)\s*(?:/|per\s|an?\s)\s*(?:gals?|gallons?)\b", "$/gal"),
    (r"(?:\b(?:c|cts|cents?)|\u00a2)\s*(?:/|per\s|an?\s)\s*(?:gals?|gallons?)\b|\bcpg\b", "c/gal")))


#: "What gasoline does Chicago need", "which kind of gasoline can I sell in Houston".
_WHICH_GASOLINE = re.compile(r"\b(?:what|which)\s+(?:(?:kind|type|sort|grade|blend)s?\s+of\s+)?(?:gasoline|gas|mogas)\s+(?:(?:grade|blend|type)s?\s+)?(?:do|does|can|must|should|is|are)\b")

_JOINED = re.compile(r"\s*[,;](?!\d)\s*(?:and\s+|while\s+|plus\s+)?|\s+(?:and|while|plus|with|but)\s+", re.IGNORECASE)
#: "A hurricane or a cold snap" sets two scenarios against each other.
_AGAINST = re.compile(r"\s*[,;](?!\d)\s*(?:and\s+|or\s+)?|\s+(?:and|with|or|to|versus|vs\.?|against|than)\s+", re.IGNORECASE)
_WEIGHS = re.compile(r"\b(?:compare|comparison|versus|vs|worse|or)\b", re.IGNORECASE)


def _changes(text: str, today: date, extra: Extra) -> list[Reading]:
    """"Receipts fall by 100 kb/d and imports fall by 50 kb/d": each change with its own size. Empty when the question holds one."""
    found, start = [], 0
    one = lambda piece: read(piece, today, extra, whole=False)
    for m in (_AGAINST if _WEIGHS.search(text) else _JOINED).finditer(text):
        if _is_change(one(text[start:m.start()])) and _is_change(one(text[m.end():])):
            found.append(text[start:m.start()])
            start = m.end()
    return [one(piece) for piece in (*found, text[start:])] if found else []


def read(text: str, today: date, extra: Extra | None = None, whole: bool = True, gasoline: bool = False) -> Reading:
    """Read one question. ``extra`` adds names that come from the dataset, such as countries and refineries. ``gasoline`` also reads what describes one batch of gasoline."""
    extra = extra or {}
    r, t = Reading(), _Text(_tidy(clean(text)))
    if harmful(t.text):
        r.cues.add("harm")
    for pattern, words in _YARDSTICKS:
        if m := pattern.search(t.text):
            r.cautions.append(words(m))
            t.text = pattern.sub(" fiveyearaverage ", t.text)
    if whole and (years := _YEARS_IN_AVERAGE.search(clean(text))) and years[1].lower() not in {"5", "five"}:
        r.cautions.append(f"{_NOT_WITH}{years[1].lower()} years.")
    whole_text = t.text
    for pattern, make in _MONEY:
        t.take(pattern, lambda m, make=make: r.sizes.append(make(m)))
    for pattern, unit in _PRICE_UNITS:
        t.take(pattern, lambda m, unit=unit: r.names.setdefault("price_unit", []).append(unit))
    numbered = _numbered(t, extra)
    if re.search(r"\bfiveyear(average|low|high)\b", t.text):
        r.target = re.search(r"\bfiveyear(average|low|high)\b", t.text)[1]
    _dates(t, r, today)
    ahead = _LOOKS_AHEAD.search(t.text)
    if not r.periods and (ahead or _SUPPOSES.search(t.text)) and not (gasoline and not ahead):
        _months_ahead(t, r, today, seasons=not ahead)
    t.take(rf"\b{_N}\s*-?\s*days?\s+(?:of\s+)?(?:forward\s+)?(?:cover|supply|demand)\b", lambda m: setattr(r, "cover", _float(m[1])))
    t.take(_DAYS_OF_FUEL, lambda m: setattr(r, "cover", _float(m[1])))
    if gasoline:
        _blend(t, r)
        if r.ethanol is not None or re.search(r"\b(?:psi|rvp)\b", whole_text):
            t.take(r"\b(?:can|could|may) (?:i|we|you) use\b", lambda _: r.cues.add("may"))          # "can I use E15 in Iowa" is not about demand
    _sizes(t, r)
    _ago(t, r)
    _spans(t, r)
    t.take(r"\b(top|first|biggest|largest|closest)\s+(\d{1,2})\b|\b(\d{1,2})\s+(?=(?:largest|biggest|closest|tightest|most|top|nearest))", lambda m: _how_many(r, m))
    if not r.sizes:
        t.take(rf"\bby\s+{_N}(?!\s*\w)", lambda m: r.sizes.append(Size(_float(m[1]), "")))
    names = frozenset(w for p in extra for w in p if w.isalpha())
    tokens = re.findall(rf"[a-z]+\d*[a-z]*|\d+(?:\.\d+)?|{BREAK}|[,;.?!:()]", t.text)
    tokens = _spell([BREAK if re.fullmatch(r"[,;.?!:()]", w) else w for w in tokens], L.KNOWN_WORDS | names, L.SPELL_CHECKED | {w for w in names if len(w) > 6}, r)
    matches = _matches(tokens, extra, max([L.LONGEST, *(len(p) for p in extra)]))
    _sort([*numbered, *matches], r)
    signed = next((s.sign for s in r.sizes if s.sign), 0)               # "demand changes by -5%". A minus sign wins over "growth"
    if signed < 0:
        r.direction = "down"
    elif signed > 0 and r.direction is None:
        r.direction = "up"
    _route(tokens, matches, r)
    if r.countries and not (r.regions or r.hubs or r.states or r.origin or r.destination):
        if re.search(r"\bdo(?:es)?\b.*\b(?:import|buy|take)\b", t.text):                      # "how much diesel does Europe import"
            r.destination = ("country", r.countries[0])
        elif re.search(r"\bbuying\b", t.text) and r.products and not r.has("whatif", "if", "stop"):          # "is Mexico buying less gasoline"
            r.destination = ("country", r.countries[0])
        elif re.search(r"\bdo(?:es)?\b.*\b(?:export|sell|send|ship)\b", t.text):
            r.origin = ("country", r.countries[0])
    if re.search(r"\bend of\b", whole_text):
        r.cues.add("month_end")
    r.weighs = bool(_WEIGHS_PLACES.search(" ".join(tokens)))
    _two_ends(tokens, matches, r)
    _without(tokens, matches, r)
    _held_against(tokens, matches, r, whole_text)
    if _IS_DOWN.search(whole_text) and not r.has("whatif", "if", "would"):
        r.cues.add("down_now")
    if "winter_storm" in r.names.get("event_kind", []) and r.has("whatif", "if", "would") and not r.shocks:          # "what if a winter storm hits New England"
        r.shocks.append("cold")
    if _LISTS_REFINERIES.search(whole_text):
        r.cues.add("refinery")
    if _HOW_LONG_A_TRIP.search(whole_text) and not r.has("last_time", "event", "stop", "outage"):
        r.cues.add("trip_time")
        r.cues -= {"reach"}
    if _YOUR_RECORD.search(whole_text):
        r.cues |= {"accurate", "model"}
    if r.products and not (r.measures or r.countries or r.states and not _IN_A_MARKET.search(whole_text) or r.has("price", "whatif", "if", "why", "share", "tight", "spec", "marginal", "refinery", "comes_from", "flow", "route", "can_ship", "similar", "alert", "forecast", "nowcast")) and not _BUILDS.search(whole_text):
        asks, grades = bool(re.match(r"\W*(?:is|are|was|were|did|has|have|how (?:far|high|low))\b", t.text)), set(r.products) <= _GRADES
        elsewhere = bool(r.regions or r.hubs)
        if asks and not elsewhere and (grades and (r.direction or r.standing or r.target or r.has("ever")) or _PRICE_TALK.search(whole_text) and (r.direction or r.standing)):
            r.cues.add("price")
        elif grades and r.hubs and re.match(r"\W*(?:(?:what|where|how much) (?:is|was)|how (?:much|far) (?:has|did))\b", t.text):                       # "what is New York Harbor ULSD", "what was it a year ago"
            r.cues.add("price")
        elif grades and elsewhere and r.has("compare") and _IN_A_MARKET.search(whole_text) and re.match(r"\W*(?:what|how much) (?:is|was)\b", t.text):           # "what is ULSD in Los Angeles versus New York"
            r.cues.add("price")
    if _YOUR_MISS.search(whole_text):
        r.cues = r.cues - {"why", "last_week", "weekly"} | {"accurate", "model"} | ({"estimate"} if r.has("last_week", "report_day", "from_eia") else set())
    if _OWN_TRADE.search(whole_text):
        r.not_covered.append("advice")
    if (usual := _THAN_USUAL.search(whole_text)) and not r.has("whatif", "if") and not r.sizes:
        r.direction, r.standing = None, "high" if usual[1] else "low"
    if _HOW_MANY_DAYS_OF.search(whole_text) and r.products and set(r.measures) <= {"stocks"} and not r.has("whatif", "if", "stop", "outage"):
        r.measures = ["days_supply"]
    if _A_BARREL_MAKES.search(whole_text) and len(r.products) > 1:
        r.measures, r.products = ["yield"], [p for p in r.products if p != "CRUDE"]
    if _COVERS_ITSELF.search(whole_text) and r.regions and not (r.sizes or r.has("whatif", "if", "replace")):
        r.measures, r.cues = [m for m in r.measures if m not in {"days_supply", "production"}], r.cues - {"owner"} | {"own_supply", "depend"}
    if _RUNS_CRUDE.search(whole_text) and r.has("refinery") and r.products == ["CRUDE"] and not r.measures and not r.names.get("refinery"):
        r.measures, r.cues = ["runs"], r.cues - {"status"}
    if _LIKE_A_YEAR.search(whole_text) and r.has("again") and not (r.measures or r.about_prices):
        r.cues.add("similar")
        r.periods = []
        r.cautions.append("BARREL does not grade one year on its own. This shows the periods in the past that look most like now.")
    if r.has("goes_where") and "exports" in r.measures and re.match(r"\W*(?:and\s+)?where\b", t.text):                # "where did US gasoline exports go in 2022"
        r.cues.add("partner")
    if "capacity" in r.measures and r.has("outage", "stop") and (r.since or r.periods or r.back) and not (r.sizes or r.has("whatif", "if", "would")):          # "how much capacity has the East Coast lost since 2019"
        r.measures, r.names["event_kind"] = [m for m in r.measures if m != "capacity"], ["closure"]
        r.cues, r.direction = r.cues | {"refinery"}, None
    if r.has("difference") and r.measures == ["days_supply"] and not (r.products or r.regions):          # "days of supply and days of cover"
        r.cues = r.cues - {"compare"} | {"define"}
    if r.has("abroad") and {"imports", "exports"} & set(r.measures) and not r.countries and not r.about_prices:
        r.cues.add("partner")
        r.cautions.append("EIA counts trade by country, and BARREL adds up smaller trade regions, such as Northeast Asia and West Africa. So this shows every country, and the table names the trade region of each.")
    if re.search(r"\bhow many (?:barrels|gallons)\b", whole_text) and any(s.unit == "gal" for s in r.sizes):
        r.cues.add("convert")
    if re.search(r"\b(?:which|what) states?\b", whole_text) and r.measures and not r.states and not r.has("refinery"):
        r.cautions.append("EIA's figures here are for regions, not for states, so this compares regions. The map shows gasoline and diesel demand by state.")
    if r.has("spare"):
        r.notes.append("Spare capacity is read from refinery utilization: what refineries do not use stands idle.")
    if "South America" in r.countries and "latin america" in whole_text:
        r.notes.append("Latin America is read as South America. EIA's figures for Mexico, Central America and the Caribbean stand on their own.")
    if re.search(r"\bhow hard\b", whole_text) and {"runs", "utilization"} <= set(r.measures):                  # "how hard did the Midwest run": the verb is not a second figure
        r.measures.remove("runs")
    if (r.has("colonial") or len(whole_text.split()) < 5) and (line := re.search(r"\bline (?:no |number )?([1-4])\b", whole_text)):          # "and line 2?" after a question about Colonial
        r.names["line"] = [line[1]]
    r.stocks_of = _whose_stocks(matches)
    one_place = len(r.regions) + len(r.hubs) == 1
    if one_place and r.has("which") and _WHERE_IT_STANDS.search(whole_text) and (r.products or r.measures or r.hubs) and not r.has("rank", "tight", "all_regions", "all_products", "refinery", "source", "colonial"):
        r.cues -= {"which"}
    if _AT_WHAT_LEVEL.search(whole_text) and not (r.measures or r.about_prices or r.terms and not r.hubs or r.units or r.names.get("refinery")):
        if one_place:
            r.measures = ["stocks"]
        elif r.products and not r.regions:                          # "what is ULSD at" asks for a price
            r.cues.add("price")
    if _COVERS_A_LOSS.search(whole_text) and r.sizes:
        r.cues.add("replace")
        r.measures = [m for m in r.measures if m != "days_supply"]
        if _WHO_SENDS.search(whole_text) and r.regions:
            r.names["sender"], r.regions = r.regions[:1], r.regions[1:]
    if re.search(r"\bhow much\b.* does\b.* get\b(?! (?:back|to)\b)", t.text):
        r.cues.add("arrives")
    _arrivals(r)
    if any(s.unit == "psi" for s in r.sizes) or r.ethanol is not None or r.after_ethanol is not None:
        r.cues.add("spec")
    if _WHICH_GASOLINE.search(t.text):
        r.cues |= {"spec", "what_fits"}
    if _CRUDE_USED.search(whole_text):
        r.cues = r.cues - {"which_crude"} | {"crude_used"}
    if _WHICH_WAY.search(whole_text) and not r.has("whatif", "if") and not re.search(r"\b(?:more|most|how much|how many)\b", whole_text):
        r.cues.add("route")
    asked = _WHICH_TIME.search(whole_text) if r.has("rank") and len(r.regions) + len(r.hubs) <= 1 else None
    if asked:
        r.cues = r.cues - {"which"} | {"when", {"week": "weekly", "month": "monthly", "year": "when"}[asked[1]]}
    if _HOW_MUCH_OUT.search(whole_text) and not r.has("whatif", "if"):
        r.cues.add("down_now")
    if _EITHER_WAY.search(whole_text):
        r.direction = None
        r.cues.add("change")
    if r.has("run_out"):                                                # stocks that run out, not refineries that run
        r.measures, r.direction = [*(m for m in r.measures if m != "runs"), *([] if r.measures and r.measures != ["runs"] else ["stocks"])], "down"
        r.implied_product = None if r.implied_product == "CRUDE" else r.implied_product
    if (_TO_BUY.search(whole_text) or _TO_BRING.search(whole_text) and not r.has("spec") and not r.goal) and (r.products or r.implied_product) and (r.regions or r.hubs):
        r.cues.add("marginal")
        if r.origin and not r.destination and (rest := [x for x in r.regions if ("region", x) != r.origin]):              # "from Houston cost in Boston"
            r.destination = ("region", rest[0])
    if _HOW_MUCH_IS.search(whole_text) and r.products and not (r.measures or r.sizes or r.cues & {"flow", "goes_where", "partner", "comes_from", "share", "depend", "buyer", "arrives"}):
        r.cues.add("price")
    if r.goal and _TO_A_LEVEL.search(t.text) and not (r.has("price") or r.side) and not (r.has("replace") and (r.has("this_scenario") or any(s.unit != "MMbbl" for s in r.sizes))):
        r.cues.add("reach")
    if r.has("stop") and not r.sizes:
        r.sizes.append(Size(FULL, "%"))
    covered = {i for m in matches for i in range(m.start, m.end)}
    r.words = sum(w != BREAK for w in tokens)
    r.unknown = [w for i, w in enumerate(tokens) if i not in covered and w != BREAK and len(w) > 2 and w not in L.ORDINARY and L.singular(w) not in L.ORDINARY and not (asked and w == asked[1])]
    r.numbers = [w for i, w in enumerate(tokens) if i not in covered and w[0].isdigit() and w not in {"1", *r.names.get("line", [])}]          # "the monthly one" is no number
    r.asks_what = bool(re.match(rf"\W*what (?:is|are|was|were|does|do)\b|\W*(?:define|explain)\b|\W*how (?:do|does) .*\bwork\b", " ".join(tokens)))
    r.asks_if = bool(re.match(r"\W*(?:is|are|was|were|did|do|does|has|have|will)\b", " ".join(tokens)))
    if r.has("run_out") and r.asks_if and not r.has("forecast", "whatif", "if"):             # "is New England at risk of running out" asks whether stocks are low
        r.direction, r.standing = None, "low"
    r.asks_may = bool(re.match(r"\W*(?:can|could|may|is|are|will|would|does|do)\b", " ".join(tokens)))
    r.asks_have = bool(re.search(r"\bhow (?:much|many)\b.*\b(?:have|has|hold|holds|store|stores|keep|keeps|is there|are there|is in|are in|left)\b", " ".join(tokens)))
    r.asks_a = bool(re.match(r"\W*what (?:is|are) an?\b|\W*how (?:do|does) .*\bwork\b", " ".join(tokens)))
    r.elsewhere = bool(re.search(r"\b(?:who|what|where|how) else\b", " ".join(tokens)))
    r.asks_past = bool(re.search(r"\b(?:was|were|did|happened)\b", " ".join(tokens)))
    r.asks_rank = bool(re.search(r"\brank(?:s|ed|ings?)?\b", " ".join(tokens)))
    side = re.search(r"\b(?:(highest|largest|biggest|greatest|most)|lowest|smallest|fewest|least)\b", " ".join(tokens)) if r.has("rank") else None
    r.extreme = side and ("high" if side[1] else "low")
    if whole and len(r.sizes) + len(r.shocks) + (r.has("outage", "stop") or r.has("colonial") and r.direction == "down") > 1:
        r.parts = _changes(clean(text), today, extra) if any(s.unit != "psi" for s in r.sizes) or r.shocks else []
        if len(r.parts) > 1 and _WEIGHS.search(clean(text)):
            r.cues.add("compare")
    return r


def _how_many(r: Reading, m: re.Match) -> None:
    """"The top 5" ranks as much as "the 5 largest" does."""
    r.count = int(m[2] or m[3])
    if m[1] in {"top", "biggest", "largest"}:
        r.cues.add("rank")


def back_to(back: tuple[int, str], end: date) -> date:
    """The first day of a look back such as "the last five years"."""
    return end - timedelta(days=round(back[0] * {"day": 1, "week": 7, "month": 30.4375, "quarter": 91.3125, "year": 365.25}[back[1]]))
