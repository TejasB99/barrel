"""Weekly forecasts ready for the screen.

``fan(repo, target)`` returns the forecast that belongs to the point in time of ``repo``:

* **Live.** If the newest report is at least as new as the one the models were trained on,
  the stored models are applied to the data in ``repo``. Nothing is trained here, and only
  NumPy is needed.
* **Walk-forward.** For an earlier date, the stored walk-forward forecast from that week is
  returned. It came from a model fitted only on what was public the previous January, so a
  replay shows what BARREL would have said and never what it learned later.

Intervals always come from the model's own errors that were known at that moment.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..store.repo import Repo
from . import models as M
from . import validation as V
from .features import FEATURES, WEEK, Design, FeatureBuilder, _release_times
from .registry import Bundle, Registry
from .targets import HORIZONS, Target, groups
from .worked_out import READS_PRICES

GROUP_NAMES = {
    "season": "Time of year", "level": "Level against normal", "momentum": "Recent moves", "flows": "Supply and demand flows",
    "stocks": "Stocks elsewhere", "prices": "Prices", "weather": "Weather", "trend": "Smoothed trend", "other": "Particular to this market",
}


@dataclass
class Point:
    """One forecast, in the target's own unit."""

    horizon: int
    week: pd.Timestamp
    value: float
    model: str                              # the model behind this number
    low: dict[float, float | None]          # keyed by level, 0.80 and 0.95
    high: dict[float, float | None]
    normal: float | None                    # five-year average for the target week
    rules: dict[str, float]                 # what each simple rule says
    drivers: dict[str, float] = field(default_factory=dict)     # effect of each group of inputs on the move
    actual: float | None = None             # filled only when it was public at the time of the view


@dataclass
class Fan:
    target: Target
    origin: pd.Timestamp                    # last reported week
    made_at: pd.Timestamp                   # when the report came out
    last: float
    live: bool
    points: list[Point]
    bundle: Bundle

    def entry(self, horizon: int) -> dict:
        return self.bundle.entry(self.target.key, horizon) or {}


# ---------------------------------------------------------------------------
# Applying stored models
# ---------------------------------------------------------------------------
def predict_move(bundle, model: str, d: Design, values: np.ndarray, members: list[str] | None = None) -> float:
    """Predicted move at the last origin week from one stored model. ``bundle`` is anything with a ``params`` method."""
    if model == "blend":
        parts = [predict_move(bundle, m, d, values) for m in members or []]
        parts = [p for p in parts if np.isfinite(p)]
        return float(np.mean(parts)) if parts else float("nan")
    if model in M.BASELINES:
        return float(M.baseline_moves(d, values)[model][-1])
    if model == "ets":
        p = bundle.params(f"h{d.horizon}/ets/{d.target.key}")
        if not p:
            return float("nan")
        grid = np.atleast_2d(p["weights"])
        return float(M.ets_moves(d, M.ets_states(M.ets_gap(d), grid), grid)[0, -1])
    if d.results and model in READS_PRICES:
        return d.results.find(bundle.version, model, d, len(d.weeks) - 1)[0]
    row = M.tree_inputs(d)[-1:]
    if model in M.TREE_SETTINGS:
        p = bundle.params(f"h{d.horizon}/{model}")
        return float(M.predict_trees(p, row)[0]) if p else float("nan")
    return float(M.predict_ridge(bundle.params(f"h{d.horizon}/{model}/{d.target.key}"), row[:, : len(FEATURES)])[0])


def explain_move(bundle: Bundle, model: str, d: Design, values: np.ndarray, members: list[str] | None = None) -> dict[str, float]:
    """Effect of each input on the predicted move, in typical surprises. The effects add up to the prediction.

    The part that no input explains (the average move in the training data) counts as
    ``season``, because it describes what usually happens.
    """
    if model == "blend":
        parts = [p for p in (explain_move(bundle, m, d, values) for m in members or []) if p and np.isfinite(sum(p.values()))]
        return {k: sum(p.get(k, 0.0) for p in parts) / len(parts) for k in {k for p in parts for k in p}}
    if d.results and model in READS_PRICES:
        return d.results.find(bundle.version, model, d, len(d.weeks) - 1)[1]
    row = M.tree_inputs(d)[-1:]
    if model in M.TREE_SETTINGS:
        p = bundle.params(f"h{d.horizon}/{model}")
        base, effect = M.tree_contributions(p, row[0])
        return {"season": base} | {c: float(e) for c, e in zip(M.TREE_COLUMNS, effect) if e}
    if model in {"ridge", "seasonal_regression"}:
        p = bundle.params(f"h{d.horizon}/{model}/{d.target.key}")
        return {"season": p["intercept"]} | {c: float(e) for c, e in zip(p["columns"], M.ridge_contributions(p, row[:, : len(FEATURES)])[0])}
    move = predict_move(bundle, model, d, values)
    if model in {"average_change", "seasonal_naive"}:
        return {"season": move}
    if model == "ets":
        usual = float((d.normal_level.iloc[-1] - d.normal_now.iloc[-1]) / d.scale.iloc[-1])
        return {"season": usual, "trend": move - usual}
    return {"momentum": move}                                    # the last value and the four-week average follow from the latest weeks alone


def grouped(effects: dict[str, float]) -> dict[str, float]:
    """Effects added up by kind of input."""
    out: dict[str, float] = {}
    for name, effect in effects.items():
        group = FEATURES[name][1] if name in FEATURES else name if name in GROUP_NAMES else "other"
        out[group] = out.get(group, 0.0) + effect
    return out


# ---------------------------------------------------------------------------
# Past errors
# ---------------------------------------------------------------------------
def past_forecasts(repo: Repo, bundle: Bundle, key: str, horizon: int | None = None) -> pd.DataFrame:
    """Stored walk-forward forecasts for one series, with outcomes filled in from ``repo`` as far as they are public there.

    For a past date the table ends with the newest report of that time. A later forecast starts from
    later figures, so it would give them away.
    """
    filters = [("key", "==", key)] + ([("horizon", "==", horizon)] if horizon else [])
    table = bundle.table("backtest", filters=filters)
    table = table.sort_values(["horizon", "week"], ignore_index=True)
    table["target_week"] = table["week"] + pd.to_timedelta(table["horizon"].astype(int) * 7, unit="D")
    known = repo.get(key)
    never = table["actual"].isna() & (table["target_week"] <= table["week"].max())       # published together with its origin
    table["actual"] = table["target_week"].map(known).where(~never)
    return table[table["week"] <= repo.latest_period("W")].reset_index(drop=True)


def interval_radius(table: pd.DataFrame, model: str, level: float) -> float:
    """Half-width in typical surprises, from the newest errors in ``table``."""
    errors = ((table[model] - table["actual"]) / table["scale"]).to_numpy(dtype=float)
    errors = errors[~np.isnan(errors)][-V.ERROR_WEEKS:]
    return V.conformal_radius(errors, level)


# ---------------------------------------------------------------------------
# The fan
# ---------------------------------------------------------------------------
def fan(repo: Repo, target: Target, registry: Registry, fb: FeatureBuilder | None = None, drivers: bool = True) -> Fan:
    """The forecast that belongs to this dataset or point in time."""
    bundle = registry.current(target.measure)
    reason = bundle.card["unavailable"].get(target.key)
    if reason:
        raise LookupError(reason)
    origin = repo.latest_period("W")
    past = past_forecasts(repo, bundle, target.key)
    live = origin >= pd.Timestamp(bundle.card["trained_through"])
    made_at = _release_times("W", pd.DatetimeIndex([origin]))[0]
    if live:
        fb = fb or FeatureBuilder(repo)
        last = float(fb.grid(target.key)[-1])
        if np.isnan(last):                                       # an older figure must not pass for the newest one
            raise LookupError(f"EIA left this figure out of the report for {origin.day} {origin:%B %Y}, so there is nothing to start a forecast from.")
        points = _live_points(repo, target, bundle, past, fb, drivers)
    else:
        rows = past[past["week"] == origin].set_index("horizon")
        if rows.empty:
            first = past["week"].min()
            raise LookupError(f"BARREL has no forecast from {origin:%d %B %Y}. Its first test forecast is from {first:%d %B %Y}, because the models need the years before that to learn from.")
        points = [_past_point(rows.loc[h], h, bundle.entry(target.key, h), past, target) for h in HORIZONS if h in rows.index and pd.notna(rows.loc[h, bundle.entry(target.key, h)["chosen"]])]
        if not points:
            raise LookupError(f"BARREL has no stored forecast from the report for {origin.day} {origin:%B %Y}.")
        last = float(rows["last"].iloc[0])
    return Fan(target, origin, made_at, last, live, points, bundle)


def fingerprint(repo: Repo, measure: str) -> str:
    """Changes when any weekly figure of this measure changes. The forecast stored at training time is good until then.

    A refresh can publish a new dataset version without any new weekly figures.
    """
    seen = 0
    for target in groups()[measure]:
        s = repo.get(target.key)
        seen = zlib.crc32(s.to_numpy(dtype=float).tobytes(), zlib.crc32(f"{s.index[-1]:%Y%m%d}".encode(), seen))
    return f"{seen:08x}"


def levels(repo: Repo, target: Target, registry: Registry, fb: FeatureBuilder) -> dict[int, float]:
    """Point forecasts by horizon, without bands or drivers. Empty if there is no forecast for this date."""
    bundle = registry.current(target.measure)
    if target.key in bundle.card["unavailable"]:
        return {}
    origin = repo.latest_period("W")
    if origin < pd.Timestamp(bundle.card["trained_through"]):
        rows = bundle.table("backtest", filters=[("key", "==", target.key), ("week", "==", origin)])
        return {int(r["horizon"]): float(r[bundle.entry(target.key, int(r["horizon"]))["chosen"]]) for _, r in rows.iterrows()}
    if fb._keep(("fingerprint", target.measure), lambda: fingerprint(repo, target.measure)) == bundle.card["data_fingerprint"]:      # it reads every series of the measure
        return {h: bundle.entry(target.key, h)["latest"] for h in HORIZONS}
    out = {}
    for h in HORIZONS:
        entry, d = bundle.entry(target.key, h), fb.build(target, h)
        out[h] = float(d.anchor.iloc[-1] + d.scale.iloc[-1] * predict_move(bundle, entry["model"], d, fb.grid(target.key), entry["members"]))
    return out


def _point(target: Target, horizon: int, origin: pd.Timestamp, value: float, scale: float, model: str, past: pd.DataFrame, normal: float, rules: dict[str, float]) -> Point:
    table = past[past["horizon"] == horizon]
    low, high = {}, {}
    for level in V.LEVELS:
        radius = interval_radius(table, model, level) * scale
        known = np.isfinite(radius)
        # A flow or a stock cannot be negative.
        low[level], high[level] = (max(value - radius, 0.0) if known else None), (value + radius if known else None)
    return Point(horizon, origin + horizon * WEEK, value, model, low, high, None if pd.isna(normal) else float(normal), rules)


def _live_points(repo: Repo, target: Target, bundle: Bundle, past: pd.DataFrame, fb: FeatureBuilder, drivers: bool) -> list[Point]:
    points = []
    values = fb.grid(target.key)
    for h in HORIZONS:
        entry = bundle.entry(target.key, h)
        if entry is None:
            continue
        d = fb.build(target, h)
        anchor, scale = float(d.anchor.iloc[-1]), float(d.scale.iloc[-1])
        members = entry["members"]
        move = predict_move(bundle, entry["model"], d, values, members)
        rules = {name: anchor + scale * float(moves[-1]) for name, moves in M.baseline_moves(d, values).items() if np.isfinite(moves[-1])}
        point = _point(target, h, d.weeks[-1], max(anchor + scale * move, 0.0), scale, entry["model"], past, d.normal_level.iloc[-1], rules)
        if drivers:
            effects = grouped(explain_move(bundle, entry["model"], d, values, members))
            start = anchor - float(d.last.iloc[-1])                 # noisy flows start from their four-week average
            if abs(start) > 1e-9:
                effects["momentum"] = effects.get("momentum", 0.0) + start / scale
            point.drivers = {k: v * scale for k, v in sorted(effects.items(), key=lambda kv: -abs(kv[1]))}
        points.append(point)
    return points


def _past_point(row: pd.Series, horizon: int, entry: dict, past: pd.DataFrame, target: Target) -> Point:
    model = entry["chosen"]                                          # the later switch to a simple rule was not known then
    rules = {name: float(row[name]) for name in M.BASELINES if pd.notna(row[name])}
    point = _point(target, horizon, row["week"], max(float(row[model]), 0.0), float(row["scale"]), model, past, row["normal"], rules)
    point.actual = None if pd.isna(row["actual"]) else float(row["actual"])
    return point


# ---------------------------------------------------------------------------
# Words for the screen
# ---------------------------------------------------------------------------
METHOD = (
    "BARREL forecasts the move from the latest report over 1, 4, 8 and 12 weeks, then adds it to the latest level. It compares four simple rules with "
    "regressions, exponential smoothing, SARIMAX, a random forest and gradient boosting. It then averages the three methods that did best from 2015 to 2021. "
    "A series uses this average only if it beat the best simple rule by at least 2% in those years, over the four horizons together. Otherwise it uses the simple rule. "
    "The years since 2022 test that choice and play no part in it. If the simple rule wins there, the live forecast switches to the simple rule. "
    "Only weeks 1, 4, 8 and 12 have a forecast. The lines between them are drawn straight.")
INTERVALS = (
    "The ranges come from the model's own past errors at the same horizon, about five years of them. "
    "The 80% range is wide enough to hold 80% of those errors, and the 95% range 95%.")
LIMITATIONS = (
    "EIA revises its data. BARREL has no copies of the original releases, so the tests use today's revised figures with the original release dates.",
    "Weather beyond the last observed day counts as normal. Forecasts do not use weather outlooks, because BARREL has no archive of past outlooks to test them with.",
    "The forecasts know nothing about news: outages, storms, sanctions or policy changes only show up once they reach the data.",
    "The ranges assume that the coming weeks resemble the last five years. An unusual market can break them.",
)


def size(value: float, unit: str) -> str:
    """A quantity as the screens print it, for example "1.42 MMbbl", "28.3 MMbbl" or "312 kb/d". The limits allow for rounding."""
    digits = {"MMbbl": 2 if abs(value) < 9.995 else 1, "%": 1}.get(unit, 0 if abs(value) >= 99.95 else 1)
    return f"{value:,.{digits}f}{'' if unit == '%' else ' '}{unit}"


def moved(change: float, unit: str) -> str:
    """The size of a change. A percentage that moves from 95% to 92% has moved 3 points, not 3%."""
    return f"{abs(change):.1f} points" if unit == "%" else size(abs(change), unit)


@dataclass(frozen=True)
class Hardest:
    """The simple rule that was hardest to beat since 2022, and how the forecast did against it."""

    rule: str
    miss: float                             # its average miss
    gain_pct: float                         # how much smaller the forecast's average miss is. Negative: the rule did better
    p_value: float | None                   # of this one comparison. ``shared.corrected`` allows for the number of forecasts

    def clear(self, corrected: float | None) -> bool:
        """The forecast did better, and by more than luck explains."""
        return self.gain_pct > 0 and corrected is not None and corrected < V.CLEAR


def hardest_rule(entry: dict) -> Hardest:
    """What a claim to beat "the best simple rule" has to hold against.

    ``entry["rule"]`` looked best from 2015 to 2021, and it decides which method goes live. Since
    then another rule can have done better. A forecast that loses to it must not claim a gain.
    """
    rules = {name: (a["mae"], a["p_value"]) for name, a in entry["against"].items()}
    if entry["chosen"] in M.BASELINES:
        rules[entry["chosen"]] = (entry["test"]["mae"], None)
    best = min(rules, key=lambda name: rules[name][0])
    miss, p = rules[best]
    return Hardest(best, miss, 100 * (1 - entry["test"]["mae"] / miss), p)


def verdict(entry: dict, corrected: float | None = None) -> str:
    """How far to trust this forecast, in plain words.

    ``corrected`` is the p-value from ``shared.corrected``. Without it the text does not say whether a gain is luck.
    """
    test, unit = entry["test"], entry["unit"]
    chosen, rule = M.MODELS[entry["chosen"]].name.lower(), M.MODELS[entry["rule"]].name.lower()
    if entry["chosen"] in M.BASELINES:
        return f"The models did not clearly beat a simple rule from 2015 to 2021, so BARREL uses the rule: {rule}. Since 2022 it has missed by {moved(test['mae'], unit)} on average."
    if entry["switched"]:
        return (f"The {chosen} did best from 2015 to 2021. Since 2022 a simple rule has done better over the four horizons together, so BARREL now uses the rule: {rule}. "
                f"At this horizon the rule missed by {moved(test['rule_mae'], unit)} on average and the {chosen} by {moved(test['mae'], unit)}.")
    best = hardest_rule(entry)
    text, against = f"Since 2022 this forecast has missed by {moved(test['mae'], unit)} on average.", f"{M.MODELS[best.rule].name.lower()} ({moved(best.miss, unit)})"
    if abs(best.gain_pct) < 0.5:
        return f"{text} That is about the same as the best simple rule in those years, {against}."
    if best.gain_pct < 0:
        return (f"{text} A simple rule did better here: {against}. "
                "BARREL keeps the forecast, because over the four horizons together it beat the rules that looked best from 2015 to 2021.")
    luck = "" if corrected is None else " The gain is unlikely to be luck." if best.clear(corrected) else " The gain is small enough to be luck."
    return f"{text} That is {best.gain_pct:.0f}% less than the best simple rule in those years, {against}.{luck}"


def intervals(tests: dict[int, list[dict]]) -> str:
    """Where the bands come from, and how often they have held since 2022. ``tests`` has the results of each horizon.

    A band always holds 80% or 95% of the errors behind it, and that proves nothing. So the text adds
    the share of later outcomes that it held.
    """
    held = {h: [t["cover80"] for t in some if t["cover80"] is not None] for h, some in tests.items()}
    shares = [f"{100 * np.mean(x):.0f}% at {h} week{'s' if h > 1 else ''}" for h, x in held.items() if x]
    if not shares:
        return INTERVALS
    wide = [t["cover95"] for some in tests.values() for t in some if t["cover95"] is not None]
    listed = shares[0] if len(shares) == 1 else f"{', '.join(shares[:-1])} and {shares[-1]}"
    return f"{INTERVALS} In the test since 2022, the 80% range held this share of the outcomes: {listed}. The 95% range held {100 * np.mean(wide):.0f}%."


def summary(f: Fan) -> str:
    """The forecast in one or two sentences."""
    if not f.points:
        return ""
    p, unit = f.points[min(1, len(f.points) - 1)], f.target.unit
    move, level = p.value - f.last, V.LEVELS[0]
    small = abs(move) < 0.1 * abs((p.high[level] or p.value) - (p.low[level] or p.value))
    if f.target.is_stock:
        what = "little change" if small else f"a {'build' if move > 0 else 'draw'} of {moved(move, unit)}"
    else:
        what = "little change" if small else f"a {'rise' if move > 0 else 'fall'} of {moved(move, unit)}"
    text = f"BARREL {'expects' if f.live else 'expected'} {what} in {p.horizon} weeks, to {size(p.value, unit)} in the week ending {p.week.day} {p.week:%B %Y}."
    if p.low[level] is not None and p.high[level] is not None:
        text += f" There {'is' if f.live else 'was'} an 80% chance that it {'lands' if f.live else 'would land'} between {size(p.low[level], unit)} and {size(p.high[level], unit)}."
    return text
