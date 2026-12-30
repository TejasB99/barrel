"""How forecasts are tested: walk-forward runs, error measures, the Diebold-Mariano test and intervals.

The calendar
------------
    2015 to 2021   used to tune and choose models. Outcomes must fall inside these years.
    2022 onward    used once, to report how the chosen models did.

In both parts the models are fitted again each January, on outcomes that were already
published at that moment, and then forecast the whole year. So every number here is a
forecast that could have been made at the time, except that EIA's later revisions are in
the data (past vintages are not available).

Intervals are conformal. The half-width for a forecast is a high percentile of the same
model's own past errors at the same horizon, measured in typical weekly surprises. Only
errors already known when the forecast was made count. This needs no assumption about the
shape of the errors, but it does assume that the near future resembles the last five years.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator

import numpy as np
import pandas as pd

from . import models as M
from .features import FEATURES, Design, FeatureBuilder
from .targets import MAX_ZERO_SHARE

TRAIN_START = pd.Timestamp("1996-01-01")          # the five-year averages need 1991 onward
CHOOSE_YEARS = tuple(range(2015, 2022))
CHOOSE_END = pd.Timestamp("2021-12-31")
TEST_START = pd.Timestamp("2022-01-01")
ERROR_WEEKS = 260                                 # past errors behind an interval: about five years
MIN_ERRORS = 52
LEVELS = (0.80, 0.95)
ALPHAS = (0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0)  # ridge penalties to choose from. At the largest, almost nothing is left of the inputs
SEASON_ALPHA = 0.03
BLEND_SIZE = 3
MIN_GAIN = 0.02                                   # the average must beat the best simple rule by this much to be used


# ---------------------------------------------------------------------------
# Walk-forward runs
# ---------------------------------------------------------------------------
@dataclass
class Fold:
    """One January refit. ``fit_at`` is the moment of the first forecast it makes."""

    year: int
    fit_at: pd.Timestamp
    rows: np.ndarray            # origin weeks forecast by this fit


def folds(d: Design, years: Iterable[int], last_target: pd.Timestamp | None = None) -> Iterator[Fold]:
    for year in years:
        rows = np.asarray(d.weeks.year == year)
        if last_target is not None:
            rows &= np.asarray(d.target_weeks <= last_target)
        if rows.any():
            yield Fold(year, d.known_by[np.flatnonzero(rows)[0]], rows)


def training_rows(d: Design, at: pd.Timestamp) -> np.ndarray:
    return d.trainable(at) & np.asarray(d.weeks >= TRAIN_START)


def usable(d: Design) -> bool:
    """False for a series that is zero most of the time. Judged on data before the test years."""
    before = d.last[(d.weeks >= "2010-06-01") & (d.weeks <= CHOOSE_END)]
    return bool(before.notna().any() and (before == 0).mean() <= MAX_ZERO_SHARE)


@dataclass
class Run:
    """Walk-forward moves from every model, for one group of targets at one horizon."""

    designs: list[Design]
    moves: dict[str, np.ndarray]            # model -> [origin week, target], NaN where no forecast was made

    @property
    def weeks(self) -> pd.DatetimeIndex:
        return self.designs[0].weeks

    def put(self, model: str, column: int, rows: np.ndarray, values: np.ndarray) -> None:
        if model not in self.moves:
            self.moves[model] = np.full((len(self.weeks), len(self.designs)), np.nan)
        self.moves[model][rows, column] = values


def walk_forward(run: Run, fb: FeatureBuilder, years: Iterable[int], last_target: pd.Timestamp | None = None, alphas: tuple[float, ...] = ALPHAS,
                 trees: tuple[str, ...] = ("boosting", "forest"), sarimax: bool = True) -> None:
    """Add forecasts for ``years`` to ``run``. Ridge appears once for each penalty, as ``ridge@0.3``."""
    parts = list(folds(run.designs[0], years, last_target))
    inputs = [M.tree_inputs(d) for d in run.designs]
    for j, d in enumerate(run.designs):
        values, X, y = fb.grid(d.target.key), inputs[j][:, : len(FEATURES)], d.y.to_numpy()
        baselines = M.baseline_moves(d, values)
        smoothed = M.ets_moves(d, M.ets_states(M.ets_gap(d)))
        for fold in parts:
            train = training_rows(d, fold.fit_at)
            for name, moves in baselines.items():
                run.put(name, j, fold.rows, moves[fold.rows])
            for alpha, p in M.fit_ridge(X[train], y[train], alphas).items():
                run.put(f"ridge@{alpha}", j, fold.rows, M.predict_ridge(p, X[fold.rows]))
            season = M.fit_ridge(X[train], y[train], (SEASON_ALPHA,), M.SEASON_FEATURES)[SEASON_ALPHA]
            run.put("seasonal_regression", j, fold.rows, M.predict_ridge(season, X[fold.rows]))
            best = M.fit_ets(smoothed, y, train)
            if best is not None:
                run.put("ets", j, fold.rows, smoothed[best][fold.rows])
            if sarimax and d.target.key in M.SARIMAX_TARGETS:
                weights = sarimax_weights(fb, d, fold.fit_at)
                if weights is not None:
                    level = M.predict_sarimax(weights, values, d.weeks, d.horizon)
                    run.put("sarimax", j, fold.rows, ((level - d.anchor.to_numpy()) / d.scale.to_numpy())[fold.rows])
    for fold in parts:
        train = [training_rows(d, fold.fit_at) for d in run.designs]
        X = np.vstack([x[rows] for x, rows in zip(inputs, train)])
        y = np.concatenate([d.y.to_numpy()[rows] for d, rows in zip(run.designs, train)])
        for kind in trees:
            booster = M.fit_trees(kind, X, y)
            predicted = booster.predict(np.vstack([x[fold.rows] for x in inputs]), num_threads=M.THREADS)
            for j, part in enumerate(np.split(predicted, len(inputs))):
                run.put(kind, j, fold.rows, part)


def sarimax_weights(fb: FeatureBuilder, d: Design, at: pd.Timestamp) -> M.Params | None:
    """SARIMAX fitted on everything public at ``at``. The weights do not depend on the horizon, so they are kept."""
    seen = np.asarray((d.weeks >= TRAIN_START) & (d.known_by <= at))
    return fb._keep(("sarimax", d.target.key, at), lambda: M.fit_sarimax(fb.grid(d.target.key), d.weeks, seen))


def blend(moves: dict[str, np.ndarray], members: Iterable[str]) -> np.ndarray:
    """Plain average. A member that has no forecast for a series is left out."""
    stack = np.stack([moves[m] for m in members])
    count = np.sum(~np.isnan(stack), axis=0)
    return np.where(count > 0, np.nansum(stack, axis=0) / np.maximum(count, 1), np.nan)


# ---------------------------------------------------------------------------
# Error measures
# ---------------------------------------------------------------------------
def measures(actual: np.ndarray, predicted: np.ndarray, last: np.ndarray) -> dict[str, float | int | None]:
    """Error measures in the target's own unit. Positive bias means the forecast was too high."""
    ok = ~np.isnan(actual) & ~np.isnan(predicted)
    if not ok.any():
        return {"n": 0, "mae": None, "rmse": None, "bias": None, "direction": None}
    error = predicted[ok] - actual[ok]
    return {"n": int(ok.sum()), "mae": float(np.abs(error).mean()), "rmse": float(np.sqrt((error**2).mean())), "bias": float(error.mean()),
            "direction": direction(actual[ok], predicted[ok], last[ok])}


def direction(actual: np.ndarray, predicted: np.ndarray, last: np.ndarray) -> float | None:
    """Share of forecasts that called a rise or a fall correctly. None for a model that never calls one."""
    moved, called = np.sign(actual - last), np.sign(predicted - last)
    ok = (moved != 0) & (np.abs(predicted - last) > 1e-9)
    return float((moved[ok] == called[ok]).mean()) if ok.mean() > 0.5 else None


def diebold_mariano(error: np.ndarray, other: np.ndarray, horizon: int) -> tuple[float | None, float | None]:
    """Is the difference in average absolute error more than luck?

    Returns the average difference (negative means the first forecast was better) and a
    two-sided p-value. Forecasts that overlap have related errors, so the variance uses
    Newey-West weights over ``horizon - 1`` lags, and the statistic has the small-sample
    correction of Harvey, Leybourne and Newbold (1997).
    """
    ok = ~np.isnan(error) & ~np.isnan(other)
    d = np.abs(error[ok]) - np.abs(other[ok])
    n = len(d)
    if n < 30 or np.allclose(d, 0):
        return (float(d.mean()) if n else None), None
    centred = d - d.mean()
    variance = centred @ centred / n
    for lag in range(1, horizon):
        variance += 2 * (1 - lag / horizon) * (centred[lag:] @ centred[:-lag]) / n
    if variance <= 0:
        return float(d.mean()), None
    correction = np.sqrt(max((n + 1 - 2 * horizon + horizon * (horizon - 1) / n) / n, 1e-9))
    statistic = correction * d.mean() / np.sqrt(variance / n)
    from scipy.stats import t as student                   # only training needs it, so the server never loads it

    return float(d.mean()), float(2 * student.sf(abs(statistic), n - 1))


CLEAR = 0.05                                      # a corrected p-value below this counts as clearly more than luck


def adjusted(p: Iterable[float | None]) -> list[float | None]:
    """P-values corrected for the number of tests, with the method of Benjamini and Hochberg (1995).

    A table of 324 forecasts without any skill would still show a few with p < 0.05. Of the results whose
    corrected value is below 0.05, no more than 5% are expected to be luck. A missing value stays missing.
    """
    p = np.array([np.nan if x is None else x for x in p], dtype=float)
    known = np.flatnonzero(~np.isnan(p))
    order = known[np.argsort(p[known], kind="stable")]
    ranked = p[order] * len(order) / np.arange(1, len(order) + 1)
    p[order] = np.minimum(np.minimum.accumulate(ranked[::-1])[::-1], 1.0)
    return [None if np.isnan(x) else float(x) for x in p]


# ---------------------------------------------------------------------------
# Intervals
# ---------------------------------------------------------------------------
def conformal_radius(errors: np.ndarray, level: float) -> float:
    """Half-width that covered ``level`` of the past errors, with the usual correction for a finite sample."""
    past = np.sort(np.abs(errors[~np.isnan(errors)]))
    n = len(past)
    if n < MIN_ERRORS:
        return float("nan")
    return float(past[min(int(np.ceil((n + 1) * level)), n) - 1])


def walk_forward_radii(errors: np.ndarray, known_by: pd.DatetimeIndex, outcome_known: pd.DatetimeIndex) -> dict[float, np.ndarray]:
    """Half-width for each origin week from errors already known at the time, in the units of ``errors``."""
    n = len(errors)
    # The newest row whose outcome, and every outcome before it, was public when each forecast was made.
    newest = np.searchsorted(np.maximum.accumulate(outcome_known.asi8), known_by.asi8, side="right") - 1
    padded = np.r_[np.full(ERROR_WEEKS, np.nan), errors]
    windows = np.sort(np.abs(np.lib.stride_tricks.sliding_window_view(padded, ERROR_WEEKS)[np.minimum(newest, np.arange(n) - 1) + 1]), axis=1)
    count = np.sum(~np.isnan(windows), axis=1)
    out = {}
    for level in LEVELS:
        rank = np.minimum(np.ceil((count + 1) * level).astype(int), count) - 1
        out[level] = np.where(count >= MIN_ERRORS, windows[np.arange(n), np.maximum(rank, 0)], np.nan)
    return out


def coverage(actual: np.ndarray, predicted: np.ndarray, radius: np.ndarray) -> tuple[float | None, float | None]:
    """Share of outcomes inside the interval, and the average full width."""
    ok = ~np.isnan(actual) & ~np.isnan(predicted) & ~np.isnan(radius)
    if not ok.any():
        return None, None
    return float((np.abs(actual[ok] - predicted[ok]) <= radius[ok]).mean()), float(2 * radius[ok].mean())
