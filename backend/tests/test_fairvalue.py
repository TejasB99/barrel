"""Fair value: no look-ahead, ranges built from published errors, and words that follow the numbers."""

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import fairvalue as V
from barrel.analytics import train_fairvalue as T
from barrel.config import get_settings

RNG = np.random.default_rng(4)
INPUTS = ["a", "b"]


@pytest.fixture(autouse=True)
def same_numbers_every_time():
    """Start every test from the same random numbers, so that the order of tests cannot matter."""
    global RNG
    RNG = np.random.default_rng(4)


def weeks(n, start="2010-01-01"):
    return pd.date_range(start, periods=n, freq="7D")


def frame(n=300):
    f = pd.DataFrame(RNG.normal(size=(n, 2)), index=weeks(n), columns=INPUTS)
    f["spread"] = 5 + 2 * f["a"] - f["b"] + RNG.normal(0, 0.5, n)
    return f


# ---------------------------------------------------------------------------
# Walk-forward
# ---------------------------------------------------------------------------
def test_an_estimate_cannot_see_the_gap_or_the_future():
    f, at = frame(), 200
    run = lambda x: V.walk_forward(x, INPUTS, lambda: V.Linear(0.1), first=100, gap=4, every=1)["estimate"]
    base = run(f)
    later = f.copy()
    later.iloc[at - 4:, 2] += 1000                                           # the four empty weeks, week 200 itself and everything after
    later.iloc[at + 1:, :2] += 1000
    assert run(later).iloc[at] == base.iloc[at]
    earlier = f.copy()
    earlier.iloc[at - 5, 2] += 1000                                          # the last week it may learn from
    assert run(earlier).iloc[at] != base.iloc[at]
    assert base.iloc[:104].isna().all() and base.iloc[104:].notna().all()


def test_tuning_stops_before_the_test_years():
    f = frame(700)
    out = V.walk_forward(f, INPUTS, lambda: V.Linear(), first=100, until=f.index[300])
    assert out.index[-1] == f.index[300]


def test_a_week_with_a_missing_input_has_no_estimate():
    f = frame()
    f.iloc[250, 0] = np.nan
    out = V.walk_forward(f, INPUTS, lambda: V.Linear(), first=100)["estimate"]
    assert np.isnan(out.iloc[250]) and out.drop(f.index[250]).iloc[104:].notna().all()


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("make", [lambda: V.Linear(), lambda: V.Linear(0.5), lambda: V.Additive(10.0, straight=(1,)), lambda: V.Boosted(30, 4, (1, 0))])
def test_contributions_explain_the_estimate(make):
    f = frame()
    result = V.walk_forward(f, INPUTS, make, first=150).dropna()
    assert (result["base"] + result[INPUTS].sum(axis=1)).to_numpy() == pytest.approx(result["estimate"].to_numpy())
    actual = f["spread"].reindex(result.index)
    assert (result["estimate"] - actual).abs().mean() < 0.6 * (actual - 5).abs().mean()          # and it has learned something


def test_boosting_respects_the_direction_economics_gives():
    x = RNG.normal(size=(400, 2))
    m = V.Boosted(60, 4, (1, 0)).fit(x, -x[:, 0] + RNG.normal(0, 0.1, 400))                     # the data say the opposite of the sign
    grid = np.column_stack([np.linspace(-2, 2, 50), np.zeros(50)])
    assert (np.diff(m.model.predict(grid)) >= -1e-12).all()


def test_additive_curves_bend_and_stay_flat_outside_what_they_have_seen():
    x = RNG.uniform(-2, 2, size=(500, 1))
    y = x[:, 0] ** 2
    curve, line = V.Additive(1.0).fit(x, y), V.Linear().fit(x - x.mean(), y)
    assert np.abs(curve.base + curve.parts(x).sum(axis=1) - y).mean() < 0.1 * np.abs(line.base + line.parts(x - x.mean()).sum(axis=1) - y).mean()
    assert curve.parts(np.array([[50.0]]))[0, 0] == pytest.approx(curve.parts(np.array([[x.max()]]))[0, 0])


# ---------------------------------------------------------------------------
# Ranges and scores
# ---------------------------------------------------------------------------
def test_a_range_uses_published_errors_only():
    n = 200
    actual, zero, swing = pd.Series(RNG.normal(size=n), weeks(n)), pd.Series(0.0, weeks(n)), pd.Series(1.0, weeks(n))
    known = np.maximum(np.arange(n) - 1, 0)                                  # at week t, errors before week t - 1 are public
    low, high = V.band(actual, zero, 80, 52, swing, 0.5, known)
    later = actual.copy()
    later.iloc[149:] = 1000                                                  # not public at week 150
    low2, high2 = V.band(later, zero, 80, 52, swing, 0.5, known)
    assert (low2.iloc[150], high2.iloc[150]) == (low.iloc[150], high.iloc[150]) and high2.iloc[165] > 100
    assert low.iloc[:V.BAND_LEAST].isna().all()


@pytest.mark.parametrize("level", V.LEVELS)
def test_a_range_holds_as_often_as_it_says_when_nothing_changes(level):
    n = 4000
    actual, zero, swing = pd.Series(RNG.normal(size=n), weeks(n, "1950-01-06")), pd.Series(0.0, weeks(n, "1950-01-06")), pd.Series(1.0, weeks(n, "1950-01-06"))
    low, high = V.band(actual, zero, level, 52, swing, 0.0, np.arange(n))
    inside = 100 * actual.between(low, high)[low.notna()].mean()
    assert inside == pytest.approx(level, abs=2)


def test_a_range_that_learns_from_its_misses_holds_when_errors_grow():
    """Errors that grow by 1% a week leave an ordinary range behind. The range that learns keeps its promise."""
    n = 1200
    actual, zero, swing = pd.Series(RNG.normal(size=n) * 1.01 ** np.arange(n), weeks(n, "1995-01-06")), pd.Series(0.0, weeks(n, "1995-01-06")), pd.Series(1.0, weeks(n, "1995-01-06"))
    held = {}
    for step in (0.0, 0.05):
        low, high = V.band(actual, zero, 80, 156, swing, 0.0, np.arange(n), step)
        held[step] = 100 * actual.between(low, high)[low.notna()].mean()
    assert held[0.0] < 70 and held[0.05] == pytest.approx(80, abs=2)


def test_a_range_learns_only_from_published_results():
    n = 200
    actual, zero, swing = pd.Series(RNG.normal(size=n), weeks(n)), pd.Series(0.0, weeks(n)), pd.Series(1.0, weeks(n))
    known = np.maximum(np.arange(n) - 1, 0)
    later = actual.copy()
    later.iloc[149:] = 1000
    first, second = (V.band(a, zero, 80, 52, swing, 0.0, known, 0.1) for a in (actual, later))
    assert (first[0].iloc[150], first[1].iloc[150]) == (second[0].iloc[150], second[1].iloc[150]) and second[1].iloc[165] > 100


def tuning_weeks(n=420):
    """Weeks up to 2019 with a hole in the estimates. Behind the hole, a short memory has too few errors for a range and a long one has enough."""
    i = weeks(n, "2011-01-07")
    w = pd.DataFrame({"released_at": i + pd.Timedelta(days=5), "outcome_known_at": i + pd.Timedelta(days=14), "spread": RNG.normal(0, 1, n) * np.where(np.arange(n) > 250, 3.0, 1.0), "m": 0.0, "swing": 1.0}, index=i)
    w.loc[i[200:245], "m"] = np.nan
    return w


def test_every_kind_of_range_is_rated_on_the_same_weeks():
    """The kinds with a longer memory used to be rated on more weeks, so on calmer or wilder ones."""
    w = tuning_weeks()
    known, own = V.published_outcomes(w), {}
    for kind in V.RANGES:
        own[tuple(kind.values())] = V.ranges(w, "m", kind, known).notna().all(axis=1)
    assert len({int(o.sum()) for o in own.values()}) > 1, "without a common set the kinds would differ in weeks"
    shared = np.logical_and.reduce(list(own.values()))
    chosen, tried = T.choose_range(w, "m")
    assert {r["rated_weeks"] for r in tried} == {int(shared.sum())} and len(tried) == len(V.RANGES)
    for r in (tried[0], tried[-1]):
        kind = {k: r[k] for k in V.RANGES[0]}
        f = V.ranges(w, "m", kind, known)[shared]
        assert r["score80"] == pytest.approx(V.range_score(w["spread"][shared], f["low80"], f["high80"], 80))
    assert chosen in V.RANGES and sum(r["score80"] + r["score95"] < next(x["score80"] + x["score95"] for x in tried if all(x[k] == chosen[k] for k in chosen)) for r in tried) == 0


def test_the_wider_range_always_holds_the_narrower_one():
    w = tuning_weeks()
    for kind in ({"power": 0.0, "weeks": 52, "step": 0.1}, {"power": 0.0, "weeks": 156, "step": 0.05}):
        f = V.ranges(w, "m", kind, V.published_outcomes(w)).dropna()
        assert len(f) > 100 and (f["low95"] <= f["low80"]).all() and (f["high80"] <= f["high95"]).all()


def test_a_range_widens_with_the_market():
    n = 200
    actual, zero = pd.Series(RNG.normal(size=n), weeks(n)), pd.Series(0.0, weeks(n))
    swing = pd.Series(1.0, weeks(n))
    swing.iloc[-1] = 4.0
    width = lambda power: (lambda lo, hi: (hi - lo).iloc[-1] / (hi - lo).iloc[-2])(*V.band(actual, zero, 80, 52, swing, power, np.full(n, 150)))
    assert width(0.0) == pytest.approx(1) and width(0.5) == pytest.approx(2) and width(1.0) == pytest.approx(4)


def test_the_range_score_punishes_misses_and_width():
    actual = pd.Series([0.0, 0.0])
    narrow = V.range_score(actual, pd.Series([-1.0, 1.0]), pd.Series([1.0, 2.0]), 80)       # the second range misses by 1
    assert narrow == pytest.approx((2 + 1 + 1 * 2 / 0.2) / 2)
    assert V.range_score(actual, pd.Series([-1.0, -1.0]), pd.Series([1.0, 1.0]), 80) < V.range_score(actual, pd.Series([-9.0, -9.0]), pd.Series([9.0, 9.0]), 80)


def test_the_significance_test_matches_statsmodels():
    import statsmodels.api as sm

    d = pd.Series(RNG.normal(0.2, 1, 300)).ewm(span=5).mean().to_numpy()
    ours, theirs = V.mean_test(d), sm.OLS(d, np.ones(300)).fit(cov_type="HAC", cov_kwds={"maxlags": 12, "use_correction": False})
    assert ours["t"] == pytest.approx(float(theirs.tvalues[0])) and ours["p"] == pytest.approx(float(theirs.pvalues[0]))
    assert V.mean_test(d[:20])["p"] is None


def test_the_gap_test_learns_from_finished_weeks_only():
    n = 400
    f = pd.DataFrame({"no_change": RNG.normal(size=n)}, index=weeks(n))
    anchor = pd.Series(RNG.normal(size=n), f.index)
    f["spread"] = f["no_change"] + 0.5 * (anchor - f["no_change"])           # half of every gap closes at once
    guess = V.pull(f, anchor, 0)
    assert guess.dropna().to_numpy() == pytest.approx(f["spread"].reindex(guess.dropna().index).to_numpy())
    changed = f.copy()
    changed.iloc[300 - V.GAP:, 1] += 1000                                    # unknown at week 300
    assert V.pull(changed, anchor, 0).iloc[300] == guess.iloc[300]
    four = f["spread"].copy()
    changed["spread"] = four
    changed.iloc[300 - V.GAP:, 1] = 1000
    assert V.pull(changed, anchor, 4).iloc[300] == V.pull(f, anchor, 4).iloc[300]


# ---------------------------------------------------------------------------
# Replay and words
# ---------------------------------------------------------------------------
def results(model_error, baseline_error, n=700):
    """Stored weeks with known sizes of error for the model and for "no change"."""
    i = weeks(n, "2014-01-03")
    released = pd.DatetimeIndex([V.release_for("W", d.date()).at for d in i]).tz_convert("UTC") if n < 5 else (i + pd.Timedelta(days=5, hours=15, minutes=30)).tz_localize("UTC")
    spread = pd.Series(10 + RNG.normal(0, 5, n), i)
    near = lambda size: spread + size * RNG.choice([-1, 1], n) * RNG.uniform(0.8, 1.2, n)
    w = pd.DataFrame({"released_at": released, "start": i + pd.Timedelta(days=5), "end": i + pd.Timedelta(days=11), "last_day": i + pd.Timedelta(days=4), "spread": spread, "ridge": near(model_error),
                      "no_change": near(baseline_error), "seasonal": near(4), "past_year": near(4), "long_run": near(4)}, index=i)
    w["outcome_known_at"] = w["released_at"] + pd.Timedelta(days=9)
    for level, width in ((80, 1.0), (95, 2.0)):
        w[f"low{level}"], w[f"high{level}"] = w["ridge"] - width * model_error, w["ridge"] + width * model_error
    for ahead in V.AHEAD:
        for a in V.ANCHORS:
            w[f"pull{ahead}_{a}"] = near(3)
    return w


REPORT = {"model": "ridge", "models": [{"id": "ridge", "name": "Ridge regression"}]}


def test_the_verdict_says_so_when_the_model_loses():
    v = V.verdict(results(model_error=3, baseline_error=1), REPORT)
    assert v["beats_no_change"] is False and v["headline"] == "No model beat the last known spread."
    assert "wrong by 3.0 c/gal" in v["points"][0] and "wrong by 1.0 c/gal" in v["points"][0]
    assert "makes no claim about profit" in v["points"][-1]


def test_the_verdict_says_so_when_the_model_wins():
    v = V.verdict(results(model_error=1, baseline_error=3), REPORT)
    assert v["beats_no_change"] is True and v["headline"] == "The model beat the last known spread in the test years."
    assert v["beats"] == ["seasonal", "long_run", "past_year"] and "beat every simple average" in v["points"][1]


def test_a_lead_that_rests_on_one_year_is_not_called_a_tendency():
    """Fair value is far better in 2022 and a little worse in every other year."""
    w = results(model_error=3, baseline_error=1)
    later = w["spread"].reindex(w.index + pd.Timedelta(weeks=8)).to_numpy()
    wild = w.index.year == 2022
    w["no_change"], w["pull8_fair"], w["pull8_long_run"] = later + np.where(wild, 30.0, 2.0), later + np.where(wild, 5.0, 2.5), later + 9.0
    found = V.lead_by_year(w, 8)
    assert found["year"] == 2022 and found["share"] > 100 and found["fair"] == pytest.approx(2.5) and found["no_change"] == pytest.approx(2.0) and 2021 in found["worse"]
    words = next(p for p in V.verdict(w, REPORT)["points"] if "aps to fair value" in p)
    assert words.startswith("There is only weak evidence") and "All of it came from 2022" in words and "In 2020, 2021, 2023" in words
    assert "have tended to close" not in words

    w["no_change"], w["pull8_fair"] = later + 6 + RNG.normal(0, 1, len(w)), later + 3 + RNG.normal(0, 1, len(w))      # the same lead in every year
    words = next(p for p in V.verdict(w, REPORT)["points"] if "aps to fair value" in p)
    assert words.startswith("Gaps to fair value have tended to close.") and "came from" not in words and "better guess of the spread 8 reports later" in words


def test_the_method_says_what_the_chosen_range_does():
    says = lambda power: " ".join(V.method({"design": {"range": {"power": power, "weeks": 52}}}))
    assert "widens when the spread has been moving more" in says(0.5) and "widens when" not in says(0.0) and "model's own past errors." in says(0.0)


def test_the_share_that_a_range_held_stands_beside_it():
    """A range that calls itself 80% and holds 60% must say so in the summary and in the method."""
    w = results(model_error=3, baseline_error=1)
    test = np.flatnonzero(w.index > V.TUNING_END)
    miss, spread = test[: int(0.4 * len(test))], w.columns.get_loc("spread")
    w.iloc[test, spread] = w["ridge"].iloc[test]
    w.iloc[miss, spread] = w["high80"].iloc[miss] + 1.0                      # outside the 80% range, inside the 95% range
    held = V.measured(w)
    assert held[80] == pytest.approx(60, abs=1) and held[95] > 90
    said = next(p for p in V.verdict(w, REPORT)["points"] if "80% range" in p)
    assert f"held the spread in only {held[80]:.0f}% of the test weeks" in said and "Treat the 80% range as too narrow" in said and "By year, the 80% range held between 0% (2020)" in said
    says = V.method({"design": {"range": V.RANGES[0]}}, w)[-1]
    assert f"its 80% range held the spread in {held[80]:.0f}% of the weeks" in says and f"in {held[95]:.0f}%" in says
    assert V.measured(w[w.index <= V.TUNING_END]) == {} == V.held_by_year(w[w.index <= V.TUNING_END])


def test_there_is_no_verdict_before_the_test_years():
    w = results(1, 3)
    v = V.verdict(w[w.index <= "2020-03-01"], REPORT)
    assert v["beats_no_change"] is None and v["headline"] == "There is no test result yet."


def test_every_model_is_scored_on_the_same_weeks():
    w = results(1, 3)
    w.loc[w.index[-10:], "seasonal"] = np.nan                                # one baseline is missing for ten weeks
    assert {r["weeks"] for r in V.scores(w, ["no_change", "seasonal", "ridge"]) if r["period"] == "test"} == {int((w.index > V.TUNING_END).sum()) - 10}


def test_a_replay_hides_what_had_not_been_published():
    w = results(1, 3, 400)
    stored = V.Stored(REPORT, w)
    at = w["released_at"].iloc[300] + pd.Timedelta(minutes=1)
    seen = V.as_seen(stored, at.to_pydatetime())
    assert seen.index[-1] == w.index[300]
    known = w["outcome_known_at"].iloc[:301] <= at
    assert seen["spread"].notna().tolist() == known.tolist() and not known.iloc[-1]
    assert np.isnan(seen["no_change"].iloc[-1])                              # Tuesday's price was not posted by Wednesday morning
    assert V.as_seen(stored, None) is w and w["spread"].notna().all()        # and the stored weeks are untouched


# ---------------------------------------------------------------------------
# Statistical checks
# ---------------------------------------------------------------------------
def test_the_break_test_finds_a_change_and_does_not_invent_one():
    n = 500
    x, noise = RNG.normal(size=n), RNG.normal(size=n)
    z, index = np.column_stack([np.ones(n), x]), weeks(n)
    steady = T.break_test(z, 1 + x + noise, index, draws=99)
    changed = T.break_test(z, 1 + np.where(np.arange(n) < 300, 1.0, -1.0) * x + noise, index, draws=99)
    assert changed["p"] <= 0.02 and abs((pd.Timestamp(changed["date"]) - index[300]).days) < 120
    assert steady["p"] > 0.05


def test_stationarity_tells_a_mean_from_a_wander():
    calm = pd.Series(RNG.normal(size=600)).ewm(span=3).mean()
    assert T.stationarity(calm)["verdict"] == "returns to a mean"
    assert T.stationarity(pd.Series(np.cumsum(np.random.default_rng(8).normal(size=600))))["verdict"] == "wanders"


# ---------------------------------------------------------------------------
# Real data
# ---------------------------------------------------------------------------
@pytest.mark.data
def test_inputs_are_only_what_was_public_when_the_report_came_out(repo):
    full, missing = V.dataset(repo)
    names = [i for i in V.INPUTS if i not in missing] + ["swing"]
    for week in ("2013-02-15", "2019-08-16", "2021-01-15", "2025-01-10"):
        week = pd.Timestamp(week)
        released = full.loc[week, "released_at"].to_pydatetime()
        then, _ = V.dataset(repo.view(released))
        assert then.index[-1] == week
        assert then.loc[week, names].to_numpy(dtype=float) == pytest.approx(full.loc[week, names].to_numpy(dtype=float), rel=1e-9, nan_ok=True)
        assert np.isnan(then.loc[week, "spread"])                            # the days it explains have not happened
        before, _ = V.dataset(repo.view(released - pd.Timedelta(minutes=1)))
        assert before.index[-1] < week
        assert full.loc[week, "start"].date() == released.date() and full.loc[week, "last_day"] < full.loc[week, "start"]
    if "heating" not in missing:                                             # NOAA published that week's weather after EIA's report
        assert np.isnan(full.loc["2021-01-15", "heating"]) and full.loc["2021-01-29", "heating"] == pytest.approx(full.loc["2021-01-29", "heating"])


@pytest.mark.data
def test_a_refresh_of_any_table_behind_the_inputs_fits_the_models_again(repo, monkeypatch):
    from barrel.training import STAGES

    read, table = [], type(repo).table
    monkeypatch.setattr(type(repo), "table", lambda self, name, **only: read.append(name) or table(self, name, **only))
    V.dataset(repo)
    follows = next(s for s in STAGES if s.name == "fairvalue").follows
    assert "degree_days" in read and {"obs", *read} <= set(follows)


def test_the_fingerprint_changes_with_the_figures_only():
    data = pd.DataFrame({"heating": [1.0, np.nan, 0.0], "start": pd.date_range("2026-12-04", periods=3, freq="7D")}, index=pd.date_range("2026-11-27", periods=3, freq="7D"))
    noise = data.assign(heating=[1.0 + 1e-13, np.nan, -0.0])
    assert V.fingerprint(data) == V.fingerprint(data.copy()) == V.fingerprint(noise)
    assert len({V.fingerprint(d) for d in (data, data.assign(heating=[1.1, np.nan, 0.0]), data.assign(heating=[1.0, 0.0, 0.0]), data.iloc[:2])}) == 4


@pytest.mark.data
def test_the_whole_training_run_works(repo, tmp_path, monkeypatch):
    few = [c for c in V.candidates([i for i in V.INPUTS if i != "heating"]) if c.id in {"ols", "ridge"}]
    monkeypatch.setattr(V, "candidates", lambda inputs: [V.Candidate(c.id, c.name, c.description, c.make, c.settings[:2]) for c in few])
    monkeypatch.setattr(T, "break_test", lambda *a, **k: {"statistic": 1.0, "p": 0.5, "date": "2020-01-03", "bar_95": 2.0, "simulations": 0})
    report, w = T.train(repo, checks=2)
    T.store(report, w, tmp_path)
    stored = V.load(tmp_path)
    shown = report["model"]
    assert stored.report["dataset_version"] == repo.version and report["leak_check"]["identical"] == 2
    assert stored.report["data"] == V.fingerprint(V.usable(*V.dataset(repo))[0])
    assert (w["base"] + w[[f"part_{i}" for i in report["inputs"]]].sum(axis=1))[w[shown].notna()].to_numpy() == pytest.approx(w[shown].dropna().to_numpy())
    edges = w[["low95", "low80", "high80", "high95"]].dropna()
    assert (edges.diff(axis=1).iloc[:, 1:] >= 0).all().all()
    last_used = max(t["weeks"] for m in report["models"] for t in m["tried"])
    assert last_used <= (w.index <= V.TUNING_END).sum()                      # settings never saw a test week
    assert V.verdict(w, report)["headline"] and all(c["text"].endswith(".") for c in V.checks(report))


@pytest.mark.data
def test_the_stored_result_is_complete():
    stored = V.load(get_settings().models_dir)
    if stored is None:
        pytest.skip("The models have not been trained. Run python -m barrel.analytics.train_fairvalue.")
    leak = stored.report["leak_check"]
    assert leak["identical"] == leak["dates"] > 0 and stored.report["drift"]["ratio"] > 0
    assert {m["id"] for m in stored.report["models"]} == {"ols", "ridge", "gam", "boosting"}
    assert (stored.weeks["released_at"] < stored.weeks["outcome_known_at"]).all()
