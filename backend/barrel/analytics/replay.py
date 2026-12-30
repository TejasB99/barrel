"""Replay: the market week by week, with hindsight or as somebody could have seen it.

**Research** shows every figure in the week it describes. That is hindsight, and the answer says so.

**Blind** stands at the moment EIA published each weekly report and shows only what was public by then.
Speed asks for one pass over whole series, so every input follows a rule that keeps later data out:

* Weekly figures come from the report itself. Its release time is the frame's clock.
* Averages, ranges and percentiles use earlier years only.
* Monthly figures are the newest month that EIA had released. Prices are the last trading day it had published.
* Scales use the range and the highest volume known so far, never those of the whole replay.
* Events follow the rules of ``events.known``. Storm positions stop at the clock.
* Alerts are worked out again for each week, because later weeks can join two alerts into one.

``visible`` says what a screen may show at one frame. The tests change everything that came out later and
check that nothing visible moves.

EIA does not offer its first published figures. So this is today's revised history on the original
release dates, not a true point-in-time replay, and every answer says that too.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, time
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.calendar import EASTERN, Release, release_for
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, REGIONS, DataClass, find_region
from ..store.curated import MissingTable
from ..store.repo import Repo
from . import balances as B
from . import brief_text as X
from . import events as E
from . import flow_data as FD
from . import flows
from . import map_data as M
from . import pricing as P
from . import signal_features as F
from .seasonality import Spec, seasonal_table

MODES = ("blind", "research")
DEFAULT_WEEKS = 104
MAX_WEEKS = 262
RANGE_WEEKS = 522                       # the weeks in ten years, for any run of leap years
PEAK_MONTHS = 60
#: Decimals of a flow that BARREL works out. A screen rounds once more, and 1,475.47 must not become 1,476 on the way.
ROUND = 2
#: A monthly movement below this many kb/d prints as 0.0, so it counts as none.
TRACE = 0.05
#: A price older than this at the clock is shown as missing, not as current.
STALE = pd.Timedelta(days=14)
#: The hurricane center issues an advisory about three hours after each position. The track file has no advisory times, so this is an assumption.
ADVISORY_DELAY = pd.Timedelta(hours=3)
#: Normal weather in a blind replay: the same week in this many earlier years.
WEATHER = Spec(years=10, pool=0)
#: What the averages of a frame need before the first week: five years of stocks, ten of weather, and the weeks next to them.
STOCK_PAST, WEATHER_PAST = pd.Timedelta(weeks=52 * 5 + 26), pd.Timedelta(weeks=52 * 10 + 26)

PRICE_SETS: dict[str, tuple[str, ...]] = {
    "GASOLINE": ("GASOLINE_NYH", "GASOLINE_USGC", "GASOLINE_NYH_USGC", "GASOLINE_LA_USGC", "CRACK_GASOLINE_USGC_WTI", "WTI"),
    "DISTILLATE": ("ULSD_NYH", "ULSD_USGC", "ULSD_NYH_USGC", "HEATING_OIL_NYH", "CRACK_ULSD_USGC_WTI", "WTI"),
    "ULSD": ("ULSD_NYH", "ULSD_USGC", "ULSD_NYH_USGC", "DIESEL_LA_USGC", "CRACK_ULSD_USGC_WTI", "WTI"),
    "JET": ("JET_USGC", "REGRADE_USGC", "CRACK_JET_USGC_WTI", "WTI"),
    "CRUDE": ("WTI", "BRENT", "WTI_BRENT", "CRACK_321_USGC_WTI"),
}
OTHER_PRICES = ("WTI", "BRENT")
#: The first week whose newest published month is January 2010, from which on EIA lists exports by region.
REGIONAL_EXPORTS = "2010-03-26"
RETAIL = {"GASOLINE": ("RETAIL_GASOLINE", "Regular gasoline at the pump, US average", "W.price_retail.RETAIL_REGULAR.US"),
          "DISTILLATE": ("RETAIL_DIESEL", "Diesel at the pump, US average", "W.price_retail.RETAIL_DIESEL.US")}
#: Weekly lines in reading order. Utilization travels apart, because the map draws it.
LINES = ("production", "spr_release", "imports", "other_arrivals", "runs", "demand", "exports", "outflow")
PHRASES = {"stocks": "stocks", "change_4w": "four-week stock change", "production": "production", "imports": "imports", "exports": "exports", "demand": "implied demand",
           "outflow": "implied net outflow", "runs": "refinery runs", "utilization": "refinery utilization", "other_arrivals": "implied receipts and field production",
           "spr_release": "releases from the strategic reserve", "supply": "supply"}

REVISED = ("These are today's revised figures, shown on the dates when the originals came out. EIA does not offer its first published figures, so a number can differ from "
           "the one that traders saw that day. This is a replay of revised history, not a true point-in-time replay.")
MODE_NOTES = {
    "blind": "Each frame stands at the moment EIA published that week's report. Nothing that came out later is shown.",
    "research": "Hindsight: each figure stands in the week it describes. EIA published it at least five days later, so nobody had it in that week.",
}
PRICE_NOTES = {
    "blind": "EIA does not say when it posts each day's spot prices. BARREL counts them as public three working days later, so a blind price runs about a week behind. "
             "Traders saw market prices on the same day.",
    "research": "Prices are averages of the trading days in each week.",
}
#: The same for the public edition, which has pump prices only.
PUBLIC_PRICE_NOTE = "This public edition has no spot prices. Pump prices are averages that EIA collects every Monday."
WEATHER_NOTES = {
    "blind": "Usual weather is the average of the same week in the ten years before it. NOAA's observations turned colder in January 2020 in the West and in June 2022 "
             "everywhere, and NOAA does not say why. So from then on these averages make the weather look too cold: by up to 4% in heating and 11% in cooling "
             "degree days for the country, and by up to 11% in heating degree days in the West.",
    "research": "Usual weather is the 1991 to 2020 normal, moved to the same footing as the observations.",
}
STORM_NOTES = {
    "blind": "Storm tracks are the final ones, corrected after each season. The positions announced at the time differed a little. Each position shows three hours late, "
             "which is about when the hurricane center announces it.",
    "research": "Storm tracks are the final ones, corrected after each season. The positions announced at the time differed a little.",
}


# ---------------------------------------------------------------------------
# The clock
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Clock:
    """The weeks of a replay, and the moment at which each frame stands."""

    weeks: pd.DatetimeIndex
    releases: tuple[Release, ...]
    blind: bool

    @cached_property
    def moments(self) -> list[datetime]:
        if self.blind:
            return [r.at for r in self.releases]
        return [datetime.combine(w.date(), time(23, 59), tzinfo=EASTERN) for w in self.weeks]

    @cached_property
    def stamps(self) -> np.ndarray:
        return np.array([m.timestamp() for m in self.moments])

    @cached_property
    def days(self) -> list[str]:
        """The last full day that each frame knows about."""
        return [E.last_day(m) for m in self.moments]

    def frame_of(self, day: str | None) -> int | None:
        """The first frame that knows about something public at the end of ``day``."""
        return None if day is None else next((i for i, d in enumerate(self.days) if d >= day), None)


def need_history(repo: Repo, what: str) -> None:
    """Refuse on the small reference set. It holds six weeks of stocks, and an answer built on it would blame EIA for the gaps."""
    if repo.reference_set:
        raise LookupError(f"BARREL shows its small reference set, {repo.reference_set}. {what} needs the full data, so run refresh.ps1 first.")


def clock(repo: Repo, start: str | None, end: str | None, mode: str) -> Clock:
    if mode not in MODES:
        raise ValueError("Choose blind or research.")
    need_history(repo, "A replay")
    latest = repo.latest_period("W")
    last = latest if not end else min(latest, M.week_of(repo, end))
    first = max(F.FIRST_WEEK, last - pd.Timedelta(weeks=DEFAULT_WEEKS)) if not start else E.week_of(FD.parse_day(start))
    if latest < F.FIRST_WEEK:
        raise ValueError(f"Replay starts with the week to {F.day(F.FIRST_WEEK)}. None of it was public yet at the date that you are viewing.")
    if first < F.FIRST_WEEK or last < F.FIRST_WEEK:
        raise ValueError(f"Replay starts with the week to {F.day(F.FIRST_WEEK)}. Choose a later {'start' if first < F.FIRST_WEEK else 'end'}.")
    if first > latest:
        raise ValueError(f"The data ends with the week to {F.day(latest)}. Choose an earlier start.")
    if first > last:
        raise ValueError("No week ends between these two dates. EIA's weeks end on a Friday." if FD.parse_day(start) <= FD.parse_day(end)
                         else "The start must come before the end.")
    weeks = pd.date_range(first, last, freq="7D", name="period")
    if len(weeks) > MAX_WEEKS:
        raise ValueError(f"A replay can cover five years. This one covers {len(weeks) / 52.18:.1f}. Choose a shorter period.")
    return Clock(weeks, tuple(release_for("W", w.date()) for w in weeks), mode == "blind")


@lru_cache(maxsize=16384)
def _public(freq: str, period) -> float:
    return release_for(freq, period).at.timestamp()


def public_at(freq: str, periods: pd.DatetimeIndex) -> np.ndarray:
    """When each observation became public, as a time stamp."""
    return np.array([_public(freq, d) for d in periods.date])


def last_published(s: pd.Series, freq: str, c: Clock) -> tuple[np.ndarray, list[str | None]]:
    """The newest value that was public at each frame, and the day it belongs to."""
    s = s[(s.index >= c.weeks[0] - 3 * STALE) & (s.index <= c.weeks[-1] + STALE)].dropna()
    if s.empty:
        return np.full(len(c.weeks), np.nan), [None] * len(c.weeks)
    at = np.searchsorted(public_at(freq, s.index), c.stamps, side="right") - 1
    fresh = (at >= 0) & (pd.DatetimeIndex(c.days) - s.index[np.maximum(at, 0)] <= STALE)
    return np.where(fresh, s.to_numpy()[np.maximum(at, 0)], np.nan), [f"{s.index[j]:%Y-%m-%d}" if ok else None for j, ok in zip(at, fresh)]


# ---------------------------------------------------------------------------
# All frames
# ---------------------------------------------------------------------------
def frames(repo: Repo, product: str, start: str | None = None, end: str | None = None, mode: str = "blind", *,
           library: E.Library | None = None, storms: dict | None = None) -> dict:
    """Every frame of one replay: one list per line, one entry per week."""
    c = clock(repo, start, end, mode)
    library = library or E.library()
    whole = repo._base()                                          # the clock ends with the view, and no weekly line looks past its own week, so both read the same figures
    repo = whole if c.blind else repo                             # a blind frame looks at the release dates itself
    gauges, totals = _stocks(whole, product, c)
    if not gauges:
        raise LookupError(f"BARREL has no weekly stocks of {F.product_name(product)} by region, so there is nothing to replay.")
    months, month_of_week = _months(repo, c)
    gaps: list[str] = []
    body = {
        "mode": mode, "mode_note": MODE_NOTES[mode], "revised_note": REVISED, "product": product, "product_name": PRODUCTS[product].name, "unit": "MMbbl", "flow_unit": FD.UNIT,
        "range_years": M.RANGE_YEARS, "dates": [f"{w:%Y-%m-%d}" for w in c.weeks], "clocks": [m.isoformat() for m in c.moments],
        "released": [f"{r.at:%Y-%m-%d}" for r in c.releases], "release_basis": [r.basis for r in c.releases], "headlines": _headlines(product, c, totals, gauges),
        "stocks": gauges, "totals": totals, "utilization": _utilization(whole, c), "lines": _lines(whole, product, c),
        "months": [f"{m:%Y-%m-%d}" for m in months], "month_released": [f"{release_for('M', m.date()).at:%Y-%m-%d}" for m in months], "month_of_week": month_of_week,
        "movements": _if_downloaded(lambda: _movements(repo, product, c, months, month_of_week), "movements", gaps), "balances": _balances(repo, product, months),
        "prices": _prices(repo, product, c), "weather": _if_downloaded(lambda: weather(repo, c), "weather", gaps), "tightness": _tightness(whole, product, c),
        **_alerts(whole, product, c),
        "events": _events(repo, product, c, library), **_storms(repo, c, library, storms),
    }
    body["notes"] = gaps + _notes(product, mode, body, PUBLIC_PRICE_NOTE if whole.edition == "public" else PRICE_NOTES[mode])
    return body


def _if_downloaded(build: Callable[[], list], part: str, gaps: list[str]) -> list:
    """One part of a replay. If its source was never downloaded, the part stays empty and a note says why, because the rest does not need it."""
    try:
        return build()
    except MissingTable as e:
        gaps.append(f"{e} Until then, a replay shows no {part}.")
        return []


def _notes(product: str, mode: str, body: dict, about_prices: str) -> list[str]:
    out = [about_prices, *([WEATHER_NOTES[mode]] if body["weather"] else []), E.NOTE, STORM_NOTES[mode]]
    if mode == "blind":
        out.insert(0, "A release date comes from EIA where BARREL has it. Any other is the latest possible date or EIA's usual one, and the screen marks it.")
    if body["dates"][0] < REGIONAL_EXPORTS and any(m["kind"] == "export" and m["origin"] == "US" for m in body["movements"]):
        out.append("EIA lists the countries that each region exports to from January 2010 on. For earlier months a replay shows the exports of the whole country.")
    if not body["lines"]:
        out.append(f"EIA publishes no weekly balance for {F.product_name(product)} by region, so only stocks are shown.")
    if product not in CORE_PRODUCTS:
        out.append(f"BARREL does not watch {F.product_name(product)} for unusual weeks, so no alerts are shown.")
    return out


def _rounded(values, digits: int) -> list[float | None]:
    return F.rounded(values, digits)


# ---------------------------------------------------------------------------
# Weekly figures
# ---------------------------------------------------------------------------
def _stocks(repo: Repo, product: str, c: Clock) -> tuple[list[dict], list[dict]]:
    """Tank gauges for the map, and the totals above them (the United States, and the East Coast when its parts have gauges)."""
    places = M.gauge_keys(repo, product)
    shown = {id for _, id, _, _ in places}
    whole = [("region", r, REGIONS[r].name, B.inventory_key(product, r)) for r in ("US", "P1") if r not in shown]
    rows = lambda items: [row for item in items if (row := _stock(repo, c, *item)) is not None]
    return rows(places), rows(whole)


def _stock(repo: Repo, c: Clock, kind: str, id: str, name: str, key: str) -> dict | None:
    s = repo.get(key, end=c.weeks[-1])
    if s.empty or s.index[-1] < c.weeks[0]:
        return None
    t = seasonal_table(s[s.index >= c.weeks[0] - STOCK_PAST]).reindex(c.weeks)
    low, high = _range(s, c)
    with np.errstate(invalid="ignore", divide="ignore"):
        width = np.where(high > low, high - low, np.nan)
        fill, average_fill = (t["value"].to_numpy() - low) / width, (t["avg"].to_numpy() - low) / width
    first = int(np.argmax(np.isfinite(low))) if np.isfinite(low).any() else 0
    return {"id": id, "name": name, "kind": kind, "key": key, "low": _number(low[first], 3), "high": _number(high[first], 3), "values": _rounded(t["value"], 3),
            "range_low": _rounded(low, 3), "range_high": _rounded(high, 3),
            "fill": _rounded(fill, 3), "average_fill": _rounded(average_fill, 3), "deviation_pct": _rounded(t["deviation_pct"], 1), "deviation": _rounded(t["deviation"], 2),
            "average": _rounded(t["avg"], 2), "usual_low": _rounded(t["min"], 2), "usual_high": _rounded(t["max"], 2), "percentile": _rounded(t["percentile"], 0),
            "change": _rounded(s.reindex(pd.date_range(c.weeks[0] - pd.Timedelta(weeks=1), c.weeks[-1], freq="7D")).diff().iloc[1:], 3)}


def _range(s: pd.Series, c: Clock) -> tuple[np.ndarray, np.ndarray]:
    """The lowest and highest week of ten years, for each frame. Research keeps one scale from the first frame to the last."""
    if c.blind:
        line = s.reindex(pd.date_range(min(s.index[0], c.weeks[0]), c.weeks[-1], freq="7D")).rolling(RANGE_WEEKS, min_periods=1)
        return line.min().reindex(c.weeks).to_numpy(), line.max().reindex(c.weeks).to_numpy()
    low, high = M.ten_year_range(s, c.weeks[-1])
    shown = s[s.index >= c.weeks[0]]
    return np.full(len(c.weeks), np.nanmin([low, shown.min()])), np.full(len(c.weeks), np.nanmax([high, shown.max()]))


def _utilization(repo: Repo, c: Clock) -> list[dict]:
    keys = {r: f"W.utilization.CRUDE.{r}" for r in M.REFINING}
    return [{"id": r, "name": REGIONS[r].name, "key": key, "values": _rounded(repo.get(key).reindex(c.weeks), 1)} for r, key in keys.items()]


def weekly(repo: Repo, product: str, region: str) -> pd.DataFrame:
    """The weekly lines of one market, with the weekly stock change as a rate, so production plus imports minus outflow gives the change."""
    data = F.lines(repo, product, region)
    return data.assign(stock_change=data["stocks"].diff() * 1000.0 / 7.0)


def _lines(repo: Repo, product: str, c: Clock) -> list[dict]:
    out = []
    for region in (r for r in F.FULL_REGIONS if F.supported(product, r)):
        data, keys = weekly(repo, product, region).reindex(c.weeks), F.series_keys(product, region)
        double = "demand" in data or "runs" in data            # outflow would then repeat them
        for m in (*LINES, "stock_change", *(("utilization",) if region == "US" else ())):
            if m not in data or (m == "outflow" and double):
                continue
            key = keys.get(m)
            label = "Stock change" if m == "stock_change" else F.MEASURES[m].label
            made = [("Net production of finished gasoline", f"W.refinery_production.GASOLINE_FIN.{region}", 1), ("Net inputs of blending components", f"W.refinery_inputs.GASOLINE_BC.{region}", -1)] \
                if product == "GASOLINE" and m == "production" else []
            out.append({"region": region, "measure": m, "label": label, "unit": "%" if m == "utilization" else FD.UNIT, "key": key,
                        "data_class": DataClass.REPORTED if key else DataClass.DERIVED, "values": _rounded(data[m], 1 if m == "utilization" else 0 if key else ROUND),
                        "parts": [{"label": name, "key": k, "weight": sign, "values": _rounded(repo.get(k).reindex(c.weeks), 0)} for name, k, sign in made]})
    return out


def _tightness(repo: Repo, product: str, c: Clock) -> list[dict]:
    from . import tightness as T

    return [{"region": r, "data_class": DataClass.DERIVED, "values": _rounded(T.history(repo, product, r)["score"].reindex(c.weeks), 0)}
            for r in F.MAP_REGIONS if F.supported(product, r)]


def phrase(product: str, region: str, measure: str) -> str:
    """One measure inside a sentence, such as "East Coast distillate stocks"."""
    place = "US" if region == "US" else found.short if (found := find_region(region)) else region
    return f"{place} {PHRASES[measure]}" if measure in {"runs", "utilization", "spr_release"} else f"{place} {F.product_name(product)} {PHRASES[measure]}"


def alert_sides(score: np.ndarray, may_open: np.ndarray, rows: np.ndarray) -> list[int]:
    """For each week in ``rows``: +1 when an alert was on because of a high value, -1 for a low one, 0 for none.

    The list of alerts that ``anomalies`` keeps is not enough here. An alert that comes back within four weeks
    becomes one long alert, so the quiet weeks between would show something that only later weeks reveal.
    """
    from . import anomalies as A

    sides = np.zeros(len(score), dtype=int)
    for e in A.episodes(score, may_open, merge=0):                # without joining, one entry for each time an alert opened
        t, quiet = e["last"] + 1, 0
        while t < len(score) and not score[t] * e["side"] <= -A.ENTER:
            quiet += bool(score[t] * e["side"] < A.EXIT)          # false for a missing week
            if quiet >= A.QUIET_WEEKS:
                break
            t += 1
        sides[e["start"]: t] = e["side"]
    return [int(sides[t]) if t >= 0 else 0 for t in rows]


def _alerts(repo: Repo, product: str, c: Clock) -> dict:
    """The alerts that stood after each report: which measures were far from normal for the time of year, what each one read and what is usual."""
    from . import anomalies as A

    at: list[list[int]] = [[] for _ in c.weeks]
    if product not in CORE_PRODUCTS:
        return {"alerts": [], "alerts_at": at, "alert_figures": {"values": at, "usual": at, "fading": at}}
    w, found = A.watch(repo), {}
    rows = w.index.get_indexer(c.weeks)
    for (p, region, measure), j in w.columns.items():
        if p != product:
            continue
        for i, side in enumerate(alert_sides(w.z[:, j], w.may_open[:, j], rows)):
            if side:
                at[i].append(found.setdefault((region, measure, side), len(found)))
    keys = list(found)
    # Most alerts are off in most weeks, so the figures stand beside the list of each week and not in a line of their own.
    here = lambda table, row, n: table[row, w.columns[product, *keys[n][:2]]]
    figures = lambda table: [[_rounded([here(table, row, n)], A._digits(keys[n][1]))[0] for n in on] for row, on in zip(rows, at)]
    fading = [[bool(here(w.z, row, n) * keys[n][2] < A.EXIT) for n in on] for row, on in zip(rows, at)]          # an alert ends after two such weeks, so its figure can be near normal
    return {"alerts": [{"region": r, "measure": m, "direction": "high" if side > 0 else "low", "label": A._label(m), "unit": F.MEASURES[m].unit,
                        "text": f"{X.capital(phrase(product, r, m))}: far {'above' if side > 0 else 'below'} normal for the time of year."} for r, m, side in keys],
            "alerts_at": at, "alert_figures": {"values": figures(w.value), "usual": figures(w.median), "fading": fading}}


def _headlines(product: str, c: Clock, totals: list[dict], gauges: list[dict]) -> list[str]:
    """One or two sentences for each frame, made only from that frame's own figures."""
    us = next((t for t in totals if t["id"] == "US"), None)
    name = f"US {F.product_name(product)} stocks"
    return [_headline(name, us, [g for g in gauges if g["kind"] == "region"], i) for i in range(len(c.weeks))]


def _headline(name: str, us: dict | None, regions: list[dict], i: int) -> str:
    value, change, gap = (us[k][i] if us else None for k in ("values", "change", "deviation_pct"))
    if value is None:
        text = f"EIA has no figure for {name} in this week."
    else:
        text = X.moved(name, change, value, "MMbbl", True) if change is not None else f"{name} stood at {X.level(value, 'MMbbl')}"
        text += "." if gap is None else f", {versus(gap)} the five-year average."
    far = max((g for g in regions if g["deviation_pct"][i] is not None), key=lambda g: abs(g["deviation_pct"][i]), default=None)
    if far is not None and abs(far["deviation_pct"][i]) >= 5:
        text += f" {X.capital(F.place(far['id']))} was furthest from normal, {versus(far['deviation_pct'][i])} it."
    return text


def versus(percent: float) -> str:
    """"9% above", "9% below" or "level with"."""
    return "level with" if abs(percent) < 0.5 else f"{abs(percent):.0f}% {'above' if percent > 0 else 'below'}"


# ---------------------------------------------------------------------------
# Monthly figures
# ---------------------------------------------------------------------------
def _months(repo: Repo, c: Clock) -> tuple[pd.DatetimeIndex, list[int | None]]:
    """The months behind the frames, and which of them each frame shows.

    Research shows the month that holds the week. Blind shows the newest month that EIA had released, about two months back.
    """
    month = pd.offsets.MonthEnd
    span = pd.date_range(c.weeks[0] - month(6), c.weeks[-1] + month(0), freq="ME")
    span = span[span <= repo.latest_period("M")]
    if c.blind:
        at = np.searchsorted(public_at("M", span), c.stamps, side="right") - 1
    else:
        at = span.get_indexer(c.weeks + month(0))
    if not (at >= 0).any():
        return span[:0], [None] * len(c.weeks)
    first, last = int(at[at >= 0].min()), int(at.max())
    return span[first: last + 1], [int(i) - first if i >= 0 else None for i in at]


def national(g: FD.Grid, kind: str) -> list[tuple[FD.Edge, np.ndarray]]:
    """Imports or exports of the whole country by world region, from EIA's national list of countries."""
    together: dict[str, list[int]] = {}
    for j, e in enumerate(g.edges):
        if e.kind == kind and e.region == "US":
            together.setdefault(f"TR:{e.partner.trade_region}", []).append(j)
    ends = lambda place: (place, "US") if kind == "import" else ("US", place)
    return [(FD.Edge(">".join(ends(place)), kind, *ends(place), "trade", "US", tuple(k for j in columns for k in g.edges[j].keys), DataClass.DERIVED), FD.row_total(g.values[:, columns]))
            for place, columns in together.items()]


def regional_since(g: FD.Grid, kind: str) -> int | None:
    """The row of the first month for which EIA lists the countries by US region. None when it never did."""
    began = [g.began[k] for e in g.edges if e.kind == kind and e.region in PADDS for k in e.keys]
    return min(began) - int(FD.month_number(g.index[:1])[0]) if began else None


def _routes(g: FD.Grid) -> list[tuple[FD.Edge, np.ndarray]]:
    """Every route with its monthly volumes: between regions, and trade by world region.

    EIA's regional lists can begin years after its national one: for exports in January 2010. ``flows.select`` takes the regional lists as
    soon as there are any. The months before would then look as if nothing had left the country, so they take the national list, which
    is what a reader had at the time.
    """
    chosen = flows.select(g)
    out = list(zip(chosen.edges, chosen.columns))
    for kind in ("import", "export"):
        if since := regional_since(g, kind):
            out += [(edge, np.r_[column[:since], np.full(len(column) - since, np.nan)]) for edge, column in national(g, kind)]
    return out


def _movements(repo: Repo, product: str, c: Clock, months: pd.DatetimeIndex, month_of_week: list[int | None]) -> list[dict]:
    """Monthly volumes on every route that EIA reports, trade grouped by world region.

    ``peak`` sets the width of a line on the map. Blind takes it from the five years known at the first frame. A route
    that had no volume then takes its first volume, which is public when the route appears.
    """
    try:
        g = FD.grid(repo, product)
    except MissingTable:
        raise
    except LookupError:                                           # EIA reports no routes for this product
        return []
    if not len(months):
        return []
    rows, out = g.index.get_indexer(months), []
    begin = next(i for i in month_of_week if i is not None)
    before = g.index.searchsorted(months[begin], side="right")
    for edge, column in _routes(g):
        shown = np.where(rows >= 0, column[np.maximum(rows, 0)], np.nan)
        shown = np.where(shown < TRACE, 0.0, shown)
        positive = np.flatnonzero(np.nan_to_num(shown) > 0)
        if not len(positive):
            continue
        past = np.nan_to_num(column[max(before - PEAK_MONTHS, 0): before]).max(initial=0.0) if c.blind else np.nanmax(shown)
        out.append({"id": edge.id, "kind": edge.kind, "origin": edge.origin, "destination": edge.destination, "origin_name": flows.end_name(edge, edge.origin),
                    "destination_name": flows.end_name(edge, edge.destination), "data_class": edge.data_class, "peak": round(float(past if past > 0 else shown[positive[0]]), 1),
                    "values": _rounded(shown, ROUND)})
    return sorted(out, key=lambda e: (-e["peak"], e["id"]))


def _balances(repo: Repo, product: str, months: pd.DatetimeIndex) -> list[dict]:
    """The monthly balance of each region, in the lines of the workbook. Weekly data has no regional demand, exports or receipts."""
    if product not in B.MONTHLY or not len(months):
        return []
    parts = ("GASOLINE_FIN", "GASOLINE_BC") if product == "GASOLINE" else (product,)
    change = B.Row("stock_change", "Net stock change", "position", B.Kind.FLOW, -1, tuple(B.Term(1, "stock_change", p) for p in parts))
    out = []
    for region in F.FULL_REGIONS:
        for row in (*B.MONTHLY[product], change):
            if region == "US" and row.id == "net_receipts":      # zero by definition for the whole country
                continue
            terms = np.array([t.sign * repo.series("M", t.component, t.product, region, start=months[0], end=months[-1]).reindex(months).to_numpy() for t in row.terms])
            values = np.where(np.isnan(terms).all(axis=0), np.nan, np.nansum(terms, axis=0))
            out.append({"region": region, "line": row.id, "label": row.label, "unit": FD.UNIT, "key": f"M.{product}.{region}.{row.id}", "data_class": row.data_class,
                        "values": _rounded(values, ROUND)})
    return out


# ---------------------------------------------------------------------------
# Prices and weather
# ---------------------------------------------------------------------------
def price_ids(product: str) -> tuple[str, ...]:
    """The prices beside a product. A grade such as RBOB takes those of the product that it belongs to."""
    at: str | None = product
    while at and at not in PRICE_SETS:
        at = PRODUCTS[at].parent
    return PRICE_SETS[at] if at else OTHER_PRICES


def price_at(repo: Repo, id: str, c: Clock) -> tuple[np.ndarray, list[str | None]]:
    """One price or spread at each frame. Blind takes the last published day, research the average of the week, which is worked out and not reported."""
    s = P.daily(repo, id)
    return last_published(s, "D", c) if c.blind else (P.weekly(s).reindex(c.weeks).to_numpy(), [])


def _prices(repo: Repo, product: str, c: Clock) -> list[dict]:
    out = []
    for id in price_ids(product):
        d, (values, days) = P.definition(id), price_at(repo, id, c)
        plain = isinstance(d, P.PriceDef)
        if np.isfinite(values).any():
            out.append({"id": id, "name": d.name, "unit": d.unit, "kind": "price" if plain else "spread", "key": d.key if plain else None,
                        "data_class": DataClass.REPORTED if plain and c.blind else DataClass.DERIVED, "values": _rounded(values, 3 if d.unit == "$/gal" else 2), "days": days,
                        "formula": None if plain else d.formula, "parts": [] if plain else _legs(repo, d, c, days)})
    parent = PRODUCTS[product].parent
    if (pump := RETAIL.get(product) or RETAIL.get(parent or "")) is not None:
        id, name, key = pump
        s = repo.get(key)
        values, days = last_published(s, "W", c) if c.blind else (s.reindex(c.weeks - pd.Timedelta(days=4)).to_numpy(), [])
        if np.isfinite(values).any():
            out.append({"id": id, "name": name, "unit": "$/gal", "kind": "retail", "key": key, "data_class": DataClass.REPORTED, "values": _rounded(values, 3), "days": days,
                        "formula": None, "parts": []})
    return out


def _legs(repo: Repo, d: P.SpreadDef, c: Clock, days: list[str | None]) -> list[dict]:
    """The prices inside a difference, in its own unit and on its own days, so that they add up."""
    shared, out = P.daily(repo, d.id).index, []
    for id, weight in d.legs:
        s = P.price(repo, id, d.unit).reindex(shared)
        shown = s.reindex(pd.DatetimeIndex(days)) if c.blind else P.weekly(s).reindex(c.weeks)
        out.append({"label": P.PRICES[id].short, "key": P.PRICES[id].key, "weight": round(weight, 4), "values": _rounded(shown.to_numpy(), 2),
                    "data_class": DataClass.REPORTED if c.blind else DataClass.DERIVED})
    return out


def weather(repo: Repo, c: Clock) -> list[dict]:
    """Heating and cooling degree days for each week, beside usual weather. BARREL averages NOAA's states into regions, so the figures are derived."""
    t = repo.table("degree_days", freq=["W"], basis=["observed"])
    t = t[(t["freq"] == "W") & (t["basis"] == "observed") & t["complete"].astype(bool) & t["region"].isin(F.FULL_REGIONS)
          & (t["period"] <= c.weeks[-1]) & (t["period"] >= c.weeks[0] - WEATHER_PAST)]
    if t.empty:
        return []
    wide = t.pivot(index="period", columns="region", values=["hdd", "cdd", "hdd_normal", "cdd_normal"]).sort_index().astype(float)
    actual = wide[["hdd", "cdd"]]
    # What earlier years make usual is known for every week, also for those in which NOAA has a gap.
    usual = F.SeasonalPanel(actual.reindex(actual.index.union(c.weeks)), WEATHER, start=c.weeks[0]).average() if c.blind else wide[["hdd_normal", "cdd_normal"]].set_axis(actual.columns, axis=1)
    actual, usual = actual.reindex(c.weeks), usual.reindex(c.weeks)
    if c.blind:
        known = pd.to_datetime(t.groupby("period")["known_at"].max(), utc=True).reindex(c.weeks)
        actual.loc[~(known.to_numpy(dtype="datetime64[ns]").astype("int64") / 1e9 <= c.stamps)] = np.nan
    return [{"region": r, "data_class": DataClass.DERIVED, "hdd": _rounded(actual["hdd", r], 0), "hdd_usual": _rounded(usual["hdd", r], 0),
             "cdd": _rounded(actual["cdd", r], 0), "cdd_usual": _rounded(usual["cdd", r], 0)}
            for r in F.FULL_REGIONS if ("hdd", r) in actual]


# ---------------------------------------------------------------------------
# Events and storms
# ---------------------------------------------------------------------------
def _events(repo: Repo, product: str, c: Clock, library: E.Library) -> list[dict]:
    """Every documented event that touches the product. A refinery sale changes only the owner, so it stays in the library."""
    until = None if repo.as_of is None else E.last_day(repo.as_of)
    rows = [_blind_event(e, c) if c.blind else _full_event(e, c, until) for e in library.events if e.category != "sale" and E.concerns(e, product)]
    return sorted((r for r in rows if r is not None), key=lambda r: (r["from_frame"], r["first_public"] or r["start"], r["id"]))


def _carried(e: E.Event, day: str, hindsight: bool) -> bool:
    """Whether to show an event that is older than the replay: it is still going on, or it is news of the last two weeks."""
    ago = lambda **span: (pd.Timestamp(day) - pd.DateOffset(**span)).date().isoformat()
    if e.end is not None and e.end <= day:
        return max(e.start, e.first_public or "") > ago(weeks=2)
    return (hindsight and e.end is not None) or e.start > ago(years=1)      # nobody knew an end that was still to come, and a year is long enough


def _blind_event(e: E.Event, c: Clock) -> dict | None:
    """An event as it unfolded: a plain title from the day it became public, then each fact when its source came out.

    A source can be older than the event: in March 2011 EIA wrote about Libya, and the oil release that followed came in June. Such a
    fact shows with the event and not before it, because the title above it would tell that something was about to happen.
    """
    first = c.frame_of(e.first_public)
    if first is None or (first == 0 and not _carried(e, c.days[0], hindsight=False)):
        return None
    begun = c.frame_of(e.start)
    updates = [_update(f, max(frame, first)) for f in e.facts if (frame := c.frame_of(f.public)) is not None]
    if begun is not None and begun > first:                       # it was announced before it happened
        updates.append(_begun(e, begun, e.start, e.start))
    known = begun is not None and begun <= first
    return {**_common(e, e.first_category, first, updates), "id": e.code, "title": e.blind_title, "regions": [e.region] if e.region else [],
            "start": e.start if known else None, "start_precision": e.start_precision if known else "day"}


def _full_event(e: E.Event, c: Clock, until: str | None) -> dict | None:
    """An event with everything the library knows, which is hindsight. A past view (``until``) gets only what was public by then."""
    opens = e.opens if until is None else e.start                 # an inexact start counts from its first day with hindsight, and from its last one in an earlier view
    first, told = c.frame_of(opens), None if until is None else E.known(e, until)
    if first is None or (first == 0 and not _carried(e, c.days[0], hindsight=until is None)) or (until is not None and told is None):
        return None
    updates = [_update(f, max(frame, first)) for f in (told.facts if told else e.facts) if (frame := c.frame_of(f.date)) is not None]
    if e.start_precision != "day":
        updates.append(_begun(e, first, opens, e.first_public))
    out = {**_common(e, e.first_category if told else e.category, first, updates), "start": e.start, "start_precision": e.start_precision}
    if told:
        return {**out, "id": e.code, "title": told.title, "regions": [e.region] if e.region else []}
    return {**out, "id": e.id, "title": e.name, "regions": list(e.regions), "end": e.end, "end_precision": e.end_precision if e.end else None, "to_frame": c.frame_of(e.end),
            "summary": e.summary}


def _common(e: E.Event, category: str, first: int, updates: list[dict]) -> dict:
    return {"kind": e.kind, "category": category, "category_name": E.CATEGORIES[category][0], "first_public": e.first_public, "from_frame": first, "to_frame": None,
            "end": None, "end_precision": None, "summary": None, "refinery_ids": list(e.refinery_ids),
            "updates": sorted(updates, key=lambda u: (u["frame"], u["date"], u["text"]))}


def _begun(e: E.Event, frame: int, day: str, public: str | None) -> dict:
    """That an event had begun, no more exact than its source."""
    text = {"day": "It began.", "by": f"It had begun {E.when(e.start, 'by')}."}.get(e.start_precision, f"It began {E.when(e.start, e.start_precision)}. The source gives no day.")
    return {"frame": frame, "date": day, "public": public, "kind": "start", "text": text, "source": None, "url": None}


def _update(f: E.Fact, frame: int) -> dict:
    return {"frame": frame, "date": f.date, "public": f.public, "kind": "fact", "text": E.say(f), "source": f.source.publisher, "url": f.source.url}


def storm_file() -> dict:
    path = get_settings().geo_dir / "storms.json"
    return _read_storms(path, path.stat().st_mtime_ns) if path.exists() else {"metadata": {}, "features": []}


def stamp() -> tuple:
    """Changes when an event file or the storm file does, so an answer built on the old one is dropped."""
    path = get_settings().geo_dir / "storms.json"
    return (*E.stamp(), path.stat().st_mtime_ns if path.exists() else None)


@lru_cache(maxsize=2)
def _read_storms(path: Path, changed: int) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _storms(repo: Repo, c: Clock, library: E.Library, storms: dict | None) -> dict:
    """Storm tracks that grow frame by frame.

    The file holds only storms that came near the United States. So blind waits until a storm is near, or until the
    library's event on it is public. An earlier track would give away where it was going.
    """
    past = repo.as_of is not None and not c.blind
    doc = storms if storms is not None else storm_file()
    opens, closes = f"{c.weeks[0] - pd.Timedelta(days=14):%Y-%m-%d}", f"{c.weeks[-1] + pd.Timedelta(days=14):%Y-%m-%d}"
    named = {(e.storm, e.season): e for e in library.events if e.storm}
    delay = ADVISORY_DELAY if c.blind else pd.Timedelta(0)
    out = []
    for feature in doc["features"]:
        p = feature["properties"]
        if p["times"][-1] < opens or p["times"][0] > closes:      # reading the times of every storm would take longer than all other parts
            continue
        times = pd.to_datetime(p["times"], utc=True) + delay
        stamps = times.to_numpy(dtype="datetime64[ns]").astype("int64") / 1e9
        if stamps[-1] < c.stamps[0] - 7 * 86400 or stamps[0] > c.stamps[-1]:
            continue
        event = named.get((p["name"], p["year"]))
        counts = np.searchsorted(stamps, c.stamps, side="right")
        before = np.r_[np.searchsorted(stamps, c.stamps[0] - 7 * 86400, side="right"), counts[:-1]]
        on = counts > before                                       # it moved since the frame before
        told = np.ones(len(c.stamps), dtype=bool)
        if c.blind or past:
            near = min((pd.Timestamp(n["from"]) for n in p["near"]), default=times[-1]).timestamp()
            stands = np.full(len(c.stamps), repo.as_of.timestamp()) if past else c.stamps
            told = np.array([event is not None and event.first_public is not None and event.first_public <= d
                             for d in ([E.last_day(repo.as_of)] * len(c.days) if past else c.days)])
            on &= (stands >= near) | told
        shown = np.flatnonzero(on)
        if not len(shown):
            continue
        first, last = int(shown[0]), int(shown[-1])
        line = feature["geometry"]["coordinates"][: int(counts[last])]
        linked = event is not None and told[first]                 # a link to an event that is not public yet would tell that this storm is going to matter
        out.append({"id": p["id"], "name": p["name"], "event_id": (event.code if c.blind or past else event.id) if linked else None, "from_frame": first,
                    "points_shown": [int(n) if visible else 0 for n, visible in zip(counts[first: last + 1], on[first: last + 1])],
                    "points": [[lon, lat, wind, at] for (lon, lat), wind, at in zip(line, p["wind_kt"], p["times"])]})
    return {"storms": sorted(out, key=lambda s: (s["from_frame"], s["id"])), "storm_source": doc["metadata"].get("source")}


# ---------------------------------------------------------------------------
# What a screen may show
# ---------------------------------------------------------------------------
_WEEKLY = ("values", "fill", "average_fill", "range_low", "range_high", "deviation_pct", "deviation", "average", "usual_low", "usual_high", "percentile", "change",
           "hdd", "hdd_usual", "cdd", "cdd_usual", "days")
_HAS_DATA = ("values", "hdd", "cdd")


def visible(body: dict, i: int) -> dict:
    """Everything that a screen may show at frame ``i``: that frame, the ones before it, and nothing else.

    A line without any figure so far, a route without any volume and an event that is not public yet do not exist at this frame.
    """
    month = body["month_of_week"][i]
    cut = lambda row, upto: {k: v[: upto + 1] if k in _WEEKLY else [cut(part, upto) for part in v] if k == "parts" else v for k, v in row.items()}
    seen = lambda rows, upto: [shown for row in rows if _any(shown := cut(row, upto))]
    monthly = lambda rows: [] if month is None else seen(rows, month)
    out = {k: v for k, v in body.items() if not isinstance(v, list) or k == "notes"}
    for k in ("dates", "clocks", "released", "release_basis", "headlines", "month_of_week"):
        out[k] = body[k][: i + 1]
    for k in ("months", "month_released"):
        out[k] = [] if month is None else body[k][: month + 1]
    for k in ("stocks", "totals", "utilization", "lines", "prices", "weather", "tightness"):
        out[k] = seen(body[k], i)
    out["balances"] = monthly(body["balances"])
    out["movements"] = [row for row in monthly(body["movements"]) if any(v for v in row["values"])]
    told = out.pop("alert_figures")
    out["alerts"] = [sorted(({**body["alerts"][n], "value": v, "usual": u, "fading": f} for n, v, u, f in zip(*week)), key=str)
                     for week in zip(body["alerts_at"][: i + 1], told["values"], told["usual"], told["fading"])]
    out["events"] = [{**e, "updates": [u for u in e["updates"] if u["frame"] <= i]} for e in body["events"] if e["from_frame"] <= i]
    storms = [(s, s["points_shown"][: i - s["from_frame"] + 1]) for s in body["storms"] if s["from_frame"] <= i]
    out["storms"] = [{**s, "points_shown": shown, "points": s["points"][: max(shown)]} for s, shown in storms]
    return out


def _any(row: dict) -> bool:
    return any(v is not None for k in _HAS_DATA if k in row for v in row[k])


def _number(x, digits: int) -> float | None:
    return round(float(x), digits) if np.isfinite(x) else None
