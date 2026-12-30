"""The check of the forecast models: misses, bands, inputs and retraining."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from barrel.config import get_settings
from barrel.core import provenance
from barrel.forecasting import forward as F
from barrel.forecasting import monitoring as Q
from barrel.forecasting import nowcast as N
from barrel.forecasting.features import FEATURES, GRID_START, WEATHER_NORMAL, WEEK, FeatureBuilder, release_fingerprint
from barrel.forecasting.registry import NotTrained, Registry

RNG = np.random.default_rng(3)
NORMAL = np.abs(RNG.normal(size=260))


# -- misses --------------------------------------------------------------------------
def test_larger_misses_are_unusual_only_if_they_are_also_rare():
    assert not Q.stretch(NORMAL)["unusual"]
    worse = Q.stretch(np.r_[NORMAL, 1.6 * np.abs(RNG.normal(size=Q.RECENT))])
    assert worse["unusual"] and worse["ratio"] > Q.LARGER and worse["percentile"] >= Q.RARE
    waves = np.tile(np.repeat([0.6, 1.4], 2 * Q.RECENT), 3)                              # this large every year, so not rare
    assert Q.stretch(waves)["ratio"] > Q.LARGER and not Q.stretch(waves)["unusual"]
    assert Q.stretch(NORMAL[:Q.RECENT * 2])["recent"] is None                            # too short to say


def test_the_recent_stretch_is_compared_with_the_weeks_before_it():
    values = np.r_[np.full(100, 2.0), np.full(Q.RECENT, 3.0)]
    s = Q.stretch(values)
    assert (s["recent"], s["before"], s["ratio"]) == pytest.approx((3.0, 2.0, 1.5))


def test_the_range_of_luck_widens_with_the_horizon():
    low, high = Q.luck(1)
    assert (low, high) == pytest.approx((0.691, 0.909), abs=0.001)
    assert Q.luck(12)[0] < Q.luck(4)[0] < low and Q.luck(12)[1] == 1.0
    draws = RNG.random((4000, 52)) < 0.80
    assert np.mean([low <= x <= high for x in draws.mean(axis=1)]) == pytest.approx(0.95, abs=0.02)


# -- inputs --------------------------------------------------------------------------------
def test_drift_is_measured_against_the_earlier_rows_only():
    steady = RNG.normal(size=1000)
    moved = np.r_[steady[:-Q.YEAR], steady[-Q.YEAR:] + 2.0]
    a, b = Q.psi_history(steady, 600), Q.psi_history(moved, 600)
    assert a[-1] < 0.25 < 1.0 < b[-1] and np.isnan(a[:600]).all()
    np.testing.assert_allclose(a[600:-Q.YEAR], b[600:-Q.YEAR])                           # the earlier readings do not know about the later jump


def test_drift_by_hand():
    values = np.r_[np.tile([1.0, 2.0, 3.0, 4.0, 5.0], 80), np.full(Q.YEAR, 5.0)]
    before, now = np.full(5, 80.5) / 402.5, np.array([0.5, 0.5, 0.5, 0.5, Q.YEAR + 0.5]) / (Q.YEAR + 2.5)
    assert Q.psi_history(values, 300)[-1] == pytest.approx(np.sum((now - before) * np.log(now / before)))


def test_missing_rows_do_not_count():
    values = RNG.normal(size=800)
    values[-40:] = np.nan
    assert np.isnan(Q.psi_history(values, 500)[-1]) and np.isfinite(Q.psi_history(values, 500)[-30])


# -- retraining --------------------------------------------------------------------------------
class FakeBundle:
    """A model card and its stored weeks, for three states of the data."""

    version = "stocks-test"

    def __init__(self, repo, **card):
        self.card = {"features": list(FEATURES), "weather_normal": WEATHER_NORMAL, "trained_through": f"{repo.latest_period('W'):%Y-%m-%d}"} | card
        self.stored = repo.get("W.stocks_end.GASOLINE.US")

    def table(self, name, columns):
        return pd.DataFrame({"key": "W.stocks_end.GASOLINE.US", "week": self.stored.index, "last": self.stored.to_numpy(), "scale": 1.0})


@pytest.fixture
def small(make_repo):
    weeks = pd.date_range("2019-01-04", "2026-12-18", freq="W-FRI")
    stocks = pd.Series(np.linspace(220.0, 240.0, len(weeks)), index=weeks)
    return make_repo({("W", "stocks_end", "GASOLINE", "US"): stocks, ("W", "stocks_end", "DISTILLATE", "US"): stocks / 2}), stocks


def test_when_models_need_training_again(small, make_repo):
    repo, stocks = small
    fine = {"horizon": 1, "ratio": 1.0, "unusual": False}
    assert Q.retraining(repo, FakeBundle(repo), [fine]) == (Q.GOOD, [])
    at = lambda weeks: f"{repo.latest_period('W') - weeks * WEEK:%Y-%m-%d}"
    assert Q.retraining(repo, FakeBundle(repo, trained_through=at(46)), [fine])[0] == Q.WATCH
    for card, horizons, words in (({"trained_through": at(53)}, [fine], "53 weeks old"), ({"features": ["something else"]}, [fine], "inputs have changed"), ({"weather_normal": None}, [fine], "inputs have changed"), ({"release_times": "00000000"}, [fine], "other release times"), ({}, [fine, {"horizon": 4, "ratio": 1.31, "unusual": True}], "4 weeks ahead are 31% larger")):
        state, reasons = Q.retraining(repo, FakeBundle(repo, **card), horizons)
        assert state == Q.RETRAIN and len(reasons) == 1 and words in reasons[0]
    silent = FakeBundle(repo)
    del silent.card["weather_normal"]                            # a card from before the weather normal followed the source
    assert Q.retraining(repo, silent, [fine])[0] == Q.RETRAIN
    same = release_fingerprint(pd.date_range(GRID_START, FakeBundle(repo).card["trained_through"], freq="W-FRI"))
    assert Q.retraining(repo, FakeBundle(repo, release_times=same), [fine]) == (Q.GOOD, [])
    revised = stocks + np.where(np.arange(len(stocks)) % 10 == 0, 0.5, 0.0)
    state, reasons = Q.retraining(make_repo({("W", "stocks_end", "GASOLINE", "US"): revised, ("W", "stocks_end", "DISTILLATE", "US"): stocks}), FakeBundle(repo), [fine])
    assert state == Q.RETRAIN and "changed 10% of the past figures" in reasons[0]


def test_other_code_or_packages_than_at_the_training_are_named(small):
    """A stored model still works then, so this alone is no reason to train. But a new training can give other figures, and the reader must know why."""
    made = provenance.made_with("weekly", "numpy")
    card = made | {"name": "stocks", "label": "Closing stocks", "measure": "stocks", "trained_through": "2026-12-18", "created_at": "", "test_start": "2022-01-01"}
    text = lambda **change: Q._group("weekly", SimpleNamespace(card=card | change, version="stocks-1"), Q.GOOD, [], [], [], [], "The models work as they did in the test.", [1], 24)["text"]
    assert text() == "The models work as they did in the test."
    assert "The code has changed since this training, in models.py." in text(code_files=made["code_files"] | {"forecasting/models.py": "0" * 12})
    assert text(packages={"numpy": "1.0"}).startswith("The models work as they did in the test. This computer has numpy ") and "instead of 1.0" in text(packages={"numpy": "1.0"})
    repo, _ = small
    other = FakeBundle(repo, code_files={"forecasting/models.py": "0" * 12})
    assert Q.retraining(repo, other, [{"horizon": 1, "ratio": 1.0, "unusual": False}]) == (Q.GOOD, [])


def test_new_models_that_wait_for_a_later_report_say_so():
    newest, card = pd.Timestamp("2026-12-18"), {"first_report": "2027-01-01", "before": "stocks-1"}
    assert "start with the report for the week ending 1 January 2027" in Q.starts_later(card, newest)
    assert Q.starts_later(card, newest + WEEK) == "" == Q.starts_later({}, newest) == Q.starts_later({"first_report": "2026-12-25", "before": None}, newest)


# -- on the real models ------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def builder(repo) -> FeatureBuilder:
    return FeatureBuilder(repo)


@pytest.fixture
def bundle():
    registry = Registry(N.KIND)
    try:
        return N.trained(registry)["utilization"]
    except NotTrained:
        pytest.skip("The nowcast has not been trained on this computer.")


@pytest.mark.data
def test_recent_misses_match_the_stored_estimates(repo, builder, bundle):
    every = Q.past(repo, builder, bundle, N.KIND)
    rows = [Q.series_check(p, bundle.card["trained_through"]) for p in every]
    t = bundle.table("backtest").astype({"key": str})
    for entry, row in zip(bundle.card["models"], rows):
        x = t[(t["key"] == entry["key"]) & (t["target_week"] >= "2022-01-01")].copy()
        x["actual"] = x["target_week"].map(repo.get(entry["key"])).where(x["actual"].notna() | (x["target_week"] > x["week"].max()))
        miss = (x["in_use"] - x["actual"]).abs().dropna()
        if repo.latest_period("W") == pd.Timestamp(bundle.card["trained_through"]):
            assert row["recent_miss"] == pytest.approx(miss.iloc[-Q.RECENT:].mean()) and row["test_miss"] == pytest.approx(miss.iloc[:-Q.RECENT].mean())
        assert row["reports"] == Q.RECENT and 0.5 < row["cover80"] <= 1.0 and row["key"] == entry["key"]
    together = Q.horizon_check(every, rows, 1)
    assert together["series"] == 6 and 0.4 < together["ratio"] < 2.5 and 0.6 < together["cover80"] < 1.0


@pytest.mark.data
def test_misses_are_held_against_the_rule_that_was_hardest_to_beat(repo, builder, bundle):
    """The screen says "the best simple rule". The rule that looked best from 2015 to 2021 is another one for some series."""
    stocks, other = Registry(N.KIND).current("stocks"), 0
    t = stocks.table("backtest").astype({"key": str})
    for p in Q.past(repo, builder, stocks, N.KIND):
        best, stored = min(p.entry["against"], key=lambda k: p.entry["against"][k]["mae"]), t[t["key"] == p.entry["key"]].set_index("week")
        assert Q.series_check(p, stocks.card["trained_through"])["rule"] == N.RULES[best].name
        both = p.weeks.intersection(stored.index)
        np.testing.assert_allclose(pd.Series(p.rule, index=p.weeks)[both], stored.loc[both, best])
        other += best != p.entry["rule"]
    assert other or all(min(e["against"], key=lambda k: e["against"][k]["mae"]) == e["rule"] for e in stocks.card["models"])


def test_the_best_rule_of_a_weekly_forecast_is_the_one_since_2022():
    entry = {"chosen": "blend", "rule": "last_value", "test": {"mae": 90.0, "rule_mae": 120.0}, "against": {"last_value": {"mae": 120.0, "gain_pct": 25.0, "p_value": 0.01}, "seasonal_naive": {"mae": 100.0, "gain_pct": 10.0, "p_value": 0.04}}}
    assert Q.best_rule(entry, "weekly") == "seasonal_naive"
    assert Q.best_rule({"rule": "average_change", "against": {"average_change": {"mae": 4.40}, "no_change": {"mae": 4.11}}}, N.KIND) == "no_change"


@pytest.mark.data
def test_the_check_goes_on_after_the_training_date(repo, builder, bundle, monkeypatch):
    """Pretend that training ended ten weeks earlier: the models in use then give the last ten estimates."""
    stored = {p.entry["key"]: p for p in Q.past(repo, builder, bundle, N.KIND)}
    monkeypatch.setitem(bundle.card, "trained_through", f"{repo.latest_period('W') - 10 * WEEK:%Y-%m-%d}")
    for p in Q.past(repo, builder, bundle, N.KIND):
        before = stored[p.entry["key"]]
        assert p.weeks.equals(before.weeks) and p.weeks[-1] == repo.latest_period("W")
        np.testing.assert_allclose(p.value[:-10], before.value[:-10])
        assert np.nanmax(np.abs(p.value[-10:] - before.value[-10:])) < 3.0 and np.isfinite(p.value[-10:]).all()          # points of utilization


@pytest.mark.data
def test_a_result_survives_saving(tmp_path):
    settings = replace(get_settings(), data_dir=tmp_path)
    assert Q.load(settings) is None
    Q.save({"made_at": "2026-12-29", "groups": [{"ratio": 0.123456789, "n": 3, "none": None}]}, settings)
    assert Q.load(settings) == {"made_at": "2026-12-29", "groups": [{"ratio": 0.123457, "n": 3, "none": None}]} and Q.saved_at(settings).parent.name == "models"


@pytest.mark.data
def test_the_balance_goes_out_of_date_with_its_test_or_with_new_weekly_models(repo, monkeypatch):
    """A new month is no reason to train again: the live balance starts from it by itself."""
    registry, weekly = Registry("forward"), Registry("weekly")
    if "balance" not in registry.names() or "stocks" not in weekly.names():
        pytest.skip("The forecasts have not been trained on this computer.")
    bundle = registry.current("balance")
    monkeypatch.setattr(bundle, "card", dict(bundle.card))                               # everybody shares the loaded model, so change a copy
    card = bundle.card
    newest = repo.latest_period("W")
    card |= {"last_month": "2026-01-31", "weekly_models": weekly.current("stocks").version, "trained_through": f"{newest - 20 * WEEK:%Y-%m-%d}", "figures": {}}       # the next test covers its figures
    fresh = Q.forward_check(repo, registry, weekly)
    assert fresh["state"] == Q.GOOD and not fresh["reasons"] and "outcomes up to January 2026" in fresh["text"]
    card |= {"trained_through": f"{newest - 50 * WEEK:%Y-%m-%d}"}
    assert Q.forward_check(repo, registry, weekly)["state"] == Q.WATCH
    card |= {"trained_through": f"{newest - 60 * WEEK:%Y-%m-%d}", "weekly_models": "older"}
    old = Q.forward_check(repo, registry, weekly)
    assert old["state"] == Q.RETRAIN and "60 weeks old" in old["reasons"][0] and "replaced since training" in old["reasons"][1] and SimpleNamespace(**old).command.endswith("-Only forecasts")


@pytest.mark.data
def test_the_balance_notices_figures_that_eia_revised(repo):
    """The card holds a short code for each line. New months and weeks do not change it, and one revised figure does."""
    fb = FeatureBuilder(repo)
    p = F.Panel(repo, "DISTILLATE", fb)
    month, week = p.months[p.last - 6], fb.weeks[-30]
    card = {"last_month": f"{month:%Y-%m-%d}", "trained_through": f"{week:%Y-%m-%d}", "figures": {"DISTILLATE": F.fingerprints(p, month, week)}}
    lines = len(p.lines) * 6 + 6
    assert F.revised_lines(repo, card, fb) == (0, lines) and F.revised_lines(repo, {}) == (0, 0)
    p.x[1, p.lines.index("imports"), p.last - 20] += 5.0
    assert [k for k, v in F.fingerprints(p, month, week).items() if v != card["figures"]["DISTILLATE"][k]] == ["P1.imports"]
    p.x[1, p.lines.index("exports"), p.last] += 5.0                                      # after the training: that is news and no revision
    assert sum(v != card["figures"]["DISTILLATE"][k] for k, v in F.fingerprints(p, month, week).items()) == 1


@pytest.mark.data
def test_the_monthly_balance_is_held_against_the_best_rule_since_2022():
    registry = Registry("forward")
    if "balance" not in registry.names():
        pytest.skip("The forecasts have not been trained on this computer.")
    bundle = registry.current("balance")
    m, horizons = bundle.table("metrics"), Q.forward_horizons(bundle)
    assert [h["horizon"] for h in horizons] == list(range(1, F.AHEAD + 1))
    for h in horizons:
        t = m[(m["period"] == "test") & (m["lead"] == h["horizon"])]
        best = t[[f"mae_{rule}" for rule in F.RULES]].min(axis=1)
        t, best = t[(t["mae"] > 0) & (best > 0)], best[(t["mae"] > 0) & (best > 0)]
        against = lambda rule: np.exp(np.log(t["mae"] / rule).mean())
        assert h["series"] == len(t) and h["against_rule"] == pytest.approx(against(best)) and h["against_rule"] >= against(t["mae_rule"])
        assert h["cover80"] == pytest.approx(t["cover80"].mean())


def test_words_say_how_misses_moved():
    horizons = [{"ratio": 0.90}, {"ratio": 0.94}]
    assert "8% smaller than before" in Q.words(Q.GOOD, [], horizons, [])
    drifted = {"name": "Refining margin, against its last year", "unusual": True}
    assert Q.words(Q.GOOD, [], [{"ratio": 1.0}], [drifted, drifted | {"unusual": False}]).endswith("about the same as before. 1 of 2 inputs is at an unusual level: refining margin.")
    assert Q.words(Q.RETRAIN, ["One reason.", "Another."], horizons, []) == "One reason. Another."
