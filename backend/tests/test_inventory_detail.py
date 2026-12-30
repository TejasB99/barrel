"""Pace, builds and draws, the same week in earlier years, and regions on one scale."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import balances as B
from barrel.analytics import inventory as I
from barrel.analytics.seasonality import Spec, seasonal_table
from barrel.api.main import create_app


def weekly(values, end="2026-12-18") -> pd.Series:
    return pd.Series(np.asarray(values, dtype=float), pd.date_range(end=end, periods=len(values), freq="7D"))


def monthly(values, end="2026-09-30") -> pd.Series:
    return pd.Series(np.asarray(values, dtype=float), pd.date_range(end=end, periods=len(values), freq="ME"))


def flat_then(change: float, weeks: int, level: float = 20.0, years: int = 12) -> pd.Series:
    """Constant stocks for years, then a steady change at the end."""
    s = weekly(np.full(52 * years, level))
    s.iloc[-weeks:] = level + change * np.arange(1, weeks + 1)
    return s


def test_pace_is_in_thousand_barrels_a_day():
    r = I.reading(flat_then(-0.7, 6))
    assert r.pace == pytest.approx(-100)            # 0.7 MMbbl a week is 100 kb/d
    assert r.normal_pace == pytest.approx(0)
    assert r.cumulative_deviation == pytest.approx(-4.2)
    assert r.streak == -6


def test_a_gap_in_the_data_is_not_a_weekly_change():
    s = flat_then(0, 1)
    s.iloc[-3:] += 5
    holed = s.drop(s.index[-3])
    t = I.weekly_changes(holed)
    assert np.isnan(t.change.iloc[-2]), "two weeks of change must not be shown as one"
    assert t.change.iloc[-1] == 0


def test_weeks_to_the_five_year_low():
    # Falls one a week from 20. The low of the last five years is 17 in every week.
    s = weekly(np.tile(np.r_[np.full(51, 20.0), 20.0], 12))
    for year in range(2021, 2026):
        s[s.index.year == year] = 17.0
    s.iloc[-6:] = [25, 24, 23, 22, 21, 20]
    r = I.reading(s)
    assert r.pace == pytest.approx(-1000 / 7)
    assert r.weeks_to_low == 3
    assert "not a forecast" in r.low_note
    rising = I.reading(flat_then(0.5, 6))
    assert rising.weeks_to_low is None and "not falling" in rising.low_note


def test_the_low_belongs_to_the_years_chosen():
    # 2022 was the only low year. Five years look back to it, three do not.
    s = weekly(np.full(52 * 12, 20.0))
    s[s.index.year == 2022] = 15.0
    s.iloc[-5:] = [20, 19.5, 19, 18.5, 18]
    five, three = I.reading(s), I.reading(s, spec=Spec(years=3))
    assert (five.low.days, five.low.level, five.low.date) == (42, 15.0, s.index[-1] + pd.Timedelta(days=42))
    assert three.low.days == 0 and "three-year low" in three.low_note


def test_a_month_is_read_like_four_weeks():
    s = monthly(np.full(12 * 12, 20.0))
    s.iloc[-3:] = [19.0, 18.5, 17.0]
    r = I.reading(s, freq="M")
    assert r.pace == pytest.approx(-50)                 # 1.5 MMbbl over the 30 days of September
    assert r.normal_pace == pytest.approx(0) and r.streak == -3 and r.cumulative_deviation == pytest.approx(-3)
    assert [(m.periods, round(m.change, 6)) for m in r.moves] == [(1, -1.5), (3, -3), (6, -3), (12, -3)]
    assert [(x.periods, f"{x.date:%Y-%m-%d}", x.value) for x in r.levels] == [(0, "2026-09-30", 17), (1, "2026-08-31", 18.5), (3, "2026-06-30", 20), (12, "2025-09-30", 20)]


def test_a_missing_month_is_not_a_monthly_change():
    s = monthly(np.arange(150.0)).drop(pd.Timestamp("2026-07-31"))
    t = I.changes(s, "M")
    assert np.isnan(t.change["2026-08-31"]) and t.change["2026-09-30"] == 1


def test_extreme_names_the_last_year_that_was_lower():
    s = weekly(np.full(52 * 12, 20.0))
    s[s.index.year == 2019] = 10.0
    s.iloc[-1] = 12.0
    assert I.reading(s).extreme == I.Extreme("low", 2019, 2015)
    s.iloc[-1] = 8.0
    assert I.reading(s).extreme == I.Extreme("low", None, 2015)
    s.iloc[-1] = 25.0
    assert I.reading(s).extreme == I.Extreme("high", None, 2015)


def test_a_new_series_has_a_level_but_no_verdict():
    r = I.reading(weekly([20.0, 21.0]))
    assert (r.levels[0].value, r.levels[0].percentile, r.streak, r.pace, r.shift, r.extreme) == (21.0, None, 1, None, None, None)
    assert "too few earlier years" in r.low_note


def test_largest_draw_on_record_ranks_at_zero():
    noise = weekly(np.tile([20.0, 20.5], 312))
    noise.iloc[-1] = noise.iloc[-2] - 5
    r = I.reading(noise)
    assert r.change_percentile == 0 and r.change_years >= 10


def test_normal_shift_compares_full_five_year_blocks():
    s = weekly(np.full(52 * 13, 40.0))
    s[s.index.year >= 2021] = 30.0
    assert I.reading(s).normal_shift_pct == pytest.approx(-25)


def test_a_shift_of_normal_leaves_out_the_pandemic_when_normal_does():
    """Stocks with a season fell by a quarter after 2020, and in 2020 the pandemic filled every tank. Left out, neither the glut nor the season is a shift."""
    s = weekly(np.zeros(52 * 13))
    s[:] = (100 + 20 * np.sin(2 * np.pi * np.minimum(s.index.dayofyear, 364) / 364)) * np.where(s.index.year >= 2021, 0.75, 1.0)
    s["2020-03-13":"2020-12-31"] += 80
    kept, left_out = I.reading(s).shift, I.reading(s, spec=Spec(exclude_pandemic=True)).shift
    assert left_out.pct == pytest.approx(-25, abs=0.3) and abs(kept.pct + 25) > 5
    # The same week falls on other days in other years, and in December this season moves by a third of a point a day.
    assert left_out.against_earlier_pct == pytest.approx(-25, abs=1.5) and kept.against_earlier_pct < -30


def test_the_years_behind_an_average_add_up_to_it():
    """Also at the end of a year in which two weeks share the last place, and without the years that normal leaves out."""
    s = weekly(20 + np.random.default_rng(5).normal(0, 1, 52 * 14).cumsum() * 0.1, end="2022-12-30")
    for spec in (Spec(), Spec(years=10), Spec(exclude_pandemic=True)):
        behind = I.behind_average(s, spec)
        assert np.mean([y.value for y in behind]) == pytest.approx(seasonal_table(s, spec=spec).avg.iloc[-1])
    five = {y.year: y for y in I.behind_average(s)}
    assert [*five] == [2021, 2020, 2019, 2018, 2017] and [d.day for d in five[2021].days] == [24, 31] and len(five[2019].days) == 1
    assert 2020 not in {y.year for y in I.behind_average(s, Spec(exclude_pandemic=True))}
    month = monthly(np.arange(12 * 8, dtype=float))
    assert [y.value for y in I.behind_average(month, freq="M")] == [month.iloc[-1 - 12 * k] for k in range(1, 6)]


def restated_series(step=5.0) -> tuple[pd.Series, pd.Series]:
    """Sixteen years in which stocks rise by 1 each spring month and fall by 1 each autumn month. From January 2018 EIA counts more."""
    level = monthly(np.zeros(16 * 12))
    moves = pd.Series(np.where(level.index.month <= 6, 1.0, -1.0), index=level.index)
    level = 100 + moves.cumsum() + step * (level.index >= "2018-01-31")
    return level, (1000 * moves / level.index.days_in_month).round()          # EIA publishes whole kb/d


def test_a_step_that_eia_did_not_publish_as_a_change_is_no_build():
    level, published = restated_series()
    (found,) = I.restatements(level, published)
    assert found.date == pd.Timestamp("2018-01-31") and found.size == pytest.approx(5, abs=0.02)
    assert I.changes(level, "M").change["2018-01-31"] == pytest.approx(6)
    t = I.changes(level, "M", restated=(found,))
    assert np.isnan(t.change["2018-01-31"]) and t.change.drop(found.date).equals(I.changes(level, "M").change.drop(found.date))
    # The usual change for January no longer holds the step.
    assert t.normal["2020-01-31"] == pytest.approx(1) and I.changes(level, "M").normal["2020-01-31"] == pytest.approx(2)


def test_rounded_changes_and_small_corrections_are_not_restatements():
    level, published = restated_series(step=0.0)
    assert I.restatements(level, published) == ()
    assert I.restatements(level + 0.9 * (level.index >= "2018-01-31"), published) == ()                  # under 1% of the level
    assert I.restatements(level, published.iloc[:0]) == () and I.restatements(level.iloc[:0], published) == ()


def test_the_lowest_since_holds_on_both_bases():
    level = monthly(np.full(16 * 12, 100.0))
    level["2014-09-30"], level["2026-09-30"] = 98, 99
    published = 1000 * level.diff() / level.index.days_in_month
    level -= 5 * (level.index >= "2018-01-31")                            # EIA stops counting 5 MMbbl, so 94 now is more oil than 98 was in 2014
    restated = I.restatements(level, published)
    assert [r.size for r in restated] == pytest.approx([-5])
    assert I.reading(level, freq="M").extreme.since is None               # no published September was lower
    assert I.reading(level, freq="M", restated=restated).extreme.since == 2014


def test_nothing_is_said_about_what_followed_across_a_restatement():
    level, published = restated_series()
    restated = I.restatements(level, published)
    t = I.same_week(level, pd.Timestamp("2025-12-31"), 15, Spec(), "M", restated).set_index("year")
    assert np.isnan(t.after_4[2017]) and np.isnan(t.after_8[2017]) and t.after_4[2018] == pytest.approx(1)


def test_same_week_shows_what_followed_but_never_the_future_of_a_view():
    s = weekly(np.arange(52 * 8, dtype=float))
    when = s.index[-30]
    seen = I.same_week(s, when)
    assert seen.after_4.iloc[0] == 4                 # full data: what followed is known
    blind = I.same_week(s[s.index <= when], when)
    assert np.isnan(blind.after_4.iloc[0])
    earlier = seen.merge(blind, on="year", suffixes=("", "_blind")).iloc[1:]
    pd.testing.assert_series_equal(earlier.after_4, earlier.after_4_blind, check_names=False)


def test_same_week_marks_the_years_left_out():
    t = I.same_week(weekly(np.arange(52 * 12, dtype=float)), spec=Spec(exclude_pandemic=True)).set_index("year")
    assert t.index[t.left_out].tolist() == [2020]
    assert not I.same_week(weekly(np.arange(52 * 12, dtype=float))).left_out.any()


def test_later_data_never_changes_a_past_reading():
    rng = np.random.default_rng(3)
    s = weekly(20 + rng.normal(0, 1, 52 * 14).cumsum() * 0.1)
    when = s.index[-80]
    corrupted = s.copy()
    corrupted[corrupted.index > when] = 999.0
    assert I.reading(s, when) == I.reading(corrupted, when)
    month = monthly(20 + rng.normal(0, 1, 12 * 14).cumsum() * 0.1)
    changed = month.copy()
    changed.iloc[-20:] = 999.0
    assert I.reading(month, month.index[-21], freq="M") == I.reading(changed, month.index[-21], freq="M")


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


@pytest.mark.data
@pytest.mark.parametrize("product", ["DISTILLATE", "GASOLINE", "CRUDE"])
def test_every_view_of_a_region_shows_the_same_number(client, repo, product):
    """The map, the heatmap over time, the comparison and the reading must never disagree."""
    regions = {r["id"]: r["stocks"] for r in client.get("/api/regions", params={"product": product}).json()["regions"] if r["stocks"]}
    timeline = {r["id"]: r["values"][-1] for r in client.get("/api/inventory/timeline", params={"product": product}).json()["rows"]}
    compare = {r["id"]: [v for v in r["current"] if v is not None][-1] for r in client.get("/api/inventory/compare", params={"product": product}).json()["regions"]}
    for region, stats in regions.items():
        s = repo.get(f"W.{'stocks_commercial' if product == 'CRUDE' else 'stocks_end'}.{product}.{region}")
        own = 100 * (s.iloc[-1] / seasonal_table(s).avg.iloc[-1] - 1)
        assert stats["deviation_pct"] == pytest.approx(own)
        assert timeline[region] == pytest.approx(own)
        assert compare[region] == pytest.approx(own)
        reading = client.get("/api/inventory/reading", params={"product": product, "region": region}).json()
        assert reading["stocks"]["deviation_pct"] == pytest.approx(own)


@pytest.mark.data
def test_crude_comparisons_leave_out_the_strategic_reserve(client, repo):
    """The reserve was drawn down in 2022 by policy. Including it would make normal stocks look low."""
    us = next(r for r in client.get("/api/regions", params={"product": "CRUDE"}).json()["regions"] if r["id"] == "US")["stocks"]
    assert us["ref"].startswith("series:W.stocks_commercial.CRUDE.US@")
    padds = sum(repo.get(f"W.stocks_commercial.CRUDE.P{i}").iloc[-1] for i in range(1, 6))
    assert us["value"] == pytest.approx(padds, abs=0.01)
    balance = client.get("/api/balance", params={"product": "CRUDE", "region": "US", "freq": "W"}).json()
    closing = next(r for r in balance["rows"] if r["id"] == "stocks_end")["values"][-1]
    assert closing == pytest.approx(us["value"] + repo.get("W.stocks_spr.CRUDE.US").iloc[-1], abs=0.01), "the balance still counts every barrel"


@pytest.mark.data
@pytest.mark.parametrize(("region", "freq"), [("US", "W"), ("US", "M"), ("P3", "M")])
def test_all_petroleum_is_also_compared_without_the_strategic_reserve(client, repo, region, freq):
    r = client.get("/api/inventory/reading", params={"product": "TOTAL", "region": region, "freq": freq}).json()
    at, rest = pd.Timestamp(r["at"]), r["without_reserve"]
    total, reserve = repo.get(f"{freq}.stocks_end.TOTAL.{region}"), repo.get(f"{freq}.stocks_spr.CRUDE.{region}")
    assert rest["reserve"] == reserve[at] > 0 and rest["value"] == pytest.approx(total[at] - reserve[at])
    assert rest["deviation_pct"] == pytest.approx(seasonal_table((total - reserve).dropna(), freq).deviation_pct[at])
    assert rest["reserve_ref"] == f"series:{freq}.stocks_spr.CRUDE.{region}@{r['at']}"


@pytest.mark.data
@pytest.mark.parametrize(("product", "region"), [("CRUDE", "US"), ("DISTILLATE", "P3"), ("TOTAL", "P1")])
def test_figures_that_never_held_the_reserve_do_not_mention_it(client, product, region):
    assert client.get("/api/inventory/reading", params={"product": product, "region": region, "freq": "M"}).json()["without_reserve"] is None


@pytest.mark.data
@pytest.mark.parametrize(("region", "freq"), [("US", "W"), ("US", "M"), ("P3", "M")])
def test_crude_with_the_reserve_is_the_figure_of_the_balance(client, region, freq):
    """The strip above every screen counts the reserve, and this screen does not. The reading names both, so neither looks wrong."""
    q = {"product": "CRUDE", "region": region, "freq": freq}
    r = client.get("/api/inventory/reading", params=q).json()
    closing = next(x for x in client.get("/api/balance", params={**q, "periods": 1}).json()["rows"] if x["id"] == "stocks_end")
    assert r["with_reserve"]["value"] == pytest.approx(closing["values"][-1]) and r["with_reserve"]["value"] > r["stocks"]["value"]
    assert r["with_reserve"]["deviation_pct"] == pytest.approx(100 * closing["summary"]["vs_avg"] / closing["summary"]["avg"])
    assert client.get("/api/lineage", params={"ref": r["with_reserve"]["ref"]}).status_code == 200


@pytest.mark.data
@pytest.mark.parametrize("freq", ["W", "M"])
def test_the_crude_reading_names_cushing(client, repo, freq):
    """The morning brief sends readers here for the figure of Cushing."""
    s = repo.get("W.stocks_commercial.CRUDE.CUSHING" if freq == "W" else "M.stocks_end.CRUDE.CUSHING")
    ask = lambda region, **q: client.get("/api/inventory/reading", params={"product": "CRUDE", "region": region, "freq": freq, **q}).json()
    for region in ("US", "P2"):
        hub = ask(region)["cushing"]
        assert hub["value"] == s.iloc[-1] and hub["deviation_pct"] == pytest.approx(seasonal_table(s, freq).deviation_pct.iloc[-1])
        assert client.get("/api/lineage", params={"ref": hub["ref"]}).status_code == 200
    assert ask("P3")["cushing"] is None and ask("P2", at="2003-06-30")["cushing"] is None


@pytest.mark.data
@pytest.mark.parametrize("freq", ["W", "M"])
def test_cushing_stands_under_the_midwest_and_only_for_crude(client, repo, freq):
    rows = client.get("/api/inventory/timeline", params={"product": "CRUDE", "freq": freq}).json()["rows"]
    ids, hub = [r["id"] for r in rows], next(r for r in rows if r["id"] == "CUSHING")
    s = repo.get(hub["key"])
    assert ids[ids.index("P2") + 1] == "CUSHING" and hub["levels"][-1] == s.iloc[-1]
    assert hub["values"][-1] == pytest.approx(seasonal_table(s, freq).deviation_pct.iloc[-1])
    assert "CUSHING" not in [r["id"] for r in client.get("/api/inventory/timeline", params={"product": "DISTILLATE", "freq": freq}).json()["rows"]]


@pytest.mark.data
@pytest.mark.parametrize(("product", "region"), [("CRUDE", "P1"), ("CRUDE", "P2"), ("DISTILLATE", "US"), ("TOTAL", "US")])
def test_only_crude_that_shares_a_region_with_the_reserve_names_it(client, product, region):
    assert client.get("/api/inventory/reading", params={"product": product, "region": region, "freq": "M"}).json()["with_reserve"] is None


@pytest.mark.data
def test_monthly_crude_shows_that_eia_changed_what_it_counts(client, repo):
    q = {"product": "CRUDE", "region": "US", "freq": "M"}
    r = client.get("/api/inventory/reading", params=q).json()
    since_1990 = [x for x in r["restated"] if x["date"] > "1990"]
    assert [x["date"] for x in since_1990] == ["2005-01-31"] and since_1990[0]["size"] == pytest.approx(-16.4, abs=0.1)
    january = client.get("/api/inventory/changes", params={**q, "at": "2005-06-30"}).json()["season"]["change"]
    published = repo.get("M.stock_change.CRUDE.US")
    assert january[0] is None and january[2] is not None and published["2005-01-31"] > 0             # EIA published a build
    assert client.get("/api/inventory/reading", params={**q, "freq": "W"}).json()["restated"] == []


@pytest.mark.data
def test_changes_are_differences_of_published_levels(client, repo):
    body = client.get("/api/inventory/changes", params={"product": "JET", "region": "P3", "periods": 52}).json()
    s = repo.get("W.stocks_end.JET.P3").tail(53)
    assert body["change"] == pytest.approx(s.diff().iloc[1:].tolist())


@pytest.mark.data
@pytest.mark.parametrize("freq", ["W", "M"])
def test_builds_line_up_with_the_seasonal_chart(client, freq):
    """Both are drawn on one axis, so they must be about the same year, the same slots and the same weeks."""
    q = {"at": "2024-03-31", "years": 5}
    chart = client.get("/api/seasonal", params={"key": f"{freq}.stocks_end.DISTILLATE.P1", **q}).json()
    season = client.get("/api/inventory/changes", params={"product": "DISTILLATE", "region": "P1", "freq": freq, **q}).json()["season"]
    assert (season["year"], season["dates"], len(season["change"])) == (2024, chart["dates"], len(chart["current"]))
    reported = [i for i, v in enumerate(chart["current"]) if v is not None]
    assert reported == [i for i, v in enumerate(season["change"]) if v is not None]
    for i in reported[1:]:
        assert season["change"][i] == pytest.approx(chart["current"][i] - chart["current"][i - 1], abs=1e-3)
    assert all(v is not None for v in season["normal"]), "the usual change is known for weeks to come"


@pytest.mark.data
@pytest.mark.parametrize("at", ["2021-12-31", "2022-12-30", "2026-12-18"])
def test_the_chart_and_the_reading_agree_at_the_end_of_a_year(client, at):
    """2021 had 53 Fridays. The chart of it ends with the last one, and the years listed behind a later average add up to it."""
    q = {"product": "GASOLINE", "region": "US", "freq": "W", "at": at}
    r, moves = client.get("/api/inventory/reading", params=q).json(), client.get("/api/inventory/changes", params=q).json()["season"]
    chart = client.get("/api/seasonal", params={"key": "W.stocks_end.GASOLINE.US", "at": at}).json()
    last = max(i for i, v in enumerate(chart["current"]) if v is not None)
    assert chart["current"][last] == pytest.approx(r["stocks"]["value"], abs=1e-4)
    assert moves["change"][last] == pytest.approx(r["moves"][0]["change"], abs=1e-3)
    assert np.mean([y["value"] for y in r["compared"]]) == pytest.approx(r["stocks"]["avg"])
    assert [len(y["reports"]) for y in r["compared"]] == ([2, 1, 1, 1, 1] if at == "2022-12-30" else [1] * 5)
    assert all(y["data_class"] == ("REPORTED" if len(y["reports"]) == 1 else "DERIVED") for y in r["compared"])
    assert r["compared"][0]["reports"][-1]["ref"] == f"series:W.stocks_end.GASOLINE.US@{r['compared'][0]['reports'][-1]['date']}"
    assert r["method"] and r["limitations"]


@pytest.mark.data
def test_a_year_without_a_report_yet_has_only_the_usual_change(client):
    """A forecast reaches into next year. The bars of this year must not stand under the chart of the next one."""
    q = {"at": "2027-02-28"}
    chart = client.get("/api/seasonal", params={"key": "M.stocks_end.DISTILLATE.P1", **q}).json()
    body = client.get("/api/inventory/changes", params={"product": "DISTILLATE", "region": "P1", "freq": "M", **q}).json()
    season = body["season"]
    assert season["year"] == chart["year"] == 2027 and season["dates"] == chart["dates"]
    assert not any(v is not None for v in season["change"] + season["average"] + chart["current"])
    assert all(v is not None for v in season["normal"]) and body["change"][-1] is not None


@pytest.mark.data
def test_monthly_views_show_the_same_number(client, repo):
    s = repo.get("M.stocks_end.DISTILLATE.P1")
    own, q = 100 * (s.iloc[-1] / seasonal_table(s, "M").avg.iloc[-1] - 1), {"product": "DISTILLATE", "freq": "M"}
    cell = lambda rows: next(r for r in rows if r.get("region", r.get("id")) == "P1" and r.get("product", "DISTILLATE") == "DISTILLATE")
    reading = client.get("/api/inventory/reading", params={**q, "region": "P1"}).json()
    assert reading["at"] == f"{s.index[-1]:%Y-%m-%d}" and reading["stocks"]["value"] == reading["levels"][0]["value"] == s.iloc[-1]
    assert reading["stocks"]["deviation_pct"] == pytest.approx(own)
    assert cell(client.get("/api/inventory/timeline", params=q).json()["rows"])["values"][-1] == pytest.approx(own)
    assert cell(client.get("/api/inventory/compare", params=q).json()["regions"])["stats"]["deviation_pct"] == pytest.approx(own)
    assert cell(client.get("/api/inventory/heatmap", params=q).json()["cells"])["stats"]["deviation_pct"] == pytest.approx(own)
    first = client.get("/api/inventory/same-week", params={**q, "region": "P1"}).json()["rows"][0]
    assert (first["level"], first["change"]) == (s.iloc[-1], pytest.approx(s.iloc[-1] - s.iloc[-2]))


@pytest.mark.data
def test_days_of_supply_fall_back_to_the_latest_month(client, repo):
    ask = lambda **q: client.get("/api/inventory/reading", params={"product": "DISTILLATE", **q}).json()
    us, east, north = ask(region="US"), ask(region="P1"), ask(region="P1A")
    assert us["days_of_supply_freq"] == "W" and us["days_of_supply"]["value"] == repo.get("W.days_supply.DISTILLATE.US").iloc[-1]
    b = B.get_balance(repo, "DISTILLATE", "P1", "M")
    assert east["days_of_supply_freq"] == "M" and east["days_of_supply"]["value"] == pytest.approx(b.values["days_supply"].dropna().iloc[-1])
    assert north["days_of_supply"] is None and "does not publish demand" in north["days_of_supply_note"]
    # Weekly refinery inputs give US crude a weekly figure, though EIA does not publish one as a series.
    crude = client.get("/api/inventory/reading", params={"product": "CRUDE", "region": "US"}).json()
    assert (crude["days_of_supply_freq"], crude["days_of_supply"]["data_class"], crude["days_of_supply"]["period"]) == ("W", "DERIVED", crude["at"])
    # A line that BARREL works out has a seasonal chart and a lineage like any series.
    chart = client.get("/api/seasonal", params={"key": "M.days_supply.DISTILLATE.P1"}).json()
    assert chart["stats"]["value"] == pytest.approx(east["days_of_supply"]["value"]) and chart["unit"] == "days" and chart["stats"]["data_class"] == "DERIVED"
    assert client.get("/api/lineage", params={"ref": chart["stats"]["ref"]}).status_code == 200
    past = client.get("/api/seasonal/history", params={"key": "M.days_supply.DISTILLATE.P1", "start": "2020-01-01"}).json()
    assert past["value"][-1] == pytest.approx(chart["stats"]["value"]) and past["min"][-1] <= past["avg"][-1] <= past["max"][-1]


@pytest.mark.data
def test_a_series_that_stopped_is_never_shown_as_the_present(client, repo):
    end = repo.get("M.stocks_end.DIST_HS.P1A").index[-1]
    body = client.get("/api/inventory/compare", params={"product": "DIST_HS", "freq": "M"}).json()
    if end >= repo.latest_period("M"):
        pytest.skip("EIA publishes this series again.")
    assert "P1A" not in {r["id"] for r in body["regions"]}
    assert next(r["why"] for r in body["missing"] if r["id"] == "P1A") == f"Figures stop {end:%b %Y}."


@pytest.mark.data
def test_a_month_end_leads_to_the_week_before_it(client):
    q = {"at": "2026-09-30"}
    assert client.get("/api/inventory/heatmap", params=q).json()["at"] == "2026-09-25"
    timeline = client.get("/api/inventory/timeline", params={"product": "DISTILLATE", **q}).json()
    assert timeline["dates"][-1] == "2026-09-25" and timeline["rows"][0]["values"][-1] is not None


@pytest.mark.data
def test_unpublished_combinations_explain_themselves(client):
    r = client.get("/api/inventory/reading", params={"product": "TOTAL", "region": "P1C"})
    assert r.status_code in (404, 422)
    assert "does not publish" in r.json()["error"] or "Unknown product" in r.json()["error"]
    early = client.get("/api/inventory/reading", params={"product": "RBOB", "region": "P1", "at": "1999-01-01"})
    assert early.status_code == 404 and early.json()["error"] == "Weekly reformulated blendstock (RBOB) stocks for East Coast (PADD 1) start on 7 May 2004."


@pytest.mark.data
def test_days_of_supply_from_years_ago_do_not_stand_for_today(client):
    """EIA stopped reporting demand for reformulated gasoline in the Midwest in 2007."""
    body = client.get("/api/inventory/reading", params={"product": "GASOLINE_RFG", "region": "P2", "freq": "W"}).json()
    assert body["days_of_supply"] is None and body["days_of_supply_note"].startswith("EIA no longer publishes demand")


@pytest.mark.data
def test_a_window_without_figures_says_when_they_start_or_stop(client):
    """They are published, only not in these weeks, so the answer must not say that EIA leaves them out."""
    early = client.get("/api/inventory/timeline", params={"product": "RBOB", "region": "US", "at": "2003-01-03", "periods": 13})
    assert early.status_code == 404 and early.json()["error"].startswith("EIA's weekly stocks for reformulated blendstock (RBOB) start on ")
    never = client.get("/api/inventory/timeline", params={"product": "BIODIESEL", "region": "US", "freq": "W"})
    assert never.status_code == 404 and "does not publish weekly" in never.json()["error"]


@pytest.mark.data
def test_a_comparison_without_regions_says_why(client):
    ask = lambda product, at, freq="W": client.get("/api/inventory/compare", params={"product": product, "freq": freq, **({"at": at} if at else {})})
    assert ask("RBOB", "2003-01-03").json()["error"].startswith("EIA's weekly stocks for reformulated blendstock (RBOB) start on ")
    assert ask("RBOB", "2004-06-04").json()["error"].startswith("There are too few earlier years of reformulated blendstock (RBOB) stocks")
    assert "does not publish weekly" in ask("BIODIESEL", None).json()["error"]


@pytest.mark.data
def test_no_change_counts_as_neither_a_build_nor_a_draw(client):
    """RBOB in the Rocky Mountain region stood still in most years, so "stocks fell in 19 of 20 years" would be false."""
    t = client.get("/api/inventory/same-week", params={"product": "RBOB", "region": "P4", "history": 20}).json()
    after = [r["after_4"] for r in t["rows"][1:] if r["after_4"] is not None]
    assert (t["builds_after_4"], t["draws_after_4"], t["years_after_4"]) == (sum(x > 0 for x in after), sum(x < 0 for x in after), len(after))
    assert t["builds_after_4"] + t["draws_after_4"] < t["years_after_4"]


@pytest.mark.data
@pytest.mark.parametrize("path", ["reading", "changes", "same-week"])
def test_the_first_week_of_a_series_works(client, path):
    r = client.get(f"/api/inventory/{path}", params={"product": "DISTILLATE", "region": "P1", "at": "1990-01-05"})
    assert r.status_code == 200, r.json()


@pytest.mark.data
def test_point_in_time_reading_uses_only_published_weeks(client):
    # The report for the week ending 1 September 2017 came out on 7 September.
    body = client.get("/api/inventory/reading", params={"product": "GASOLINE", "region": "P3", "as_of": "2017-09-06"}).json()
    assert body["at"] == "2017-08-25"
    rows = client.get("/api/inventory/same-week", params={"product": "GASOLINE", "region": "P3", "as_of": "2017-09-06"}).json()["rows"]
    assert rows[0]["date"] == "2017-08-25" and rows[0]["after_4"] is None
    changes = client.get("/api/inventory/changes", params={"product": "GASOLINE", "region": "P3", "as_of": "2017-09-06"}).json()
    assert changes["dates"][-1] == "2017-08-25" and changes["season"]["change"][34] is None, "the week ending 1 September was not public yet"
