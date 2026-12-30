"""The morning brief: how changes are ranked, what each line says, the printable page and the watchlist."""

import json
import re
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import barrel.analytics as package
import barrel.forecasting as models
from barrel.analytics import balances as B
from barrel.analytics import brief as V
from barrel.analytics import brief_events as E
from barrel.analytics import brief_forecasts as C
from barrel.analytics import brief_lines as L
from barrel.analytics import brief_measures as M
from barrel.analytics import brief_page as P
from barrel.analytics import brief_sections as Q
from barrel.analytics import brief_text as X
from barrel.analytics import events as H
from barrel.analytics import pricing
from barrel.analytics import seasonality as S
from barrel.analytics.watchlist import DEFAULT, LIMIT, Watchlist
from barrel.api.main import create_app
from barrel.api.routers import brief as R
from barrel.core.calendar import EASTERN, release_for
from barrel.core.taxonomy import CORE_PRODUCTS, PADDS
from later_data import later_repo

SCREENS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "workspaces"
WEEKS = pd.date_range("2008-01-04", periods=900, freq="7D", name="period")
FREEZE = "2021-02-19"           # the week that cold weather shut Gulf Coast refineries
NOTHING = {"next": None, "changed": [], "missed": [], "left_out": []}


def subject(measure="stocks", unit="MMbbl", product="GASOLINE", region="US", key="W.stocks_end.GASOLINE.US", name="US gasoline stocks"):
    return M.Subject(f"{measure}.{product}.{region}", measure, product, region, key, unit, name)


def reading(change, usual, value=100.0, date=WEEKS[-1], **of):
    return M.Reading(subject=subject(**of), date=date, value=value, previous=value - change, change=change, usual=usual, average=usual, z=3.0, percent=5.0, weeks=520,
                     since=None, begins=WEEKS[0])


# ---------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------
def test_the_rank_is_the_share_of_weeks_at_least_as_unusual():
    percent, weeks = M.share_at_least(np.array([1.0, 2.0, np.nan, 3.0, 5.0]), 3.0)
    assert weeks == 4 and percent == pytest.approx(100 * 3 / 5)             # 3, 5 and the latest week, out of five
    assert M.share_at_least(np.arange(99.0), 1000.0) == (1.0, 99)           # a record is never "zero percent"


def test_a_small_market_with_a_rare_change_comes_before_a_big_ordinary_one():
    rng = np.random.default_rng(1)
    big, small = np.cumsum(rng.normal(0, 5, 900)) + 400, np.cumsum(rng.normal(0, 0.1, 900)) + 20
    big[-1], small[-1] = big[-2] + 4, small[-2] + 0.6
    subjects = {i: subject(region=r) for i, r in (("big", "US"), ("small", "P4"))}
    found, _ = M.read(pd.DataFrame({"big": big, "small": small}, index=WEEKS), subjects)
    assert found["big"].change > 5 * found["small"].change and found["small"].percent < 1 < 20 < found["big"].percent


def test_a_change_is_judged_against_the_same_weeks_of_earlier_years():
    season = 10 * np.sin(2 * np.pi * np.arange(900) / 52.18) + np.random.default_rng(2).normal(0, 0.05, 900)
    falling = int(np.argmin(np.diff(season[-60:]))) + 900 - 59               # a week when stocks always fall fast
    index = WEEKS[: falling + 1]
    normal, odd = pd.DataFrame({"x": season[: falling + 1]}, index=index), pd.DataFrame({"x": season[: falling + 1]}, index=index)
    odd.iloc[-1, 0] = odd.iloc[-2, 0]                                        # this time they do not
    (a, _), (b, _) = (M.read(f, {"x": subject()}) for f in (normal, odd))
    assert a["x"].change == pytest.approx(a["x"].usual, abs=0.25) and a["x"].percent > 5
    assert b["x"].change == 0 and b["x"].usual < -1 and b["x"].percent < 1


def test_weekly_exports_before_september_2016_are_not_used_as_history():
    values = pd.DataFrame({"x": np.arange(900.0)}, index=WEEKS)
    values.loc[:"2016-08-26", "x"] = 1.0
    kept, _ = M.read(values + np.random.default_rng(3).normal(0, 1, (900, 1)), {"x": subject(measure="exports", unit="kb/d")})
    assert kept["x"].begins == pd.Timestamp("2016-09-09") and kept["x"].weeks < 300


def test_a_change_has_a_rank_even_where_the_usual_spread_is_zero():
    """EIA rounded US crude production to 100 kb/d for years, so most weekly changes were exactly zero."""
    rng = np.random.default_rng(4)
    level = 13000 + np.cumsum(rng.choice([0.0, 100.0, -100.0], size=899, p=[0.8, 0.1, 0.1]))
    crude = {"x": subject(measure="production", unit="kb/d", product="CRUDE")}
    (big, scores), (small, _), (none, _) = (M.read(pd.DataFrame({"x": np.r_[level, level[-1] + step]}, index=WEEKS), crude) for step in (-1000.0, -100.0, 0.0))
    assert big["x"].percent < 1 and big["x"].z < -5 and big["x"].weeks == 520 and scores["x"].notna().all()
    assert 5 < small["x"].percent < 40 and none["x"].percent == 100          # one step of rounding is ordinary
    assert "x" not in M.read(pd.DataFrame({"x": np.full(900, 5.0)}, index=WEEKS), crude)[0]
    panel = M.F.SeasonalPanel(pd.DataFrame({"x": rng.normal(0, 5, 900)}, index=WEEKS), M.SPEC, start=WEEKS[400])
    pd.testing.assert_frame_equal(M._score(panel, panel.robust()), panel.robust()["z"])                         # every other score stays as it was


@pytest.mark.data
def test_the_fall_in_crude_production_of_january_2024_is_news(repo):
    """Most changes in the comparable weeks were exactly zero, so the usual spread was zero too."""
    built = V.build(repo.view(release_for("W", pd.Timestamp("2024-01-19").date()).at))
    found, row = (next(x for x in built[part] if x["id"] == "production.CRUDE.US") for part in ("items", "glance"))
    assert found["first_view"] and found["sentence"] == "US crude production fell 1,000 kb/d to 12,300 kb/d, when it usually shows no clear rise or fall."
    assert found["unusual"]["percent"] < 3 and found["unusual"]["compared"] == 520 and row["unusual"] == found["unusual"] and row["reason"] is None


def test_a_row_without_a_rank_shows_its_figure_and_the_true_reason():
    rng = np.random.default_rng(5)
    walk = lambda: 100 + np.cumsum(rng.normal(0, 1, 900))
    values = pd.DataFrame({f"stocks.GASOLINE.{r}": walk() for r in ("US", "P1", "P2", "P3")}, index=WEEKS)
    values.iloc[:-60, 0], values.iloc[:, 1], values.iloc[-2, 2], values.iloc[-1, 3] = np.nan, 7.0, np.nan, np.nan
    a = V.Analysis(None, WEEKS[-1], {}, values, M.Standings(values), None)
    short, still, gap, gone = (V._row(a, subject(region=r), None) for r in ("US", "P1", "P2", "P3"))
    assert "too short" in short["reason"] and short["value"]["value"] == pytest.approx(values.iloc[-1, 0]) and short["change"]["value"] == pytest.approx(values.iloc[-1, 0] - values.iloc[-2, 0])
    assert "has not changed" in still["reason"] and still["value"]["value"] == 7.0 and still["change"]["value"] == 0
    assert "week before" in gap["reason"] and gap["value"]["value"] == pytest.approx(values.iloc[-1, 2]) and gap["change"] is None
    assert gone["reason"] == "There is no figure for this week." and gone["value"]["value"] is None and gone["value"]["data_class"] == "UNAVAILABLE"


@pytest.mark.data
def test_an_early_price_or_score_shows_its_figure_without_a_rank(repo):
    view = repo.view(release_for("W", pd.Timestamp("2010-01-15").date()).at)
    found = {r["id"]: r for r in V.rows(V.analyse(view), ("price.ULSD_NYH", "spread.ULSD_NYH_USGC", "tightness.DISTILLATE.P1"))}
    assert all(r["unusual"] is None and "too short" in r["reason"] and r["value"]["value"] is not None and r["change"] for r in found.values()) and len(found) == 3
    row, daily = found["price.ULSD_NYH"], pricing.daily(view, "ULSD_NYH")
    assert row["value"]["value"] == pytest.approx(daily.iloc[-1]) and row["value"]["period"] == f"{daily.index[-1]:%Y-%m-%d}" and row["value"]["ref"].endswith(f"@{daily.index[-1]:%Y-%m-%d}")


def test_a_surprise_too_small_to_matter_is_not_news():
    assert not reading(0.05, 0.0).matters and reading(0.5, 0.0).matters and not reading(3.0, 2.9).matters


def test_odds_are_plain_words():
    assert X.odds(100 / 521, 520) == "Not matched in 520 earlier weeks" and X.odds(7.1, 520) == "About 1 week in 14" and X.odds(70, 520) == "An ordinary week"
    assert X.odds(100 / 121, 120, "month") == "Not matched in 120 earlier months"


# ---------------------------------------------------------------------------
# Sentences
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("change, usual, says", [
    (-1.2, 0.8, "US gasoline stocks fell 1.20 MMbbl to 25.4 MMbbl, when they usually rise 0.80 MMbbl."),
    (2.0, 0.8, "US gasoline stocks rose 2.00 MMbbl to 25.4 MMbbl, more than the usual rise of 0.80 MMbbl."),
    (0.3, 0.8, "US gasoline stocks rose 0.30 MMbbl to 25.4 MMbbl, less than the usual rise of 0.80 MMbbl."),
    (1.2, 0.001, "US gasoline stocks rose 1.20 MMbbl to 25.4 MMbbl, when they usually show no clear rise or fall."),
    (0.0, -0.8, "US gasoline stocks were unchanged at 25.4 MMbbl, when they usually fall 0.80 MMbbl."),
])
def test_a_sentence_gives_the_change_and_what_is_usual(change, usual, says):
    assert X.change_sentence(reading(change, usual, value=25.4)) == says


def test_figures_follow_the_house_rules():
    assert [X.level(4.2, "MMbbl"), X.level(115.04, "MMbbl"), X.level(1359.4, "kb/d"), X.level(27.13, "kb/d"), X.level(92.21, "%")] == ["4.20 MMbbl", "115.0 MMbbl", "1,359 kb/d", "27.1 kb/d", "92.2%"]
    assert [X.level(-5.8, "c/gal"), X.level(-3.5, "$/bbl"), X.level(1.234, "$/gal")] == ["−5.80 c/gal", "−$3.50/bbl", "$1.2340/gal"]
    assert [X.signed(1.2, "MMbbl"), X.signed(-0.8, "MMbbl"), X.signed(-0.0001, "MMbbl"), X.signed(None, "MMbbl")] == ["+1.20", "−0.80", "0.00", "n/a"]
    assert [X.signed(0.685, "MMbbl"), X.signed(-0.285, "MMbbl"), X.plain(24.65, "kb/d"), X.plain(1002.5, "kb/d")] == ["+0.69", "−0.29", "24.7", "1,003"], "a half goes up, as on the screen"
    assert [X.amount(x, u) for x, u in ((1.0, "points"), (10.0, "points"), (100.0, "points"), (18.2, "points"), (6.4, "%"), (1.0, "%"))] == ["1 point", "10 points", "100 points", "18 points", "6.4 points", "1.0 points"]


def test_the_history_behind_a_rank_is_the_one_that_was_used():
    full, short = reading(1.0, 0.0), replace(reading(1.0, 0.0), weeks=380)
    assert X.history(full).endswith("over the last ten years.") and X.history(short).endswith("over 380 earlier weeks.")
    assert X.history(replace(full, percent=60.0)).startswith("60% of the weeks in the last ten years had") and X.history(replace(short, percent=92.0)).startswith("92% of the 380 earlier weeks had")
    assert X.history(replace(full, percent=100 / 521)).startswith("No week in the last ten years had")


def test_a_record_claims_no_more_than_barrel_has_looked_at():
    """EIA has some weekly figures from 1982. BARREL ranks them from 2003."""
    assert X.largest(reading(1.0, 0.0)) == "It is the largest weekly rise since at least January 2008."
    old, near = replace(reading(-1.0, 0.0), since=WEEKS[-20]), replace(reading(-1.0, 0.0), since=WEEKS[-10])
    assert X.largest(old) == f"It is the largest weekly fall since {X.day(WEEKS[-20])}." and X.largest(near) is None


def test_two_figures_that_look_the_same_do_not_contradict_the_words():
    stats = {"deviation": 4.3, "avg": 83.8, "min": 80.0, "value": 88.12}
    assert X.standing(subject(), {**stats, "max": 88.09}).endswith("and just above the five-year high.")
    assert X.standing(subject(), {**stats, "max": 87.5}).endswith("and above the five-year high of 87.5 MMbbl.")


def test_a_net_outflow_is_compared_in_barrels():
    """It is what is left once receipts are taken off, so "19% below usual" would make a small change look large."""
    d = {"subject": subject("outflow", "kb/d", region="P1", key=None, name="East Coast gasoline implied net outflow"), "measure": "outflow", "unit": "kb/d", "value": 925.0, "normal": 1149.0}
    assert V.alert_sentence(d) == "East Coast gasoline implied net outflow averaged 925 kb/d over four weeks, 224 kb/d below the usual 1,149 kb/d for the time of year."
    assert ", 19% below the usual 1,149 kb/d" in V.alert_sentence({**d, "measure": "imports"})


def test_the_last_large_price_move_can_end_on_any_day(monkeypatch):
    """A Tuesday-to-Tuesday history misses a jump that came and went between two Tuesdays."""
    days = pd.bdate_range("2024-01-02", "2026-12-22")
    price = pd.Series(100.0, index=days)
    price[pd.bdate_range("2026-03-25", "2026-03-30")] += 9.0                 # up on a Wednesday, down again before the next Tuesday but one
    price.iloc[-1] += 5.0
    monkeypatch.setattr(pricing, "daily", lambda *a: price)
    r = M.Reading(subject(measure="price", unit="$/bbl"), days[-1], 105.0, 100.0, 5.0, 0.0, 0.0, 3.0, 2.0, 520, None, pd.Timestamp("2024-01-09"))
    monkeypatch.setattr(M, "price_values", lambda *a: None)
    monkeypatch.setattr(M, "read", lambda *a: ({"price.WTI": r}, None))
    assert M.price_readings(None, [r.subject], {})["price.WTI"].since == pd.Timestamp("2026-03-30")


# ---------------------------------------------------------------------------
# Parts that are missing
# ---------------------------------------------------------------------------
def test_a_part_that_cannot_be_built_leaves_its_reason():
    left_out = []

    def fail(error):
        raise error

    for section, error in (("A", ImportError("no module")), ("B", LookupError("EIA has not published this.")), ("C", KeyError("secret detail")), ("D", RuntimeError("secret detail"))):
        assert V.attempt(left_out, section, lambda: fail(error), "empty") == "empty"
    assert left_out == [{"section": "A", "reason": "This part of BARREL is not installed yet."}, {"section": "B", "reason": "EIA has not published this."},
                        {"section": "C", "reason": V._FAILED}, {"section": "D", "reason": V._FAILED}]


@pytest.mark.data
def test_the_brief_works_without_the_other_modules(repo, monkeypatch):
    for name in ("tightness", "anomalies", "flow_data"):
        monkeypatch.setitem(sys.modules, f"barrel.analytics.{name}", None)
        monkeypatch.delattr(package, name, raising=False)
    a = V._analyse(repo)
    assert {x["section"] for x in a.left_out} == {"Market tightness", "Alerts"} and not a.alerts
    assert V.ranked(a) and all(i["measure"] != "tightness" for i in V.ranked(a))
    monkeypatch.setattr(V, "analyse", lambda r: a)
    assert {"Movements between regions", "Market tightness", "Alerts"} == {x["section"] for x in V.build(repo)["left_out"]}


# ---------------------------------------------------------------------------
# Documented events
# ---------------------------------------------------------------------------
SOURCES = {"early": {"publisher": "U.S. Energy Information Administration", "url": "https://www.eia.gov/a", "published": "2024-03-04"},
           "late": {"publisher": "Company", "url": "https://example.com/b", "published": "2025-01-10"}}


def fact(date, statement, value=None, unit=None, source="early"):
    return {"date": date, "statement": statement, "value": value, "unit": unit, "source_id": source}


def event(id, start, end=None, facts=(), public=None, **more):
    kind = {} if "type" in more else {"category": "hurricane", "storm_name": "Ada"}
    return {"id": id, "name": f"{id}: how it ended", "start": start, "end": end, "first_public": public or start, "regions": ["P3", "P1"], "products": ["GASOLINE"], "facts": list(facts), "refinery_ids": ["plant"],
            "summary": "Written later", "caveats": [], "city": "Port Arthur", "state": "TX", **kind, **more}


@pytest.fixture
def library(monkeypatch, tmp_path):
    """The events that a test gives, in files like the real ones."""
    read = H.library

    def build(*events):
        for name, plants in (("events.json", False), ("refinery_events.json", True)):
            chosen = [e if plants else {k: v for k, v in e.items() if k not in ("city", "state")} for e in events if ("type" in e) == plants]
            (tmp_path / name).write_text(json.dumps({"events": chosen, "sources": SOURCES, "as_of": "2026-12-29"}), encoding="utf-8")

    monkeypatch.setattr(H, "library", lambda: read(tmp_path))
    return build


def noon(day):
    return datetime.fromisoformat(f"{day}T12:00").replace(tzinfo=EASTERN)


def seen(day=None, week="2024-03-01"):
    """Just enough of a dataset: its latest week, and for a past view the day it is seen from."""
    return SimpleNamespace(latest_period=lambda freq: pd.Timestamp(week), as_of=noon(day) if day else None)


def test_an_event_shows_when_it_is_recent_or_still_reported_on(library):
    now, old = fact("2024-02-28", "Units back"), fact("2023-06-01", "Units back")
    library(event("began", "2024-02-20", facts=[now]), event("ended", "2023-01-01", "2024-02-25", [now]), event("open", "2023-01-01", facts=[now]), event("silent", "2023-01-01", facts=[old]),
            event("over", "2023-01-01", "2023-02-01", [now]), event("sold", "2024-02-20", facts=[now], type="sale"), event("plant", "2024-02-20", facts=[now], type="fire"),
            event("open plant", "2023-01-01", facts=[now], type="fire"), event("tomorrow", "2024-03-07", facts=[now]), event("secret", "2024-02-20", facts=[now], public="2024-03-08"), event("no facts", "2024-02-20"))
    assert {e["id"] for e in E.recent(seen(), now=noon("2024-03-06"))} == {"began", "ended", "open", "plant"}


FACTS = [fact("2024-02-21", "Crude capacity shut (at least)", -252.4, "kb/d"), fact("2024-02-27", "Refineries shut", 11, "refineries", "late"), fact("2024-02-28", "Spot price", 90, "$/bbl"), fact("2024-04-01", "All units back")]


def test_a_past_brief_does_not_say_that_a_stopped_plant_never_came_back(library):
    """The first news was a stop of 60 days. The owner gave up the restart two months later."""
    library(event("limetree-bay-closure-2021", "2024-02-20", facts=[fact("2024-02-28", "Crude capacity shut", 200, "kb/d")], type="closure"))
    (then,), (now,) = E.recent(seen("2024-03-06")), E.recent(seen(), now=noon("2024-03-06"))
    assert then["category"] == "outage" and "outage" in then["title"].lower() and "clos" not in json.dumps(then).lower() and now["category"] == "closure"


def test_an_event_quotes_its_newest_fact_and_names_the_source(library):
    library(event("storm", "2024-02-20", "2024-04-01", FACTS), event("plant", "2024-02-20", facts=[FACTS[0]], type="outage"))
    rows = {e["id"]: e for e in E.recent(seen(), now=noon("2024-03-06"))}
    assert rows["storm"]["sentence"] == "Refineries shut: 11." and rows["storm"]["end"] is None and rows["storm"]["title"] == "storm: how it ended" and rows["storm"]["link"]["params"] == {"event": "storm"}
    assert rows["plant"]["sentence"] == "Crude capacity shut: at least 252 kb/d." and rows["plant"]["link"]["params"] == {"refinery": "plant"}
    assert rows["plant"]["sources"] == [{"name": "EIA", "url": "https://www.eia.gov/a"}] and not any(r["later"] for r in rows.values())


def test_a_brief_for_an_earlier_week_gives_nothing_away(library):
    """No name, no end, and no fact whose source came out later. The rules are those of a past view of the event library."""
    library(event("storm", "2024-02-20", "2024-03-01", FACTS), event("plant", "2024-02-20", facts=[FACTS[1]], type="outage"))
    storm, plant = sorted(E.recent(seen("2024-03-06")), key=lambda e: e["title"], reverse=True)
    assert storm["title"] == "Storm Ada, Gulf Coast" and storm["sentence"] == "Crude capacity shut: at least 252 kb/d." and storm["end"] is None and storm["regions"] == ["P3"]
    assert plant["title"] == "Refinery outage, Port Arthur, TX" and plant["later"] and plant["sentence"] == E.NOT_YET and plant["sources"] == [] and plant["date"] == "2024-02-20"
    assert "how it ended" not in json.dumps([storm, plant]) and storm["link"]["params"] == {"event": storm["id"]} and storm["id"].startswith("event-")
    assert E.recent(seen("2024-03-04"))[0]["later"]                          # a page dated that day may have come out after the report


def test_without_an_event_library_the_brief_says_so(library):
    left_out = []                                                            # the fixture has written no file yet
    assert V.attempt(left_out, "Documented events", lambda: E.recent(seen("2024-03-06")), []) == [] and left_out[0]["reason"] == "The event library is not installed yet."


@pytest.mark.data
@pytest.mark.parametrize("week, about", [("2017-09-01", "Storm Harvey"), (FREEZE, "Severe cold"), ("2012-11-02", "Storm Sandy"), ("2022-03-04", "Policy event")])
def test_real_events_say_nothing_from_the_future(repo, week, about):
    out = release_for("W", pd.Timestamp(week).date()).at
    events, real = E.recent(repo.view(out)), {x.code: x for x in H.library().events}
    assert any(e["title"].startswith(about) for e in events)
    for e in events:
        assert max(e["start"], e["date"]) < f"{out:%Y-%m-%d}" and e["end"] is None and e["title"] != real[e["id"]].name
        sources = {f.source.url: f.source.published for f in real[e["id"]].facts}
        assert e["later"] == (not e["sources"]) and all(sources[s["url"]] < f"{out:%Y-%m-%d}" for s in e["sources"])


# ---------------------------------------------------------------------------
# The brief on real data
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def latest(repo):
    return V.build(repo)


@pytest.fixture(scope="module")
def freeze(repo):
    return V.build(repo.view(release_for("W", pd.Timestamp(FREEZE).date()).at))


@pytest.fixture(params=["latest", "freeze"])
def built(request):
    return request.getfixturevalue(request.param)


@pytest.mark.data
def test_the_most_unusual_comes_first_and_at_most_twelve_show(built):
    items = built["items"]
    percents = [i["unusual"]["percent"] for i in items]
    assert percents == sorted(percents) and [i["rank"] for i in items] == list(range(1, len(items) + 1))
    first = [i["first_view"] for i in items]
    assert V.FEWEST <= sum(first) <= 12 and first == sorted(first, reverse=True)
    assert all(i["unusual"]["odds"] and i["unusual"]["compared"] >= M.MIN_WEEKS for i in items)


@pytest.mark.data
def test_no_two_lines_say_the_same_thing(built):
    items = built["items"]
    assert len({i["id"] for i in items}) == len(items) == len({i["sentence"] for i in items})
    up = lambda i: P._way(i) > 0
    told = [(i["measure"], i["product"], up(i), i["id"] if i["measure"] == "spread" else "") for i in items]
    assert len(set(told)) == len(told)
    for i in items:                                                        # what is listed under a line is not a line of its own
        assert not {p["id"] for p in i["parts"]} & {j["id"] for j in items}
        assert all(p["measure"] == i["measure"] or i["measure"] in {"utilization", "runs", "spread", "price", "production"} for p in i["parts"])


@pytest.mark.data
def test_every_sentence_is_true_of_the_numbers_beside_it(built):
    for i in built["items"]:
        value, unit, says = i["value"]["value"], i["value"]["unit"], i["sentence"]
        assert X.level(value, unit) in says or i["measure"] == "tightness" and f"to {value:.0f} (" in says or "in four weeks" in says
        if i["kind"] != "change":
            continue
        change, usual = i["change"]["value"], i["usual"]["value"]
        assert change == pytest.approx(value - i["previous"]["value"], abs=1e-5)
        assert X.is_zero(change, unit) or f"{'rose' if change > 0 else 'fell'} {X.amount(change, unit)}" in says
        for way in re.findall(r"usually (rise|fall)", says) + re.findall(r"the usual (rise|fall)", says):
            assert (usual > 0) == (way == "rise") and X.amount(usual, unit) in says
        assert ("more than" in says) <= (abs(change) > abs(usual)) and ("less than" in says) <= (abs(change) < abs(usual))
    assert not re.search(r"\b(because|due to|caused|driven by|as a result)\b", json.dumps([i["sentence"] for i in built["items"]]))


@pytest.mark.data
def test_every_line_has_what_a_reader_needs_to_check_it(built):
    for i in built["items"]:
        assert i["product_name"] and i["region_name"] and i["date"] <= built["week"] or i["measure"] in {"price", "spread"}
        assert i["context"] and i["source"]["name"] and i["link"]["workspace"] and i["link"]["at"] == (i["date"] if i["measure"] in {"price", "spread"} else built["week"])
        assert i["lines"] or i["lines_note"]
        assert "change little" not in i["sentence"] and "data begin" not in " ".join(i["context"])


def links(x):
    if isinstance(x, dict):
        if "workspace" in x and "params" in x:
            yield x
        for v in x.values():
            yield from links(v)
    elif isinstance(x, list):
        for v in x:
            yield from links(v)


@pytest.mark.data
def test_a_link_uses_the_settings_that_its_screen_reads(repo, latest):
    """A setting that the screen does not know is ignored, and the reader lands on the wrong page. Screens that are not built yet are left out."""
    if not SCREENS.exists():
        pytest.skip("The interface is not on this computer.")
    found, known = {}, {}
    for x in links(latest):
        found.setdefault(x["workspace"], []).append(x)
    assert {"signals", "prices", "flows", "balance", "inventories"} <= set(found)
    for screen, every in found.items():
        code = "".join(f.read_text(encoding="utf-8") for f in (SCREENS / screen).glob("*.ts*"))
        known[screen] = set(re.findall(r'useParam(?:<[^>]*>)?\("([a-z]+)"', code)) | {"refinery"}
        for x in every if code else []:
            assert set(x["params"]) <= known[screen], (screen, x["params"])
            assert "tab" not in x["params"] or f'"{x["params"]["tab"]}"' in code, x["params"]
    assert {"tab", "alert"} <= known["signals"] and "corridor" in known["flows"] and "row" in known["prices"]
    week = pd.Timestamp(latest["week"])
    for x in found["balance"]:                                             # the line that a link points at is a line of that balance
        lines = L.balance_lines(repo, x["product"], x["region"], week) if x["freq"] == "W" else B.get_balance(repo, x["product"], x["region"], "M").values
        assert x["params"]["line"] in lines, x


@pytest.mark.data
def test_the_largest_move_of_a_price_is_the_largest_of_any_week(repo):
    """Worked out here from the daily prices, one day at a time."""
    checked = 0
    for i, r in V.analyse(repo).readings.items():
        if not r.subject.is_price or not (said := X.largest(r)):
            continue
        daily = pricing.daily(repo, i.split(".", 1)[1], r.subject.unit)
        for day in daily.index[(daily.index < r.date) & (daily.index > (r.since or daily.index[0] + pd.Timedelta(days=10)))]:
            before = daily.loc[day - pd.Timedelta(days=11):day - pd.Timedelta(days=7)]
            assert not len(before) or (daily[day] - before.iloc[-1]) * np.sign(r.change) < abs(r.change), (i, day, said)
        checked += 1
    assert checked or all(X.largest(r) is None for r in V.analyse(repo).readings.values() if r.subject.is_price)


@pytest.mark.data
def test_crude_means_commercial_stocks(repo, latest):
    keys = {s.region: s.key for s in M.catalogue().values() if s.measure == "stocks" and s.product == "CRUDE"}
    assert keys == {r: B.inventory_key("CRUDE", r, "W") for r in ("US", *PADDS, "CUSHING")}
    assert not [s.id for s in M.catalogue().values() if s.key and "spr" in s.key.lower()]
    row = next(r for r in latest["glance"] if r["id"] == "stocks.CRUDE.US")
    week = pd.Timestamp(latest["week"])
    assert row["value"]["value"] == pytest.approx(repo.get("W.stocks_commercial.CRUDE.US")[week]) and row["name"] == "US commercial crude stocks"


@pytest.mark.data
def test_the_lines_behind_a_change_add_up(built):
    checked = 0
    for i in built["items"]:
        effects = [x["effect"] for x in i["lines"]]
        if i["kind"] != "change" or not effects or None in effects:
            continue
        whole = i["change"]["value"] - (i["average"]["value"] if i["measure"] == "stocks" else 0.0)
        assert i["measure"] != "imports" or {x["region"] for x in i["lines"]} >= {"P1", "P3"}
        loose = 0.06 if i["measure"] in {"stocks", "utilization"} else 0.6 if i["measure"] == "demand" else 1e-3
        assert sum(effects) == pytest.approx(whole, abs=loose), i["id"]
        checked += 1
    assert checked >= 5


@pytest.mark.data
def test_the_legs_of_a_spread_use_the_days_of_the_spread(repo):
    """Brent had no price on 26 December 2024, when US markets were open. EIA repeats its price on the 25th. A week later both had one."""
    view, cat = repo.view(release_for("W", pd.Timestamp("2025-01-03").date()).at), M.catalogue()
    found = M.price_readings(view, [s for s in cat.values() if s.measure == "spread"], cat)
    assert found["spread.WTI_BRENT"].date == pd.Timestamp("2025-01-02") and len(found) >= 10
    for r in found.values():
        lines, note = L.behind(view, r)
        assert sum(x["effect"] for x in lines) == pytest.approx(r.change, abs=1e-4) and "add up" in note, r.subject.id
    brent = V.numbers(view, M.price_readings(view, [cat["price.BRENT"]], cat)["price.BRENT"])
    assert (brent["value"]["period"], brent["previous"]["period"]) == ("2025-01-02", "2024-12-25") and brent["previous"]["ref"].endswith("@2024-12-25")


@pytest.mark.data
@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE", "JET", "CRUDE", "RESID"])
def test_national_imports_are_split_by_the_region_where_they_land(repo, product):
    r = V.analyse(repo).readings[f"imports.{product}.US"]
    lines, note = L.behind(repo, r)
    assert sum(x["effect"] for x in lines) == pytest.approx(r.change, abs=1e-6) and "add up" in note
    assert {x["region"] for x in lines} >= {"P1", "P3"} and all(abs(x["effect"]) <= 3 for x in lines if x["region"] is None)      # what is left over is rounding


@pytest.mark.data
def test_a_gap_in_the_history_of_the_lines_is_explained(repo):
    """EIA began weekly exports of ethanol in May 2023, so the averages of the other lines cover more years than the average of exports."""
    a, seen = V.analyse(repo), {}
    for i, r in a.readings.items():
        if r.subject.measure == "stocks":
            lines, note = L.behind(repo, r)
            left = sum(x["effect"] or 0.0 for x in lines if x["label"] == "Rounding and data gaps")
            seen[i] = "did not publish every line" in note
            assert seen[i] == (abs(left) >= 0.1), (i, left, note)
    assert not any(seen[f"stocks.{p}.US"] for p in ("CRUDE", "GASOLINE", "DISTILLATE", "JET"))


@pytest.mark.data
def test_the_quick_balance_equals_the_full_one(repo):
    week, checked = repo.latest_period("W"), 0
    for product in CORE_PRODUCTS:
        for region in ("US", *PADDS):
            if not B.supported(product, region, "W"):
                continue
            full, quick = B.summarise(B.get_balance(repo, product, region, "W"), week), L.balance_lines(repo, product, region, week)
            for name, x in quick.items():
                if name not in full:
                    continue
                for mine, theirs in ((x.value, full[name]["current"]), (x.previous, full[name]["previous"]), (x.average, full[name]["avg"])):
                    assert theirs is None or mine == pytest.approx(theirs, abs=0.02), (product, region, name)
                    checked += theirs is not None
    assert checked > 300


@pytest.mark.data
def test_standings_match_the_seasonal_figures_used_everywhere_else(repo):
    a = V.analyse(repo)
    for i in ("stocks.DISTILLATE.P1", "stocks.CRUDE.CUSHING", "imports.CRUDE.P3", "utilization.CRUDE.US", "exports.DISTILLATE.US"):
        mine, theirs = a.standings.of(i), S.snapshot(repo.get(M.catalogue()[i].key))
        for k in ("value", "previous", "change", "change_4", "yoy", "avg", "min", "max", "percentile", "robust_z", "deviation", "deviation_pct"):
            assert mine[k] == pytest.approx(theirs[k], abs=1e-6), (i, k)
        assert (mine["streak"], mine["years"]) == (theirs["streak"], theirs["years"])


@pytest.mark.data
def test_a_refining_shock_is_told_once_and_leads(freeze):
    assert freeze["week"] == FREEZE and "very busy" in freeze["headline"] and freeze["breadth"]["busier_than"] > 95
    crude, runs = freeze["items"][0], next(i for i in freeze["items"] if i["id"] == "utilization.CRUDE.US")
    assert crude["id"] == "production.CRUDE.US" and crude["change"]["value"] == -1100
    assert runs["rank"] <= 4 and {"production.DISTILLATE.US", "utilization.CRUDE.P3"} <= {p["id"] for p in runs["parts"]}         # output that followed runs is not a second line
    assert not {"production.DISTILLATE.US", "runs.CRUDE.P3"} & {i["id"] for i in freeze["items"]}
    assert [x["region"] for x in runs["lines"][:1]] == ["P3"]


@pytest.mark.data
def test_an_earlier_brief_uses_nothing_published_later(repo, freeze):
    out = release_for("W", pd.Timestamp(FREEZE).date()).at
    assert repo.view(out - timedelta(minutes=1)).latest_period("W") == pd.Timestamp("2021-02-12")
    assert all(i["date"] <= f"{out:%Y-%m-%d}" for i in freeze["items"]) and freeze["movements"]["period"] == "2020-11-30"
    assert all(a["start"] <= FREEZE for a in freeze["alerts"])


def rounded(x):
    """Answers with their numbers rounded, so that two of them can be compared."""
    return {k: rounded(v) for k, v in x.items()} if isinstance(x, dict) else [rounded(v) for v in x] if isinstance(x, list) else round(x, 9) if isinstance(x, float) else x


@pytest.mark.data
@pytest.mark.parametrize("how", ["noise", "missing"])
def test_nothing_changes_when_everything_that_came_out_later_does(repo, freeze, how):
    out = release_for("W", pd.Timestamp(FREEZE).date()).at
    other = later_repo(repo, out, how)
    assert other.latest_period("W") == repo.latest_period("W") and not np.allclose(other.get("W.stocks_end.DISTILLATE.US", dropna=False).iloc[-9:], repo.get("W.stocks_end.DISTILLATE.US", dropna=False).iloc[-9:])
    assert rounded(V.build(other.view(out))) == rounded(freeze)


@pytest.mark.data
def test_a_quiet_week_still_shows_a_few_lines(repo, monkeypatch):
    monkeypatch.setattr(V, "NOTABLE", 0.01)
    assert sum(i["first_view"] for i in V.ranked(V.analyse(repo))) == V.FEWEST


@pytest.mark.data
def test_alerts_lead_only_when_they_are_the_rarer_news(built):
    for i in (i for i in built["items"] if i["kind"] == "level"):
        same = [p["unusual"]["percent"] for p in i["parts"]]
        assert not same or min(same) > V.VERY_UNUSUAL or i["unusual"]["percent"] < min(same)
        assert P._way(i) == (1 if i["value"]["value"] > i["normal"]["value"] else -1)
        assert not i["lines"] or i["lines_note"].endswith(V.ALERT_LINES) and "middle value" in i["normal"]["note"].lower()
        for x in i["lines"]:                                              # the lines use averages, so only their own figures explain an effect
            assert abs(x["effect"]) == pytest.approx(abs(x["value"]["value"] - x["average"]), abs=1e-4)
    fresh = [a["sentence"] for a in built["alerts"] if a["new"]]
    assert not fresh or str(len(fresh)) in built["headline"] or X.count(len(fresh)) in built["headline"]


@pytest.fixture
def weekly():
    from barrel.forecasting import weekly as W
    from barrel.forecasting.registry import Registry

    if not Registry().names():
        pytest.skip("The weekly forecasts have not been trained on this computer.")
    return W


@pytest.mark.data
def test_forecasts_are_the_ones_the_forecast_page_shows(repo, weekly):
    from barrel.forecasting.features import FeatureBuilder
    from barrel.forecasting.registry import Registry
    from barrel.forecasting.targets import TARGETS

    (changed, missed), soon = C.revisions(repo), C._one_week(repo, None)
    points = lambda key: weekly.levels(repo, TARGETS[key], Registry(), FeatureBuilder(repo))
    crude, by_name = soon["rows"][0], {(t.product, t.region, t.measure): t.key for t in TARGETS.values()}
    assert crude["expected"]["value"] == pytest.approx(points(crude["key"])[1], abs=1e-5) and crude["expected"]["data_class"] == "FORECAST"
    assert crude["change"] == pytest.approx(crude["expected"]["value"] - crude["latest"]["value"], abs=1e-5) and crude["average_miss"] > 0
    moved = next(r for r in changed if r["unit"] == "MMbbl")
    assert moved["now"]["value"] == pytest.approx(points(by_name[moved["product"], moved["region"], "stocks"])[4], abs=1e-5)
    assert moved["difference"] == pytest.approx(moved["now"]["value"] - moved["before"]["value"], abs=1e-5)
    # BARREL works out its past forecasts later, so no sentence may claim that it said so at the time.
    assert missed and all(" would have " in r["sentence"] for r in [*changed, *missed])


@pytest.mark.data
def test_forecasts_worked_out_live_equal_the_stored_ones(repo, weekly, monkeypatch):
    """After a refresh the stored forecasts no longer fit the data, so BARREL works them out again, from the last seven years only."""
    from barrel.forecasting.registry import Registry

    bundle = Registry().current("utilization")
    if repo.latest_period("W") < pd.Timestamp(bundle.card["trained_through"]) or weekly.fingerprint(repo, "utilization") != bundle.card["data_fingerprint"]:
        pytest.skip("The forecasts were trained on other data.")
    past = C._stored(bundle, repo.latest_period("W"))
    stored = C._now(repo, "utilization", bundle, past, C._Inputs(repo), 4)
    monkeypatch.setattr(weekly, "fingerprint", lambda *a: "other")
    live = C._now(repo, "utilization", bundle, past, C._Inputs(repo), 4)
    assert len(stored) == 6 and live == pytest.approx(stored, rel=1e-6)


@pytest.fixture
def nowcast():
    from barrel.forecasting import nowcast as N
    from barrel.forecasting.registry import NotTrained, Registry

    try:
        for measure in N.MEASURES:
            Registry(N.KIND).current(measure)
    except NotTrained:
        pytest.skip("The nowcast has not been trained on this computer.")
    return N


@pytest.mark.data
@pytest.mark.parametrize("week, days, cls", [(None, 1, "FORECAST"), (None, 4, "ESTIMATED"), (FREEZE, 0, "FORECAST")])
def test_the_next_report_shows_the_nowcast(repo, nowcast, week, days, cls):
    """The week that the next report covers ends on the Friday after the last report. Until then the figure is a forecast."""
    report = R.report_for(repo, week)
    now = release_for("W", report.latest_period("W").date()).at + timedelta(days=days)
    n, soon = nowcast.nowcast(report, now=now), C.upcoming(report, now)["next"]
    assert soon["kind"] == "nowcast" and [r["key"] for r in soon["rows"]] == list(C.HEADLINES) and soon["week"] == f"{n.week:%Y-%m-%d}"
    for r in soon["rows"]:
        e = n.estimates[r["key"]]
        assert r["expected"]["value"] == pytest.approx(e.value, abs=1e-5) and r["latest"]["value"] == pytest.approx(e.previous, abs=1e-5) and r["expected"]["data_class"] == cls
        assert r["low"] < r["expected"]["value"] < r["high"] and 0 < r["chance_up"] < 1 and r["change"] == pytest.approx(e.change, abs=1e-5)
    assert soon["based_on"] == nowcast.based_on(n) + ("" if week is None else f" {C.LATER} {C.CHOSEN}")


def test_a_past_forecast_says_when_its_model_was_chosen_later():
    assert C.later(pd.Timestamp("2021-02-19")).endswith(C.CHOSEN) and C.later(pd.Timestamp("2022-01-07")) == C.LATER
    assert C.so_far(139) == "The average miss covers the 139 reports up to this one." and "no average miss yet" in C.so_far(0) and "22 earlier estimates" in C.so_far(22)


def test_a_live_forecast_is_compared_with_the_same_model():
    """Where the live forecast has switched to a simple rule, the change of model is not news."""
    weeks = pd.date_range("2026-10-02", periods=3, freq="7D")
    table = pd.DataFrame({"key": "a", "horizon": 4, "week": weeks, "blend": [1.0, 2.0, 3.0], "last_value": [7.0, 8.0, 9.0]})
    card = {"trained_through": "2026-12-18", "models": [{"key": "a", "horizon": 4, "chosen": "blend", "model": "last_value"}]}
    bundle = SimpleNamespace(card=card, table=lambda name, columns: table[columns])
    assert list(C._stored(bundle, pd.Timestamp("2026-12-18"))["a"][4]) == [7.0, 8.0, 9.0] and list(C._stored(bundle, pd.Timestamp("2025-01-03"))["a"][4]) == [1.0, 2.0, 3.0]


@pytest.mark.data
@pytest.mark.parametrize("week, starts", [("2017-09-01", "2 January 2015"), ("2013-06-07", "2 January 2015")])
def test_a_brief_without_forecast_changes_says_why(repo, weekly, week, starts):
    found = C.moved(R.report_for(repo, pd.Timestamp(week).date()))
    assert not found["changed"] and not found["missed"] and starts in found["left_out"][0]["reason"]


@pytest.mark.data
def test_the_brief_and_the_nowcast_screen_agree(client, nowcast):
    if "nowcast" in client.app.state.failed_routers or "/api/nowcast" not in client.get("/api/openapi.json").json()["paths"]:
        pytest.skip("The nowcast has no screen yet.")
    screen, soon = {r["key"]: r for r in get(client, "/nowcast").json()["rows"]}, get(client, "/brief/forecasts").json()["next"]
    for r in soon["rows"]:
        same = screen[r["key"]]
        assert (r["expected"]["value"], r["expected"]["data_class"]) == (pytest.approx(same["estimate"]["value"], abs=1e-5), same["estimate"]["data_class"])
        assert (r["low"], r["high"], r["chance_up"], r["average_miss"]) == pytest.approx((same["low80"], same["high80"], same["chance_up"], same["average_miss"]), abs=1e-5)


@pytest.mark.data
def test_the_average_miss_uses_only_reports_that_were_out(repo, nowcast):
    from barrel.forecasting.registry import Registry

    soon = C.upcoming(R.report_for(repo, FREEZE))["next"]
    past = Registry(nowcast.KIND).current("stocks").table("backtest")
    past = past[(past["key"] == soon["rows"][0]["key"]) & (past["target_week"] <= FREEZE)]
    assert soon["rows"][0]["average_miss"] == pytest.approx((past["actual"] - past["early_estimate"]).abs().tail(260).mean()) and past["target_week"].max() == pd.Timestamp(FREEZE) and soon["note"] == C.so_far(260)
    second = C.upcoming(R.report_for(repo, "2017-09-01"))["next"]                   # the tests begin in January 2015, so there are not five years yet
    assert second["note"] == C.so_far(int((pd.Timestamp("2017-09-01") - pd.Timestamp("2015-01-02")).days / 7))
    first = C.upcoming(R.report_for(repo, "2015-06-05"))["next"]
    early = first["rows"]
    assert "no average miss yet" in first["note"]
    assert len(early) == 5 and all(r["expected"]["value"] > 0 and r["average_miss"] is None for r in early)       # an estimate, but too few past ones to judge it


@pytest.mark.data
def test_the_forecast_stands_in_when_there_is_no_nowcast(repo, weekly, monkeypatch):
    monkeypatch.setitem(sys.modules, "barrel.forecasting.nowcast", None)
    monkeypatch.delattr(models, "nowcast", raising=False)
    found = C.upcoming(repo)
    assert found["next"]["kind"] == "forecast" and len(found["next"]["rows"]) == 5 and not found["left_out"] and all(r["low"] is None and r["average_miss"] > 0 for r in found["next"]["rows"])
    monkeypatch.setattr(C, "_one_week", lambda *a: None)
    assert C.upcoming(repo) == {"next": None, "left_out": [{"section": "Next report", "reason": V._NOT_HERE}]}


@pytest.mark.data
def test_the_facts_never_wait_for_a_model(repo, monkeypatch):
    for name in ("features", "nowcast", "registry", "weekly"):
        monkeypatch.setitem(sys.modules, f"barrel.forecasting.{name}", None)
    brief = V.build(repo)
    assert brief["items"] and not brief["left_out"]
    assert C.moved(repo) == {"changed": [], "missed": [], "left_out": [{"section": "Forecast changes", "reason": V._NOT_HERE}]}


@pytest.mark.data
def test_movements_and_levels_are_unusual_and_true(built):
    for m in built["movements"]["rows"]:
        assert m["value"]["value"] - m["average"] == pytest.approx(m["difference"], abs=1e-5) and abs(m["difference"]) >= Q.MOVE_FLOOR
        assert not re.search(r"(East|West)ern Canada|the Rocky Mountain (to|in|aver)", m["sentence"]) and ("average of zero" in m["sentence"]) == (m["average"] == 0)
        assert X.level(m["value"]["value"], "kb/d") in m["sentence"] and ("above" in m["sentence"]) == (m["difference"] > 0) and m["unusual"]["percent"] <= 25
    for x in built["levels"]:
        s = x["stats"]
        assert X.level(s["value"], s["unit"]) in x["sentence"] and ("above the five-year average" in x["sentence"]) == (s["value"] > s["avg"])
        assert ("five-year low" in x["sentence"]) == (s["value"] < s["min"]) and ("five-year high" in x["sentence"]) == (s["value"] > s["max"])
        assert (x["also"] is None) == (not x["parts"])
        for p in x["parts"]:                                               # the short sentence has every other place, with the figures of its own sentence
            level, share = re.search(r" are ([\d,.]+ MMbbl), (\d+)% ", p["sentence"]).groups()
            assert f"{M.place(p['id'].split('.')[2])} {level} ({'+' if 'above the five-year average' in p['sentence'] else X.MINUS}{share}%)" in x["also"], p["id"]
            assert x["also"].startswith("Also high: " if s["value"] > s["avg"] else "Also low: ")


@pytest.mark.data
def test_the_word_for_the_report_is_the_one_in_its_first_line(built):
    assert f" {built['breadth']['kind']} report. " in built["headline"]


@pytest.mark.data
@pytest.mark.parametrize("week", [None, "2017-09-01", "2012-09-07"])
def test_movements_have_the_averages_of_the_flows_screen(repo, week):
    """A month that EIA left blank counts as nothing moved in an average, on both screens. Pipeline, water and rail add up to the whole gap."""
    from barrel.analytics import flow_data as D

    report = R.report_for(repo, week and pd.Timestamp(week).date())
    found = Q.movements(report)
    assert found["rows"] and found["compared"] >= len(found["rows"])
    for m in found["rows"]:
        g = D.grid(report, m["product"])
        assert m["average"] == pytest.approx(D.context(g.values, g.row(pd.Timestamp(found["period"])), M.SPEC, g.table(12))["avg"][g.column[m["id"].split(".", 2)[2]]], abs=1e-6)
        assert not m["lines"] or sum(x["effect"] for x in m["lines"]) == pytest.approx(m["difference"], abs=0.5), m["id"]


@pytest.mark.data
def test_the_release_clock_knows_when_a_report_is_out_but_not_loaded(repo):
    week = repo.latest_period("W")
    due = release_for("W", (week + pd.Timedelta(days=7)).date())
    before, after = (Q.release(repo, "W", due.at + timedelta(minutes=m)) for m in (-1, 1))
    assert (before["overdue"], after["overdue"]) == (False, True) and before["next_release_at"] == due.at.isoformat() and before["period"] == V.iso(week)
    assert "Eastern" in Q.when(datetime(2026, 12, 30, 10, 30, tzinfo=EASTERN), "confirmed") and "expected" in Q.when(due.at, "rule")


# ---------------------------------------------------------------------------
# The watchlist file
# ---------------------------------------------------------------------------
def test_the_watchlist_keeps_the_users_order(tmp_path):
    store = Watchlist(tmp_path)
    assert store.read().is_default and set(store.read().ids) <= set(DEFAULT)
    ids = ["stocks.JET.P3", "stocks.CRUDE.CUSHING", "stocks.JET.P3"]
    saved = store.write(ids)
    assert saved.ids == ("stocks.JET.P3", "stocks.CRUDE.CUSHING") == Watchlist(tmp_path).read().ids and not store.read().is_default and saved.updated_at
    assert store.write([]).ids == () == store.read().ids and not store.read().is_default


def test_the_watchlist_refuses_what_it_cannot_measure(tmp_path):
    store = Watchlist(tmp_path)
    with pytest.raises(ValueError, match="does not know this measure: ../secrets"):
        store.write(["stocks.JET.P3", "../secrets"])
    with pytest.raises(ValueError, match=f"can hold {LIMIT}"):
        store.write(list(M.catalogue())[: LIMIT + 1])
    assert not store.path.exists()


@pytest.mark.parametrize("text", ["", "{", "[]", '{"ids": 5}', '{"ids": null}', "\x00"])
def test_a_damaged_watchlist_falls_back_to_the_standard_one(tmp_path, text):
    store = Watchlist(tmp_path)
    store.path.write_text(text, encoding="utf-8")
    saved = store.read()
    assert saved.is_default and saved.ids and "could not read" in saved.note
    assert store.write(["stocks.JET.US"]).ids == store.read().ids


def test_a_measure_that_no_longer_exists_is_left_out_and_reported(tmp_path):
    store = Watchlist(tmp_path)
    store.path.write_text(json.dumps({"ids": ["stocks.JET.US", "stocks.WHALE_OIL.US"]}), encoding="utf-8")
    assert store.read().ids == ("stocks.JET.US",) and "1 saved entry is no longer available" in store.read().note


# ---------------------------------------------------------------------------
# The endpoints
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """The application, with the watchlist kept in a temporary folder."""
    app, folder = create_app(), tmp_path_factory.mktemp("user")
    app.dependency_overrides[R.saved_watchlist] = lambda: Watchlist(folder)
    return TestClient(app)


def get(client, path, **params):
    r = client.get(f"/api{path}", params=params)
    assert r.status_code == 200, r.text
    return r


@pytest.mark.data
def test_the_router_loads_and_its_names_are_unique(client):
    assert "brief" not in client.app.state.failed_routers
    schema = client.get("/api/openapi.json").json()
    assert {p: sorted(schema["paths"][f"/api{p}"]) for p in ("/brief", "/brief/forecasts", "/brief/export.html", "/watchlist")} == {"/brief": ["get"], "/brief/forecasts": ["get"], "/brief/export.html": ["get"], "/watchlist": ["get", "put"]}
    assert not [name for name in schema["components"]["schemas"] if "routers__brief" in name]


@pytest.mark.data
def test_the_brief_answers_for_now_and_for_the_past(client, repo):
    now, then, seen = (get(client, "/brief", **when).json() for when in ({}, {"at": "2021-02-23"}, {"as_of": "2021-02-25"}))
    assert now["latest"] and now["week"] == V.iso(repo.latest_period("W")) and {r["freq"] for r in now["releases"]} == {"W", "M"}
    assert not then["latest"] and then["week"] == seen["week"] == FREEZE and seen["latest"]
    assert [i["sentence"] for i in then["items"]][:5] == [i["sentence"] for i in seen["items"]][:5]
    assert "asof" not in then["items"][0]["link"]["href"] and "asof=2021-02-25" in seen["items"][0]["link"]["href"] and seen["export"].endswith("?as_of=2021-02-25")
    assert now["forecasts"] == "/api/brief/forecasts" and then["forecasts"] == "/api/brief/forecasts?at=2021-02-23"
    assert then["releases"][0]["next_period"] == "2021-02-26" and not then["releases"][0]["overdue"]


@pytest.mark.data
@pytest.mark.parametrize("when, status, says", [({"at": "2009-12-31"}, 404, "1 January 2010"), ({"as_of": "1990-01-01"}, 404, "1 January 2010"), ({"at": "soon"}, 422, "at:")])
def test_a_date_that_cannot_work_gets_a_plain_answer(client, when, status, says):
    for path in ("/brief", "/brief/forecasts", "/brief/export.html", "/watchlist"):
        r = client.get(f"/api{path}", params=when)
        assert r.status_code == status and says in r.json()["error"]
        if status == 404:
            assert r.json()["error"].startswith("The watchlist starts" if path == "/watchlist" else "The first morning brief is"), "each part speaks of itself"


@pytest.mark.data
def test_every_reference_leads_to_the_published_number(client):
    brief = [get(client, path).json() for path in ("/brief", "/brief/forecasts")]
    seen = {}

    def collect(x):
        if isinstance(x, dict):
            if x.get("ref") and x.get("value") is not None:
                seen[x["ref"]] = x["value"]
            for v in x.values():
                collect(v)
        elif isinstance(x, list):
            for v in x:
                collect(v)

    collect(brief)
    assert len(seen) > 60 and {r.split(":", 1)[0] for r in seen} <= {"series", "balance"}
    sample = sorted(seen)[:: max(len(seen) // 40, 1)]
    for ref in sample:
        answer = client.get("/api/lineage", params={"ref": ref})
        assert answer.status_code == 200, (ref, answer.text)
        assert answer.json()["value"] == pytest.approx(seen[ref], rel=2e-3, abs=0.02), ref


@pytest.mark.data
def test_the_watchlist_can_be_changed(client):
    first = get(client, "/watchlist").json()
    assert first["is_default"] and [r["id"] for r in first["rows"]] == first["defaults"] and len(first["options"]) == len(M.catalogue())
    ids = ["price.WTI", "stocks.ULSD.P1", "tightness.JET.P3", "exports.CRUDE.US"]
    saved = client.put("/api/watchlist", json={"ids": ids})
    assert saved.status_code == 200 and [r["id"] for r in saved.json()["rows"]] == ids and all(r["value"]["value"] is not None for r in saved.json()["rows"])
    assert [r["id"] for r in get(client, "/brief").json()["watchlist"]["rows"]] == ids
    assert "East Coast ULSD stocks" in get(client, "/brief/export.html").text
    for bad in ({"ids": ["nope"]}, {"ids": [5]}, {"ids": ids, "path": "x"}, {}):
        assert client.put("/api/watchlist", json=bad).status_code == 422
    assert client.put("/api/watchlist", json={"ids": []}, headers={"origin": "https://example.com"}).status_code == 403
    assert [r["id"] for r in get(client, "/watchlist").json()["rows"]] == ids
    assert client.put("/api/watchlist", json={"ids": first["defaults"]}).status_code == 200


@pytest.mark.data
def test_an_early_week_shows_figures_that_cannot_be_ranked_yet(client):
    row = next(r for r in get(client, "/brief", at=FREEZE).json()["glance"] if r["id"] == "exports.CRUDE.US")
    assert row["value"]["value"] > 1000 and row["unusual"] is None and "too short" in row["reason"]
    assert "Blank under How rare: the history is too short to say how unusual this change is." in get(client, "/brief/export.html", at=FREEZE).text
    assert "Blank under How rare" not in get(client, "/brief/export.html").text


# ---------------------------------------------------------------------------
# The printable page
# ---------------------------------------------------------------------------
def test_the_two_columns_are_levelled_without_losing_a_section():
    sizes = {"a": 10, "b": 8, "c": 12, "d": 4, "e": 16}
    left, right = ([P._Block(x, sizes[x]) for x in names] for names in ("ab", "cde"))
    assert P._columns(left, right) == '<div class="board"><div>abd</div><div>ce</div></div>'
    assert P._columns([P._Block("a", 30)], [P._Block("b", 5)]) == '<div class="board"><div>a</div><div>b</div></div>'      # the first section stays


@pytest.mark.data
def test_the_page_stands_alone(client):
    r = get(client, "/brief/export.html")
    page, week = r.text, get(client, "/brief").json()["week"]
    assert page.startswith("<!doctype html>") and page.count("<h1>") == 1 and "@page" in page and "@media print" in page
    assert not re.search(r"<(script|link|img|iframe|object|form)\b", page) and not re.search(r"\son\w+=", page) and "@import" not in page
    assert all(u.startswith("data:font/woff2") for u in re.findall(r"url\(([^)]{0,40})", page))
    assert all(h.startswith(("http://testserver/", "https://www.eia.gov/")) for h in re.findall(r'href="([^"]*)"', page))
    assert "default-src 'none'" in r.headers["content-security-policy"] and r.headers["content-disposition"] == f'inline; filename="barrel-morning-brief-{week}.html"'
    assert get(client, "/brief/export.html", download=True).headers["content-disposition"].startswith("attachment")


@pytest.mark.data
def test_the_page_says_what_the_brief_says(client):
    brief, page = get(client, "/brief").json(), get(client, "/brief/export.html").text
    shown = [i for i in brief["items"] if i["first_view"]]
    assert page.count('<div class="text">') == len(shown) <= 12 and all(P._e(i["sentence"]) in page for i in shown)
    weekly = next(r for r in brief["releases"] if r["freq"] == "W")
    assert weekly["released_text"] in page and weekly["next_text"] in page and P._e(brief["headline"]) in page
    assert all(P._e(x["sentence"]) in page and P._e(x["also"] or "") in page for x in brief["levels"][: P.SHOWN["levels"]]) and all(x["section"] in page for x in brief["left_out"])
    assert "had been published by" not in page
    soon = get(client, "/brief/forecasts").json()
    assert soon["week"] == brief["week"] and brief["forecasts"] == "/api/brief/forecasts" and all(x["section"] in page for x in soon["left_out"])
    if soon["next"]:
        assert P._e(soon["next"]["based_on"]) in page and all(f"<td>{P._e(X.level(r['expected']['value'], r['unit']))}</td>" in page for r in soon["next"]["rows"])
    for when, day in (({"as_of": "2021-02-25"}, "25"), ({"at": "2021-02-23"}, "24")):
        assert f"published by {day} February 2021" in get(client, "/brief/export.html", **when).text


@pytest.mark.data
def test_text_cannot_become_markup(repo, latest):
    evil = "<script>alert(1)</script>\"' & co"
    item = {**latest["items"][0], "sentence": evil, "context": ["", evil], "also": [evil], "notes": [evil], "source": {"name": evil, "url": evil}}
    page = P.render({**latest, "headline": evil, "items": [item], "left_out": [{"section": evil, "reason": evil}]}, [Q.release(repo, f) for f in ("W", "M")], [],
                    {**NOTHING, "left_out": [{"section": evil, "reason": evil}]}, 'http://x/"><script>')
    assert "<script" not in page and page.count("&lt;script&gt;") >= 8
    link = {**latest["items"][0]["link"], "params": {"alert": 'a b&c="<'}}
    assert P.address(link).endswith("&alert=a+b%26c%3D%22%3C")


@pytest.mark.data
def test_the_page_marks_every_estimate_and_names_every_source(client):
    page, soon = get(client, "/brief/export.html").text, get(client, "/brief/forecasts").json()["next"]
    if soon:
        letter, what = P.CLASS_MARK[soon["rows"][0]["expected"]["data_class"]]
        assert all(re.search(f'{re.escape(P._e(r["name"]))}</a><sup title="{what}">{letter}</sup>', page) for r in soon["rows"])
    assert all(f"{letter}, {what[0].lower()}{what[1:]}" in page for letter, what in P.CLASS_MARK.values())
    assert "Contributing lines for stocks compare each flow with its five-year average. The others compare with the week before." in page
    for i in get(client, "/brief").json()["items"]:                        # and the figures agree with that
        for x in (x for x in i["lines"] if x["effect"] is not None and x["value"]["value"] is not None):
            if i["measure"] == "stocks":
                assert abs(x["effect"]) == pytest.approx(abs(x["value"]["value"] - x["average"]) * (7 / 1000 if i["effect_unit"] == "MMbbl" else 1), abs=1e-3), (i["id"], x["label"])
            elif i["kind"] == "change" and i["measure"] in {"demand", "imports", "tightness"}:
                assert abs(x["effect"]) == pytest.approx(abs(x["change"]), abs=1e-3), (i["id"], x["label"])
    assert V.SPOT["url"] in page and V.WEEKLY["url"] in page and "Spot prices. Changes are over one week.<sup" in page


@pytest.mark.data
def test_the_page_says_when_the_monthly_report_is_out_but_not_loaded(repo, latest):
    weekly, monthly = (Q.release(repo, f) for f in ("W", "M"))
    late = P.render(latest, [weekly, {**monthly, "overdue": True}], [], NOTHING, "http://x")
    assert f"was due {monthly['next_text']}, and this brief does not include it" in late and f"is due {monthly['next_text']}" in P.render(latest, [weekly, {**monthly, "overdue": False}], [], NOTHING, "http://x")
    unsure = P.render(latest, [{**weekly, "overdue": True, "next_basis": "rule"}, monthly], [], NOTHING, "http://x")
    assert "A newer report should be out" in unsure and f"was due {weekly['next_text']}" in unsure


@pytest.mark.data
def test_the_page_says_when_it_is_out_of_date(repo, latest):
    due = release_for("W", (repo.latest_period("W") + pd.Timedelta(days=7)).date()).at
    page = P.render(latest, [Q.release(repo, f, due + timedelta(hours=1)) for f in ("W", "M")], [], NOTHING, "http://x")
    assert "A newer report is out" in page and "A newer report is out" not in P.render(latest, [Q.release(repo, f, due - timedelta(hours=1)) for f in ("W", "M")], [], NOTHING, "http://x")
