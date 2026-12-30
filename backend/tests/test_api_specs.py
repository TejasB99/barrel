"""The gasoline specification endpoints, through the real application and the real dataset."""

import json
import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

from barrel.analytics import specs as S
from barrel.api.main import create_app
from barrel.api.routers import specs as R
from barrel.config import get_settings

pytestmark = pytest.mark.data
PATHS = {"/api/specs/options", "/api/specs/map", "/api/specs/calendar", "/api/specs/changes", "/api/specs/area/{id}", "/api/specs/compatibility", "/api/specs/fragmentation"}


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


def read(r) -> dict:
    """The body of a good answer. ``NaN`` and ``Infinity`` are not JSON, and a browser refuses them."""
    assert r.status_code == 200, r.text[:500]

    def refuse(name: str):
        raise AssertionError(f"{name} in the answer")

    return json.loads(r.text, parse_constant=refuse)


def get(client, path: str, **params) -> dict:
    return read(client.get(f"/api/specs{path}", params=params))


def check(client, area: str, when: str | None = None, **body) -> dict:
    return read(client.post("/api/specs/compatibility", json={"area": area, "date": when, **body}))


def test_the_router_loads_and_its_names_are_unique(client):
    assert client.app.state.failed_routers.get("specs") is None
    schema = client.get("/api/openapi.json").json()
    assert {p for p in schema["paths"] if p.startswith("/api/specs")} == PATHS and "post" in schema["paths"]["/api/specs/compatibility"]
    models = [name for name, x in vars(R).items() if isinstance(x, type) and x.__module__ == R.__name__]
    assert all(name.startswith("Spec") for name in models) and set(models) <= set(schema["components"]["schemas"]) and not [n for n in schema["components"]["schemas"] if "routers__specs" in n]


@pytest.mark.parametrize("as_of", [None, "2026-12-20", "2025-06-01", "2019-03-01"])
def test_every_endpoint_answers_now_and_in_the_past(client, as_of):
    when = {"as_of": as_of} if as_of else {}
    today = as_of or "2026-12-29"
    options, shown = get(client, "/options", **when), get(client, "/map", **when)
    assert options["date"] == shown["date"] == today and [a["id"] for a in options["areas"]] == [a["id"] for a in shown["areas"]]
    assert get(client, "/calendar", **when)["areas"] and get(client, "/fragmentation", **when)["regions"][0]["id"] == "US"
    assert get(client, "/area/17031", **when)["date"] == today and get(client, "/changes", first="2018-04-30", last="2018-05-01", **when)["areas"]
    r = client.post("/api/specs/compatibility", json={"area": "17031", "rvp": 9.0}, params=when)
    assert read(r)["date"] == today
    law = [n for n in shown["notices"] if n["kind"] == "law"]
    assert bool(law) is (as_of is None)                                         # nobody knew the law of 23 December 2026 before


def test_the_screen_opens_on_the_situation_of_today(client):
    """29 December 2026: Phoenix is under a waiver until 15 January 2027, and a new law on 10 to 15% ethanol is six days old."""
    shown = get(client, "/map")
    phoenix = next(a for a in shown["areas"] if a["id"] == "AZ-phoenix")
    assert (phoenix["class_id"], phoenix["until"], phoenix["next"]["date"], phoenix["rule"]["action"]) == ("13.5/14.5", "2027-01-15", "2027-01-16", "lifted")
    waiver, law = shown["notices"]
    assert waiver["title"] == "State plan limits: Arizona, until 15 January 2027" and waiver["states"] == ["AZ"] and waiver["source_ids"]
    assert law["title"] == "Since 23 December 2026 the ethanol allowance covers 10 to 15% ethanol too" and "open legal question" in law["text"]
    papers = {s["id"]: s["title"] for s in shown["sources"]}
    assert set(waiver["source_ids"]) | set(law["source_ids"]) <= set(papers) and any(x.startswith("HR11270") for x in law["source_ids"])          # the letter and the law themselves
    assert get(client, "/calendar")["year"] == get(client, "/fragmentation")["year"] == 2027              # the summer that comes next
    assert [check(client, "04013", d, rvp=13.5)["answer"] for d in ("2026-12-29", "2027-01-15", "2027-01-16")] == ["yes", "yes", "no"]
    assert "until they are used up" in check(client, "04013", "2027-01-16", rvp=13.5)["cautions"][0] == get(client, "/area/AZ-phoenix", date="2027-01-16")["cautions"][0]


def test_the_map_can_draw_every_county(client):
    shapes = json.loads((get_settings().geo_dir / "base" / "us_counties.geojson").read_text(encoding="utf-8"))["features"]
    drawn = sorted(f for a in get(client, "/map", date="2027-07-15")["areas"] for f in a["counties"])
    assert drawn == sorted(f["properties"]["fips"] for f in shapes)


def test_the_strip_under_the_map_covers_the_year(client):
    """The slider reads the legend of every day from these spans, so on the day of the map they must agree with its own figures."""
    for when in ("2027-07-15", "2025-05-10", "2024-02-29", "2016-07-15"):
        shown = get(client, "/map", date=when)
        spans, turning = shown["spans"], {t["date"] for t in shown["turns"]}
        assert (spans[0]["start"], spans[-1]["end"]) == (f"{when[:4]}-01-01", f"{when[:4]}-12-31")
        assert all(date.fromisoformat(b["start"]).toordinal() - date.fromisoformat(a["end"]).toordinal() == 1 for a, b in zip(spans, spans[1:]))
        assert turning <= {s["start"] for s in spans}                           # a rule can also change while its limit stays
        for s in spans:
            assert sum(c["areas"] for c in s["classes"]) == len(shown["areas"]) and sum(c["share"]["value"] for c in s["classes"]) == pytest.approx(100, abs=0.1)
        now = next(s for s in spans if s["start"] <= when <= s["end"])
        assert {c["id"]: (c["areas"], c["share"]["value"]) for c in now["classes"]} == {c["id"]: (c["areas"], c["share"]["value"]) for c in shown["classes"] if c["areas"]}


def test_the_longest_id_of_an_area_is_accepted(client):
    """An area with dates of its own has a long id. Both questions about one area have to take what the map gives."""
    id_ = max((a["id"] for a in get(client, "/options", date="2026-07-15")["areas"]), key=len)
    assert len(id_) > 60 and get(client, f"/area/{id_}", date="2026-07-15")["id"] == id_ == check(client, id_, "2026-07-15", rvp=7.0)["area"]["id"]


def test_the_answer_for_every_area_can_go_on_the_map(client):
    """The map of a blend and the question for one area must never disagree."""
    shown, blend = get(client, "/map", date="2027-07-15"), {"type": "CBOB", "rvp": 7.8}
    there = check(client, "IL-chicago", "2027-07-15", **blend)["elsewhere"]
    assert set(there["answers"]) == {a["id"] for a in shown["areas"]} and {a["id"] for a in there["areas"]} == {k for k, v in there["answers"].items() if v == "yes"}
    assert set(there["answers"].values()) == {"yes", "no", "unknown"}
    for id_ in ("IL-chicago", "TX-el-paso", "FL", "AK", "CA-central-coast", "MN"):
        assert check(client, id_, "2027-07-15", **blend)["answer"] == there["answers"][id_], id_


def test_the_area_with_the_longest_name_opens(client):
    """Ids are made from names, and the longest one passed the limit of the endpoint once."""
    longest = max((x["id"] for x in client.get("/api/specs/options").json()["areas"]), key=len)
    assert client.get(f"/api/specs/area/{longest}").status_code == 200


def test_every_area_fits_its_model(repo):
    """A field that is empty where the model wants a value would reach the user as an error."""
    blends = (S.Blend("CBOB", 9.0), S.Blend("RBOB", None, ethanol=15.0), S.Blend("CARBOB", 5.99, sulfur=20.0))
    for when, step in ((date(2027, 5, 10), 1), (date(2026, 9, 5), 3), (date(2021, 5, 15), 8)):
        for k, area in enumerate(S.options(repo, when)["areas"][::step]):
            assert R.SpecAreaResponse(**S.area_on(repo, area["id"], when)).id == area["id"]
            assert R.SpecBlendResponse(**S.check_blend(repo, area["id"], blends[k % 3], when)).area.id == area["id"]
    for year in (2015, 2018, 2022, 2026, 2028, 2031):
        assert R.SpecCalendarResponse(**S.calendar(repo, year)).year == year
    for level in ("refinery", "terminal", "retail"):
        assert R.SpecMapResponse(**S.map_on(repo, date(2021, 5, 15), level)).level == level and R.SpecFragmentationResponse(**S.fragmentation(repo, 2024, level)).level == level


def test_the_screen_can_explain_its_words_and_its_gaps(client):
    found = get(client, "/options")
    words, known = {t["term"]: t for t in found["terms"]}, {s["id"] for s in found["sources"]}
    assert {"RVP", "RBOB", "CBOB", "Conventional gasoline", "Reformulated gasoline", "E10", "E15"} <= set(words) and all(t["text"] and set(t["source_ids"]) <= known for t in words.values())
    assert any("law" in x["topic"] for x in found["open_points"]) and all(x["why"] for x in found["open_points"])           # the new law and the states' own rules


def test_the_form_starts_with_the_pressure_of_each_type(client):
    """An ordinary barrel of each type is legal in summer where the trade sends it, and 0.4 psi more is not."""
    usual = {t["id"]: t["usual_rvp"] for t in get(client, "/options")["types"]}
    assert usual == {"CBOB": 9.0, "RBOB": 7.4, "CONVENTIONAL": 10.0, "RFG": 7.4, "CARBOB": 5.99, "CALIFORNIA": 7.2, "AZRBOB": 5.7, "ARIZONA": 7.0}
    homes = {"CBOB": "FL", "CONVENTIONAL": "FL", "RBOB": "IL-chicago", "RFG": "IL-chicago", "CARBOB": "CA-los-angeles-and-imperial", "CALIFORNIA": "CA-los-angeles-and-imperial", "AZRBOB": "AZ-phoenix", "ARIZONA": "AZ-phoenix"}
    for type_, area in homes.items():
        blend = {"type": type_, "when": "2027-07-15"}
        assert check(client, area, rvp=usual[type_], **blend)["answer"] == "yes" and check(client, area, rvp=usual[type_] + 0.4, **blend)["answer"] == "no", type_


def test_the_form_reaches_every_check(client):
    base = {"area": "36001", "when": "2027-07-01"}
    assert check(client, **base, rvp=9.0)["answer"] == "no" and check(client, **base, rvp=9.0, rvp_after_ethanol=True)["answer"] == "yes"
    assert check(client, **base, rvp=9.0, type="RBOB")["answer"] == "yes"       # the trade states this type after ethanol
    assert check(client, **base, rvp=7.8, sulfur=96)["rule"]["id"] == "sulfur" and check(client, **base, rvp=8.0, ethanol=0)["answer"] == "yes"
    minnesota = {"area": "MN", "when": "2027-07-01", "rvp": 8.8, "ethanol": 0}
    assert check(client, **minnesota)["answer"] == "no" and check(client, **minnesota, octane="PREMIUM")["answer"] == "unknown"
    assert [check(client, "OH", "2027-05-15", rvp=13.5, level=level)["answer"] for level in ("terminal", "retail")] == ["no", "unknown"]
    silent = check(client, "WA", "2027-07-01", rvp=7.0)
    assert silent["answer"] == "yes" and next(x for x in silent["layers"] if x["id"] == "commercial")["answer"] == "unknown" and silent["pipelines"][0]["public"] is False


@pytest.mark.parametrize("path, params, status, words", [
    ("/map", {"date": "2014-01-01"}, 422, "cover 1 January 2015"), ("/map", {"date": "tomorrow"}, 422, "date"), ("/map", {"level": "ship"}, 422, "level"), ("/calendar", {"year": 1999}, 422, "Choose a year"),
    ("/fragmentation", {"year": 2050}, 422, "Choose a year"), ("/area/TX", {}, 422, "TX-houston"), ("/area/ZZ", {}, 404, "no gasoline area"), ("/changes", {"first": "2027-06-01", "last": "2027-05-01"}, 422, "later than the first"),
    ("/changes", {"first": "2027-06-01"}, 422, "last"),
])
def test_a_bad_question_gets_a_plain_answer(client, path, params, status, words):
    r = client.get(f"/api/specs{path}", params=params)
    assert r.status_code == status and words in r.json()["error"], r.text[:300]


@pytest.mark.parametrize("body, status, words", [
    ({}, 422, "area"), ({"area": "17031", "type": "DIESEL"}, 422, "type"), ({"area": "17031", "rvp": 50}, 422, "at most 20 psi"), ({"area": "17031", "ethanol": 99}, 422, "between 0 and 85"),
    ({"area": "17031", "sulfur": -3}, 422, "Sulfur"), ({"area": "99999"}, 404, "no gasoline area"), ({"area": "17031", "surprise": 1}, 422, "surprise"), ({"area": "17031", "date": "2050-01-01"}, 422, "Choose a date"),
    ({"area": "x" * 200}, 422, "area"),
])
def test_a_blend_that_makes_no_sense_is_refused(client, body, status, words):
    r = client.post("/api/specs/compatibility", json=body)
    assert r.status_code == status and words in r.json()["error"], r.text[:300]


def test_an_edited_rule_file_shows_at_once(client, monkeypatch):
    """Somebody may correct a rule while the server runs. An answer that was kept must not outlive it."""
    asked, real = [], S.map_on
    monkeypatch.setattr(S, "map_on", lambda *a: asked.append(a) or real(*a))
    get(client, "/map", date="2027-08-03"), get(client, "/map", date="2027-08-03")
    assert len(asked) == 1
    monkeypatch.setattr(S, "stamp", lambda: (1, 2))
    get(client, "/map", date="2027-08-03")
    assert len(asked) == 2


def test_a_repeated_question_is_answered_at_once(client):
    asks = (lambda: client.get("/api/specs/options"), lambda: client.get("/api/specs/map"), lambda: client.get("/api/specs/calendar"), lambda: client.get("/api/specs/fragmentation"), lambda: client.get("/api/specs/area/IL-chicago"),
            lambda: client.post("/api/specs/compatibility", json={"area": "17031", "rvp": 9.0}))
    for ask in asks:
        assert ask().status_code == 200
        best = min(_seconds(ask) for _ in range(5))
        assert best < 0.1, best


def _seconds(ask) -> float:
    """Processor time. Clock time would also count the wait for other programs on a busy computer."""
    start = time.process_time()
    ask()
    return time.process_time() - start
