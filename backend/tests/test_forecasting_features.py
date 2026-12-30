"""The feature builder must never see anything that was not public when the forecast was made."""

import numpy as np
import pandas as pd
import pytest

from barrel.core.calendar import release_for
from barrel.core.normals import by_year
from barrel.forecasting import features as F
from barrel.forecasting.targets import FORECAST_PRODUCTS, FORECAST_REGIONS, HORIZONS, MEASURES, TARGETS, find_target, groups, why_not


@pytest.fixture(scope="module")
def full(repo):
    return F.FeatureBuilder(repo)


# Ordinary weeks, a holiday week, a winter week, and the week that EIA published two weeks late in June 2022.
@pytest.mark.data
@pytest.mark.parametrize("week", ["2009-07-03", "2016-01-29", "2019-11-29", "2022-06-17", "2024-02-16"])
def test_features_match_those_built_from_public_data_alone(repo, full, week):
    """Build each row twice: from the whole dataset, and from a dataset cut off at the time of the forecast."""
    i, weather = full.weeks.get_loc(week), full._degree_days
    keys = ["W.stocks_end.DISTILLATE.P1", "W.stocks_commercial.CRUDE.US", "W.product_supplied.GASOLINE_FIN.US", "W.refinery_production.JET.P3", "W.utilization.CRUDE.P5"]
    for times, horizons in ((full.releases, HORIZONS), (full.eve(), (1,))):
        at = max(times[i], full.releases[i])
        cut = F.FeatureBuilder(repo.view(at.to_pydatetime()))
        if weather is not None:
            cut._degree_days = weather[weather["known_at"] <= at]
        row = cut.weeks.get_loc(week)
        for key in keys:
            for h in horizons:
                a, b = full.build(TARGETS[key], h, times), cut.build(TARGETS[key], h, times[: len(cut.weeks)])
                np.testing.assert_allclose(b.X.iloc[row], a.X.iloc[i], atol=1e-5, rtol=1e-5, err_msg=f"{key}, {h} weeks")
                assert b.anchor.iloc[row] == pytest.approx(a.anchor.iloc[i], nan_ok=True) and b.scale.iloc[row] == pytest.approx(a.scale.iloc[i], nan_ok=True)


@pytest.mark.data
def test_outcome_is_blank_when_it_was_already_public(full):
    """EIA published the weeks ending 17 and 24 June 2022 together, so the first could not be used to forecast the second."""
    d = full.build(find_target("stocks", "GASOLINE", "US"), 1)
    public_already = np.asarray(d.outcome_known <= d.known_by)
    assert public_already.any() and d.y[public_already].isna().all()
    assert (d.outcome_known[d.y.notna()] > d.known_by[d.y.notna()]).all()


@pytest.mark.data
@pytest.mark.parametrize("measure,product,region", [("stocks", "JET", "P5"), ("exports", "DISTILLATE", "US")])
def test_outcome_and_level_are_two_views_of_one_number(full, measure, product, region):
    d = full.build(find_target(measure, product, region), 4)
    known = d.y.notna().to_numpy()
    np.testing.assert_allclose(d.to_level(d.y)[known], d.actual[known], rtol=1e-9)
    published = full.repo.get(d.target.key)
    week = d.weeks[known][-1]
    assert d.actual[week] == published[week + pd.Timedelta(weeks=4)]


@pytest.mark.data
def test_a_forecast_time_before_the_report_counts_as_the_report(full):
    target = find_target("stocks", "DISTILLATE", "P1")
    early = full.build(target, 1, full.releases - pd.Timedelta(days=30))
    pd.testing.assert_frame_equal(early.X, full.build(target, 1).X)


def test_quick_daily_release_times_follow_the_calendar():
    days = pd.date_range("1990-01-01", "2027-12-31", freq="D")[::3]
    expected = [pd.Timestamp(release_for("D", d.date()).at).timestamp() for d in days]
    np.testing.assert_array_equal(F._release_times("D", days).as_unit("s").asi8, np.array(expected, dtype="int64"))


def test_the_fingerprint_follows_the_release_times(monkeypatch):
    """Models learn from what each report could know. If the calendar moves a past report, the card must no longer fit."""
    weeks = pd.date_range("2025-01-03", periods=60, freq="W-FRI")
    before = F.release_fingerprint(weeks)
    assert before == F.release_fingerprint(weeks) != F.release_fingerprint(weeks[:-1])
    moved = dict(F._RELEASES) | {("W", weeks[7]): F._RELEASES["W", weeks[7]] + pd.Timedelta(hours=2)}
    monkeypatch.setattr(F, "_RELEASES", moved)
    assert F.release_fingerprint(weeks) != before


def test_weather_normals_use_earlier_years_only():
    days = pd.date_range("1990-01-01", "2005-12-31", freq="D")
    values = 20 + 15 * np.cos(2 * np.pi * days.dayofyear / 365.25) + np.random.default_rng(3).normal(0, 4, len(days))
    changed = np.where(days.year >= 2003, 999.0, values)
    a, b = by_year(days, np.asarray(values)), by_year(days, changed)
    upto_2003 = 2003 - 1990 + 1                                             # the normal for 2003 itself uses 1990 to 2002
    np.testing.assert_allclose(a[:upto_2003], b[:upto_2003], equal_nan=True)
    assert not np.allclose(a[upto_2003], b[upto_2003])


def test_every_choice_on_screen_has_a_target_or_a_reason():
    for measure in MEASURES:
        for product in FORECAST_PRODUCTS:
            for region in FORECAST_REGIONS:
                try:
                    assert find_target(measure, product, region).key in TARGETS
                except LookupError as reason:
                    assert str(reason).endswith(".")
    assert "nothing" in why_not("stocks", "GASOLINE", "nowhere") or "no forecast" in why_not("stocks", "GASOLINE", "nowhere")
    assert sum(len(g) for g in groups().values()) == len(TARGETS)
