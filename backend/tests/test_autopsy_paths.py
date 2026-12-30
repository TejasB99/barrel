"""The expected path of an autopsy. It must follow the season, notice a shock, and never use what came after the start."""

from __future__ import annotations

import numpy as np
import pytest

from barrel.analytics import autopsy_paths as AP

START, AHEAD = 540, 30


def season(n: int = START + 60, noise: float = 0.3, seed: int = 1) -> np.ndarray:
    """Ten years of weeks with a yearly wave of 10, a slow trend and some noise."""
    t = np.arange(n)
    return 50 + 10 * np.sin(2 * np.pi * t / 52) + 0.01 * t + np.random.default_rng(seed).normal(0, noise, n)


def follow(values: np.ndarray, **kw) -> AP.Path:
    return AP.follow(values, START, AHEAD, **({"flow": False} | kw))


def test_the_path_follows_the_season():
    path = follow(season())
    assert np.abs(path.gap).max() < 2.0 and path.first is None and path.worst is None and path.back is None
    assert path.expected.max() - path.expected.min() > 5                       # it is not a flat line
    assert path.level == pytest.approx(season()[START])
    assert path.false_alarms <= 10


def test_nothing_after_the_start_changes_the_path():
    values, other = season(), season()
    other[START + 1:] = np.random.default_rng(9).normal(500, 90, len(other) - START - 1)
    a, b = follow(values), follow(other)
    for name in ("level", "expected", "band", "usual_move", "false_alarms"):
        np.testing.assert_array_equal(getattr(a, name), getattr(b, name))
    empty = follow(np.r_[values[: START + 1], np.full(59, np.nan)])
    np.testing.assert_array_equal(empty.expected, a.expected)
    assert np.isnan(empty.actual).all() and empty.first is None


def test_a_shock_has_a_first_week_a_widest_gap_and_an_end():
    values = season()
    values[START + 3: START + 9] -= [4, 9, 12, 8, 6, 5]
    path = follow(values, floor=1.5)
    assert (path.first, path.worst, path.back) == (2, 4, 8)
    assert path.gap[4] == pytest.approx(-12, abs=1.5) and path.factor[4] < -AP.ABNORMAL


def test_a_gap_that_turns_to_the_other_side_has_closed():
    values = season()
    values[START + 1: START + 5] -= 10
    values[START + 5: START + 31] += 10
    path = follow(values, floor=1.5)
    assert path.first == 0 and path.back == 4 and path.gap[path.worst] < 0      # the later surplus is not the widest part of the shortfall


def test_a_gap_that_stays_open_has_no_end():
    values = season()
    values[START + 5:] -= 15
    path = follow(values)
    assert path.first == 4 and path.back is None


def test_the_widest_gap_is_looked_for_only_while_it_can_belong_to_the_event():
    values = season()
    values[START + 3: START + 20] -= np.r_[[4, 9, 6], np.full(14, 15)]
    whole, cut = follow(values, floor=1.5), follow(values, floor=1.5, until=5)
    assert whole.worst > 5 and (cut.first, cut.worst, cut.last) == (2, 3, 4)
    assert cut.back == whole.back == 19                                         # the return may come later
    assert follow(season(), until=5).widest < 5


def test_a_small_gap_does_not_count_however_rare():
    values = season(noise=0.01)
    values[START + 1: START + 31] -= 0.5
    assert follow(values).first is not None and follow(values, floor=1.0).first is None


def test_a_gap_is_near_to_abnormal_only_when_it_is_rare_and_large():
    """A few thousand barrels a day in a steady series are rare and do not matter. The smaller of the two measures decides."""
    values = season(noise=0.01)
    values[START + 1: START + 31] -= 0.5
    small, enough = follow(values, floor=2.0), follow(values, floor=0.4)
    assert abs(small.factor[small.widest]) > 2 * AP.ABNORMAL and small.first is None and small.nearness < 0.5
    assert small.nearness == pytest.approx(abs(small.gap[small.widest]) / 2.0)                                  # its share of the smallest gap that matters
    assert enough.first is not None and enough.nearness >= 1
    assert follow(np.r_[values[: START + 1], np.full(59, np.nan)]).nearness == 0.0


def test_the_band_never_narrows_and_holds_most_misses():
    rng = np.random.default_rng(4)
    values = 100 + np.cumsum(rng.normal(0, 1, START + 60))                      # a random walk: far weeks are harder
    path = follow(values)
    assert (np.diff(path.band) >= 0).all() and path.band[-1] > 2 * path.band[0]


def test_a_flow_starts_from_its_four_week_average():
    values = season(noise=0.0)
    values[START] += 8                                                          # one odd week must not lift the whole path
    assert follow(values, flow=True).level == pytest.approx(values[START - 3: START + 1].mean())
    assert follow(values, flow=False).level == pytest.approx(values[START])


def test_missing_weeks_stay_missing():
    values = season()
    values[START + 4] = np.nan
    values[200:204] = np.nan
    path = follow(values)
    assert np.isnan(path.actual[3]) and np.isnan(path.gap[3]) and not path.abnormal[3] and np.isfinite(path.expected).all()


def test_too_little_history_gives_no_path():
    values = season()
    assert AP.follow(values, 80, 10, flow=False) is None                        # less than two earlier years of paths
    values[START] = np.nan
    assert follow(values) is None                                               # no starting level


def test_the_first_years_of_a_series_are_not_read_as_zero():
    values = season()
    values[:300] = np.nan
    path = follow(values)
    assert path is not None and path.expected.min() > 35


def test_a_monthly_figure_works_the_same_way():
    t = np.arange(150)
    values = 900 + 150 * np.sin(2 * np.pi * t / 12) + np.random.default_rng(2).normal(0, 10, 150)
    values[131] -= 400
    path = AP.follow(values, 130, 6, flow=True, floor=20, rhythm=AP.MONTHLY)
    assert path.first == 0 and path.gap[0] == pytest.approx(-400, abs=120) and path.level == pytest.approx(values[128:131].mean())


def test_a_figure_that_never_moved_before_is_abnormal_when_it_moves():
    values = np.full(START + 60, 695.0)
    values[START + 3:] -= 5
    path = follow(values, floor=1.0)
    assert path.first == 2 and path.usual_move == 0


def test_the_middle_ignores_missing_values():
    ordered = np.sort(np.array([[3.0, 1.0, np.nan, 2.0], [np.nan] * 4]), axis=-1)
    out = AP.middle(ordered, np.isfinite(ordered).sum(axis=-1))
    assert out[0] == 2.0 and np.isnan(out[1])
