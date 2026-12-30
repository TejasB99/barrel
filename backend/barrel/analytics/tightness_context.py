"""Four readings that belong beside the tightness score and not inside it.

Twelve inputs were considered for the score. ``INPUTS`` says what became of each one. Eight are
part of the score. The other four are here: refinery utilization, dependence on other regions,
disruptions and the regional price. Each has a percentile like the parts of the score, the reason
why it stays out, and a test. The test gives it a tenth of the weight, takes that from the five
parts, and looks at what changes (``trial``, run by ``train_signals.test_tightness``).

Every reading of a week uses only what was public when that week's report came out.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core.calendar import release_for
from ..core.taxonomy import PADDS, SUBPADDS, DataClass
from ..store.edition import left_out
from ..store.repo import Repo
from . import analogs, events, flow_data
from . import signal_features as F
from . import tightness as T
from .lineage import series_ref
from .seasonality import Spec

WEIGHT = 0.1                # what a reading gets in the test, the same as the smallest part of the score
DISRUPTION_WEEKS = 13
#: Events that can take barrels or a route away. The library's other kinds are policy, demand, sales and plants that start or change.
DISRUPTIONS = frozenset({"hurricane", "winter_storm", "pipeline", "refinery", "logistics", "geopolitical", "fire", "outage", "planned_maintenance", "closure"})
#: Filed under those kinds, but not a disruption: a pipeline that opened, a waiver that freed ships, and a shortage, which is the outcome itself.
NOT_DISRUPTIONS = frozenset({"trans-mountain-expansion-2024", "jones-act-waiver-2026", "distillate-shortage-2022"})


@dataclass(frozen=True)
class Input:
    """One input that was considered, and the part of the score that holds it. None where it stands beside the score."""

    id: str
    label: str
    part: str | None
    note: str


INPUTS: tuple[Input, ...] = (
    Input("inventory_deviation", "Inventory deviation", "inventories", "Stocks against the same weeks of the last five years."),
    Input("days_of_supply", "Days of supply", "cover", "Stocks divided by what leaves."),
    Input("inventory_momentum", "Inventory momentum", "momentum", "The change in stocks over four weeks."),
    Input("production", "Domestic production changes", "supply", "Production is part of supply."),
    Input("utilization", "Refinery utilization", None, "It works through supply for products and through outflow for crude, so both are counted already."),
    Input("dependence", "Domestic receipt dependency", None, "It says who would suffer from a broken link, not how tight this week is."),
    Input("import_availability", "Import availability", "supply", "Imports that arrived are part of supply. EIA publishes nothing about cargoes that could still come."),
    Input("export_pressure", "Export pressure", "outflow", "Exports are part of outflow. For a PADD they are inside the implied figure."),
    Input("product_supplied", "Product supplied changes", "outflow", "Implied demand is part of outflow. For crude, refinery runs take its place."),
    Input("seasonal_demand", "Seasonal demand", "outflow", "Every part is compared with the same weeks of earlier years, so the season is taken out before it counts."),
    Input("disruptions", "Verified disruption exposure", None, "People chose the events later, and the library holds more of the recent years."),
    Input("price", "Regional price structure", None, "The score is tested against prices, so prices must stay outside it."),
)

READINGS: tuple[T.Component, ...] = (
    T.Component("utilization", "Refinery utilization, four-week average", 0.0, -1, "%", "Refineries that run less make less of every product. For crude, higher runs use more of it.", "Utilization is lower", "Utilization is higher"),
    T.Component("dependence", "Supply from other US regions, 12 months", 0.0, +1, "% of supply", "A region that leans on other regions feels a broken pipeline or a late cargo sooner.", "Dependence on other regions is lower", "Dependence on other regions is higher"),
    T.Component("disruptions", f"Disruptions that began in the last {DISRUPTION_WEEKS} weeks", 0.0, +1, "events", "Storms, fires and closed routes take barrels away.", "There were fewer disruptions", "There were more disruptions"),
    T.Component("price", "Price spread", 0.0, +1, "$/bbl", "A region that needs barrels pays more than its neighbour.", "The spread is narrower", "The spread is wider"),
)
IDS: tuple[str, ...] = tuple(c.id for c in READINGS)
#: How each reading is made, for a reader who asks where the figure comes from.
HOW: dict[str, str] = {
    "utilization": "The average of the last four weekly rates that EIA publishes for all refineries of the region together.",
    "dependence": "Receipts from other US regions as a share of supply, over the latest 12 months that were public by then. Supply is production, imports and these receipts.",
    "disruptions": f"Events in BARREL's library that can take barrels or a route away here, that began in the last {DISRUPTION_WEEKS} weeks and that were public when the week's report came out.",
    "price": "The first price less the second, both weekly averages, in dollars a barrel. A barrel holds 42 gallons.",
}
#: Why each reading stays outside the score. The test result follows it on screen.
LEFT_OUT: dict[str, str] = {
    "utilization": "Left out because it is counted already. What refineries make is part of supply, and what they run is the outflow of crude.",
    "dependence": "Left out because it is an exposure, not a condition. It moves once a month, about two months late, and days of cover already counts average receipts.",
    "disruptions": "Left out because people chose these events later, and the library holds more of the recent years. A weight would lift today's score against the past for that reason alone.",
    "price": "Left out because the score is tested against prices. A price inside it would pass that test by itself. EIA also has daily spot prices for three places only, so most regions borrow one.",
}


def direction(c: T.Component, product: str) -> int:
    """+1 when a high value is tight. High runs loosen the market for products and tighten it for crude."""
    return -c.tight if c.id == "utilization" and product == "CRUDE" else c.tight


# ---------------------------------------------------------------------------
# The readings, week by week
# ---------------------------------------------------------------------------
def readings(repo: Repo, product: str, region: str) -> pd.DataFrame:
    """The four readings in their own units, for every week. Missing where BARREL has no source for one."""
    T.check(product, region)

    def build() -> pd.DataFrame:
        d = F.lines(repo, product, region)
        return pd.DataFrame({"utilization": d["utilization"].rolling(4, min_periods=4).mean() if "utilization" in d else np.nan, "dependence": _dependence(repo, product, region),
                             "disruptions": _disruptions(repo, product, region)[0], "price": _spread(repo, product, region)}, index=d.index)

    return F.cached(repo, ("tightness context", product, region, events.stamp()), build)


def percentiles(repo: Repo, product: str, region: str, spec: Spec = Spec()) -> pd.DataFrame:
    """Where each reading stands against comparable weeks, 0 to 100. High is high here, whatever that means for the market."""
    return F.cached(repo, ("tightness context percentiles", product, region, events.stamp(), spec), lambda: F.SeasonalPanel(readings(repo, product, region), spec).percentile())


def _dependence(repo: Repo, product: str, region: str) -> pd.Series:
    """Receipts from other regions as a share of supply over the latest 12 months already published. The flows screen shows the same share by month."""
    index = F.weekly_index(repo)
    monthly = flow_data.supply_frame(repo, product, region) if region in PADDS else None
    if monthly is None or monthly["receipts"].notna().sum() < 12:
        return pd.Series(np.nan, index=index)
    whole = monthly[["receipts", "supply"]].dropna()
    return F.as_published(repo, 100 * F.year_average(whole["receipts"]) / F.year_average(whole["supply"]))


def _disruptions(repo: Repo, product: str, region: str) -> tuple[pd.Series, list[events.Event]]:
    """(how many had begun within the last 13 weeks and were public, the events counted, newest first). An event without a day of first news cannot be placed in time, so it is left out."""
    index = F.weekly_index(repo)
    published = F.cached(repo, ("report days",), lambda: np.array([_report_day(w) for w in index]))

    def build() -> tuple[pd.Series, list[events.Event]]:
        count, used = np.zeros(len(index)), []
        for e in events.library().events:
            if e.category not in DISRUPTIONS or e.id in NOT_DISRUPTIONS or not e.first_public or not events.concerns(e, product) or not (region == "US" or region in e.regions):
                continue
            on = np.asarray((index >= pd.Timestamp(e.start)) & (index < _until(e))) & (published >= e.first_public)
            if on.any():
                count += on
                used.append(e)
        return pd.Series(count, index=index), used

    return F.cached(repo, ("disruptions", product, region, events.stamp()), build)


def _until(e: events.Event) -> pd.Timestamp:
    return pd.Timestamp(e.start) + pd.Timedelta(weeks=DISRUPTION_WEEKS)


def _report_day(week: pd.Timestamp) -> str:
    return release_for("W", week.date()).at.date().isoformat()


def _spread(repo: Repo, product: str, region: str) -> pd.Series:
    index, p = F.weekly_index(repo), _price(product, region)
    if p is None:
        return pd.Series(np.nan, index=index)
    here, there = (analogs._dollars_per_barrel(repo, "W", key) for key in (p.key, p.versus))
    return (here - there).reindex(index)


def _price(product: str, region: str) -> analogs.Price | None:
    """The spread that fits a market best. Below PADD level it is the one of the East Coast. EIA has no daily spot price for residual fuel oil."""
    return None if product == "RESID" else analogs.price_of(product, "P1" if region in SUBPADDS else region)


# ---------------------------------------------------------------------------
# Answer for the screen
# ---------------------------------------------------------------------------
def with_reading(pct: np.ndarray, reading: np.ndarray, weights: dict[str, float], weight: float = WEIGHT) -> np.ndarray:
    """The score if one reading had part of the weight. ``pct`` is weeks by parts and ``reading`` one value for each week, both turned so that 100 is tight.

    Missing where the score itself or the reading is missing.
    """
    score, share = T.combine(pct, T._vector(weights))
    left = (1 - weight) * share[:, 0]
    return (left * score[:, 0] + weight * reading) / (left + weight)


def context(repo: Repo, product: str, region: str, at: str | pd.Timestamp | None = None, weights: dict[str, float] | None = None, spec: Spec = Spec()) -> list[dict]:
    """The four readings in one week, each with its percentile, why it is left out and what it would change."""
    weights = weights or dict(T.DEFAULT_WEIGHTS)
    raw, pct = readings(repo, product, region), percentiles(repo, product, region, spec)
    raw = raw.loc[: pd.Timestamp(at)] if at is not None else raw
    when = raw.index[-1]
    parts, out = T.percentiles(repo, product, region, spec).loc[[when], list(T.IDS)].to_numpy(), []
    average = F.SeasonalPanel(raw.tail(52 * (spec.years + 1) + 10), spec, start=when).average().iloc[-1]
    for c in READINGS:
        value, share = T._num(raw[c.id].get(when)), T._num(pct[c.id].get(when))
        tight = None if share is None else share if direction(c, product) > 0 else 100 - share
        p = _price(product, region) if c.id == "price" else None
        out.append({
            "id": c.id, "label": p.spread if p else c.label, "unit": c.unit, "value": value, "average": T._num(average[c.id]), "percentile": share, "tightness": tight,
            "data_class": DataClass.UNAVAILABLE if value is None else DataClass.DERIVED,
            "score_with": None if tight is None else T._num(with_reading(parts, np.array([tight]), weights)[0]),
            "sentence": _say(repo, c, value, share, product, region, when), "why": c.why, "left_out": LEFT_OUT[c.id], "test": tested(c.id, product, region),
            "definition": HOW[c.id], "inputs": [] if value is None else _made_of(repo, c.id, product, region, when)})
    return out


def _made_of(repo: Repo, id: str, product: str, region: str, when: pd.Timestamp) -> list[dict]:
    """The figures that a reading was worked out from, in EIA's units, each with the reference that opens it if there is one."""
    def published(key: str, week: pd.Timestamp, label: str | None = None) -> dict:
        info = repo.info(key)
        return {"label": label or info.source_name, "value": float(repo.get(key)[week]), "unit": info.unit, "data_class": DataClass.REPORTED, "ref": series_ref(key, week)}

    if id == "utilization":
        key = F.series_keys(product, region)["utilization"]
        return [published(key, week, f"Utilization, week ending {F.day(week)}") for week in repo.get(key).loc[:when].index[-4:]]
    if id == "dependence":
        monthly = flow_data.supply_frame(repo, product, region)[["receipts", "supply"]].dropna()
        monthly = monthly.loc[[F._published("M", m.date()) <= F._published("W", when.date()) for m in monthly.index]]
        span = f"average of the 12 months to {monthly.index[-1]:%B %Y}"
        return [{"label": f"{name}, {span}", "value": round(float(F.year_average(monthly[c]).iloc[-1]), 6), "unit": "kb/d", "data_class": DataClass.DERIVED, "ref": None} for c, name in (("receipts", "Receipts from other US regions"), ("supply", "Supply"))]
    p = _price(product, region) if id == "price" else None
    return [published(f"W.{key}", when) for key in (p.key, p.versus)] if p else []


def _say(repo: Repo, c: T.Component, value: float | None, share: float | None, product: str, region: str, when: pd.Timestamp) -> str:
    if value is None:
        return "Not available. " + {
            "utilization": "EIA publishes refinery utilization for a PADD, not below it." if region in SUBPADDS else "EIA did not report utilization for every one of these weeks.",
            "dependence": "For the whole country, movements between regions cancel out." if region == "US" else "EIA does not publish enough about this region's supply.",
            "price": "EIA publishes no daily spot price for residual fuel oil." if product == "RESID" else str(left_out("spot_prices")) if repo.edition == "public" else "EIA had not published a price for this week.",
        }.get(c.id, "There is no source for this week.")
    if c.id == "disruptions":
        return _name_events(repo, product, region, when, int(value))
    if share is None:
        return "There are fewer than three earlier years to compare with."
    return T._sentence(c, value, share, region, product)


def _name_events(repo: Repo, product: str, region: str, when: pd.Timestamp, count: int) -> str:
    """The events themselves. A view of the past gets the plain titles, because a name can say how an event ended."""
    if not count:
        return f"The event library has no disruption that began in the {DISRUPTION_WEEKS} weeks before."
    now = [e for e in _disruptions(repo, product, region)[1] if e.first_public <= _report_day(when) and pd.Timestamp(e.start) <= when < _until(e)]
    named = [e.name if repo.as_of is None else e.blind_title for e in now[:3]]
    return f"{'One disruption' if count == 1 else f'{count} disruptions'} began in the last {DISRUPTION_WEEKS} weeks: {'; '.join(named)}{'; and others' if count > 3 else ''}."


def tested(id: str, product: str, region: str) -> str | None:
    """What a tenth of the weight on this reading changes, from the stored test. None where the test has not run or has no such market."""
    found = T.stored_test().get("inputs", {}).get(id, {}).get("markets", {}).get(f"{product}.{region}")
    if not found:
        return None
    text = f"With a tenth of the weight, it would move the score by {found['move']:.1f} points in a typical week and change its band in {found['other_band']:.0f}% of weeks. "
    link = found["next_price"]
    if link["change"] is None:
        return text + "There is too little history to test it against later prices."
    ends = f"rank correlation {_two(link['after'])} instead of {_two(link['before'])}"
    if T._clear(link):
        return text + f"Tight scores would then be followed by slightly {'firmer' if T._clear(link) > 0 else 'weaker'} prices than they are now ({ends})."
    return text + f"The score would say nothing new about later prices ({ends})."


def _two(v: float) -> str:
    return f"{round(v, 2) + 0.0:.2f}".replace("-", "\u2212")


def trial(repo: Repo, product: str, region: str, later: pd.Series, spread_now: pd.Series, draws: int = 1000) -> dict[str, dict]:
    """What a tenth of the weight on each reading would have changed since 2010 in one market.

    ``later`` is the price change that followed each week, ``spread_now`` the percentile of the
    spread in the same week. Both scores are compared on exactly the same weeks. The price is
    not compared with itself, so its second test is missing.
    """
    pct, own = T.percentiles(repo, product, region).loc[T.HISTORY_START:, list(T.IDS)], percentiles(repo, product, region).loc[T.HISTORY_START:]
    out = {}
    for c in READINGS:
        id, reading = c.id, own[c.id] if direction(c, product) > 0 else 100 - own[c.id]
        if reading.notna().sum() < 150:
            continue
        before = pd.Series(T.combine(pct.to_numpy(), T._vector(T.DEFAULT_WEIGHTS))[0][:, 0], index=pct.index).where(reading.notna())
        after = pd.Series(with_reading(pct.to_numpy(), reading.to_numpy(), T.DEFAULT_WEIGHTS), index=pct.index).where(before.notna())
        both = pd.concat([before, after], axis=1).dropna().to_numpy()
        out[id] = {"weeks": len(both), "move": float(np.median(np.abs(both[:, 1] - both[:, 0]))), "other_band": 100 * float(np.mean([T.band(a)[0] != T.band(b)[0] for a, b in both])),
                   "next_price": link_change(before, after, later.reindex(pct.index), draws=draws),
                   "spread_now": link_change(before, after, spread_now.reindex(pct.index), draws=draws) if id != "price" else None}
    return out


def link_change(before: pd.Series, after: pd.Series, other: pd.Series, block: int = 26, draws: int = 1000, seed: int = 11) -> dict:
    """How much the rank correlation with ``other`` changes from one score to the next, with a 95% range.

    Both scores are drawn in the same half-year blocks, so what they share cancels out.
    """
    data = pd.concat([before, after, other], axis=1).dropna().rank().to_numpy()
    n = len(data)
    if n < 150:
        return {"weeks": n, "before": None, "after": None, "change": None, "low": None, "high": None}

    def links(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        x = x - x.mean(axis=-2, keepdims=True)
        size = np.sqrt(np.sum(x**2, axis=-2))
        return tuple(np.sum(x[..., k] * x[..., 2], axis=-1) / (size[..., k] * size[..., 2]) for k in (0, 1))

    starts = np.random.default_rng(seed).integers(0, n - block + 1, size=(draws, int(np.ceil(n / block))))
    a, b = links(data[(starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n]])
    first, second = links(data)
    return {"weeks": n, "before": float(first), "after": float(second), "change": float(second - first), "low": float(np.percentile(b - a, 2.5)), "high": float(np.percentile(b - a, 97.5))}
