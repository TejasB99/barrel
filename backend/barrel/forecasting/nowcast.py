"""What the next weekly report is likely to show.

    python -m barrel.forecasting.nowcast             print the estimates for the next report
    python -m barrel.forecasting.nowcast --record    and write them to the ledger, if that report is not out yet

Run it from the ``backend`` folder. Train it first with ``python -m barrel.training --only nowcast``.

A weekly report covers the week that ended on the Friday before it. By the time the report
comes out, that week's weather and most of its prices are public. The nowcast uses them,
together with everything in the last report.

How an estimate is made
-----------------------
1. The models of the weekly forecasts, one week ahead, get every input that is public now.
2. The estimate is a weighted average of the best of them. The weights come from 2015 to 2021.
3. Where that average did not beat the best simple rule by 2% in those years, the series uses
   the rule.
4. The US figure must equal the sum of the five PADDs (for utilization, their average weighted
   by capacity). The gap between them is shared out: an estimate that usually misses by more
   moves by more.

The bands and the chance of a build come from the nowcast's own misses over the last five
years. ``nowcast_train.py`` does the fitting and the testing.

``nowcast(repo)`` works for any point in time. For a past date it returns the stored
walk-forward estimate, from models that had seen nothing published after the first weeks of
that year. The test makes each estimate one hour before the report. For a date between two
reports it uses a second stored estimate instead, made with only what was public when the
earlier report came out.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import APP_VERSION
from ..core.calendar import EASTERN, Release, wpsr_release
from ..core.taxonomy import PRODUCTS
from ..store.repo import Repo, get_repo
from ..training import NOT_TRAINED
from . import models as M
from . import validation as V
from . import weekly as W
from .features import _BRENT, _SPOT, _WTI, FEATURES, WEATHER_NORMAL, WEATHER_REGION, WEEK, Design, FeatureBuilder, _release_times
from .ledger import Ledger
from .registry import Bundle, NotTrained, Registry, utc_now
from .targets import FORECAST_REGIONS, TARGETS, Target
from .worked_out import PRICES, READS_PRICES

KIND = "nowcast"                            # folder in ``data/models``
MEASURES = ("stocks", "utilization")
#: What traders look for first in the report, in that order.
HEADLINES = ("W.stocks_commercial.CRUDE.US", "W.stocks_end.GASOLINE.US", "W.stocks_end.DISTILLATE.US", "W.stocks_end.JET.US", "W.utilization.CRUDE.US")
LEAD = pd.Timedelta(hours=1)                # the test makes each estimate this long before the report. The same as ``FeatureBuilder.eve``
AVERAGE = "average"                         # the weighted average of models, as opposed to one of the rules
TOP_DRIVERS = 6


@dataclass(frozen=True)
class Rule:
    name: str
    how: str


#: What an estimate has to beat.
RULES: dict[str, Rule] = {
    "no_change": Rule("No change", "The same figure as in the last report."),
    "average_change": Rule("Five-year average change", "The last figure plus the average change in the same week of the last five years."),
    "last_year_change": Rule("Last year's change", "The last figure plus the change in the same week last year."),
}

#: Words that fit a single week better than the general ones in ``FEATURES``.
WORDS = {
    "holidays": "Public holiday in the report week", "heat_known": "Heating demand in the report week, against normal", "cool_known": "Cooling demand in the report week, against normal",
    "heat_season": "Normal heating demand now against the last four weeks", "cool_season": "Normal cooling demand now against the last four weeks",
    PRICES: "Prices of crude and products, against the last year",
}
USUAL, OTHER, REGIONS_ADD_UP = "usual", "other", "regions"
#: Inputs that only say what normally happens in this week of the year.
_USUAL_INPUTS = {"season", "normal_move", "median_move", "last_year_move", *(f"season_{wave}{k}" for wave in "sc" for k in (1, 2, 3))}


@dataclass(frozen=True)
class Driver:
    id: str
    name: str
    effect: float                           # in the unit of the estimate. All effects add up to the expected change


@dataclass(frozen=True)
class Inputs:
    """How far the data behind an estimate go."""

    report: pd.Timestamp                    # week ending of the last report
    prices_to: pd.Timestamp | None
    weather_to: pd.Timestamp | None


@dataclass
class Estimate:
    """One figure in the next report. Values are None where EIA left the last figure out."""

    target: Target
    previous: float | None
    value: float | None
    method: str                             # AVERAGE or one of RULES
    low: dict[float, float | None]          # keyed by level, 0.80 and 0.95
    high: dict[float, float | None]
    chance_up: float | None                 # chance that the figure rises, from 0 to 1
    rules: dict[str, float]                 # what each simple rule says
    entry: dict                             # from the model card: past misses and the comparison with the rules
    models: dict[str, float] = field(default_factory=dict)      # what each model behind an average says
    drivers: list[Driver] = field(default_factory=list)

    @property
    def change(self) -> float | None:
        return None if self.value is None or self.previous is None else self.value - self.previous


@dataclass
class Nowcast:
    week: pd.Timestamp                      # the week that the next report covers
    release: Release
    known_by: pd.Timestamp                  # nothing published after this was used
    live: bool                              # False: a stored walk-forward estimate for a past date
    eve: bool                               # False: made with only what was public when the last report came out
    estimates: dict[str, Estimate]          # keyed by series
    versions: dict[str, str]                # model version for each measure
    cards: dict[str, dict]
    inputs: Inputs                          # how far the data behind the estimates go. The features themselves take up to 20 MB, so nobody keeps them


# ---------------------------------------------------------------------------
# Shared by training and by live use
# ---------------------------------------------------------------------------
def rule_moves(d: Design) -> dict[str, np.ndarray]:
    """The change each simple rule expects, for every origin week."""
    usual = lambda name: np.nan_to_num(d.X[name].to_numpy(dtype=float))         # no history yet means no expected change
    return {"no_change": np.zeros(len(d.X)), "average_change": usual("normal_move"), "last_year_change": usual("last_year_move")}


def blocks(targets: list[Target]) -> list[list[int]]:
    """Columns that belong to one product, in the order US, then PADD 1 to 5."""
    at = {(t.product, t.region): j for j, t in enumerate(targets)}
    return [[at[p, r] for r in FORECAST_REGIONS] for p in dict.fromkeys(t.product for t in targets)]


def shares(fb: FeatureBuilder, measure: str) -> np.ndarray:
    """How much one unit in each PADD adds to the US figure, for every origin week. Stocks add up. Utilization is weighted by capacity."""
    if measure == "stocks":
        return np.ones((len(fb.weeks), len(FORECAST_REGIONS) - 1))
    capacity = pd.DataFrame({r: fb.grid(f"W.capacity_operable.CRUDE.{r}") for r in FORECAST_REGIONS[1:]}).ffill().to_numpy()
    return capacity / capacity.sum(axis=1, keepdims=True)


def add_up(moves: np.ndarray, scale: np.ndarray, mse: np.ndarray, share: np.ndarray, columns: list[list[int]]) -> np.ndarray:
    """Change the estimates by as little as possible, so that the US equals its regions.

    "Little" is measured against each estimate's own average squared miss (``scale`` squared
    times ``mse``), so the least certain ones take most of the gap. This is the usual least
    squares answer for one linear condition.
    """
    out, sign = moves.copy(), np.concatenate([np.ones((len(moves), 1)), -share], axis=1)
    for cols in columns:
        change, give = moves[:, cols] * scale[:, cols], scale[:, cols] ** 2 * mse[:, cols] * sign
        gap = np.sum(sign * change, axis=1, keepdims=True)
        fixed = change - give * gap / np.sum(give * sign, axis=1, keepdims=True)
        out[:, cols] = np.where(np.isfinite(fixed), fixed / scale[:, cols], moves[:, cols])         # a missing region leaves the others as they are
    return out


def chance_of_rise(move: float, misses: np.ndarray) -> float | None:
    """Share of past misses that would still leave a rise. Never exactly 0 or 1, because the past does not prove that."""
    known = misses[~np.isnan(misses)]
    return None if len(known) < V.MIN_ERRORS or not np.isfinite(move) else float((np.sum(move + known > 0) + 1) / (len(known) + 2))


# ---------------------------------------------------------------------------
# Applying the trained models
# ---------------------------------------------------------------------------
class _Since:
    """A dataset without its early years."""

    def __init__(self, repo: Repo, first: pd.Timestamp):
        self._repo, self._first = repo, first

    def __getattr__(self, name: str):
        return getattr(self._repo, name)

    def get(self, key: str, **kw) -> pd.Series:
        return self._repo.get(key, **{"start": self._first} | kw)


class RecentFeatures(FeatureBuilder):
    """The same features for the last seven years only, in a third of the time.

    The newest week needs a little over five years of history, so its row is the same as in the
    full version. The same goes for the ``GOOD`` newest rows. Earlier rows are not the same, so do
    not train on this.
    """

    WEEKS, GOOD = 7 * 52, 78

    def __init__(self, repo: Repo, weather_normal: str | None = WEATHER_NORMAL):
        super().__init__(repo, weather_normal)
        self.weeks = self.weeks[-self.WEEKS:]
        self.repo = _Since(repo, self.weeks[0])

    # Several series share crude runs, US demand, US exports and the weather. Work each out once.
    def anomaly(self, name, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return self._keep(("shared", values.tobytes()), lambda: super(RecentFeatures, self).anomaly(name, values))

    def _weather(self, product: str, region: str, horizon: int, is_stock: bool, known_by: pd.DatetimeIndex) -> dict[str, np.ndarray]:
        place = WEATHER_REGION.get((product, region), region)
        return self._keep(("shared weather", place, horizon, is_stock, known_by.asi8.tobytes()), lambda: super(RecentFeatures, self)._weather(product, region, horizon, is_stock, known_by))


@dataclass
class Group:
    """Estimates for every series of one measure. Arrays have a row for each origin week asked for and a column for each series.

    Moves are in typical weekly surprises, as in ``Design``.
    """

    designs: list[Design]
    rows: np.ndarray
    models: dict[str, np.ndarray]
    base: np.ndarray                        # before the regions are made to add up
    moves: np.ndarray

    def levels(self, moves: np.ndarray) -> np.ndarray:
        return self.column("anchor") + self.column("scale") * moves

    def column(self, name: str) -> np.ndarray:
        return np.column_stack([getattr(d, name).to_numpy()[self.rows] for d in self.designs])


def model_moves(bundle: Bundle, model: str, d: Design, rows: np.ndarray) -> np.ndarray:
    """What one stored model expects in some origin weeks. Works for the models of the weekly forecasts too."""
    if model == "ets":
        grid = np.atleast_2d(bundle.params(f"h{d.horizon}/ets/{d.target.key}")["weights"])
        return M.ets_moves(d, M.ets_states(M.ets_gap(d), grid), grid)[0, rows]
    if d.results and model in READS_PRICES:
        return d.results.moves(bundle.version, model, d, rows)
    X = M.tree_inputs(d)[rows]
    if model in M.TREE_SETTINGS:
        return M.predict_trees(bundle.params(f"h{d.horizon}/{model}"), X)
    return M.predict_ridge(bundle.params(f"h{d.horizon}/{model}/{d.target.key}"), X[:, : len(FEATURES)])


def estimate_group(bundle: Bundle, fb: FeatureBuilder, known_by: pd.DatetimeIndex, rows: np.ndarray) -> Group:
    """Apply the models in use to some origin weeks."""
    card, entries = bundle.card, bundle.card["models"]
    targets = [TARGETS[e["key"]] for e in entries]
    designs = [fb.build(t, 1, known_by) for t in targets]
    models = {m: np.column_stack([model_moves(bundle, m, d, rows) for d in designs]) for m in card["weights"]}
    average = sum(weight * models[m] for m, weight in card["weights"].items())
    base = np.column_stack([average[:, j] if e["model"] == AVERAGE else rule_moves(d)[e["model"]][rows] for j, (e, d) in enumerate(zip(entries, designs))])
    g = Group(designs, rows, models, base, base)
    mse = np.tile([e["base_mse"] for e in entries], (len(rows), 1))
    g.moves = add_up(base, g.column("scale"), mse, shares(fb, card["measure"])[rows], blocks(targets))
    return g


def explain(bundle: Bundle, g: Group, j: int, values: np.ndarray) -> list[Driver]:
    """What pushed the newest estimate for series ``j`` up or down. The effects add up to the expected change."""
    d, entry, effects = g.designs[j], bundle.card["models"][j], {}
    if entry["model"] == AVERAGE:
        for m, weight in bundle.card["weights"].items():
            for name, effect in W.explain_move(bundle, m, d, values).items():
                effects[name] = effects.get(name, 0.0) + weight * effect
    else:
        effects["season"] = float(g.base[-1, j])
    scale, named = float(d.scale.iloc[-1]), {USUAL: 0.0, OTHER: 0.0}
    for name, effect in effects.items():
        id = USUAL if name in _USUAL_INPUTS else name if name in FEATURES or name == PRICES else OTHER
        named[id] = named.get(id, 0.0) + effect * scale
    ranked = sorted((k for k in named if k != OTHER), key=lambda k: -abs(named[k]))
    shown = [Driver(k, _driver_name(k), named[k]) for k in ranked[:TOP_DRIVERS] if named[k]]
    rest = named[OTHER] + sum(named[k] for k in ranked[TOP_DRIVERS:])
    shown += [Driver(OTHER, "All other inputs", rest)] if rest else []
    adjustment = float(g.moves[-1, j] - g.base[-1, j]) * scale
    return shown + ([Driver(REGIONS_ADD_UP, "Adjustment so that the regions add up to the US", adjustment)] if abs(adjustment) > 1e-9 else [])


def _driver_name(id: str) -> str:
    return W.GROUP_NAMES["season"] if id == USUAL else WORDS.get(id) or FEATURES[id][0]


# ---------------------------------------------------------------------------
# The estimate that belongs to a point in time
# ---------------------------------------------------------------------------
def _price_days(fb: FeatureBuilder) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Days of the last half year with a spot price, and when each became public."""
    if fb.results:                                      # the public edition knows the days, and not the prices
        days = fb.results.days[fb.results.days >= fb.weeks[-1] - 26 * WEEK]
        public = _release_times("D", days) if len(days) else pd.DatetimeIndex([], tz="UTC")
        known = np.ones(len(days), dtype=bool) if fb.repo.as_of is None else public <= fb.repo.as_of
        return days[known], public[known]
    days = pd.DatetimeIndex([])
    for key in {_WTI, _BRENT, *(k for pair in _SPOT.values() for k in pair if k)}:
        days = days.union(fb.repo.get(key, start=fb.weeks[-1] - 26 * WEEK).index)
    return days, _release_times("D", days) if len(days) else pd.DatetimeIndex([], tz="UTC")


def moments(fb: FeatureBuilder) -> pd.DatetimeIndex:
    """When each recent price and day of weather became public. A live estimate can change only at one of these times."""
    public = _price_days(fb)[1]
    if fb.has_weather:
        t = fb._degree_days
        public = public.append(pd.DatetimeIndex(t.loc[t["complete"] & (t["period"] > fb.weeks[-1] - 26 * WEEK), "known_at"].dropna().unique()))
    return public.unique().sort_values()


def inputs_known(fb: FeatureBuilder, at: pd.Timestamp) -> Inputs:
    """The newest prices and weather that were public at ``at``."""
    days, public = _price_days(fb)
    prices = max(days[public <= at], default=None)
    weather = fb._weather_region("US") if fb.has_weather else None
    seen = -1 if weather is None else int(np.searchsorted(weather["known"], float(at.as_unit("ns").value), side="right")) - 1
    return Inputs(fb.weeks[-1], prices, weather["first"] + pd.Timedelta(days=seen) if seen >= 0 else None)


def trained(registry: Registry, week: pd.Timestamp | None = None) -> dict[str, Bundle]:
    """The live models of both measures, or those that estimate the report for one week."""
    run = r"Run: .\train.ps1 -Only nowcast"
    try:
        bundles = {m: registry.current(m) if week is None else registry.serving(m, week) for m in MEASURES}
    except NotTrained:
        raise NotTrained(f"The nowcast has not been trained on this computer yet. {run}") from None
    if any(b.card["features"] != list(FEATURES) for b in bundles.values()):
        raise NotTrained(f"The inputs of the nowcast have changed since it was trained, so its models no longer fit them. {run}")
    return bundles


def features(repo: Repo, bundles: dict[str, Bundle]) -> FeatureBuilder:
    """As much history as the models in use need, with the inputs that they learned with. Exponential smoothing starts from the first week there is."""
    normal = WEATHER_NORMAL if all(b.card.get("weather_normal") == WEATHER_NORMAL for b in bundles.values()) else None
    return (FeatureBuilder if any("ets" in b.card["weights"] for b in bundles.values()) else RecentFeatures)(repo, normal)


def nowcast(repo: Repo, registry: Registry | None = None, fb: FeatureBuilder | None = None, now: datetime | None = None) -> Nowcast:
    """Estimates for the first report after the one that is newest in ``repo``.

    ``now`` replaces the clock. In a point-in-time view the time is always that of the view.
    """
    origin = repo.latest_period("W")
    bundles = trained(registry or Registry(KIND), origin + WEEK)
    clock = pd.Timestamp(repo.as_of or now or utc_now()).tz_convert("UTC")
    release = wpsr_release((origin + WEEK).date())
    eve = pd.Timestamp(release.at).tz_convert("UTC") - LEAD
    fb = fb or features(repo, bundles)
    live = all(origin >= pd.Timestamp(b.card["trained_through"]) for b in bundles.values())
    known_by = min(clock, eve) if live or clock >= eve else fb.releases[-1]
    estimates: dict[str, Estimate] = {}
    for bundle in bundles.values():
        estimates |= _live(bundle, fb, known_by) if live else _stored(bundle, origin, clock >= eve)
    return Nowcast(origin + WEEK, release, known_by, live, live or clock >= eve, estimates, {m: b.version for m, b in bundles.items()}, {m: b.card for m, b in bundles.items()}, inputs_known(fb, known_by))


def _live(bundle: Bundle, fb: FeatureBuilder, known_by: pd.Timestamp) -> dict[str, Estimate]:
    times = fb.eve()[:-1].append(pd.DatetimeIndex([known_by]))
    g, out = estimate_group(bundle, fb, times, np.array([len(fb.weeks) - 1])), {}
    for j, (entry, d) in enumerate(zip(bundle.card["models"], g.designs)):
        last, scale, move = float(d.last.iloc[-1]), float(d.scale.iloc[-1]), float(g.moves[0, j])
        if not np.isfinite(last + scale * move):
            out[entry["key"]] = _nothing(d.target, entry)
            continue
        misses, value = bundle.params(f"misses/{entry['key']}")["values"], last + scale * move
        radius = {level: V.conformal_radius(misses, level) * scale for level in V.LEVELS}
        average = entry["model"] == AVERAGE
        out[entry["key"]] = Estimate(
            d.target, last, value, entry["model"], {k: max(value - r, 0.0) for k, r in radius.items()}, {k: value + r for k, r in radius.items()}, chance_of_rise(move, misses),
            {name: last + scale * float(m[-1]) for name, m in rule_moves(d).items()}, entry, {m: last + scale * float(v[0, j]) for m, v in g.models.items()} if average else {},
            explain(bundle, g, j, fb.grid(entry["key"])))
    return out


def _stored(bundle: Bundle, origin: pd.Timestamp, eve: bool) -> dict[str, Estimate]:
    table = bundle.table("backtest", filters=[("week", "==", origin)]).set_index("key")
    if table.empty:
        first = bundle.table("backtest", columns=["week"])["week"].min()
        raise LookupError(f"BARREL has no estimate from {origin.day} {origin:%B %Y}. Its first test estimate is from {first.day} {first:%B %Y}, because the models need the years before that to learn from.")
    out = {}
    for entry in bundle.card["models"]:
        target, row = TARGETS[entry["key"]], table.loc[entry["key"]]
        name = lambda column: float(row[column if eve else f"early_{column}"])
        if not np.isfinite(name("estimate")):
            out[target.key] = _nothing(target, entry)
            continue
        band = lambda side: {level: _known(name(f"{side}{100 * level:.0f}")) for level in V.LEVELS}
        out[target.key] = Estimate(target, float(row["last"]), name("estimate"), entry["chosen"], band("low"), band("high"), _known(name("chance")), {r: float(row[r]) for r in RULES}, entry)
    return out


def since_training(bundle: Bundle, fb: FeatureBuilder) -> pd.DataFrame:
    """What the models in use say about each report after their training date, one hour before it came out.

    The columns are those of the stored walk-forward table. The newest row is for the report that is not out yet.
    """
    weeks = fb.weeks[fb.weeks > pd.Timestamp(bundle.card["trained_through"])]
    if not len(weeks):
        return pd.DataFrame()
    if isinstance(fb, RecentFeatures) and len(weeks) > fb.GOOD:
        fb = FeatureBuilder(fb.repo._repo, fb.weather_normal)
    rows = np.arange(len(fb.weeks) - len(weeks), len(fb.weeks))
    g, out = estimate_group(bundle, fb, fb.eve(), rows), []
    for j, (entry, d) in enumerate(zip(bundle.card["models"], g.designs)):
        last, scale = d.last.to_numpy()[rows], d.scale.to_numpy()[rows]
        value, misses = last + scale * g.moves[:, j], bundle.params(f"misses/{entry['key']}")["values"]
        frame = {"key": entry["key"], "week": weeks, "target_week": weeks + WEEK, "last": last, "scale": scale, "estimate": value, "in_use": value}
        frame |= {name: last + scale * moves[rows] for name, moves in rule_moves(d).items()}
        for level in V.LEVELS:
            half = V.conformal_radius(misses, level) * scale
            frame |= {f"low{100 * level:.0f}": np.maximum(value - half, 0.0), f"high{100 * level:.0f}": value + half}
        out.append(pd.DataFrame(frame))
    return pd.concat(out, ignore_index=True)


def _known(x: float) -> float | None:
    return float(x) if np.isfinite(x) else None


def _nothing(target: Target, entry: dict) -> Estimate:
    return Estimate(target, None, None, entry["model"], dict.fromkeys(V.LEVELS), dict.fromkeys(V.LEVELS), None, {}, entry)


def before_last_report(repo: Repo, registry: Registry | None = None) -> Nowcast | None:
    """What BARREL would have said just before the newest report. None if there was no estimate for that week."""
    week = repo.latest_period("W")
    view = repo.view((pd.Timestamp(wpsr_release(week.date()).at) - LEAD).to_pydatetime())
    try:
        n = nowcast(view, registry)
    except NotTrained:
        raise
    except LookupError:
        return None
    return n if n.week == week else None            # EIA has twice published two weeks together. Nobody could estimate the second one


# ---------------------------------------------------------------------------
# Words for the screen
# ---------------------------------------------------------------------------
METHOD = (
    "BARREL starts from the last report and estimates the change to the next one. It uses the same models as the weekly forecasts, but gives them the weather and prices that came out after the last report. "
    "The estimate is a weighted average of the models that did best from 2015 to 2021. Where that average did not beat the best simple rule by at least 2% in those years, BARREL uses the rule. "
    "It then adjusts the figures a little, so that the five regions add up to the United States.")
INTERVALS = "The ranges and the chance of a build come from the nowcast's own misses over about the last five years."
LIMITATIONS = (
    "BARREL does not compare its estimates with surveys of market analysts, because those surveys are not public.",
    "The nowcast knows nothing about news. An outage, a storm or a closed port shows up only once it reaches the data.",
    "EIA revises its data, and BARREL has no copies of the original releases. The test uses today's figures with the original release dates.",
    "The weekly report is itself an estimate from a sample of companies. Part of every miss is noise in the report.",
    "The test years are not entirely fresh. BARREL's one-week forecast uses the same kinds of model, and its results since 2022 were already known. All choices for the nowcast come from 2015 to 2021.",
)


def intervals(cards: dict[str, dict]) -> str:
    """Where the bands come from, and how well they held in the test."""
    held = {m: 100 * np.mean([e["test"]["cover80"] for e in card["models"]]) for m, card in cards.items()}
    return f"{INTERVALS} Since 2022, the 80% range has held {held['stocks']:.0f}% of the published figures for stocks and {held['utilization']:.0f}% of those for refinery utilization."


def product_words(target: Target) -> str:
    if target.measure == "utilization":
        return "refinery utilization"
    return "commercial crude oil stocks" if target.product == "CRUDE" else f"{PRODUCTS[target.product].short.lower()} stocks"


def movement(e: Estimate) -> str:
    """"build", "draw", "rise", "fall" or "little change", as a trader would call it."""
    if e.change is None:
        return "no estimate"
    low, high = e.low[0.80], e.high[0.80]
    width = 0.0 if low is None or high is None else high - low
    if abs(e.change) < 0.1 * width or abs(e.change) < 1e-9:
        return "little change"
    return ("build" if e.change > 0 else "draw") if e.target.is_stock else ("rise" if e.change > 0 else "fall")


def signed(value: float, unit: str) -> str:
    """For example "+1.42 MMbbl" or "-0.8 points"."""
    if unit == "%":
        return f"{value:+.1f} points"
    return f"{'+' if value >= 0 else '-'}{W.size(abs(value), unit)}"


def summary(n: Nowcast) -> str:
    """The five headline figures in two sentences."""
    parts = []
    for key in HEADLINES[:-1]:
        e = n.estimates[key]
        if e.change is not None:
            call = movement(e)
            parts.append(f"{product_words(e.target).replace(' stocks', '')} {'little changed' if call == 'little change' else ('up ' if e.change > 0 else 'down ') + W.size(abs(e.change), e.target.unit)}")
    if not parts:
        return ""
    joined = ", ".join(parts[:-1]) + f" and {parts[-1]}" if len(parts) > 1 else parts[0]
    use, runs = "expects" if n.live else "expected", n.estimates[HEADLINES[-1]]
    text = f"For the week ending {n.week.day} {n.week:%B %Y}, BARREL {use} US stocks to show {joined}."
    if runs.value is not None:
        text += f" It {use} refinery utilization of {runs.value:.1f}%, {signed(runs.change, '%').replace('+', 'up ').replace('-', 'down ')} from the last report."
    return text


def hardest_rule(entry: dict) -> str:
    """The simple rule with the smallest average miss since 2022. A claim to beat "the best simple rule" has to hold against this one."""
    return min(entry["against"], key=lambda k: entry["against"][k]["mae"])


def verdict(entry: dict, corrected: float | None = None) -> str:
    """How far to trust the estimate for one series.

    The average is held against the rule that was hardest to beat since 2022. That can be another
    rule than the one that looked best before. ``corrected`` is the p-value from ``shared.corrected``.
    Without it the text does not say whether a gain is luck.
    """
    test, unit = entry["test"], entry["unit"]
    miss = lambda x: "an unknown amount" if x is None else f"{x:.1f} points" if unit == "%" else W.size(x, unit)
    rule = RULES[entry["rule"]].name.lower()
    if entry["chosen"] != AVERAGE:
        return f"From 2015 to 2021 the models did not clearly beat a simple rule here, so BARREL uses the rule: {rule}. Since 2022 this estimate has missed by {miss(test['mae'])} on average."
    if entry["switched"]:
        with_rule, with_models = miss(test["rule_mae"]), miss(test["mae"])
        close = with_rule == with_models
        return (f"The models did best from 2015 to 2021. Since 2022 a simple rule has done {'slightly ' if close else ''}better, so BARREL now uses the rule: {rule}. "
                + (f"Both missed by about {with_rule} on average." if close else f"It missed by {with_rule} on average and the models by {with_models}."))
    best = hardest_rule(entry)
    other, text = entry["against"][best]["mae"], f"Since 2022 this estimate has missed by {miss(test['mae'])} on average."
    rule = RULES[best].name.lower()
    if test["mae"] > other:
        return f"{text} One simple rule did better in those years: {rule} ({miss(other)}). BARREL keeps the average, because that rule looked worse from 2015 to 2021."
    luck = "" if corrected is None else " The gain is unlikely to be luck." if corrected < V.CLEAR else " The gain is small enough to be luck."
    return f"{text} That is {100 * (1 - test['mae'] / other):.0f}% less than the best simple rule in those years, {rule} ({miss(other)}).{luck}"


@dataclass(frozen=True)
class Confidence:
    level: str                              # high, medium or low
    sure: float                             # chance that the direction is right, from 0.5 to 1
    right: float | None                     # how often the direction was right since 2022 when BARREL was about this sure
    calls: int                              # number of past estimates behind ``right``
    agree: int                              # models that point to the likelier direction
    models: int
    text: str


#: Above these chances the direction counts as fairly sure and as sure.
MEDIUM, HIGH = 0.65, 0.80


def confidence(e: Estimate, card: dict) -> Confidence | None:
    """How sure BARREL is about the direction, checked against how often such calls came true."""
    if e.chance_up is None or e.change is None:
        return None
    up = e.chance_up >= 0.5
    sure = max(e.chance_up, 1 - e.chance_up)
    past = next((c for c in card["calibration"] if c["from"] <= sure < c["to"] or c["to"] == 1.0 and sure >= c["from"]), None)
    level = "high" if sure >= HIGH else "medium" if sure >= MEDIUM else "low"
    agree = sum((v > e.previous) == up for v in e.models.values())                  # near 50%, the estimate itself can lie on the other side
    word = ("build" if up else "draw") if e.target.is_stock else ("rise" if up else "fall")
    text = f"BARREL puts the chance of a {word} at {100 * sure:.0f}%."
    if past and past["n"] >= 20:
        kind = "stock" if e.target.is_stock else "utilization"
        text += f" When it was about this sure since 2022, it got the direction right {100 * past['right']:.0f}% of the time ({past['n']:,} {kind} estimates, all regions)."
    if len(e.models) > 1:
        every = "Both" if len(e.models) == 2 else f"All {len(e.models)}"
        text += (f" {every} models behind it point {'the same' if agree else 'the other'} way." if agree in (0, len(e.models)) else
                 f" {agree} of the {len(e.models)} models behind it point{'s' if agree == 1 else ''} the same way.")
    return Confidence(level, sure, past["right"] if past and past["n"] >= 20 else None, past["n"] if past else 0, agree, len(e.models), text)


def based_on(n: Nowcast) -> str:
    """What went into the estimate, for example "Based on the report for ... , prices to ... and weather to ..."."""
    day = lambda t: f"{t.day} {t:%B}"
    parts = [f"the report for the week ending {day(n.inputs.report)}"]
    parts += [f"prices to {day(n.inputs.prices_to)}"] if n.inputs.prices_to is not None else []
    parts += [f"weather to {day(n.inputs.weather_to)}"] if n.inputs.weather_to is not None else []
    return "Based on " + (", ".join(parts[:-1]) + f" and {parts[-1]}" if len(parts) > 1 else parts[0]) + "."


def release_words(release: Release) -> str:
    at = release.at.astimezone(EASTERN)
    time = f"{at:%I:%M}".lstrip("0") + (" a.m." if at.hour < 12 else " p.m.")
    return f"{at:%A} {at.day} {at:%B %Y} at {time} Eastern"


# ---------------------------------------------------------------------------
# The ledger
# ---------------------------------------------------------------------------
class TooLate(LookupError):
    """The report is already out, so an estimate made now would not be a forecast."""


def ledger_lines(n: Nowcast, dataset: str) -> list[dict]:
    """One line for each estimate. The ledger adds the time and decides whether the line counts as made before the report."""
    day = lambda t: None if t is None else f"{t:%Y-%m-%d}"
    short = lambda x: None if x is None else round(float(x), 4)
    inputs = {"report": day(n.inputs.report), "prices_to": day(n.inputs.prices_to), "weather_to": day(n.inputs.weather_to), "known_by": n.known_by.isoformat(timespec="seconds")}
    return [{
        "target": key, "name": e.target.name, "week": day(n.week), "release_at": pd.Timestamp(n.release.at).tz_convert("UTC").isoformat(), "release_basis": n.release.basis,
        "previous": short(e.previous), "estimate": short(e.value), "unit": e.target.unit, "low80": short(e.low[0.80]), "high80": short(e.high[0.80]), "low95": short(e.low[0.95]), "high95": short(e.high[0.95]),
        "chance_up": short(e.chance_up), "rules": {k: short(v) for k, v in e.rules.items()}, "method": e.method, "model": f"{KIND}/{e.target.measure}/{n.versions[e.target.measure]}",
        "dataset": dataset, "inputs": inputs, "app": APP_VERSION,
    } for key, e in n.estimates.items() if e.value is not None]


def record(repo: Repo, ledger: Ledger, registry: Registry | None = None) -> tuple[Nowcast, int]:
    """Add the estimates for the next report to the ledger. Returns them and the number of new lines.

    Raises :class:`TooLate` once the report is out. The ledger's own clock decides.
    """
    if repo.as_of is not None:
        raise ValueError("Only a live estimate can go in the ledger. This one is for a past date.")
    now = ledger.clock()
    n = nowcast(repo, registry, now=now)
    if now >= n.release.at:
        raise TooLate(f"The report for the week ending {n.week.day} {n.week:%B %Y} came out on {release_words(n.release)}, but BARREL does not have it yet. Refresh the data, then try again. Nothing was recorded.")
    return n, ledger.add(ledger_lines(n, repo.version))


def _print(n: Nowcast) -> None:
    print(f"\nWeek ending {n.week.day} {n.week:%B %Y}. EIA publishes it on {release_words(n.release)}.\n{based_on(n)}\n")
    print(f"{'':54}{'last':>9}{'estimate':>10}{'change':>9}   {'80% range':<18}{'chance of a rise':>17}")
    for key in [*HEADLINES, *(k for k in n.estimates if k not in HEADLINES)]:
        e = n.estimates[key]
        name = e.target.name.replace(" closing stocks", " stocks").replace("Commercial crude", "Crude")
        if e.value is None:
            print(f"{name:54}no estimate, because EIA left the last figure out")
            continue
        chance = "" if e.chance_up is None else f"{100 * e.chance_up:.0f}%"
        print(f"{name:54}{e.previous:9.2f}{e.value:10.2f}{round(e.change, 2) + 0.0:+9.2f}   {f'{e.low[0.80]:.2f} to {e.high[0.80]:.2f}':<18}{chance:>17}")
    print("\nStocks are in million barrels and utilization is in percent.")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Estimate the next weekly report.")
    p.add_argument("--record", action="store_true", help="write the estimates to the ledger, if the report is not out yet")
    p.add_argument("--ledger", type=Path, metavar="FOLDER", help="use another ledger folder, for a trial")
    args = p.parse_args(argv)
    repo, registry = get_repo(), Registry(KIND)
    try:
        trained(registry)
    except NotTrained as e:
        print(e.args[0])
        return 1 if registry.names() else NOT_TRAINED
    if not args.record:
        _print(nowcast(repo, registry))
        return 0
    ledger = Ledger(args.ledger)
    settled = ledger.settle(repo)
    if settled:
        print(f"Added {settled} published figures to the ledger.")
    try:
        n, added = record(repo, ledger, registry)
    except TooLate as e:
        print(e.args[0])
        return 0
    _print(n)
    check = ledger.verify()
    print(f"\nAdded {added} estimates to {ledger.folder}." if added else "\nThe ledger already holds these estimates, so nothing was added.")
    print(check.text)
    return 0 if check.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
