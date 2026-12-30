"""The published lines behind one change in the morning brief.

Each line carries its *effect*: how much of the change it accounts for, in the unit of the
change. The effects add up. This is arithmetic on published figures. It says which lines
moved, and never why they moved.

``balance_lines`` holds the same definitions as ``balances.compute``. That function builds
the whole history of a balance, which takes about a tenth of a second for each market. The
brief needs two weeks and a five-year average, so it reads only those. A test checks that
both give the same numbers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core.taxonomy import PADDS, DataClass
from ..store.repo import Repo
from . import balances as B
from . import brief_measures as M
from . import brief_text as X
from . import signal_features as F
from .brief_measures import Reading
from .lineage import series_ref

WEEK = pd.Timedelta(days=7)
TO_STOCK = 7 / 1000             # one kb/d for a week, in MMbbl
ADD_UP = "The effects are changes from the week before, and they add up to the change."
NO_SUPPLY = "EIA publishes no weekly supply or demand at this level, so there are no supply lines to show."


@dataclass(frozen=True)
class BalanceLine:
    """One line of a weekly balance: this week, last week and the five-year average for the week. Rates in kb/d."""

    id: str
    label: str
    sign: int                       # +1 adds to stocks, -1 takes from them
    value: float
    previous: float
    average: float
    data_class: DataClass
    ref: str | None


def _qty(value: float | None, unit: str, cls: DataClass, ref: str | None = None, note: str | None = None) -> dict:
    known = value is not None and not pd.isna(value)
    return {"value": round(float(value), 6) if known else None, "unit": unit, "data_class": cls if known else DataClass.UNAVAILABLE, "ref": ref if known else None, "period": None, "note": note}


def line(label: str, value: float | None, unit: str, cls: DataClass, *, ref: str | None = None, change: float | None = None, average: float | None = None,
         effect: float | None = None, region: str | None = None) -> dict:
    keep = lambda x: None if x is None or pd.isna(x) else round(float(x), 6)
    return {"label": label, "value": _qty(value, unit, cls, ref), "change": keep(change), "average": keep(average), "effect": keep(effect), "region": region}


def behind(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    """(lines, what their effects add up to). The list is empty where EIA publishes nothing below the figure, and the text says so."""
    s = r.subject
    if s.measure == "stocks":
        return _stocks(repo, r)
    if s.measure == "production":
        return _output(repo, r)
    if s.measure == "demand":
        return _demand(repo, r)
    if s.measure == "utilization":
        return _utilization(repo, r)
    if s.measure in {"price", "spread"}:
        return _legs(repo, r)
    if s.measure == "tightness":
        return _score(repo, r)
    if s.measure == "runs":
        return [], "Refinery runs are one published line."
    if s.measure == "imports":
        return _landed(repo, r) if s.region == "US" else ([], "The weekly report does not say which countries these imports came from. The monthly data does.")
    return [], "EIA publishes weekly exports for the whole country only, without a breakdown."


# ---------------------------------------------------------------------------
# Weekly balance
# ---------------------------------------------------------------------------
def balance_lines(repo: Repo, product: str, region: str, week: pd.Timestamp) -> dict[str, BalanceLine]:
    """Every line of one weekly balance, by id, plus ``stock_change``. Empty where EIA publishes no weekly balance."""
    if not B.supported(product, region, "W"):
        return {}
    index = pd.date_range(end=week, periods=52 * M.SPEC.years + 8, freq="7D", name="period")
    rows = (B.WEEKLY_US if region == "US" else B.WEEKLY_PADD)[product]
    get = lambda component, p: repo.series("W", component, p, region, start=index[0]).reindex(index).to_numpy()
    rates, meta = {}, {}
    for row in rows:
        parts = np.stack([t.sign * get(t.component, t.product) for t in row.terms])
        rates[row.id] = np.where(np.isnan(parts).all(axis=0), np.nan, np.nansum(parts, axis=0))
        single = row.data_class is DataClass.REPORTED
        meta[row.id] = (row.label, row.sign, row.data_class, series_ref(f"W.{row.terms[0].component}.{row.terms[0].product}.{region}", week) if single else None)
    stocks = B.stock_series(repo, product, region, "W").reindex(index).to_numpy()
    rates["stock_change"] = np.r_[np.nan, np.diff(stocks)] / TO_STOCK
    meta["stock_change"] = ("Net stock change", 0, DataClass.DERIVED, None)
    gap = sum(np.nan_to_num(row.sign * rates[row.id]) for row in rows) - rates["stock_change"]
    implied = B.closing_row(product, region, "W")
    closing, label, sign = (implied.id, implied.label, implied.sign) if implied else ("residual", "Rounding", -1)
    rates[closing], meta[closing] = -sign * gap, (label, sign, DataClass.DERIVED, None)
    frame = pd.DataFrame(rates, index=index)
    average = F.SeasonalPanel(frame, M.SPEC, start=week).average().to_numpy()[-1]
    refs = {i: m[3] or f"balance:W.{product}.{region}.{i}@{week:%Y-%m-%d}" for i, m in meta.items()}
    return {i: BalanceLine(i, m[0], m[1], frame[i].iloc[-1], frame[i].iloc[-2], average[k], m[2], refs[i]) for k, (i, m) in enumerate((c, meta[c]) for c in frame.columns)}


def _stocks(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    s = r.subject
    balance = {} if s.region == "CUSHING" else balance_lines(repo, s.product, s.region, r.date)
    if not balance:
        return [], NO_SUPPLY
    out = []
    for x in balance.values():
        if x.sign and not np.isnan(x.value) and x.id != "residual":
            out.append(line(x.label, x.value, "kb/d", x.data_class, ref=x.ref, change=x.value - x.previous, average=x.average, effect=x.sign * (x.value - x.average) * TO_STOCK))
    if s.product == "CRUDE" and s.region == "US":               # the reserve is outside commercial stocks, so a release adds to them
        out.append(_reserve(repo, r.date))
    if np.isnan(r.average) or any(x["effect"] is None for x in out):
        return out, "Some lines have too short a history for a five-year average, so their effects do not add up."
    gap = r.change - r.average
    rest = gap - sum(x["effect"] for x in out)
    if abs(rest) >= 0.05:
        out.append(line("Rounding and data gaps", None, "kb/d", DataClass.DERIVED, effect=rest))
    out.sort(key=lambda x: -abs(x["effect"]))
    # Where EIA publishes every line, they add up to within a few kb/d. It began weekly exports of ethanol only in May 2023, for example.
    short = " The line for data gaps is there because EIA did not publish every line in all five years." if abs(rest) >= 0.1 else ""
    return out, (f"Each effect is the line's gap to its five-year average for the week, turned into barrels. Together they give {X.signed(gap, 'MMbbl')} MMbbl: "
                 f"this week's change of {X.signed(r.change, 'MMbbl')} less the five-year average change of {X.signed(r.average, 'MMbbl')}.{short}")


def _reserve(repo: Repo, week: pd.Timestamp) -> dict:
    index = pd.date_range(end=week, periods=52 * M.SPEC.years + 8, freq="7D", name="period")
    release = -repo.series("W", "stocks_spr", "CRUDE", "US", start=index[0]).reindex(index).diff() / TO_STOCK
    average = float(F.SeasonalPanel(release.to_frame("spr"), M.SPEC, start=week).average().iloc[-1, 0])
    return line("Oil released from the Strategic Petroleum Reserve", release.iloc[-1], "kb/d", DataClass.DERIVED, change=release.iloc[-1] - release.iloc[-2], average=average,
                effect=(release.iloc[-1] - average) * TO_STOCK)


def _demand(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    balance, out = balance_lines(repo, r.subject.product, r.subject.region, r.date), []
    if not balance:
        return [], "BARREL has no weekly balance for all products together."
    for x in balance.values():
        sign = -1 if x.id in {"stock_change", "residual"} else 0 if x.id == "product_supplied" else x.sign
        change = x.value - x.previous
        if sign and not np.isnan(change) and not (x.id == "residual" and abs(change) < 0.5):
            out.append(line(x.label, x.value, "kb/d", x.data_class, ref=x.ref, change=change, average=x.average, effect=sign * change))
    out.sort(key=lambda x: -abs(x["effect"]))
    return out, f"{ADD_UP} EIA does not measure demand. It is what remains after these lines."


def _landed(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    """National imports by the region where they landed."""
    out, part = [], "commercial_imports" if r.subject.product == "CRUDE" else "imports"
    for p in PADDS:
        key = f"W.{part}.{r.subject.product}.{p}"
        now, before = pair(repo, key, r.date)
        if not np.isnan(now - before):
            out.append(line(f"Imports, {M.place(p)}", now, "kb/d", DataClass.REPORTED, ref=series_ref(key, r.date), change=now - before, effect=now - before, region=p))
    if not out:
        return [], "EIA did not publish these imports by region for this week."
    rest = r.change - sum(x["effect"] for x in out)
    if abs(rest) >= 0.5:
        out.append(line("Rounding and data gaps", None, "kb/d", DataClass.DERIVED, effect=rest))
    out.sort(key=lambda x: -abs(x["effect"]))
    return out, f"{ADD_UP} The weekly report does not say which countries the imports came from."


# ---------------------------------------------------------------------------
# Refining
# ---------------------------------------------------------------------------
def pair(repo: Repo, key: str, week: pd.Timestamp) -> tuple[float, float]:
    """(this week, last week) for one published series."""
    s = repo.get(key, start=week - WEEK, end=week)
    return float(s.get(week, np.nan)), float(s.get(week - WEEK, np.nan))


def _output(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    s, week = r.subject, r.date
    if s.product in {"CRUDE", "ETHANOL"}:
        return [], "EIA publishes this weekly figure without a breakdown."
    if s.product == "GASOLINE":
        out = []
        for label, product in (("Blending components used, less those made", "GASOLINE_BC"), ("Fuel ethanol blended", "ETHANOL")):
            key = f"W.refinery_inputs.{product}.{s.region}"
            now, before = pair(repo, key, week)
            out.append(line(label, now, "kb/d", DataClass.REPORTED, ref=series_ref(key, week), change=now - before, effect=now - before))
        if any(x["effect"] is None for x in out):
            return [], "EIA did not publish what went into finished gasoline for this week."
        made, change = r.value - sum(x["value"]["value"] for x in out), r.change - sum(x["change"] for x in out)
        out.insert(0, line("Finished gasoline beyond those inputs", made, "kb/d", DataClass.DERIVED, change=change, effect=change))
        return out, f"{ADD_UP} Finished gasoline includes blending at terminals, so it is not refinery output alone."
    key = f"W.refinery_inputs.CRUDE.{s.region}"
    now, before = pair(repo, key, week)
    if not (now > 0 and before > 0):
        return [], "EIA did not publish refinery runs for this week."
    rate, last = r.value / now, r.previous / before
    return [
        line("Crude runs", now, "kb/d", DataClass.REPORTED, ref=series_ref(key, week), change=now - before, effect=(now - before) * last),
        line(f"{X.capital(M.WORDS[s.product])} made, as a share of crude runs", 100 * rate, "%", DataClass.DERIVED, change=100 * (rate - last), effect=now * (rate - last)),
    ], ADD_UP


def _utilization(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    region, week = r.subject.region, r.date
    size = f"W.capacity_operable.CRUDE.{region}"
    capacity, before = pair(repo, size, week)
    if not (capacity > 0 and before > 0):
        return [], "EIA did not publish capacity for this week."
    out, inputs = [], 0.0
    for p in PADDS if region == "US" else (region,):
        key = f"W.gross_inputs.CRUDE.{p}"
        now, last = pair(repo, key, week)
        inputs += last
        out.append(line(f"Gross inputs, {M.place(p)}", now, "kb/d", DataClass.REPORTED, ref=series_ref(key, week), change=now - last, effect=100 * (now - last) / capacity, region=p))
    out.append(line("Operable capacity", capacity, "kb/d", DataClass.REPORTED, ref=series_ref(size, week), change=capacity - before, effect=100 * inputs * (1 / capacity - 1 / before)))
    out.sort(key=lambda x: -abs(x["effect"] or 0.0))
    return out, "The effects are in points and add up to the change, apart from rounding. This is a regional average, not the rate of any one refinery."


# ---------------------------------------------------------------------------
# Prices and scores
# ---------------------------------------------------------------------------
def _legs(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    from . import pricing as P

    s = r.subject
    if s.measure == "price":
        return [], "A spot price is one published number, so there are no lines behind it."
    d, out = P.SPREADS[s.id.split(".", 1)[1]], []
    days = P.spread(repo, d.id).index                           # the days when every price in the spread came out. A holiday in London is not one in New York
    last, first = days[days <= r.date][-1], days[days <= r.date - WEEK][-1]
    for leg, weight in d.legs:
        prices, info = P.price(repo, leg, d.unit), P.PRICES[leg]
        now, before = prices[last], prices[first]
        out.append(line(f"{info.short}{'' if abs(weight) == 1 else f' (weight {abs(weight):.2f})'}{', subtracted' if weight < 0 else ''}", now, d.unit,
                        DataClass.REPORTED, ref=series_ref(info.key, last), change=now - before, effect=weight * (now - before)))        # as published, though not always in the unit of its source
    return out, f"{d.formula}. The effects are changes over the week, and they add up to the change."


def _score(repo: Repo, r: Reading) -> tuple[list[dict], str]:
    from . import tightness as T

    h, out = T.history(repo, r.subject.product, r.subject.region).loc[r.date - WEEK: r.date], []
    for c in T.COMPONENTS:
        now, before = float(h[c.id].iloc[-1]), float(h[c.id].iloc[0])
        if not np.isnan(now):
            out.append(line(c.label, now, "points", DataClass.DERIVED, change=now - before, effect=now - before))
    out.sort(key=lambda x: -abs(x["effect"] or 0.0))
    return out, "Points that each part adds to a neutral score of 50. The effects are changes from the week before, and they add up to the change."
