import shutil
from dataclasses import replace
from datetime import date, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import regimes as G
from barrel.analytics import signal_features as F
from barrel.api.deps import repo_at
from barrel.api.main import create_app
from barrel.config import get_settings
from barrel.ingest.fallback import FILE, build_reference_set
from barrel.store.curated import CuratedStore
from barrel.store.repo import Repo

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


@pytest.fixture(scope="module")
def get(client):
    def call(path, code=200, **params):
        r = client.get(f"/api/signals{path}", params=params)
        assert r.status_code == code, r.text[:300]
        return r.json()

    return call


def test_the_router_loads(client):
    assert "signals" not in client.app.state.failed_routers
    paths = set(client.get("/api/openapi.json").json()["paths"])
    assert {f"/api/signals/{p}" for p in ("tightness", "tightness/board", "tightness/history", "anomalies", "anomalies/chart", "regimes", "regimes/board", "analogs")} <= paths


# --- What exists for a market ------------------------------------------------
def test_coverage_agrees_with_what_the_views_answer(get):
    """A screen asks for the coverage first, so it must never promise or refuse what the view does not."""
    for product, region in (("DISTILLATE", "P1"), ("DISTILLATE", "P1A"), ("ULSD", "P3"), ("JET", "P1C"), ("ETHANOL", "P2")):
        views = {v["id"]: v for v in get("/coverage", product=product, region=region)["views"]}
        assert set(views) == {"tightness", "anomalies", "regimes", "analogs"}
        for name, v in views.items():
            answer = get(f"/{name}", 200 if v["available"] else 422, product=product, region=region)
            assert v["reason"] == (None if v["available"] else answer["error"])
            get(f"/{name}", product=v["product"], region=v["region"])


def test_the_nearest_market_is_the_wider_region_and_then_the_wider_product(get):
    near = lambda p, r, view: next((v["product"], v["region"]) for v in get("/coverage", product=p, region=r)["views"] if v["id"] == view)
    assert near("DISTILLATE", "P1A", "regimes") == ("DISTILLATE", "P1") and near("ULSD", "P3", "regimes") == ("DISTILLATE", "P3") and near("ULSD", "P3", "tightness") == ("ULSD", "P3")
    assert near("ULSD", "P1B", "analogs") == ("DISTILLATE", "P1")


def test_the_coverage_names_the_first_week_that_has_an_answer(get):
    """A screen that knows the first week does not have to ask for one that cannot exist."""
    for product, region in (("DISTILLATE", "P1"), ("JET", "US")):
        for v in get("/coverage", product=product, region=region)["views"]:
            first = date.fromisoformat(v["start"])
            get(f"/{v['id']}", product=product, region=region, at=first + timedelta(days=(4 - first.weekday()) % 7))
            get(f"/{v['id']}", 404, product=product, region=region, at=first - timedelta(days=7))
    assert "on or before 27 June 2008" in get("/tightness", 404, product="GASOLINE", region="P3", at="2008-06-27")["error"], "dates in a message are written in words"


# --- Tightness ---------------------------------------------------------------
def test_tightness_explains_itself(get):
    d = get("/tightness", product="DISTILLATE", region="P1")
    assert d["score"]["value"] == pytest.approx(50 + sum(p["points"] for p in d["parts"]))
    assert d["score"]["data_class"] == "DERIVED" and d["parts"][0]["value"]["ref"] == f"series:W.stocks_end.DISTILLATE.P1@{d['at']}"
    assert sum(d["weights"].values()) == pytest.approx(100) and d["weights"] == d["default_weights"]
    s = d["sensitivity"]
    assert s["minimum"] <= s["low"] <= s["high"] <= s["maximum"] and len(s["without"]) == 5
    assert sum(d["distribution"]["counts"]) == d["distribution"]["weeks"] == sum(v is not None for v in d["history"]["score"])
    assert d["history"]["dates"][-1] == d["at"] and set(d["history"]["points"]) == {p["id"] for p in d["parts"]}
    assert any("does not predict prices" in x for x in d["limitations"]) and d["price_test"]["later_sentence"]


def test_what_the_score_leaves_out_stands_beside_it(get):
    """Twelve inputs were considered. A reader finds each one in the score or beside it, with a percentile, the reason and the test."""
    d = get("/tightness", product="DISTILLATE", region="P1")
    beside = {x["id"]: x for x in d["context"]}
    assert len(d["inputs"]) == 12 and {i["part"] for i in d["inputs"] if i["part"]} == {p["id"] for p in d["parts"]} and {i["id"] for i in d["inputs"] if not i["part"]} == set(beside)
    for x in beside.values():
        assert x["value"]["data_class"] == "DERIVED" and 0 <= x["percentile"] <= 100 and x["left_out"].startswith("Left out because") and "With a tenth of the weight" in x["test"]
    assert beside["utilization"]["tightness"] == pytest.approx(100 - beside["utilization"]["percentile"]) and beside["price"]["label"] == "New York Harbor less Gulf Coast ULSD"
    empty = {x["id"]: x for x in get("/tightness", product="RESID", region="P1B")["context"]}
    assert empty["price"]["value"]["data_class"] == "UNAVAILABLE" and "no daily spot price for residual fuel oil" in empty["price"]["sentence"] and empty["price"]["score_with"] is None


def test_every_view_says_how_old_its_models_are(get, repo):
    """The yearly models and tests are due again each January. The answer names the command, and nothing trains by itself."""
    regime = get("/regimes", product="JET", region="P3")["model"]
    for v in get("/coverage", product="JET", region="P3")["views"]:
        t = v["training"]
        newest = regime["trained_to"] if v["id"] == "regimes" else t["trained_to"]          # the regime in force learned up to the end of a year, not up to the newest week
        assert (t["state"] == "up to date") is (newest[:4] >= f"{repo.latest_period('W').year}") and t["command"] == r".\train.ps1 -Only signals"
        assert v["id"] != "regimes" or t["trained_to"] == regime["cutoff"] and f"with weeks up to {F.day(pd.Timestamp(regime['cutoff']))}." in t["note"]
        assert t["note"].startswith("Fitted on" if v["id"] in {"anomalies", "regimes"} else "Tested on") and t["fitted"] is (v["id"] in {"anomalies", "regimes"})
    assert {v["id"]: v["training"] is None for v in get("/coverage", product="RESID", region="P1B")["views"]}["tightness"], "no test covers this market"


def test_the_caller_can_change_the_weights(get):
    base, only = get("/tightness", product="DISTILLATE", region="P1"), get("/tightness", product="DISTILLATE", region="P1", weights="inventories:1")
    assert only["weights"]["inventories"] == 100 and only["score"]["value"] == pytest.approx(base["parts"][0]["tightness"])
    assert "Unknown weight" in get("/tightness", 422, weights="price:1")["error"]
    for trial in base["sensitivity"]["alternatives"] + base["sensitivity"]["without"]:
        again = get("/tightness", product="DISTILLATE", region="P1", weights=",".join(f"{k}:{v}" for k, v in trial["weights"].items()))
        assert again["score"]["value"] == pytest.approx(trial["score"]), trial["label"]


def test_the_animation_is_one_small_response(client, get):
    h = get("/tightness/history")
    size = len(client.get("/api/signals/tightness/history").content)
    assert size < 150_000 and h["products"] == ["GASOLINE", "DISTILLATE", "JET", "CRUDE"] and h["regions"] == list(F.MAP_REGIONS)
    assert all(len(t["scores"]) == len(h["dates"]) for t in h["tracks"])
    board = {(c["product"], c["region"]): c["score"] for c in get("/tightness/board")["cells"]}
    assert {(t["product"], t["region"]): t["scores"][-1] for t in h["tracks"]} == {k: round(v) for k, v in board.items()}
    short = get("/tightness/history", products="ulsd,resid", start="2024-01-01")
    assert short["products"] == ["ULSD", "RESID"] and short["dates"][0] == "2024-01-05"
    assert "No tightness scores for CORN" in get("/tightness/history", 422, products="CORN")["error"]


# --- Alerts ------------------------------------------------------------------
def test_alerts_carry_everything_a_trader_asks(get):
    d = get("/anomalies", status="all", limit=60)
    assert d["total"] > 1000 and len(d["alerts"]) == 60
    for a in d["alerts"]:
        assert a["headline"] and a["compared_with"] and a["confidence_reason"] and a["weeks"] >= 1 and a["value"]["unit"]
        assert a["contributors"] or a["drivers"] or a["region"] in {"P1A", "P1B", "P1C", "CUSHING"}, a["id"]
    active = [a["active"] for a in d["alerts"]]
    assert active == sorted(active, reverse=True), "alerts that are still on come first"
    seasonal = [a for a in d["alerts"] if a["kind"] == "seasonal"]
    assert seasonal and all(a["strength"] == pytest.approx(abs(a["score"]) / 3) for a in seasonal), "an alert starts at a size of 3, which counts as 1"
    q = d["quality"]
    assert q["all"]["alerts_per_year"] > 0 and q["simple_rule"]["one_week_share"] > q["by_kind"]["seasonal"]["one_week_share"] and "alerts a year" in q["sentence"]


def test_alert_filters(get):
    d = get("/anomalies", product="DISTILLATE", region="P1", status="ended", since="2022-01-01")
    assert d["alerts"] and all(a["product"] in {"DISTILLATE", "ALL"} and a["region"] == "P1" and not a["active"] and a["last"] >= "2022-01-01" for a in d["alerts"])
    get("/anomalies", 404, region="P9")
    get("/anomalies", 422, status="open")


def test_a_market_that_is_not_watched_is_refused_not_called_calm(get):
    """No alerts for ULSD would read as a calm market. BARREL does not watch it."""
    assert "does not watch ULSD" in get("/anomalies", 422, product="ULSD")["error"] and "New England" in get("/anomalies", 422, product="JET", region="P1A")["error"]
    assert all(a["region"] == "CUSHING" for a in get("/anomalies", region="CUSHING", status="all")["alerts"])


def test_a_level_shift_says_that_its_value_is_an_average(get):
    d = get("/anomalies", as_of="2022-10-20", status="all", limit=500)
    steps = [a for a in d["alerts"] if a["kind"] == "level_shift"]
    assert steps and all("not one week's figure" in a["value"]["note"] and a["value"]["period"] == a["last"] for a in steps)
    others = [a for a in d["alerts"] if a["kind"] != "level_shift"]
    assert all((a["value"]["note"] is not None) == (a["measure"] in {"imports", "exports", "demand", "outflow"}) for a in others), "only an average needs a note"
    assert "two normals" in d["lines_note"]


def test_an_alert_on_a_calculated_line_can_be_drawn(get):
    c = get("/anomalies/chart", product="GASOLINE", region="P5", measure="outflow", start="2024-01-01")
    assert c["dates"][0] == "2024-01-05" and len({len(c[k]) for k in ("dates", "value", "median", "low", "high", "z")}) == 1 and c["data_class"] == "DERIVED"
    assert "Choose from" in get("/anomalies/chart", 404, product="JET", region="P1", measure="exports")["error"]


def test_the_chart_lists_every_figure_watched_in_its_market(get):
    listed = get("/anomalies", as_of="2021-03-15", product="DISTILLATE", limit=500)["alerts"]
    for region in ("US", "P3"):
        c = get("/anomalies/chart", product="DISTILLATE", region=region, as_of="2021-03-15")
        own = next(m for m in c["measures"] if m["id"] == "stocks")
        assert (own["value"], own["normal"], own["score"]) == (c["value"][-1], c["median"][-1], c["z"][-1]) and own["unit"] == "MMbbl"
        assert {m["alert"] for m in c["measures"] if m["alert"]} == {a["id"] for a in listed if a["region"] == region and a["kind"] != "combination"}, "a combination belongs to no single figure"
        assert all(get("/anomalies/chart", product="DISTILLATE", region=region, measure=m["id"], as_of="2021-03-15")["z"][-1] == m["score"] for m in c["measures"])


# --- Regimes and similar periods ---------------------------------------------
def test_the_rating_of_a_regime_says_how_its_random_starts_did(get):
    """A search that ends in different places must show it. No market may be called stable while another set of regimes fits about as well."""
    for p in ("GASOLINE", "DISTILLATE", "JET", "CRUDE"):
        for r in F.FULL_REGIONS:
            d = get("/regimes", product=p, region=r)
            s = d["stability"]
            assert s["starts"] == G.STARTS and (f"of {G.STARTS} random starts" in s["sentence"] or f"All {G.STARTS} random starts" in s["sentence"])
            assert s["verdict"] != "stable" or ((s["gap"] is None or s["gap"] >= 6) and s["starts_that_agree"] >= 20)
            assert ("do not rely on them" in d["headline"]) is (s["verdict"] == "unstable") and all(c["gap"] is None or c["gap"] >= 0 for c in d["selection"])


def test_a_list_of_regimes_names_the_ones_that_nobody_should_rely_on(client, get):
    """The assistant gives one product in every region as plain names. Without a warning, an unstable regime would read like a stable one."""
    for product, name in (("GASOLINE", "gasoline"), ("CRUDE", "crude"), ("JET", "jet fuel")):
        weak = [c["region"] for c in get("/regimes/board", product=product)["cells"] if c["stability"] == "unstable"]
        answer = client.post("/api/assistant/ask", json={"question": f"Which regime is {name} in, region by region?"}).json()
        assert "by region in the week" in answer["text"] and ("so do not rely on them there" in answer["text"]) is bool(weak), product
        assert [r["cells"][-1]["text"] == "Unstable" for r in answer["table"]["rows"]] == [r["id"] in weak for r in answer["table"]["rows"]]
        caution = get("/regimes", product=product, region="US")["caution"]
        alone = client.post("/api/assistant/ask", json={"question": f"What regime is US {name} in?"}).json()["text"]
        assert ("does not fit stocks now" in alone) is bool(caution), "the screen shows this warning beside the name"


def test_regimes_show_states_path_and_stability(get):
    d = get("/regimes", product="DISTILLATE", region="P1")
    assert d["state"] in {s["id"] for s in d["states"]} and d["spells"][-1]["end"] == d["at"] and "BARREL rates this as" in d["stability"]["sentence"]
    assert [c["chosen"] for c in d["selection"]].count(True) == 1 and d["model"]["cutoff"] < d["at"]
    cells = {c["region"]: c for c in get("/regimes/board", product="DISTILLATE")["cells"]}
    assert set(cells) == set(F.FULL_REGIONS) and cells["P1"]["caution"] == d["caution"]
    assert "No regimes for" in get("/regimes", 422, product="RESID")["error"]


def test_similar_periods_show_what_followed_beside_all_weeks(get):
    d = get("/analogs", product="DISTILLATE", region="P1", count=8, metric="euclidean")
    assert len(d["analogs"]) == 8 and len(d["summary"]) == 12 and "does not cover this exact list" in d["test_note"]
    assert all(len(a["outcomes"]["stocks"]) == len(d["horizons"]) == 4 for a in d["analogs"])
    assert all(s["all_weeks"]["count"] > s["analogs"]["count"] for s in d["summary"]) and "not a forecast" in d["limitations"][0]
    get("/analogs", 422, count=200)


def test_a_regime_can_be_coloured_by_what_its_name_says(get):
    d = get("/regimes", product="CRUDE", region="P1")
    level = {"Very low": -2, "Low": -1, "Normal": 0, "High": 1, "Very high": 2}
    for x in (*d["states"], *d["spells"]):
        assert level[x["name"].split(" stocks")[0]] == x["steps"]["stocks"], x["name"]
        assert x["steps"]["trend"] == ("rising" in x["name"]) - ("falling" in x["name"]) and x["steps"]["outflow"] == ("strong" in x["name"]) - ("weak" in x["name"])


# --- The past ----------------------------------------------------------------
def test_alerts_for_a_past_week_are_the_ones_that_were_on_then(get):
    """`at` is a week, not a point in time: the list as it stood when EIA published that week."""
    then, known = get("/anomalies", at="2021-02-23"), get("/anomalies", as_of="2021-02-25")
    assert then["at"] == "2021-02-19" and then["alerts"] == known["alerts"] and all(a["last"] <= then["at"] for a in then["alerts"])
    assert get("/anomalies", at="2021-02-23", as_of="2020-06-04")["at"] == "2020-05-29", "the earlier of the two limits counts"
    assert get("/anomalies", at="2099-01-01")["alerts"] == get("/anomalies")["alerts"]
    assert get("/anomalies/chart", product="CRUDE", region="P3", measure="runs", at="2021-02-23")["dates"][-1] == "2021-02-19"


@pytest.mark.parametrize("path", ["/tightness", "/tightness/board", "/anomalies", "/regimes", "/analogs"])
def test_a_past_date_shows_only_what_was_known(get, path):
    where = {} if path in {"/tightness/board", "/anomalies"} else {"product": "DISTILLATE", "region": "P3"}
    d = get(path, as_of="2021-02-25", **where)
    assert d["at"] == "2021-02-19"
    if path == "/anomalies":
        assert all(a["last"] <= d["at"] and a["detected_at"] < "2021-02-26" for a in d["alerts"]) and any("Gulf Coast" in a["headline"] and "refinery" in a["headline"] for a in d["alerts"])


@pytest.mark.parametrize("path", ["/tightness", "/tightness/board", "/tightness/history", "/anomalies", "/anomalies/chart", "/regimes", "/analogs"])
def test_a_date_before_the_data_gets_an_answer_in_words(get, path):
    where = {} if path in {"/tightness/board", "/tightness/history", "/anomalies"} else {"product": "DISTILLATE", "region": "P1"}
    for day in ("1990-01-01", "2006-06-01", "2009-06-01"):
        text = get(path, 404, as_of=day, **where)["error"]
        assert "None" not in text and "went wrong" not in text


@pytest.mark.parametrize("path", ["/tightness", "/tightness/board", "/anomalies", "/anomalies/chart", "/regimes", "/analogs"])
def test_a_week_before_the_first_answer_is_refused_in_words(get, path):
    where = {} if path in {"/tightness/board", "/anomalies"} else {"product": "DISTILLATE", "region": "P1"}
    for day in ("1980-01-04", "2009-12-31"):
        text = get(path, 404, at=day, **where)["error"]
        assert " start " in text or "fewer than three years" in text, text


def test_the_first_weeks_have_alerts_but_no_yearly_rate(get):
    q = get("/anomalies", as_of="2010-02-01")["quality"]
    assert q["all"]["alerts_per_year"] is None and "no yearly rate" in q["sentence"]
    assert get("/anomalies/chart", product="DISTILLATE", region="P1", as_of="2013-02-01")["dates"][0] < "2008-03-01", "the usual start in 2015 would leave nothing to show"


def test_the_animation_stops_at_a_past_date(get):
    assert get("/tightness/history", as_of="2021-02-25")["dates"][-1] == "2021-02-19"


# --- The small reference set, when nothing could be downloaded ----------------
def test_the_small_reference_set_is_never_called_calm(client, get, tmp_path):
    """Six weeks of stocks have no normal range. Every answer names the reason and the remedy, and none of them blames EIA."""
    real = get_settings()
    (tmp_path / "reference").mkdir()
    for name in (FILE, "eia_series_map.csv"):
        shutil.copy(real.reference_dir / name, tmp_path / "reference")
    settings, where = replace(real, data_dir=tmp_path), {"product": "DISTILLATE", "region": "P1"}
    small = Repo(CuratedStore(settings), build_reference_set(settings))
    client.app.dependency_overrides[repo_at] = lambda: small
    try:
        for path in ("/tightness", "/tightness/board", "/tightness/history", "/anomalies", "/anomalies/chart", "/regimes", "/regimes/board", "/analogs"):
            text = get(path, 404, **({} if path in {"/tightness/board", "/tightness/history", "/anomalies"} else where))["error"]
            assert "small reference set, September to December 2026" in text and "refresh.ps1" in text and "EIA" not in text
        assert all(not v["available"] and v["reason"] == text for v in get("/coverage", **where)["views"])
    finally:
        client.app.dependency_overrides.clear()
