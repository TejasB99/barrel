"""Live hazards must never mislead: old news is marked old, and silence is not good news.

The second half covers the storm history in ``data/geo/storms.json`` and the tool that builds it.
"""

from __future__ import annotations

import dataclasses
import json
import re
import sys
from datetime import datetime, timedelta, timezone

import httpx
import numpy as np
import pytest
import shapely

from barrel.config import PROJECT_ROOT, Settings
from barrel.connectors import hazards
from barrel.connectors.hazards import active_alerts, hurricane_category, tropical_systems
from barrel.store.raw import RawStore

sys.path.insert(0, str(PROJECT_ROOT / "tools"))
import build_storms  # noqa: E402

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def hours(n: float) -> str:
    """A time ``n`` hours from now, in the form NWS uses: local time with an offset."""
    return (NOW + timedelta(hours=n)).astimezone(timezone(timedelta(hours=-6))).isoformat()


def alert(event: str = "Winter Storm Warning", zones: tuple[str, ...] = ("TXZ213",), geometry: dict | None = None, **changes) -> dict:
    properties = {
        "@id": "https://api.weather.gov/alerts/urn:oid:1", "id": "urn:oid:1", "event": event, "status": "Actual", "messageType": "Alert",
        "areaDesc": "Harris", "geocode": {"SAME": ["048201"], "UGC": list(zones)}, "severity": "Severe", "certainty": "Likely", "urgency": "Expected",
        "headline": f"{event} issued by NWS Houston/Galveston TX", "senderName": "NWS Houston/Galveston TX",
        "sent": hours(-2), "effective": hours(-2), "onset": hours(-1), "expires": hours(6), "ends": hours(12), **changes,
    }
    return {"id": properties["@id"], "type": "Feature", "geometry": geometry, "properties": properties}


def alerts(*features: dict) -> httpx.Response:
    return httpx.Response(200, json={"type": "FeatureCollection", "updated": hours(0), "features": list(features)})


STORM = {
    "id": "al092021", "binNumber": "AT4", "name": "Ida", "classification": "HU", "intensity": "130", "pressure": "929",
    "latitudeNumeric": 28.5, "longitudeNumeric": -89.6, "movementDir": 315, "movementSpeed": 13, "lastUpdate": "2021-08-29T12:00:00.000Z",
    "publicAdvisory": {"advNum": "012A", "issuance": "2021-08-29T12:00:00.000Z", "url": "https://www.nhc.noaa.gov/text/MIATCPAT4.shtml"},
    "forecastGraphics": {"url": "https://www.nhc.noaa.gov/graphics_at4.shtml"}, "trackCone": {"kmzFile": "https://www.nhc.noaa.gov/cone.kmz"},
}


def storms(*items: dict) -> httpx.Response:
    return httpx.Response(200, json={"activeStorms": list(items)}, headers={"last-modified": "Sun, 29 Aug 2021 12:05:00 GMT"})


@pytest.fixture
def source(tmp_path):
    """``source(reply, ...)`` gives a store whose server answers with each reply in turn, then with errors."""
    settings = Settings(data_dir=tmp_path, host="127.0.0.1", port=0, eia_api_key=None, offline=False)

    def make(*replies) -> RawStore:
        queue = list(replies)

        def answer(request: httpx.Request) -> httpx.Response:
            store.seen.append(request)
            reply = queue.pop(0) if queue else httpx.Response(503)
            if isinstance(reply, Exception):
                raise reply
            return reply

        store = RawStore(settings, httpx.Client(transport=httpx.MockTransport(answer)))
        store.seen = []
        return store

    return make


def pretend_copy_is(store: RawStore, folder: str, name: str, age: timedelta) -> None:
    """Change the cache record, as if the last download had been that long ago."""
    entry = store.cached(folder, name)
    entry.checked_at = (NOW - age).isoformat()
    store._save(folder, entry)


# --- alerts ---------------------------------------------------------------------------

def test_only_events_that_matter_to_petroleum_are_kept(source):
    feed = active_alerts(source(alerts(alert("Ice Storm Warning"), alert("Small Craft Advisory"), alert("Air Quality Alert"),
                                       alert("Hurricane Watch"), alert("Storm Surge Warning", status="Test"))))
    assert [(a.event, a.hazard, a.level) for a in feed.records] == [("Ice Storm Warning", "winter", "warning"), ("Hurricane Watch", "tropical", "watch")]
    assert feed.available and not feed.stale and feed.error is None


def test_the_named_hazards_are_all_followed():
    for word in ("Hurricane", "Tropical Storm", "Storm Surge", "Winter Storm", "Ice Storm", "Extreme Cold", "Blizzard", "Freeze", "Flood", "High Wind"):
        assert f"{word} Warning" in hazards.HAZARD_OF
    assert all(event.rsplit(" ", 1)[1] in ("Warning", "Watch", "Advisory") for event in hazards.HAZARD_OF)
    assert sum(len(events) for events in hazards.EVENTS.values()) == len(hazards.HAZARD_OF), "no event is listed twice"


def test_zones_become_states_regions_and_waters(source):
    feed = active_alerts(source(alerts(alert(zones=("TXZ213", "LAC023", "GMZ335", "PRZ001")), alert(zones=("NYZ072", "ANZ335")),
                                       alert("Storm Warning", zones=("PKZ351",)))))
    first_zone = {a.zones[0]: a for a in feed.records}
    gulf, york, alaska = first_zone["TXZ213"], first_zone["NYZ072"], first_zone["PKZ351"]
    assert gulf.states == ("LA", "PR", "TX") and gulf.regions == ("P3",) and gulf.waters == ("Gulf Coast waters",)
    assert york.regions == ("P1", "P1B") and york.waters == ("Atlantic, Maine to North Carolina",)
    assert alaska.states == () and alaska.regions == () and alaska.waters == ("Pacific, Alaska",)


def test_record_carries_its_source_and_times_in_utc(source):
    shape = {"type": "Polygon", "coordinates": [[[-95.123456, 29.1], [-95.0, 29.2], [-95.1, 29.3], [-95.123456, 29.1]]]}
    a = active_alerts(source(alerts(alert("Flood Warning", geometry=shape)))).records[0]
    assert a.source_url == "https://api.weather.gov/alerts/urn:oid:1"
    assert datetime.fromisoformat(a.issued_at) == NOW - timedelta(hours=2) and a.issued_at.endswith("+00:00")
    assert abs(datetime.fromisoformat(a.retrieved_at) - datetime.now(timezone.utc)) < timedelta(minutes=5)        # the tests before this one can take longer
    assert a.geometry["coordinates"][0][0] == [-95.123, 29.1]
    json.dumps(dataclasses.asdict(a))


def test_most_serious_alerts_come_first(source):
    feed = active_alerts(source(alerts(alert("Cold Weather Advisory", severity="Moderate"), alert("Winter Storm Watch"), alert("Flood Warning"),
                                       alert("Hurricane Warning", severity="Extreme"))))
    assert [a.event for a in feed.records] == ["Hurricane Warning", "Flood Warning", "Winter Storm Watch", "Cold Weather Advisory"]


# --- when things go wrong -----------------------------------------------------------------

def test_a_failed_refresh_returns_the_last_copy_marked_stale(source):
    store = source(alerts(alert("Blizzard Warning"), alert("Flood Warning", ends=hours(1))), httpx.ReadTimeout("too slow"))
    first = active_alerts(store)
    pretend_copy_is(store, "nws_alerts", "active.json", timedelta(hours=2))
    later = active_alerts(store, now=NOW + timedelta(hours=2))
    assert not first.stale and len(first.records) == 2
    assert later.available and later.stale and "too slow" in later.error
    assert [a.event for a in later.records] == ["Blizzard Warning"], "an alert that has ended is not shown as active"
    assert later.records[0].stale and later.retrieved_at == (NOW - timedelta(hours=2)).isoformat()


def test_without_any_copy_the_answer_is_unknown_not_empty(source):
    for feed in (active_alerts(source(httpx.ConnectError("no network"))), tropical_systems(source(httpx.Response(404)))):
        assert not feed.available and feed.stale and feed.error and feed.records == ()


@pytest.mark.parametrize("content", [b"", b"<html>Down for maintenance</html>", b"[]", b"null", b'{"features": 3, "activeStorms": 3}',
                                     b'{"features": [{"properties": null}], "activeStorms": [{"name": "Ida"}]}', b'{"features": [7], "activeStorms": [7]}'])
def test_a_strange_reply_never_raises_and_never_looks_like_good_news(source, content):
    for fetch in (active_alerts, tropical_systems):
        feed = fetch(source(httpx.Response(200, content=content)))
        assert not feed.available and feed.error


def test_one_unreadable_alert_does_not_hide_the_others(source):
    feed = active_alerts(source(alerts(alert("Flood Warning"), alert("Freeze Warning", sent="yesterday"))))
    assert [a.event for a in feed.records] == ["Flood Warning"]
    assert feed.available and "1 of 2 items could not be read" in feed.error


def test_the_source_is_asked_at_most_once_in_fifteen_minutes(source):
    store = source(alerts(alert()), alerts())
    assert [len(active_alerts(store).records) for _ in range(3)] == [1, 1, 1] and len(store.seen) == 1
    pretend_copy_is(store, "nws_alerts", "active.json", timedelta(minutes=16))
    assert active_alerts(store).records == () and len(store.seen) == 2


def test_after_a_failure_it_waits_before_asking_again(source):
    store = source(httpx.ConnectError("no network"), alerts(alert()))
    assert not active_alerts(store).available and not active_alerts(store).available
    assert len(store.seen) == 1, "a page must not hang on every load while the source is down"


def test_offline_mode_marks_an_old_copy(source):
    online = source(storms(STORM))
    tropical_systems(online)
    pretend_copy_is(online, "nhc_live", "current_storms.json", timedelta(days=3))
    offline = RawStore(dataclasses.replace(online.settings, offline=True))
    feed = tropical_systems(offline)
    assert feed.available and feed.stale and "old" in feed.error and feed.records[0].name == "Ida"


def test_requests_name_the_application_and_nothing_personal(source):
    store = source(alerts(), storms())
    active_alerts(store)
    tropical_systems(store)
    weather_service, hurricane_center = store.seen
    assert weather_service.headers["user-agent"] == "barrel-local-app"
    assert weather_service.url.host == "api.weather.gov" and set(weather_service.url.params) == {"status", "message_type", "event"}
    assert set(weather_service.url.params["event"].split(",")) == set(hazards.HAZARD_OF)
    assert str(hurricane_center.url) == hazards.STORMS_URL and "httpx" in hurricane_center.headers["user-agent"]


def test_weather_is_never_presented_as_refinery_status(source):
    assert "does not show whether any refinery" in active_alerts(source(alerts(alert()))).note
    fields = {f.name for kind in (hazards.WeatherAlert, hazards.TropicalSystem) for f in dataclasses.fields(kind)}
    assert not [f for f in fields if re.search("refiner|outage|operating|capacity", f)]


# --- tropical systems now -------------------------------------------------------------------

def test_storm_numbers_sent_as_text_are_read(source):
    feed = tropical_systems(source(storms(STORM)))
    s = feed.records[0]
    assert (s.id, s.name, s.basin, s.status, s.wind_kt, s.category, s.pressure_mb) == ("AL092021", "Ida", "Atlantic", "Hurricane", 130, 4, 929)
    assert (s.lat, s.lon, s.heading_deg, s.speed_mph) == (28.5, -89.6, 315, 13)
    assert s.issued_at == "2021-08-29T12:00:00+00:00" and s.advisory == "012A" and s.track_kmz is None
    assert feed.issued_at == "2021-08-29T12:05:00+00:00"


def test_atlantic_storms_come_first_and_gaps_stay_empty(source):
    pacific = {**STORM, "id": "ep012021", "name": "Andres", "intensity": "140"}
    weak = {"id": "al102021", "name": "Ten", "classification": "TD", "intensity": "", "pressure": None}
    feed = tropical_systems(source(storms(pacific, weak, STORM)))
    assert [s.name for s in feed.records] == ["Ida", "Ten", "Andres"]
    assert feed.records[1].wind_kt is None and feed.records[1].category is None and feed.records[1].issued_at is None


def test_a_quiet_ocean_is_an_answer(source):
    feed = tropical_systems(source(storms()))
    assert feed.available and feed.records == () and feed.error is None


@pytest.mark.parametrize(("wind", "category"), [(None, None), (63, None), (64, 1), (82, 1), (83, 2), (95, 2), (96, 3), (112, 3), (113, 4), (136, 4), (137, 5)])
def test_hurricane_categories(wind, category):
    assert hurricane_category(wind) == category


# --- storm history: the tool ------------------------------------------------------------------

BEST_TRACK = """\
AL092021,                IDA,      4,
20210829, 1200,  , HU, 28.5N,  89.6W, 130,  929,  110,  100,   60,   80,   70,   60,   40,   60,   45,   35,   20,   30,   10,
20210829, 1655, L, HU, 29.1N,  90.2W, 130,  931,  110,  100,   60,   80,   70,   60,   40,   60,   45,   35,   20,   30,   10,
20210830, 0000,  , HU, 29.9N,  90.6W, 105,  944,  110,  100,   60,   80,   70,   60,   40,   60,   45,   35,   20,   30,   10,
20210904, 1200,  , EX, 48.7N,   1.5E, -99, -999, -999, -999, -999, -999, -999, -999, -999, -999, -999, -999, -999, -999, -999,
"""


def test_best_track_rows_are_read_exactly():
    (ida,) = build_storms.parse_hurdat2(BEST_TRACK)
    assert (ida.id, ida.name, len(ida.fixes)) == ("AL092021", "Ida", 4)
    landfall = ida.fixes[1]
    assert (landfall.landfall, landfall.lon, landfall.lat, landfall.wind_kt, landfall.pressure_mb) == (True, -90.2, 29.1, 130, 931)
    assert landfall.at == datetime(2021, 8, 29, 16, 55, tzinfo=timezone.utc)
    last = ida.fixes[3]
    assert (last.lon, last.wind_kt, last.pressure_mb) == (1.5, None, None), "missing codes are not measurements"


@pytest.mark.parametrize("broken", [BEST_TRACK.replace("     4,", "     5,"), BEST_TRACK.replace("     4,", "     3,"), BEST_TRACK.replace(" HU,", " XX,"), "<html></html>"])
def test_a_damaged_best_track_file_is_refused(broken):
    with pytest.raises(ValueError):
        list(build_storms.parse_hurdat2(broken))


def test_newest_edition_goes_by_season_then_upload_date():
    row = '<a href="{0}">x</a></td><td align="right">{1}  </td>'
    listing = "\n".join(row.format(*f) for f in [
        ("hurdat2-1851-2025-02272026.txt", "2026-03-05 16:03"), ("hurdat2-1851-2025-092326.txt", "2026-09-30 18:37"),
        ("hurdat2-atl-1851-2023-042624.txt", "2026-12-01 15:01"), ("hurdat2-format-atlantic.pdf", "2026-12-05 17:32")])
    assert build_storms.newest_edition(listing) == "hurdat2-1851-2025-092326.txt"


def test_closest_approach_is_found_between_two_recorded_positions():
    """A fast storm can pass the coast between two positions that are six hours apart."""
    coast = {"P3": build_storms.flatten(shapely.box(-91, 29, -90, 30))}
    def passing(wind):
        fix = lambda hour, lon: build_storms.Fix(datetime(2021, 8, 29, hour, tzinfo=timezone.utc), False, "TS", lon, 28.0, wind, 1000)
        return build_storms.Storm("AL012021", "Test", [fix(0, -94.5), fix(6, -86.5)])
    (near,) = build_storms.near_coasts(passing(50), coast)
    assert near["closest_nm"] == pytest.approx(60, abs=1), "one degree of latitude"
    assert (near["region"], near["max_wind_kt"], near["from"], near["to"]) == ("P3", 50, "2021-08-29T01:00Z", "2021-08-29T05:00Z")
    assert build_storms.near_coasts(passing(30), coast) == []


# --- storm history: the file ---------------------------------------------------------------------

STORMS_FILE = PROJECT_ROOT / "data" / "geo" / "storms.json"


@pytest.fixture(scope="module")
def history() -> dict[str, dict]:
    if not STORMS_FILE.exists():
        pytest.skip("Run tools/build_storms.py first.")
    return {f["properties"]["id"]: f for f in json.loads(STORMS_FILE.read_text(encoding="utf-8"))["features"]}


def test_every_track_is_complete_and_meets_the_rule(history):
    assert STORMS_FILE.stat().st_size < 700_000 and len(history) > 100
    for sid, f in history.items():
        p, line = f["properties"], f["geometry"]["coordinates"]
        assert re.fullmatch(r"AL\d{6}", sid) and p["year"] == int(sid[-4:]) >= 2000
        assert len(line) == len(p["times"]) == len(p["wind_kt"]) == len(p["pressure_mb"]) == len(p["status"]) > 1
        assert p["times"] == sorted(set(p["times"]))
        assert p["max_wind_kt"] == max(w for w in p["wind_kt"] if w is not None)
        assert p["near"] and all(n["closest_nm"] <= 150 and n["max_wind_kt"] >= 34 and n["from"] <= n["to"] for n in p["near"])
        assert all(x["time"] in p["times"] for x in p["landfalls"])
        assert np.all(np.abs(np.array(line)) <= [180, 90])


#: US landfalls as the National Hurricane Center describes them in its report on each storm.
@pytest.mark.parametrize(("sid", "expected"), [
    ("AL122005", [("2005-08-25T22:30Z", "FL", 70, 1), ("2005-08-29T11:10Z", "LA", 110, 3), ("2005-08-29T14:45Z", "LA", 105, 3)]),   # Katrina
    ("AL182005", [("2005-09-24T07:40Z", "LA", 100, 3)]),                                                                          # Rita
    ("AL092008", [("2008-09-13T07:00Z", "TX", 95, 2)]),                                                                           # Ike
    ("AL102010", []),                                                                       # Hermine came ashore in Mexico, 32 nautical miles from Texas
    ("AL182012", [("2012-10-29T23:30Z", "NJ", 70, None)]),                                  # Sandy was no longer a hurricane
    ("AL092017", [("2017-08-26T03:00Z", "TX", 115, 4), ("2017-08-26T06:00Z", "TX", 105, 3), ("2017-08-30T08:00Z", "LA", 40, None)]),  # Harvey
    ("AL132020", [("2020-08-27T06:00Z", "LA", 130, 4)]),                                                                          # Laura
    ("AL092021", [("2021-08-29T16:55Z", "LA", 130, 4)]),                                                                          # Ida
    ("AL022024", [("2024-07-08T08:40Z", "TX", 80, 1)]),                                                                           # Beryl
])
def test_us_landfalls_match_the_official_reports(history, sid, expected):
    found = [(x["time"], x["state"], x["wind_kt"], x["category"]) for x in history[sid]["properties"]["landfalls"] if x["state"]]
    assert found == expected


@pytest.mark.parametrize(("season", "count"), [(2020, 11), (2021, 8)])
def test_landfalling_storms_match_noaas_season_summaries(history, season, count):
    ashore = {sid for sid, f in history.items() if f["properties"]["year"] == season
              for x in f["properties"]["landfalls"] if x["region"] and x["status"] in ("TS", "HU", "SS")}
    assert len(ashore) == count
