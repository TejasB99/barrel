"""What ULSD in New York Harbor usually costs over the Gulf Coast, given the fundamentals.

The question
    EIA's weekly report comes out on a Wednesday. Given what it shows, what average
    NYH - USGC ULSD spread would be normal for the trading days until the next report?

Timing, which is where studies like this usually go wrong
    * Inputs hold only what had been published when the report came out: that report, monthly
      data already released, weather already observed, and prices EIA had already posted.
      The weather normal is the one that could have been worked out on the day (see
      ``connectors/weather``). Until 30 December 2026 it included later years.
    * The spread being explained starts on the day of the report and ends the day before the
      next one. No price in it was set before the inputs were public.
    * Each model is fitted on the past only, with four empty weeks between the last spread it
      learns from and the first one it estimates.
    * Settings, the model on show and the kind of range were chosen on data up to the end of
      2019. Everything from January 2020 is a test the choice never saw.

What it is compared with
    "No change" is the last daily spread before the report, which a trader sees on a screen at
    once. EIA posts that price days later, so this baseline knows more than the models do. That
    is deliberate: it makes the comparison harder to pass, not easier. The averages also
    include the spread up to the day before the report.

What it is not
    An estimate of what is normal is not a forecast. ``pull`` tests whether a gap to fair value
    has said where the spread goes next, and whether it says more than a gap to a plain average.

EIA's past vintages are not available, so the inputs are today's figures. EIA rarely revises
weekly data, but the monthly data in days of cover is revised. Weekly and monthly figures carry
EIA's release dates. EIA does not say when it posts daily prices, so they count as public three
business days later (``core/calendar``).
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable, Protocol

import numpy as np
import pandas as pd

from ..core.calendar import release_for, season_week
from ..store.frames import has_table, read_table, table_file
from ..store.repo import Repo
from . import signal_features as F
from .balances import seasonal_history
from .pricing import price, spread
from .seasonality import Spec, seasonal_table

SPREAD = "ULSD_NYH_USGC"
UNIT = "c/gal"
FIRST_WEEK = pd.Timestamp("2010-06-04")       # EIA's first weekly East Coast utilization
TUNING_END = pd.Timestamp("2019-12-31")       # last report used to choose settings
MIN_TRAIN = 156                               # weeks in the first fit
GAP = 4                                       # empty weeks between the last lesson and the estimate
REFIT = 4                                     # weeks between fits
LEVELS = (80, 95)                             # ranges on show, in percent
STEPS = (0.0, 0.01, 0.02, 0.05, 0.1)          # how fast a range learns from its own misses; 0 never does
RANGES = tuple({"power": power, "weeks": weeks, "step": step} for power in (0.0, 0.5, 1.0) for weeks in (52, 104, 156) for step in STEPS)      # tried on the tuning years
BAND_LEAST = 40                               # fewest past errors behind a range
LEAST_SWING = 0.05                            # c/gal a day, so that a frozen price cannot give a range of no width
AHEAD = (0, 4, 8)                             # reports ahead, for the test of whether gaps close
FOLDER = "fairvalue"
COMMAND = r".\train.ps1 -Only fairvalue"      # what the user runs to fit the models again. A refresh with new figures does it by itself


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Input:
    """One explanatory variable. ``sign`` is the direction economics suggests: +1 widens the spread, 0 is open."""

    id: str
    label: str
    unit: str
    sign: int
    why: str
    key: str | None = None          # published series behind it


INPUTS: dict[str, Input] = {
    i.id: i
    for i in [
        Input("east_stocks", "East Coast distillate stocks against normal", "%", -1, "Barrels already in the East reduce the need to pull more from the Gulf.", "W.stocks_end.DISTILLATE.P1"),
        Input("gulf_stocks", "Gulf Coast distillate stocks against normal", "%", +1, "A full Gulf Coast lowers the price there, which widens the gap.", "W.stocks_end.DISTILLATE.P3"),
        Input("east_cover", "East Coast days of cover", "days", -1, "With a thin buffer, a small problem moves New York Harbor prices a lot."),
        Input("east_production", "East Coast distillate production against normal", "kb/d", -1, "Local output replaces barrels from the Gulf.", "W.refinery_production.DISTILLATE.P1"),
        Input("east_imports", "East Coast distillate imports against normal", "kb/d", 0,
              "Imports add supply, but they also come because the spread is wide. The effect can go either way.", "W.imports.DISTILLATE.P1"),
        Input("east_utilization", "East Coast refinery utilization", "%", 0, "Outages in the East raise the need for Gulf Coast barrels. "
              "But refiners also run harder when a wide spread pays them to. The effect can go either way.", "W.utilization.CRUDE.P1"),
        Input("us_exports", "US distillate exports against the past year", "kb/d", 0,
              "Exports leave mostly from the Gulf Coast. They can lift prices there first, or tighten both markets.", "W.exports.DISTILLATE.US"),
        Input("heating", "East Coast heating degree days above normal over two weeks", "degree days", +1, "Cold weather lifts heating demand in the Northeast."),
        Input("price_level", "Gulf Coast ULSD price", "c/gal", 0, "Interest, losses and freight fuel cost more when prices are high.", "D.price_spot.ULSD.USGC"),
        Input("season_sin", "Time of year", "", 0, "Heating season and refinery maintenance repeat every year."),
        Input("season_cos", "Time of year", "", 0, "Heating season and refinery maintenance repeat every year."),
    ]
}
SEASON = ("season_sin", "season_cos")


@lru_cache(maxsize=16384)
def _published(freq: str, period) -> float:
    return release_for(freq, period).at.timestamp()


def dataset(repo: Repo) -> tuple[pd.DataFrame, dict[str, str]]:
    """One row for each weekly report: what was known, and the spread that followed.

    Also returns the inputs that could not be built, each with the reason.
    """
    weeks = F.weekly_index(repo)
    weeks = weeks[weeks >= FIRST_WEEK]
    releases = [release_for("W", w.date()).at for w in weeks]
    seen = np.array([r.timestamp() for r in releases])
    start = pd.DatetimeIndex([r.date() for r in releases])
    end = pd.DatetimeIndex([release_for("W", (w + pd.Timedelta(days=7)).date()).at.date() for w in weeks])      # day of the next report

    out = pd.DataFrame({"released_at": pd.to_datetime([r.isoformat() for r in releases], utc=True), "start": start, "end": end - pd.Timedelta(days=1)}, index=weeks)
    daily = spread(repo, SPREAD, UNIT)
    out = out.join(_windows(daily, start, end, weeks))

    missing: dict[str, str] = {}
    east, gulf, us = (F.lines(repo, "DISTILLATE", r) for r in ("P1", "P3", "US"))
    normal = lambda s, column: seasonal_table(s.dropna(), "W", Spec())[column].reindex(weeks)
    month = lambda s: s.rolling(4, min_periods=4).mean()
    out["east_stocks"], out["gulf_stocks"] = normal(east["stocks"], "deviation_pct"), normal(gulf["stocks"], "deviation_pct")
    out["east_cover"] = F.cover(repo, "DISTILLATE", "P1").reindex(weeks)
    out["east_production"], out["east_imports"] = normal(month(east["production"]), "deviation"), normal(month(east["imports"]), "deviation")
    out["east_utilization"] = month(east["utilization"]).reindex(weeks)
    out["us_exports"] = (month(us["exports"]) - us["exports"].rolling(52, min_periods=50).mean()).reindex(weeks)
    out["heating"], reason = _heating(repo, weeks, seen)
    if reason:
        missing["heating"] = reason
    out["price_level"] = _posted_average(price(repo, "ULSD_USGC", UNIT), 5, seen)
    out["swing"] = _posted_average(daily.diff().abs(), 20, seen)
    angle = 2 * np.pi * (season_week(weeks) - 0.5) / 52
    out["season_sin"], out["season_cos"] = np.sin(angle), np.cos(angle)

    # Baselines. A window that has not finished has no spread yet, but it still needs a seasonal average.
    done = out["spread"].dropna()
    seasonal = seasonal_table(done, "W", Spec())["avg"].reindex(weeks) if len(done) else pd.Series(np.nan, index=weeks)
    for week in weeks[out["spread"].isna()]:
        history = seasonal_history(done[done.index < week], "W", week)
        seasonal[week] = history.mean() if len(history) >= 3 else np.nan
    out["seasonal"] = seasonal
    out["past_year"] = out["spread"].shift(1).rolling(52, min_periods=48).mean()
    out["long_run"] = out["spread"].shift(1).expanding(104).mean()
    return out, missing


def _windows(daily: pd.Series, start: pd.DatetimeIndex, end: pd.DatetimeIndex, weeks: pd.DatetimeIndex) -> pd.DataFrame:
    """Average spread between two reports, and the last daily spread before the first of them."""
    days, v = daily.index.to_numpy(), daily.to_numpy(dtype=float)
    a, b = np.searchsorted(days, start.to_numpy()), np.searchsorted(days, end.to_numpy())
    total = np.r_[0.0, np.cumsum(v)]
    count = b - a
    finished = (count > 0) & (b < len(days))  # a later price exists, so the window is complete
    average = np.where(finished, (total[b] - total[a]) / np.maximum(count, 1), np.nan)
    if not len(v):
        return pd.DataFrame({"spread": average, "days": count, "no_change": np.nan, "last_day": pd.NaT}, index=weeks)
    last = np.maximum(a - 1, 0)
    return pd.DataFrame({"spread": average, "days": count, "no_change": np.where(a > 0, v[last], np.nan),
                         "last_day": pd.DatetimeIndex(days[last]).where(a > 0)}, index=weeks)


def _posted_average(s: pd.Series, days: int, seen: np.ndarray) -> np.ndarray:
    """Average of the last ``days`` daily values that EIA had posted when each report came out."""
    s = s[s.index >= FIRST_WEEK - pd.Timedelta(days=60)]
    if not len(s):
        return np.full(len(seen), np.nan)
    posted = np.array([_published("D", d.date()) for d in s.index])
    at = np.searchsorted(posted, seen, side="right") - 1
    return np.where(at >= 0, s.rolling(days).mean().to_numpy()[np.maximum(at, 0)], np.nan)


def _heating(repo: Repo, weeks: pd.DatetimeIndex, seen: np.ndarray) -> tuple[np.ndarray, str | None]:
    """Heating degree days above normal over the two weeks to each Friday, if they were public in time."""
    nothing = np.full(len(weeks), np.nan)
    try:
        table = repo.table("degree_days", freq=["W"], basis=["observed"])
        rows = table[(table["freq"] == "W") & (table["region"] == "P1") & (table["basis"] == "observed") & table["complete"].astype(bool)].set_index("period")
        rows = rows[~rows.index.duplicated(keep="last")].sort_index()
        normal = "hdd_normal_then" if "hdd_normal_then" in rows else "hdd_normal"             # an older dataset has only the normal that knows later years
        above, known = rows["hdd"] - rows[normal], pd.to_datetime(rows["known_at"], utc=True)
    except (FileNotFoundError, KeyError):
        return nothing, "The dataset has no weather table, so BARREL leaves out heating demand."
    if repo.as_of is not None:
        above = above[(known <= pd.Timestamp(repo.as_of)).to_numpy()]
    two = (above + above.shift(1)).where(above.index.to_series().diff().dt.days == 7)
    known = known.reindex(above.index)
    public = pd.concat([known, known.shift(1)], axis=1).max(axis=1)           # both weeks must be out
    limit = pd.Series(pd.to_datetime(seen, unit="s", utc=True), index=weeks)
    return two.reindex(weeks).where(public.reindex(weeks) <= limit).to_numpy(dtype=float), None


def usable(frame: pd.DataFrame, missing: dict[str, str]) -> tuple[pd.DataFrame, list[str]]:
    """Rows from the first week when every input exists, and the inputs that can be used."""
    inputs = [i for i in INPUTS if i not in missing]
    complete = frame[inputs].notna().all(axis=1)
    if not complete.any():
        raise ValueError("There is not enough history to fit the fair-value models.")
    return frame.loc[complete.idxmax():], inputs


def fingerprint(data: pd.DataFrame) -> str:
    """Changes with any figure that the models use. Stored with them, it shows later whether they still fit the data."""
    figures = data.select_dtypes("number").round(6) + 0.0             # the sum turns -0 into 0
    return hashlib.sha256(pd.util.hash_pandas_object(figures).to_numpy().tobytes()).hexdigest()


# ---------------------------------------------------------------------------
# Models. Each learns from standardised inputs and can split an estimate into contributions.
# ---------------------------------------------------------------------------
class Model(Protocol):
    def fit(self, x: np.ndarray, y: np.ndarray) -> "Model": ...

    def parts(self, x: np.ndarray) -> np.ndarray:
        """Contribution of each input, one column each, measured from the average training week."""

    base: float


class Linear:
    """Least squares, with an optional ridge penalty that shrinks every coefficient towards zero."""

    def __init__(self, penalty: float = 0.0):
        self.penalty = penalty

    def fit(self, x: np.ndarray, y: np.ndarray) -> "Linear":
        self.base = float(y.mean())
        self.weights = np.linalg.solve(x.T @ x + self.penalty * len(x) * np.eye(x.shape[1]), x.T @ (y - self.base)) if self.penalty \
            else np.linalg.lstsq(x, y - self.base, rcond=None)[0]
        return self

    def parts(self, x: np.ndarray) -> np.ndarray:
        return x * self.weights


class Additive:
    """A generalised additive model: one smooth curve for each input, added together.

    The curves are cubic splines. The penalty pulls each curve towards a straight line and,
    more gently, towards zero. Outside the range it has seen, a curve stays flat.
    """

    def __init__(self, smoothness: float, straight: tuple[int, ...] = (), knots: int = 6):
        self.smoothness, self.straight, self.n_knots = smoothness, straight, knots

    def _columns(self, x: np.ndarray, j: int) -> np.ndarray:
        from scipy.interpolate import BSpline

        if j in self.straight:
            return x[:, [j]]
        t = self.knots[j]
        return BSpline.design_matrix(np.clip(x[:, j], t[0], t[-1]), np.r_[[t[0]] * 3, t, [t[-1]] * 3], 3).toarray()

    def fit(self, x: np.ndarray, y: np.ndarray) -> "Additive":
        self.knots = [np.unique(np.quantile(x[:, j], np.linspace(0, 1, self.n_knots))) for j in range(x.shape[1])]
        blocks = [self._columns(x, j) for j in range(x.shape[1])]
        self.centre = [b.mean(axis=0) for b in blocks]
        design = np.hstack([b - m for b, m in zip(blocks, self.centre)])
        self.edges = np.cumsum([0, *(b.shape[1] for b in blocks)])
        penalty = np.zeros((design.shape[1], design.shape[1]))
        for a, b in zip(self.edges[:-1], self.edges[1:]):
            bend = np.diff(np.eye(b - a), 2, axis=0) if b - a > 2 else np.zeros((1, b - a))
            penalty[a:b, a:b] = bend.T @ bend + 0.001 * np.eye(b - a)
        self.base = float(y.mean())
        self.weights = np.linalg.solve(design.T @ design + self.smoothness * penalty, design.T @ (y - self.base))
        return self

    def parts(self, x: np.ndarray) -> np.ndarray:
        return np.column_stack([(self._columns(x, j) - self.centre[j]) @ self.weights[self.edges[j]:self.edges[j + 1]] for j in range(x.shape[1])])


class Boosted:
    """Gradient-boosted trees (LightGBM), kept small. Inputs with a clear economic direction may only act in that direction."""

    def __init__(self, trees: int, leaves: int, signs: tuple[int, ...]):
        self.trees, self.leaves, self.signs = trees, leaves, signs

    def fit(self, x: np.ndarray, y: np.ndarray) -> "Boosted":
        import lightgbm as lgb

        settings = dict(objective="l2", learning_rate=0.05, num_leaves=self.leaves, min_data_in_leaf=20, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1,
                        lambda_l2=5.0, monotone_constraints=list(self.signs), num_threads=2, seed=7, deterministic=True, force_row_wise=True, verbose=-1)
        self.model = lgb.train(settings, lgb.Dataset(x, y), self.trees)
        self.base = float(self.model.predict(x, pred_contrib=True)[0, -1])
        return self

    def parts(self, x: np.ndarray) -> np.ndarray:
        return self.model.predict(x, pred_contrib=True)[:, :-1]


@dataclass(frozen=True)
class Candidate:
    id: str
    name: str
    description: str
    make: Callable[..., Model]
    settings: tuple[dict, ...]      # tried on the tuning years


def candidates(inputs: list[str]) -> list[Candidate]:
    signs = tuple(INPUTS[i].sign for i in inputs)
    straight = tuple(n for n, i in enumerate(inputs) if i in SEASON)
    return [
        Candidate("ols", "Linear regression", "Ordinary least squares. Easy to read, but it overreacts when inputs move together.", lambda: Linear(), ({},)),
        Candidate("ridge", "Ridge regression", "Linear regression that shrinks coefficients, which steadies it when inputs move together.",
                  lambda penalty: Linear(penalty), tuple({"penalty": p} for p in (0.03, 0.1, 0.3, 0.5, 1.0, 2.0))),
        Candidate("gam", "Additive curves (GAM)", "Adds one smooth curve for each input, so an effect can bend.",
                  lambda smoothness: Additive(smoothness, straight), tuple({"smoothness": s} for s in (10.0, 100.0, 1000.0, 10000.0))),
        Candidate("boosting", "Gradient boosting", "Many small decision trees. It can find combinations, but it cannot go beyond spreads it has seen.",
                  lambda trees, leaves: Boosted(trees, leaves, signs), tuple({"trees": t, "leaves": n} for t, n in ((60, 4), (100, 4), (150, 4), (100, 8)))),
    ]


BASELINES: dict[str, tuple[str, str]] = {
    "no_change": ("No change", "The last daily spread before the report."),
    "past_year": ("Past-year average", "The average spread over the 52 weeks before the report."),
    "long_run": ("Long-run average", "The average of every weekly spread since June 2010 that came before the report."),
    "seasonal": ("Seasonal average", "The average spread after the same week's report in the five years before."),
}


def walk_forward(frame: pd.DataFrame, inputs: list[str], make: Callable[[], Model], *, first: int = MIN_TRAIN, gap: int = GAP, every: int = REFIT,
                 until: pd.Timestamp | None = None) -> pd.DataFrame:
    """Estimate every week using only earlier weeks.

    A model fitted at row ``n`` learns from rows before ``n - gap`` and estimates rows ``n`` to
    ``n + every - 1``. Returns the estimate, the training average it starts from, and the
    contribution of each input.
    """
    x, y = frame[inputs].to_numpy(dtype=float), frame["spread"].to_numpy(dtype=float)
    ready = ~np.isnan(x).any(axis=1)
    stop = len(frame) if until is None else int(np.searchsorted(frame.index, until, side="right"))
    out = np.full((len(frame), len(inputs) + 2), np.nan)
    for start in range(first + gap, stop, every):
        lessons = np.flatnonzero(ready[: start - gap] & ~np.isnan(y[: start - gap]))
        rows = np.flatnonzero(ready[start:start + every]) + start
        if len(lessons) < first * 0.9 or not len(rows):
            continue
        centre, scale = x[lessons].mean(axis=0), x[lessons].std(axis=0)
        scale[scale == 0] = 1.0
        model = make().fit((x[lessons] - centre) / scale, y[lessons])
        parts = model.parts((x[rows] - centre) / scale)
        out[rows] = np.column_stack([model.base + parts.sum(axis=1), np.full(len(rows), model.base), parts])
    result = pd.DataFrame(out, index=frame.index, columns=["estimate", "base", *inputs])
    return result if until is None else result[result.index <= until]


# ---------------------------------------------------------------------------
# Scores
# ---------------------------------------------------------------------------
def published_outcomes(weeks: pd.DataFrame) -> np.ndarray:
    """For each report, how many earlier weeks had a complete, published spread when it came out."""
    return np.searchsorted(pd.DatetimeIndex(weeks["outcome_known_at"]).asi8, pd.DatetimeIndex(weeks["released_at"]).asi8, side="right")


def band(actual: pd.Series, estimate: pd.Series, level: int, weeks: int, swing: pd.Series, power: float, known: np.ndarray, step: float = 0.0) -> tuple[pd.Series, pd.Series]:
    """Range around each estimate, from the latest ``weeks`` errors that were public when the report came out.

    ``power`` says how far the range follows the market. At 0 it ignores ``swing``, the average daily
    move of the spread. At 1, twice the movement doubles the width. Halfway, it adds about 40%.
    The quantile rule is the one that gives a new error an exact chance of landing inside
    when it behaves like the past ones. The usual rule makes ranges too narrow in small samples.

    New errors stop behaving like the past ones when the market changes, and then the range is too
    narrow for a year. ``step`` lets it learn from that (adaptive conformal inference, Gibbs and
    Candès, 2021). After each week outside, the range covers more of the past errors. After each week
    inside, it covers slightly fewer. The two balance when it holds ``level`` percent of the weeks.
    """
    size = swing.clip(lower=LEAST_SWING).to_numpy(dtype=float) ** power
    errors = (actual - estimate).to_numpy(dtype=float) / size
    low, high = np.full(len(errors), np.nan), np.full(len(errors), np.nan)
    target = left_out = 1 - level / 100       # share of the past errors that the range leaves out
    judged = 0
    for t in range(len(errors)):
        for s in range(judged, known[t]):     # results that became public since the last report
            if step and not np.isnan(low[s]) and not np.isnan(errors[s]):
                left_out = min(max(left_out + step * (target - (not low[s] <= errors[s] <= high[s])), 0.0), 1.0)
        judged = max(judged, known[t])
        past = errors[max(0, known[t] - weeks):known[t]]
        past = past[~np.isnan(past)]
        if len(past) >= BAND_LEAST:
            low[t], high[t] = np.quantile(past, [left_out / 2, 1 - left_out / 2], method="weibull")
    return estimate + low * size, estimate + high * size


def ranges(weeks: pd.DataFrame, model: str, kind: dict, known: np.ndarray) -> pd.DataFrame:
    """Every range on show for one kind, as columns. A wider level always holds the narrower ones."""
    out: dict[str, pd.Series] = {}
    for narrower, level in zip((None, *LEVELS), LEVELS):
        low, high = band(weeks["spread"], weeks[model], level, kind["weeks"], weeks["swing"], kind["power"], known, kind["step"])
        if narrower is not None:              # each level learns from its own misses, so they could cross
            low, high = np.minimum(low, out[f"low{narrower}"]), np.maximum(high, out[f"high{narrower}"])
        out[f"low{level}"], out[f"high{level}"] = low, high
    return pd.DataFrame(out, index=weeks.index)


def range_score(actual: pd.Series, low: pd.Series, high: pd.Series, level: int) -> float:
    """Average width of the range plus a penalty for each miss (the Winkler score). Lower is better, so a range cannot win by being very wide."""
    miss = (low - actual).clip(lower=0) + (actual - high).clip(lower=0)
    return float((high - low + miss * 2 / (1 - level / 100)).where(actual.notna()).mean())


def score(actual: pd.Series, estimate: pd.Series) -> dict:
    both = pd.concat([actual, estimate], axis=1, keys=["a", "e"]).dropna()
    if both.empty:
        return {"weeks": 0, "mae": None, "rmse": None, "bias": None, "correlation": None}
    e = both["e"] - both["a"]
    varies = len(both) > 2 and both["a"].std() > 0 and both["e"].std() > 0
    return {"weeks": int(len(both)), "mae": float(e.abs().mean()), "rmse": float(np.sqrt((e**2).mean())), "bias": float(e.mean()),
            "correlation": float(np.corrcoef(both["a"], both["e"])[0, 1]) if varies else None}


def mean_test(d: np.ndarray, lags: int = 12) -> dict:
    """Is the average of ``d`` different from zero? Newey-West errors allow for weeks that resemble their neighbours."""
    d = d[~np.isnan(d)]
    n = len(d)
    if n < 3 * lags:
        return {"mean": None, "t": None, "p": None}
    c = d - d.mean()
    variance = float(c @ c) / n + 2 * sum((1 - k / (lags + 1)) * float(c[k:] @ c[:-k]) / n for k in range(1, lags + 1))
    t = float(d.mean() / math.sqrt(variance / n)) if variance > 0 else 0.0
    return {"mean": float(d.mean()), "t": t, "p": math.erfc(abs(t) / math.sqrt(2))}


def compare(actual: pd.Series, a: pd.Series, b: pd.Series) -> dict:
    """Diebold-Mariano test on absolute errors. A negative mean says ``a`` had the smaller errors."""
    both = pd.concat([actual, a, b], axis=1).dropna().to_numpy()
    return mean_test(np.abs(both[:, 1] - both[:, 0]) - np.abs(both[:, 2] - both[:, 0]))


def pull(frame: pd.DataFrame, anchor: pd.Series, ahead: int, gap: int = GAP, least: int = 104) -> pd.Series:
    """Estimate the spread ``ahead`` reports later by moving part of the way from the last spread to ``anchor``.

    The share comes from past weeks whose outcome was known in time. This tests whether the distance
    to an anchor, such as fair value, has said anything about where the spread went next.
    """
    distance = (anchor - frame["no_change"]).to_numpy(dtype=float)
    move = (frame["spread"].shift(-ahead) - frame["no_change"]).to_numpy(dtype=float)
    known = ~(np.isnan(distance) | np.isnan(move))
    top, bottom = np.cumsum(np.where(known, distance * move, 0.0)), np.cumsum(np.where(known, distance**2, 0.0))
    count = np.cumsum(known)
    out = np.full(len(frame), np.nan)
    for t in range(len(frame)):
        last = t - ahead - gap - 1            # its outcome was complete ``gap`` weeks before week t
        if last >= 0 and count[last] >= least and bottom[last] > 0 and not np.isnan(distance[t]):
            out[t] = frame["no_change"].iloc[t] + top[last] / bottom[last] * distance[t]
    return pd.Series(out, index=frame.index)


# ---------------------------------------------------------------------------
# Stored results
# ---------------------------------------------------------------------------
ANCHORS = ("fair", "long_run", "past_year")


@dataclass(frozen=True)
class Stored:
    report: dict
    weeks: pd.DataFrame             # one row for each report: baselines, every model, ranges and contributions


_lock = threading.Lock()
_loaded: dict[Path, tuple[tuple, Stored]] = {}


def paths(models_dir: Path) -> tuple[Path, Path]:
    return models_dir / FOLDER / f"{SPREAD.lower()}.json", models_dir / FOLDER / f"{SPREAD.lower()}_weeks.parquet"


def load(models_dir: Path) -> Stored | None:
    """The last trained result, or None if nothing has been trained."""
    report, weeks = paths(models_dir)
    if not (report.exists() and has_table(weeks)):
        return None
    stamp = (report.stat().st_mtime_ns, table_file(weeks).stat().st_mtime_ns)
    with _lock:
        if report not in _loaded or _loaded[report][0] != stamp:
            _loaded[report] = (stamp, Stored(json.loads(report.read_text(encoding="utf-8")), read_table(weeks)))
        return _loaded[report][1]


def as_seen(stored: Stored, as_of: datetime | None) -> pd.DataFrame:
    """The stored weeks as they stood at ``as_of``: later reports are gone, and so are prices EIA had not posted."""
    w = stored.weeks
    if as_of is None:
        return w
    at = pd.Timestamp(as_of).tz_convert("UTC")
    w = w[w["released_at"] <= at].copy()
    w.loc[~(w["outcome_known_at"] <= at), "spread"] = np.nan
    unposted = [d is pd.NaT or _published("D", d.date()) > at.timestamp() for d in w["last_day"]]
    w.loc[unposted, "no_change"] = np.nan
    w.loc[unposted, "last_day"] = pd.NaT
    return w


PERIODS = {"tuning": lambda index: index <= TUNING_END, "test": lambda index: index > TUNING_END}


def scores(w: pd.DataFrame, ids: list[str]) -> list[dict]:
    """Errors of every model and baseline on exactly the same weeks, for the tuning years and the test years.

    ``against`` compares each one with "no change": the difference in average error, and the chance of a
    difference that large if the two were equally good.
    """
    rows = []
    shared = w[["spread", *ids]].notna().all(axis=1)
    for period, belongs in PERIODS.items():
        part = w[shared & belongs(w.index)]
        for i in ids:
            rows.append({"id": i, "period": period, **score(part["spread"], part[i]), "against": compare(part["spread"], part[i], part["no_change"]) if i != "no_change" else None})
    return rows


def by_year(w: pd.DataFrame, model: str) -> list[dict]:
    """Average error of the model on show and of "no change" in each year, on the same weeks."""
    both = w[["spread", model, "no_change"]].dropna()
    errors = both[[model, "no_change"]].sub(both["spread"], axis=0).abs()
    return [{"year": int(y), "weeks": int(len(g)), "model": float(g[model].mean()), "no_change": float(g["no_change"].mean())} for y, g in errors.groupby(errors.index.year)]


def coverage(w: pd.DataFrame) -> list[dict]:
    """How often the spread landed inside its range."""
    out = []
    for period, belongs in PERIODS.items():
        for level in LEVELS:
            part = w[belongs(w.index)][["spread", f"low{level}", f"high{level}"]].dropna()
            inside = part["spread"].between(part[f"low{level}"], part[f"high{level}"])
            out.append({"period": period, "level": level, "weeks": int(len(part)), "inside": float(100 * inside.mean()) if len(part) else None})
    return out


def _guesses(w: pd.DataFrame, period: str, ahead: int) -> pd.DataFrame:
    """The spread ``ahead`` reports later next to each guess of it, on weeks that have them all."""
    later = w["spread"].reindex(w.index + pd.Timedelta(weeks=ahead)).to_numpy()
    table = pd.DataFrame({"later": later, "no_change": w["no_change"], **{a: w[f"pull{ahead}_{a}"] for a in ANCHORS}}, index=w.index)
    return table[PERIODS[period](w.index)].dropna()


def lead_by_year(w: pd.DataFrame, ahead: int) -> dict | None:
    """Which test year gave fair value its lead over "no change", and what is left without that year.

    One wild year can decide an average over several. ``share`` is that year's part of the whole lead, in
    percent. It passes 100 when the other years together took some of the lead away. None without a lead.
    """
    table = _guesses(w, "test", ahead)
    lead = (table["no_change"] - table["later"]).abs() - (table["fair"] - table["later"]).abs()        # above zero: fair value was closer
    years = lead.groupby(lead.index.year).agg(["sum", "mean", "count"])
    if len(years) < 3 or lead.sum() <= 0:
        return None
    best = int(years["sum"].idxmax())
    rest = table[table.index.year != best]
    error = lambda c: float((rest[c] - rest["later"]).abs().mean())
    return {"year": best, "share": float(100 * years["sum"][best] / lead.sum()), "fair": error("fair"), "no_change": error("no_change"),
            "p": compare(rest["later"], rest["fair"], rest["no_change"])["p"], "worse": [int(y) for y, r in years.iterrows() if r["mean"] < 0 and r["count"] >= 26]}


def gaps(w: pd.DataFrame) -> list[dict]:
    """Do gaps to fair value close, and is that more than a return to a plain average?

    Each row compares four guesses of the spread some reports later: no change, and a move from the last
    spread part of the way to fair value, to the long-run average or to the past-year average.
    """
    out = []
    for period in PERIODS:
        for ahead in AHEAD:
            table = _guesses(w, period, ahead)
            error = lambda c: float((table[c] - table["later"]).abs().mean()) if len(table) else None
            out.append({"period": period, "ahead": ahead, "weeks": int(len(table)), "no_change": error("no_change"), **{a: error(a) for a in ANCHORS},
                        "against_no_change": compare(table["later"], table["fair"], table["no_change"])["p"],
                        "against_long_run": compare(table["later"], table["fair"], table["long_run"])["p"]})
    return out


# ---------------------------------------------------------------------------
# What it all means
# ---------------------------------------------------------------------------
QUESTION = "What has New York Harbor ULSD usually cost over the Gulf Coast when stocks, runs, imports and weather looked like this?"

_WIDENS = " It widens when the spread has been moving more."        # true unless the tuning years chose a range that ignores the market
_LEARNS = " It also learns from its misses: after a week outside the range it covers more of those errors, and after a week inside slightly fewer."
METHOD = [
    "Each estimate uses only what was public when EIA's weekly report came out: that report, monthly data already released, observed weather, and prices EIA had already posted. "
    "Normal weather is the average of the years before, on the level that the source had at the time.",
    "It estimates the average spread from the day of the report to the day before the next one.",
    f"Every model learns from past weeks only. BARREL leaves {GAP} weeks between the last week a model learns from and the first week it estimates, and fits again every {REFIT} weeks.",
    "BARREL chose the settings, the model on show and the kind of range on weeks up to the end of 2019. The weeks since January 2020 are the test.",
    "\"No change\" is the last daily spread before the report. A trader sees that price days before EIA posts it, so this baseline knows more than the models do.",
    f"Each range comes from the model's own past errors.{_WIDENS}{_LEARNS}",
]

LIMITATIONS = [
    "Fair value is what the spread has usually been in similar conditions. It is not a forecast, and a gap to fair value is not a reason to trade.",
    "The effects are links in past data, not causes. Stocks, runs and imports also react to the spread.",
    "These are spot prices for prompt barrels. They leave out freight, pipeline space, grade changes and the time a cargo takes to arrive.",
    "BARREL has no past versions of EIA's data, so it uses today's figures. Later corrections are therefore already in the history.",
    "EIA does not say exactly when it posts daily prices. BARREL counts each one as public three business days later.",
    "Shipments from the Gulf Coast to the East Coast enter only through days of cover, as part of a 12-month average. EIA publishes them monthly, about two months late.",
    "The weather source turned colder in 2020 and 2022 without an explanation. The normal follows such a change within about a year, because nobody could know of it sooner. "
    "Until then, the weather looks slightly colder than it was.",
    "A few months have no estimate, because the weather archive is wrong in those months and BARREL leaves them out.",
]


def method(report: dict, w: pd.DataFrame | None = None) -> list[str]:
    """The method behind one trained result. What it says about ranges depends on the kind that the tuning years chose, and on how that kind did in the test."""
    kind = report["design"]["range"]
    out = [text.replace(_WIDENS, _WIDENS if kind["power"] else "").replace(_LEARNS, _LEARNS if kind.get("step") else "") for text in METHOD]
    held = measured(w) if w is not None else {}
    found = f"In the test, its {LEVELS[0]}% range held the spread in {held[LEVELS[0]]:.0f}% of the weeks and its {LEVELS[1]}% range in {held[LEVELS[1]]:.0f}%. " if held else ""
    return [*out, f"This is the fourth kind of range. The {LEVELS[0]}% range of the first three held the spread in only 64% to 69% of the test weeks. The present kind is the best of {len(RANGES)} on weeks up to 2019, "
                  f"each judged on the same weeks. {found}We had already seen how the earlier ones did in the test years, so this test is not fully independent."]


def measured(w: pd.DataFrame) -> dict[int, float]:
    """Percent of the test weeks that each range held, by level. Empty until there is a year of results."""
    return {c["level"]: c["inside"] for c in coverage(w) if c["period"] == "test" and c["weeks"] >= 52}


def held_by_year(w: pd.DataFrame, level: int = LEVELS[0]) -> dict[int, float]:
    """Percent of the weeks that one range held in each test year with at least half a year of results."""
    part = w[w.index > TUNING_END][["spread", f"low{level}", f"high{level}"]].dropna()
    inside = part["spread"].between(part[f"low{level}"], part[f"high{level}"])
    return {int(y): float(100 * g.mean()) for y, g in inside.groupby(inside.index.year) if len(g) >= 26}


def _cents(v: float) -> str:
    return f"{v:.1f} c/gal"


def join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def verdict(w: pd.DataFrame, report: dict) -> dict:
    """What the test years say, written from the numbers so that the words cannot drift away from them."""
    names = {m["id"]: m["name"] for m in report["models"]}
    shown = report["model"]
    rows = {r["id"]: r for r in scores(w, [*BASELINES, *names]) if r["period"] == "test"}
    n = rows[shown]["weeks"]
    if n < 52:
        return {"beats_no_change": None, "beats": [], "headline": "There is no test result yet.",
                "points": ["The test starts in January 2020 and needs a year of results. BARREL chose this model with data up to the end of 2019, "
                           "so earlier estimates say little about how well it works."]}
    better = lambda test: test["p"] is not None and test["p"] < 0.05 and test["mean"] < 0
    winners = [i for i in names if better(rows[i]["against"])]
    part = w[w.index > TUNING_END].dropna(subset=["spread", *BASELINES, *names])
    averages = ["seasonal", "long_run", "past_year"]
    beaten = [i for i in averages if better(compare(part["spread"], part[shown], part[i]))]
    not_beaten = [i for i in averages if i not in beaten]
    listed = lambda ids: join([f"the {BASELINES[i][0].lower()} ({_cents(rows[i]['mae'])})" for i in ids])

    if shown in winners:
        headline = "The model beat the last known spread in the test years."
    elif winners:
        headline = "The model on show did not beat the last known spread, but another model did."
    else:
        headline = "No model beat the last known spread."
    points = [f"In {n} test weeks since January 2020, the model on show ({names[shown]}) was wrong by {_cents(rows[shown]['mae'])} on average. "
              f"Assuming no change from the last spread was wrong by {_cents(rows['no_change']['mae'])}."]
    if not not_beaten:
        points.append(f"It did beat every simple average: {listed(beaten)}. So the inputs help to describe what is normal.")
    elif beaten:
        points.append(f"It beat {listed(beaten)}. It did not clearly beat {listed(not_beaten)}. So the inputs add little to a plain average.")
    else:
        points.append(f"It did not clearly beat a plain average either: {listed(not_beaten)}.")
    years = [y for y in by_year(w, shown) if y["year"] > TUNING_END.year and y["weeks"] >= 26]
    if len(years) > 1:
        calm, wild = min(years, key=lambda y: y["model"]), max(years, key=lambda y: y["model"])
        points.append(f"Errors depend on the year. They averaged {_cents(calm['model'])} in {calm['year']} and {_cents(wild['model'])} in {wild['year']}.")
    if held := measured(w):
        narrow = [level for level in LEVELS if held[level] < level - 5]
        share = lambda level: f"{'only ' if level in narrow else ''}{held[level]:.0f}%"
        text = f"The {LEVELS[0]}% range held the spread in {share(LEVELS[0])} of the test weeks, and the {LEVELS[1]}% range in {share(LEVELS[1])}."
        if len(each := held_by_year(w)) > 1:
            worst, best = min(each, key=each.get), max(each, key=each.get)
            text += f" By year, the {LEVELS[0]}% range held between {each[worst]:.0f}% ({worst}) and {each[best]:.0f}% ({best})."
        points.append(text + (f" Treat {'both ranges' if len(narrow) > 1 else f'the {narrow[0]}% range'} as too narrow." if narrow else "") + " Every range falls behind when the market changes quickly.")
    closing = next(g for g in gaps(w) if g["period"] == "test" and g["ahead"] == AHEAD[-1])
    if closing["weeks"] >= 52:
        ahead, fair, plain, none = closing["ahead"], closing["fair"], closing["long_run"], closing["no_change"]
        sure = lambda p: p is not None and p < 0.05
        if fair < none:
            by = lead_by_year(w, ahead)
            alone = by is not None and by["share"] > 50 and not (by["fair"] < by["no_change"] and sure(by["p"]))        # one year made the difference
            text = "Gaps to fair value have tended to close." if sure(closing["against_no_change"]) and not alone else "There is only weak evidence that gaps to fair value close."
            text += (f" Moving part of the way from the last spread towards fair value gave a better guess of the spread {ahead} reports later: "
                     f"wrong by {_cents(fair)}, against {_cents(none)} for no change.")
            text += "" if sure(closing["against_no_change"]) else " That lead could be chance."
            if alone:
                text += f" {'All' if by['share'] >= 100 else 'About ' + format(by['share'], '.0f') + '%'} of it came from {by['year']}. Without that year, the errors were {_cents(by['fair'])} and {_cents(by['no_change'])}."
            if by and by["worse"]:
                text += f" In {join([str(y) for y in by['worse']])}, no change was the better guess."
            if fair < plain and sure(closing["against_long_run"]):
                text += f" It also beat moving towards the long-run average ({_cents(plain)})."
            else:
                how = "about as well" if fair < plain else "better" if sure(closing["against_long_run"]) else "at least as well"
                text += f" Moving towards the long-run average did {how} ({_cents(plain)}), so the inputs add no proven signal about timing."
            points.append(text)
        else:
            points.append(f"Gaps to fair value did not close reliably. {ahead} reports later, moving towards fair value was wrong by {_cents(fair)}, against {_cents(none)} for no change.")
    points.append("Use fair value to see whether the spread looks normal for these conditions. BARREL has not tested it as a trading rule and makes no claim about profit.")
    return {"beats_no_change": shown in winners, "beats": beaten, "headline": headline, "points": points}


_MEANS = {
    "returns to a mean": "The spread returns to a stable average, so it makes sense to ask what is normal.",
    "returns to a mean, but the mean has shifted": "The spread returns to an average, but that average has shifted over the years. What was normal ten years ago may not be normal now.",
    "wanders": "The spread wanders without a stable average, so a model of its level can mislead.",
    "unclear": "The tests do not agree on whether the spread returns to a stable average.",
}


def checks(report: dict) -> list[dict]:
    """The statistical checks in plain English. ``ok`` is False where a reader should take care."""
    out: list[dict] = []
    add = lambda id_, title, ok, text: out.append({"id": id_, "title": title, "ok": ok, "text": text})
    leak = report["leak_check"]
    add("look_ahead", "Could the model see the future?", leak["identical"] == leak["dates"],
        f"We rebuilt the inputs for {leak['dates']} past reports from only what was public at that minute. "
        f"{'All' if leak['identical'] == leak['dates'] else leak['identical']} of them matched exactly."
        + (" Another test does the same for the weather normal, which comes ready-made from the refresh." if "heating" in report["inputs"] else ""))

    clear, unclear = [], []
    for c in report["regression"]["coefficients"]:
        if c["id"] not in SEASON:
            (clear if c["p"] < 0.05 else unclear).append(c)
    named = lambda rows: join([f"{_inside(c['label'])} ({c['effect']:+.1f} c/gal)" for c in rows]).replace("-", "−")
    text = f"For a typical move in each input, these effects stand out from chance: {named(clear)}." if clear else "No input has an effect that stands out from chance."
    text += f" These do not: {join([_inside(c['label']) for c in unclear])}." if unclear else ""
    wrong = [c for c in clear if c["sign_agrees"] is False]
    text += f" This one points the opposite way to what economics suggests: {join([_inside(c['label']) for c in wrong])}." if wrong else ""
    add("effects", "Which inputs matter?", bool(clear) and not wrong, text)

    add("stationarity", "Is there a normal level?", report["stationarity"]["spread"]["verdict"] == "returns to a mean", _MEANS[report["stationarity"]["spread"]["verdict"]])
    a = report["autocorrelation"]
    add("autocorrelation", "Do errors last?", a["lag1"] < 0.3,
        f"The error in one week has a correlation of {a['lag1']:.2f} with the error in the next. So {a['weeks']} weeks tell us about as much as "
        f"{a['effective_weeks']:.0f} unrelated ones would. The ranges around the effects allow for this.")
    c = report["collinearity"]
    pair = join([_inside(INPUTS[i].label) for i in c["closest_pair"]])
    add("collinearity", "Do inputs overlap?", c["largest"] < 5, f"The closest pair is {pair}, with a correlation of {c['closest_correlation']:.2f}. "
        + ("The model cannot fully separate their effects, so read them together." if abs(c["closest_correlation"]) > 0.7 else "The overlap is small enough to read effects one by one."))
    b = report["breaks"]
    when, flips = pd.Timestamp(b["date"]), [_inside(e["label"]) for e in b["effects"] if e["flipped"] and e["id"] not in SEASON]
    add("breaks", "Did the relationship change?", b["p"] >= 0.05 and not flips,
        (f"Yes. The strongest break is around {when:%B %Y}." if b["p"] < 0.05 else f"The strongest sign of a change is around {when:%B %Y}, but a change that size could be chance (p = {b['p']:.2f}).")
        + (f" Since then, the {'effects' if len(flips) > 1 else 'effect'} of {join(flips)} {'have' if len(flips) > 1 else 'has'} pointed the other way." if flips else ""))
    d = report["drift"]
    outside = [f"{_inside(i['label'])} ({i['outside']:.0f}% of weeks)" for i in d["inputs"] if i["outside"] >= 20]
    add("drift", "Is the last year different?", d["ratio"] < 1.5 and not outside,
        f"Average errors in the last 52 weeks were {d['ratio']:.1f} times those up to 2019 ({_cents(d['recent_mae'])} against {_cents(d['tuning_mae'])})."
        + (f" {'These inputs were' if len(outside) > 1 else 'This input was'} often beyond the range that held 98% of earlier values: {join(outside)}." if outside else ""))
    return out


def _inside(label: str) -> str:
    """A label for use inside a sentence: keep names, lower the first letter of common words."""
    return label if label.split()[0] in {"East", "Gulf", "US"} else label[0].lower() + label[1:]
