"""The baselines and models behind the weekly forecasts.

Every model predicts the same thing: the move from the anchor over the horizon, in units of
``Design.scale`` (see ``features.py``). ``Design.to_level`` turns it back into barrels.

Fitting trees needs LightGBM and fitting SARIMAX needs statsmodels, so both are imported only
inside the fitting functions. Predicting needs NumPy alone. That keeps the server small and
quick, and it means a stored forecast can be reproduced without either package.

A fitted model is a plain dictionary of numbers and arrays, so it can be saved as data and
read by anyone.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .features import FEATURES, WEEK, Design
from .targets import FORECAST_PRODUCTS, FORECAST_REGIONS

Params = dict[str, Any]


@dataclass(frozen=True)
class ModelInfo:
    name: str
    how: str
    baseline: bool = False


MODELS: dict[str, ModelInfo] = {
    "last_value": ModelInfo("Last value", "Nothing changes from the latest report.", True),
    "seasonal_naive": ModelInfo("Same as last year", "For stocks, the latest level plus last year's change over the same weeks. For flows, the value in the same week last year.", True),
    "average_change": ModelInfo("Five-year average change", "The latest level plus the average move over the same weeks in the last five years.", True),
    "rolling_mean": ModelInfo("Four-week average", "The average of the last four weeks.", True),
    "seasonal_regression": ModelInfo("Seasonal regression", "A regression on the time of year, holidays and the usual seasonal move only."),
    "ridge": ModelInfo("Ridge regression", "A regression on all features that shrinks weak effects towards zero. One for each series."),
    "ets": ModelInfo("Exponential smoothing", "Smooths the gap to the five-year average and carries it forward with a fading trend."),
    "sarimax": ModelInfo("SARIMAX", "An ARIMA model of the weekly change with smooth seasonal terms. Fitted for a few headline series only."),
    "forest": ModelInfo("Random forest", "The average of many decision trees, trained on every series of the same kind together."),
    "boosting": ModelInfo("Gradient boosting", "LightGBM trees that predict the middle outcome, trained on every series of the same kind together."),
    "blend": ModelInfo("Average of the best three", "The plain average of the three methods that did best from 2015 to 2021 for this measure and horizon. A simple rule can be one of them."),
}
BASELINES: tuple[str, ...] = tuple(k for k, m in MODELS.items() if m.baseline)
SEASON_FEATURES = ("normal_move", "median_move", "last_year_move", "season_s1", "season_c1", "season_s2", "season_c2", "season_s3", "season_c3", "holidays")


# ---------------------------------------------------------------------------
# Baselines: nothing to fit
# ---------------------------------------------------------------------------
def baseline_moves(d: Design, values: np.ndarray) -> dict[str, np.ndarray]:
    """Moves predicted by each baseline for every origin week. ``values`` is the full weekly history."""
    anchor, scale = d.anchor.to_numpy(), d.scale.to_numpy()
    as_move = lambda level: (level - anchor) / scale
    average = np.nan_to_num(d.X["normal_move"].to_numpy(dtype=float))      # no history yet means no expected move
    return {
        "last_value": as_move(d.last.to_numpy()),
        "seasonal_naive": d.X["last_year_move"].to_numpy(dtype=float) if d.target.is_stock else as_move(_year_earlier(values, d.horizon)),
        "average_change": average,
        "rolling_mean": as_move(pd.Series(values).rolling(4, min_periods=1).mean().to_numpy()),
    }


def _year_earlier(values: np.ndarray, horizon: int) -> np.ndarray:
    """Level 52 weeks before the target week."""
    back = 52 - horizon
    return np.r_[np.full(back, np.nan), values[:-back]]


# ---------------------------------------------------------------------------
# Regressions
# ---------------------------------------------------------------------------
CLIP = 3.0      # inputs and outcomes further out than this many standard deviations are pulled in


def fit_ridge(X: np.ndarray, y: np.ndarray, alphas: tuple[float, ...], columns: tuple[str, ...] = tuple(FEATURES)) -> dict[float, Params]:
    """Ridge regression for several penalties at once. ``alpha`` is per observation, so it means the same for any sample size.

    Missing inputs count as average. Extreme values are pulled in, so that the spring of 2020
    does not decide the coefficients for every later year.
    """
    use = [list(FEATURES).index(c) for c in columns]
    X = X[:, use].astype(float)
    count = np.maximum(np.sum(~np.isnan(X), axis=0), 1)
    mean = np.nansum(X, axis=0) / count
    sd = np.sqrt(np.nansum((X - mean) ** 2, axis=0) / count)
    keep = sd > 1e-6
    Z = np.clip(np.nan_to_num((X[:, keep] - mean[keep]) / sd[keep]), -CLIP, CLIP)
    middle = np.median(y)
    width = CLIP * (1.4826 * np.median(np.abs(y - middle)) + 1e-9)
    target = np.clip(y, middle - width, middle + width)
    centre, level = Z.mean(axis=0), target.mean()
    Z = Z - centre
    values, vectors = np.linalg.eigh(Z.T @ Z)
    pull = vectors.T @ (Z.T @ (target - level))
    names = [c for c, k in zip(columns, keep) if k]
    out = {}
    for alpha in alphas:
        coef = vectors @ (pull / (values + alpha * len(y)))
        out[alpha] = {"columns": names, "mean": mean[keep], "sd": sd[keep], "coef": coef, "intercept": float(level - centre @ coef), "alpha": alpha, "rows": len(y)}
    return out


def ridge_contributions(p: Params, X: np.ndarray) -> np.ndarray:
    """Effect of each input on the predicted move. Rows add up to the prediction minus the intercept."""
    use = [list(FEATURES).index(c) for c in p["columns"]]
    Z = np.clip(np.nan_to_num((X[:, use].astype(float) - p["mean"]) / p["sd"]), -CLIP, CLIP)
    return Z * p["coef"]


def predict_ridge(p: Params, X: np.ndarray) -> np.ndarray:
    return ridge_contributions(p, X).sum(axis=1) + p["intercept"]


# ---------------------------------------------------------------------------
# Exponential smoothing
# ---------------------------------------------------------------------------
_ETS_GRID = np.array([(a, 0.0, 1.0) for a in (0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 1.0)]
                     + [(a, b, f) for a in (0.3, 0.6, 0.9) for b in (0.05, 0.15, 0.3) for f in (0.8, 0.9, 0.97)])


def ets_states(gap: np.ndarray, grid: np.ndarray = _ETS_GRID) -> tuple[np.ndarray, np.ndarray]:
    """Level and trend after each week for every row of ``grid`` (level weight, trend weight, damping)."""
    a, b, f = grid.T
    level, trend = np.full((len(grid), len(gap)), np.nan), np.zeros((len(grid), len(gap)))
    known = np.flatnonzero(~np.isnan(gap))
    if not len(known):
        return level, trend
    now, slope = np.full(len(grid), gap[known[0]]), np.zeros(len(grid))
    for t in range(known[0], len(gap)):
        expected = now + f * slope
        if np.isnan(gap[t]):
            now, slope = expected, f * slope
        else:
            now_new = a * gap[t] + (1 - a) * expected
            slope = b * (now_new - now) + (1 - b) * f * slope
            now = now_new
        level[:, t], trend[:, t] = now, slope
    return level, trend


def ets_moves(d: Design, states: tuple[np.ndarray, np.ndarray], grid: np.ndarray = _ETS_GRID) -> np.ndarray:
    """Predicted moves, one row for each grid row. The gap to the five-year average is what gets smoothed."""
    level, trend = states
    f = grid[:, 2][:, None]
    fade = np.sum([f ** i for i in range(1, d.horizon + 1)], axis=0)
    return (level + trend * fade + d.normal_level.to_numpy() - d.anchor.to_numpy()) / d.scale.to_numpy()


def ets_gap(d: Design) -> np.ndarray:
    return d.last.to_numpy() - d.normal_now.to_numpy()


def fit_ets(moves: np.ndarray, y: np.ndarray, rows: np.ndarray) -> int | None:
    """Row of the grid with the smallest average error over the training rows."""
    error = np.abs(moves[:, rows] - y[rows])
    if not np.isfinite(error).any():
        return None
    return int(np.argmin(np.nanmean(error, axis=1)))


# ---------------------------------------------------------------------------
# SARIMAX
# ---------------------------------------------------------------------------
#: Fitting takes about a second each time, so only headline series get one.
SARIMAX_TARGETS = ("W.stocks_end.GASOLINE.US", "W.stocks_end.DISTILLATE.US", "W.stocks_end.JET.US", "W.stocks_commercial.CRUDE.US",
                   "W.stocks_end.DISTILLATE.P1", "W.utilization.CRUDE.US")
SARIMAX_ORDER = (2, 1, 1)
_HARMONICS = 3


def _season_terms(weeks: pd.DatetimeIndex) -> np.ndarray:
    day = weeks.dayofyear.to_numpy() * 2 * np.pi / 365.25
    return np.column_stack([fn(k * day) for k in range(1, _HARMONICS + 1) for fn in (np.sin, np.cos)])


def fit_sarimax(values: np.ndarray, weeks: pd.DatetimeIndex, rows: np.ndarray, start: Params | None = None) -> Params | None:
    """Maximum likelihood fit on the weeks in ``rows``."""
    import warnings

    from statsmodels.tsa.statespace.sarimax import SARIMAX

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = SARIMAX(values[rows], exog=_season_terms(weeks[rows]), order=SARIMAX_ORDER, simple_differencing=True)
        fit = model.fit(disp=False, maxiter=60, start_params=None if start is None else start["raw"], cov_type="none")
    names, raw = model.param_names, np.asarray(fit.params, dtype=float)
    pick = lambda kind: raw[[i for i, n in enumerate(names) if n.startswith(kind)]]
    if not np.isfinite(raw).all():
        return None
    return {"season": pick("x"), "ar": pick("ar."), "ma": pick("ma."), "raw": raw, "rows": int(np.sum(rows))}


def predict_sarimax(p: Params, values: np.ndarray, weeks: pd.DatetimeIndex, horizon: int) -> np.ndarray:
    """Forecast level for every origin week, from the fitted weights and the changes seen by then."""
    n, future = len(weeks), weeks.append(pd.DatetimeIndex([weeks[-1] + i * WEEK for i in range(1, horizon + 1)]))
    season = _season_terms(future) @ p["season"]
    drift = np.diff(season)                                      # seasonal part of each weekly change
    change = np.r_[np.nan, np.diff(values)]
    w = np.nan_to_num(change - np.r_[np.nan, drift[: n - 1]])    # change left after the season
    ar, ma = p["ar"], p["ma"]
    e = np.zeros(n)                                              # surprises
    for t in range(1, n):
        past = sum(a * w[t - i - 1] for i, a in enumerate(ar) if t - i - 1 >= 0) + sum(m * e[t - i - 1] for i, m in enumerate(ma) if t - i - 1 >= 0)
        e[t] = w[t] - past
    lagged = lambda a, i: np.r_[np.zeros(i), a[: n - i]] if i else a
    steps: list[np.ndarray] = []
    for step in range(1, horizon + 1):
        total = np.zeros(n)
        for i, a in enumerate(ar, 1):
            total += a * (steps[step - i - 1] if step > i else lagged(w, i - step))
        for j, m in enumerate(ma, 1):
            if j >= step:
                total += m * lagged(e, j - step)
        steps.append(total)
    origin = np.arange(n)
    return values + np.sum(steps, axis=0) + season[origin + horizon] - season[origin]


# ---------------------------------------------------------------------------
# Trees
# ---------------------------------------------------------------------------
TREE_COLUMNS: tuple[str, ...] = (*FEATURES, "region_code", "product_code")
TREE_SETTINGS: dict[str, Params] = {
    "boosting": {"objective": "quantile", "alpha": 0.5, "num_leaves": 15, "learning_rate": 0.04, "min_child_samples": 60, "feature_fraction": 0.4,
                 "bagging_fraction": 0.7, "bagging_freq": 1, "lambda_l2": 5.0, "rounds": 200},
    "forest": {"objective": "l2", "boosting": "rf", "num_leaves": 63, "min_child_samples": 20, "feature_fraction": 0.3, "bagging_fraction": 0.632,
               "bagging_freq": 1, "rounds": 100},
}
THREADS = 4


def tree_inputs(d: Design) -> np.ndarray:
    """Features plus codes for the region and the product, so one model can serve several series."""
    n = len(d.X)
    codes = [np.full(n, FORECAST_REGIONS.index(d.target.region)), np.full(n, FORECAST_PRODUCTS.index(d.target.product))]
    return np.column_stack([d.X.to_numpy(dtype="float32"), *codes]).astype("float32")


def fit_trees(kind: str, X: np.ndarray, y: np.ndarray, seed: int = 7, **override):
    """A LightGBM booster. Outcomes are pulled in to six typical surprises around the middle."""
    import lightgbm as lgb

    settings = {**TREE_SETTINGS[kind], **override}
    rounds = settings.pop("rounds")
    middle = np.median(y)
    width = 6 * 1.4826 * np.median(np.abs(y - middle)) + 1e-9
    data = lgb.Dataset(X, np.clip(y, middle - width, middle + width), feature_name=list(TREE_COLUMNS), params={"max_bin": 127, "verbosity": -1})
    return lgb.train({**settings, "seed": seed, "verbosity": -1, "num_threads": THREADS, "deterministic": True, "force_col_wise": True}, data, num_boost_round=rounds)


def pack_trees(booster) -> Params:
    """The trees as arrays, so they can be stored and evaluated without LightGBM.

    Inner nodes get the average of the leaves below them, weighted by training rows. The
    contributions need that, and it does not affect predictions.
    """
    dump = booster.dump_model()
    kinds = {"feature": "int16", "threshold": "float64", "left": "int32", "right": "int32", "value": "float64", "nan_left": "bool", "nan_is_zero": "bool"}
    nodes: dict[str, list] = {k: [] for k in kinds}

    def add(node: dict) -> tuple[int, float]:
        """Store a node and everything below it. Returns its row and how many training rows it holds."""
        at = len(nodes["feature"])
        for column in nodes.values():
            column.append(0)
        if "leaf_value" in node:
            nodes["feature"][at], nodes["value"][at] = -1, node["leaf_value"]
            return at, float(node.get("leaf_count", 1))
        if node["decision_type"] != "<=":
            raise ValueError("Only ordinary numeric splits can be stored.")
        nodes["feature"][at], nodes["threshold"][at] = node["split_feature"], node["threshold"]
        nodes["nan_left"][at], nodes["nan_is_zero"][at] = node["default_left"], node["missing_type"] != "NaN"
        (left, n), (right, m) = add(node["left_child"]), add(node["right_child"])
        nodes["left"][at], nodes["right"][at] = left, right
        nodes["value"][at] = (nodes["value"][left] * n + nodes["value"][right] * m) / max(n + m, 1.0)
        return at, n + m

    roots = [add(tree["tree_structure"])[0] for tree in dump["tree_info"]]
    packed = {k: np.asarray(v, dtype=kinds[k]) for k, v in nodes.items()}
    return {**packed, "roots": np.asarray(roots, dtype="int32"), "average": bool(dump.get("average_output", False))}


def tree_contributions(p: Params, row: np.ndarray) -> tuple[float, np.ndarray]:
    """Starting value and the effect of each input for one forecast. Together they add up to the prediction.

    Walking down a tree, each split changes the expected outcome. That change is credited to
    the input that was split on.
    """
    row, at = np.asarray(row, dtype=float), p["roots"].copy()
    base, effect = float(p["value"][at].sum()), np.zeros(len(row))
    while True:
        inner = p["feature"][at] >= 0
        if not inner.any():
            break
        node = at[inner]
        feature, x = p["feature"][node], row[p["feature"][node]]
        x = np.where(np.isnan(x) & p["nan_is_zero"][node], 0.0, x)
        left = np.where(np.isnan(x), p["nan_left"][node], x <= p["threshold"][node])
        below = np.where(left, p["left"][node], p["right"][node])
        np.add.at(effect, feature, p["value"][below] - p["value"][node])
        at[inner] = below
    share = 1 / len(at) if p["average"] else 1.0
    return base * share, effect * share


def predict_trees(p: Params, X: np.ndarray) -> np.ndarray:
    """Evaluate stored trees. Gives the same numbers as LightGBM."""
    out = np.empty(len(X))
    for i, row in enumerate(X):
        base, effect = tree_contributions(p, row)
        out[i] = base + effect.sum()
    return out
