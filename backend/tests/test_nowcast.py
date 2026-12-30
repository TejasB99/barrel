"""The nowcast of the next weekly report. Tests that record anything use a temporary folder."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from barrel.core.calendar import wpsr_release
from barrel.core.provenance import made_with
from barrel.forecasting import models as M
from barrel.forecasting import nowcast as N
from barrel.forecasting import nowcast_train as T
from barrel.forecasting import validation as V
from barrel.forecasting.features import FEATURES, WEATHER_NORMAL, WEEK, FeatureBuilder
from barrel.forecasting.ledger import PROSPECTIVE, Ledger
from barrel.forecasting.registry import NotTrained, Registry
from barrel.forecasting.targets import TARGETS, groups

CLOSE = {"abs": 1e-9}


@pytest.fixture(scope="module")
def registry() -> Registry:
    registry = Registry(N.KIND)
    try:
        N.trained(registry)
    except NotTrained:
        pytest.skip("The nowcast has not been trained on this computer.")
    return registry


@pytest.fixture(scope="module")
def eve(repo) -> datetime:
    """Half an hour before the next report, whatever the clock says."""
    return wpsr_release((repo.latest_period("W") + WEEK).date()).at.astimezone(timezone.utc) - timedelta(minutes=30)


@pytest.fixture(scope="module")
def live(repo, registry, eve) -> N.Nowcast:
    return N.nowcast(repo, registry, now=eve)


# -- regions that add up ----------------------------------------------------------
def test_the_gap_goes_to_the_least_certain_estimates():
    moves, scale = np.array([[10.0, 1.0, 2.0, 3.0]]), np.ones((1, 4))
    share, columns = np.ones((1, 3)), [[0, 1, 2, 3]]
    fixed = N.add_up(moves, scale, np.array([[1.0, 1.0, 1.0, 5.0]]), share, columns)[0]
    assert fixed[0] == pytest.approx(fixed[1:].sum()) and fixed == pytest.approx([9.5, 1.5, 2.5, 5.5])
    assert N.add_up(np.array([[6.0, 1.0, 2.0, 3.0]]), scale, np.ones((1, 4)), share, columns)[0] == pytest.approx([6.0, 1.0, 2.0, 3.0])      # nothing to fix


def test_a_missing_region_leaves_the_others_alone():
    moves = np.array([[10.0, 1.0, np.nan, 3.0]])
    assert N.add_up(moves, np.ones((1, 4)), np.ones((1, 4)), np.ones((1, 3)), [[0, 1, 2, 3]]) == pytest.approx(moves, nan_ok=True)


def test_utilization_is_an_average_weighted_by_capacity():
    share, scale = np.array([[0.75, 0.25]]), np.array([[1.0, 2.0, 4.0]])
    fixed = (N.add_up(np.array([[3.0, 1.0, 1.0]]), scale, np.ones((1, 3)), share, [[0, 1, 2]]) * scale)[0]
    assert fixed[0] == pytest.approx(0.75 * fixed[1] + 0.25 * fixed[2])


# -- chances, weights and what was known ----------------------------------------------
def test_the_chance_of_a_rise_is_never_certain():
    misses = np.random.default_rng(1).normal(size=260)
    assert 0.45 < N.chance_of_rise(0.0, misses) < 0.55 and N.chance_of_rise(50.0, misses) == pytest.approx(261 / 262) and N.chance_of_rise(-50.0, misses) == pytest.approx(1 / 262)
    assert N.chance_of_rise(1.0, misses[:V.MIN_ERRORS - 1]) is None and N.chance_of_rise(float("nan"), misses) is None


def test_weights_are_recovered_and_add_up_to_one():
    rng = np.random.default_rng(2)
    models = rng.normal(size=(3, 400, 5))
    y = 0.7 * models[0] + 0.3 * models[1] + 0.05 * rng.normal(size=(400, 5))
    weights = T.fit_weights(models, y)
    assert weights == pytest.approx([0.7, 0.3, 0.0], abs=0.02) and weights.sum() == pytest.approx(1.0) and weights[2] == 0.0       # a tiny weight is dropped
    assert T.fit_weights(np.stack([models[0], -models[0]]), models[0]) == pytest.approx([1.0, 0.0])                                 # never negative


@pytest.mark.data
def test_a_band_uses_only_misses_that_were_known(repo):
    fb = FeatureBuilder(repo)
    d = fb.build(TARGETS[N.HEADLINES[1]], 1, fb.eve())
    order = np.arange(len(d.weeks), dtype=float)                                # each "miss" is its own row number, so a window shows which rows it holds
    windows = T.known_misses(order, d.known_by, d.outcome_known)
    for t in range(len(order) - 60, len(order)):
        used = windows[t][~np.isnan(windows[t])].astype(int)
        assert used.max() < t and (d.outcome_known[used] <= d.known_by[t]).all()
    late = int(d.weeks.get_loc(pd.Timestamp("2022-06-10")))                     # the report after this one came out a week late, together with the next
    used = windows[late][~np.isnan(windows[late])].astype(int)
    assert (d.outcome_known[used] <= d.known_by[late]).all()


# -- the live estimate ------------------------------------------------------------------
@pytest.mark.data
def test_every_figure_has_an_estimate_that_adds_up(live, repo):
    assert set(live.estimates) == {t.key for m in N.MEASURES for t in groups()[m]} and live.live and live.week == repo.latest_period("W") + WEEK
    for key, e in live.estimates.items():
        assert e.previous == pytest.approx(repo.latest(key)[1]) and e.low[0.95] <= e.low[0.80] < e.value < e.high[0.80] <= e.high[0.95] and 0 < e.chance_up < 1
        assert sum(d.effect for d in e.drivers) == pytest.approx(e.change, **CLOSE)
        assert len(e.drivers) <= N.TOP_DRIVERS + 2 and set(e.rules) == set(N.RULES) and e.rules["no_change"] == pytest.approx(e.previous)
    for product in ("GASOLINE", "DISTILLATE", "JET", "CRUDE"):
        us, *padds = (next(e for e in live.estimates.values() if (e.target.measure, e.target.product, e.target.region) == ("stocks", product, r)) for r in ("US", "P1", "P2", "P3", "P4", "P5"))
        assert us.change == pytest.approx(sum(p.change for p in padds), abs=1e-6)


@pytest.mark.data
def test_the_short_features_give_the_same_estimate(live, repo, registry, eve):
    full = N.nowcast(repo, registry, FeatureBuilder(repo, N.features(repo, N.trained(registry, live.week)).weather_normal), now=eve)
    for key, e in live.estimates.items():
        assert e.value == full.estimates[key].value and [d.effect for d in e.drivers] == [d.effect for d in full.estimates[key].drivers]


@pytest.mark.data
@pytest.mark.parametrize("measure, product, region", [("stocks", "DISTILLATE", "US"), ("stocks", "GASOLINE", "P1"), ("utilization", "CRUDE", "P3")])
def test_inputs_match_those_built_from_public_data_alone(repo, measure, product, region):
    """Hide everything that came out after 9:30 a.m. on report day, and the inputs stay the same."""
    target = next(t for t in groups()[measure] if (t.product, t.region) == (product, region))
    full = FeatureBuilder(repo)
    design = full.build(target, 1, full.eve())
    for week in ("2024-01-12", "2026-06-19"):
        at = full.eve()[full.weeks.get_loc(pd.Timestamp(week))]
        view = N.RecentFeatures(repo.view(at.to_pydatetime()))
        alone = view.build(target, 1, view.eve())
        assert view.weeks[-1] == pd.Timestamp(week)
        np.testing.assert_allclose(alone.X.iloc[-1].to_numpy(float), design.X.loc[week].to_numpy(float), rtol=1e-5, atol=1e-5, err_msg=", ".join(FEATURES))


@pytest.mark.data
def test_the_estimate_uses_only_prices_and_weather_that_were_out(repo, registry, live):
    known, fb = live.inputs, N.features(repo, N.trained(registry))
    assert known.report == repo.latest_period("W") and known.weather_to <= live.week + pd.Timedelta(days=4)
    early = N.inputs_known(fb, fb.releases[-1])
    assert early.prices_to < known.prices_to and early.weather_to < known.weather_to
    times = N.moments(fb)
    before, after = times[times <= fb.releases[-1] + pd.Timedelta(days=2)][-1], fb.releases[-1] + pd.Timedelta(days=2)
    assert N.inputs_known(fb, before) == N.inputs_known(fb, after)                  # nothing changes between two such moments


# -- past dates ----------------------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("hours, eve, column", [(-1, True, ""), (-30, False, "early_")])
def test_a_past_date_shows_the_stored_estimate(repo, registry, hours, eve, column):
    week = pd.Timestamp("2024-03-15")
    n = N.nowcast(repo.view((wpsr_release(week.date()).at + timedelta(hours=hours)).isoformat()), registry)
    stored = registry.current("stocks").table("backtest", filters=[("week", "==", week - WEEK)]).set_index("key")
    assert n.week == week and not n.live and n.eve is eve
    for key, row in stored.iterrows():
        e = n.estimates[key]
        assert (e.value, e.low[0.80], e.chance_up, e.previous) == (row[f"{column}estimate"], row[f"{column}low80"], row[f"{column}chance"], row["last"]) and not e.drivers


@pytest.mark.data
def test_a_date_before_the_first_test_has_no_estimate(repo, registry):
    with pytest.raises(LookupError, match="first test estimate"):
        N.nowcast(repo.view("2014-03-01"), registry)


@pytest.mark.data
def test_the_last_report_is_compared_with_the_estimate_an_hour_before(repo, registry):
    n = N.before_last_report(repo, registry)
    assert n.week == repo.latest_period("W") and n.known_by == pd.Timestamp(wpsr_release(n.week.date()).at) - N.LEAD
    assert N.before_last_report(repo.view("2022-06-30"), registry) is None          # EIA published two weeks at once


# -- the test ---------------------------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("measure", N.MEASURES)
def test_the_method_was_chosen_on_2015_to_2021_alone(registry, measure):
    """Work the choice out again from the stored table, with every week after 2021 removed."""
    bundle = registry.current(measure)
    t = bundle.table("backtest").astype({"key": str})
    t = t[(t["target_week"] <= "2021-12-31") & t["actual"].notna()]
    assert sum(bundle.card["weights"].values()) == pytest.approx(1.0) and min(bundle.card["weights"].values()) >= T.SMALLEST_WEIGHT
    for entry in bundle.card["models"]:
        x = t[t["key"] == entry["key"]]
        miss = {r: (x[r] - x["actual"]).abs().mean() for r in N.RULES}
        average = (sum(w * x[m] for m, w in bundle.card["weights"].items()) - x["actual"]).abs().mean()
        assert entry["rule"] == min(miss, key=miss.get) and entry["chosen"] == (N.AVERAGE if average <= 0.98 * min(miss.values()) else entry["rule"])


@pytest.mark.data
@pytest.mark.parametrize("measure", N.MEASURES)
def test_the_card_states_the_misses_of_the_stored_test(registry, measure):
    bundle = registry.current(measure)
    t = bundle.table("backtest").astype({"key": str})
    t = t[(t["target_week"] >= "2022-01-01") & t["actual"].notna()]
    for entry in bundle.card["models"]:
        x, test = t[t["key"] == entry["key"]], entry["test"]
        assert test["n"] == len(x) > 200 and test["mae"] == pytest.approx((x["estimate"] - x["actual"]).abs().mean())
        assert test["cover80"] == pytest.approx(((x["actual"] >= x["low80"]) & (x["actual"] <= x["high80"])).mean(), abs=0.005)
        for rule, a in entry["against"].items():
            assert a["mae"] == pytest.approx((x[rule] - x["actual"]).abs().mean())
        beaten = entry["chosen"] == N.AVERAGE and test["mae"] > test["rule_mae"]
        assert entry["switched"] is beaten and entry["model"] == (entry["rule"] if beaten else entry["chosen"])


@pytest.mark.data
def test_the_text_on_the_bands_states_the_test(live):
    held = {m: np.mean([e["test"]["cover80"] for e in card["models"]]) for m, card in live.cards.items()}
    assert N.intervals(live.cards).endswith(f"held {100 * held['stocks']:.0f}% of the published figures for stocks and {100 * held['utilization']:.0f}% of those for refinery utilization.") and all(0.75 < x < 0.85 for x in held.values())


@pytest.mark.data
def test_past_regions_add_up_too(registry):
    t = registry.current("stocks").table("backtest", columns=["key", "week", "estimate", "early_estimate"]).astype({"key": str})
    t["product"], t["region"] = t["key"].str.split(".").str[2], t["key"].str.split(".").str[3]
    for column in ("estimate", "early_estimate"):
        wide = t.pivot_table(index=["product", "week"], columns="region", values=column)
        assert (wide["US"] - wide.drop(columns="US").sum(axis=1)).abs().max() < 0.01        # EIA's own figures differ by up to 0.004 from rounding


@pytest.mark.data
def test_estimates_after_training_come_from_the_models_in_use(repo, registry, monkeypatch):
    bundle = registry.current("utilization")
    assert N.since_training(bundle, FeatureBuilder(repo)).empty or repo.latest_period("W") > pd.Timestamp(bundle.card["trained_through"])
    trained = repo.latest_period("W") - 6 * WEEK
    monkeypatch.setitem(bundle.card, "trained_through", f"{trained:%Y-%m-%d}")
    later = N.since_training(bundle, N.RecentFeatures(repo))
    assert len(later) == 6 * 6 and later["week"].min() == trained + WEEK and (later["low80"] < later["estimate"]).all()
    stored = bundle.table("backtest").astype({"key": str})
    both = later.merge(stored, on=["key", "week"], suffixes=("", "_stored"))
    assert len(both) and ((both["in_use"] - both["in_use_stored"]).abs() / both["scale"]).max() < 0.5             # other fits of the same models


@pytest.mark.data
def test_models_trained_on_other_inputs_are_not_used(registry, monkeypatch):
    card = registry.current("stocks").card
    monkeypatch.setitem(card, "features", card["features"][:-1])
    with pytest.raises(NotTrained, match=r"inputs of the nowcast have changed.*train\.ps1 -Only nowcast"):
        N.trained(registry)


# -- words --------------------------------------------------------------------------------------
def made_up(previous: float, value: float, half: float, key: str = N.HEADLINES[1], chance: float = 0.8) -> N.Estimate:
    return N.Estimate(TARGETS[key], previous, value, N.AVERAGE, {0.80: value - half, 0.95: value - 2 * half}, {0.80: value + half, 0.95: value + 2 * half}, chance, {}, {})


@pytest.mark.parametrize("change, key, word", [(3.0, 1, "build"), (-3.0, 1, "draw"), (0.1, 1, "little change"), (0.8, 4, "rise"), (-0.8, 4, "fall")])
def test_movements_have_the_words_of_the_trade(change, key, word):
    assert N.movement(made_up(100.0, 100.0 + change, 2.0, N.HEADLINES[key])) == word


def test_the_verdict_names_the_rule_that_was_hardest_to_beat():
    against = {"no_change": {"mae": 4.11, "p_value": 0.02}, "average_change": {"mae": 4.40, "p_value": 0.001}, "last_year_change": {"mae": 5.55, "p_value": 0.0}}
    entry = {"unit": "MMbbl", "chosen": N.AVERAGE, "switched": False, "rule": "average_change", "test": {"mae": 3.92, "rule_mae": 4.40}, "against": against}
    assert N.verdict(entry, 0.03) == "Since 2022 this estimate has missed by 3.92 MMbbl on average. That is 5% less than the best simple rule in those years, no change (4.11 MMbbl). The gain is unlikely to be luck."
    assert N.verdict(entry, 0.06).endswith("The gain is small enough to be luck.") and "luck" not in N.verdict(entry)
    assert "One simple rule did better in those years: no change (4.11 MMbbl)" in N.verdict(entry | {"test": {"mae": 4.20, "rule_mae": 4.40}})
    switched = N.verdict(entry | {"switched": True, "test": {"mae": 4.50, "rule_mae": 4.40}})
    assert "now uses the rule: five-year average change" in switched and "missed by 4.40 MMbbl on average and the models by 4.50 MMbbl" in switched
    assert "slightly better" in N.verdict(entry | {"switched": True, "test": {"mae": 4.401, "rule_mae": 4.40}})


def test_confidence_is_checked_against_past_calls():
    card = {"calibration": [{"from": 0.5, "to": 0.8, "n": 100, "right": 0.6}, {"from": 0.8, "to": 0.9, "n": 250, "right": 0.84}, {"from": 0.9, "to": 1.0, "n": 5, "right": 1.0}]}
    sure = N.confidence(made_up(100.0, 97.0, 2.0, chance=0.15), card)
    assert (sure.level, sure.right, sure.calls) == ("high", 0.84, 250) and "chance of a draw at 85%" in sure.text and "84% of the time" in sure.text
    few = N.confidence(made_up(100.0, 103.0, 2.0, chance=0.95), card)
    assert few.right is None and "of the time" not in few.text                      # five calls prove nothing
    assert N.confidence(made_up(100.0, 100.1, 2.0, chance=0.55), card).level == "low"


def test_the_words_about_direction_do_not_contradict_each_other():
    """Near 50%, the chance can point one way and the estimate the other. The count of models follows the chance, because the sentence before it does."""
    said = lambda value, chance, **models: N.confidence(replace(made_up(100.0, value, 2.0, chance=chance), models=models), {"calibration": []})
    a = said(99.8, 0.51, ridge=99.7, boosting=99.9)
    assert "chance of a build at 51%" in a.text and a.text.endswith("Both models behind it point the other way.") and a.agree == 0
    assert said(100.3, 0.6, ridge=100.5, boosting=99.9).text.endswith("1 of the 2 models behind it points the same way.")
    assert said(99.0, 0.2, ridge=98.0, boosting=99.5, forest=100.5).text.endswith("2 of the 3 models behind it point the same way.")
    assert said(99.0, 0.2, ridge=98.0, boosting=99.5, forest=99.9).text.endswith("All 3 models behind it point the same way.")


@pytest.mark.data
def test_the_summary_says_what_is_expected(live):
    text = N.summary(live)
    assert "BARREL expects" in text and "gasoline" in text and "refinery utilization" in text and N.based_on(live).startswith("Based on the report for the week ending")
    assert any("not public" in x and "surveys" in x for x in N.LIMITATIONS)          # there is no comparison with analysts, and the reader is told


# -- new models and an estimate that is already written down ---------------------------------------
def test_new_models_start_with_the_report_after_the_one_in_the_ledger(tmp_path, monkeypatch):
    """An estimate in the ledger stands. The models that made it serve until its report is out, also if somebody trains twice."""
    clock = iter(pd.date_range("2026-12-30", periods=20, freq="h", tz="UTC"))
    monkeypatch.setattr("barrel.forecasting.registry.utc_now", lambda: next(clock).to_pydatetime())
    registry, week = Registry(N.KIND, SimpleNamespace(models_dir=tmp_path)), pd.Timestamp
    newest, card = week("2026-12-18"), {"trained_through": "2026-12-18", "models": []}
    assert T.serves_until_then(registry, "stocks", week("2027-01-01"), newest) is None          # the first training ever
    first = registry.save("stocks", card | {"first_report": "2026-12-25", "before": None}, {}, {})
    assert registry.serving("stocks", week("2026-12-25")).version == first and T.serves_until_then(registry, "stocks", week("2026-12-25"), newest) is None
    for _ in range(3):
        before = T.serves_until_then(registry, "stocks", week("2027-01-01"), newest)
        assert before == first
        later = registry.save("stocks", card | {"first_report": "2027-01-01", "before": before}, {}, {})
        assert registry.current("stocks").version == later
        assert [registry.serving("stocks", week(w)).version for w in ("2024-03-15", "2026-12-25", "2027-01-01", "2027-06-04")] == [later, first, later, later]
    assert (tmp_path / N.KIND / "stocks" / first).is_dir() and len([p for p in (tmp_path / N.KIND / "stocks").iterdir() if p.is_dir()]) == 3
    registry.save("stocks", card | {"trained_through": "2026-12-25", "first_report": "2027-01-01", "before": None}, {}, {})
    assert not (tmp_path / N.KIND / "stocks" / first).exists(), "nobody needs it any more"


@pytest.mark.data
def test_the_first_report_of_new_models_has_no_estimate_in_the_ledger_yet(repo, registry, eve, tmp_path):
    ledger, week = Ledger(tmp_path / "ledger", lambda: eve), repo.latest_period("W") + WEEK
    assert T.first_report(repo, ledger) == week
    N.record(repo, ledger, registry)
    assert T.first_report(repo, ledger) == week + WEEK


@pytest.mark.data
def test_a_training_says_how_it_was_made_and_from_which_report_it_serves(repo, tmp_path, monkeypatch):
    """The whole training of one measure, twice, with small trees and two years to choose on."""
    monkeypatch.setattr(M, "TREE_SETTINGS", {name: {**settings, "rounds": 3} for name, settings in M.TREE_SETTINGS.items()})
    monkeypatch.setattr(V, "CHOOSE_YEARS", (2020, 2021))
    registry, next_week = Registry(N.KIND, SimpleNamespace(models_dir=tmp_path)), repo.latest_period("W") + WEEK
    first = T.train_measure(repo, "utilization", registry)
    card = registry.current("utilization").card
    assert (card["first_report"], card["before"], card["weather_normal"]) == (f"{next_week:%Y-%m-%d}", None, WEATHER_NORMAL)
    assert card["code_fingerprint"] == made_with(N.KIND)["code_fingerprint"] and set(card["packages"]) == {"numpy", "pandas", "lightgbm", "scipy"}
    second = T.train_measure(repo, "utilization", registry, next_week + WEEK)
    card = registry.current("utilization").card
    assert (card["version"], card["first_report"], card["before"]) == (second, f"{next_week + WEEK:%Y-%m-%d}", first)
    assert [registry.serving("utilization", w).version for w in (next_week, next_week + WEEK)] == [first, second]


@pytest.mark.data
def test_models_that_wait_leave_the_next_estimate_to_the_ones_before(repo, registry, live, eve):
    """The estimate on screen and the one in the ledger come from the same models, with the inputs that those learned with."""
    bundles, now = N.trained(registry, live.week), N.trained(registry)
    assert live.versions == {m: b.version for m, b in bundles.items()}
    for m, b in now.items():
        waits = b.card.get("before") is not None and live.week < pd.Timestamp(b.card["first_report"])
        assert (bundles[m].version == b.card.get("before")) if waits else bundles[m].version == b.version
    assert N.features(repo, bundles).weather_normal == next(iter(bundles.values())).card.get("weather_normal")
    recorded = {r.line["target"]: r.line for r in Ledger().records() if r.counts and r.line["kind"] == PROSPECTIVE and r.line["week"] == f"{live.week:%Y-%m-%d}"}
    assert all(line["model"].endswith(live.versions[TARGETS[key].measure]) for key, line in recorded.items())


# -- recording -------------------------------------------------------------------------------------
@pytest.mark.data
def test_recording_writes_one_line_for_each_estimate(repo, registry, eve, tmp_path):
    ledger = Ledger(tmp_path / "ledger", lambda: eve)
    n, added = N.record(repo, ledger, registry)
    assert added == len(n.estimates) == 30 and N.record(repo, ledger, registry)[1] == 0 and ledger.verify().ok
    for r in ledger.records():
        line, e = r.line, n.estimates[r.line["target"]]
        assert line["kind"] == PROSPECTIVE and line["created_at"] < line["release_at"] and line["week"] == f"{n.week:%Y-%m-%d}" and line["dataset"] == repo.version
        assert line["estimate"] == pytest.approx(e.value, abs=1e-4) and line["low80"] < line["estimate"] < line["high80"]
        assert line["model"].endswith(n.versions[e.target.measure]) and line["inputs"]["report"] == f"{repo.latest_period('W'):%Y-%m-%d}" and line["inputs"]["prices_to"]


@pytest.mark.data
def test_nothing_is_recorded_once_the_report_is_out(repo, registry, eve, tmp_path):
    ledger = Ledger(tmp_path / "ledger", lambda: eve + timedelta(minutes=30))
    with pytest.raises(N.TooLate, match="Nothing was recorded"):
        N.record(repo, ledger, registry)
    assert not ledger.folder.exists()
    with pytest.raises(ValueError, match="past date"):
        N.record(repo.view("2024-03-01"), ledger, registry)


@pytest.mark.data
def test_the_command_records_only_when_asked(repo, registry, eve, tmp_path, monkeypatch, capsys):
    folder = tmp_path / "ledger"
    monkeypatch.setattr(N, "utc_now", lambda: eve)
    monkeypatch.setattr(N, "Ledger", lambda path: Ledger(path, lambda: eve))
    assert N.main(["--ledger", str(folder)]) == 0 and not folder.exists() and "80% range" in capsys.readouterr().out
    assert N.main(["--record", "--ledger", str(folder)]) == 0 and "Added 30 estimates" in capsys.readouterr().out
    assert N.main(["--record", "--ledger", str(folder)]) == 0 and "nothing was added" in capsys.readouterr().out
    monkeypatch.setattr(N, "Ledger", lambda path: Ledger(path, lambda: eve + timedelta(hours=1)))
    assert N.main(["--record", "--ledger", str(folder)]) == 0 and "Refresh the data" in capsys.readouterr().out
    assert Ledger(folder).verify().forecasts == 30
