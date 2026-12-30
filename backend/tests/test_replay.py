"""Replay: a blind frame must hold only what was public at its clock, and everything must be small and quick."""

from __future__ import annotations

import json
import re
import time
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import anomalies as A
from barrel.analytics import balances as B
from barrel.analytics import events as E
from barrel.analytics import flows
from barrel.analytics import pricing as P
from barrel.analytics import replay as R
from barrel.analytics import signal_features as F
from barrel.analytics import tightness as T
from barrel.analytics.seasonality import snapshot
from barrel.core.calendar import BASIS, release_for
from later_data import later_library, later_repo, later_storms, repo_without

pytestmark = pytest.mark.data

#: Product, first week, the frame to test, the last week, and what happens to later figures.
CASES = [("GASOLINE", "2017-04-07", "2017-09-08", "2018-01-05", "noise"), ("DISTILLATE", "2021-12-03", "2022-05-27", "2022-10-28", "noise"),
         ("CRUDE", "2019-10-04", "2020-04-17", "2020-08-28", "missing"),
         ("ULSD", "2020-10-02", "2021-02-26", "2021-06-25", "noise"), ("JET", "2012-06-01", "2012-11-02", "2013-02-01", "missing"),
         ("RBOB", "2023-07-07", "2023-11-03", "2024-02-02", "noise"),
         ("GASOLINE", "2005-04-01", "2005-09-16", "2005-12-30", "noise"),          # Rita was near the coast, and nobody had called it an oil event yet
         ("CRUDE", "2010-10-01", "2011-03-04", "2011-08-26", "noise"),             # EIA had written about Libya, and the oil release of June was not known
         ("DISTILLATE", "2005-01-07", "2005-08-26", "2005-12-30", "missing")]      # EIA had no lists of exports by region yet


@pytest.fixture(scope="module")
def harvey(repo) -> dict:
    return R.frames(repo, "GASOLINE", "2017-04-07", "2018-06-01", "blind")


@pytest.mark.parametrize("product, first, stop, last, how", CASES, ids=[f"{c[0]}-{c[2][:4]}" for c in CASES])
def test_nothing_visible_changes_when_everything_later_does(repo, product, first, stop, last, how):
    """The test of honesty: spoil all figures, events and storms that came out after one frame, and compare what a screen may show."""
    moment = release_for("W", pd.Timestamp(stop).date()).at
    library, storms = E.library(), R.storm_file()
    before = R.frames(repo, product, first, last, "blind", library=library, storms=storms)
    after = R.frames(later_repo(repo, moment, how), product, first, last, "blind", library=later_library(library, moment), storms=later_storms(storms, moment))
    frames = [i for i, at in enumerate(before["clocks"]) if datetime.fromisoformat(at) <= moment]
    assert len(frames) >= 18
    for i in frames:
        a, b = R.visible(before, i), R.visible(after, i)
        for part in a:
            assert a[part] == b[part], f"{product}, week to {before['dates'][i]}: {part} knew something that came out later"
    assert R.visible(before, len(before["dates"]) - 1) != R.visible(after, len(before["dates"]) - 1)      # the change did reach later frames


def test_the_end_of_a_replay_says_nothing_about_the_end(repo, harvey):
    """A longer replay shows the same frames, so the scales and routes of the first frame give nothing away."""
    short = R.frames(repo, "GASOLINE", "2017-04-07", "2017-09-15", "blind")
    for i in range(len(short["dates"])):
        assert R.visible(short, i) == R.visible(harvey, i)


@pytest.mark.parametrize("week", ["2017-08-25", "2017-10-06"])
def test_a_frame_equals_the_dataset_as_it_stood(repo, harvey, week):
    """Speed comes from one pass over whole series. The slow way, a view of the dataset at that moment, gives the same figures."""
    i, at = harvey["dates"].index(week), pd.Timestamp(week)
    view, shown = repo.view(datetime.fromisoformat(harvey["clocks"][i])), R.visible(harvey, i)
    assert view.latest_period("W") == at
    for g in (*shown["stocks"], *shown["totals"]):
        s = view.get(g["key"])
        stats = snapshot(s, "W")
        assert g["values"][-1] == pytest.approx(s.iloc[-1], abs=1e-3) and g["average"][-1] == pytest.approx(stats["avg"], abs=0.01)
        assert g["deviation_pct"][-1] == pytest.approx(stats["deviation_pct"], abs=0.06)
        ten = s[s.index > at - pd.Timedelta(weeks=R.RANGE_WEEKS)]
        assert g["fill"][-1] == pytest.approx((s.iloc[-1] - ten.min()) / (ten.max() - ten.min()), abs=1e-3)
    for p in shown["prices"]:
        if p["kind"] != "retail":
            s = P.daily(view, p["id"])
            assert p["values"][-1] == pytest.approx(s.iloc[-1], abs=0.006) and p["days"][-1] == f"{s.index[-1]:%Y-%m-%d}"
    for t in shown["tightness"]:
        assert t["values"][-1] == pytest.approx(T.history(view, "GASOLINE", t["region"])["score"].iloc[-1], abs=0.51)
    month = view.latest_period("M")
    assert shown["months"][-1] == f"{month:%Y-%m-%d}" and all(m <= f"{month:%Y-%m-%d}" for m in shown["months"])
    alerts = {(a.region, a.measure, "high" if a.direction > 0 else "low") for a in A.seasonal_alerts(view) if a.product == "GASOLINE" and a.active}
    assert {(a["region"], a["measure"], a["direction"]) for a in shown["alerts"][-1]} == alerts


def test_monthly_balances_equal_the_balance_module(repo, harvey):
    rows = {(r["region"], r["line"]): r["values"] for r in harvey["balances"]}
    for region in ("US", "P1", "P3"):
        book = B.get_balance(repo, "GASOLINE", region, "M").values.reindex(pd.DatetimeIndex(harvey["months"]))
        lines = [line for r, line in rows if r == region and line in book]
        assert {"refinery_production", "imports", "exports", "product_supplied"} <= set(lines)
        for line in lines:
            assert np.allclose([np.nan if v is None else v for v in rows[region, line]], book[line], atol=0.06, equal_nan=True), (region, line)
    assert rows["US", "stock_change"][-1] is not None and ("US", "net_receipts") not in rows


def test_every_figure_was_public_at_its_clock(harvey):
    for i, clock in enumerate(harvey["clocks"]):
        now = datetime.fromisoformat(clock)
        assert release_for("W", pd.Timestamp(harvey["dates"][i]).date()).at <= now
        if (m := harvey["month_of_week"][i]) is not None:
            assert release_for("M", pd.Timestamp(harvey["months"][m]).date()).at <= now
        for p in harvey["prices"]:
            if p["days"][i] is not None:
                assert release_for("W" if p["kind"] == "retail" else "D", pd.Timestamp(p["days"][i]).date()).at <= now
        for e in R.visible(harvey, i)["events"]:
            assert e["first_public"] <= E.last_day(now) and all(u["public"] is not None and u["public"] <= E.last_day(now) for u in e["updates"])
        for s in R.visible(harvey, i)["storms"]:
            assert all(pd.Timestamp(point[3]) + R.ADVISORY_DELAY <= pd.Timestamp(now) for point in s["points"])


def test_blind_events_carry_no_names_and_no_hindsight(harvey):
    library = E.library()
    names = {e.name for e in library.events} | {e.id for e in library.events}
    for e in harvey["events"]:
        assert e["title"] not in names and e["id"].startswith("event-") and e["end"] is None and e["to_frame"] is None and e["summary"] is None and len(e["regions"]) <= 1


@pytest.mark.parametrize("mode", R.MODES)
def test_no_news_of_an_event_comes_before_the_event(repo, mode):
    """A source can be older than the event. EIA wrote about Libya in March 2011. As news of the oil release of June it would give that release away."""
    c = R.clock(repo, "2008-01-04", "2012-12-28", mode)
    for start, end in (("2008-01-04", "2012-12-28"), ("2013-01-04", "2017-12-29"), ("2018-01-05", "2022-12-30"), ("2022-01-07", None)):
        c = R.clock(repo, start, end, mode)
        for product in ("CRUDE", "GASOLINE", "DISTILLATE"):
            for e in R._events(repo, product, c, E.library()):
                assert all(u["frame"] >= e["from_frame"] for u in e["updates"]), (e["title"], start)
    c = R.clock(repo, "2010-10-01", "2011-08-26", mode)
    release = next(e for e in R._events(repo, "CRUDE", c, E.library()) if e["first_public"] == "2011-06-23")
    assert release["updates"] and all("Libyan" not in u["text"] or f"{c.weeks[u['frame']]:%Y-%m-%d}" >= "2011-06-24" for u in release["updates"])


def test_a_storm_does_not_tell_that_it_will_matter(repo):
    """On 21 September 2005 Rita was near the coast. The link to its event waits until that event was public."""
    body = R.frames(repo, "GASOLINE", "2005-08-05", "2005-10-28", "blind")
    storms = {s["name"]: s for s in body["storms"]}
    assert body["dates"][storms["Rita"]["from_frame"]] == "2005-09-16" and storms["Rita"]["event_id"] is None and storms["Katrina"]["event_id"].startswith("event-")
    assert next(e for e in body["events"] if e["title"].startswith("Storm Rita"))["from_frame"] == storms["Rita"]["from_frame"] + 1


def test_an_inexact_start_is_told_as_exactly_as_its_source(repo):
    """PBF announced the work in Torrance for the first quarter of 2026 and said later that it was done. Nobody gave a day."""
    find = lambda mode: (c := R.clock(repo, "2025-10-03", "2026-06-26", mode), next(e for e in R._events(repo, "DISTILLATE", c, E.library()) if "Torrance" in e["title"]))
    (c, blind), (d, full) = find("blind"), find("research")
    begun = next(u for u in blind["updates"] if u["kind"] == "start")
    assert begun["text"] == "It began in the first quarter of 2026. The source gives no day." and c.days[begun["frame"]] >= "2026-03-31" > c.days[begun["frame"] - 1]
    assert blind["start"] is None and blind["start_precision"] == "day" and blind["end_precision"] is None
    assert f"{d.weeks[full['from_frame']]:%Y-%m-%d}" == "2026-01-02" and f"{d.weeks[full['to_frame']]:%Y-%m-%d}" == "2026-04-03"
    assert (full["start"], full["start_precision"], full["end_precision"]) == ("2026-03-31", "quarter", "quarter")
    assert [(u["text"], u["public"]) for u in full["updates"] if u["kind"] == "start"] == [(begun["text"], full["first_public"])]


@pytest.mark.parametrize("product, week", [("DISTILLATE", "2005-08-26"), ("GASOLINE", "2008-09-05"), ("CRUDE", "2009-03-06"), ("DISTILLATE", "2010-02-26"), ("JET", "2014-06-06")])
def test_movements_are_those_that_a_view_of_the_day_shows(repo, product, week):
    """EIA lists exports by region only from January 2010 on. Before that a reader had the national list, and a replay must not hide it."""
    body = R.frames(repo, product, f"{pd.Timestamp(week) - pd.Timedelta(weeks=8):%Y-%m-%d}", f"{pd.Timestamp(week) + pd.Timedelta(weeks=30):%Y-%m-%d}", "blind")
    i = body["dates"].index(week)
    moment, m = datetime.fromisoformat(body["clocks"][i]), body["month_of_week"][i]
    seen = {x["id"]: x["volume"]["value"] for x in flows.network(repo.view(moment), product)["edges"] if (x["volume"]["value"] or 0) >= 0.05}
    shown = {x["id"]: x["values"][m] for x in R.visible(body, i)["movements"] if x["values"][m]}
    assert shown == pytest.approx(seen, abs=0.051) and any(id.startswith(("US>TR:", "P3>TR:")) for id in shown)
    assert any("exports of the whole country" in n for n in body["notes"]) == (week < "2010-03-01")


def test_the_range_beside_a_tank_is_the_range_of_its_level(repo):
    """East Coast distillate fell below its ten-year low in 2022. The range moves with each report, so the range of the first frame would contradict the tank."""
    body = R.frames(repo, "DISTILLATE", "2021-11-05", "2022-12-30", "blind")
    for s in (*body["stocks"], *body["totals"]):
        value, low, high, fill = (np.array([np.nan if v is None else v for v in s[k]]) for k in ("values", "range_low", "range_high", "fill"))
        assert np.nanmax(np.abs((value - low) / (high - low) - fill)) < 0.003 and (value >= low).all() and (value <= high).all(), s["id"]
        assert (s["low"], s["high"]) == (s["range_low"][0], s["range_high"][0])
    north = next(s for s in body["stocks"] if s["id"] == "P1B")
    i = body["dates"].index("2022-05-20")
    assert north["range_low"][i] == north["values"][i] < north["low"] and len(R.visible(body, i)["stocks"][0]["range_low"]) == i + 1


def test_a_storm_shows_from_the_first_report_after_it_came_near(harvey):
    storm = next(s for s in harvey["storms"] if s["name"] == "Harvey")
    record = next(f["properties"] for f in R.storm_file()["features"] if f["properties"]["name"] == "Harvey" and f["properties"]["year"] == 2017)
    near, i = pd.Timestamp(min(x["from"] for x in record["near"])) + R.ADVISORY_DELAY, storm["from_frame"]
    assert pd.Timestamp(harvey["clocks"][i - 1]) < near <= pd.Timestamp(harvey["clocks"][i]) and harvey["dates"][i] == "2017-08-25"
    assert max(storm["points_shown"]) > storm["points_shown"][0] > 0                 # the track grows


def test_the_replay_says_what_it_is(repo, harvey):
    assert "revised" in harvey["revised_note"] and "not a true point-in-time" in harvey["revised_note"]
    research = R.frames(repo, "GASOLINE", "2017-04-07", "2018-06-01", "research")
    assert "Hindsight" in research["mode_note"] and "came out later" in harvey["mode_note"]
    event = next(e for e in research["events"] if e["id"] == "hurricane-harvey-2017")
    assert event["title"] == "Hurricane Harvey" and event["summary"] and event["end"] == "2017-10-20" and event["to_frame"] > event["from_frame"]
    i = research["dates"].index("2017-08-25")
    assert research["months"][research["month_of_week"][i]] == "2017-08-31" and harvey["months"][harvey["month_of_week"][i]] == "2017-05-31"


def test_real_figures_of_harvey(harvey):
    at = {d: i for i, d in enumerate(harvey["dates"])}
    gulf = next(u for u in harvey["utilization"] if u["id"] == "P3")["values"]
    assert (gulf[at["2017-08-25"]], gulf[at["2017-09-08"]]) == (96.0, 60.7)
    east = next(s for s in harvey["totals"] if s["id"] == "P1")["values"]
    assert east[at["2017-08-25"]] == pytest.approx(62.7, abs=0.1) and east[at["2017-09-15"]] == pytest.approx(53.4, abs=0.1)
    assert "refinery" not in harvey["headlines"][0] and harvey["headlines"][at["2017-09-08"]].startswith("US gasoline stocks")
    exports = next(x for x in harvey["lines"] if (x["region"], x["measure"]) == ("US", "exports"))
    assert exports["data_class"] == "REPORTED" and exports["key"]


def test_missing_figures_stay_missing(repo, monkeypatch):
    week, key, real = pd.Timestamp("2017-07-07"), "W.stocks_end.GASOLINE.P3", type(repo).get

    def get(self, k, **kw):
        s = real(self, k, **kw)
        return s.drop(week, errors="ignore") if k == key else s

    monkeypatch.setattr(type(repo), "get", get)
    body = R.frames(repo, "GASOLINE", "2017-06-02", "2017-08-04", "blind")
    gauge, i = next(s for s in body["stocks"] if s["id"] == "P3"), body["dates"].index("2017-07-07")
    assert gauge["values"][i] is None and gauge["fill"][i] is None and gauge["deviation"][i] is None and gauge["change"][i] is None and gauge["change"][i + 1] is None
    assert gauge["values"][i + 1] > 0


def test_a_plant_that_stopped_is_not_called_closed_before_it_was(repo):
    """EPA paused Limetree Bay in May 2021. That it never came back was news two months later."""
    for mode, category in (("blind", "outage"), ("research", "closure")):
        c = R.clock(repo, "2021-05-01", "2021-07-30", mode)
        assert [e["category"] for e in R._events(repo, "GASOLINE", c, E.library()) if e["start"] == "2021-05-12"] == [category]


def test_a_sale_never_shows_as_an_event(repo):
    sales = {e.id for e in E.library().events if e.category == "sale"}
    body = R.frames(repo, "CRUDE", "2010-01-01", "2014-12-26", "research")
    assert sales and not sales & {e["id"] for e in body["events"]}


@pytest.mark.parametrize("product", ["GASOLINE", "CRUDE"])
def test_two_years_are_small_and_quick(repo, product):
    """Processor time, and the best of three periods, because other programs may keep the computer busy."""
    R.frames(repo, product, "2020-01-03", "2020-03-06", "blind")                # loads what every screen shares
    spent = []
    for end in (None, "2022-06-03", "2017-12-29"):
        began = time.process_time()
        body = R.frames(repo, product, None, end, "blind")
        spent.append(time.process_time() - began)
        assert len(body["dates"]) == R.DEFAULT_WEEKS + 1
        assert len(json.dumps(body, separators=(",", ":"), default=str)) < 300_000
    assert min(spent) < 1.5


def test_an_earlier_view_never_shows_more(repo):
    view = repo.view("2017-09-20")
    blind, whole = (R.frames(r, "GASOLINE", "2017-04-07", "2018-06-01", "blind") for r in (view, repo))
    assert blind["dates"][-1] == "2017-09-15"
    last = len(blind["dates"]) - 1
    assert R.visible(blind, last) == R.visible(whole, last)
    research = R.frames(view, "GASOLINE", "2017-04-07", None, "research")
    wrong = R.frames(later_repo(repo, view.as_of).view(view.as_of), "GASOLINE", "2017-04-07", None, "research", library=later_library(E.library(), view.as_of),
                     storms=later_storms(R.storm_file(), view.as_of))
    assert wrong == research                                                        # it uses nothing that came out after the date of the view
    text = json.dumps(research, default=str)
    assert "2017-10-20" not in text and "Hurricane Harvey" not in text and research["dates"][-1] == "2017-09-15"
    assert all(e["end"] is None and e["summary"] is None for e in research["events"])
    assert all(pd.Timestamp(point[3]) <= view.as_of for s in research["storms"] for point in s["points"])


def test_a_source_that_was_never_downloaded_leaves_a_gap_and_a_reason(repo):
    whole, part = (R.frames(r, "DISTILLATE", "2021-01-08", "2021-04-30", "blind") for r in (repo, repo_without(repo, "degree_days", "trade_series", "trade_obs")))
    assert whole["weather"] and whole["movements"] and part["weather"] == [] and part["movements"] == []
    assert part["notes"][:2] == ["The data on this computer has no trade series. Run refresh.ps1 to download it. Until then, a replay shows no movements.",
                                 "The data on this computer has no degree days. Run refresh.ps1 to download it. Until then, a replay shows no weather."]
    assert R.WEATHER_NOTES["blind"] in whole["notes"] and R.WEATHER_NOTES["blind"] not in part["notes"]
    assert all(part[k] == whole[k] for k in whole if k not in {"weather", "movements", "notes"})


@pytest.mark.parametrize("kw, words", [(dict(start="1999-01-01"), "Choose a later start"), (dict(end="1999-01-01"), "Choose a later end"),
                                       (dict(start="2018-01-01", end="2017-01-01"), "start must come before the end"),
                                       (dict(start="2017-08-26", end="2017-08-30"), "No week ends between these two dates"),
                                       (dict(start="2005-01-07", end="2015-01-02"), "five years"),
                                       (dict(start="2090-01-01"), "Choose an earlier start"), (dict(mode="magic"), "blind or research")])
def test_a_wrong_period_or_mode_is_refused(repo, kw, words):
    with pytest.raises(ValueError, match=words):
        R.frames(repo, "GASOLINE", **kw)


def test_a_view_from_before_the_first_week_says_so(repo):
    with pytest.raises(ValueError, match="None of it was public yet"):
        R.frames(repo.view("1999-06-01"), "GASOLINE")


def test_worked_out_figures_say_so(harvey):
    """NOAA publishes states and BARREL averages them into regions. The score is BARREL's own."""
    assert {x["data_class"] for x in (*harvey["weather"], *harvey["tightness"])} == {"DERIVED"}


def test_the_parts_of_a_worked_out_figure_add_up_to_it(repo, harvey):
    """A click on such a figure lists its parts, so a reader must be able to repeat the sum."""
    research = R.frames(repo, "GASOLINE", "2017-08-04", "2017-10-27", "research")
    for body in (harvey, research):
        made = [x for x in (*body["lines"], *body["prices"]) if x["parts"]]
        assert {x.get("measure") or x["id"] for x in made} == {"production", "GASOLINE_NYH_USGC", "GASOLINE_LA_USGC", "CRACK_GASOLINE_USGC_WTI"}
        for x in made:
            for i, whole in enumerate(x["values"]):
                parts = [p["values"][i] for p in x["parts"]]
                assert (whole is None) == (None in parts) and (whole is None or whole == pytest.approx(sum(p["weight"] * v for p, v in zip(x["parts"], parts)), abs=1.6 if "measure" in x else 0.03))
    assert {p["data_class"] for p in harvey["prices"] if p["kind"] == "price"} == {"REPORTED"}
    assert {p["data_class"] for p in research["prices"] if p["kind"] == "price"} == {"DERIVED"}, "the average of a week is worked out"


def test_a_figure_is_rounded_once(repo, harvey):
    """The list and the origin of a figure show the same number. A flow that came rounded would be rounded again on screen, to another one."""
    month = harvey["months"].index("2017-06-30")
    demand = next(b for b in harvey["balances"] if (b["region"], b["line"]) == ("P3", "product_supplied"))
    book = B.get_balance(repo, "GASOLINE", "P3", "M").values["product_supplied"]
    assert demand["values"][month] == pytest.approx(book[pd.Timestamp("2017-06-30")], abs=0.006)
    change, tanks = (next(x for x in harvey[part] if x[id] == "P3" and x.get("measure", "stock_change") == "stock_change")["values"] for part, id in (("lines", "region"), ("stocks", "id")))
    assert change[5] == pytest.approx((tanks[5] - tanks[4]) * 1000 / 7, abs=0.15)


def test_a_grade_comes_with_the_prices_of_its_product():
    assert R.price_ids("RBOB") == R.price_ids("GASOLINE") and R.price_ids("DIST_HS") == R.price_ids("DISTILLATE") and R.price_ids("ULSD") != R.price_ids("DISTILLATE")
    assert R.price_ids("RESID") == R.price_ids("ETHANOL") == R.OTHER_PRICES


def test_an_alert_shows_the_figure_that_it_judges(repo, harvey):
    """Far below normal is a claim, so the reading and the usual one stand beside it. An alert ends after two quiet weeks, and the first of them says so."""
    w, told, plants = A.watch(repo), harvey["alert_figures"], []
    for week, on, values, usual, fading in zip(harvey["dates"], harvey["alerts_at"], told["values"], told["usual"], told["fading"]):
        assert len(on) == len(values) == len(usual) == len(fading)
        for n, value, middle, is_fading in zip(on, values, usual, fading):
            a = harvey["alerts"][n]
            at = w.row(pd.Timestamp(week)), w.columns["GASOLINE", a["region"], a["measure"]]
            assert value == pytest.approx(w.value[at], abs=0.06) and middle == pytest.approx(w.median[at], abs=0.06)
            assert is_fading or (value > middle) == (a["direction"] == "high")
            if (a["region"], a["label"], a["unit"], a["direction"]) == ("P3", "Production", "kb/d", "low"):
                plants.append((value, is_fading))
    assert min(plants)[0] < 3300 and not plants[0][1] and plants[-1][1], "the plants of the Gulf Coast after Harvey, until they had recovered"


def test_usual_weather_has_no_gap_where_the_observations_have_one(harvey):
    """NOAA's files miss some weeks of spring 2018. Earlier years still say what is usual then."""
    us = next(w for w in harvey["weather"] if w["region"] == "US")
    assert None in us["hdd"] and None not in us["hdd_usual"] and None not in us["cdd_usual"]


def test_a_product_without_weekly_stocks_is_refused(repo):
    with pytest.raises(LookupError):
        R.frames(repo, "RENEWABLE_DIESEL")


def test_an_alert_that_comes_back_does_not_fill_the_quiet_weeks():
    """The alert list joins two alerts less than four weeks apart. In the quiet weeks nobody could know that."""
    score, ready = np.array([0, 0, 4.0, 0, 0, 0, 4.0, 4.0, 0.0]), np.ones(9, dtype=bool)
    assert R.alert_sides(score, ready, np.arange(9)) == [0, 0, 1, 1, 0, 0, 1, 1, 1]      # an alert closes after two quiet weeks
    assert [(e["start"], e["last"]) for e in A.episodes(score, ready)] == [(2, 7)]
    rng = np.random.default_rng(3)
    for _ in range(20):                                                             # the quick way equals a fresh look at every report
        score, ready = rng.normal(0, 2.5, 60), rng.random(60) > 0.1
        slow = [found[-1]["side"] if (found := A.episodes(score[: t + 1], ready[: t + 1])) and found[-1]["open"] else 0 for t in range(60)]
        assert R.alert_sides(score, ready, np.arange(60)) == slow


def test_headlines_use_words_a_trader_knows(harvey):
    assert all(re.match(r"US gasoline stocks (rose|fell|were|stood)", h) for h in harvey["headlines"])


def test_two_weeks_can_share_one_release(repo):
    """EIA published the weeks to 17 and 24 June 2022 together. Both frames then stand at the same moment."""
    c = R.clock(repo, "2022-06-10", "2022-07-01", "blind")
    assert c.moments[1] == c.moments[2] and c.moments[0] < c.moments[1] < c.moments[3]


def test_each_release_says_how_its_day_is_known(harvey):
    """EIA states the usual Wednesday. After Labor Day, only the latest possible day is known, and that is no usual pattern."""
    basis = dict(zip(harvey["dates"], harvey["release_basis"]))
    assert (basis["2017-08-25"], basis["2017-09-01"]) == ("confirmed", "latest") and set(basis.values()) <= set(BASIS)


def test_the_lines_of_a_replay_come_from_the_signals_module(repo, harvey):
    lines = F.lines(repo, "GASOLINE", "US")
    demand = next(x for x in harvey["lines"] if (x["region"], x["measure"]) == ("US", "demand"))["values"]
    assert demand[0] == pytest.approx(lines["demand"][pd.Timestamp(harvey["dates"][0])], abs=0.51)
