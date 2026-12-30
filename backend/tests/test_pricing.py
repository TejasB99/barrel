"""Prices and spreads: units, arithmetic, context and warnings."""

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import pricing as P
from barrel.core.units import convert_price


def days(n, end="2026-12-22"):
    return pd.bdate_range(end=end, periods=n)


def spot(price_id):
    """The four parts of a price key, for ``make_repo``."""
    return tuple(P.PRICES[price_id].key.split(".", 3))


@pytest.fixture
def market(make_repo):
    """Build a repo from ``{price id: Series}``."""
    return lambda **prices: make_repo({spot(k): s for k, s in prices.items()})


def test_units_convert_exactly():
    assert convert_price(2.315, "$/gal", "$/bbl") == pytest.approx(97.23, abs=1e-12)
    assert convert_price(2.315, "$/gal", "c/gal") == pytest.approx(231.5, abs=1e-12)
    assert convert_price(convert_price(56.78, "$/bbl", "c/gal"), "c/gal", "$/bbl") == pytest.approx(56.78, abs=1e-12)
    with pytest.raises(ValueError, match="Unknown price unit"):
        convert_price(1, "$/tonne", "$/bbl")


def test_cracks_match_a_hand_calculation(market):
    i = days(3)
    repo = market(WTI=pd.Series([70.0, 70, 80], i), GASOLINE_USGC=pd.Series([2.0, 2.1, 2.2], i), ULSD_USGC=pd.Series([2.5, 2.4, 2.3], i))
    assert P.spread(repo, "CRACK_GASOLINE_USGC_WTI").tolist() == pytest.approx([2.0 * 42 - 70, 2.1 * 42 - 70, 2.2 * 42 - 80])
    assert P.spread(repo, "CRACK_321_USGC_WTI").iloc[0] == pytest.approx((2 * 84 + 105) / 3 - 70)
    assert P.spread(repo, "CRACK_532_USGC_WTI").iloc[0] == pytest.approx((3 * 84 + 2 * 105) / 5 - 70)


def test_every_spread_buys_and_sells_the_same_volume():
    for d in P.SPREADS.values():
        assert sum(w for _, w in d.legs) == pytest.approx(0), d.id
        assert {p for p, _ in d.legs} <= set(P.PRICES), d.id


def test_a_spread_exists_only_when_both_prices_do(market):
    i = days(5)
    nyh = pd.Series([3.0, 3.1, 3.2, 3.3, 3.4], i)
    gulf = pd.Series([2.9, 3.0, 3.1, 3.2, 3.3], i).drop(i[2])              # a holiday on the Gulf Coast
    s = P.spread(market(ULSD_NYH=nyh, ULSD_USGC=gulf), "ULSD_NYH_USGC")
    assert i[2] not in s.index and s.tolist() == pytest.approx([10.0] * 4)


def test_weekly_average_is_dated_friday_and_skips_the_week_in_progress():
    s = pd.Series([1.0, 2, 3, 4, 5, 10, 20], pd.bdate_range("2026-12-07", periods=7))      # Monday to the Tuesday of the next week
    w = P.weekly(s)
    assert w.index.tolist() == [pd.Timestamp("2026-12-11")] and w.iloc[0] == 3
    assert P.weekly(s.iloc[:0]).empty


def test_percentile_counts_ties_as_half_and_needs_history():
    assert P.percentile_of(np.arange(200), 100) == pytest.approx(50.25)
    assert P.percentile_of(np.arange(50), 10) is None


def test_context_looks_back_only(market):
    s = pd.Series(np.arange(1500.0), days(1500))
    c = P.context(s)
    assert c["value"] == 1499 and c["change"] == 1 and c["change_5"] == 5 and c["percentile_all"] == 100
    assert P.context(s.iloc[:-1])["value"] == 1498                          # dropping the last day changes only what is shown last
    assert c["year_ago"] == s[s.index <= s.index[-1] - pd.DateOffset(years=1)].iloc[-1]


def test_volatility_ignores_moves_through_zero():
    v = np.tile([100.0, 101.0], 60)
    s = pd.Series(v, days(120))
    expected = np.std(np.tile([np.log(1.01), -np.log(1.01)], 30), ddof=1) * np.sqrt(252) * 100
    assert P.realised_volatility(s).iloc[-1] == pytest.approx(expected, rel=1e-6)
    s.iloc[-10] = -37.0                                                     # as WTI on 20 April 2020
    assert np.isfinite(P.realised_volatility(s).iloc[-1])


def test_correlation_is_one_when_both_sides_move_together(market):
    move = np.cumsum(np.random.default_rng(1).normal(size=100))
    repo = market(WTI=pd.Series(80 + move, days(100)), BRENT=pd.Series(85 + 2 * move, days(100)))
    c = P.rolling_correlation(repo, "WTI_BRENT")
    assert c.iloc[-1] == pytest.approx(1) and P.rolling_correlation(repo, "WTI_BRENT", last=90).iloc[-1] == pytest.approx(c.iloc[-1])


def test_a_fixed_differential_is_flagged_only_if_prices_moved(market):
    i, rng = days(600), np.random.default_rng(2)
    gulf = pd.Series(2 + np.cumsum(rng.normal(0, 0.01, 600)), i).round(3)
    gap = pd.Series(rng.normal(0.1, 0.02, 600), i).round(3)
    gap.iloc[-7:] = -0.2
    repo = market(GASOLINE_USGC=gulf, GASOLINE_NYH=gulf + gap)
    kinds = [f.kind for f in P.spread_flags(repo, "GASOLINE_NYH_USGC", P.spread(repo, "GASOLINE_NYH_USGC"))]
    assert "fixed" in kinds
    linked = [f.text for f in P.price_flags(repo, "GASOLINE_NYH", i[-1]) if f.kind == "linked"]
    assert len(linked) == 1 and "exactly −20.0 c/gal for 7 trading days" in linked[0]      # both prices carry the warning too
    gulf.iloc[-7:] = gulf.iloc[-8]
    still = market(GASOLINE_USGC=gulf, GASOLINE_NYH=gulf + gap)
    assert "fixed" not in [f.kind for f in P.spread_flags(still, "GASOLINE_NYH_USGC", P.spread(still, "GASOLINE_NYH_USGC"))]


def test_an_unusual_move_and_an_old_price_are_flagged(market):
    i = days(900)
    s = pd.Series(3 + np.random.default_rng(3).normal(0, 0.01, 900), i).round(3)
    s.iloc[-1] += 0.5
    repo = market(DIESEL_LA=s)
    assert "unusual" in {f.kind for f in P.price_flags(repo, "DIESEL_LA", i[-1])}
    assert "old" in {f.kind for f in P.price_flags(repo, "DIESEL_LA", i[-1] + pd.Timedelta(days=30))}


def test_warnings_describe_the_day_asked_for(market):
    i, rng = days(600), np.random.default_rng(2)
    gulf = pd.Series(2 + np.cumsum(rng.normal(0, 0.01, 600)), i).round(3)
    gap = pd.Series(rng.normal(0.1, 0.02, 600), i).round(3)
    gap.iloc[-7:] = -0.2                                                    # the gap froze seven days ago
    repo = market(GASOLINE_USGC=gulf, GASOLINE_NYH=gulf + gap)
    kinds = lambda day: {f.kind for f in P.price_flags(repo, "GASOLINE_NYH", day, until=day)}
    assert "linked" in kinds(i[-1]) and "linked" not in kinds(i[-20])
    assert P.price_flags(repo, "GASOLINE_NYH", i[0], until=i[0] - pd.Timedelta(days=30)) == []


def test_a_spread_that_has_stopped_is_flagged(market):
    i = days(300)
    repo = market(ULSD_NYH=pd.Series(np.linspace(3, 4, 300), i), ULSD_USGC=pd.Series(np.linspace(2.9, 3.5, 300), i))
    kinds = lambda newest: [f.kind for f in P.spread_flags(repo, "ULSD_NYH_USGC", P.spread(repo, "ULSD_NYH_USGC"), newest)]
    assert "old" in kinds(i[-1] + pd.Timedelta(days=30)) and "old" not in kinds(i[-1]) and "old" not in kinds(None)


def test_only_products_that_owe_renewable_credits_are_said_to_carry_them():
    """The Renewable Fuel Standard covers gasoline and transport diesel. Jet fuel and heating oil owe nothing."""
    carries = "Product prices include the cost of renewable fuel credits"
    for s in P.SPREADS.values():
        if s.group in {"crack", "margin"}:
            assert (carries in s.note) == all(P.PRICES[p].product in {"GASOLINE", "ULSD"} for p, w in s.legs if w > 0), s.id
    assert "no renewable fuel credits (RINs) on jet fuel" in P.SPREADS["CRACK_JET_USGC_WTI"].note
    assert "not on jet fuel" in P.SPREADS["REGRADE_USGC"].note and "not on heating oil" in P.SPREADS["HEATING_OIL_ULSD_NYH"].note


def test_requests_for_the_same_date_share_their_work(market, monkeypatch):
    """Every request for a past date builds a new view. The prices behind it must not be read again each time."""
    repo = market(WTI=pd.Series(np.linspace(70, 80, 300), days(300)))
    first = P.price(repo.view("2026-11-02"), "WTI")
    monkeypatch.setattr(type(repo), "get", lambda *a, **k: pytest.fail("The price was read a second time."))
    assert P.price(repo.view("2026-11-02"), "WTI") is first and first.index[-1] < pd.Timestamp("2026-11-02")


def test_a_note_about_one_day_needs_that_day_on_screen():
    """In March 2020 nobody knew that WTI would fall below zero, and in 2026 the day is no longer among the five years on screen."""
    note = lambda price, last: P.note_on(P.PRICES[price], pd.Timestamp(last))
    assert [bool(note("WTI", d)) for d in ("2020-04-17", "2020-04-20", "2025-04-17", "2026-12-22")] == [False, True, True, False]
    assert note("BRENT", "1990-01-02") == P.PRICES["BRENT"].note != ""


def test_unknown_ids_are_refused():
    with pytest.raises(LookupError, match="no price or spread"):
        P.definition("UNOBTAINIUM")


@pytest.mark.data
def test_every_price_and_spread_works_on_the_real_data(repo):
    newest = max(P.price(repo, i).index[-1] for i in P.PRICES)
    for i in P.PRICES:
        row = P.price_row(repo, i, newest)
        assert row["context"]["value"] == P.price(repo, i).iloc[-1] and row["volatility"] > 0
        assert 0 <= row["context"]["percentile_5y"] <= 100
    for i, d in P.SPREADS.items():
        s = P.spread(repo, i)
        legs = [w * P.price(repo, p, "$/bbl") for p, w in d.legs]
        assert convert_price(s.iloc[-1], d.unit, "$/bbl") == pytest.approx(sum(x[s.index[-1]] for x in legs))


@pytest.mark.data
def test_the_price_below_zero_is_kept(repo):
    assert P.price(repo, "WTI")["2020-04-20"] < 0


@pytest.mark.data
def test_weekly_averages_agree_with_eia(repo):
    key = "W.price_spot.ULSD.NYH"
    if not repo.has(key):
        pytest.skip("EIA's own weekly average is not in this dataset.")
    ours, theirs = P.weekly(P.price(repo, "ULSD_NYH")), repo.get(key)
    gap = (ours - theirs).dropna().abs()
    assert len(gap) > 500 and (gap < 0.006).mean() > 0.97                   # $/gal; the rest are weeks where EIA's daily file lacks a day


@pytest.mark.data
def test_futures_stop_in_april_2024(repo):
    now, then = P.futures(repo), P.futures(repo.view("2022-06-15"))
    assert not now.available and now.last_date == "2024-04-05" and "5 April 2024" in now.reason and not now.curves
    assert then.available and then.last_date <= "2022-06-15" and [x["contract"] for x in then.curves["WTI"]] == [1, 2, 3, 4]


@pytest.mark.data
def test_a_past_view_hides_later_prices(repo):
    view = repo.view("2020-03-02")
    s = P.price(view, "WTI")
    assert s.index[-1] < pd.Timestamp("2020-03-02") and s.equals(P.price(repo, "WTI")[: s.index[-1]])
