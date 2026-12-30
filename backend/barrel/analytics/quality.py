"""What BARREL holds, how complete it is, how well it balances and what EIA has revised."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.taxonomy import COMPONENTS, PADDS, SUBPADDS, Kind
from ..core.units import days_in_months
from ..store.frames import read_table, tables
from ..store.repo import Repo

STEP = {"W": 7, "M": 30.44, "A": 365.25}
#: From this month on, BARREL tests how well the monthly balances close.
BALANCED_SINCE = "2010-01-31"
MATRIX = ("US", *PADDS, *SUBPADDS)

# Why a cell of the coverage table is empty. First match wins: (frequency, products, components, regions, reason).
REASONS = (
    ("W", None, {"product_supplied"}, None, "EIA publishes weekly demand for the US only."),
    ("W", None, {"exports"}, None, "EIA publishes weekly exports for the US only."),
    ("W", None, {"net_receipts"}, None, "Movements between regions are published monthly, not weekly."),
    ("W", None, {"stock_change"}, None, "EIA publishes weekly stock levels; BARREL works out the change."),
    ("M", None, {"stocks_terminal"}, set(SUBPADDS), "EIA publishes month-end stocks at refineries, terminals and gas plants for whole regions and for single states."),
    (None, None, None, set(SUBPADDS), "For parts of the East Coast, EIA publishes only stocks of some products, prices, and what arrives by tanker and barge from the Gulf Coast."),
    (None, None, {"net_receipts", "receipts", "shipments"}, {"US"}, "Receipts between regions cancel out for the US as a whole."),
    ("W", {"CRUDE"}, {"stocks_end"}, set(PADDS), "By region, EIA publishes weekly crude stocks without the Strategic Petroleum Reserve. They are in the line Commercial crude stocks."),
    ("W", {"CRUDE"}, {"imports"}, set(PADDS), "By region, EIA publishes weekly crude imports without those for the Strategic Petroleum Reserve. They are in the line Commercial crude imports."),
    ("W", {"CRUDE"}, {"stocks_spr"}, set(PADDS), "EIA publishes the weekly level of the Strategic Petroleum Reserve for the US only. All of its sites are on the Gulf Coast."),
    ("M", {"CRUDE"}, {"stocks_spr"}, set(PADDS), "All sites of the Strategic Petroleum Reserve are on the Gulf Coast."),
    ("W", {"CRUDE"}, {"field_production"}, set(PADDS), "EIA publishes weekly crude production for the US as a whole, not by region."),
    ("W", None, {"days_supply"}, set(PADDS), "EIA publishes weekly days of supply for the US only."),
    ("W", None, {"adjustments"}, set(PADDS), "EIA publishes its weekly adjustment for the US only."),
    ("W", {"TOTAL"}, {"stocks_end"}, set(PADDS), "EIA publishes weekly stocks of all petroleum together for the US only."),
)

# Lines on which nothing may move for a while. EIA's monthly report then leaves the month out, so a blank there is no fault.
QUIET = {"imports", "exports", "receipts", "shipments", "net_receipts", "biofuel_production", "capacity_idle", "adjustments", "transfers"}


def reason_missing(freq: str, component: str, region: str, product: str | None = None) -> str:
    for f, products, components, regions, text in REASONS:
        if (f in (None, freq)) and (products is None or product in products) and (components is None or component in components) and (regions is None or region in regions):
            return text
    return "EIA does not publish this combination."


def coverage(repo: Repo, product: str, freq: str) -> list[dict]:
    """One row for each measure and region: the period covered, the gaps inside it, and the reason for what is missing.

    Prices belong to a trading hub or to a grade of crude, so they have no place in a table of regions. A view of the past leaves
    out the measures that EIA began to publish later.
    """
    held = {(i.component, i.region): i.key for i in repo.find(freq=freq, product=product) if not i.partner and i.region in MATRIX}
    figures = {place: s for place, key in held.items() if len(s := repo.get(key))}
    latest, rows = repo.latest_period(freq), []
    for component in [c for c, about in COMPONENTS.items() if about.kind is not Kind.PRICE and any(place[0] == c for place in figures)]:
        for region in MATRIX:
            key, series = held.get((component, region)), figures.get((component, region))
            if series is None:
                reason = reason_missing(freq, component, region, product) if key is None else "EIA lists this line and gives no figure for it." if repo.as_of is None else "EIA had published no figure for this line by the date on screen."
                rows.append({"component": component, "region": region, "status": "none", "reason": reason})
                continue
            periods = series.index
            gaps, silent = holes(periods, freq), _expected(periods[-1], latest, freq) - 1
            # A line that has been quiet for longer before may well speak again. Any other has stopped.
            ended = silent > 3 and not (_may_be_quiet(freq, component) and silent <= max((n for *_, n in gaps), default=0))
            missing = sum(n for *_, n in gaps)
            rows.append({"component": component, "region": region, "status": "ended" if ended else "gaps" if missing or silent > 0 else "complete", "key": key,
                         "start": periods[0], "end": periods[-1], "observations": len(periods), "zeros": int((series == 0).sum()), "missing": missing,
                         "silent": max(silent, 0), "gaps": gaps,
                         "reason": _reason_gaps(freq, component, periods[-1], missing, silent, ended)})
    return rows


def holes(periods: pd.DatetimeIndex, freq: str) -> list[tuple[pd.Timestamp, pd.Timestamp, int]]:
    """Runs of periods without a figure between the first and the last one: first and last missing period, and how many."""
    if freq == "M":
        steps = np.diff(periods.year * 12 + periods.month)
    else:
        steps = np.rint(np.diff(periods.to_numpy()) / np.timedelta64(1, "D") / STEP[freq]).astype(int)
    unit = pd.offsets.MonthEnd(1) if freq == "M" else pd.Timedelta(days=7)
    return [(periods[i] + unit, periods[i + 1] - unit, int(steps[i]) - 1) for i in np.flatnonzero(steps > 1)]


def _may_be_quiet(freq: str, component: str) -> bool:
    return freq == "M" and component in QUIET


def _reason_gaps(freq: str, component: str, last: pd.Timestamp, missing: int, silent: int, ended: bool) -> str | None:
    """What is known about the periods without a figure. Where EIA gives no reason, that is what it says."""
    step, then = ("month", f"{last:%B %Y}") if freq == "M" else ("week", f"the week ending {last.day} {last:%B %Y}")
    quiet = "EIA leaves a month out when it has nothing to report. BARREL keeps the blank and never fills it with zero." if _may_be_quiet(freq, component) else ""
    if ended:
        return f"The last figure is for {then}." + (f" {quiet}" if quiet and missing else "")
    if silent > 0:
        return f"Nothing reported since {then}. {quiet}" if quiet else f"The last figure is for {then}. Later ones are not out yet, or EIA has left them out."
    if missing:
        return quiet or (f"EIA's file has no figure for this {step} and gives no reason. BARREL keeps it blank." if missing == 1 else
                         f"EIA's file has no figure for these {step}s and gives no reason. BARREL keeps them blank.")
    return None


def _expected(first: pd.Timestamp, last: pd.Timestamp, freq: str) -> int:
    if freq == "M":
        return (last.year - first.year) * 12 + last.month - first.month + 1
    return round((last - first).days / STEP[freq]) + 1


# Lines that EIA publishes both weekly and monthly. Its adjustment is left out: it is a remainder, so a gap in it says nothing.
BOTH = ("field_production", "refinery_production", "biofuel_production", "refinery_inputs", "gross_inputs", "utilization", "imports", "commercial_imports", "exports",
        "product_supplied", "stocks_end", "stocks_commercial")


def weekly_against_monthly(repo: Repo, product: str, since: str = "2021-01-31", at_least: int = 60) -> list[dict]:
    """How far the weekly report was from the monthly one that followed, for every line that EIA publishes both ways.

    The weekly report rests on a sample of companies, and the monthly one is more complete. To compare them, a
    weekly rate is averaged over the days of the month, and a stock level is read on a straight line between the
    two nearest Fridays. The comparison starts in January 2021, or for a view of the past ``at_least`` months back.
    """
    keys = {(i.freq, i.component, i.region): i.key for f in "WM" for i in repo.find(freq=f, product=product) if not i.partner}
    months = pd.date_range(min(pd.Timestamp(since), repo.latest_period("M") - pd.offsets.MonthEnd(at_least - 1)), repo.latest_period("M"), freq="ME")
    rows = []
    for component in BOTH:
        for region in MATRIX:
            week, month = keys.get(("W", component, region)), keys.get(("M", component, region))
            if not week or not month:
                continue
            weekly, monthly = as_months(repo.get(week), COMPONENTS[component].kind, months), repo.get(month).reindex(months)
            both = pd.DataFrame({"weekly": weekly, "monthly": monthly}).dropna()
            if len(both) < 12 or not both.monthly.abs().mean():
                continue
            gap = both.weekly - both.monthly
            most = gap.abs().idxmax()
            rows.append({"component": component, "region": region, "week_key": week, "month_key": month, "months": both, "gap": gap, "typical": gap.abs().mean(),
                         "typical_pct": 100 * gap.abs().mean() / both.monthly.abs().mean(), "lean": gap.mean(), "largest": gap[most], "largest_period": most})
    return rows


def as_months(weekly: pd.Series, kind: Kind, months: pd.DatetimeIndex) -> pd.Series:
    """What the weekly report said about each month. A month with a missing week stays empty."""
    if kind is Kind.STOCK:
        day = lambda x: x.to_numpy().astype("datetime64[D]").astype(float)
        if len(weekly) < 2:
            return pd.Series(np.nan, months)
        return pd.Series(np.interp(day(months), day(weekly.index), weekly.to_numpy(), left=np.nan, right=np.nan), months)
    days = pd.date_range(months[0].replace(day=1), months[-1])
    friday = days + pd.to_timedelta((4 - days.weekday) % 7, unit="D")
    by_month = pd.Series(weekly.reindex(friday).to_numpy(), days).groupby(days + pd.offsets.MonthEnd(0))
    return by_month.mean().where(by_month.count() == days_in_months(months)).reindex(months)


def closing(repo: Repo, rounding: float, since: str = BALANCED_SINCE) -> pd.DataFrame:
    """How well the monthly balances of each product close, over the US and every PADD: the months, the usual gap in kb, and how many months miss by more than ``rounding``."""
    t = repo.table("balance_residuals")
    t = t[(t.period >= since) & t.residual.notna()]
    t = t.assign(gap=t.residual.abs(), outside=t.residual.abs() > rounding)
    by_product = t.groupby("product", observed=True)
    return pd.DataFrame({"months": by_product.size(), "median": by_product.gap.median(), "p99": by_product.gap.quantile(0.99), "outside": by_product.outside.sum()}).sort_index()


def largest_gaps(repo: Repo, since: str = "2015-01-01", top: int = 25) -> pd.DataFrame:
    """Months where supply minus disposition misses the reported stock change by most, as a daily rate."""
    t = repo.table("balance_residuals")
    t = t[(t.period >= since) & t.residual.notna()].copy()
    t["kbd"] = t.residual / days_in_months(pd.DatetimeIndex(t.period))
    order = t.kbd.abs().sort_values(ascending=False, kind="stable").index[:top]
    return t.loc[order, ["product", "region", "period", "residual", "kbd", "reported_components"]]


def figures_seen(folder: Path, key: str, period: pd.Timestamp, until: datetime | None = None) -> list[dict]:
    """What EIA has said over time about one week of one series, as this installation saw it, oldest first. Empty if it never changed."""
    seen, found = [], []
    for path in tables(folder, "weekly_*") if key.startswith("W.") else ():
        if path.name.split("_")[1] >= f"{period:%Y%m%d}":            # earlier copies end before this week
            t = read_table(path, filters=[("key", "==", key), ("period", "==", period)])
            seen += zip(t.seen_at.astype(str), t.native)
    for at, value in sorted(seen):
        if until is not None and pd.Timestamp(at) > pd.Timestamp(until):
            break
        if not found or not np.isclose(found[-1]["value"], value, equal_nan=True):
            found.append({"seen_at": at, "value": value})
    return found if len(found) > 1 else []


def revisions(folder: Path, top: int = 40, until: datetime | None = None) -> dict:
    """Compare the two latest copies of the weekly data that this installation has seen, or had seen by ``until``.

    EIA does not offer past vintages for download, so there is nothing to compare until
    the second refresh with new data.
    """
    copies = []
    for path in tables(folder, "weekly_*"):
        t = read_table(path)
        seen_at = str(t.seen_at.iloc[0]) if len(t) else ""
        if until is None or (seen_at and pd.Timestamp(seen_at) <= pd.Timestamp(until)):
            copies.append((seen_at, path.name, t))
    copies.sort(key=lambda c: c[0])
    out = {"copies": [{"name": n, "seen_at": s, "observations": len(t)} for s, n, t in copies], "compared": 0, "changed": 0, "rows": []}
    if len(copies) < 2:
        return out
    (_, _, old), (_, _, new) = copies[-2:]
    both = old.merge(new, on=["key", "period"], suffixes=("_old", "_new"))
    changed = both[~np.isclose(both.native_old, both.native_new, equal_nan=True)].copy()
    changed["difference"] = changed.native_new - changed.native_old
    changed["relative"] = (changed.difference / changed.native_old.abs().replace(0, np.nan)).abs()
    changed = changed.sort_values("relative", ascending=False, kind="stable")
    out.update(compared=len(both), changed=len(changed), rows=changed.head(top)[["key", "period", "native_old", "native_new", "difference"]].to_dict("records"))
    return out
