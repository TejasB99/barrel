"""The models: stored versions must give the same numbers as the packages that fitted them."""

import numpy as np
import pandas as pd
import pytest

from barrel.forecasting import models as M
from barrel.forecasting.features import FEATURES, Design
from barrel.forecasting.targets import TARGETS

WEEKS = pd.date_range("2008-01-04", periods=700, freq="W-FRI")


@pytest.fixture
def rng():
    return np.random.default_rng(11)


def design(values: np.ndarray, horizon: int, key: str = "W.stocks_end.JET.US") -> Design:
    """A small design whose five-year average is a flat 100."""
    weeks = WEEKS[: len(values)]
    s = lambda a: pd.Series(np.asarray(a, dtype=float), index=weeks)
    ahead = np.r_[values[horizon:], np.full(horizon, np.nan)]
    X = pd.DataFrame(0.0, index=weeks, columns=list(FEATURES))
    return Design(TARGETS[key], horizon, X, s(ahead - values), s(values), s(np.ones(len(values))), s(ahead), s(values), s(np.full(len(values), 100.0)), s(np.full(len(values), 100.0)),
                  weeks.tz_localize("UTC"), (weeks + pd.Timedelta(weeks=horizon)).tz_localize("UTC"))


# -- regression ---------------------------------------------------------------
def test_ridge_finds_the_right_inputs_and_its_parts_add_up(rng):
    X = rng.normal(size=(800, len(FEATURES)))
    y = 2.0 * X[:, 0] - 1.0 * X[:, 5] + 0.5 + rng.normal(0, 0.1, 800)
    p = M.fit_ridge(X, y, (0.01, 10.0))
    small, large = p[0.01], p[10.0]
    assert small["coef"][0] == pytest.approx(2.0, abs=0.1) and small["coef"][5] == pytest.approx(-1.0, abs=0.1)
    assert np.abs(large["coef"]).sum() < 0.3 * np.abs(small["coef"]).sum()             # a large penalty shrinks everything
    np.testing.assert_allclose(M.ridge_contributions(small, X).sum(axis=1) + small["intercept"], M.predict_ridge(small, X))


def test_ridge_treats_a_missing_input_as_average_and_limits_extremes(rng):
    X = rng.normal(size=(500, len(FEATURES)))
    p = M.fit_ridge(X, X[:, 0] + rng.normal(0, 0.1, 500), (0.1,))[0.1]
    average, missing, extreme, limit = (np.tile(p["mean"], (1, 1)) for _ in range(4))
    missing[0, 0], extreme[0, 0], limit[0, 0] = np.nan, 1e6, p["mean"][0] + M.CLIP * p["sd"][0]
    assert M.predict_ridge(p, missing)[0] == pytest.approx(M.predict_ridge(p, average)[0])
    assert M.predict_ridge(p, extreme)[0] == pytest.approx(M.predict_ridge(p, limit)[0])


# -- trees ------------------------------------------------------------------------
@pytest.mark.parametrize("kind", ["boosting", "forest"])
def test_stored_trees_equal_lightgbm(rng, kind):
    n = 1500
    X = rng.normal(size=(n, len(M.TREE_COLUMNS))).astype("float32")
    X[rng.random(X.shape) < 0.1] = np.nan                                                # inputs that did not exist yet
    X[:, 7] = np.round(X[:, 7])                                                          # ties at the split points
    y = np.nan_to_num(X[:, 0]) * 2 + np.where(np.isnan(X[:, 3]), 1.0, 0.0) + rng.normal(0, 0.5, n)
    booster = M.fit_trees(kind, X, y, rounds=25, num_threads=1)
    packed = M.pack_trees(booster)
    np.testing.assert_allclose(M.predict_trees(packed, X[:200]), booster.predict(X[:200]), rtol=1e-9, atol=1e-9)
    base, effect = M.tree_contributions(packed, X[0])
    assert base + effect.sum() == pytest.approx(booster.predict(X[:1])[0])


# -- time series ------------------------------------------------------------------
def test_sarimax_forecast_equals_statsmodels(rng):
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    season = 5 * np.sin(2 * np.pi * WEEKS.dayofyear.to_numpy() / 365.25)
    change = np.convolve(rng.normal(0, 1, len(WEEKS) + 2), [1, 0.5, 0.2], mode="valid")
    values = 100 + season + 0.2 * np.cumsum(change)
    cut, horizon = 600, 8
    p = M.fit_sarimax(values, WEEKS, np.arange(len(WEEKS)) < cut)
    reference = SARIMAX(values[:cut], exog=M._season_terms(WEEKS[:cut]), order=M.SARIMAX_ORDER, simple_differencing=False).smooth(p["raw"])
    expected = reference.forecast(horizon, exog=M._season_terms(WEEKS[cut: cut + horizon]))[-1]
    assert M.predict_sarimax(p, values, WEEKS, horizon)[cut - 1] == pytest.approx(expected, abs=0.02)


def test_sarimax_forecast_ignores_later_weeks(rng):
    values = 100 + np.cumsum(rng.normal(0, 1, len(WEEKS)))
    p = {"season": np.zeros(6), "ar": np.array([0.4, 0.1]), "ma": np.array([-0.2])}
    changed = values.copy()
    changed[500:] += 50
    np.testing.assert_allclose(M.predict_sarimax(p, values, WEEKS, 4)[:500], M.predict_sarimax(p, changed, WEEKS, 4)[:500])


def test_smoothing_carries_the_gap_to_normal_forward(rng):
    values = 100 + np.cumsum(rng.normal(0, 1, 300))
    d = design(values, 4)
    follow, damped = np.array([[1.0, 0.0, 1.0]]), np.array([[0.5, 0.2, 0.9]])
    np.testing.assert_allclose(M.ets_moves(d, M.ets_states(M.ets_gap(d), follow), follow)[0], 0.0, atol=1e-9)      # full weight on the last value: no move
    level, trend = M.ets_states(M.ets_gap(d), damped)
    fade = sum(0.9**i for i in range(1, 5))
    np.testing.assert_allclose(M.ets_moves(d, (level, trend), damped)[0], level[0] + trend[0] * fade + 100 - values)


def test_simple_rules_mean_what_the_screen_says():
    values = 100.0 + np.arange(120) % 52
    d = design(values, 4, "W.exports.JET.US")
    moves = M.baseline_moves(d, values)
    level = {name: values[-1] + m[-1] for name, m in moves.items()}
    assert level["last_value"] == values[-1]
    assert level["rolling_mean"] == pytest.approx(values[-4:].mean())
    assert level["seasonal_naive"] == values[-1 - 48]                                    # 52 weeks before the target week
    assert set(moves) == set(M.BASELINES)
