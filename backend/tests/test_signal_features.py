import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import balances as B
from barrel.analytics import flow_data as D
from barrel.analytics import signal_features as F
from barrel.analytics.seasonality import Spec, seasonal_table

WEEKS = pd.date_range("2012-01-06", "2026-06-26", freq="7D")


@pytest.mark.parametrize("spec", [Spec(), Spec(years=7), Spec(exclude_pandemic=True)])
def test_the_fast_panel_gives_the_reference_statistics(spec):
    """Signals use a whole-array version of ``seasonal_table``. Both must give the same numbers, also around gaps."""
    rng = np.random.default_rng(3)
    frame = pd.DataFrame(rng.normal(100, 8, (len(WEEKS), 4)).round(1), index=WEEKS, columns=list("abcd"))
    frame.loc["2019-03":"2019-05", "b"] = np.nan
    frame.loc[:"2018", "c"] = np.nan
    panel = F.SeasonalPanel(frame, spec)
    percentile, average, robust = panel.percentile(), panel.average(), panel.robust()
    for c in frame:
        t = seasonal_table(frame[c].dropna(), "W", spec)
        assert t["percentile"].notna().sum() > 100
        for name, ours in (("percentile", percentile), ("avg", average), ("robust_z", robust["z"])):
            np.testing.assert_allclose(ours[c].reindex(t.index), t[name], atol=1e-9, err_msg=f"{c} {name}")
    assert percentile["b"]["2019-03":"2019-05"].isna().all()


@pytest.mark.data
@pytest.mark.parametrize("product, region", [("DISTILLATE", "P1"), ("GASOLINE", "P3"), ("JET", "P5"), ("CRUDE", "P3")])
def test_weekly_lines_agree_with_the_balance(repo, product, region):
    ours, balance = F.lines(repo, product, region), B.get_balance(repo, product, region, "W")
    theirs = balance.values.reindex(ours.index)
    if product != "CRUDE":
        np.testing.assert_allclose(ours["outflow"].tail(400), theirs["implied_outflow"].tail(400), atol=0.01)
    stocks = repo.get(F.stock_key(product, region)).reindex(ours.index)
    np.testing.assert_allclose(ours["stocks"].tail(400), stocks.tail(400))


@pytest.mark.data
@pytest.mark.parametrize("product", ["DISTILLATE", "JET", "RESID"])
def test_national_outflow_closes_the_balance(repo, product):
    """Demand plus exports must equal supply less the stock change, or cover would be wrong."""
    d = F.lines(repo, product, "US").loc["2012":]
    implied = d["supply"] - d["stocks"].diff() * 1000 / 7
    assert (d["outflow"] - implied).abs().median() < 2


@pytest.mark.data
def test_receipts_use_only_months_already_published(repo):
    """A week in October 2022 can know July receipts, which EIA published at the end of September, and nothing later. The average is the year's barrels over its days."""
    average = F.receipts_12m(repo, "DISTILLATE", "P1")
    year = repo.series("M", "receipts", "DISTILLATE", "P1")["2021-08":"2022-07"]
    assert average["2022-10-14"] == pytest.approx((year * year.index.days_in_month).sum() / 365)
    past = repo.view("2022-10-20")
    pd.testing.assert_series_equal(F.receipts_12m(past, "DISTILLATE", "P1"), average.loc[:"2022-10-14"])


@pytest.mark.data
@pytest.mark.parametrize("product, region", [("DISTILLATE", "P1"), ("DISTILLATE", "P5"), ("JET", "P1"), ("RESID", "P2")])
def test_the_signals_and_the_flows_screen_average_receipts_alike(repo, product, region):
    """Both show receipts over the latest 12 published months, so a long month counts for more on both."""
    monthly = repo.series("M", "receipts", product, region).dropna()
    assert F.receipts_12m(repo, product, region).iloc[-1] == pytest.approx(D.window_mean(monthly, monthly.index[-1], 12))


def test_every_percentile_follows_one_rule():
    """The share below, with ties counted half. A score added up in two ways is still a tie."""
    from scipy.stats import percentileofscore

    past = np.random.default_rng(2).integers(0, 12, 200) / 4
    values = np.array([-1.0, 0.0, 0.75, 1.3, 2.75, 9.0])
    np.testing.assert_allclose(F.percentile_of(past, values), [percentileofscore(past, v, kind="mean") for v in values])
    assert F.percentile_of([0.3, np.nan], 0.1 + 0.2) == 50 and isinstance(float(F.percentile_of([1, 2], 2)), float)
    assert np.isnan(F.percentile_of([], 1.0)) and np.isnan(F.percentile_of([1.0], np.nan))
    panel = F.SeasonalPanel(pd.DataFrame({"a": np.round(np.random.default_rng(4).normal(size=len(WEEKS)))}, index=WEEKS))
    assert panel.percentile()["a"].iloc[-1] == pytest.approx(F.percentile_of([panel._line[panel._rows[-1] - o, 0] for o in panel._pooled], panel.values[-1, 0]))


def test_a_tie_is_found_however_the_figure_was_added_up():
    """EIA reports whole thousand barrels. The same rise can arrive as 0.632 or as 0.6319999999999997 million. The score of West Coast ULSD on 18 December 2026 missed such a tie."""
    stocks = pd.Series(5000.0 + np.random.default_rng(6).integers(0, 40, len(WEEKS)), index=WEEKS)
    whole, millions = stocks.diff(4), (stocks / 1000).diff(4)
    exact = F.SeasonalPanel(whole.to_frame("a")).percentile()["a"]
    line = lambda s: {p: v for p, v in zip(F._positions(s.index, "W"), s)}
    ties = sum(whole.iloc[i] == line(whole).get(F._positions(WEEKS[[i]], "W")[0] - 52) for i in range(-52, 0))
    assert ties > 0 and (millions.round(12) != millions).any(), "the figures hold ties, and they do not arrive as round numbers"
    pd.testing.assert_series_equal(F.SeasonalPanel(millions.to_frame("a")).percentile()["a"], exact)
    np.testing.assert_allclose(seasonal_table(millions.dropna(), "W")["percentile"], exact.iloc[4:])


def test_names_read_well_inside_a_sentence():
    assert [F.product_name(p) for p in ("DISTILLATE", "ULSD", "JET")] == ["distillate", "ULSD", "jet fuel"]
    assert [F.place(r) for r in ("US", "P1A", "P4", "CUSHING")] == ["the United States", "New England (PADD 1A)", "the Rocky Mountain region (PADD 4)", "Cushing, Oklahoma"]


def test_rounding_keeps_missing_values_missing():
    assert F.rounded([1.26, float("nan"), 3]) == [1.3, None, 3.0]


# --- The cache every signal shares -------------------------------------------
@pytest.fixture
def small(make_repo):
    weeks = pd.date_range("2025-10-03", "2026-06-26", freq="7D")
    return make_repo({("W", "stocks_end", "DISTILLATE", "US"): pd.Series(100.0, index=weeks)})


def test_requests_that_arrive_together_share_one_calculation(small):
    runs = []

    def slow():
        runs.append(1)
        time.sleep(0.05)
        return object()

    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda _: F.cached(small, ("slow",), slow), range(4)))
    assert len(runs) == 1 and len({id(a) for a in answers}) == 1


def test_only_the_latest_points_in_time_stay_in_memory(small):
    F.cached(small, ("answer",), lambda: "live")
    for month in range(1, 7):
        assert F.cached(small.view(f"2026-0{month}-20"), ("answer",), lambda: month) == month
    views = small.worked_out("signals")
    assert len(views) == F.PAST_VIEWS + 1 and [v.month for v in views if v is not None] == [*range(7 - F.PAST_VIEWS, 7)]
    assert F.cached(small, ("answer",), lambda: "again") == "live", "the live dataset is never dropped"
    assert F.cached(small.view("2026-01-20"), ("answer",), lambda: "rebuilt") == "rebuilt"


# --- Views of the past --------------------------------------------------------
def test_a_view_from_before_the_data_is_refused_in_words(make_repo):
    old = make_repo({("W", "stocks_end", "DISTILLATE", "US"): pd.Series(100.0, index=pd.date_range("1995-01-06", "2001-12-28", freq="7D"))})
    with pytest.raises(LookupError, match="need weekly data from 2003 onwards. This view ends on 28 December 2001"):
        F.weekly_index(old)


def test_a_past_view_is_told_that_a_test_used_later_weeks(small):
    assert "weeks up to 26 June 2026, after the date you chose" in F.hindsight(small.view("2026-02-20"), "2026-06-26")
    assert F.hindsight(small, "2026-06-26") == F.hindsight(small.view("2026-02-20"), "2025-12-26") == F.hindsight(small.view("2026-02-20"), None) == ""


def test_stored_models_are_due_each_january_and_overdue_after_it(make_repo):
    until = lambda end: make_repo({("W", "stocks_end", "DISTILLATE", "US"): pd.Series(100.0, index=pd.date_range("2025-10-03", end, freq="7D"))})
    age = lambda end, to="2025-12-19", **more: F.training_age(until(end), "2025-12-29T18:00:00+00:00", to, **more)
    fresh, due, late = age("2025-12-26"), age("2026-01-02"), age("2026-02-06")
    assert (fresh["state"], due["state"], late["state"]) == ("up to date", "due", "overdue") and age("2027-01-08")["state"] == "overdue"
    assert fresh["note"] == "Fitted on 29 December 2025 with weeks up to 19 December 2025. The next fit is due in January 2026."
    assert "2026 has begun, and the models have not learned from the end of 2025. Run .\\train.ps1 -Only signals." in due["note"] and "was due in January 2026" in late["note"]
    assert "the test has not seen" in age("2026-01-02", fitted=False)["note"] and age("2026-06-26", to="2026-01-02")["state"] == "up to date"
    # A regime model stops at the end of the year before, whatever the newest week was when it was fitted.
    regime = lambda end: age(end, learned_to="2024-12-27")
    assert regime("2025-12-26")["state"] == "up to date" and regime("2025-12-26")["trained_to"] == "2024-12-27" and "with weeks up to 27 December 2024. The next fit is due in January 2026." in regime("2025-12-26")["note"]
    assert regime("2026-01-02")["state"] == "due" and "the models have not learned from 2025. Run" in regime("2026-01-02")["note"] and regime("2026-02-06")["state"] == "overdue"
    assert F.training_age(until("2026-03-06").view("2025-12-20"), "2026-03-09T18:00:00+00:00", "2026-03-06")["note"] == "Fitted on 9 March 2026 with weeks up to 6 March 2026."


def test_a_calculation_that_failed_runs_again(small):
    def fail():
        raise LookupError("no data yet")

    for _ in range(2):
        with pytest.raises(LookupError):
            F.cached(small, ("late",), fail)
    assert F.cached(small, ("late",), lambda: 3) == 3
