"""The scenario endpoints, through the real application.

Most tests use the made-up market of ``scenario_market.py``. Those marked ``data`` use the real dataset.
"""

from __future__ import annotations

import json
import os

import pytest
import scenario_market as K
from fastapi.testclient import TestClient

from barrel.api import deps
from barrel.api.main import create_app
from barrel.api.routers import scenarios as S
from barrel.scenario import saved
from barrel.scenario.baseline import get_baseline
from barrel.scenario.shocks import SHOCK_NAMES, Scenario

CUT = {"type": "corridor_cut", "destination": "P1", "product": "DISTILLATE", "size": 100, "days": 14}
OUTAGE = {"type": "refinery_outage", "region": "P3", "capacity_kbd": 300, "days": 14}
ENDPOINTS = {
    ("get", "/api/scenario/templates"), ("get", "/api/scenario/options"), ("post", "/api/scenario/run"), ("post", "/api/scenario/compare"), ("post", "/api/scenario/reverse"),
    ("get", "/api/scenario/saved"), ("post", "/api/scenario/saved"), ("get", "/api/scenario/saved/{id}"), ("put", "/api/scenario/saved/{id}"), ("delete", "/api/scenario/saved/{id}"),
}


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """Saved scenarios go to a temporary folder, never to the user's own."""
    monkeypatch.setattr(saved, "folder", lambda: tmp_path / "scenarios")
    return tmp_path / "scenarios"


@pytest.fixture
def web(app, make_repo, monkeypatch, folder):
    """The application on the made-up market."""
    market = K.market(make_repo, monkeypatch)
    monkeypatch.setitem(app.dependency_overrides, deps.repo_at, lambda: market)
    return TestClient(app)


@pytest.fixture
def real(app, folder):
    """The application on the real dataset."""
    return TestClient(app)


def body(*shocks, name="Test", **kw) -> dict:
    return {"name": name, "shocks": list(shocks), **kw}


def send(web, path: str, payload: dict, method: str = "post") -> dict:
    r = web.request(method, f"/api/scenario{path}", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def cell(result: dict, region: str, product: str) -> dict:
    return next(c for c in result["cells"] if (c["region"], c["product"]) == (region, product))


def test_the_router_loads_with_every_endpoint(app):
    assert "scenarios" not in app.state.failed_routers
    paths = app.openapi()["paths"]
    assert {(method, path) for path, item in paths.items() if path.startswith("/api/scenario/") for method in item} == ENDPOINTS
    names = app.openapi()["components"]["schemas"]
    assert not [n for n in names if "__" in n and "scenario" in n.lower()]          # if another router used one of these names, both would get long names, which break the browser's types


# ---------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------
def test_a_run_returns_everything_the_screen_draws(web):
    x = send(web, "/run", body(CUT, responses=[]))
    assert cell(x, "P1", "DISTILLATE")["gap"] == pytest.approx(-1.4, abs=1e-12) and x["accounting"]["closes"] and x["accounting"]["largest_error"] < 1e-9
    days = len(x["dates"])
    assert days == 121 and len(x["paths"]) == len(x["cells"]) == len(x["balances"]) == 24                                # five regions and the US, by four products
    for p in x["paths"]:
        assert all(len(p[k]) == days for k in ("baseline", "scenario", "no_response", "low", "high", "change", "change_low", "change_high", "normal_low", "normal_high", "normal"))
    for b in x["balances"]:
        assert all(len(r[k]) == len(x["periods"]) for r in b["rows"] for k in ("baseline", "scenario", "change"))
    assert x["focus"]["region"] == "P1" and x["shocks"][0]["label"] == "East Coast distillate receipts 100 kb/d lower" and x["data_class"] == "SCENARIO"


def test_a_result_can_be_sent_back_and_edited(web):
    first = send(web, "/run", body(OUTAGE))
    again = send(web, "/run", first["scenario"])
    assert cell(again, "P3", "GASOLINE") == cell(first, "P3", "GASOLINE") and again["scenario"] == first["scenario"]
    # The suggested responses, sent back as the user's own, give the same result.
    own = send(web, "/run", {**first["scenario"], "responses": [r["spec"] for r in first["responses"]]})
    assert cell(own, "P3", "GASOLINE") == cell(first, "P3", "GASOLINE") and not any(r["suggested"] for r in own["responses"])
    off = send(web, "/run", {**first["scenario"], "responses": [{**r["spec"], "enabled": False} for r in first["responses"]]})
    assert cell(off, "P3", "GASOLINE")["gap"] == pytest.approx(cell(first, "P3", "GASOLINE")["gap_no_response"])


def test_a_quick_answer_is_the_full_one_without_its_band(web):
    """The screen shows it first. Every figure that does not need the random draws is already the final one."""
    quick, full = (send(web, f"/run?quick={x}", body(OUTAGE, share_loss=True)) for x in ("true", "false"))
    assert quick["band"] is None and not quick["sensitivity"]["rows"] and full["band"]["draws"] == 500 and full["sensitivity"]["rows"]
    for part in ("dates", "balances", "corridors", "production", "downstream", "responses", "fixes", "assumptions", "overlay", "shocks", "window", "largest", "headline", "warnings", "accounting"):
        assert quick[part] == full[part], part
    central = lambda x: [{k: v for k, v in c.items() if k not in {"gap_low", "gap_high"}} for c in x["cells"]]
    assert central(quick) == central(full) and [p["scenario"] for p in quick["paths"]] == [p["scenario"] for p in full["paths"]]
    # The words keep their places while the band is still to come, so nothing on the screen jumps.
    assert [[f["id"] for f in r["facts"]] for r in quick["readings"]] == [[f["id"] for f in r["facts"]] for r in full["readings"]]
    assert {f["id"] for r in quick["readings"] for f in r["facts"] if f["text"] is None} == {"band"} and all(f["text"] for r in full["readings"] for f in r["facts"])


def test_a_comparison_shows_what_each_run_shows(web):
    """The comparison begins with the same central case as a run of its own."""
    a, b = body(CUT, name="Short"), body(OUTAGE, name="Outage", share_loss=True)
    both, alone = send(web, "/compare", {"scenarios": [a, b]}), [send(web, "/run?quick=true", x) for x in (a, b)]
    for x, y in zip(both["scenarios"], alone):
        for c in x["cells"]:
            assert c["gap"] == pytest.approx(cell(y, c["region"], c["product"])["gap"]) and c["recovery_date"] == cell(y, c["region"], c["product"])["recovery_date"]


@pytest.mark.parametrize("payload, status, words", [
    (body({**OUTAGE, "days": 999}), 422, "length must be between 1 and 180 days"),
    (body({"type": "refinery_outage", "refinery_id": "nowhere"}), 404, "no refinery with this id"),
    (body({"type": "meteor"}), 422, "does not match any of the expected tags"),
    (body(CUT, colour="red"), 422, "Extra inputs are not permitted"),
    (body({**CUT, "start": "soon"}), 422, "valid date"),
    (body({**CUT, "destination": "P9"}), 422, "destination"),
    (body(CUT, name=""), 422, "Give the scenario a name"),
])
def test_a_bad_request_is_explained(web, payload, status, words):
    r = web.post("/api/scenario/run", json=payload)
    assert r.status_code == status and words in r.json()["error"], r.text


@pytest.mark.parametrize("number", ["NaN", "Infinity", "1e999"])
def test_a_number_that_is_not_finite_is_refused_in_plain_words(web, number):
    for text in ('{"name": "Odd", "shocks": [{"type": "import_cut", "size": %s}]}', '{"name": "Odd", "shocks": [{"type": "import_cut"}], "overrides": [{"id": "shock.s1.size", "central": %s}]}'):
        r = web.post("/api/scenario/run", content=text % number, headers={"content-type": "application/json"})
        assert r.status_code == 422 and "finite number" in r.json()["error"] and "pydantic" not in r.text, r.text


def test_the_assistant_can_call_the_run_directly(make_repo, monkeypatch):
    """The research assistant asks the endpoint in process, and reads the text that is ready to send as a model."""
    from barrel.assistant.endpoints import read

    x = read(K.market(make_repo, monkeypatch), "scenarios", "/scenario/run", body=body(CUT)).data
    assert isinstance(x, S.ScenarioResult) and x.focus.region == "P1" and x.fixes.options and x.sentences


def test_two_to_four_scenarios_compare(web):
    x = send(web, "/compare", {"scenarios": [body(CUT, name="Short"), body({**CUT, "days": 28}, name="Long")]})
    assert [s["letter"] for s in x["scenarios"]] == ["A", "B"] and all(len(r["numbers"]) == len(r["dates"]) == 2 for r in x["table"]) and all(s["closes"] for s in x["scenarios"])
    lost = next(r for r in x["table"] if r["id"] == "gap_no_response")["numbers"]
    assert lost == pytest.approx([-1.4, -2.8])
    r = web.post("/api/scenario/compare", json={"scenarios": [body(CUT)]})
    assert r.status_code == 422 and "Choose 2 to 4 scenarios" in r.json()["error"]


def test_a_reverse_answer_opens_as_a_scenario(web):
    x = send(web, "/reverse", {"question": "loss", "target": "level", "value": 27})
    assert x["status"] == "solved" and x["check"]["agrees"] and x["equation"]["lines"][0]["numbers"].endswith("kb/d")
    y = send(web, "/run", x["scenario"])
    path = next(p for p in y["paths"] if (p["region"], p["product"]) == ("P1", "DISTILLATE"))
    assert path["scenario"][y["dates"].index(x["deciding"]["date"])] == pytest.approx(27, abs=0.006)
    r = web.post("/api/scenario/reverse", json={"question": "loss", "target": "level"})
    assert r.status_code == 422 and "Give the level in MMbbl" in r.json()["error"]


# ---------------------------------------------------------------------------
# The form
# ---------------------------------------------------------------------------
def test_the_form_describes_every_shock_with_its_limits(web):
    x = web.get("/api/scenario/options").json()
    assert {s["type"] for s in x["shocks"]} == set(SHOCK_NAMES) and x["first_start"] == "2025-06-28" and x["max_shocks"] == 12 and x["refineries"]
    assert x["starts"] == {"spec_transition": "2026-04-17"}                                  # two weeks before 1 May, when terminals must hold summer gasoline
    assert x["share"]["kind"] == "switch" and x["share"]["title"] == "Share the loss with buyers" and x["refining"] == ["refinery_outage", "unit_outage", "utilization_cut", "hurricane"]
    for s in x["shocks"]:
        assert s["name"] and s["about"].endswith(".") and s["available"] == (s["reason"] is None)
        assert {"start", "days", "recovery", "recovery_days"} <= {f["name"] for f in s["fields"]}
        for f in s["fields"]:
            if f["kind"] in {"number", "whole number"}:
                assert f["low"] < f["high"] and f["unit"] and (f["default"] is None or f["low"] <= f["default"] <= f["high"]), (s["type"], f["name"])
            if f["kind"] == "choice":
                assert f["choices"] and (f["default"] is None or f["default"] in {c["id"] for c in f["choices"]}), (s["type"], f["name"])
    assert [q["id"] for q in x["questions"]] == ["loss", "supply", "demand", "imports", "production"] and all(q["about"].endswith("?") for q in x["questions"])
    flows = {(f["region"], f["product"]): f for f in x["flows"]}
    assert flows["P1", "DISTILLATE"]["receipts"] == pytest.approx(850) and flows["P1", "DISTILLATE"]["imports"] == pytest.approx(150) and flows["P5", "CRUDE"]["demand"] == pytest.approx(2300)
    route = next(c for c in x["corridors"] if (c["origin"], c["destination"], c["product"]) == ("P3", "P1", "GASOLINE"))
    assert route["rate"] == pytest.approx(1800) and (route["pipeline"], route["marine"]) == pytest.approx((80, 20))
    assert set(x["utilization"]) == {"P1", "P2", "P3", "P4", "P5"} and all(50 < u < 110 for u in x["utilization"].values())


def test_every_default_shock_in_the_form_runs(web, monkeypatch):
    """Pressing "Add shock" and "Run" without touching a field must work."""
    K.install_process_model(monkeypatch)
    needs = {"refinery_outage": {"capacity_kbd": 300}, "unit_outage": {"capacity_kbd": 300}, "cold_snap": {"region": "P2"}}         # the made-up weather covers the Midwest only
    for kind in SHOCK_NAMES:
        x = send(web, "/run", body({"type": kind, **needs.get(kind, {})}))
        assert x["accounting"]["closes"] and any(c["changed"] for c in x["cells"]), kind


# ---------------------------------------------------------------------------
# Saved scenarios
# ---------------------------------------------------------------------------
def test_scenarios_can_be_saved_opened_renamed_and_deleted(web, folder):
    one = send(web, "/saved", body(CUT, name="  East   Coast  "))
    assert one["name"] == "East Coast" and one["stocks_to"] == "2025-06-27" and one["moved"] is None and [p.name for p in folder.iterdir()] == [f"{one['id']}.json"]
    assert send(web, f"/saved/{one['id']}", None, "get")["scenario"] == one["scenario"]
    two = send(web, f"/saved/{one['id']}", {**one["scenario"], "name": "Renamed"}, "put")
    assert (two["id"], two["created"], two["name"]) == (one["id"], one["created"], "Renamed") and two["updated"] >= one["updated"]
    listed = web.get("/api/scenario/saved").json()
    assert [(r["name"], r["shocks"], r["past"]) for r in listed["items"]] == [("Renamed", ["East Coast distillate receipts 100 kb/d lower"], False)] and not listed["problems"]
    assert cell(send(web, "/run", two["scenario"]), "P1", "DISTILLATE")["gap_no_response"] == pytest.approx(-1.4)
    assert send(web, f"/saved/{one['id']}", None, "delete") == {"id": one["id"], "name": "Renamed"} and not list(folder.iterdir())
    assert web.get(f"/api/scenario/saved/{one['id']}").status_code == 404 and web.delete(f"/api/scenario/saved/{one['id']}").status_code == 404


def test_the_list_describes_a_scenario_with_the_values_it_uses(web):
    send(web, "/saved", body(CUT, name="Changed", overrides=[{"id": "shock.s1.size", "central": 250}]))
    assert web.get("/api/scenario/saved").json()["items"][0]["shocks"] == ["East Coast distillate receipts 250 kb/d lower"]


def test_two_scenarios_cannot_share_a_name(web):
    one, two = send(web, "/saved", body(CUT, name="First")), send(web, "/saved", body(CUT, name="Second"))
    for r in (web.post("/api/scenario/saved", json=body(OUTAGE, name="first")), web.put(f"/api/scenario/saved/{two['id']}", json=body(CUT, name="FIRST"))):
        assert r.status_code == 422 and "already have a scenario called" in r.json()["error"]
    assert send(web, f"/saved/{one['id']}", body(OUTAGE, name="First"), "put")["scenario"]["shocks"][0]["type"] == "refinery_outage"


@pytest.mark.parametrize("name", ["../../evil", "C:\\Windows\\x", "con", "a/b", ".env", "{id}", "<script>alert(1)</script>"])
def test_a_name_never_becomes_a_path(web, folder, tmp_path, name):
    x = send(web, "/saved", body(CUT, name=name))
    assert x["name"] == name and [p.name for p in folder.iterdir()] == [f"{x['id']}.json"] and [p.name for p in tmp_path.iterdir()] == ["scenarios"]
    assert len(x["id"]) == 12 and set(x["id"]) <= set("0123456789abcdef")


@pytest.mark.parametrize("id", ["abc", "..%2F..%2Fsecret", "..%5C..%5Csecret", "0123456789AB", "0123456789ab.json", "0123456789abc", "0123456789a%0A"])
def test_an_id_that_barrel_did_not_make_is_refused(web, folder, id):
    (folder.parent / "secret.json").write_text("{}", encoding="utf-8")
    for method in ("get", "delete"):
        assert web.request(method, f"/api/scenario/saved/{id}").status_code in {404, 405}
    assert (folder.parent / "secret.json").exists()


def test_a_damaged_file_is_reported_and_left_alone(web, folder):
    good, bad = send(web, "/saved", body(CUT, name="Good")), send(web, "/saved", body(CUT, name="Bad"))
    path = folder / f"{bad['id']}.json"
    path.write_text('{"scenario": ', encoding="utf-8")
    listed = web.get("/api/scenario/saved").json()
    assert [r["id"] for r in listed["items"]] == [good["id"]] and len(listed["problems"]) == 1 and path.name in listed["problems"][0]
    assert web.get(f"/api/scenario/saved/{bad['id']}").status_code == 422 and path.read_text(encoding="utf-8") == '{"scenario": '
    assert send(web, f"/saved/{bad['id']}", None, "delete") == {"id": bad["id"], "name": None} and not path.exists()


def test_a_failed_write_keeps_the_old_version(web, folder, monkeypatch):
    one = send(web, "/saved", body(CUT, name="Kept"))
    path = folder / f"{one['id']}.json"
    before = path.read_bytes()

    def broken(src, dst):
        raise OSError("the disk is full")

    monkeypatch.setattr(os, "replace", broken)
    failed = TestClient(web.app, raise_server_exceptions=False).put(f"/api/scenario/saved/{one['id']}", json=body(OUTAGE, name="Lost"))
    assert failed.status_code == 500 and path.read_bytes() == before and [p.name for p in folder.iterdir()] == [path.name]


def test_only_so_many_scenarios_fit(web, monkeypatch):
    monkeypatch.setattr(saved, "MAX_SAVED", 1)
    send(web, "/saved", body(CUT, name="One"))
    r = web.post("/api/scenario/saved", json=body(CUT, name="Two"))
    assert r.status_code == 422 and "the most BARREL keeps" in r.json()["error"]


def test_an_old_scenario_is_offered_on_later_dates(web):
    old = body({**CUT, "start": "2024-03-01"}, {**OUTAGE, "start": "2024-03-11"}, name="Old")
    x = send(web, "/saved", old)
    assert [s["start"] for s in x["scenario"]["shocks"]] == ["2024-03-01", "2024-03-11"]                                  # the file keeps what the user saved
    assert [s["start"] for s in x["moved"]["shocks"]] == ["2025-07-11", "2025-07-21"] and "1 March 2024" in x["note"]
    assert web.get("/api/scenario/saved").json()["items"][0]["past"]
    assert web.post("/api/scenario/run", json=x["scenario"]).status_code == 422 and send(web, "/run", x["moved"])["accounting"]["closes"]


def test_a_view_of_the_past_moves_a_saved_scenario_to_its_own_dates(make_repo, monkeypatch):
    base = get_baseline(K.market(make_repo, monkeypatch))                                    # stocks to 27 June 2025
    ask = Scenario.model_validate(body({**CUT, "start": "2026-06-26"}, {**OUTAGE, "start": "2026-07-06"}))
    later, note = saved.moved(ask, base, "2026-06-12")                                       # saved 350 days later, 14 days before its first shock
    assert [str(s.start) for s in later.shocks] == ["2025-07-11", "2025-07-21"] and "350 days earlier" in note and later.horizon_days == ask.horizon_days
    assert saved.moved(ask, base, "2025-06-27") is None and saved.moved(ask, base) is None


# ---------------------------------------------------------------------------
# The real dataset
# ---------------------------------------------------------------------------
@pytest.mark.data
def test_templates_run_on_the_real_dataset(real):
    listed = real.get("/api/scenario/templates").json()["templates"]
    assert len(listed) == 8 and all(t["available"] or t["reason"] for t in listed)
    for t in listed:
        if t["available"] and not t["compare"]:
            x = send(real, "/run", t["scenarios"][0])
            assert x["accounting"]["closes"] and x["accounting"]["largest_error"] < 1e-9 and x["band"]["draws"] >= 400, t["id"]
            assert all(r["low"] <= r["central"] <= r["high"] and r["basis"] for r in x["assumptions"]), t["id"]


@pytest.mark.data
def test_the_receipts_template_is_exactly_1_4_million_barrels_on_real_data(real):
    t = next(t for t in real.get("/api/scenario/templates").json()["templates"] if t["id"] == "receipts-cut")
    x = send(real, "/run", {**t["scenarios"][0], "responses": []})
    assert cell(x, "P1", "DISTILLATE")["end_change"] == pytest.approx(-1.4, abs=1e-9)
    kept = sum(cell(x, r, "DISTILLATE")["end_change"] for r in ("P2", "P3", "P4", "P5"))
    assert kept == pytest.approx(1.4, abs=1e-9) and cell(x, "US", "DISTILLATE")["end_change"] == pytest.approx(0, abs=1e-9)
    assert cell(send(real, "/run", t["scenarios"][0]), "P1", "DISTILLATE")["gap"] > -1.4                                   # responses help


@pytest.mark.data
def test_the_refinery_template_uses_the_yields_that_eia_reports(real, repo):
    t = next(t for t in real.get("/api/scenario/templates").json()["templates"] if t["id"] == "refinery-outage")
    x = send(real, "/run", {**t["scenarios"][0], "responses": [], "share_loss": False})
    lost, = x["production"]
    rate = {r["product"]: r["yield_pct"] for r in lost["rows"]}
    months = sorted({d[:7] for d in x["dates"] if x["window"]["start"] <= d <= x["window"]["end"]})
    s = repo.series("M", "yield_pct", "GASOLINE_FIN", "P3")
    assert rate["GASOLINE_FIN"] == pytest.approx(sum(s[s.index.month == int(m[5:])].tail(3).mean() for m in months) / len(months))
    assert cell(x, "P3", "GASOLINE")["end_change"] == pytest.approx(-lost["crude"] * rate["GASOLINE_FIN"] / 100) and lost["crude"] < 300 * 14 / 1000 * 1.0001
    assert 95 < lost["total_pct"] < 105


@pytest.mark.data
def test_a_gulf_coast_outage_lowers_stocks_in_the_regions_it_supplies(real):
    t = next(t for t in real.get("/api/scenario/templates").json()["templates"] if t["id"] == "refinery-outage")
    x = send(real, "/run", t["scenarios"][0])
    assert x["scenario"]["share_loss"] and x["responses"] and x["accounting"]["closes"]
    for region in ("P1", "P2"):
        c, path = cell(x, region, "DISTILLATE"), next(p for p in x["paths"] if (p["region"], p["product"]) == (region, "DISTILLATE"))
        assert c["gap"] < -0.005 and c["end_change"] < 0 and min(path["no_response"][i] - b for i, b in enumerate(path["baseline"])) <= c["gap"], region
        table = next(b for b in x["balances"] if (b["region"], b["product"]) == (region, "DISTILLATE"))
        made = sum(max(change, 0.0) * p["days"] / 1000 for p, change in zip(x["periods"][:2], next(r["change"] for r in table["rows"] if r["id"] == "refinery_production")))
        words = next(r for r in x["readings"] if (r["region"], r["product"]) == (region, "DISTILLATE"))["sentences"]
        assert max(path["change"]) < 0.05 + made, region                                                      # only extra runs for another fuel can lift stocks above baseline
        assert (c["last_change"] <= 0.05 or c["recovered"]) or any("also make distillate" in s for s in words), region


@pytest.mark.data
def test_the_empty_reverse_question_has_an_answer_on_real_data(real):
    x = send(real, "/reverse", {})
    assert x["status"] == "solved" and x["answer"]["value"] > 0 and x["check"]["agrees"] and x["equation"]["lines"][0]["numbers"].endswith("kb/d")
    assert x["target"] in {"five_year_low", "record_low"} and (x["target"] == "five_year_low") == ("lowest level on record" not in x["sentences"][0])


@pytest.mark.data
def test_a_run_for_a_past_date_uses_only_what_was_known(real):
    r = real.post("/api/scenario/run", params={"as_of": "2021-09-20"}, json=body(OUTAGE))
    x = r.json()
    assert r.status_code == 200 and x["baseline"]["origin"] == "2021-09-10" and x["baseline"]["flows_through"] == "2021-06-30" and x["dates"][0] == "2021-09-10"
    assert all(ref["period"][:4] <= "2021" if isinstance(ref, dict) else ref.split("@")[-1][:4] <= "2021" for a in x["assumptions"] for ref in a["refs"])


@pytest.mark.data
@pytest.mark.parametrize("q", [{"question": "loss", "target": "record_low"}, {"question": "supply", "target": "cover", "value": 25}, {"question": "demand", "product": "GASOLINE", "target": "record_low"},
                               {"question": "imports", "target": "level", "value": 32}, {"question": "production", "region": "P2", "target": "level", "value": 40}])
def test_reverse_answers_reach_the_target_on_real_data(real, repo, q):
    x = send(real, "/reverse", q)
    if x["status"] == "solved":
        assert x["check"]["agrees"] and x["check"]["closes"] and abs(x["check"]["miss"]) <= x["check"]["tolerance"]
    else:
        assert x["answer"]["value"] in {0, None, x["answer"]["baseline"]} and x["headline"]


@pytest.mark.data
def test_answers_never_hold_a_number_that_json_cannot_carry(real):
    r = real.post("/api/scenario/run", json=body(OUTAGE, CUT, horizon_days=364))
    json.loads(r.text, parse_constant=lambda name: pytest.fail(f"{name} in the answer"))
    assert len(r.json()["dates"]) == 365 and get_baseline(deps.get_repo()).dates[364].strftime("%Y-%m-%d") == r.json()["dates"][-1]
