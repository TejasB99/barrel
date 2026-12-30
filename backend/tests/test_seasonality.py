import numpy as np
import pandas as pd
import pytest

from barrel.analytics import seasonality as S
from barrel.core.calendar import season_week


@pytest.fixture
def weekly():
    index = pd.date_range("2014-01-03", "2026-12-18", freq="7D")
    rng = np.random.default_rng(7)
    return pd.Series(100 + 10 * np.sin(2 * np.pi * index.dayofyear / 365.25) + rng.normal(0, 2, len(index)), index=index)


def test_average_uses_only_the_five_earlier_years(weekly):
    at = weekly.index[-1]
    slot, week = season_week(weekly.index), season_week(pd.DatetimeIndex([at]))[0]
    expected = weekly[(slot == week) & (weekly.index.year.isin(range(2021, 2026)))].groupby(lambda d: d.year).mean().mean()
    assert S.seasonal_table(weekly)["avg"].iloc[-1] == pytest.approx(expected)


def test_history_never_sees_the_present_or_the_future(weekly):
    """Changing any later value must not change an earlier statistic."""
    cut = 500
    changed = weekly.copy()
    changed.iloc[cut + 1:] = 9999.0
    a, b = S.seasonal_table(weekly).iloc[: cut + 1], S.seasonal_table(changed).iloc[: cut + 1]
    pd.testing.assert_frame_equal(a, b)


def test_week_53_leaves_no_gap(weekly):
    assert season_week(weekly.index).max() == 52
    assert S.seasonal_table(weekly)["avg"]["2020":].notna().all()


def test_the_line_of_a_year_with_53_weeks_ends_with_the_last_report(weekly):
    """The last two weeks of 2021 share a place. The chart of 2021 ends with the last of them. A later year compares with the mean of both."""
    last, both = weekly["2021-12-31"], weekly["2021-12-24":"2021-12-31"]
    assert len(both) == 2 and both.mean() != pytest.approx(last, abs=1e-3)
    assert S.seasonal_chart(weekly, at=pd.Timestamp("2021-12-31"))["current"][51] == pytest.approx(last, abs=1e-4)
    assert S.seasonal_chart(weekly, at=pd.Timestamp("2021-12-24"))["current"][51] == pytest.approx(both.iloc[0], abs=1e-4)
    assert S.seasonal_chart(weekly, at=pd.Timestamp("2022-12-30"))["previous"][51] == pytest.approx(both.mean(), abs=1e-4)


def test_too_little_history_gives_no_average():
    s = pd.Series(range(60), index=pd.date_range("2025-01-03", periods=60, freq="7D"), dtype=float)
    assert S.seasonal_table(s)["avg"].isna().all()


def test_percentile_is_100_at_a_record_high(weekly):
    s = weekly.copy()
    s.iloc[-1] = 1000
    assert S.seasonal_table(s)["percentile"].iloc[-1] == 100


def test_pandemic_can_be_left_out(weekly):
    s = weekly.copy()
    s["2020-04":"2020-06"] = 0
    at = pd.Timestamp("2024-05-10")
    keep, drop = S.snapshot(s, at=at), S.snapshot(s, at=at, spec=S.Spec(exclude_pandemic=True))
    assert keep["min"] == 0 and drop["min"] > 50


def test_leaving_out_the_pandemic_changes_normal_but_hides_nothing(weekly):
    skip = S.Spec(exclude_pandemic=True)
    during = pd.Timestamp("2021-04-30")
    full, without = S.seasonal_chart(weekly, at=during), S.seasonal_chart(weekly, at=during, spec=skip)
    assert without["current"] == full["current"] and without["previous"] == full["previous"] and without["years"] == full["years"]
    # Week 20 of 2024 compares with 2019 to 2023. Two of those five weeks fall in the pandemic.
    slot = season_week(weekly.index)
    kept = weekly[(slot == 20) & weekly.index.year.isin([2019, 2022, 2023])]
    assert S.seasonal_chart(weekly, at=pd.Timestamp("2024-06-07"), spec=skip)["avg"][19] == pytest.approx(kept.groupby(kept.index.year).mean().mean(), abs=1e-4)


def test_weeks_to_come_follow_the_same_rules_as_weeks_reported(weekly):
    when = weekly.index[-40]
    known, before = S.seasonal_table(weekly).loc[when], S.usual_before(weekly[weekly.index < when], pd.DatetimeIndex([when])).iloc[0]
    for column in before.index:
        assert before[column] == pytest.approx(known[column]), column


def test_streak_counts_consecutive_draws():
    assert S.streak(pd.Series([1.0, -1, -2, -0.5])) == -3
    assert S.streak(pd.Series([1.0, 0.0])) == 0


def test_chart_band_covers_the_rest_of_the_year(weekly):
    c = S.seasonal_chart(weekly, at=pd.Timestamp("2026-03-06"))
    assert c["current"][20] is None and c["avg"][20] is not None and c["history_years"] == [2021, 2022, 2023, 2024, 2025]


def test_fast_percentiles_match_numpy():
    a = np.random.default_rng(3).normal(size=(200, 25))
    a[np.random.default_rng(4).random(a.shape) < 0.2] = np.nan
    a[5] = np.nan
    fast = S.row_percentiles(a, (10, 50, 90))
    keep = ~np.isnan(a).all(axis=1)
    assert np.allclose(fast[:, keep], np.nanpercentile(a[keep], [10, 50, 90], axis=1)) and np.isnan(fast[:, 5]).all()


def test_a_chart_has_no_band_where_too_few_years_are_known():
    """The band follows the same rule as the figures beside it: three of five years."""
    s = pd.Series(1.0, index=pd.date_range("2024-01-31", "2026-12-31", freq="ME"))
    two_years = S.seasonal_chart(s, "M")
    assert set(two_years["avg"]) == set(two_years["max"]) == {None}
    longer = S.seasonal_chart(pd.Series(1.0, index=pd.date_range("2023-01-31", "2026-12-31", freq="ME")), "M")
    assert set(longer["avg"]) == {1.0} and set(longer["max10"]) == {None}
