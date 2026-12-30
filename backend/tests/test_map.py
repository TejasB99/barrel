"""The map draws only what the balance and the movement pages show, on scales that never move during playback."""

from __future__ import annotations

import re
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics.map_events import weather
from barrel.api.main import create_app
from barrel.connectors.hazards import HAZARD_OF

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


def get(client: TestClient, path: str) -> dict:
    answer = client.get(f"/api{path}")
    assert answer.status_code == 200, answer.text[:300]
    return answer.json()


def test_gauges_agree_with_the_region_table(client):
    gauges, table = get(client, "/map/gauges?product=DISTILLATE"), get(client, "/regions?product=DISTILLATE")
    stocks = {r["id"]: r["stocks"]["value"] for r in table["regions"] if r["stocks"]}
    assert [g["id"] for g in gauges["gauges"]] == ["P1A", "P1B", "P1C", "P2", "P3", "P4", "P5"]
    for g in gauges["gauges"]:
        assert g["stock"]["value"] == pytest.approx(stocks.get(g["id"], g["stock"]["value"]))
        assert 0 <= g["fill"] <= 1 and g["low"] <= g["stock"]["value"] <= g["high"]
        assert g["stock"]["ref"].startswith("series:")
    assert sum(g["stock"]["value"] for g in gauges["gauges"]) == pytest.approx(gauges["total"]["stock"]["value"], abs=0.02)


def test_gauges_show_the_days_of_the_weekly_balance(client):
    """All outflow where EIA's figures allow it, and local use alone for crude in a region. Parts of the East Coast take PADD 1."""
    for product, row, gauge, region in (("DISTILLATE", "days_cover", "P3", "P3"), ("DISTILLATE", "days_cover", "P1B", "P1"), ("CRUDE", "days_supply", "P3", "P3")):
        cover = next(g for g in get(client, f"/map/gauges?product={product}")["gauges"] if g["id"] == gauge)["cover"]
        line = next(r for r in get(client, f"/balance?product={product}&region={region}&freq=W&periods=1")["rows"] if r["id"] == row)
        assert (cover["region"], cover["label"], cover["days"]["value"], cover["days"]["data_class"]) == (region, line["label"], line["values"][0], line["data_class"])
        assert cover["days"]["note"].startswith("How long stocks would last") and cover["days"]["ref"].startswith(line["ref"])
    assert all(g["cover"] is None for g in get(client, "/map/gauges?product=CRUDE")["gauges"] if g["kind"] == "hub")


def test_crude_has_its_hubs_and_jet_stays_at_the_level_eia_reports(client):
    crude = get(client, "/map/gauges?product=CRUDE")
    assert {g["id"] for g in crude["gauges"] if g["kind"] == "hub"} == {"CUSHING", "SPR"}
    assert "P1" in {g["id"] for g in get(client, "/map/gauges?product=JET")["gauges"]}


def test_playback_uses_one_scale_and_ends_at_the_gauge(client):
    show, now = get(client, "/map/playback?product=DISTILLATE&start=2020-01-03"), get(client, "/map/gauges?product=DISTILLATE")
    current = {g["id"]: g for g in now["gauges"]}
    for row in show["stocks"]:
        assert len(row["values"]) == len(row["fill"]) == len(show["dates"])
        shown = [f for f in row["fill"] if f is not None]
        assert min(shown) >= 0 and max(shown) <= 1
        assert row["values"][-1] == pytest.approx(current[row["id"]]["stock"]["value"], abs=1e-3)
        assert row["average_fill"][-1] == pytest.approx(current[row["id"]]["average_fill"], abs=1e-3)
    assert show["dates"][-1] == now["period"]


def test_playback_movements_equal_the_network_page(client):
    show = get(client, "/map/playback?product=DISTILLATE&start=2024-01-05")
    month = len(show["months"]) - 1
    network = {e["id"]: e["volume"]["value"] for e in get(client, f"/flows/network?product=DISTILLATE&at={show['months'][month]}")["edges"]}
    moving = {m["id"]: m["values"][month] for m in show["movements"] if m["values"][month]}
    assert len(moving) > 10
    for id, volume in moving.items():
        assert volume == pytest.approx(network[id], abs=0.01), id


def test_weeks_after_the_last_published_month_have_no_movements(client):
    show = get(client, "/map/playback?product=GASOLINE&start=2025-01-03")
    last = pd.Timestamp(show["months"][-1])
    for week, where in zip(show["dates"], show["month_of_week"]):
        assert (where is None) == (pd.Timestamp(week).to_period("M") > last.to_period("M") or pd.Timestamp(week).to_period("M") < pd.Timestamp(show["months"][0]).to_period("M"))


def test_a_past_view_ends_in_the_past(client):
    show = get(client, "/map/playback?product=DISTILLATE&start=2020-01-03&as_of=2022-06-15")
    assert show["dates"][-1] == "2022-06-10"
    assert show["months"][-1] <= "2022-04-30"


PAST = "2020-06-01"
ENDPOINTS = {"/api/map/gauges": "?product=CRUDE", "/api/map/playback": "?product=DISTILLATE&start=2019-01-04", "/api/map/refineries": "?", "/api/map/basins": "?", "/api/map/states": "?product=DISTILLATE", "/api/map/demand": "?product=DISTILLATE",
             "/api/map/events": "?", "/api/map/weather": "?", "/api/map/hubs": "?product=CRUDE"}
EDITION = {"released", "capacity_date"}        # these name the edition of a list, not the date of a figure


def dates_in(answer, name: str = ""):
    """Every date in an answer, with the name of its field."""
    if isinstance(answer, dict):
        yield from (found for k, v in answer.items() for found in dates_in(v, k))
    elif isinstance(answer, list):
        yield from (found for v in answer for found in dates_in(v, name))
    elif isinstance(answer, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", answer):
        yield name, answer[:10]


@pytest.mark.parametrize("path", ENDPOINTS)
def test_a_past_map_shows_nothing_from_later(client, path):
    answer = get(client, f"{path.removeprefix('/api')}{ENDPOINTS[path]}&as_of={PAST}")
    later = [(name, day) for name, day in dates_in(answer) if day > PAST]
    assert not [x for x in later if x[0] not in EDITION]
    assert not later or "no earlier edition" in answer["note"], "a later edition must be named"


def test_the_past_view_test_covers_every_map_endpoint(client):
    assert {p for p in client.app.openapi()["paths"] if p.startswith("/api/map/")} == set(ENDPOINTS)


def test_oil_field_output_follows_the_outlook_dates(client):
    """EIA estimates a month in the next month's outlook. From the day of the outlook that BARREL holds, its last month shows."""
    now = get(client, "/map/basins")
    issued = pd.Timestamp(now["released"])
    assert now["note"] is None
    for as_of, month in (("2020-06-01", "2020-04-30"), ("2020-05-15", "2020-03-31"), (f"{issued:%Y-%m-%d}", now["month"]),
                         (f"{issued - pd.Timedelta(days=1):%Y-%m-%d}", f"{pd.Timestamp(now['month']) - pd.offsets.MonthEnd(1):%Y-%m-%d}")):
        assert get(client, f"/map/basins?as_of={as_of}")["month"] == month, as_of


def test_a_product_without_weekly_regional_stocks_says_so(client):
    assert client.get("/api/map/gauges?product=ETHANOL").status_code in (200, 404)
    assert client.get("/api/map/playback?product=DISTILLATE&start=2026-12-25&end=2026-01-02").status_code == 422


def test_every_refinery_has_a_place_and_only_reported_units(client):
    plants = get(client, "/map/refineries")["refineries"]
    assert len(plants) >= 128 and len({p["id"] for p in plants}) == len(plants)
    assert sum(p["capacity_bcd"] for p in plants) == pytest.approx(18_160_000, rel=0.01)       # EIA's US total for 1 January 2026
    for p in plants:
        assert -180 < p["lon"] < -60 and 18 < p["lat"] < 72
        assert all(v > 0 for v in p["units_bsd"].values())
    assert any("coking" not in p["units_bsd"] for p in plants) and any("coking" in p["units_bsd"] for p in plants)


def test_a_closed_plant_stays_closed_when_the_report_about_it_grows_old(client):
    """The status rests on reports of the last 45 days. The month of the closure does not: without it a closed plant would light up again."""
    closed = {p["id"]: p["closed"] for p in get(client, "/map/refineries")["refineries"] if p["closed"]}
    assert closed == {r["id"]: r["closed"] for r in get(client, "/refineries")["refineries"] if r["closed"]} and re.fullmatch(r"\d{4}-\d{2}", closed["benicia-ca"])
    assert not any(p["closed"] for p in get(client, "/map/refineries?as_of=2026-03-01")["refineries"]), "nobody knew it then"


def test_demand_by_state_is_the_table_of_eia(client, repo):
    """The largest state by hand: barrels in the year over the days of that year. The states add up to the country."""
    answer = get(client, "/map/demand?product=DISTILLATE")
    table = repo.table("state_demand")
    own = table[(table["product"] == "DISTILLATE") & (table.sector == "TOTAL") & (table.year == answer["year"])].set_index("state")
    days = 366 if answer["year"] % 4 == 0 else 365
    first = answer["states"][0]
    assert first["id"] == own.kb.idxmax() == "TX" and first["kbd"] == pytest.approx(own.kb.max() / days)
    assert len(answer["states"]) == 51 and sum(s["kbd"] for s in answer["states"]) == pytest.approx(answer["total"])
    assert sum(s["share_pct"] for s in answer["states"]) == pytest.approx(100) and answer["data_class"] == "ESTIMATED"
    assert get(client, "/map/demand?product=DISTILLATE&at=2017-08-25")["year"] == 2017
    assert get(client, "/map/demand?product=DISTILLATE&as_of=2020-06-01")["year"] < 2020
    assert "crude oil" in client.get("/api/map/demand?product=CRUDE").json()["error"]


@pytest.mark.parametrize("region, is_short", [("P1", True), ("P3", False)])
def test_a_deficit_on_the_map_repeats_by_hand(client, region, is_short):
    """What refineries made as a share of implied demand, from the two rows of the published monthly balance."""
    shown = next(r for r in get(client, "/regions?product=DISTILLATE")["regions"] if r["id"] == region)["production_cover"]
    rows = {r["id"]: r["values"] for r in get(client, f"/balance?product=DISTILLATE&region={region}&freq=M&periods=1")["rows"]}
    made, used = rows["refinery_production"][0], rows["product_supplied"][0]
    assert shown == pytest.approx(100 * made / used, abs=0.5) and (made < used) == is_short


def test_each_refinery_has_the_crude_quality_of_its_district(client):
    """EIA's own figures: September 2026 for the Texas Gulf Coast, and December 2019 for the same district in a view from the time."""
    for view, period, gravity, sulfur in (("", "2026-09-30", 34.92, 1.43), ("?as_of=2020-03-02", "2019-12-31", 33.91, 1.38)):
        answer = get(client, f"/map/refineries{view}")
        crude = {d["id"]: d for d in answer["crude"]}
        assert {p["district"] for p in answer["refineries"]} == set(crude) and "not by refinery" in answer["crude_note"]
        texas = crude["RD_3B"]
        if view or texas["gravity"]["period"] == period:                     # EIA adds a month at every release
            assert (texas["name"], texas["gravity"]["period"], texas["gravity"]["value"], texas["sulfur"]["value"]) == ("Texas Gulf Coast refining district", period, gravity, sulfur)
        assert texas["gravity"]["unit"] == "°API" and texas["sulfur"]["unit"] == "%" and texas["gravity"]["data_class"] == "REPORTED"
        assert all(15 < d["gravity"]["value"] < 50 and 0 < d["sulfur"]["value"] < 4 for d in answer["crude"])
        trace = client.get("/api/lineage", params={"ref": texas["sulfur"]["ref"]}).json()
        assert trace["value"] == texas["sulfur"]["value"] and trace["terms"][0]["source_series_id"] == "PET.MCRS13B2.M" and trace["terms"][0]["region"] == texas["name"]
        plant = next(p for p in answer["refineries"] if p["district"] == "RD_3B")
        panel = {f["id"]: f for f in get(client, f"/refineries/{plant['id']}{view}")["observed"]["figures"]}
        assert [(panel[i]["value"], panel[i]["period"], panel[i]["ref"], panel[i]["region"]) for i in ("gravity", "sulfur")] == [(texas[i]["value"], texas[i]["period"], texas[i]["ref"], "RD_3B") for i in ("gravity", "sulfur")]


def test_alaska_and_hawaii_have_stocks_of_their_own(client):
    """EIA's own figures for September 2026 and December 2019, in thousand barrels."""
    for query, alaska, hawaii, us in (("&at=2026-09-30", 939, 524, 80388), ("&at=2019-12-31", 1149, 611, 108529)):
        answer = get(client, f"/map/states?product=DISTILLATE{query}")
        states = {s["id"]: s for s in answer["states"]}
        assert [states[i]["stock"]["value"] for i in ("AK", "HI")] == [alaska / 1000, hawaii / 1000] and states["AK"]["name"] == "Alaska" and states["HI"]["region"] == "P5"
        assert answer["total"]["value"] == us / 1000 and answer["period"] == query[-10:] == states["AK"]["stock"]["period"]
        assert client.get("/api/lineage", params={"ref": states["AK"]["stock"]["ref"]}).json()["value"] == alaska / 1000


@pytest.mark.parametrize("product", ["DISTILLATE", "ULSD", "GASOLINE", "GASOLINE_BC", "RESID"])
@pytest.mark.parametrize("at", ["2026-09-30", "2019-12-31", "2005-06-30"])
def test_the_states_add_up_to_the_country(client, product, at):
    """So a state that EIA leaves blank held nothing. That is what the sum of the two parts of gasoline counts on."""
    answer = get(client, f"/map/states?product={product}&at={at}")
    values = [s["stock"]["value"] for s in answer["states"]]
    assert values == sorted(values, reverse=True) and sum(values) == pytest.approx(answer["total"]["value"], abs=0.03)
    assert {s["stock"]["data_class"] for s in answer["states"]} == {"DERIVED" if product == "GASOLINE" else "REPORTED"}


def test_gasoline_by_state_starts_with_the_month_in_which_eia_lists_both_parts(client):
    """EIA has blending components by state since January 2005. Finished gasoline alone must not pass for all gasoline, and not for its average of earlier years."""
    katrina, later = (get(client, f"/map/states?product=GASOLINE&at={at}") for at in ("2005-08-31", "2010-01-31"))
    assert katrina["total"]["value"] == pytest.approx(141.14) and all(x["avg"] is None and x["deviation"] is None for x in (katrina["total"], *(s["stock"] for s in katrina["states"])))
    assert later["total"]["avg"] == pytest.approx(167.72, abs=0.01)                                 # five Januaries, all with both parts
    for before in ("at=2004-12-31", "as_of=2004-12-31"):
        answer = client.get(f"/api/map/states?product=GASOLINE&{before}")
        assert answer.status_code == 404 and "only since January 2005" in answer.json()["error"]
        assert client.get(f"/api/map/states?product=GASOLINE_FIN&{before}").status_code == 200


def test_the_vocabulary_names_the_products_with_stocks_by_state(client):
    """So a screen never asks for what is not there."""
    known = {p["id"]: p["state_stocks"] for p in get(client, "/meta")["products"]}
    assert {"DISTILLATE", "ULSD", "GASOLINE", "GASOLINE_BC", "RESID"} <= {p for p, has in known.items() if has}
    assert {p: client.get(f"/api/map/states?product={p}").status_code == 200 for p in known} == known


def test_products_without_stocks_by_state_say_so(client):
    answer = client.get("/api/map/states?product=JET")
    assert answer.status_code == 404 and answer.json()["error"].startswith("EIA publishes no stocks of jet fuel by state.")


def test_basins_add_up_to_the_lower_48(client, repo):
    answer = get(client, "/map/basins")
    output = {b["id"]: b["output"] for b in answer["basins"]}
    obs = repo.table("steo_obs")
    whole = obs[(obs.source_series_id == "STEO.PAPR48NGOM.M") & (obs.period == answer["month"])].value.iloc[0] * 1000
    assert sum(v for k, v in output.items() if k not in {"GULF", "ALASKA"}) == pytest.approx(whole, abs=1)
    assert answer["month"] < answer["released"]


# ---------------------------------------------------------------------------
# Events and weather
# ---------------------------------------------------------------------------
def events_at(client: TestClient, query: str) -> dict[str, dict]:
    return {e["id"]: e for e in get(client, f"/map/events{query}")["events"]}


def test_harvey_shows_in_its_weeks_and_never_before_anyone_knew(client):
    """The first hurricane watch came on 23 August 2017. It came ashore in Texas late on the 25th, and the library ends the event on 20 October."""
    name = "hurricane-harvey-2017"
    for query in ("?at=2017-08-25", "?at=2017-08-31&freq=M", "?at=2017-09-15", "?at=2017-10-20"):
        e = events_at(client, query)[name]
        assert (e["basis"], e["state"] == "over") == ("storm", query.endswith("10-20")) and e["when"] == "26 August to 20 October 2017", query
        assert abs(e["lon"] + 96.9) < 0.3 and abs(e["lat"] - 28.0) < 0.3, "the strongest landfall is at Rockport, Texas"
        assert e["fact"]["date"] <= get(client, f"/map/events{query}")["end"] and e["fact"]["url"].startswith("https://")
    for query in ("?at=2017-08-18", "?at=2017-07-31&freq=M", "?at=2017-10-27", "?at=2017-11-30&freq=M", "?"):
        assert name not in events_at(client, query), query
    assert not [e for e in get(client, "/map/events?as_of=2017-08-18")["events"] if "Harvey" in e["title"]]
    seen = [e for e in get(client, "/map/events?as_of=2017-08-25")["events"] if "Harvey" in e["title"]]
    assert [(e["title"], e["state"], e["end"], e["regions"]) for e in seen] == [("Storm Harvey, Gulf Coast", "ahead", None, ["P3"])], "the name of the library, and its end, are hindsight"
    assert (seen[0]["when"], seen[0]["start"]) == ("Warnings since 23 August 2017", "2017-08-23"), "the day of the landfall was not known yet"
    assert seen[0]["fact"] is None and "came out later" in seen[0]["note"]


def test_a_past_view_of_the_map_tells_nothing_that_came_later(client):
    """The end, the later regions and the newer facts of the library stay hidden on every date."""
    for day in ("2005-09-01", "2012-10-31", "2019-06-25", "2020-04-22", "2021-02-20", "2022-08-10", "2026-03-20"):
        answer = get(client, f"/map/events?as_of={day}")
        assert answer["end"] <= day and answer["events"], day
        for e in answer["events"]:
            assert e["end"] is None and e["id"].startswith("event-") and len(e["regions"]) <= 1, (day, e["title"])
            assert e["fact"] is None or e["fact"]["date"] <= day
            assert "later" not in (e["place_note"] or "") and "no longer" not in (e["place_note"] or "")


def test_every_event_on_the_map_has_a_date_a_source_and_an_honest_place(client):
    plants = {p["id"]: p for p in get(client, "/map/refineries")["refineries"]}
    seen = set()
    for year in range(2005, 2027):
        for day in (f"{year}-03-01", f"{year}-06-30", f"{year}-09-30", f"{year}-12-20"):
            for e in get(client, f"/map/events?at={day}&freq=M")["events"]:
                seen.add(e["basis"])
                assert e["fact"] and e["fact"]["date"] and e["fact"]["source"] and e["when"], (day, e["title"])
                assert (e["lon"] is None) == (e["basis"] == "region")
                assert e["place_note"] or e["basis"] == "plant" or e["region"] in {None, "US"}, e
                if e["basis"] == "plant":
                    assert (e["lon"], e["lat"]) == (plants[e["refinery_id"]]["lon"], plants[e["refinery_id"]]["lat"])
    assert {"plant", "storm", "town", "region"} <= seen


def test_the_map_and_the_brief_agree_on_what_is_going_on(client, repo):
    from barrel.analytics.brief_events import recent

    here, brief = events_at(client, "?"), {r["id"]: r for r in recent(repo)}
    going = {i for i, r in brief.items() if r["end"] is None}
    assert going and going == set(here) - {i for i, e in here.items() if e["state"] != "on"}


def test_one_explosion_makes_one_mark(client):
    """The library holds the fire in Philadelphia as a market event and as an event at the plant."""
    found = [e for e in events_at(client, "?at=2019-06-28").values() if "Philadelphia" in f"{e['title']} {e['place']}"]
    assert [(e["id"], e["kind"], e["basis"]) for e in found] == [("pes-refinery-explosion-2019", "market", "town")]


def test_events_leave_the_map_when_no_source_says_more(client):
    """No source gives the attacks in the Red Sea an end. The library's last word on them is of 31 May 2024."""
    red_sea = lambda day: "red-sea-attacks-2023" in events_at(client, f"?at={day}")
    assert [red_sea(day) for day in ("2023-11-17", "2023-11-24", "2024-07-05", "2024-07-19", "2025-01-03")] == [False, True, True, False, False]


def feed(*alerts, available: bool = True):
    return SimpleNamespace(records=alerts, available=available, stale=False, retrieved_at="2026-01-02T12:00:00+00:00", error=None if available else "No answer.")


def warning(event: str, *states: str, geometry=None, level: str = "warning", severity: str = "Severe", starts: str = "2026-01-02T06:00:00-05:00", ends: str = "2026-01-03T06:00:00-05:00", waters=()):
    return SimpleNamespace(event=event, hazard=HAZARD_OF[event], level=level, severity=severity, states=states, waters=waters, geometry=geometry, area="Some county", starts_at=starts,
                           ends_at=ends, issued_at=starts, office="NWS", source_url="https://api.weather.gov/alerts/1")


def test_weather_is_one_mark_for_each_state_and_hazard():
    square = lambda lon, lat: {"type": "Polygon", "coordinates": [[[lon, lat], [lon + 1, lat], [lon + 1, lat + 1], [lon, lat + 1], [lon, lat]]]}
    answer = weather(feed(
        warning("Winter Storm Watch", "NV", "CA", level="watch"), warning("Blizzard Warning", "CA", severity="Extreme", starts="2026-01-02T01:00:00-08:00"),
        warning("Flood Warning", "TX", geometry=square(-96, 29)), warning("Flood Warning", "TX", geometry=square(-94, 29), ends="2026-01-03T11:30:00+00:00"),
        warning("Storm Warning", waters=("Gulf Coast waters",))))
    marks = {m["id"]: m for m in answer["marks"]}
    assert [m["id"] for m in answer["marks"]] == ["CA.winter", "TX.flood", "NV.winter"], "the most serious first"
    assert (marks["CA.winter"]["name"], marks["CA.winter"]["count"], marks["CA.winter"]["region"]) == ("Blizzard Warning", 2, "P5")
    assert marks["CA.winter"]["starts_at"] == "2026-01-02T01:00:00-08:00", "one in San Francisco is four in New York, so it comes before six in New York"
    assert (marks["TX.flood"]["lon"], marks["TX.flood"]["lat"], marks["TX.flood"]["is_outlined"]) == (-94.5, 29.5, True)
    assert marks["TX.flood"]["ends_at"] == "2026-01-03T11:30:00+00:00", "half past eleven in London comes after six in New York"
    assert not marks["NV.winter"]["is_outlined"] and -121 < marks["NV.winter"]["lon"] < -113
    assert answer["at_sea"] == [{"waters": "Gulf Coast waters", "name": "Storm Warning", "count": 1}] and answer["total"] == 5


def test_no_answer_from_the_weather_service_is_not_good_weather(client):
    silent = weather(feed(available=False))
    assert not silent["available"] and silent["reason"] == "No answer." and not silent["marks"]
    past = get(client, "/map/weather?as_of=2021-02-16")
    assert not past["available"] and not past["marks"] and "live" in past["reason"]
