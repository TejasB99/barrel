"""The words of the morning brief: numbers, sentences and historical context.

Every sentence is built from the numbers that travel with it, so it cannot say more than they
do. No sentence names a cause.
"""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from .brief_measures import SINCE, Reading, Subject

MINUS = "−"
PRICE_UNITS = {"$/bbl": 2, "$/gal": 4, "c/gal": 2}


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------
def digits(x: float, unit: str) -> int:
    """Decimals for one figure, by the house rules in docs/DESIGN.md."""
    if unit in PRICE_UNITS:
        return PRICE_UNITS[unit]
    if unit == "MMbbl":
        return 2 if abs(x) < 9.995 else 1
    if unit == "kb/d":
        return 0 if abs(x) >= 99.95 or abs(x - round(x)) < 1e-6 else 1
    return {"%": 1, "days": 1, "points": 0, "score": 0}.get(unit, 1)


def plain(x: float | None, unit: str) -> str:
    """A figure without its unit: "11.4" or "−5.80"."""
    if x is None or not math.isfinite(x):
        return "n/a"
    x = round(float(x), 6)                  # as the numbers beside the sentence are, so both show the same digits
    text = f"{Decimal(repr(abs(x))).quantize(Decimal(1).scaleb(-digits(x, unit)), ROUND_HALF_UP):,f}"       # a half goes up, as in the browser: 0.285 is 0.29 in both
    return f"{MINUS}{text}" if x < 0 and text.strip("0.,") else text


def signed(x: float | None, unit: str) -> str:
    """A change with its sign: "+1.20"."""
    text = plain(x, unit)
    return text if text == "n/a" or text.startswith(MINUS) or not text.strip("0.,") else f"+{text}"


def amount(x: float, unit: str) -> str:
    """The size of a change inside a sentence: "1.20 MMbbl", "6.4 points", "$8.91/bbl"."""
    size = plain(abs(x), unit)
    if unit.startswith("$/"):
        return f"${size}/{unit[2:]}"
    word = "points" if unit in {"%", "points"} else unit
    return f"{size} {'point' if word == 'points' and size == '1' else word}"


def level(x: float, unit: str) -> str:
    """A level inside a sentence: "11.4 MMbbl", "92.2%", "$12.34/bbl"."""
    text = plain(x, unit)
    if unit.startswith("$/"):
        return f"{MINUS}${text[1:]}/{unit[2:]}" if text.startswith(MINUS) else f"${text}/{unit[2:]}"
    return f"{text}%" if unit == "%" else text if unit in {"points", "score"} else f"{text} {unit}"


def day(d: pd.Timestamp) -> str:
    return f"{d.day} {d:%B %Y}"


def is_zero(x: float, unit: str) -> bool:
    return not plain(x, unit).strip("0.,-" + MINUS)


# ---------------------------------------------------------------------------
# Sentences
# ---------------------------------------------------------------------------
def moved(name: str, change: float, now: float, unit: str, plural: bool) -> str:
    """"East Coast distillate stocks rose 1.20 MMbbl to 25.4 MMbbl", without the full stop."""
    if is_zero(change, unit):
        return f"{name} {'were' if plural else 'was'} unchanged at {level(now, unit)}"
    return f"{name} {'rose' if change > 0 else 'fell'} {amount(change, unit)} to {level(now, unit)}"


def change_sentence(r: Reading, note: str = "") -> str:
    """What happened, and what usually happens in this week of the year."""
    s, unit = r.subject, r.subject.unit
    text = moved(s.name, r.change, r.value, unit, s.plural)
    if s.is_price:                                              # prices have no season worth quoting
        return f"{text} in the week to {r.date.day} {r.date:%B}."
    if s.measure == "tightness":
        return f"{text}{note}."
    it = "they" if s.plural else "it"
    if abs(r.usual) < max(0.5 * s.floor, 0.05 * abs(r.change)) or is_zero(r.usual, unit):
        return f"{text}, when {it} usually {no_trend(s.plural)}."
    way = ("rise" if r.usual > 0 else "fall")
    if r.change * r.usual > 0 and not is_zero(r.change, unit):
        return f"{text}, {'more' if abs(r.change) > abs(r.usual) else 'less'} than the usual {way} of {amount(r.usual, unit)}."
    return f"{text}, when {it} usually {way}{'' if s.plural else 's'} {amount(r.usual, unit)}."


def no_trend(plural: bool) -> str:
    """The usual change is close to zero. That does not make the usual *size* of a change small: exports swing widely every week, up as often as down."""
    return f"{'show' if plural else 'shows'} no clear rise or fall"


def span(weeks: int) -> str:
    """The weeks that a change is compared with. Exports and early briefs have fewer than ten years."""
    return "the last ten years" if weeks >= 500 else f"{weeks} earlier weeks"


def odds(percent: float, compared: int, noun: str = "week") -> str:
    """How often a change is at least this unusual, in a form people picture easily."""
    if percent * (compared + 1) / 100.0 < 1.5:
        return f"Not matched in {compared} earlier {noun}s"
    return f"About 1 {noun} in {round(100.0 / percent)}" if percent <= 40.0 else f"An ordinary {noun}"


def label(percent: float) -> str:
    return "very unusual" if percent <= 2 else "unusual" if percent <= 10 else "notable" if percent <= 25 else "ordinary"


def history(r: Reading) -> str:
    """The rank in one sentence."""
    if r.percent * (r.weeks + 1) / 100.0 < 1.5:
        return f"No week in {span(r.weeks)} had a change this far from usual for the time of year."
    if r.percent > 40:
        return f"{r.percent:.0f}% of {'the weeks in' if r.weeks >= 500 else 'the'} {span(r.weeks)} had a change at least this far from usual for the time of year, so this is ordinary."
    return f"About 1 week in {round(100.0 / r.percent)} had a change at least this far from usual for the time of year, over {span(r.weeks)}."


def largest(r: Reading) -> str | None:
    """When a change was last this large. Said only when that was a while ago."""
    if is_zero(r.change, r.subject.unit):
        return None
    what = "rise" if r.change > 0 else "fall"
    if r.since is None:                         # BARREL looks back to 2003, and EIA has older figures for some lines
        return f"It is the largest weekly {what} since at least {r.begins:%B %Y}."
    if r.date - r.since < SINCE:
        return None
    return f"It is the largest weekly {what} since {day(r.since)}."


def standing(s: Subject, stats: dict) -> str | None:
    """Where the level stands against the same week of the last five years."""
    gap, average, low, high, value = (stats.get(k) for k in ("deviation", "avg", "min", "max", "value"))
    if gap is None or value is None:
        return None
    it, side = "They are" if s.plural else "It is", "above" if gap > 0 else "below"
    if is_zero(gap, s.unit):
        text = f"{it} level with the five-year average"
    elif s.unit == "%" or not average or abs(gap / average) > 1.5:
        text = f"{it} {amount(gap, s.unit)} {side} the five-year average"
    else:
        text = f"{it} {abs(100 * gap / average):.{0 if abs(gap / average) >= 0.0995 else 1}f}% {side} the five-year average"
    for edge, past, where in ((low, low is not None and value < low, "below the five-year low"), (high, high is not None and value > high, "above the five-year high")):
        if past:                                # two figures that look the same once rounded would seem to contradict the words
            return f"{text} for this week, and {f'just {where}' if level(edge, s.unit) == level(value, s.unit) else f'{where} of {level(edge, s.unit)}'}."
    return f"{text} for this week, and inside the five-year range."


def run(s: Subject, streak: int | None) -> str | None:
    """Several rises or falls in a row."""
    if not streak or abs(streak) < 3:
        return None
    words = {3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth", 10: "tenth"}
    n = abs(streak)
    nth = words.get(n) or f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
    return f"This is the {nth} weekly {'rise' if streak > 0 else 'fall'} in a row."


def count(n: int) -> str:
    """A small number in words, a larger one in figures."""
    return ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")[n] if n < 10 else str(n)


def capital(text: str) -> str:
    """The first letter in upper case, the rest untouched, so ULSD survives."""
    return text[:1].upper() + text[1:]


def join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}" if items else ""
