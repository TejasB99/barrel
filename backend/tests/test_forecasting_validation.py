"""Error measures, bands, the choice of model and the model store."""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from barrel.forecasting import features as F
from barrel.forecasting import models as M
from barrel.forecasting import train as T
from barrel.forecasting import validation as V
from barrel.forecasting import weekly as W
from barrel.forecasting.registry import NotTrained, Registry
from barrel.forecasting.targets import find_target


@pytest.fixture
def rng():
    return np.random.default_rng(5)


# -- error measures -------------------------------------------------------------
def test_error_measures():
    actual, predicted, last = np.array([10.0, 12.0, np.nan, 8.0]), np.array([11.0, 10.0, 5.0, 8.0]), np.array([9.0, 13.0, 9.0, 9.0])
    m = V.measures(actual, predicted, last)
    assert m["n"] == 3 and m["mae"] == pytest.approx(1.0) and m["bias"] == pytest.approx(-1 / 3) and m["rmse"] == pytest.approx(np.sqrt(5 / 3))
    assert m["direction"] == 1.0
    assert V.direction(actual, last, last) is None                                      # "no change" never calls a direction


def test_diebold_mariano_separates_skill_from_luck(rng):
    noise = rng.normal(0, 1, 400)
    better, p = V.diebold_mariano(noise, noise + rng.normal(0, 1.5, 400), 1)
    assert better < 0 and p < 0.001
    _, same = V.diebold_mariano(rng.normal(0, 1, 400), rng.normal(0, 1, 400), 1)
    assert same > 0.05
    assert V.diebold_mariano(noise, noise, 4)[1] is None
    # Overlapping forecasts hold less evidence than their number suggests.
    a, b = (np.convolve(rng.normal(0, s, 411), np.ones(12) / 12, mode="valid") for s in (1.0, 1.15))
    assert V.diebold_mariano(a, b, 12)[1] > V.diebold_mariano(a, b, 1)[1]


def test_a_long_table_of_tests_is_corrected_for_luck(rng):
    # The example of Benjamini and Hochberg (1995, table 1): 15 tests, of which 9 are below 0.05 and 4 remain.
    p = [0.0001, 0.0004, 0.0019, 0.0095, 0.0201, 0.0278, 0.0298, 0.0344, 0.0459, 0.3240, 0.4262, 0.5719, 0.6528, 0.7590, 1.0000]
    mixed = [p[i] for i in rng.permutation(15)]
    corrected = V.adjusted([None, *mixed, None])
    assert corrected[0] is None and corrected[-1] is None and sum(x < 0.05 for x in corrected[1:-1]) == 4
    assert all(q >= x for q, x in zip(corrected[1:-1], mixed)) and V.adjusted([]) == [] and V.adjusted([None]) == [None]
    assert V.adjusted([0.01, 0.04, 0.03, 0.5]) == pytest.approx([0.04, 0.16 / 3, 0.16 / 3, 0.5])


# -- bands -------------------------------------------------------------------------
def test_band_holds_the_share_of_past_errors_it_promises(rng):
    errors = rng.standard_t(4, 260)
    for level in V.LEVELS:
        assert np.mean(np.abs(errors) <= V.conformal_radius(errors, level)) >= level
    assert np.isnan(V.conformal_radius(errors[: V.MIN_ERRORS - 1], 0.8))


def test_bands_use_only_errors_that_were_already_known(rng):
    n, horizon = 420, 8
    weeks = pd.date_range("2012-01-06", periods=n, freq="W-FRI", tz="UTC")
    known_by, outcome_known = weeks + pd.Timedelta(days=5), weeks + pd.Timedelta(days=5 + 7 * horizon)
    errors = rng.normal(0, 1, n)
    errors[rng.random(n) < 0.05] = np.nan
    fast = V.walk_forward_radii(errors, known_by, outcome_known)
    for t in (30, 70, 200, 419):
        past = errors[np.asarray(outcome_known <= known_by[t])][-V.ERROR_WEEKS:]
        for level in V.LEVELS:
            assert fast[level][t] == pytest.approx(V.conformal_radius(past, level), nan_ok=True)
    later = errors.copy()
    later[200 - horizon + 1:] = 99.0
    assert V.walk_forward_radii(later, known_by, outcome_known)[0.8][200] == fast[0.8][200]


# -- walk-forward -------------------------------------------------------------------
@pytest.mark.data
def test_each_refit_trains_only_on_published_outcomes(repo):
    fb = F.FeatureBuilder(repo)
    d = fb.build(find_target("stocks", "DISTILLATE", "P1"), 12)
    for fold in V.folds(d, [2016, 2022]):
        used = V.training_rows(d, fold.fit_at)
        assert (d.outcome_known[used] <= fold.fit_at).all()
        assert d.weeks[used].max() + pd.Timedelta(weeks=12) < d.weeks[fold.rows].min() + pd.Timedelta(weeks=1)


def _entry(rng, horizon: int, blend_error: float, test_error: float, average: bool):
    """One series with known errors: 100 weeks to choose on, then 100 weeks to test. The best simple rule always misses by 1."""
    weeks = pd.date_range("2020-01-31", periods=200, freq="W-FRI")
    s = lambda a: pd.Series(np.asarray(a, dtype=float), index=weeks)
    y, choose = rng.normal(0, 3, 200), np.arange(200) < 100
    d = F.Design(find_target("stocks", "JET", "US"), horizon, pd.DataFrame(index=weeks), s(y), s(np.zeros(200) + 50), s(np.ones(200)), s(50 + y), s(np.zeros(200) + 50), s(np.zeros(200) + 50), s(np.zeros(200) + 50),
                 weeks.tz_localize("UTC"), (weeks + F.WEEK).tz_localize("UTC"))
    signs = np.where(np.arange(200) % 2, 1.0, -1.0)
    rule = y + signs
    moves = {name: (rule if name == "average_change" else y + 3 * signs)[:, None] for name in M.BASELINES}
    moves |= {"blend": (y + np.where(choose, blend_error, test_error) * signs)[:, None]}
    run = V.Run([d], moves)
    errors = T.average_errors(run, choose)[d.target.key]
    return errors, T._judge(run, 0, horizon, {"choose": choose, "test": ~choose}, errors, ["ridge", "ets", "forest"], average)[0]


@pytest.mark.parametrize("when_choosing,in_test,chosen,in_use", [
    ((0.80, 0.80), (0.80, 0.80), "blend", "blend"),                       # clearly better in both periods
    ((0.90, 1.02), (0.80, 1.10), "blend", "blend"),                       # better over both horizons together, so one method serves both
    ((0.99, 0.99), (0.10, 0.10), "average_change", "average_change"),     # not clearly better when choosing: the good test must not count
    ((0.80, 0.80), (0.95, 1.20), "blend", "average_change"),              # chosen, then beaten by the simple rule in the test
])
def test_one_method_for_each_series(rng, when_choosing, in_test, chosen, in_use):
    average = T.uses_average([_entry(rng, h, a, b, True)[0] for h, a, b in zip((1, 4), when_choosing, in_test)])
    entries = [_entry(rng, h, a, b, average)[1] for h, a, b in zip((1, 4), when_choosing, in_test)]
    T.switch_if_beaten(entries)
    for e, miss in zip(entries, in_test):
        assert (e["chosen"], e["rule"], e["model"]) == (chosen, "average_change", in_use) and e["switched"] == (chosen != in_use)
        assert e["test"]["mae"] == pytest.approx(miss if chosen == "blend" else 1.0) and e["test"]["rule_mae"] == pytest.approx(1.0)
        text = W.verdict(e)
        assert text.endswith(".") and "simple rule" in text and ("did better here" in text) == (e["model"] == "blend" and miss > 1)


def _tested(miss: float, rule: str = "average_change", **rules: float) -> dict:
    """The part of a model card that the texts use."""
    return {"unit": "kb/d", "chosen": "blend", "rule": rule, "switched": False, "test": {"mae": miss, "rule_mae": rules[rule]},
            "against": {name: {"mae": mae, "p_value": 0.001} for name, mae in rules.items()}}


def test_the_verdict_names_the_rule_that_was_hardest_to_beat():
    """The rule that looked best from 2015 to 2021 can do worse than another one afterwards. A forecast that loses to that one must not claim a gain."""
    lost = _tested(60.0, average_change=89.9, seasonal_naive=48.6, last_value=95.0)
    assert W.hardest_rule(lost).rule == "seasonal_naive" and not W.hardest_rule(lost).clear(0.001)
    assert W.verdict(lost).startswith("Since 2022 this forecast has missed by 60.0 kb/d on average. A simple rule did better here: same as last year (48.6 kb/d). BARREL keeps the forecast, because")
    won = _tested(60.0, average_change=89.9, seasonal_naive=80.0, last_value=95.0)
    text = "Since 2022 this forecast has missed by 60.0 kb/d on average. That is 25% less than the best simple rule in those years, same as last year (80.0 kb/d)."
    assert W.verdict(won, 0.04) == f"{text} The gain is unlikely to be luck." and W.verdict(won, 0.06) == f"{text} The gain is small enough to be luck."
    assert W.verdict(won) == text                                                          # one p-value alone, from a table of hundreds, proves nothing
    level = _tested(60.0, average_change=89.9, last_value=59.9)
    assert "about the same as the best simple rule in those years, last value (59.9 kb/d)" in W.verdict(level) and "luck" not in W.verdict(level)
    in_use = _tested(80.0, average_change=80.0, last_value=70.0) | {"chosen": "average_change", "against": {"last_value": {"mae": 70.0, "p_value": 0.2}}}
    assert W.hardest_rule(in_use).rule == "last_value" and W.hardest_rule(in_use).gain_pct < 0      # a rule in use is held against the others too


@pytest.mark.data
def test_a_figure_that_eia_left_out_gives_no_forecast(repo):
    """The last figure that exists is then an older one. It must not pass for the newest, and a blank must not become text."""
    if "stocks" not in Registry().names():
        pytest.skip("No trained models yet. Run: python -m barrel.forecasting.train")
    target, fb = find_target("stocks", "GASOLINE", "P4"), F.FeatureBuilder(repo)
    fb._cache["grid", target.key] = np.r_[fb.grid(target.key)[:-1], np.nan]
    with pytest.raises(LookupError, match="left this figure out of the report"):
        W.fan(repo, target, Registry(), fb)


def test_the_text_about_the_bands_gives_what_they_held_later():
    held = lambda a, b: {"cover80": a, "cover95": b}
    text = W.intervals({1: [held(0.80, 0.95), held(0.84, 0.97)], 4: [held(0.90, 0.99), held(None, None)], 12: []})
    assert text.endswith("In the test since 2022, the 80% range held this share of the outcomes: 82% at 1 week and 90% at 4 weeks. The 95% range held 97%.")
    assert W.intervals({1: []}) == W.intervals({}) == W.INTERVALS and "since 2022" not in W.INTERVALS   # no test result, no claim


# -- the model store ------------------------------------------------------------------
def test_registry_round_trip(tmp_path, monkeypatch):
    settings = SimpleNamespace(models_dir=tmp_path)
    store = Registry("weekly", settings)
    with pytest.raises(NotTrained):
        store.current("stocks")
    clock = iter(pd.date_range("2026-01-01", periods=20, freq="h", tz="UTC"))
    monkeypatch.setattr("barrel.forecasting.registry.utc_now", lambda: next(clock).to_pydatetime())
    params = {"h1/ridge/W.a": {"columns": ["x", "y"], "coef": np.array([1.0, 2.0]), "intercept": 0.5}, "h1/ridge/W.ab": {"intercept": 9.0}}
    versions = [store.save("stocks", {"models": [{"key": "W.a", "horizon": 1, "n": i}]}, params, {"metrics": pd.DataFrame({"v": [i]})}) for i in range(4)]
    live = Registry("weekly", settings).current("stocks")
    assert live.version == versions[-1] and live.entry("W.a", 1)["n"] == 3 and live.entry("W.a", 4) is None
    once = live.params("h1/ridge/W.a", keep=False)
    assert "_arrays" not in vars(live), "a large model that is asked once leaves nothing in the memory"
    back = live.params("h1/ridge/W.a")
    assert "_arrays" in vars(live) and once["columns"] == back["columns"] and once["intercept"] == back["intercept"] and once["coef"].tolist() == back["coef"].tolist()
    assert back["columns"] == ["x", "y"] and back["intercept"] == 0.5 and back["coef"].tolist() == [1.0, 2.0]
    assert live.params("h9/none") == {} and live.table("metrics")["v"].tolist() == [3]
    monkeypatch.setattr("barrel.forecasting.registry.LARGE", 0)                              # now every file counts as large
    large = type(live)(live.folder)
    assert large.params("h1/ridge/W.a")["intercept"] == 0.5 and "_arrays" not in vars(large)
    assert sorted(p.name for p in (tmp_path / "weekly" / "stocks").iterdir() if p.is_dir()) == versions[-2:]
    assert store.current("stocks").version == versions[-1]                                 # an open registry follows the switch
    assert json.loads((live.folder / "card.json").read_text(encoding="utf-8"))["version"] == versions[-1]


def test_a_failed_save_changes_nothing(tmp_path):
    store = Registry("weekly", SimpleNamespace(models_dir=tmp_path))
    first = store.save("stocks", {"models": []}, {}, {})
    with pytest.raises(AttributeError):
        store.save("stocks", {"models": []}, {}, {"metrics": "not a table"})
    assert store.current("stocks").version == first and not list((tmp_path / "weekly" / "stocks").glob(".staging*"))


def test_unknown_training_target_is_refused():
    assert T.parts_for("W.stocks_end.DISTILLATE.P1") == ["stocks"] and T.parts_for(None)[-1] == "forward"
    with pytest.raises(ValueError, match="Unknown target"):
        T.parts_for("W.made.up")


@pytest.mark.data
def test_quick_training_from_start_to_finish(repo, tmp_path):
    """Train on the real dataset, save, load and forecast. A temporary folder keeps the live models safe."""
    settings = SimpleNamespace(models_dir=tmp_path)
    versions = T.run(repo, "product_supplied", quick=True, settings=settings)
    registry = Registry("weekly", settings)
    card = registry.current("product_supplied").card
    assert versions == [card["version"]] and card["quick"] and card["data_fingerprint"] == W.fingerprint(repo, "product_supplied")
    assert len(card["models"]) == 3 * 4 and not {"boosting", "forest"} & {m for e in card["models"] for m in e["members"]}
    live = W.fan(repo, find_target("product_supplied", "JET", "US"), registry)
    past = W.fan(repo.view("2023-08-01"), live.target, registry)
    assert live.live and not past.live and [p.horizon for p in past.points] == [1, 4, 8, 12]
    # The years for choosing end with outcomes in 2021. A replay of late 2021 still needs the forecasts whose outcome came in 2022.
    table = registry.current("product_supplied").table("backtest")
    assert all(table[e["chosen"]][(table["key"] == e["key"]) & (table["horizon"] == e["horizon"])].notna().all() for e in card["models"])
    assert [np.isfinite(p.value) for p in W.fan(repo.view("2021-12-20"), live.target, registry).points] == [True] * 4
    for p in live.points:                                                                  # the forecast stored in training and the one made on request agree
        assert p.value == pytest.approx(live.entry(p.horizon)["latest"], rel=1e-9) and p.low[0.95] < p.low[0.8] < p.value < p.high[0.8] < p.high[0.95]
