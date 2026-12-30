"""The public edition: nothing that belongs to somebody else gets into it, and every screen says what is missing and where to go on."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT, get_settings
from barrel.store import edition as E

sys.path.insert(0, str(PROJECT_ROOT / "tools" / "site"))

import public_data as P  # noqa: E402

VERDICTS = {E.YES, E.FORECAST, E.WITHOUT_PRICES, E.NO}


# ---------------------------------------------------------------------------
# Who owns what
# ---------------------------------------------------------------------------
def test_every_rule_names_an_owner_a_reason_and_a_page_that_proves_it():
    rules = E.rules()
    assert len({r.id for r in rules}) == len(rules) and {r.public for r in rules} <= VERDICTS
    for r in rules:
        assert r.owner and r.covers and r.reason.endswith("."), r.id
        assert all(p.url.startswith("https://") and p.title and p.quote for p in r.proof), r.id
        if r.public != E.YES and not r.id.startswith(("old_", "model_")):
            assert r.proof, f"{r.id} keeps something back, so it needs the page that says so"
    assert all(E.rule(i).see for i in ("spot_prices", "futures_prices", "outlook_market_prices", "fair_value")), "a reader wants to know where the figures are"


@pytest.mark.parametrize(("item", "verdict"), [
    ("series/price/D.price_spot.WTI.Cushing, OK", E.NO), ("series/price/W.price_spot.ULSD.NYH", E.NO), ("series/price/D.price_future_1.WTI.NYMEX", E.NO),
    ("series/price/W.price_retail.RETAIL_DIESEL.US", E.YES), ("series/price/M.price_first_purchase.WTI.P3", E.YES), ("series/stock/W.stocks_end.DISTILLATE.P1", E.YES),
    ("outlook/STEO.WTIPUUS.M", E.FORECAST), ("outlook/STEO.BREPUUS.M", E.FORECAST), ("outlook/STEO.RACPUUS.M", E.YES), ("outlook/STEO.DSWHUUS_$.M", E.YES),
    ("models/fairvalue/model.json", E.NO), ("models/monitoring.json", E.WITHOUT_PRICES), ("reference/events.json", E.WITHOUT_PRICES), ("reference/events.public.json", E.YES),
    ("geo/terrain/5/3/2.webp", E.NO), ("geo/hex/level0.bin", E.YES),
])
def test_the_first_rule_that_fits_decides(item, verdict):
    assert E.rule_for(item).public == verdict


@pytest.mark.parametrize("item", ["series/price/D.price_settlement.WTI.NYMEX", "table/broker_quotes", "reference/unheard_of.json", "raw/eia_bulk/PET.zip"])
def test_what_nobody_decided_about_stays_out_and_stops_the_build(item):
    assert E.rule_for(item) is None
    tally = P.Tally()
    assert tally.decide(item) == E.NO and tally.undecided == [item]


def test_a_map_file_needs_a_source_in_the_public_domain(tmp_path):
    """One rule covers the whole map, so the build looks at the source of each layer."""
    free, layer = "Public domain: a work of the United States government.", lambda path, *licences: {"path": path, "sources": [{"licence": x} for x in licences]}
    about = {"layers": [layer("base/states.geojson", free), layer("water/ports.geojson", free, "No licence is stated."), layer("water/docks.geojson"), layer("hex/", free)], "not_listed": {"build_state.json": "Steps."}}
    for name in ("base/states.geojson", "water/ports.geojson", "water/docks.geojson", "hex/level0.bin", "infra/new.geojson", "base/.draft.geojson"):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("{}", encoding="utf-8")
    assert P.unknown_maps(tmp_path) == [], "without a map there is nothing to check"
    (tmp_path / "manifest.json").write_text(json.dumps(about), encoding="utf-8")
    assert [x.split(" ")[0] for x in P.unknown_maps(tmp_path)] == ["geo/infra/new.geojson", "geo/water/docks.geojson", "geo/water/ports.geojson"]


def test_a_refusal_says_whose_it_is_and_where_to_find_it():
    x = E.left_out("spot_prices")
    assert isinstance(x, LookupError) and "Refinitiv" in str(x) and x.see.url.startswith("https://www.eia.gov/")
    assert "CME Group" in str(E.left_out("futures_prices"))
    with pytest.raises(LookupError):
        E.rule("nothing_of_the_kind")


def test_a_watchlist_says_why_it_cannot_hold_a_price(tmp_path, monkeypatch):
    from barrel.analytics.watchlist import Watchlist

    monkeypatch.setenv("BARREL_EDITION", "public")
    get_settings.cache_clear()
    try:
        store = Watchlist(tmp_path)
        with pytest.raises(E.LeftOut, match="no spot prices"):
            store.write(["stocks.JET.US", "price.WTI"])
        with pytest.raises(ValueError, match="does not know this measure: stocks.WHALE_OIL.US"):
            store.write(["stocks.WHALE_OIL.US"])
        assert store.write(["stocks.JET.US"]).ids == ("stocks.JET.US",)
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_the_two_editions_are_the_only_ones(monkeypatch):
    monkeypatch.setenv("BARREL_EDITION", "pubic")
    get_settings.cache_clear()
    try:
        with pytest.raises(ValueError, match="Choose full or public"):
            get_settings()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Texts with prices
# ---------------------------------------------------------------------------
#: An amount that nobody paid. The sentences take it from here, so this file quotes no market price itself.
PAID = "$56.78"


def _library(**event) -> dict:
    return {"sources": {"a": {"title": "A page", "quote": event.pop("quote", None)}}, "events": [{"id": "x", "summary": "A refinery stopped.", "facts": [], "causal_evidence": [], "caveats": [], "watch_series": [], **event}]}


def test_market_prices_leave_the_event_library_and_the_rest_stays():
    if not (Path(__file__).resolve().parents[2] / "data" / "reference" / "events.json").exists():
        pytest.skip("The event library with quoted prices stays on the author's computer.")
    facts = [{"statement": "Brent spot price on the day.", "value": 56.78, "unit": "$/bbl"}, {"statement": "US average retail price of diesel.", "value": 5.61, "unit": "$/gal"}, {"statement": "Capacity lost.", "value": 300, "unit": "kb/d"}]
    out = P.events_without_prices(_library(facts=facts, watch_series=["D.price_spot.WTI.Cushing, OK", "W.price_retail.RETAIL_DIESEL.US", "W.stocks_end.DISTILLATE.P1"], quote=f"WTI rose to {PAID} a barrel."))
    assert [f["value"] for f in out["events"][0]["facts"]] == [5.61, 300]
    assert out["events"][0]["watch_series"] == ["W.price_retail.RETAIL_DIESEL.US", "W.stocks_end.DISTILLATE.P1"]
    assert out["sources"]["a"]["quote"] is None
    assert P.events_without_prices(out) == out, "a second pass finds nothing more"


def test_a_sentence_with_a_price_that_nobody_has_read_stops_the_build():
    if not (Path(__file__).resolve().parents[2] / "data" / "reference" / "events.json").exists():
        pytest.skip("The event library with quoted prices stays on the author's computer.")
    with pytest.raises(P.Undecided, match="WTI reached"):
        P.events_without_prices(_library(summary=f"WTI reached {PAID} a barrel that week."))
    fine = "The storm did damage of $125 billion. Average gasoline prices at the pump rose to $2.68 a gallon."
    assert P.events_without_prices(_library(summary=fine))["events"][0]["summary"] == fine


@pytest.mark.parametrize("name", P.COPIES)
def test_the_copies_in_the_repository_are_up_to_date(name):
    """Git carries ``events.public.json`` in the place of the full file. After an edit of the events: ``tools/site/public_data.py --copies``."""
    folder = get_settings().reference_dir
    if not (folder / name).exists():
        pytest.skip("Only the public copy is here.")
    copy = json.loads((folder / name).with_suffix(".public.json").read_text(encoding="utf-8"))
    assert copy == P.without_prices(f"reference/{name}", json.loads((folder / name).read_text(encoding="utf-8")))


@pytest.mark.parametrize(("first", "stays_home"), [("2999-01-01", ["stocks-1"]), ("2026-01-02", ["stocks-1", "stocks-2"]), (None, ["stocks-1", "stocks-2"])])
def test_models_that_still_make_the_next_estimate_go_along(tmp_path, first, stays_home):
    folder = tmp_path / "nowcast" / "stocks"
    for version in ("stocks-1", "stocks-2", "stocks-3"):
        (folder / version).mkdir(parents=True)
    (folder / "CURRENT").write_text("stocks-3", encoding="utf-8")
    if first:
        (folder / "stocks-3" / "card.json").write_text(json.dumps({"before": "stocks-2", "first_report": first}), encoding="utf-8")
    assert sorted(p.name for p in P._replaced(tmp_path)) == stays_home


def test_the_check_of_the_fair_value_leaves_the_record_of_the_models():
    kept = P.without_prices("models/monitoring.json", {"at": "x", "groups": [{"id": "weekly/stocks"}, {"id": "fairvalue/ulsd_nyh_usgc"}]})
    assert kept == {"at": "x", "groups": [{"id": "weekly/stocks"}]}


# ---------------------------------------------------------------------------
# The dataset
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def full():
    if get_settings().public:
        pytest.skip("Only the public data are here, so there is nothing to take out.")
    return get_settings()


@pytest.fixture(scope="module")
def public(full, tmp_path_factory) -> Path:
    """The public data of this dataset, without the map files and the forecasts that take minutes to work out."""
    out, tally = tmp_path_factory.mktemp("public") / "data", P.Tally()
    out.mkdir()
    P.dataset(full, out, tally)
    for folder in ("reference", "models", "ledger", "vintages"):
        P.files(full.data_dir, out, folder, tally)
    assert not tally.undecided, "Every series, table and file needs a rule in data/reference/redistribution.json"
    return out


def _tables(data: Path) -> Path:
    return data / "curated" / (data / "curated" / "CURRENT").read_text(encoding="utf-8").strip()


@pytest.mark.data
def test_the_public_dataset_has_no_closed_series(full, public):
    was, now = _tables(full.data_dir), _tables(public)
    for table in ("series", "obs", "trade_series", "trade_obs"):
        keys = pd.read_parquet(now / f"{table}.parquet", columns=["key"])["key"].astype(str).unique()
        assert len(keys) > 100 and not [k for k in keys if re.search(r"price_(spot|future)", k)], table
    before, after = (pd.read_parquet(f / "series.parquet") for f in (was, now))
    gone = set(before["key"]) - set(after["key"])
    assert gone and all(E.rule_for(E.series_item(k, "price")).public == E.NO for k in gone), "nothing else is missing"
    assert json.loads((now / "build_report.json").read_text(encoding="utf-8"))["edition"] == "public"


@pytest.mark.data
def test_what_stays_is_the_same_to_the_last_digit(full, public):
    key = "W.stocks_end.DISTILLATE.P1"
    a, b = (pd.read_parquet(_tables(d) / "obs.parquet", filters=[("key", "==", key)]).reset_index(drop=True) for d in (full.data_dir, public))
    pd.testing.assert_frame_equal(a.astype({"key": str}), b.astype({"key": str}), check_categorical=False)


@pytest.mark.data
def test_of_market_prices_in_the_outlook_only_the_forecast_is_left(full, public):
    now = _tables(public)
    series, obs = pd.read_parquet(now / "steo_series.parquet"), pd.read_parquet(now / "steo_obs.parquet")
    issued = pd.to_datetime(series.set_index("series_id")["last_updated"], utc=True).dt.tz_convert("US/Eastern").dt.tz_localize(None)
    ids = obs["source_series_id"].astype(str)
    assert set(series["series_id"]) <= P.outlook_codes()
    for id in ("STEO.WTIPUUS.M", "STEO.BREPUUS.M", "STEO.PRMBUUS_$.M"):
        mine = obs[ids == id]
        assert len(mine) >= 12 and mine["period"].min() >= issued[id].to_period("M").start_time, id
    assert obs.loc[ids == "STEO.DSWHUUS_$.M", "period"].min().year <= 2000, "EIA's own averages stay as a whole"


@pytest.mark.data
def test_every_file_that_the_server_reads_has_a_rule(full):
    names = [p.relative_to(full.data_dir).as_posix() for folder in P.FOLDERS for p in (full.data_dir / folder).rglob("*") if p.is_file()]
    assert not [n for n in names if not P.SCRAP.search(n) and E.rule_for(n) is None]
    assert P.unknown_maps(full.geo_dir) == []


@pytest.mark.data
def test_the_server_refuses_the_full_dataset_as_the_public_one(full):
    """A wrong folder must end in an error and never on the website."""
    done = _run(full.data_dir, "from barrel.store.repo import get_repo\nget_repo()")
    assert done.returncode and "told to read the full dataset" in done.stderr


# ---------------------------------------------------------------------------
# The answers
# ---------------------------------------------------------------------------
def _run(data: Path, code: str, given: str = "") -> subprocess.CompletedProcess:
    env = {**os.environ, "BARREL_DATA_DIR": str(data), "BARREL_EDITION": "public", "BARREL_OFFLINE": "1", "PYTHONPATH": str(PROJECT_ROOT / "backend"), "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-c", f"import barrel\n{code}"], input=given, env=env, capture_output=True, text=True, encoding="utf-8", timeout=900)


ASK = """
import json, sys
from fastapi.testclient import TestClient
from barrel.api.main import create_app
client, out = TestClient(create_app(), raise_server_exceptions=False), {}
for name, (path, body) in json.load(sys.stdin).items():
    r = client.get(path) if body is None else client.post(path, json=body)
    out[name] = [r.status_code, r.json()]
print(json.dumps(out))
"""
NETWORK = {"product": "DISTILLATE", "month": None, "cost_case": "mid", "committed_pct": 0, "keep_two_way": True, "fuel_credits": None, "demand": [], "edits": [], "prices": [],
           "stocks_cost": None, "exports_cost": None, "output_cost": None, "unmet_cost": None}
MARGINAL = {"destination": "new_york_harbor", "grade": "ULSD", "modes": [], "rvp_psi": None, "order_date": None, "needed_by": None, "prices": [], "edits": [], "waits": []}
QUESTIONS = {
    "level": "What is the New York Harbor ULSD price?", "crack": "What is the 3-2-1 crack?", "two places": "Compare ULSD prices in New York Harbor and Los Angeles.", "midwest": "What is the ULSD price in the Midwest?",
    "past": "What was the WTI price in March 2022?", "propane": "What is the propane price?", "moves": "Which prices moved most this week?", "fair": "Is the New York Harbor ULSD spread rich or cheap?",
    "arb": "Is the ULSD arb from the Gulf Coast to New York Harbor open?", "source": "Where does the WTI price come from?", "margin": "What is the refining margin on the Gulf Coast?",
}
CALLS = {
    "meta": ("/api/meta", None), "edition": ("/api/data/edition", None), "sources": ("/api/data/sources", None), "board": ("/api/prices/board", None), "spreads": ("/api/prices/spreads", None),
    **{f"average {i}": (f"/api/prices/average?id={i}", None) for i in ("CRUDE", "ULSD", "HEATING_OIL")}, "unknown average": ("/api/prices/average?id=WTI", None),
    "average through the year": ("/api/seasonal?key=STEO.DSWHUUS_$.M", None), "forecast through the year": ("/api/seasonal?key=STEO.DSWHUUS_$.M&at=2099-12-31", None),
    "forecast only": ("/api/seasonal?key=STEO.WTIPUUS.M&at=2099-12-31", None), "month without a figure": ("/api/lineage?ref=series:STEO.WTIPUUS.M@2024-06-30", None),
    "series": ("/api/series?keys=D.price_spot.WTI.Cushing, OK", None), "seasonal": ("/api/seasonal?key=D.price_spot.WTI.Cushing, OK", None), "lineage": ("/api/lineage?ref=series:D.price_spot.WTI.Cushing, OK@2026-12-22", None),
    "no such series": ("/api/series?keys=D.stocks_end.WTI.P1", None), "detail": ("/api/prices/detail?id=WTI", None), "history": ("/api/prices/history?ids=ULSD_NYH_USGC", None), "fair value": ("/api/prices/fair-value", None),
    "typed": ("/api/prices/arbitrage", {"origin": {"value": 200, "unit": "c/gal"}, "destination": {"value": 215, "unit": "c/gal"}, "freight": {"value": 6, "unit": "c/gal"}}),
    "listed": ("/api/prices/arbitrage", {"origin": {"series": "ULSD_USGC"}, "destination": {"series": "ULSD_NYH"}}),
    "brief": ("/api/brief", None), "watchlist": ("/api/watchlist", None), "hubs": ("/api/map/hubs?product=DISTILLATE", None), "similar": ("/api/signals/analogs?product=DISTILLATE&region=P1", None),
    "tightness": ("/api/signals/tightness?product=DISTILLATE&region=P1", None), "frames": ("/api/replay/frames?product=DISTILLATE&start=2022-09-30&end=2022-12-30", None),
    "calls": ("/api/replay/decisions?product=DISTILLATE&region=P1", None), "moves": ("/api/events/moves?limit=200", None), "price move": ("/api/autopsy/move:ULSD_NYH_USGC:2022-05-06?product=DISTILLATE&region=P1", None),
    "monitoring": ("/api/monitoring", None), "imports": ("/api/prices/imports", None), "harvey": ("/api/autopsy/hurricane-harvey-2017", None), "margin": ("/api/refining/economics", {"region": "P3"}), "plants": ("/api/refining/compare", {"region": "P3"}),
    "network": ("/api/network/optimize", NETWORK), "marginal": ("/api/marginal/run", MARGINAL), "priced marginal": ("/api/marginal/run", {**MARGINAL, "prices": [{"place": "houston", "value": 200, "unit": "c/gal"}]}),
    **{f"ask {k}": ("/api/assistant/ask", {"question": q}) for k, q in QUESTIONS.items()},
}


@pytest.fixture(scope="module")
def answers(public) -> dict[str, tuple[int, dict]]:
    done = _run(public, ASK, json.dumps(CALLS))
    assert done.returncode == 0, done.stderr[-3000:]
    return {k: tuple(v) for k, v in json.loads(done.stdout.strip().splitlines()[-1]).items()}


@pytest.mark.data
def test_no_answer_is_an_error_of_the_server(answers):
    assert not {k: a for k, (status, a) in answers.items() if status >= 500}
    m = answers["monitoring"][1]
    assert "train.ps1" not in m["outdated_text"] + (m["reason"] or ""), "a reader of the site cannot run it"
    assert "in this browser" in answers["imports"][1]["privacy"], "there is no folder data/user on the site"


@pytest.mark.data
def test_a_missing_price_comes_with_its_reason_and_a_way_on(answers):
    assert answers["no such series"] == (404, {"error": "No series called D.stocks_end.WTI.P1."})
    for name in ("detail", "history", "listed", "price move", "series", "seasonal", "lineage"):
        status, a = answers[name]
        assert status == 404 and "Refinitiv" in a["error"] and a["see"]["url"].startswith("https://www.eia.gov/"), name
    for name in ("board", "spreads"):
        status, a = answers[name]
        assert status == 200 and a["groups"] == [] and "Refinitiv" in a["missing"]["text"] and a["missing"]["see"] and "Type your own price" in a["missing"]["instead"], name
    status, fair = answers["fair value"]
    assert status == 200 and not fair["available"] and "Refinitiv" in fair["reason"]
    assert answers["unknown average"][0] == 404 and "CRUDE, GASOLINE" in answers["unknown average"][1]["error"]
    status, a = answers["forecast only"]
    assert status == 404 and a["error"].startswith("BARREL has only the months that EIA forecasts.") and a["see"]["url"].startswith("https://www.eia.gov/outlooks/")
    status, a = answers["month without a figure"]
    assert status == 200 and a["value"] is None and a["class"] == "UNAVAILABLE" and a["terms"][0]["missing_reason"] == answers["forecast only"][1]["error"]


@pytest.mark.data
def test_averages_of_eia_stand_where_the_prices_were_and_say_what_they_are(answers, full):
    board = answers["board"][1]
    tables = {t["id"]: t for t in board["context"]}
    assert list(tables) == ["wholesale", "lease", "premium", "regular", "diesel"]
    obs = pd.read_parquet(_tables(full.data_dir) / "steo_obs.parquet")
    obs = obs[obs["source_series_id"].astype(str) == "STEO.DSWHUUS_$.M"].set_index("period")["value"]
    ulsd = next(r for r in tables["wholesale"]["rows"] if r["id"] == "ULSD")
    assert ulsd["season"]["value"] == pytest.approx(42 * obs[ulsd["season"]["period"]], abs=1e-3) and ulsd["season"]["data_class"] == "ESTIMATED"
    assert ulsd["ahead"]["data_class"] == "FORECAST" and ulsd["ahead"]["period"] > ulsd["season"]["period"]
    one = answers["average ULSD"][1]
    assert one["last"]["value"] == ulsd["season"]["value"] and "whole country" in one["limit"] and [x["id"] for x in one["lines"]] == ["ULSD", "ahead", "CRUDE"]
    assert one["lines"][1]["data_class"] == "FORECAST" and answers["average CRUDE"][1]["over_crude"] is None
    year, later = (answers[f"{k} through the year"][1] for k in ("average", "forecast"))        # what a click on the average opens
    assert year["at"] == ulsd["season"]["period"] and year["unit"] == "$/gal" and year["stats"]["value"] == pytest.approx(obs[year["at"]]) and year["other_classes"]["current"] == "ESTIMATED"
    assert later["at"] > year["at"] and later["stats"]["data_class"] == "FORECAST", "without a date the year ends before EIA's forecast"


@pytest.mark.data
def test_calculations_take_an_average_or_wait_for_a_typed_price(answers):
    status, typed = answers["typed"]
    assert status == 200 and typed["margin"]["cents"] == pytest.approx(9)
    margin = answers["margin"][1]
    assert margin["prices_text"].startswith("EIA's US averages for") and margin["prices_text"] in margin["headline"] and margin["history"] is None and "no spot prices" in margin["proxies"]["text"]
    assert all(s["usual_move"] is None for s in margin["sensitivities"]), "a monthly average has no daily moves"
    network = answers["network"][1]
    assert network["cargo_value"]["data_class"] in {"ESTIMATED", "FORECAST", "REPORTED"} and "whole country" in network["cargo_value"]["note"]
    assert all(r["one_more"]["market_gap"] is None for r in network["regions"])
    empty, priced = answers["marginal"][1], answers["priced marginal"]
    assert empty["options"] == [] and "Type a price" in empty["headline"] and len(empty["needs_price"]) > 5
    assert priced[0] == 200 and [o["source_id"] for o in priced[1]["options"] if o["rank"]] and priced[1]["options"][0]["landed"]["value"] > 84


@pytest.mark.data
def test_screens_without_prices_say_so_and_offer_no_empty_choice(answers):
    assert answers["meta"][1]["edition"] == "public"
    brief = answers["brief"][1]
    assert brief["prices"] == [] and [x["reason"] for x in brief["left_out"] if x["section"] == "Prices and spreads"][0].startswith("This public edition has no spot prices")
    watch = answers["watchlist"][1]
    assert not [o["id"] for o in watch["options"] if o["id"].startswith(("price.", "spread."))] and len(watch["rows"]) == len(watch["defaults"]) and watch["note"] is None
    hubs = answers["hubs"][1]
    assert hubs["period"] is None and hubs["missing"]["see"] and {h["id"] for h in hubs["hubs"] if h["left_out"]} >= {"new_york_harbor", "us_gulf_coast"} and "Refinitiv" not in hubs["source"]
    similar = answers["similar"][1]
    assert {m["measure"] for m in similar["summary"]} == {"stocks"} and "price" not in similar["verdict"] and not {"price", "spread"} & {f["id"] for f in similar["features"]}
    assert [p["kind"] for p in answers["frames"][1]["prices"]] == ["retail"] and "no spot prices" in answers["frames"][1]["notes"][1]
    assert not [c["id"] for c in answers["calls"][1]["choices"] if c["id"].startswith("price:")]
    moves = answers["moves"][1]
    assert moves["moves"] and {m["kind"] for m in moves["moves"]} == {"stocks"} and "price" not in moves["method"]
    harvey = answers["harvey"][1]
    assert "This public edition has no spot prices" in harvey["headline"] and {p["kind"] for p in harvey["price_lines"]} == {"retail"} and not any("EIA publishes spot prices" in x for x in harvey["limitations"])
    prices = next(s for s in answers["sources"][1]["sources"] if s["id"] == "eia_spot_and_futures_prices")
    assert (prices["role"], prices["status"]) == ("withheld", "not shown here") and any("Some forecasts" in x for x in prices["used_for"])
    assert {s["status"] for s in answers["sources"][1]["sources"] if s["role"] == "live"} == {"not shown here"}, "nobody asks for live alerts on the public site"
    left = {r["id"]: r for r in answers["edition"][1]["left_out"]}
    assert set(left) >= {"spot_prices", "futures_prices", "fair_value"} and all(left[i]["proof"] and left[i]["see"] for i in ("spot_prices", "futures_prices"))


def test_the_map_does_not_rest_on_the_old_list_of_ports():
    """That list has no licence. The docks of the Army Corps decide now which hexagons of the coast stay dry."""
    geo = get_settings().geo_dir
    if not (geo / "hex" / "manifest.json").exists():
        pytest.skip("The map files are not here.")
    for name in ("manifest.json", "hex/manifest.json"):
        text = (geo / name).read_text(encoding="utf-8")
        assert "Petroleum_Ports" not in text and "FracTracker" not in text, name
    assert not list(geo.rglob("*petroleum_ports*"))
    code = "".join(p.read_text(encoding="utf-8") for p in [*(PROJECT_ROOT / "tools" / "hexworld").glob("*.py"), *(PROJECT_ROOT / "tools").glob("geo_*.py"), PROJECT_ROOT / "tools" / "build_geo.py"])
    assert "Petroleum_Ports" not in code and "petroleum_ports" not in code


@pytest.mark.data
def test_the_assistant_answers_with_an_average_or_refuses_with_better_questions(answers):
    said = {k: answers[f"ask {k}"][1] for k in QUESTIONS}
    words = {k: "".join(p["text"] for p in a["headline"]["parts"]) for k, a in said.items()}
    for k in ("level", "midwest", "past", "crack", "margin"):
        assert said[k]["status"] == "answered" and "average" in words[k], words[k]
    assert "no spot prices" in words["level"] and "wholesale diesel" in words["level"] and "New York" not in words["level"] and said["level"]["assumptions"] == []
    assert "March 2022" in words["past"] and "a mix of two parts wholesale gasoline and one part wholesale diesel" in words["crack"]
    for k in ("two places", "propane", "moves", "fair", "arb", "source"):
        assert said[k]["status"] == "cannot_answer" and "Refinitiv" in words[k] and said[k]["suggestions"], words[k]
    assert "gap between two places" in words["two places"] and "type both" in words["arb"]


@pytest.mark.data
def test_no_answer_holds_a_market_price(answers, full):
    """Every figure of the closed series would be found by its value. The search is that of the finished website."""
    import check_public as C

    search = C.Search(C.Closed(_tables(full.data_dir)))
    for name, (_, a) in answers.items():
        search.look(C.audit.File("site", f"{name}.json", json.dumps(a).encode()))
    assert search.problems == []


# ---------------------------------------------------------------------------
# Forecasts that rest on prices
# ---------------------------------------------------------------------------
def test_stored_results_give_the_newest_answer_that_was_known():
    from barrel.forecasting import worked_out as W

    rows = [dict(kind="weekly", version="v", model="ridge", key="k", horizon=1, week=pd.Timestamp("2026-01-02"), known_by=pd.Timestamp(at, tz="UTC"), start=1.0, flows=2.0, prices=p) for at, p in (("2026-01-08", 0.5), ("2026-01-07", 0.25))]
    results = W.Results(pd.DataFrame(rows), pd.DatetimeIndex([]))
    target = type("T", (), {"key": "k"})
    design = lambda at: type("D", (), {"weeks": pd.DatetimeIndex(["2026-01-02"]), "known_by": pd.DatetimeIndex([at], tz="UTC"), "target": target, "horizon": 1})
    assert results.find("v", "ridge", design("2026-01-09"), 0) == (3.5, {"flows": 2.0, "prices": 0.5, "season": 1.0})
    assert results.find("v", "ridge", design("2026-01-07 12:00"), 0)[0] == 3.25, "a later price was not known then"
    with pytest.raises(LookupError, match="no forecast from the report for the week ending 2 January 2026"):
        results.find("v", "ridge", design("2026-01-06"), 0)


@pytest.mark.data
def test_the_public_edition_shows_the_forecast_of_the_full_one(repo, full):
    """The models run on the full data, and the table keeps what they said. So both editions show the same figures."""
    from itertools import islice

    from barrel.forecasting import weekly
    from barrel.forecasting import worked_out as W
    from barrel.forecasting.features import FeatureBuilder
    from barrel.forecasting.registry import Registry
    from barrel.forecasting.targets import TARGETS

    rows = list(islice(W._weekly(repo), 24))
    assert rows and not any(k in r for r in rows for k in ("margin", "brent_wti", "price_trend", "east_gulf")), "four inputs about prices are one effect"
    results, fb, registry = W.Results(pd.DataFrame(rows).fillna(0.0), pd.DatetimeIndex([])), FeatureBuilder(repo), Registry()
    bundles, checked = {registry.current(n).version: registry.current(n) for n in registry.names()}, 0
    for r in rows:
        d = fb.build(TARGETS[r["key"]], r["horizon"])
        if r["week"] == d.weeks[-1]:
            own = weekly.predict_move(bundles[r["version"]], r["model"], d, np.empty(0))
            assert results.find(r["version"], r["model"], d, len(d.weeks) - 1)[0] == pytest.approx(own, abs=1e-9)
            checked += 1
    assert checked >= 5
