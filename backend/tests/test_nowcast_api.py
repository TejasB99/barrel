"""The endpoints for the next report, the ledger and the check of the models. The ledger here is always a temporary one."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app
from barrel.api.routers import nowcast as R
from barrel.config import get_settings
from barrel.core.calendar import wpsr_release
from barrel.forecasting import ledger as L
from barrel.forecasting import monitoring as Q
from barrel.forecasting import nowcast as N
from barrel.forecasting import shared as X
from barrel.forecasting import validation as V
from barrel.forecasting.ledger import Ledger
from barrel.forecasting.registry import NotTrained, Registry
from barrel.store.repo import Repo

pytestmark = pytest.mark.data
GAS = N.HEADLINES[1]


@pytest.fixture(scope="module")
def client(repo) -> TestClient:
    try:
        N.trained(Registry(N.KIND))
    except NotTrained:
        pytest.skip("The nowcast has not been trained on this computer.")
    return TestClient(create_app())


@pytest.fixture(autouse=True)
def book(tmp_path, monkeypatch):
    """A ledger in a temporary folder. Fails if a test touched the real one."""
    real = get_settings().ledger_dir
    before = {p: p.stat().st_mtime_ns for p in real.glob("*")} if real.exists() else None
    monkeypatch.setattr(L, "get_settings", lambda: replace(get_settings(), data_dir=tmp_path))
    yield lambda at: Ledger(clock=lambda: at)
    assert ({p: p.stat().st_mtime_ns for p in real.glob("*")} if real.exists() else None) == before


def get(client: TestClient, path: str, status: int = 200) -> dict:
    r = client.get(path)
    assert r.status_code == status, r.text
    return r.json()


def estimate(repo, week: pd.Timestamp, value: float, key: str = GAS) -> dict:
    return {"target": key, "name": "Gasoline", "week": f"{week:%Y-%m-%d}", "release_at": wpsr_release(week.date()).at.astimezone(timezone.utc).isoformat(), "previous": value - 1, "estimate": value, "unit": "MMbbl", "low80": value - 3, "high80": value + 3,
            "low95": value - 6, "high95": value + 6, "rules": {"no_change": value - 1}, "model": "nowcast/stocks/test", "dataset": "test", "inputs": {"report": "2026-01-01", "prices_to": "2026-01-02", "weather_to": None}}


# -- the next report ---------------------------------------------------------------------
def test_the_next_report(client, repo):
    n = get(client, "/api/nowcast")
    assert n["available"] and n["live"] and n["week"] == f"{repo.latest_period('W') + pd.Timedelta(days=7):%Y-%m-%d}" and n["status"] in {"waiting", "out"}
    assert [r["key"] for r in n["rows"][:5]] == list(N.HEADLINES) and len(n["rows"]) == 30 and any("surveys" in x for x in n["limitations"])
    for r in n["rows"]:
        assert r["previous"]["data_class"] == "REPORTED" and r["previous"]["ref"] and r["estimate"]["data_class"] in {"ESTIMATED", "FORECAST"} and r["estimate"]["unit"] == r["unit"]
        assert r["estimate"]["value"] - r["previous"]["value"] == pytest.approx(r["change"]) == pytest.approx(sum(d["effect"] for d in r["drivers"]))
        assert r["low95"] <= r["low80"] < r["high80"] <= r["high95"] and r["average_miss"] > 0 and len(r["rules"]) == 3 and r["verdict"]
        assert r["last"]["recorded"] is False and r["last"]["error"] == pytest.approx(r["last"]["estimate"] - r["last"]["actual"]["value"])
    assert n["last_text"].startswith("Backtest of the report for the week ending") and "of 30 figures were inside the 80% range." in n["last_text"]
    traced = get(client, f"/api/lineage?ref={n['rows'][1]['previous']['ref']}")
    assert traced["value"] == n["rows"][1]["previous"]["value"]


def test_the_screen_says_when_newer_models_wait_for_a_later_report(client):
    """An estimate in the ledger stands. A reader who sees another version there than on the model card must find the reason."""
    n = get(client, "/api/nowcast")
    waiting = [b.card["first_report"] for m, b in N.trained(Registry(N.KIND)).items() if b.version != n["model_versions"][m]]
    assert ("BARREL has newer models." in n["basis"]) == bool(waiting) and all(first > n["week"] for first in waiting)


def test_a_sentence_about_luck_rests_on_the_models_behind_the_estimate(client, repo):
    """After a training, the models before it can still serve one report. Their estimate must not borrow the test of the new ones."""
    n = X.next_report(repo)
    entries = [e for card in n.cards.values() for e in card["models"]]
    p = {e["key"]: x for e, x in zip(entries, V.adjusted([e["against"][N.hardest_rule(e)]["p_value"] for e in entries]))}
    for r in get(client, "/api/nowcast")["rows"]:
        assert r["verdict"] == N.verdict(n.estimates[r["key"]].entry, p[r["key"]]) == get(client, f"/api/lineage?ref={r['estimate']['ref']}")["model"]["record"]
    worse = {m: card | {"models": [e | {"against": {k: a | {"p_value": 0.9} for k, a in e["against"].items()}} for e in card["models"]]} for m, card in n.cards.items()}
    assert set(X.corrected(N.KIND, worse).values()) == {0.9} != set(X.corrected(N.KIND).values())


def test_a_past_date_sees_nothing_that_came_later(client, repo):
    release = wpsr_release(pd.Timestamp("2024-03-15").date()).at
    before = get(client, f"/api/nowcast?as_of={(release - timedelta(hours=2)).isoformat()}".replace("+", "%2B"))
    after = get(client, f"/api/nowcast?as_of={(release + timedelta(hours=2)).isoformat()}".replace("+", "%2B"))
    assert (before["week"], before["last_week"], after["last_week"]) == ("2024-03-15", "2024-03-08", "2024-03-15") and before["status"] == "past" and not before["live"]
    said, came = before["rows"][1], after["rows"][1]["last"]
    assert came["actual"]["value"] == float(repo.get(GAS)["2024-03-15"]) and came["actual"]["value"] not in (said["estimate"]["value"], said["previous"]["value"])
    assert said["last"]["week"] == "2024-03-08" and "only what was public when the report before it came out" in before["basis"]
    recent = get(client, f"/api/nowcast?as_of={(wpsr_release(repo.latest_period('W').date()).at + timedelta(days=1)).isoformat()}".replace("+", "%2B"))
    assert (recent["live"], recent["status"]) == (True, "past") and "public on the date you chose" in recent["basis"]


def test_a_date_on_screen_shows_the_estimate_beside_the_figure(client, repo):
    n = get(client, "/api/nowcast?at=2026-06-08")
    assert (n["week"], n["last_week"], n["status"], n["live"]) == ("2026-06-12", "2026-06-05", "known", False)
    for r in n["rows"]:
        came = float(repo.get(r["key"])["2026-06-12"])
        assert r["actual"]["value"] == pytest.approx(came) and r["error"] == pytest.approx(r["estimate"]["value"] - came) and r["inside80"] == (r["low80"] <= came <= r["high80"])
    hidden = get(client, "/api/nowcast?at=2026-06-08&as_of=2026-06-12")
    assert hidden["status"] == "past" and all(r["actual"] is None and r["error"] is None for r in hidden["rows"])
    assert hidden["week"] == n["week"] and hidden["known_by"] < n["known_by"]              # five days before the report, less was known
    assert get(client, "/api/nowcast?at=2027-03-31")["week"] == get(client, "/api/nowcast")["week"]


def test_there_is_a_reason_when_there_is_no_estimate(client):
    n = get(client, "/api/nowcast?as_of=2014-03-01")
    assert not n["available"] and "first test estimate" in n["reason"] and n["week"] == "2014-02-28" and n["rows"] == []


def test_a_recorded_estimate_takes_the_place_of_the_backtest(client, repo, book):
    week = repo.latest_period("W")
    release = wpsr_release(week.date()).at
    actual = float(repo.get(GAS)[week])
    book(release - timedelta(hours=3)).add([estimate(repo, week, actual + 1.25)])
    n = get(client, "/api/nowcast")
    row = next(r for r in n["rows"] if r["key"] == GAS)["last"]
    assert n["last_text"].startswith("Recorded before the report") and "1 of 1 figures" in n["last_text"]            # the 29 backtests beside it are not part of the count
    assert row["recorded"] and row["estimate"] == pytest.approx(actual + 1.25) and row["error"] == pytest.approx(1.25) and "1.25 MMbbl too high" in row["text"]
    early = (release - timedelta(hours=5)).isoformat().replace("+", "%2B")
    assert all(r["last"] is None or not r["last"]["recorded"] for r in get(client, f"/api/nowcast?as_of={early}")["rows"])


def test_the_report_is_out_but_not_in_the_data(client, repo, monkeypatch):
    out = wpsr_release((repo.latest_period("W") + pd.Timedelta(days=7)).date()).at + timedelta(minutes=5)
    monkeypatch.setattr(R, "utc_now", lambda: out.astimezone(timezone.utc))
    n = get(client, "/api/nowcast")
    assert n["status"] == "out" and "Refresh the data" in n["status_text"] and n["available"] and n["rows"][0]["estimate"]["data_class"] == "ESTIMATED"
    monkeypatch.setattr(R, "utc_now", lambda: (out - timedelta(days=5)).astimezone(timezone.utc))
    early = get(client, "/api/nowcast")
    assert early["status"] == "waiting" and early["rows"][0]["estimate"]["data_class"] == "FORECAST"           # the report week was not over


# -- history ----------------------------------------------------------------------------------
def test_past_estimates_of_one_series(client, repo, book):
    week = repo.latest_period("W")
    book(wpsr_release(week.date()).at - timedelta(hours=3)).add([estimate(repo, week, 230.0)])
    h = get(client, "/api/nowcast/history?product=GASOLINE&region=US&weeks=52")
    assert h["available"] and len(h["actual"]["dates"]) == 52 and h["actual"]["dates"][-1] == f"{week:%Y-%m-%d}" and h["actual"]["dates"] == h["estimate"]["dates"] == h["rule"]["dates"]
    assert h["actual"]["data_class"] == "REPORTED" and h["estimate"]["data_class"] == "ESTIMATED" and "backtests" in h["note"]
    for date, a, e, x, low, high in zip(h["actual"]["dates"], h["actual"]["values"], h["estimate"]["values"], h["error"]["values"], h["low80"]["values"], h["high80"]["values"]):
        assert a == pytest.approx(float(repo.get(GAS)[date])) and x == pytest.approx(e - a) and low < e < high
    assert [r["estimate"] for r in h["recorded"]] == [230.0] and {s["period"] for s in h["scores"]} == {"test", "choose"} and len(h["against"]) == 3


@pytest.mark.parametrize("query", ["product=CRUDE&region=US", "product=GASOLINE&region=P4", "product=CRUDE&region=P1&measure=utilization"])
def test_the_record_is_held_against_the_best_simple_rule_of_the_same_years(client, query):
    h = get(client, f"/api/nowcast/history?{query}")
    best, score = min(h["against"], key=lambda a: a["average_miss"]), {s["period"]: s for s in h["scores"]}
    assert score["test"]["rule_miss"] == pytest.approx(best["average_miss"]) and h["rule"]["name"] == best["name"]
    bundle = Registry(N.KIND).current("utilization" if "utilization" in query else "stocks")
    m = bundle.table("metrics").astype({"key": str})
    before = m[(m["key"] == h["key"]) & (m["period"] == "choose") & m["model"].isin(list(N.RULES))]["mae"].min()
    assert score["choose"]["rule_miss"] == pytest.approx(before)


def test_history_for_a_past_date_ends_there(client):
    h = get(client, "/api/nowcast/history?product=CRUDE&region=P3&measure=utilization&as_of=2020-05-01&weeks=700")
    assert h["actual"]["dates"][-1] == "2020-04-24" and h["actual"]["dates"][0] == "2015-01-09" and h["unit"] == "%"
    assert not get(client, "/api/nowcast/history?product=CRUDE&region=US&as_of=2014-06-01")["available"]


@pytest.mark.parametrize("query, words", [("product=JET&region=P1A", "no forecast for New England"), ("product=JET&region=US&measure=utilization", "Choose crude oil"), ("product=ETHANOL&region=US", "no forecast for")])
def test_history_says_why_there_is_none(client, query, words):
    h = get(client, f"/api/nowcast/history?{query}")
    assert not h["available"] and words in h["reason"]


def test_unknown_names_are_refused(client):
    assert "Unknown region" in get(client, "/api/nowcast/history?region=ATLANTIS", 404)["error"]
    assert "Unknown product" in get(client, "/api/nowcast/history?product=PROPANE", 404)["error"]
    assert "no estimate for imports" in get(client, "/api/nowcast/history?measure=imports", 404)["error"]
    assert "12 characters" in get(client, "/api/ledger?seen=abc", 422)["error"]


# -- the ledger -----------------------------------------------------------------------------------
def test_an_empty_ledger(client):
    r = get(client, "/api/ledger")
    assert r["check"]["ok"] and r["records"] == r["accuracy"] == r["late_records"] == [] and "no real track record" in r["summary"] and not L.Ledger().folder.exists()
    assert len(r["backtests"]) == 60 and {b["target"] for b in r["backtests"]} == set(N.HEADLINES) and "not in the ledger" in r["backtest_note"]


def test_the_summary_for_a_past_date_speaks_about_that_date(client, repo, book):
    week = repo.latest_period("W")
    book(wpsr_release(week.date()).at - timedelta(hours=3)).add([estimate(repo, week, 230.0)])
    assert "recorded estimates for 1 report before it came out. No outcome is known yet." in get(client, "/api/ledger")["summary"]
    then = get(client, "/api/ledger?as_of=2024-06-01")
    assert then["records"] == [] and then["summary"].startswith("BARREL had not recorded an estimate by the date you chose, so there is no real track record.")


def test_forecasts_late_estimates_and_backtests_stay_apart(client, repo, book):
    week = repo.latest_period("W")
    release, actual = wpsr_release(week.date()).at, float(repo.get(GAS)[week])
    book(release - timedelta(hours=9)).add([estimate(repo, week, actual + 2)])
    book(release - timedelta(hours=3)).add([estimate(repo, week, actual + 1)])
    book(release + timedelta(days=1)).add([estimate(repo, week, actual)], late=True)
    assert book(release + timedelta(days=1)).settle(repo) == 1
    r = get(client, "/api/ledger")
    assert r["check"]["ok"] and (r["check"]["forecasts"], r["check"]["outcomes"]) == (3, 1)
    assert [(x["n"], x["counts"]) for x in r["records"]] == [(2, True), (1, False)] and [x["n"] for x in r["late_records"]] == [3]
    (ahead,), (late,) = r["accuracy"], r["late_accuracy"]
    assert ahead["reports"] == 1 and ahead["average_miss"] == pytest.approx(1.0) and late["average_miss"] == pytest.approx(0.0) and ahead["rules"][0]["average_miss"] == pytest.approx(0.0, abs=1e-9)
    assert r["records"][0]["actual"]["value"] == pytest.approx(actual) and r["records"][0]["error"] == pytest.approx(1.0) and "too few to judge" in r["summary"]
    assert get(client, f"/api/ledger?seen={r['check']['fingerprint']}")["check"]["ok"]

    then = get(client, f"/api/ledger?as_of={(release - timedelta(hours=5)).isoformat()}".replace("+", "%2B"))
    assert [x["n"] for x in then["records"]] == [1] and then["records"][0]["actual"] is None and then["late_records"] == [] and then["records"][0]["counts"]
    assert max(b["week"] for b in then["backtests"]) < f"{week:%Y-%m-%d}"


def test_a_changed_ledger_fails_its_check(client, repo, book):
    week = repo.latest_period("W")
    book(wpsr_release(week.date()).at - timedelta(hours=3)).add([estimate(repo, week, 230.0)])
    path = L.Ledger().folder / "forecasts.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace("230.0", "231.0"), encoding="utf-8", newline="\n")
    check = get(client, "/api/ledger")["check"]
    assert not check["ok"] and "failed its check" in check["text"] and "no longer matches its hash" in check["problems"][0]
    path.write_text("[1, 2]\n", encoding="utf-8", newline="\n")
    broken = get(client, "/api/ledger")
    assert not broken["check"]["ok"] and broken["records"] == [] and get(client, "/api/nowcast")["available"]


# -- monitoring ---------------------------------------------------------------------------------------
@pytest.fixture
def saved(tmp_path, monkeypatch, repo):
    """A small saved check in a temporary folder."""
    path = tmp_path / "models" / "monitoring.json"
    monkeypatch.setattr(Q, "saved_at", lambda settings=None: path)

    def write(models: list[str], week: str | None = None, **other) -> None:
        horizon = {"horizon": 1, "series": 24, "ratio": 1.4, "percentile": 0.99, "unusual": True, "series_unusual": 9, "against_rule": 1.1, "cover80": 0.7, "cover_unusual": 5}
        group = {"id": "nowcast/stocks", "kind": "nowcast", "name": "Next report: closing stocks", "version": "v", "trained_from": "1996-01-01", "trained_through": "2026-12-18", "trained_at": "2026-12-29", "test_start": "2022-01-01", "reach": [1], "series": 24,
                 "state": "retrain", "text": "Recent misses are large.", "reasons": ["Recent misses are large."], "command": Q.COMMANDS["nowcast"], "horizons": [horizon], "rows": [], "inputs": []} | other
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"made_at": "2026-12-29T00:00:00+00:00", "dataset_version": "d", "latest_week": week or f"{repo.latest_period('W'):%Y-%m-%d}", "models": models, "groups": [group]}), encoding="utf-8")
    return write


def test_the_check_of_the_models(client, saved):
    missing = get(client, "/api/monitoring")
    assert not missing["available"] and missing["command"] in missing["reason"] and [d["id"] for d in missing["data"]] == ["report", "prices", "weather", "monthly"]
    saved(Q.stamp())
    m = get(client, "/api/monitoring")
    assert m["available"] and not m["outdated"] and "1 of 1 sets of models need training again" in m["summary"] and "9 of 24" in m["summary"] and m["groups"][0]["command"].endswith("-Only nowcast")


def test_an_old_check_says_so(client, saved):
    saved([*Q.stamp(), "nowcast/another"])
    assert "trained again" in get(client, "/api/monitoring")["outdated_text"]
    saved(Q.stamp(), "2020-01-03")
    assert "new weekly report" in get(client, "/api/monitoring")["outdated_text"]
    assert "not on the date you chose" in get(client, "/api/monitoring?as_of=2024-01-10")["outdated_text"]
    saved(Q.stamp(), unknown_field=1)
    assert "Another version" in get(client, "/api/monitoring")["reason"]


def test_on_the_public_site_the_time_of_a_file_says_nothing(client, saved, monkeypatch):
    """The files are copied on their way there, so their times change. A version in a name still counts, and nobody asks the reader to run something."""
    monkeypatch.setattr(Repo, "edition", property(lambda self: "public"))
    named = [m for m in Q.stamp() if ":" in m]
    saved([*named, "signals/regimes_jet.json/1"])
    assert not get(client, "/api/monitoring")["outdated"]
    saved([*named, "nowcast/stocks:an-older-one"])
    text = get(client, "/api/monitoring")["outdated_text"]
    assert "trained again" in text and "train.ps1" not in text


def test_every_response_has_its_own_name(client):
    names = client.app.openapi()["components"]["schemas"]
    assert not [n for n in names if "__" in n] and {"NowcastResponse", "NowcastHistoryResponse", "LedgerResponse", "MonitoringResponse"} <= set(names) and not client.app.state.failed_routers


def test_times_are_read_as_utc():
    assert datetime.fromisoformat("2026-12-30T15:30:00+00:00") == wpsr_release(pd.Timestamp("2026-12-25").date()).at
