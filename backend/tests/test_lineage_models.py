"""Every forecast, estimate and score on screen can be followed to its model, its inputs and its past misses."""

import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app
from barrel.forecasting.nowcast import KIND
from barrel.forecasting.registry import Registry

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client():
    if not Registry().names() or Registry("forward").names() != ["balance"] or not Registry(KIND).names():
        pytest.skip("No trained models yet. Run: python -m barrel.training")
    return TestClient(create_app())


def get(client, path, status=200, **query):
    r = client.get(f"/api/{path}", params=query)
    assert r.status_code == status, r.text
    return r.json()


def follow(client, figure, **query):
    """The answer behind one figure. It must be about that same figure, and its parts must add up to it."""
    assert figure["ref"], figure
    x = get(client, "lineage", ref=figure["ref"], **query)
    assert x["value"] == pytest.approx(figure["value"], abs=1e-6) and x["class"] == figure["data_class"]
    m = x["model"]
    assert m["name"] and m["how"] and m["made_from"] and m["known_by"] and m["record"]
    return x


def total(x):
    return sum(i["value"] for i in x["inputs"])


# -- the weekly fan --------------------------------------------------------------
@pytest.mark.parametrize("measure,product,region", [("stocks", "JET", "P1"), ("stocks", "DISTILLATE", "US"), ("utilization", "CRUDE", "US")])
def test_a_weekly_forecast_leads_back_to_its_model(client, measure, product, region):
    fan = get(client, "forecast/fan", measure=measure, product=product, region=region)
    for p in fan["points"]:
        x = follow(client, p["value"])
        m = x["model"]
        assert (m["version"], m["trained_through"], m["known_by"], m["live"]) == (fan["model_version"], fan["trained_through"], fan["made_at"], True)
        assert (m["low80"], m["high95"], m["average_miss"], m["is_rule"]) == (p["low80"], p["high95"], p["average_miss"], p["is_rule"])
        assert total(x) == pytest.approx(x["value"], abs=1e-6)
        best = min(p["rules"], key=lambda r: r["average_miss"])                                   # the same "best simple rule" as beside the forecast
        assert m["is_rule"] or (m["rule"], m["rule_miss"]) == (best["name"], pytest.approx(best["average_miss"]))
        assert x["inputs"][0]["ref"] == fan["last"]["ref"] == f"series:{x['terms'][0]['key']}@{fan['last']['period']}"
        assert x["freshness"] == "unpublished" and x["released_at"] > fan["made_at"]


def test_a_past_forecast_shows_what_happened(client):
    fan = get(client, "forecast/fan", product="GASOLINE", region="US", as_of="2024-05-10")
    x = follow(client, fan["points"][0]["value"], as_of="2024-05-10")
    assert not x["model"]["live"] and x["model"]["trained_through"] is None and "2024" in x["note"]
    later = follow(client, fan["points"][0]["value"])               # the same reference, opened today
    assert later["model"]["low80"] == x["model"]["low80"] and later["freshness"] == "historical"


# -- the forward balance ---------------------------------------------------------
@pytest.mark.parametrize("product,region", [("DISTILLATE", "US"), ("CRUDE", "P3")])
def test_every_cell_of_the_forward_balance_leads_somewhere(client, product, region):
    b = get(client, "forecast/forward-balance", product=product, region=region)
    ahead = [i for i, m in enumerate(b["months"]) if m["kind"] != "reported"]
    for row in b["rows"]:
        for i in (ahead[0], ahead[-1]):
            cell = row["cells"][i]
            if cell["value"] is None:
                continue
            x = follow(client, cell)
            assert x["model"]["version"] == b["model_version"] and x["unit"] == row["unit"]
            tested = next((a for a in row["accuracy"] if a["lead"] == b["months"][i]["lead"]), None)
            if tested:                                              # the same "best simple rule" as in the table beside the balance
                assert (x["model"]["rule"], x["model"]["rule_miss"]) == (tested["rule"], pytest.approx(tested["rule_miss"])) and tested["rule"].lower() in x["model"]["record"]
            if row["id"] in {"net_imports", "days_supply", "stock_change"}:
                continue                                            # a difference or a ratio, not a sum
            assert total(x) == pytest.approx(cell["value"], abs=1e-6), row["id"]
            if cell["low80"] is not None:
                assert x["model"]["low80"] == pytest.approx(cell["low80"])


def test_days_of_supply_use_the_same_lines_as_the_workbook(client):
    b = get(client, "forecast/forward-balance", product="DISTILLATE", region="P1")
    rows = {r["id"]: r["cells"][-1]["value"] for r in b["rows"]}
    assert rows["days_supply"] == pytest.approx(1000 * rows["stocks_end"] / rows["product_supplied"])


# -- the next report -------------------------------------------------------------
def test_the_next_report_leads_back_to_its_inputs(client):
    n = get(client, "nowcast")
    for r in [r for r in n["rows"] if r["estimate"]][:7]:
        x = follow(client, r["estimate"])
        assert x["model"]["version"] == n["model_versions"][r["measure"]] and x["model"]["known_by"] == n["known_by"]
        assert total(x) == pytest.approx(x["value"], abs=1e-6)
        assert (x["model"]["low80"], x["model"]["average_miss"], x["model"]["record"]) == (r["low80"], r["average_miss"], r["verdict"])
        best = min(r["rules"], key=lambda q: q["average_miss"])
        assert (x["model"]["rule"], x["model"]["rule_miss"]) == (best["name"], pytest.approx(best["average_miss"]))
    last = next(r["last"] for r in n["rows"] if r["last"] and r["last"]["ref"])
    x = get(client, "lineage", ref=last["ref"])
    assert x["value"] == pytest.approx(last["estimate"]) and x["model"]["actual"] == pytest.approx(last["actual"]["value"])


# -- the tightness score ---------------------------------------------------------
@pytest.mark.parametrize("weights", [None, "inventories:20,cover:20,momentum:20,supply:20,outflow:20"])
def test_a_tightness_score_leads_back_to_its_parts(client, weights):
    t = get(client, "signals/tightness", product="DISTILLATE", region="P1", **({"weights": weights} if weights else {}))
    x = follow(client, t["score"])
    assert total(x) == pytest.approx(x["value"], abs=1e-6) and x["model"]["version"] is None and x["model"]["is_rule"]
    assert "cannot be right or wrong" in x["model"]["record"]
    assert ("used the documented weights, not yours" in x["model"]["record"]) == bool(weights), "the stored test says nothing about a score with other weights"


# -- faults ----------------------------------------------------------------------
@pytest.mark.parametrize("ref,status,words", [
    ("forecast:W.stocks_end.DISTILLATE.US@2026-12-25", 422, "not valid"),
    ("forecast:M.DISTILLATE.US.stocks_end@2027-06-30", 422, "not valid"),
    ("forecast:W.stocks_end.ETHANOL.US@2026-12-25~1w", 404, "no weekly forecast"),
    ("forecast:W.stocks_end.DISTILLATE.US@2030-01-04~1w", 404, "not out yet"),
    ("nowcast:W.imports.CRUDE.US@2026-12-25", 404, "no estimate"),
    ("score:tightness.DISTILLATE.US.1-2@2026-12-18", 422, "not valid"),
    ("score:mood.DISTILLATE.US@2026-12-18", 422, "not valid"),
])
def test_a_reference_that_leads_nowhere_says_why(client, ref, status, words):
    assert words in get(client, "lineage", status, ref=ref)["error"]
