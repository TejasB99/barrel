"""The autopsy: real figures of known cases, three columns that stay apart, and nothing from after the event in what was expected."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import autopsy as U
from barrel.analytics import autopsy_evidence as AE
from barrel.analytics import autopsy_links as L
from barrel.analytics import autopsy_market as M
from barrel.analytics import autopsy_series as Q
from barrel.analytics import autopsy_supply as S
from barrel.analytics import events as E
from barrel.analytics import moves as V
from barrel.analytics import pricing as P
from barrel.analytics import replay as R
from barrel.analytics.lineage import explain
from barrel.core.calendar import release_for
from later_data import later_library, later_repo, repo_without

pytestmark = pytest.mark.data

STEPS = ["before", "shock", "production", "movements", "stocks", "prices", "comparison", "order", "signals", "recovery"]
CASES = ("hurricane-harvey-2017", "texas-freeze-2021-02", "distillate-shortage-2022", "colonial-line1-leak-2016-09")
OTHERS = ("hurricane-katrina-2005", "pes-refinery-explosion-2019", "hurricane-isaias-2026", "winter-storm-fern-2026", "covid-demand-collapse-2020", "crude-export-ban-lifted-2015")


@pytest.fixture(scope="module")
def cases(repo) -> dict[str, dict]:
    return {id: U.report(repo, id) for id in (*CASES, *OTHERS)}


@pytest.fixture(scope="module")
def evidence(repo) -> dict[str, AE.Evidence]:
    return {id: look(repo, id) for id in (*CASES, *OTHERS)}


def look(repo, id: str) -> AE.Evidence:
    return AE.Evidence(repo, E.library(), AE.subject(repo, E.library(), id))


def step(body: dict, id: str) -> dict:
    return next(s for s in body["steps"] if s["id"] == id)


def words(s: dict) -> str:
    return " ".join([s["finding"], *(p["text"] for p in s["data"]), *s["meaning"], *(p["text"] for p in s["cause"])])


# ---------------------------------------------------------------------------
# The shape of every autopsy
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("id", CASES + OTHERS)
def test_ten_steps_keep_three_columns_apart(cases, id):
    body = cases[id]
    assert [s["id"] for s in body["steps"]] == STEPS and [s["number"] for s in body["steps"]] == list(range(1, 11))
    lines = {x["id"] for x in body["lines"]} | {x["id"] for x in body["price_lines"]}
    for s in body["steps"]:
        assert s["finding"] and ((s["data"] and s["meaning"]) or "cannot test" in s["finding"]), s["id"]        # alerts start in 2010
        assert {p["basis"] for p in s["data"]} <= {"data", "fact"} and {p["basis"] for p in s["cause"]} <= {"source", "comparison"}
        assert s["cause"] or s["no_cause"], s["id"]                                  # an empty third column always says why
        own = ("The event began", "The library notes", "Another event was still going on", "The next documented shock")        # statements about the library itself
        assert all(p["source"] is not None for p in [*s["data"], *s["cause"]] if p["basis"] in {"fact", "source"} and not p["text"].startswith(own)), s["id"]
        assert not re.search(r"\b(prove[sdn]?|because of the event|was caused by)\b", " ".join(s["meaning"])), s["id"]
        assert set(s["lines"]) <= lines, s["id"]
        for t in s["tables"]:
            assert all(len(r["cells"]) == len(t["columns"]) and (r["line"] is None or r["line"] in lines) for r in t["rows"])
            assert all(c["data_class"] for r in t["rows"] for c in r["cells"] if c["value"] is not None), (s["id"], t["title"])
        compared = [p for p in s["data"] if p["basis"] == "data" and re.search(r"five-year average|the usual change|usual weekly change|expected path", p["text"])]
        assert all(p["data_class"] != "REPORTED" for p in compared), s["id"]             # nobody published BARREL's own comparison
    assert "hindsight" in body["hindsight"] and "revised" in body["revised_note"]


def test_a_source_that_was_never_downloaded(repo, cases):
    """The step that needs it says so, and every other step stays as it was."""
    part, whole = U.report(repo_without(repo, "degree_days", "trade_series", "trade_obs"), "texas-freeze-2021-02"), cases["texas-freeze-2021-02"]
    gone = {s["id"]: [p["text"] for p in s["data"] if p["data_class"] == "UNAVAILABLE"] for s in part["steps"]}
    assert gone.pop("shock") == ["The data on this computer has no degree days. Run refresh.ps1 to download it. Until then, this step cannot say how cold it was."]
    assert gone.pop("movements") == ["The data on this computer has no trade series. Run refresh.ps1 to download it. Until then, this step sees weekly trade only."]
    assert not any(gone.values()) and not any(p["data_class"] == "UNAVAILABLE" for s in whole["steps"] for p in s["data"])
    assert not step(part, "movements")["tables"] and "routes" not in " ".join(step(part, "movements")["meaning"]).replace("routes between regions could still", "")
    assert all(step(part, id) == step(whole, id) for id in gone)


@pytest.mark.parametrize("id", CASES + OTHERS)
def test_the_timeline_is_in_order_and_inside_the_charts(cases, id):
    body = cases[id]
    dates = [x["date"] for x in body["timeline"]]
    assert dates == sorted(dates) and body["dates"][0] <= dates[0] and dates[-1] <= body["dates"][-1]
    lanes, moved = {x["lane"] for x in body["timeline"]}, [x for x in body["lines"] if x["first"]]
    quiet = step(body, "prices")["finding"].startswith(("No price", "EIA has no"))
    assert "event" in lanes and ("price" in lanes) != quiet and {x["step"] for x in body["timeline"]} <= set(STEPS)
    assert moved or "data" not in lanes
    assert body["dates"][body["base_index"]] == body["base_week"] <= body["start"]            # stocks are measured on Friday morning
    for x in body["lines"]:
        assert len(x["values"]) == len(body["dates"])
        if x["expected"] is not None:
            assert len(x["expected"]) == len(body["dates"]) and all(v is None for v in x["expected"][: body["base_index"]]) and x["expected"][body["base_index"]] is not None
    for q in body["price_lines"]:
        assert q["days"][q["base_index"]] < body["start"] and len(q["days"]) == len(q["values"])                # the last price before the news


@pytest.mark.parametrize("id", CASES + OTHERS)
def test_text_is_plain_and_complete(cases, id):
    body = cases[id]
    said = [body["headline"], *(x["text"] for x in body["timeline"]), *(t["title"] for s in body["steps"] for t in s["tables"])]
    for s in body["steps"]:
        said += [s["finding"], *(p["text"] for p in s["data"]), *s["meaning"], *(p["text"] for p in s["cause"])]
    for sentence in said:
        assert not re.search(r"\b(nan|inf|None of weeks|n/a|in the (Gulf|East|West) Coast)\b|  |\.\.", sentence), sentence
    for sentence in (x for s in body["steps"] for x in [s["finding"], *(p["text"] for p in s["data"]), *s["meaning"], *(p["text"] for p in s["cause"])]):
        assert sentence.endswith((".", "!", "?")) and (sentence[0].isupper() or sentence[0].isdigit()), sentence


# ---------------------------------------------------------------------------
# Known cases
# ---------------------------------------------------------------------------
def test_harvey(cases):
    body = cases["hurricane-harvey-2017"]
    assert (body["product"], body["region"], body["base_week"], body["seen_week"]) == ("GASOLINE", "P3", "2017-08-25", "2017-08-18")
    made = step(body, "production")
    assert made["finding"] == "Gulf Coast refinery utilization reached 60.7%, 34.3 points below its expected path."
    assert any(p["text"].startswith("EIA says Harvey made many refineries") and p["basis"] == "source" for p in made["cause"])
    line = next(x for x in body["lines"] if x["id"] == "utilization.CRUDE.P3")
    assert (line["first"], line["worst"], line["back"]) == ("2017-09-01", "2017-09-08", "2017-10-20") and line["values"][body["base_index"]] == 96.0
    assert step(body, "order")["meaning"][0] == "Refining moved before crude stocks. That fits crude that refineries could not take, and that went into tanks."
    other = step(body, "comparison")
    assert other["finding"] == "In the week to 8 September 2017, only the Gulf Coast was off its path. The other regions kept to theirs."
    assert any("Louisiana Gulf Coast refineries did not" in p["text"] for p in other["cause"])
    assert step(body, "signals")["finding"].startswith("No.") and body["headline"].startswith(made["finding"])
    crack = next(q for q in body["price_lines"] if q["id"] == "CRACK_GASOLINE_USGC_WTI")
    rise = crack["values"][crack["days"].index("2017-08-31")] - crack["values"][crack["base_index"]]
    said = re.search(r"rose \$(\d+\.\d\d)/bbl", step(body, "prices")["finding"])
    assert rise > 10 and float(said[1]) == pytest.approx(rise, abs=0.011)


def test_the_freeze(cases):
    body = cases["texas-freeze-2021-02"]
    assert body["product"] == "GASOLINE" and "reached 40.9%, 44.3 points below" in step(body, "production")["finding"]
    assert "power cuts" in " ".join(p["text"] for p in step(body, "production")["cause"])
    assert "266 heating degree days" in words(step(body, "shock"))
    assert "14 May 2021" not in words(step(body, "stocks"))                            # the Colonial shutdown of May is another story
    assert "Texas Gulf Coast" in words(step(body, "comparison"))


def test_the_shortage_of_2022_was_a_slow_squeeze(cases):
    body = cases["distillate-shortage-2022"]
    assert (body["product"], body["region"]) == ("DISTILLATE", "P1")
    assert step(body, "stocks")["finding"].startswith("East Coast distillate stocks fell to 52% below the five-year average, but no week broke far from the expected path.")
    assert "already" in words(step(body, "before")) and step(body, "before")["cause"]
    assert "tightness score already read 71 of 100" in step(body, "signals")["finding"]
    assert step(body, "recovery")["finding"] == ("Against the five-year average, East Coast distillate stocks were back where they stood before the event "
                                                 "in the week to 10 February 2023, 37 weeks after the lowest point.")
    assert "crude rose" in " ".join(step(body, "prices")["meaning"]) and "WTI" not in step(body, "order")["finding"]
    home = next(x for x in body["lines"] if x["id"] == "stocks.DISTILLATE.P1")
    assert home["values"][body["dates"].index("2022-05-27")] == pytest.approx(21.0, abs=0.05) and home["first"] is None


def test_the_flow_that_came_closest_is_one_that_matters(cases, evidence):
    """In 2022 US exports of distillate stood 809 kb/d above their path. Gulf Coast imports were 36 kb/d above theirs, which is rarer and does not matter."""
    ev, made = evidence["distillate-shortage-2022"], step(cases["distillate-shortage-2022"], "movements")
    assert made["finding"] == "No flow broke far from its expected path. US distillate exports came closest: 809 kb/d (85%) above it, in the week to 16 September 2022."
    small, large = ev.track("imports", "P3").path, ev.track("exports", "US").path
    assert abs(small.factor[small.widest]) > abs(large.factor[large.widest]) and abs(small.gap[small.widest]) < small.floor and small.nearness < large.nearness < 1
    assert any("Gulf Coast distillate imports strayed from their expected path, but by too little to matter." in p["text"] for p in made["data"])


def test_the_library_warns_where_the_figures_mislead(cases, repo):
    """Irma reached Florida two weeks after Harvey hit Texas. And nobody can say on which day the shortage of 2022 began."""
    harvey, shortage = cases["hurricane-harvey-2017"], cases["distillate-shortage-2022"]
    assert any(p["text"].startswith("The library notes: Hurricane Irma reached Florida") for p in step(harvey, "shock")["data"]) and "Irma" in harvey["limitations"][0]
    assert any("calendar limits that we chose" in p["text"] for p in step(shortage, "shock")["data"])
    assert step(shortage, "shock")["data"][0]["text"] == "The event began on 1 January 2022. The first public report came on 10 March 2022."
    assert "the last trading day before the start" in step(shortage, "prices")["tables"][0]["title"] and "before the news" in step(harvey, "prices")["tables"][0]["title"]
    past = U.report(repo.view("2017-10-01"), "hurricane-harvey-2017")
    assert past["caveats"] == [] and "Irma" not in str(past)


def test_the_colonial_leak_shows_a_break_in_transport(cases):
    body = cases["colonial-line1-leak-2016-09"]
    assert (body["product"], body["region"], body["area"]) == ("GASOLINE", "P1C", "P1")
    assert "break in the transport" in step(body, "shock")["meaning"][0]
    held = step(body, "stocks")
    assert held["finding"].startswith("At the widest, Lower Atlantic gasoline stocks were 5.91 MMbbl (21%) below")
    assert "built up on the Gulf Coast and ran down in the Lower Atlantic" in held["meaning"][0] and any(p["basis"] == "source" for p in held["cause"])
    assert "Gulf Coast to East Coast: 384 kb/d (20%) below the expected path in September 2016." == step(body, "movements")["finding"]
    assert "does not seem to have worked through lost refining" in step(body, "production")["meaning"][0]
    prices = step(body, "prices")
    said = re.fullmatch(r"No price near the event moved far more than it often does\. NYH − USGC gasoline rose (\d+\.\d\d) c/gal by 19 September 2016, "
                        r"but 2\d% of the stretches of 25 trading days in the five years before matched that\.", prices["finding"])
    gap = next(q for q in body["price_lines"] if q["id"] == "GASOLINE_NYH_USGC")
    assert float(said[1]) == pytest.approx(gap["values"][gap["days"].index("2016-09-19")] - gap["values"][gap["base_index"]], abs=0.011) and "of a size that comes often" in prices["meaning"][0]


def test_the_next_storm_ends_the_search_for_effects(repo, cases, evidence):
    """Rita struck four weeks after Katrina. What happened from then on may belong to Rita."""
    body, ev = cases["hurricane-katrina-2005"], evidence["hurricane-katrina-2005"]
    assert ev.next_shock.id == "hurricane-rita-2005" and f"{ev.weeks[ev.limit - 1]:%Y-%m-%d}" == "2005-09-16"
    assert any("Hurricane Rita" in p["text"] and "news from 21 September 2005" in p["text"] for p in step(body, "shock")["data"])
    assert all(t.path.worst < ev.limit for t in ev.moved) and all(q.after.index[q.peak] < pd.Timestamp("2005-09-21") for q in ev.quotes)
    made = step(body, "production")
    assert made["finding"].startswith("Gulf Coast refinery runs reached") and "below" in made["finding"]       # EIA had no weekly utilization by region then
    assert "Hurricane Rita came before every gap had closed" in step(body, "recovery")["meaning"][-1]
    assert evidence["hurricane-harvey-2017"].next_shock is None


def test_a_later_shock_ends_a_slow_story_too(repo, evidence):
    """The Iran war raised pump prices while the closures in California went on. The shortage of 2022 and the invasion are one story."""
    ev = look(repo, "west-coast-refinery-closures-2025-26")
    assert ev.next_shock.id == "iran-war-hormuz-2026" and ev.weeks[ev.limit - 1] == pd.Timestamp("2026-02-27")
    assert all(q.after.index[q.peak] < pd.Timestamp("2026-02-28") for q in ev.quotes)
    assert evidence["distillate-shortage-2022"].next_shock is None
    assert look(repo, "imo-2020-sulfur-rule").next_shock.id == "covid-demand-collapse-2020"            # the library ties the pandemic to all products together
    assert [e.id for e in evidence["distillate-shortage-2022"].crowd(pd.Timestamp("2022-05-01"))] == ["russia-invades-ukraine-2022"]


def test_a_refinery_fire_is_a_local_story(cases, evidence):
    """Hurricane Barry cut US crude output three weeks after the Philadelphia fire. That is another story."""
    ev = evidence["pes-refinery-explosion-2019"]
    assert ev.near == {"P1", "P1A", "P1B", "P1C"} and {t.region for t in ev.moved} <= ev.near | {"P3"}
    assert not any(t.group == "wells" for t in ev.moved) and all(t.group == "stocks" for t in ev.moved if t.region == "P3")
    body = cases["pes-refinery-explosion-2019"]
    assert body["headline"].startswith("East Coast ") and not any(x["title"].endswith("fire and explosions") for x in body["also"])


def test_a_small_region_does_not_speak_for_the_country(cases, evidence):
    """The Rocky Mountains hold four percent of US refining. One plant that stops there says nothing about the export ban."""
    ev = evidence["crude-export-ban-lifted-2015"]
    assert ev.subject.region == "US" and any(t.region == "P4" for t in ev.off_path) and not any(t.region == "P4" for t in ev.moved)
    assert "Rocky Mountain" not in cases["crude-export-ban-lifted-2015"]["headline"]
    assert any("went from the East Coast to Eastern Canada" in m for m in step(cases["crude-export-ban-lifted-2015"], "movements")["meaning"])


def test_a_tight_market_was_no_warning_of_a_glut(cases, evidence):
    """The tightness score was high before the pandemic, and stocks then rose to a record."""
    ev, body = evidence["covid-demand-collapse-2020"], cases["covid-demand-collapse-2020"]
    assert not ev.extreme.down and "Refining moved before crude stocks. That fits crude that refineries could not take" in " ".join(step(body, "order")["meaning"])
    assert any("tightness score" in p["text"] for p in step(body, "signals")["data"])
    assert "tightness" not in step(body, "signals")["finding"] and "was the warning" not in " ".join(step(body, "signals")["meaning"])
    assert step(body, "recovery")["meaning"][0].startswith("Refining had not come back by the end of the weeks covered.")


def test_other_events_of_the_time_are_named(cases):
    body = cases["hurricane-isaias-2026"]
    assert any(p["text"].startswith("Another event was still going on: Iran war") for p in step(body, "before")["data"])
    assert "Iran war" in step(body, "prices")["meaning"][-1] and "need not belong to this event alone" in step(body, "prices")["meaning"][-1]
    pump = next(q for q in cases["winter-storm-fern-2026"]["price_lines"] if q["kind"] == "retail")
    assert pump["days"][-1] > "2026-03-16"                                                # the chart goes on, but the war's price rise is not counted
    assert "Diesel at the pump" not in cases["winter-storm-fern-2026"]["headline"]
    assert "Colonial" not in " ".join(step(cases["texas-freeze-2021-02"], "prices")["meaning"])        # that came two months after prices had moved


# ---------------------------------------------------------------------------
# Dates that nobody knows exactly
# ---------------------------------------------------------------------------
def test_the_weeks_before_an_event_hold_nothing_of_it(repo):
    """The library stores the last day of the month or the quarter. Work done in the first quarter was over by then, so the autopsy starts from the first day."""
    library, inexact = E.library(), 0
    for e in library.events:
        if e.category != "sale" and e.start <= "2026-11-30":
            ev = look(repo, e.id)
            assert ev.base <= pd.Timestamp(e.opens) and ev.price_start <= pd.Timestamp(e.opens), e.id
            inexact += e.opens < e.start
    assert inexact >= 20


def test_maintenance_in_an_unknown_week_of_a_quarter(repo):
    body = U.report(repo, "big-spring-turnaround-2026")
    assert (body["when"], body["start"], body["end"], body["base_week"]) == ("The first quarter of 2026", "2026-01-01", "2026-03-31", "2025-12-26")
    assert step(body, "shock")["data"][0]["text"].startswith("The event began in the first quarter of 2026. The source gives no day, so BARREL compares with the last week before that quarter.")
    said = [x["text"] for x in body["timeline"] if x["lane"] == "event"]
    assert said == ["Big Spring, Texas: planned maintenance began in the first quarter of 2026.", "Big Spring, Texas: planned maintenance ended in the first quarter of 2026."]
    late = U.report(repo, "whiting-power-outage-2026")
    assert "The event had begun by 22 May 2026. No source says when" in step(late, "shock")["data"][0]["text"] and late["when"] == "22 May 2026 or earlier"


def test_work_that_began_in_march_shows_in_march(repo):
    """EIA says that the maintenance in Commerce City began in March 2026. Output of the region left its path in the week to 27 March."""
    lead = next(t for t in look(repo, "commerce-city-maintenance-2026").moved if t.group == "refining")
    assert lead.path.gap[lead.path.first] < 0 and look(repo, "commerce-city-maintenance-2026").weeks[lead.path.first] == pd.Timestamp("2026-03-27")


# ---------------------------------------------------------------------------
# Which prices speak, and what one refinery can explain
# ---------------------------------------------------------------------------
def test_a_price_is_held_against_the_same_calculation_at_other_times(repo, evidence):
    """The largest of 25 changes is always larger than the middle one. Checked against a slow loop over earlier stretches."""
    for id, price in (("hurricane-harvey-2017", "GASOLINE_NYH_USGC"), ("texas-freeze-2021-02", "CRACK_GASOLINE_USGC_WTI"), ("colonial-line1-leak-2016-09", "GASOLINE_NYH_USGC")):
        ev = evidence[id]
        q, s = next(q for q in ev.quotes if q.id == price), P.daily(repo, price).dropna()
        past, share = s[s.index < ev.price_start].to_numpy(), []
        for start in range(len(past) - 1 - q.window, len(past) - 1 - q.window - 1251, -5):
            changes = [abs(past[start + n] - past[start]) for n in range(1, q.window + 1)]
            n = int(np.argmax(changes)) + 1
            usual = np.median([abs(past[k] - past[k - n]) for k in range(start - 249, start + 1)])
            share.append(changes[n - 1] / usual >= q.times(q.peak))
        assert q.rare == pytest.approx(100 * np.mean(share), abs=0.01) and len(q.earlier) == len(share) == 251
    leak, storm = (next(q for q in evidence[id].quotes if q.id == "GASOLINE_NYH_USGC") for id in ("colonial-line1-leak-2016-09", "hurricane-harvey-2017"))
    assert leak.large and not leak.big and leak.rare > 20 and storm.big and storm.rare < 10


def test_about_one_price_in_ten_passes_by_chance(repo):
    """The method says so. With the multiple alone it was more than one in five, so the largest price of an ordinary month looked like news."""
    dates = pd.date_range("2012-01-09", "2026-07-06", freq=pd.Timedelta(days=147))
    found = [q for product in ("GASOLINE", "DISTILLATE") for day in dates for q in Q.quotes(repo, R.PRICE_SETS[product], product, day, 26, AE.SOON)]
    assert len(found) > 400 and 0.05 <= np.mean([q.big for q in found]) <= 0.16 and np.mean([q.large for q in found]) > 0.2


def test_a_price_from_another_market_does_not_lead(repo):
    """Gasoline in Los Angeles jumped in September 2022 because of plants in California, not because of a fire in Texas."""
    ev = look(repo, "texas-city-valero-fire-2022")
    far, s = next(q for q in ev.quotes if q.id == "GASOLINE_LA_USGC"), M.prices(ev)
    days = [far.after.index[0], far.after.index[far.peak]]
    west, gulf = (abs(np.diff(P.daily(repo, id).reindex(days)))[0] for id in ("GASOLINE_LA", "GASOLINE_USGC"))
    assert far.big and west > gulf and ev.driver(far).id == "GASOLINE_LA" and far not in ev.telling
    assert not s.finding.startswith("LA ") and "in Los Angeles drove that" in s.meaning[-1] and ev.lead_quote is not far
    assert ev.price_rank["GASOLINE_USGC"] == 0 and look(repo, "richmond-fire-2012").price_rank["GASOLINE_USGC"] == 2


def test_a_region_without_a_price_says_so(repo):
    said = step(U.report(repo, "whiting-flood-2025"), "prices")["finding"]
    assert re.match(r"USGC gasoline crack on WTI rose \$\d+\.\d\d/bbl", said) and said.endswith("EIA has no spot price of gasoline for the Midwest, so this is the closest one.")


@pytest.mark.parametrize("id", ["HEATING_OIL_ULSD_NYH", "GASOLINE_LA_USGC", "REGRADE_USGC", "DIESEL_LA_USGC", "WTI_BRENT"])
def test_a_price_move_speaks_about_its_own_price_first(repo, id):
    body, name = U.report(repo, next(m for m in V.large(repo, kind="price") if m.measure == id).id), P.SPREADS[id].name
    s = step(body, "prices")
    assert s["finding"].startswith(name) and body["headline"].startswith(name) and s["lines"][0] == id == body["price_lines"][0]["id"]
    assert re.search(r" gained on | came back toward its usual level", s["meaning"][0]) and any(x["lane"] == "price" and name in x["text"] for x in body["timeline"])


def test_a_price_that_falls_back_tells_of_a_strain_that_ended(repo):
    """Gasoline in Los Angeles fell in October 2022 because its shortage ended, not because the city had too much."""
    s, past = step(U.report(repo, "move:GASOLINE_LA_USGC:2022-10-28"), "prices"), P.daily(repo, "GASOLINE_LA_USGC").dropna()[:"2022-09-30"]
    assert "Before that it stood well above its usual level." in s["finding"]
    assert s["meaning"][0].endswith("That fits a shortage in Los Angeles that eased, or a surplus on the US Gulf Coast that cleared.")
    assert f"Its usual level, the middle of the year before, was {past.tail(250).median():.2f} c/gal." in s["data"][0]["text"]
    harvey, leak = (look(repo, id).quotes for id in ("hurricane-harvey-2017", "move:GASOLINE.P1C.stocks:2016-09-23"))
    assert (q := next(q for q in harvey if q.id == "CRACK_GASOLINE_USGC_WTI")).big and not q.eased               # Harvey pushed the margin away from its usual level
    assert (q := next(q for q in leak if q.id == "GASOLINE_NYH_USGC")).start < q.level < q.after.iloc[q.peak] and not q.eased      # the leak pushed New York past it


def test_gaps_in_two_regions_need_not_belong_together(repo):
    """Imports to the West Coast rose in October 2022. Four weeks later the Gulf Coast sent more gasoline out."""
    assert step(U.report(repo, "move:GASOLINE_LA_USGC:2022-10-28"), "order")["meaning"][0] == "The two gaps opened in different regions, so they need not belong together."


def test_a_move_in_the_data_is_not_called_an_event(repo):
    for kind in ("price", "stocks"):
        body = U.report(repo, V.large(repo, kind=kind)[0].id)
        said = [body["headline"], body["hindsight"], *(x["text"] for x in body["timeline"] if x["lane"] != "source")]
        for s in body["steps"]:
            said += [s["title"], s["question"], s["finding"], *s["meaning"], s["no_cause"] or "", *(p["text"] for p in s["data"] + s["cause"] if p["source"] is None)]
            said += [x for t in s["tables"] for x in (t["title"], *(c["label"] for c in t["columns"]))]
        assert "the move" in " ".join(said) and not re.search(r"\b(the|this) event\b", " ".join(said), re.I)


def test_a_small_refinery_does_not_explain_a_large_fall(repo):
    """The fire in El Dorado, Arkansas came with the deep freeze of December 2022."""
    ev = look(repo, "el-dorado-arkansas-fire-2022")
    listed, whole = repo.table("refineries").set_index("refinery_id").loc["el-dorado-ar"], repo.get("M.capacity_operable.CRUDE.P3", end="2022-12-22").iloc[-1]
    assert ev.plant.size == pytest.approx(listed["cdu_operable_bcd"] / 1000) and ev.plant.share == pytest.approx(100 * ev.plant.size / whole) and ev.plant.source is not None
    made, hard = S.production(ev), ev.refining("P3")
    assert abs(hard.path.gap[hard.path.worst]) > 10 * ev.plant.share and f"The plant can explain {ev.plant.share:.1f} points of that at most." in made.finding
    assert "too small to explain the fall" in made.meaning[0] and "Winter Storm Elliott" in made.meaning[0] and "too small to explain them" in S.shock(ev).meaning[0]
    assert M.comparison(ev).cause[-1].text.endswith("The refinery of this event stands in another district, so it cannot be that cause.")
    now, then = (look(r, "whiting-power-outage-2024").plant for r in (repo, repo.view("2024-03-01")))
    assert now.size == 435 and then is None                                               # the library's figure and EIA's list both came later


def test_a_rise_is_not_the_effect_of_an_outage(repo):
    """Maintenance at the same plant had ended three days before the power failed."""
    ev = look(repo, "commerce-city-power-outage-2026")
    made = S.production(ev)
    assert made.finding.endswith("above its expected path. That is a rise, which the loss of a plant cannot explain.")
    assert made.meaning[0] == "Commerce City, Colorado: planned maintenance had ended by 8 May 2026. So the rise can be that plant coming back."      # the source gives no day
    assert look(repo, "superior-restart-2023").plant.adds and look(repo, "hurricane-harvey-2017").plant is None


def test_a_tiny_refinery_cannot_show_in_regional_figures(repo):
    """Somerset ran 5.5 thousand barrels a day. The pipelines south carried half a million less in the same month for other reasons."""
    body = U.report(repo, "somerset-closure-2019")
    assert body["headline"].startswith("This refinery holds 0.1% of the capacity in the Midwest, too little to show in regional figures.")
    assert "So these figures cannot show what the event did." in step(body, "production")["meaning"][0]
    assert all(p["text"].endswith("This refinery is too small to explain the whole gap.") for p in step(body, "comparison")["cause"])
    assert not U.report(repo, "whiting-power-outage-2024")["headline"].startswith("This refinery holds")


def test_a_long_outage_is_not_blamed_for_what_comes_months_later(repo):
    """The plant in Superior stayed shut for five years. Midwest refineries cut runs in the autumn of 2018 for their usual maintenance."""
    ev = look(repo, "superior-explosion-2018")
    assert ev.sudden and ev.limit == AE.SETTLE < ev.refining("P2").path.first and ev.refining("P2") not in ev.moved
    assert all(t.path.worst < AE.SETTLE for t in ev.moved) and ev.months[ev.months_open - 1] <= pd.Timestamp("2018-07-31")


def test_recovery_shares_the_time_only_with_a_shock_that_came_before_it_was_over(repo):
    """Gasoline imports to the West Coast were back to normal two months before the Iran war."""
    ev = look(repo, "el-segundo-fire-2025")
    assert ev.next_shock.id == "iran-war-hormuz-2026" and ev.moved and all(ev.weeks[t.path.back] < pd.Timestamp("2026-02-28") for t in ev.moved)
    assert "Iran war" not in " ".join(M.recovery(ev).meaning)
    assert M.recovery(look(repo, "imo-2020-sulfur-rule")).finding == ("No weekly figure left its expected path, and US resid stocks kept about the same distance from the "
                                                                      "five-year average. So there is nothing to recover from.")


def test_a_small_trade_flow_does_not_count(repo):
    """The Midwest makes most of its gasoline itself, so a few thousand barrels a day from Canada say nothing."""
    ev = look(repo, "toledo-fire-2022")
    t, made = ev.track("imports", "P2"), ev.track("production", "P2").last
    assert t.path.floor == pytest.approx(0.02 * made) and t.path.floor > 40 and t not in ev.moved


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------
def test_gaps_and_prices_equal_the_raw_series(repo, cases):
    for id, body in cases.items():
        for x in (x for x in body["lines"] if x["key"]):
            s = repo.get(x["key"]).reindex(pd.DatetimeIndex(body["dates"]))
            assert np.allclose([np.nan if v is None else v for v in x["values"]], s, atol=0.51 if x["unit"] == "kb/d" else 0.051, equal_nan=True), (id, x["id"])
        for q in (q for q in body["price_lines"] if q["kind"] != "retail"):
            s = P.daily(repo, q["id"]).reindex(pd.DatetimeIndex(q["days"]))
            assert np.allclose(q["values"], s, atol=0.0051), (id, q["id"])


def test_every_reported_number_traces_back_to_its_series(repo, cases):
    checked = 0
    for body in cases.values():
        for s in body["steps"]:
            for c in (c for t in s["tables"] for r in t["rows"] for c in r["cells"] if c["ref"] and c["data_class"] == "REPORTED"):
                key, day = c["ref"].removeprefix("series:").rsplit("@", 1)
                assert c["value"] == pytest.approx(repo.get(key)[pd.Timestamp(day)], abs=0.001), (body["id"], c["ref"])
                checked += 1
            assert all(explain(repo, p["ref"]) for p in s["data"] if p["ref"])
            for c in (c for t in s["tables"] for r in t["rows"] for c in r["cells"] if c["ref"]):
                assert c["data_class"] == explain(repo, c["ref"])["class"], (body["id"], c["ref"])      # the label and the lineage say the same
    assert checked > 100


def test_the_account_of_a_stock_gap_adds_up(cases):
    for id in ("hurricane-harvey-2017", "texas-freeze-2021-02", "colonial-line1-leak-2016-09"):
        table = next(t for t in step(cases[id], "stocks")["tables"] if t["title"].startswith("Where the gap"))
        *parts, total = (r["cells"][0]["value"] for r in table["rows"])
        assert sum(parts) == pytest.approx(total, abs=0.01) and abs(parts[-1]) <= 0.5 * abs(total), id


def test_lost_volume_is_the_sum_of_the_gaps(evidence):
    ev = evidence["hurricane-harvey-2017"]
    t = ev.track("production", "P3")
    lost = S._lost(ev, t)
    assert "29.3 MMbbl less than expected" in lost.points[0].text
    assert np.nansum(t.path.gap[t.path.first: t.path.back]) * 7 / 1000 == pytest.approx(-29.3, abs=0.06)
    rest = [ev.track("production", r) for r in ("P1", "P2", "P4", "P5")]
    made = sum(np.nansum(x.path.gap[t.path.first: t.path.back]) for x in rest) * 7 / 1000
    assert S._elsewhere(ev, t, t.path.first, t.path.back - 1)[0] == pytest.approx(made, abs=2.0)      # one path for the sum, or one for each region


def test_help_from_other_regions_must_stand_out_from_the_noise():
    assert "cannot show" in S._made_up(made=0.9, noise=1.5, loss=1.0)
    assert "did not clearly make up" in S._made_up(made=2.0, noise=5.0, loss=30.0)
    assert "about 50% of the loss" in S._made_up(made=10.0, noise=5.0, loss=20.0) and "lost little" in S._made_up(made=30.0, noise=5.0, loss=20.0)


def test_the_text_says_how_many_years_were_used(evidence, cases):
    """EIA's weekly utilization by region begins in June 2010, and BARREL's alerts begin in January 2010. Not every comparison has five years."""
    leak = evidence["colonial-line1-leak-2016-09"].pairs[0]
    weeks = round((3 / leak.limit) ** 2)
    assert 160 <= weeks <= 180 and re.match(r"In the 1[67]\d weeks before that can be compared, a change in East Coast refinery utilization", leak.text)
    assert all(p.text.startswith("In the five years before") for p in evidence["texas-freeze-2021-02"].pairs)
    usual = lambda ev: next(p.text for p in M.signals(ev).data if "an ordinary week had" in p.text)
    assert usual(evidence["colonial-line1-leak-2016-09"]).startswith("In the five years before")


def test_the_market_follows_one_standing_alert_in_five_in_ordinary_times(repo, cases):
    """Step 9 says so. Without it, one alert of four on the right side would look like a warning."""
    library, right, seen = E.library(), 0, 0
    shocks = [AE.news_day(e) for e in library.events if e.kind == "market" and e.category in AE.SHOCKS]
    for product, region in (("GASOLINE", "P3"), ("CRUDE", "US")):
        for start in pd.date_range("2013-07-01", "2026-08-01", freq=pd.Timedelta(days=147)):
            if not any(-14 <= (day - start).days <= 91 for day in shocks):
                ev = AE.Evidence(repo, library, AE.Subject("x", "x", "event", start, None, product, region, region, (), (), ()))
                standing = [M._came_true(ev, a) for a in ev.alerts.found if a.standing]
                right, seen = right + sum(standing), seen + len(standing)
    assert seen > 60 and 0.1 <= right / seen <= 0.33
    assert "about one standing alert in five" in words(step(cases["colonial-line1-leak-2016-09"], "signals"))


def test_alerts_before_2015_compare_with_less_than_five_years(repo):
    said = next(p.text for p in M.signals(look(repo, "hurricane-sandy-2012")).data if "an ordinary week had" in p.text)
    assert said.startswith("Since January 2010, an ordinary week had")


def test_lead_and_lag_equal_a_plain_rank_correlation(evidence):
    """Checked against pandas, with the season taken out in the slow way."""
    ev = evidence["hurricane-harvey-2017"]
    x, y = ev.track("utilization", "P3", "CRUDE"), ev.track("production", "P3")
    pair = next(p for p in ev.pairs if p.first == x.name)

    def surprise(known: np.ndarray) -> pd.Series:
        change = pd.Series(known).diff()
        past = pd.concat([change.shift(52 * k) for k in range(1, 6)], axis=1)
        return (change - past.mean(axis=1).where(past.count(axis=1) >= 3)).tail(L.WEEKS)

    a, b = surprise(x.known), surprise(y.known)
    for lag, value in zip(pair.lags, pair.correlation):
        assert value == pytest.approx(a.corr(b.shift(-lag), method="spearman"), abs=0.004), lag
    assert pair.best == 0 and pair.limit == pytest.approx(3 / np.sqrt(np.isfinite(a.to_numpy()).sum()), abs=0.01)


# ---------------------------------------------------------------------------
# Honesty
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("id", CASES)
def test_what_was_expected_uses_nothing_from_after_the_event(repo, evidence, id):
    """Every path, band, usual price move and verdict on a figure stays the same when all later data is wrong."""
    real = evidence[id]
    last_price = P.daily(repo, real.quotes[0].id).index                                # traders saw it on the day, and EIA published it some days later
    known = max(release_for("W", real.base.date()).at, release_for("D", last_price[last_price < real.price_start][-1].date()).at)
    wrong = AE.Evidence(later_repo(repo, known), E.library(), real.subject)
    for key, t in real.tracks.items():
        other = wrong.tracks[key]
        assert (t.path is None) == (other.path is None) and t.steady == other.steady and np.array_equal(t.known, other.known, equal_nan=True), key
        if t.path is not None:
            same = [np.array_equal(getattr(t.path, x), getattr(other.path, x), equal_nan=True) for x in ("expected", "band")]
            assert all(same) and t.path.false_alarms == other.path.false_alarms, key
    for q, other in zip(real.quotes, wrong.quotes):
        assert (q.id, q.start, q.level, q.beyond) == (other.id, other.start, other.level, other.beyond) and np.array_equal(q.usual, other.usual)
        assert np.array_equal(q.earlier, other.earlier)
    assert S.before(real).finding == S.before(wrong).finding and [p.correlation for p in real.pairs] == [p.correlation for p in wrong.pairs]
    assert S.shock(real).finding != S.shock(wrong).finding                            # the change did reach what happened


def test_a_past_view_tells_only_what_was_public(repo):
    """Two weeks into October 2017, nobody had the closing report on the storm or an end date."""
    view = repo.view("2017-10-01")
    body, whole = (U.report(r, "hurricane-harvey-2017", product="GASOLINE") for r in (view, repo))
    assert body["end"] is None and body["last_week"] == "2017-09-22" and body["title"] != "Hurricane Harvey" and not body["id"].startswith("hurricane-harvey")
    assert all(p["basis"] == "comparison" for s in body["steps"] for p in s["cause"])
    assert all(p["public"] is None or p["public"] <= "2017-10-01" for s in body["steps"] for p in s["data"])
    assert all(x["date"] <= "2017-10-01" and (x["public"] or "") <= "2017-10-01" for x in body["timeline"])
    a, b = (next(x for x in r["lines"] if x["id"] == "stocks.GASOLINE.P3") for r in (body, whole))
    n = len(body["dates"])
    assert a["values"] == b["values"][:n] and a["expected"] == b["expected"][:n]
    wrong = later_repo(repo, view.as_of).view(view.as_of)
    assert U.report(wrong, "hurricane-harvey-2017", product="GASOLINE") == body


@pytest.mark.parametrize("id, day", [("hurricane-harvey-2017", "2017-10-01"), ("superior-explosion-2018", "2018-08-01"), ("colonial-ransomware-2021", "2021-06-15"),
                                     ("russia-invades-ukraine-2022", "2022-06-01"), ("move:DISTILLATE.P1.stocks:2022-05-27", "2022-07-01")])
def test_a_past_view_does_not_lean_on_what_people_wrote_later(repo, id, day):
    """Names, ends, caveats, the regions that felt an event and the series that show it best: all of it came later."""
    view = repo.view(day)
    assert U.report(view, id, library=later_library(E.library(), view.as_of)) == U.report(view, id)


def test_only_figures_near_the_story_count(evidence):
    ev = evidence["colonial-line1-leak-2016-09"]
    assert ev.near == {"P1C", "P1", "US", "P3"} and {t.region for t in ev.moved} <= ev.near
    assert not any(t.product == "CRUDE" and t.group != "refining" for t in ev.moved)       # the library says nothing about crude here
    assert all(a.region in ev.near for a in ev.alerts.found)
    freeze = evidence["texas-freeze-2021-02"]
    assert freeze.sudden and all(t.path.first < freeze.limit <= 9 for t in freeze.moved) and any(t.product == "CRUDE" and t.group == "stocks" for t in freeze.moved)
    assert not evidence["distillate-shortage-2022"].sudden


def test_each_source_speaks_in_the_right_step():
    said = {"EIA attributes the record stock changes on both ends of the line to the Line 1 outage.": "stocks",
            "EIA says Harvey made many refineries cut runs or shut down.": "production",
            "EIA attributes higher gasoline prices to disruptions caused by the hurricane.": "prices",
            "EIA says Colonial cut and interrupted shipments because of Harvey and the lower supply of products.": "movements",
            "EIA says stocks were already low before the invasion because of higher demand and lower refinery output.": "before",
            "Gasoline released": "shock"}
    assert {text: AE.topic(text) for text in said} == said


# ---------------------------------------------------------------------------
# Choices and refusals
# ---------------------------------------------------------------------------
def test_another_product_and_region(repo):
    body = U.report(repo, "texas-freeze-2021-02", product="CRUDE")
    assert body["product"] == "CRUDE" and "Gulf Coast crude stocks" in step(body, "stocks")["finding"] and "above" in step(body, "stocks")["finding"]
    assert "Crude backed up in tanks" in step(body, "stocks")["meaning"][0]
    assert "Crude that refineries did not take" in " ".join(step(body, "production")["meaning"])


@pytest.mark.parametrize("id, kw, error", [("nothing", {}, LookupError), ("st-paul-park-sale-2026", {}, ValueError), ("wynnewood-turnaround-2027", {}, LookupError),
                                           ("hurricane-harvey-2017", {"product": "ETHANOL"}, ValueError),
                                           ("hurricane-harvey-2017", {"region": "MARS"}, ValueError), ("move:nonsense", {}, LookupError)])
def test_a_wrong_request_is_refused_in_plain_words(repo, id, kw, error):
    with pytest.raises(error) as found:
        U.report(repo, id, **kw)
    assert not isinstance(found.value, (KeyError, IndexError)) and str(found.value).endswith(".")


def test_a_missing_week_stays_missing(repo, monkeypatch):
    week, key, real = pd.Timestamp("2017-09-08"), "W.stocks_end.GASOLINE.P3", type(repo).get

    def get(self, k, **kw):
        s = real(self, k, **kw)
        return s.drop(week, errors="ignore") if k == key else s

    monkeypatch.setattr(type(repo), "get", get)
    body = U.report(repo, "hurricane-harvey-2017")
    line = next(x for x in body["lines"] if x["id"] == "stocks.GASOLINE.P3")
    i = body["dates"].index("2017-09-08")
    assert line["values"][i] is None and line["values"][i + 1] > 0 and line["expected"][i] > 0
