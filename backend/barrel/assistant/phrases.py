"""Short phrases that several tools share, so the same fact always reads the same way."""

from __future__ import annotations

import pandas as pd

from ..core.taxonomy import PADDS
from .answer import Shown, Writer, day, number, place_text, product_text, region_text, when
from .tracks import Track

#: Which screen shows a measure in detail.
SCREEN_OF = {"stocks": "inventories", "days_supply": "inventories", "spr": "inventories", "utilization": "refineries", "capacity": "refineries", "runs": "refineries", "yield": "refineries", "retail": "prices"}


#: The simple rules that a forecast has to beat, as they read inside a sentence. Their names belong to the forecasting modules.
_RULES = {"Latest value": "the latest value", "Same as last year": "the same as last year", "Five-year average": "the five-year average", "Five-year average change": "the five-year average change"}


def rule_text(name: str) -> str:
    return _RULES.get(name, name[:1].lower() + name[1:])


def is_nil(x: Shown | float | None, unit: str = "") -> bool:
    """True when a number would print as zero, so no sentence says "rose 0.0"."""
    value, unit = (x.value, x.figure.unit) if isinstance(x, Shown) else (x, unit)
    return value is None or not any(c in "123456789" for c in number(value, unit))


def rose(x: Shown, up: str = "rose", down: str = "fell") -> str:
    """"rose 1.2 MMbbl", "fell 1.2 MMbbl" or "did not change"."""
    if x.value is None:
        return "has no comparison"
    return "did not change" if is_nil(x) else f"{up if x.value > 0 else down} {x.size}"


def both_moves(first: Shown, first_when: str, second: Shown, second_when: str) -> str:
    """"rose 1.2 MMbbl in the week and 3.3 MMbbl over four weeks". The verb stands twice only when the direction changes."""
    same = first.value and second.value and not is_nil(first) and not is_nil(second) and (first.value > 0) == (second.value > 0)
    return f"{rose(first)} {first_when} and {second.size if same else rose(second)} {second_when}"


def against_normal(w: Writer, t: Track, at: pd.Timestamp) -> str | None:
    """"19% below the five-year average", or None when there are too few years to say."""
    if not t.has("deviation", at):
        return None
    gap, avg = t.figure(w, "deviation", at), t.stats(at).get("avg")
    if is_nil(gap):
        return "in line with the five-year average"
    if t.unit != "%" and avg and avg > 0 and abs(gap.value / avg) < 3:
        gap = t.figure(w, "deviation_pct", at)
        if is_nil(gap):
            return "in line with the five-year average"
    return f"{gap.size} {'above' if gap.value > 0 else 'below'} the five-year average"


def they(t: Track) -> str:
    return "They" if t.plural else "It"


def say_moves(w: Writer, t: Track, at: pd.Timestamp) -> None:
    """How a line moved over the period, over four weeks and over the year."""
    if t.has("change", at):
        change, now = t.figure(w, "change", at), f"in the {'week' if t.freq == 'W' else 'month'}"
        longer = t.figure(w, "change_4", at) if t.freq == "W" and t.key and t.has("change_4", at) else None
        w.say(f"{they(t)} {both_moves(change, now, longer, 'over four weeks') if longer else f'{rose(change)} {now}'}.")
    say_year(w, t, at)


def say_year(w: Writer, t: Track, at: pd.Timestamp) -> None:
    if t.has("yoy", at):
        yoy = t.figure(w, "yoy", at)
        w.say(f"{they(t)} {'were' if t.plural else 'was'} {'the same as' if is_nil(yoy) else f'{yoy.size} ' + ('higher than' if yoy.value > 0 else 'lower than')} a year earlier.")


def say_range(w: Writer, t: Track, at: pd.Timestamp) -> None:
    """The five-year range for the time of year, and where the latest value sits in it."""
    if not (t.has("min", at) and t.has("max", at)) or not t.key:
        return
    low, high, now = t.figure(w, "min", at), t.figure(w, "max", at), t.values[at]
    unit, shown = t.unit, lambda v: number(v, t.unit, digits=low.figure.digits)
    place = ("at the bottom of that range" if shown(now) == shown(low.value) else "at the top of that range" if shown(now) == shown(high.value) else
             "below that range" if now < low.value else "above that range" if now > high.value else "inside that range")
    first = str(low) if unit.startswith("$") else low.bare             # a dollar sign stands before the number, so both ends need it
    past = at < t.last
    w.say(f"The five-year range for {'that' if past else 'this'} {'week' if t.freq == 'W' else 'month'} {'was' if past else 'is'} {first} to {high}. {'The figure was' if past else 'The latest figure is'} {place}.")


def notice_of(w: Writer, t: Track) -> None:
    for note in t.notes:
        if note not in w.limits:
            w.limits.append(note)


def main_region(region: str) -> str:
    """The region a screen of full balances can show."""
    return region if region == "US" or region in PADDS else "P1"


def in_period(t: Track, at: pd.Timestamp) -> str:
    """Pump prices are read on one day of the week, so they are "on" a day."""
    return f"on {day(at)}" if t.measure == "retail" and t.freq == "W" else f"in {when(at, t.freq)}"


def questions_about(product: str, region: str) -> list[str]:
    """Good next questions for one market."""
    market = f"{region_text(region)} {product_text(product)}"
    return [f"Why are {market} stocks changing?", f"How tight is {market}?", f"When has {market} looked like this before?"]


def at_place(region: str) -> str:
    return f"in {place_text(region)}" if region not in {"P1", "P3", "P5"} else f"on {place_text(region)}"
