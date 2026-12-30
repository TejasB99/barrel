import numpy as np
import pandas as pd
import pytest

from barrel.analytics import analogs as N
from barrel.core.calendar import release_for


# --- Which weeks can match ---------------------------------------------------
def test_matches_leave_out_the_last_26_weeks_and_stay_13_apart():
    z = np.random.default_rng(0).normal(0, 1, (700, 5))
    for metric in ("mahalanobis", "euclidean"):
        rows, distance, _ = N.matches(z, 699, 12, metric)
        assert len(rows) == 12 and max(rows) < 699 - N.EMBARGO_WEEKS and len(distance) == 699 - N.EMBARGO_WEEKS
        assert min(np.diff(sorted(rows))) >= N.SPACING_WEEKS
        assert list(distance[rows]) == sorted(distance[rows])


def test_one_long_episode_cannot_fill_the_list():
    distance = np.full(300, 9.0)
    distance[100:120] = np.linspace(0.1, 0.2, 20)             # twenty neighbouring weeks that all look the same
    chosen = N.choose(distance, 3)
    assert chosen[0] == 100 and chosen[1] == 113 and not 87 < chosen[2] < 126


def test_a_match_never_depends_on_later_weeks():
    z = np.random.default_rng(1).normal(0, 1, (600, 4))
    changed = z.copy()
    changed[501:] = 50.0
    a, b = N.matches(z, 500, 10, "mahalanobis"), N.matches(changed, 500, 10, "mahalanobis")
    assert a[0] == b[0] and np.array_equal(a[1], b[1])


def test_too_little_history_is_refused():
    with pytest.raises(LookupError, match="fewer than three years"):
        N.matches(np.zeros((150, 3)), 149, 10, "mahalanobis")


# --- Distance ----------------------------------------------------------------
def test_shrinkage_agrees_with_scikit_learn():
    covariance = pytest.importorskip("sklearn.covariance")
    x = np.random.default_rng(2).normal(0, 1, (80, 6)) @ np.random.default_rng(3).normal(0, 1, (6, 6))
    ours, shrink = N.shrunk_covariance(x)
    theirs, their_shrink = covariance.ledoit_wolf(x)
    np.testing.assert_allclose(ours, theirs, rtol=1e-9)
    assert shrink == pytest.approx(their_shrink)


def test_two_measures_with_one_story_count_once():
    """If two features are copies, Euclidean distance counts the difference twice. Mahalanobis does not."""
    x = np.random.default_rng(4).normal(0, 1, (2000, 3))
    copied = np.column_stack([x, x[:, 0]])
    gap = lambda data, metric: (lambda s: float(np.linalg.norm(s.place(np.array([[2.0, 0, 0, 2.0][: data.shape[1]]])) - s.place(np.zeros((1, data.shape[1]))))))(N.Space.fit(data, metric))
    assert gap(copied, "euclidean") / gap(x, "euclidean") == pytest.approx(np.sqrt(2), rel=0.05)
    assert gap(copied, "mahalanobis") / gap(x, "mahalanobis") == pytest.approx(1, rel=0.1)


def test_a_feature_that_starts_later_is_neutral(recwarn):
    z = np.random.default_rng(5).normal(0, 1, (600, 4))
    z[:, 3] = np.nan
    rows, distance, space = N.matches(np.column_stack([z, np.random.default_rng(6).normal(0, 1, (600, 6))]), 599, 5, "mahalanobis")
    assert len(rows) == 5 and np.isfinite(distance).all() and np.isfinite(space.whiten).all() and not recwarn.list


# --- Tests of the method -----------------------------------------------------
def test_the_score_for_a_set_of_outcomes_matches_its_definition():
    from barrel.analytics.train_signals import fair_crps

    sample, actual = np.array([3.0, -1.0, 4.0, 2.0]), 1.5
    pairs = [abs(a - b) for i, a in enumerate(sample) for j, b in enumerate(sample) if i != j]
    assert fair_crps(sample, actual) == pytest.approx(np.mean(np.abs(sample - actual)) - 0.5 * np.mean(pairs))


def test_ten_draws_and_a_thousand_draws_are_judged_alike():
    """The analogs are few and the ordinary weeks are many. The score must not favour either for its size alone."""
    from barrel.analytics.train_signals import fair_crps

    rng = np.random.default_rng(7)
    small, large = (np.mean([fair_crps(rng.normal(0, 1, m), rng.normal()) for _ in range(4000)]) for m in (10, 400))
    assert small == pytest.approx(large, rel=0.04)


def test_many_tests_need_stronger_evidence():
    from barrel.analytics.train_signals import benjamini_hochberg, compare

    np.testing.assert_allclose(benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.5])), [0.04, 0.16 / 3, 0.16 / 3, 0.5])
    rng = np.random.default_rng(8)
    worse = rng.normal(1.0, 0.2, 300)
    skill, p = compare(worse * 0.8, worse, 4)
    assert skill == pytest.approx(20) and p < 0.001
    assert compare(worse, rng.permutation(worse), 4)[1] > 0.05


def test_the_verdict_says_what_the_test_found():
    row = lambda measure, weeks, result, rule: {"measure": measure, "weeks": weeks, "result": result, "rule_result": rule}
    same = "no clear difference"
    nothing = N.verdict([row(m, w, same, same) for m in N.NAMES for w in N.HORIZONS])
    assert "no better a guide than the record of all earlier weeks" in nothing and "never clearly beat a simple rule" in nothing
    mixed = N.verdict([row("stocks", 4, "better", "worse"), row("stocks", 8, "better", same), row("price", 4, same, same), row("spread", 1, "worse", same)])
    assert "better guide than the record of all earlier weeks for stocks against normal 4 and 8 weeks ahead" in mixed
    assert "worse guide for the price spread 1 week ahead" in mixed and "no better a guide for the spot price" in mixed
    assert mixed.endswith("The simple rule was clearly better for stocks against normal 4 weeks ahead.") and "clearly better" not in nothing, "a loss must be told as plainly as a win"
    assert "has not been run" in N.verdict([])


# --- Real data ---------------------------------------------------------------
@pytest.mark.data
def test_a_past_view_finds_the_same_weeks(repo):
    then, now = N.explain(repo.view("2022-10-20"), "DISTILLATE", "P1"), N.explain(repo, "DISTILLATE", "P1", at="2022-10-14")
    assert [a["week"] for a in then["analogs"]] == [a["week"] for a in now["analogs"]] and then["at"] == now["at"]
    assert all(a["week"] < "2022-04-15" for a in then["analogs"])
    assert then["verdict"].startswith(now["verdict"]) and "after the date you chose" in then["verdict"] and "after the date you chose" not in now["verdict"]


@pytest.mark.data
def test_prices_are_measured_from_the_report_day(repo):
    """The week ending 14 October 2022 was published on 19 October, so that day's price is the base."""
    after = N.outcomes(repo, "DISTILLATE", "P1")
    price = repo.get("D." + N.price_of("DISTILLATE", "P1").key)
    week = pd.Timestamp("2022-10-14")
    day = pd.Timestamp(release_for("W", week.date()).at.date())
    first = lambda d: price[price.index >= d].iloc[0]          # some days have no published price
    assert day == pd.Timestamp("2022-10-19")
    assert after["price"].at[week, 4] == pytest.approx(100 * (first(day + pd.Timedelta(weeks=4)) / first(day) - 1))


@pytest.mark.data
@pytest.mark.parametrize("product, region", [("GASOLINE", "P1"), ("GASOLINE", "US"), ("DISTILLATE", "P1")])
def test_the_first_week_is_the_first_one_with_a_match(repo, product, region):
    """EIA's weekly gasoline figures by PADD begin in 2010, so the first match there comes years later than elsewhere. A screen that offers an earlier week leads to an empty page."""
    first = N.first_week(repo, product, region)
    assert N.explain(repo, product, region, at=first)["analogs"]
    assert (first > N.FIRST_WEEK) == (product == "GASOLINE" and region != "US")
    if first > N.FIRST_WEEK:
        assert not N.explain(repo, product, region, at=first - pd.Timedelta(weeks=1))["analogs"]


@pytest.mark.data
def test_what_followed_says_where_it_is_measured_from(repo):
    labels = {x["measure"]: x["label"] for x in N.explain(repo, "DISTILLATE", "P1")["summary"]}
    assert labels["price"] == "New York Harbor ULSD, from the day the report came out" and labels["spread"].endswith("from the day the report came out") and labels["stocks"] == "Change in stocks against normal"


@pytest.mark.data
def test_outcomes_that_have_not_happened_are_missing(repo):
    for table in N.outcomes(repo, "GASOLINE", "P3").values():
        assert table[8].tail(6).isna().all() and table[8].notna().sum() > 600


@pytest.mark.data
def test_negative_oil_prices_do_not_become_percentages(repo):
    price = N.outcomes(repo, "CRUDE", "US")["price"]
    assert np.isfinite(price.to_numpy()[~price.isna().to_numpy()]).all() and price.abs().max().max() < 400


@pytest.mark.data
def test_weather_counts_only_for_distillate_and_its_limit_is_stated(repo):
    distillate, gasoline = N.explain(repo, "DISTILLATE", "P1"), N.explain(repo, "GASOLINE", "P1")
    if "weather" not in {f["id"] for f in distillate["features"]}:
        pytest.skip("the weather table has not been built")
    assert "heating degree days" in distillate["method"] and N.WEATHER_LIMIT in distillate["limitations"]
    assert "weather" not in {f["id"] for f in gasoline["features"]} and N.WEATHER_LIMIT not in gasoline["limitations"]
    z, raw = N.features(repo, "DISTILLATE", "P1")
    winter = raw["weather"].loc["2021-02-19"], raw["weather"].loc["2023-02-03"]
    assert winter[0] > 0 > winter[1], "February 2021 was cold and January 2023 was mild"
    assert z["weather"].abs().max() <= N.LIMIT


@pytest.mark.data
def test_the_weather_of_a_week_knows_no_later_year(repo, monkeypatch):
    """The 1991 to 2020 normal, and its correction for the break in the record, use later years. That made the test of the method look better than it was."""
    if not repo.store.has("degree_days", repo.version):
        pytest.skip("the weather table has not been built")
    index, end = N.F.weekly_index(repo), "2018-06-29"
    before, later = N._weather(repo, "P1", index), repo.table("degree_days").copy()
    later["hdd_normal"] = 0.0
    later.loc[pd.to_datetime(later["period"]) > end, "hdd"] *= 3
    monkeypatch.setattr(type(repo), "table", lambda self, name, **only: later)
    after = N._weather(repo, "P1", index)
    for a, b in zip(before, after):
        pd.testing.assert_series_equal(a.loc[:end], b.loc[:end])
    assert (before[1].loc["2019":] != after[1].loc["2019":]).any()


@pytest.mark.data
def test_every_market_was_tested_and_the_answer_is_shown(repo):
    for product, region in (("DISTILLATE", "P1"), ("GASOLINE", "P5"), ("JET", "US"), ("CRUDE", "P3")):
        e = N.explain(repo, product, region)
        assert len(e["validation"]) == 12 and "We replayed the method through history" in e["verdict"]
        for s in e["summary"]:
            assert s["all_weeks"]["count"] > 300 and 5 <= s["analogs"]["count"] <= 10 and s["analogs"]["low"] <= s["analogs"]["median"] <= s["analogs"]["high"]
    assert len(N.tests()["markets"]) == 24
