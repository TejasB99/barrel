"""The forward balance must add up, use nothing from the future and agree with EIA's outlook on past months."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import balances as B
from barrel.forecasting import forward as F
from barrel.forecasting import forward_train as FT
from barrel.forecasting import steo as S
from barrel.forecasting.features import FeatureBuilder
from barrel.forecasting.registry import Registry
from barrel.forecasting.targets import HORIZONS

ROWS = B.MONTHLY["DISTILLATE"]
SIGNS = np.array([r.sign for r in ROWS])
RECEIPTS = [r.id for r in ROWS].index("net_receipts")


@pytest.fixture
def rng():
    return np.random.default_rng(2)


# -- adding up -----------------------------------------------------------------
def _solve(rng, x=None, variance=None, change=None):
    x = rng.uniform(100, 900, (6, len(ROWS))) if x is None else x
    x[0, RECEIPTS] = 0
    variance = rng.uniform(1, 400, x.shape) if variance is None else variance
    change = rng.normal(0, 60, 5) if change is None else change
    rules = F.constraints(ROWS)
    signed = np.array([[F.can_be_negative("DISTILLATE", r.id) for r in ROWS]] * 6).ravel()
    return x, change, F.reconcile(x.ravel(), variance.ravel(), rules, np.r_[change, np.zeros(len(rules) - 5)], signed).reshape(x.shape)


def test_balanced_lines_add_up_everywhere(rng):
    _, change, y = _solve(rng)
    np.testing.assert_allclose(y[1:] @ SIGNS, change, atol=1e-8)                             # every region balances to its stock change
    assert y[0] @ SIGNS == pytest.approx(change.sum())                                       # so does the United States, although no rule says so
    assert y[1:, RECEIPTS].sum() == pytest.approx(0, abs=1e-8)
    others = [i for i in range(len(ROWS)) if i != RECEIPTS]
    np.testing.assert_allclose(y[0, others], y[1:, others].sum(axis=0), atol=1e-8)


def test_lines_that_already_add_up_stay_put(rng):
    _, change, y = _solve(rng)
    _, _, again = _solve(rng, x=y.copy(), change=change)
    np.testing.assert_allclose(again, y, atol=1e-6)


def test_a_reliable_line_moves_less(rng):
    variance = np.full((6, len(ROWS)), 100.0)
    demand, production = [[r.id for r in ROWS].index(n) for n in ("product_supplied", "refinery_production")]
    variance[:, production] = 1.0
    start = rng.uniform(100, 900, variance.shape)
    start[0] = start[1:].sum(axis=0)                                                         # the regions agree, so only the balances are off
    x, _, y = _solve(rng, x=start, variance=variance)
    assert np.abs(y - x)[1:, production].mean() < 0.1 * np.abs(y - x)[1:, demand].mean()


def test_a_line_that_cannot_be_negative_stops_at_zero(rng):
    x = rng.uniform(100, 300, (6, len(ROWS)))
    imports = [r.id for r in ROWS].index("imports")
    x[:, imports] = 1.0
    _, change, y = _solve(rng, x=x, variance=np.full(x.shape, 100.0), change=np.array([-900.0, 0, 0, 0, 0]))
    assert y[1, imports] == 0 and y[:, imports].min() >= -1e-6
    np.testing.assert_allclose(y[1:] @ SIGNS, change, atol=1e-6)


# -- when a simple rule wins ----------------------------------------------------------
def test_a_simple_rule_takes_over_only_where_it_won():
    names = list(F.PATTERNS)
    last_year, average, value = (names.index(n) for n in ("last_year", "average", "last_value"))
    choose, test = np.full((len(names), 1, 4, len(F.LEADS)), 50.0), np.full((len(names), 1, 4, len(F.LEADS)), 50.0)
    choice = np.array([[names.index("average_half")] * 3 + [average]])
    choose[last_year, 0, :3] = 40                                                             # the best rule for the first three lines from 2015 to 2021
    choose[average, 0, 3] = 40                                                                # the fourth line follows a rule already
    test[last_year, 0, 0] = 20                                                                # first line: the rule wins the test
    test[last_year, 0, 1] = 60                                                                # second: it loses. Another rule did well, but nobody could have known.
    test[value, 0, 1] = 10
    test[last_year, 0, 2, F.LEADS < 1] = 5                                                    # third: it wins only in months that weekly reports decide
    np.testing.assert_array_equal(FT.switch_if_beaten(choice, choose, test), [[last_year, choice[0, 1], choice[0, 2], average]])


def test_a_rule_takes_over_closing_stocks_only_where_it_won_the_later_months():
    late = F.LEADS >= F.STOCK_RULE_FROM
    choose, test, path = np.full((3, 4, len(F.LEADS)), 5.0), np.full((3, 4, len(F.LEADS)), 5.0), np.full((4, len(F.LEADS)), 4.0)
    choose[1, :3] = 4.0                                                                       # the best rule for three regions from 2015 to 2021
    choose[0, 3] = 4.0
    test[1, 0, late] = 3.0                                                                    # first region: that rule beat the path since 2022
    test[2, 1, late] = 1.0                                                                    # second: another rule did, but nobody could have known
    test[1, 2, ~late] = 1.0                                                                   # third: it won only in months that the weekly forecasts carry
    test[0, 3, late] = 3.9
    np.testing.assert_array_equal(FT.stock_rules_that_won(choose, test, path), [1, -1, -1, 0])


def test_a_rule_for_closing_stocks_leaves_the_months_before_alone():
    p, leads = SimpleNamespace(close=np.full((6, 40), 10.0), days=np.full(60, 30.0)), len(F.LEADS)
    path, rules = np.full((1, 6, leads), 10.0), np.stack([np.full((6, leads), 10.0 + k) for k in range(3)])
    raw = F.Raw(np.zeros((1, 6, 2, leads)), np.zeros((3, 6, 2, leads)), path, rules, np.zeros(leads), np.zeros(leads), np.zeros((6, 2), dtype=bool))
    choice, last, month = np.zeros((6, 2), dtype=int), 36, 39
    plain, ruled = (F.before_balancing(p, raw, choice, 0, last, month, rule) for rule in (None, np.array([2, -1, -1, -1, -1, 0])))
    change, end, first = 2, 3, int(np.flatnonzero(F.LEADS == F.STOCK_RULE_FROM)[0])
    assert ruled[0, end, first:] == pytest.approx([10 + 2 / 3, 10 + 4 / 3, 12]), "a third, two thirds, and then the rule alone"
    assert (ruled[0, end, :first] == plain[0, end, :first]).all() and np.array_equal(ruled[1:], plain[1:], equal_nan=True)
    assert ruled[0, change, first:] == pytest.approx([2 / 3 * 1000 / 30] * 3), "each month takes the same part of the difference"
    assert path.min() == path.max() == 10, "the forecast that both start from stays as it was"


def test_the_first_ten_patterns_compete_and_every_rule_is_a_pattern():
    assert F.CANDIDATES == 10 and list(F.PATTERNS)[F.CANDIDATES:] == ["last_value"] and set(F.RULES) <= set(F.PATTERNS)


# -- no look-ahead ------------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("product,at", [("DISTILLATE", "2016-02-25"), ("CRUDE", "2019-08-15"), ("GASOLINE", "2023-11-29")])
def test_forecast_uses_only_what_was_public(repo, product, at):
    """The same forecast from the whole dataset and from a dataset cut off on the day must be identical."""
    view = repo.view(at)
    full, cut = F.Panel(repo, product, FeatureBuilder(repo)), F.Panel(view, product, FeatureBuilder(view))
    week = len(cut.weeks) - 1
    assert full.origin(week) == cut.origin(week) and cut.origin(week)[0] == cut.last
    forecasts = np.full((6, len(HORIZONS)), np.nan)
    forecasts[1] = cut.stock[1, week] + np.arange(4)
    a, b = F.forecast_at(full, week, *full.origin(week), forecasts), F.forecast_at(cut, week, *cut.origin(week), forecasts)
    for name in ("patterns", "rules", "stocks", "stock_rules", "reserve", "covered", "idle"):
        np.testing.assert_allclose(getattr(a, name).astype(float), getattr(b, name).astype(float), rtol=1e-6, atol=1e-6, err_msg=name)
    later, busy = F.LEADS >= 1, ~a.idle
    for k, rule in enumerate(F.RULES):                                                        # a line that switches follows the very rule that was tested
        np.testing.assert_allclose(a.patterns[list(F.PATTERNS).index(rule)][busy][:, later], a.rules[k][busy][:, later], err_msg=rule)


@pytest.mark.data
def test_weekly_reports_fill_the_months_that_eia_has_not_published(repo):
    p = F.Panel(repo, "DISTILLATE", FeatureBuilder(repo))
    starts = [s for s in FT.origins(p) if p.weeks[s[0]].year == 2024]
    assert len(starts) == 24 and sum(late for _, late, *_ in starts) == 12
    week, _, last, month = starts[0]
    raw = F.forecast_at(p, week, last, month, np.full((6, 4), np.nan))
    line, j = p.lines.index("refinery_production"), int(np.flatnonzero(F.LEADS == -1)[0])
    assert raw.covered[j] == pytest.approx(1.0)
    assert np.ptp(raw.patterns[:, 0, line, j]) == pytest.approx(0)                            # weekly data decide, whatever the pattern
    assert raw.patterns[0, 0, line, j] == pytest.approx(p.x[0, line, month - 1], rel=0.04)    # and they land close to the monthly figure


@pytest.mark.data
def test_a_weekly_line_that_holds_only_part_of_the_monthly_one_is_left_out(repo):
    p = F.Panel(repo, "GASOLINE", FeatureBuilder(repo))
    known = {line: bool(np.isfinite(p.w[0, i]).any()) for i, line in enumerate(p.lines)}
    assert not known["adjustments"] and known["imports"] and known["product_supplied"]         # EIA's weekly adjustment is for finished gasoline only


@pytest.mark.data
@pytest.mark.parametrize("product,when,late", [("JET", "2023-08", True), ("CRUDE", "2024-03", False), ("GASOLINE", "2018-11", True)])
def test_a_past_date_shows_the_forecast_that_was_scored(repo, product, when, late):
    """The balance on screen for a past date, minus what happened, must be the error stored by the backtest."""
    if Registry("forward").names() != ["balance"]:
        pytest.skip("No trained models yet. Run: python -m barrel.forecasting.train")
    stored = Registry("forward").current("balance").params(product)
    p = F.Panel(repo, product, FeatureBuilder(repo))
    o, (week, _, last, month) = next((i, s) for i, s in enumerate(FT.origins(p)) if s[1] == late and f"{p.months[s[3]]:%Y-%m}" == when)
    f = F.forward_balance(repo.view(p.releases[week]), product)
    at = f.leads - F.LEADS[0]
    assert not f.live and f.origin == p.weeks[week] and f.last_month == p.months[last] and list(f.months) == list(p.months[month + f.leads])
    scored, shown = stored["tested_final"][o][..., at].astype(float), f.value - FT._outcomes(p, last, month)[..., at]
    np.testing.assert_allclose(shown, scored, rtol=2e-3, atol=0.5)                            # errors are stored in half precision


# -- a line that EIA has only lately shown on its own -------------------------------------
@pytest.mark.data
def test_the_months_before_a_new_line_are_unknown_and_not_zero(repo):
    """Until December 2021 the supply adjustment held the crude transfers. A zero there would be a made-up figure."""
    for (product, line), first in F.NEW_LINES.items():
        assert repo.get(f"M.{line}.{product}.US").index[0] == first                          # the constant agrees with EIA
        p = F.Panel(repo, product, FeatureBuilder(repo))
        i, start = p.lines.index(line), int(p.months.get_loc(first))
        assert np.isnan(p.x[:, i, :start]).all() and np.isfinite(p.x[:, i, start: p.last + 1]).all()
        assert np.isfinite(np.delete(p.x, i, axis=1)[..., : p.last + 1]).all()                # EIA's balance closes with a zero for every other blank
        none = np.full((6, len(HORIZONS)), np.nan)
        at = lambda day: next(s for s in FT.origins(p) if p.releases[s[0]] >= pd.Timestamp(day, tz="UTC"))
        (w0, _, last0, month0), (w1, _, last1, month1) = at("2021-11-15"), at("2022-04-15")
        assert last0 < start <= last1
        before, after = F.forecast_at(p, w0, last0, month0, none), F.forecast_at(p, w1, last1, month1, none)
        assert before.idle[:, i].all() and (before.patterns[:, :, i, F.LEADS >= 0] == 0).all()                      # no line yet
        assert np.isnan(FT._outcomes(p, last0, month0)[:, i]).all() and np.isfinite(FT._outcomes(p, last1, month1)[:, i, F.LEADS >= 0]).all()
        latest = p.x[:, i, last1][:, None]                                                                         # too few months for any pattern, so the latest one stands in
        assert not after.idle[:, i].any() and np.allclose(after.patterns[:, :, i, F.LEADS >= 0], latest) and np.allclose(after.rules[:, :, i, F.LEADS >= 0], latest)


@pytest.mark.data
def test_a_new_line_is_scored_only_since_it_exists():
    if Registry("forward").names() != ["balance"]:
        pytest.skip("No trained models yet. Run: python -m barrel.forecasting.train")
    bundle = Registry("forward").current("balance")
    m, stored = bundle.table("metrics", filters=[("product", "==", "CRUDE"), ("item", "==", "transfers")]), bundle.params("CRUDE")
    line = [r.id for r in B.MONTHLY["CRUDE"]].index("transfers")
    made = np.isfinite(stored["tested_final"][:, :, line].astype(float)).any(axis=(1, 2))
    first = pd.date_range(F.FIRST_MONTH, periods=int(stored["month"].max()) + 1, freq="ME")[stored["month"][made].min()]
    assert first >= pd.Timestamp("2022-03-31") and set(m["period"]) == {"test"} and (m["rule"] == "last_value").all()
    assert m[m["lead"] >= 1]["cover80"].mean() > 0.6                                         # with made-up zeros in the past it was 46%


def test_the_month_of_a_report_is_the_one_in_washington():
    """A report at 10:30 in Washington is in the afternoon in Greenwich, and midnight in Greenwich is still the day before in Washington."""
    assert not F.is_late(pd.Timestamp("2026-12-23 03:00", tz="UTC")) and F.is_late(pd.Timestamp("2026-12-23 15:30", tz="UTC"))


def test_the_rule_for_stocks_has_its_own_name():
    assert [F.rule_name("average", x) for x in ("exports", "stocks_end", "stock_change")] == ["Five-year average", "Five-year average change", "Five-year average change"]
    assert F.rule_name("last_year", "stocks_end") == F.RULES["last_year"]


def test_past_errors_count_only_once_published():
    month, late = np.repeat(np.arange(100, 140), 2), np.tile([False, True], 40)
    errors = np.arange(80, dtype=float)[:, None, None, None] * np.ones((1, 1, 1, len(F.LEADS)))
    past = F.Past(month, late, errors, errors)
    j = int(np.flatnonzero(F.LEADS == 6)[0])
    seen = past.known(errors, True, 120, j).ravel()
    assert seen.max() == 2 * (114 - 100) + 1                                                  # the forecast made in month 114 for month 120
    assert np.isfinite(past.radius(True, 139, 0.8)).all() and np.isnan(past.radius(True, 110, 0.8)[..., j]).all()


# -- EIA's outlook -----------------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("product,region", [("GASOLINE", "US"), ("DISTILLATE", "US"), ("JET", "US"), ("CRUDE", "US"), ("DISTILLATE", "P1"), ("GASOLINE", "P3")])
def test_outlook_lines_match_the_published_balance(repo, product, region):
    look, v = S.outlook(repo, product, region), B.get_balance(repo, product, region, "M").values["2018":].copy()
    if look.reason:
        pytest.skip(look.reason)
    v[S.NET_IMPORTS] = v["imports"] - v["exports"].fillna(0)
    if product == "CRUDE":
        v["stocks_commercial"] = repo.series("M", "stocks_commercial", "CRUDE", region)
    assert set(look.values) >= set(S.lines_for(product, region))
    for line, series in look.values.items():
        if line != "transfers":
            gap = (series - v[line]).dropna().abs()
            assert len(gap) > 90 and gap.median() < (0.01 if line.startswith("stocks") else 1.0), line


@pytest.mark.data
def test_outlook_is_hidden_before_it_was_issued(repo):
    look = S.outlook(repo.view("2024-05-01"), "DISTILLATE", "US")
    assert not look.values and "not out yet" in look.reason
    assert "no figures" in S.outlook(repo, "JET", "P1").reason
