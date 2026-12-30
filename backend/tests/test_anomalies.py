import json
import os

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import anomalies as A
from barrel.analytics import signal_features as F
from barrel.analytics.seasonality import _positions
from barrel.core.calendar import release_for

WEEKS = pd.date_range("2008-01-04", "2026-06-26", freq="7D")


def life(score, may_open=None):
    """(first week, last week, still on) for each alert in a list of weekly scores."""
    score = np.array(score, dtype=float)
    return [(e["start"], e["last"], e["open"]) for e in A.episodes(score, np.ones(len(score), dtype=bool) if may_open is None else np.array(may_open))]


# --- One event, one alert ----------------------------------------------------
def test_an_alert_does_not_flicker():
    """A score that crosses 3 four times in a row is one event, because it never spends two weeks below 2."""
    assert life([0, 3.1, 2.6, 3.2, 1.9, 2.4, 3.3, 2.1, 0.5, 0.4, 0.1]) == [(1, 7, False)]


def test_an_alert_closes_after_two_quiet_weeks():
    assert life([3.5, 1.0]) == [(0, 0, True)]
    assert life([3.5, 1.0, 1.0]) == [(0, 0, False)]


def test_an_alert_that_returns_within_four_weeks_is_the_same_alert():
    assert life([3.5, 0, 0, 0, 3.5, 0, 0]) == [(0, 4, False)]
    assert life([3.5, 0, 0, 0, 0, 3.5, 0, 0]) == [(0, 0, False), (5, 5, False)]


def test_a_move_to_the_other_side_is_a_new_alert():
    assert life([3.5, -3.5, -2.5, 0, 0]) == [(0, 0, False), (1, 2, False)]


def test_a_missing_week_changes_nothing():
    assert life([3.5, np.nan, 2.5, np.nan, 1.0, 1.0]) == [(0, 2, False)]
    assert life([np.nan, np.nan]) == []


def test_a_small_deviation_cannot_open_an_alert():
    """The second test, for size and for the five-year range, only guards the opening."""
    assert life([5, 5, 5, 1, 1], [False, True, False, True, True]) == [(1, 2, False)]


def test_an_alert_at_any_week_depends_only_on_the_weeks_before_it():
    score = np.random.default_rng(4).normal(0, 1.6, 300)
    whole = A.episodes(score, np.ones(300, dtype=bool))
    for t in range(5, 300, 7):
        seen = A.episodes(score[:t], np.ones(t, dtype=bool))
        assert [e["start"] for e in seen] == [e["start"] for e in whole if e["start"] < t]


# --- Level shifts ------------------------------------------------------------
def noise(carry, series, rng):
    out = np.zeros((len(WEEKS), series))
    for t in range(1, len(WEEKS)):
        out[t] = carry * out[t - 1] + rng.normal(0, 1, series)
    return 100 + 5 * out * np.sqrt(1 - carry**2)


def test_a_lasting_step_is_found_and_dated():
    y, step = noise(0.4, 1, np.random.default_rng(2)), 700
    y[step:] -= 20
    found = A.scan_shifts(y)
    first = int(np.flatnonzero(found["size"][:, 0] >= A.SHIFT_ENTER)[0])
    assert step + 3 <= first <= step + 13, "it needs about six weeks at the new level"
    assert abs(first - found["length"][first, 0] + 1 - step) <= 3
    assert found["after"][first, 0] - found["before"][first, 0] == pytest.approx(-20, abs=6)


def test_the_shift_test_uses_no_later_week():
    y = noise(0.5, 3, np.random.default_rng(8))
    y[600:, 1] += 25
    a, b = A.scan_shifts(y)["size"][:640], A.scan_shifts(y[:640])["size"]
    np.testing.assert_allclose(a, b)
    slots = _positions(WEEKS, "W")
    np.testing.assert_allclose(A.remove_season(y, slots)[:640], A.remove_season(y[:640], slots[:640]))


@pytest.mark.parametrize("carry", [0.0, 0.5, 0.85])
def test_noise_alone_rarely_looks_like_a_step(carry):
    """This sets the entry level: less than one false alert per series in ten years, even when weeks carry over."""
    over, events = A.scan_shifts(noise(carry, 60, np.random.default_rng(6)))["size"] >= A.SHIFT_ENTER, 0
    for i in range(60):
        free = -1
        for t in np.flatnonzero(over[:, i]):
            if t > free:                                      # one step stays reported for 26 weeks
                events, free = events + 1, t + A.SHIFT_KEEP
    assert events / (60 * len(WEEKS) / 52) < 0.1


def test_the_size_of_a_series_does_not_change_the_test():
    """Refinery runs of 8,000 kb/d and imports of 80 kb/d must be judged alike."""
    y = noise(0.6, 4, np.random.default_rng(3))
    y[500:] += 15
    y[520:523, 2] = np.nan
    np.testing.assert_allclose(A.scan_shifts(y)["size"], A.scan_shifts(10_000 + 7 * y)["size"], rtol=1e-4, atol=1e-6)


def test_the_season_is_not_a_step():
    season = 100 + 15 * np.sin(2 * np.pi * WEEKS.dayofyear.to_numpy() / 365.25)[:, None] + np.random.default_rng(1).normal(0, 2, (len(WEEKS), 1))
    level = A.remove_season(season, _positions(WEEKS, "W"))
    assert np.nanstd(level) < 5 and (A.scan_shifts(level)["size"][300:] < A.SHIFT_ENTER).all()


# --- Isolation Forest --------------------------------------------------------
def test_stored_forest_scores_like_scikit_learn():
    ensemble = pytest.importorskip("sklearn.ensemble")
    rng = np.random.default_rng(0)
    x, new = rng.normal(0, 1, (400, 6)).astype(np.float32), rng.normal(0, 2, (50, 6)).astype(np.float32)
    model = ensemble.IsolationForest(n_estimators=40, max_samples=128, random_state=1).fit(x)
    np.testing.assert_allclose(A.Forest.from_sklearn(model).score(new), -model.score_samples(new), rtol=1e-5)


def test_new_forests_count_when_their_file_arrives_last(tmp_path, monkeypatch):
    """Training publishes scores and forests as two files, one after the other. A request in between must not tie the new scores to the old forests."""
    monkeypatch.setattr(F, "model_dir", lambda: tmp_path)
    assert A.mix_model() is None

    def publish(name, at, value):
        if name.endswith("json"):
            (tmp_path / name).write_text(json.dumps({"created_at": value, "regions": {}}), encoding="utf-8")
        else:
            np.savez(tmp_path / name, **{"P1/reference": np.array([float(value)])})
        os.utime(tmp_path / name, (at, at))

    publish("combinations.npz", 1000, "1"), publish("combinations.json", 1000, "1")
    assert A.mix_model()["forests"]["P1"].a["reference"][0] == 1
    publish("combinations.json", 2000, "2")
    between, stamp = A.mix_model()["stamp"], F.trained()
    publish("combinations.npz", 2001, "2")
    now = A.mix_model()
    assert now["created_at"] == "2" and now["forests"]["P1"].a["reference"][0] == 2 and now["stamp"] != between and F.trained() != stamp


def test_drivers_name_the_measure_that_is_odd():
    ensemble = pytest.importorskip("sklearn.ensemble")
    x = np.random.default_rng(0).normal(0, 1, (500, 5)).astype(np.float32)
    forest = A.Forest.from_sklearn(ensemble.IsolationForest(n_estimators=80, random_state=1).fit(x))
    row = np.array([0.1, 6.0, -0.2, 0.0, 0.3])
    drivers = forest.drivers(row, [("JET", "P1", m) for m in "abcde"])
    assert [d["measure"] for d in drivers] == ["b"] and drivers[0]["share"] > 80


# --- Confidence and words ----------------------------------------------------
def alert(weeks, peak=3.2, kind="seasonal", also=(), active=True):
    start = pd.Timestamp("2026-01-02")
    last = start + pd.Timedelta(weeks=weeks - 1)
    return A.Alert(kind, "JET", "P1", "stocks", 1, start, last, active, peak, peak, last, also=list(also))


def test_confidence_grows_with_persistence_size_and_agreement():
    assert A.confidence(alert(1))[0] == "low" and "Only one weekly report" in A.confidence(alert(1))[1]
    assert A.confidence(alert(2, peak=6))[0] == "medium"
    assert A.confidence(alert(4, peak=6))[0] == A.confidence(alert(5, also=["level_shift"]))[0] == "high"


def test_a_step_earns_high_confidence_only_by_lasting_after_it_was_found():
    """The test needs six weeks to see a step. Those weeks are the test itself, so they do not show that the step lasts."""
    def step(held, active=True):
        a = alert(held, kind="level_shift", active=active)
        a.since = a.start - pd.Timedelta(weeks=9)
        return a

    assert step(1).weeks == 10 and A.confidence(step(1))[0] == A.confidence(step(3))[0] == "medium"
    assert A.confidence(step(4))[0] == "high" and "held for 4 weeks since BARREL found it" in A.confidence(step(4))[1]
    assert "did not hold for four weeks" in A.confidence(step(2, active=False))[1]


def test_a_method_that_reads_the_same_scores_is_not_extra_evidence():
    assert A.confidence(alert(5, also=["combination"]))[0] == "medium" and A.confidence(alert(5, also=["combination", "level_shift"]))[0] == "high"


def test_a_step_stands_alone_only_when_no_seasonal_alert_reports_it():
    on, over = alert(5), alert(5, active=False)
    step = alert(8, kind="level_shift")
    assert not step.repeats
    for hosts, repeats in (([on], True), ([over], False), ([over, on], True)):
        step.hosts = hosts
        assert step.repeats is repeats
    ended = alert(8, kind="level_shift", active=False)
    ended.hosts = [over]
    assert ended.repeats, "a finished step is part of the seasonal alert it overlapped"


def test_alerts_are_ranked_by_how_far_they_are_past_their_own_entry_level():
    """A step of 6 standard errors is barely past its level of 5. A z-score of 6 is twice its level of 3. They must not tie."""
    size = lambda kind, score: A._weight(alert(5, peak=score, kind=kind))
    assert size("seasonal", A.ENTER) == size("level_shift", A.SHIFT_ENTER) == size("combination", A.MIX_ENTER) == 1
    assert size("seasonal", -6) == 2 > size("level_shift", 6) > size("level_shift", 5.5)
    ended = alert(5, peak=9, active=False)
    ended.score = 2.5
    assert A._weight(ended) == 3, "an alert that has ended is shown at its peak"


def test_markets_that_are_not_watched_are_refused():
    """An empty list would read as a calm market."""
    A.check(None, None), A.check("DISTILLATE", "P1A"), A.check("CRUDE", "CUSHING")
    with pytest.raises(ValueError, match="does not watch ULSD"):
        A.check("ULSD", None)
    with pytest.raises(ValueError, match="does not watch jet fuel in New England"):
        A.check("JET", "P1A")


def test_an_alert_that_fades_says_so():
    a = alert(3, peak=6)
    before = A.confidence(a)[0]
    a.now = a.last + pd.Timedelta(weeks=1)
    assert a.fading and a.at == a.now and a.weeks == 3
    assert (before, A.confidence(a)[0]) == ("medium", "low") and "less unusual" in A.confidence(a)[1]
    assert A._duration(a) == " The gap was unusual for 3 weeks and is now back within the usual spread. The alert ends if next week is the same."


# --- Real data ---------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("as_of, week", [("2017-09-08", "2017-09-01"), ("2021-02-25", "2021-02-19")])
def test_storms_were_flagged_in_the_first_report(repo, as_of, week):
    """Hurricane Harvey and the February 2021 freeze, seen with only the data out at the time."""
    found = {a.measure: a for a in A.matching(repo.view(as_of), product="CRUDE", region="P3") if a.kind == "seasonal"}
    assert {"runs", "utilization"} <= set(found) and found["utilization"].direction == -1
    d = A.describe(repo.view(as_of), found["utilization"])
    assert d["start"] == week and d["active"] and "Gulf Coast refinery utilization is" in d["headline"] and "below normal. This is the first week." in d["headline"]


@pytest.mark.data
def test_the_philadelphia_refinery_closure_is_a_level_shift(repo):
    """The largest East Coast refinery burned on 21 June 2019 and never restarted. Regional distillate output stepped down for good."""
    found = [a for a in A.shift_alerts(repo) if (a.product, a.region, a.measure) == ("DISTILLATE", "P1", "production")]
    step = next(a for a in found if a.since.year == 2019)
    assert pd.Timestamp("2019-06-14") <= step.since <= pd.Timestamp("2019-08-02") and step.after < 0.85 * step.before


@pytest.mark.data
def test_a_step_shows_the_average_of_every_week_since(repo):
    """The estimate on the day a step is found is the largest of many, so it overstates. The alert shows every week since the step began."""
    week = pd.Timedelta(weeks=1)
    for s in A.shift_alerts(repo)[::6]:
        line = F.lines(repo, s.product, s.region)[s.measure]
        level = pd.Series(A.remove_season(line.to_numpy()[:, None], _positions(line.index, "W"))[:, 0], index=line.index)
        step = level[s.since: s.last].mean() - level[s.since - 52 * week: s.since - week].mean()
        assert s.after - s.before == pytest.approx(step, abs=0.01) and step * s.direction > 0, s.id
    view = repo.view("2022-10-20")
    d = next(d for d in A.select(view, product="JET", region="US") if (d["kind"], d["measure"]) == ("level_shift", "production"))
    assert d["value"] == pytest.approx(F.lines(view, "JET", "US")["production"][d["since"]:].mean(), rel=0.03) and "not one week's figure" in d["note"]


@pytest.mark.data
@pytest.mark.parametrize("as_of", ["2016-12-22", "2020-07-02", "2026-10-22"])
def test_a_step_that_goes_on_is_shown_once(repo, as_of):
    """A seasonal alert reports the step it overlaps. When that alert ends and the step goes on, the step must not vanish."""
    view, name = repo.view(as_of), lambda a: (a.product, a.region, a.measure, a.direction)
    found = [a for a in A.matching(view) if a.kind != "combination"]
    shown, steps = [name(a) for a in found], {name(a) for a in A.shift_alerts(view) if a.active}
    assert any(a.hosts for a in found), "on these dates a step has outlived its seasonal alert"
    assert steps <= set(shown) and len(shown) == len(set(shown))


@pytest.mark.data
def test_the_scale_of_a_method_does_not_bury_the_story_of_the_day(repo):
    """In October 2022 the East Coast was short of distillate. Steps are measured in standard errors, so by raw score even a modest one came first."""
    found = A.matching(repo.view("2022-10-20"))
    place = [(a.product, a.region, a.measure, a.direction) for a in found].index(("DISTILLATE", "P1", "stocks", -1))
    story = found[place]
    larger = [a for a in found if a.kind == "level_shift" and A.confidence(a)[0] == "high" and abs(a.score) > abs(story.score)]
    assert place < 3 and A.confidence(story)[0] == "high" and all(a.kind == "level_shift" for a in found[:place])
    assert len(larger) > place, "by raw score, more steps would stand ahead of it"


@pytest.mark.data
def test_reasons_for_a_past_combination_come_from_the_model_in_force(repo):
    """The newest model has seen the years that followed, so it must not explain an old week."""
    a = next(a for a in A.mix_alerts(repo) if a.region == "P3" and a.start.year == 2021)
    stored = A.mix_model()["regions"]["P3"]["drivers"][f"{a.at:%Y-%m-%d}"]
    assert stored and [[d["product"], d["measure"], d["share"]] for d in a.drivers] == stored
    view = repo.view(release_for("W", a.peak_at.date()).at + pd.Timedelta(hours=1))
    then = next(x for x in A.mix_alerts(view) if x.start == a.start)
    assert then.at == a.peak_at and then.drivers == a.drivers, "a user saw the same reasons that week"


@pytest.mark.data
def test_past_scores_and_reasons_stay_the_same_when_training_adds_a_year(repo, tmp_path, monkeypatch):
    pytest.importorskip("sklearn")
    from barrel.analytics import train_signals

    monkeypatch.setattr(train_signals, "TREES", 20)
    early, late = (train_signals.train_combinations(repo.view(day), tmp_path)["regions"] for day in ("2017-06-29", "2018-06-28"))
    assert sum(len(r["drivers"]) for r in early.values()) > 10
    for region, was in early.items():
        assert late[region]["percentile"][: len(was["dates"])] == was["percentile"], region
        assert {d: why for d, why in late[region]["drivers"].items() if d <= was["dates"][-1]} == was["drivers"], region


@pytest.mark.data
def test_the_past_view_raises_the_alerts_the_history_shows(repo):
    then = {a.id for a in A.alerts(repo.view("2021-02-25"))}
    now = {a.id for a in A.alerts(repo) if a.start <= pd.Timestamp("2021-02-19")}
    assert then == now and len(then) > 1000


@pytest.mark.data
def test_an_open_alert_describes_the_latest_week(repo):
    """After its last unusual week an alert stays on for one more report. That report must show its own number, not the one before."""
    a = next(a for a in A.alerts(repo) if a.kind == "seasonal" and a.measure == "runs" and not a.active and a.start.year == 2021 and a.last.month > a.start.month)
    week = a.last + pd.Timedelta(weeks=1)
    view = repo.view(release_for("W", week.date()).at + pd.Timedelta(hours=1))
    d = A.describe(view, next(x for x in A.alerts(view) if x.id == a.id))
    assert d["active"] and d["fading"] and d["at"] == f"{week:%Y-%m-%d}" and d["last"] == f"{a.last:%Y-%m-%d}" and "ends if next week is the same" in d["headline"]
    assert d["value"] == pytest.approx(F.lines(repo, a.product, a.region)["runs"].at[week])
    latest = f"{repo.latest_period('W'):%Y-%m-%d}"
    assert all(d["at"] == latest for d in A.select(repo) if d["kind"] != "level_shift")


@pytest.mark.data
def test_balance_lines_behind_an_alert_add_up_to_the_stock_change(repo):
    at = repo.latest_period("W")
    for product, region in (("DISTILLATE", "P1"), ("GASOLINE", "P3"), ("CRUDE", "P5"), ("CRUDE", "US"), ("GASOLINE", "US")):
        change = F.lines(repo, product, region)["stocks"].diff(4)
        normal = F.SeasonalPanel(change.to_frame()).average().iloc[-1, 0]
        effects = sum(c["effect"] for c in A.contributors(repo, product, region, at))
        assert effects == pytest.approx((change.iloc[-1] - normal) * 1000 / 28, abs=1), (product, region)


@pytest.mark.data
def test_the_rules_cut_repeated_alerts(repo):
    q = A.quality(repo)
    used = q["by_kind"]["seasonal"]
    assert used["alerts_per_year"] < 0.7 * q["simple_rule"]["alerts_per_year"] and used["one_week_share"] < 0.5 * q["simple_rule"]["one_week_share"]
    counts = [t["alerts_per_year"] for t in q["thresholds"]]
    assert counts == sorted(counts, reverse=True) and sum(t["used"] for t in q["thresholds"]) == 1
    assert sum(q["by_year"].values()) == sum(not a.repeats for a in A.alerts(repo)), "a step that a seasonal alert reports counts once"


@pytest.mark.data
def test_every_alert_reads_well(repo):
    for d in A.select(repo, status="all", limit=250):
        assert "nan" not in d["headline"].lower() and d["headline"].endswith(".") and d["confidence"] in {"low", "medium", "high"}
        assert d["weeks"] >= 1 and d["start"] <= d["at"] and (d["at"] > d["last"]) == d["fading"] and d["detected_at"][:10] > d["start"]


@pytest.mark.data
def test_a_four_week_average_never_passes_for_one_week(repo):
    """EIA prints its own figure for the week. A trader who compares the two must know that this one is an average."""
    found = [d for d in A.select(repo, status="all", limit=400) if d["kind"] == "seasonal"]
    for d in found:
        averaged = d["measure"] in A.FOUR_WEEK
        assert ("four-week average of" in d["headline"]) == averaged == ("average of the four weeks" in (d["note"] or "")), d["headline"]
        if averaged:
            week = F.lines(repo, d["product"], d["region"])[d["measure"]].loc[: d["at"]].tail(4)
            assert d["value"] == pytest.approx(week.mean()) and d["data_class"] == "DERIVED", d["id"]
    assert {d["measure"] for d in found} > A.FOUR_WEEK and any("average of national" in d["headline"] for d in found)
    labels = {m["id"]: m["label"] for m in A.chart(repo, "GASOLINE", "US", "demand")["measures"]}
    assert {m for m, label in labels.items() if label.endswith("four-week average")} == A.FOUR_WEEK & set(labels)


@pytest.mark.data
def test_a_net_outflow_gets_no_percentage_where_much_of_the_oil_comes_from_other_regions(repo):
    """East Coast receipts are taken off its outflow. The remainder is small, so a percentage of it once claimed a fall of 121%."""
    found = [A.describe(repo, a) for a in A.alerts(repo) if a.measure == "outflow"]
    assert all("Receipts from other regions are taken off" in d["note"] for d in found)
    east, gulf = ([d for d in found if d["region"] == r] for r in ("P1", "P3"))
    assert east and all(d["difference_pct"] is None and d["difference"] and "%" not in d["headline"] and "kb/d" in d["headline"] for d in east)
    assert gulf and all(d["difference_pct"] is not None and "%" in d["headline"] for d in gulf)
    assert all(d["difference_pct"] > -100 for d in found if d["difference_pct"] is not None)


@pytest.mark.data
def test_a_chart_explains_what_is_not_watched(repo):
    c = A.chart(repo, "GASOLINE", "P5", "outflow")
    assert "less receipts from other regions" in c["note"]
    assert c["key"] is None and len(c["dates"]) == len(c["value"]) == len(c["low"]) and c["label"] == "Outflow, four-week average"
    with pytest.raises(LookupError, match="does not watch demand"):
        A.chart(repo, "GASOLINE", "P5", "demand")
