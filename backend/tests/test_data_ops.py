"""Data coverage, checks, revisions and the refresh job."""

from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import citations, lineage, quality, sources
from barrel.api.main import create_app
from barrel.api.routers import data as data_router
from barrel.config import Settings
from barrel.ingest.job import Busy, RefreshJob


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


@pytest.mark.data
def test_coverage_matches_the_series_themselves(client, repo):
    body = client.get("/api/data/coverage", params={"product": "DISTILLATE", "freq": "W"}).json()
    cells = {(c["component"], c["region"]): c for c in body["cells"]}
    stocks = cells["stocks_end", "P1"]
    s = repo.get("W.stocks_end.DISTILLATE.P1")
    assert (stocks["start"], stocks["end"], stocks["observations"]) == (f"{s.index[0]:%Y-%m-%d}", f"{s.index[-1]:%Y-%m-%d}", len(s))
    assert stocks["status"] == ("complete" if len(s) == (s.index[-1] - s.index[0]).days // 7 + 1 else "gaps")
    demand = cells["product_supplied", "P1"]
    assert demand["status"] == "none" and "US only" in demand["reason"]


@pytest.mark.data
def test_every_empty_coverage_cell_gives_a_reason(client):
    for freq in "WM":
        body = client.get("/api/data/coverage", params={"product": "GASOLINE_BC", "freq": freq}).json()
        assert body["cells"]
        assert all(c["reason"] for c in body["cells"] if c["status"] == "none")
        assert all(c["ref"] for c in body["cells"] if c["status"] != "none")


def test_coverage_counts_gaps_and_ended_series(make_repo):
    weeks = pd.date_range("2025-01-03", periods=60, freq="7D")
    full, holes = pd.Series(1.0, weeks), pd.Series(1.0, weeks).drop(weeks[[10, 11, 30]])
    r = make_repo({("W", "stocks_end", "DISTILLATE", "US"): full, ("W", "stocks_end", "JET", "US"): full, ("W", "stocks_end", "JET", "P1"): holes, ("W", "stocks_end", "JET", "P2"): full[:40]})
    cells = {c["region"]: c for c in quality.coverage(r, "JET", "W") if c["component"] == "stocks_end"}
    assert cells["US"]["status"] == "complete" and cells["US"]["missing"] == 0
    assert cells["P1"]["status"] == "gaps" and cells["P1"]["missing"] == 3
    assert cells["P2"]["status"] == "ended"
    assert cells["P3"]["status"] == "none"
    assert [(f"{a:%Y-%m-%d}", f"{b:%Y-%m-%d}", n) for a, b, n in cells["P1"]["gaps"]] == [("2025-03-14", "2025-03-21", 2), ("2025-08-01", "2025-08-01", 1)]
    assert "these weeks and gives no reason" in cells["P1"]["reason"] and "week ending 3 October 2025" in cells["P2"]["reason"]
    r = make_repo({("W", "stocks_end", "JET", "US"): full, ("W", "stocks_end", "JET", "P1"): full.drop(weeks[[10]])})
    one = next(c for c in quality.coverage(r, "JET", "W") if c["region"] == "P1")
    assert one["reason"] == "EIA's file has no figure for this week and gives no reason. BARREL keeps it blank."


def test_a_reported_zero_is_a_figure_and_not_a_gap(make_repo):
    weeks = pd.date_range("2025-01-03", periods=30, freq="7D")
    barrels = pd.Series(5.0, weeks)
    barrels.iloc[4:10] = 0.0
    r = make_repo({("W", "stocks_end", "JET", "P1"): barrels.drop(weeks[[20, 21]])})
    cell = next(c for c in quality.coverage(r, "JET", "W") if c["region"] == "P1")
    assert (cell["observations"], cell["zeros"], cell["missing"]) == (28, 6, 2)


def test_a_view_of_the_past_does_not_know_the_lines_that_eia_began_later(make_repo):
    """A line that had not begun is no line that EIA does not publish."""
    weeks = pd.date_range("2020-01-03", periods=200, freq="7D")
    full = pd.Series(1.0, weeks)
    r = make_repo({("W", "stocks_end", "DISTILLATE", "US"): full, ("W", "stocks_end", "JET", "US"): full[40:], ("W", "stocks_end", "JET", "P1"): full[120:], ("W", "imports", "JET", "US"): full[120:]})
    assert {(c["component"], c["region"]) for c in quality.coverage(r, "JET", "W") if c["status"] != "none"} == {("stocks_end", "US"), ("stocks_end", "P1"), ("imports", "US")}
    then = quality.coverage(r.view("2021-06-01"), "JET", "W")
    assert {c["component"] for c in then} == {"stocks_end"}
    reasons = {c["region"]: c["reason"] for c in then if c["status"] == "none"}
    assert "by the date on screen" in reasons["P1"] and "EIA does not publish" in reasons["P2"]
    assert quality.coverage(r.view("2020-06-01"), "JET", "W") == [], "then there was no figure for this product at all"


def test_a_line_that_often_pauses_is_quiet_and_not_ended(make_repo):
    """Exports from the Rockies stop for months at a time. EIA leaves such months out."""
    months = pd.date_range("2020-01-31", periods=60, freq="ME")
    full = pd.Series(1.0, months)
    r = make_repo({("M", "stocks_end", "DISTILLATE", "US"): full, ("M", "exports", "JET", "US"): full, ("M", "exports", "JET", "P4"): full.drop(months[[*range(5, 20), *range(54, 60)]]),
                   ("M", "exports", "JET", "P2"): full.drop(months[[3, *range(40, 60)]]), ("M", "stocks_end", "JET", "P2"): full[:50]})
    cells = {(c["component"], c["region"]): c for c in quality.coverage(r, "JET", "M")}
    assert (cells["exports", "P4"]["status"], cells["exports", "P4"]["missing"], cells["exports", "P4"]["silent"]) == ("gaps", 15, 6)
    assert cells["exports", "P4"]["reason"].startswith("Nothing reported since June 2024. EIA leaves a month out")
    assert cells["exports", "P2"]["status"] == cells["stocks_end", "P2"]["status"] == "ended"
    assert cells["stocks_end", "P2"]["reason"] == "The last figure is for February 2024."


@pytest.mark.data
def test_a_line_says_when_eia_changed_what_it_holds(client):
    def changes(component, region="P1", **ask):
        cells = client.get("/api/data/coverage", params={"product": "DISTILLATE", "freq": "M", **ask}).json()["cells"]
        return [c["date"][:4] for c in next(c for c in cells if (c["component"], c["region"]) == (component, region))["changes"]]
    assert changes("adjustments") == ["2011", "2021"], "the second change is the reason why this line ended in December 2020"
    assert changes("adjustments", as_of="2015-06-01") == ["2011"] and changes("stocks_end") == [] and changes("adjustments", "P1A") == []


@pytest.mark.data
def test_total_gasoline_shows_the_parts_that_its_balance_is_made_of(client):
    body = client.get("/api/data/coverage", params={"product": "GASOLINE", "freq": "M"}).json()
    assert body["products"] == ["GASOLINE", "GASOLINE_FIN", "GASOLINE_BC"]
    assert {c["product"] for c in body["cells"] if c["component"] == "imports" and c["status"] != "none"} == {"GASOLINE_FIN", "GASOLINE_BC"}


@pytest.mark.data
def test_crude_cells_name_the_line_that_has_the_figure(client):
    cells = {(c["component"], c["region"]): c for c in client.get("/api/data/coverage", params={"product": "CRUDE", "freq": "W"}).json()["cells"]}
    for component, other in (("stocks_end", "stocks_commercial"), ("imports", "commercial_imports")):
        assert cells[component, "P3"]["status"] == "none" and cells[other, "P3"]["status"] != "none"
        assert "Commercial crude" in cells[component, "P3"]["reason"] and "Commercial crude" in cells[other, "P3"]["component_name"]


@pytest.mark.data
def test_an_empty_cell_never_says_that_eia_lacks_what_it_publishes(client):
    """EIA has the price of crude at the lease for every region, and stocks at terminals for every state. BARREL holds the first for the country and for single
    grades only, so a table of regions leaves prices out. Each reason makes sense on its own, because the assistant quotes it without the name of the line."""
    cells = lambda product: {(c["component"], c["region"]): c for c in client.get("/api/data/coverage", params={"product": product, "freq": "M"}).json()["cells"]}
    crude, distillate = cells("CRUDE"), cells("DISTILLATE")
    assert not any(component.startswith("price") for component, _ in crude) and crude["crude_gravity", "P3"]["status"] == "complete"
    assert distillate["stocks_terminal", "P1A"]["reason"] == "EIA publishes month-end stocks at refineries, terminals and gas plants for whole regions and for single states."
    assert "what arrives by tanker and barge from the Gulf Coast" in distillate["imports", "P1A"]["reason"]


# --- weekly against monthly -----------------------------------------------------------

def test_a_month_takes_each_day_from_its_own_week():
    weeks = pd.date_range("2026-01-02", "2026-03-06", freq="7D")
    rate = pd.Series(np.arange(len(weeks), dtype=float), weeks)
    months = pd.to_datetime(["2026-01-31", "2026-02-28", "2026-03-31"])
    january = np.mean([0] * 2 + [1] * 7 + [2] * 7 + [3] * 7 + [4] * 7 + [5] * 1)       # Friday 2 January ends week 0, and Saturday 31 January begins week 5
    got = quality.as_months(rate, quality.Kind.FLOW, months)
    assert got.iloc[0] == pytest.approx(january) and np.isnan(got.iloc[2])              # March is not over
    level = quality.as_months(rate, quality.Kind.STOCK, months)
    assert level.iloc[:2].tolist() == pytest.approx([4 + 1 / 7, 8 + 1 / 7]) and np.isnan(level.iloc[2])
    assert quality.as_months(rate.drop(weeks[2]), quality.Kind.FLOW, months).isna().tolist() == [True, False, True]


@pytest.mark.data
def test_weekly_against_monthly_agrees_with_the_limitations(client, repo):
    """LIMITATIONS.md, section 2, holds the same comparison, made separately for January 2021 to September 2026."""
    if repo.latest_period("M") != pd.Timestamp("2026-09-30"):
        pytest.skip("The document describes the data to September 2026.")
    for product, component, typical, pct, lean, largest, month in (
        ("DISTILLATE", "product_supplied", 120, 3.1, -69, -387, "2022-09-30"), ("GASOLINE", "product_supplied", 146, 1.6, -72, -465, "2023-09-30"),
        ("CRUDE", "exports", 194, 5.1, -39, -855, "2022-01-31"), ("DISTILLATE", "stocks_end", 2.5, 2.0, -2.3, -6.7, "2025-08-31"), ("CRUDE", "stocks_commercial", 3.8, 0.9, 2.2, 15.4, "2026-01-31"),
    ):
        body = client.get("/api/data/weekly-against-monthly", params={"product": product}).json()
        row = next(r for r in body["rows"] if r["component"] == component and r["region"] == "US")
        near = 0.5 if row["unit"] == "kb/d" else 0.05
        assert (row["typical"], row["lean"], row["largest"]) == (pytest.approx(typical, abs=near), pytest.approx(lean, abs=near), pytest.approx(largest, abs=near)), (product, component)
        assert row["typical_pct"] == pytest.approx(pct, abs=0.05) and row["largest_period"] == month and len(row["periods"]) == 69
        assert client.get("/api/lineage", params={"ref": row["weekly_ref"]}).status_code == client.get("/api/lineage", params={"ref": row["monthly_ref"]}).status_code == 200


@pytest.mark.data
def test_a_past_view_compares_only_months_known_by_then(client):
    body = client.get("/api/data/weekly-against-monthly", params={"product": "DISTILLATE", "as_of": "2018-01-15"}).json()
    assert body["until"] == "2017-10-31" and body["since"] == "2012-11-30"


@pytest.mark.data
def test_largest_gaps_are_real_and_sorted(client, repo):
    body = client.get("/api/data/checks").json()
    assert body["checks"] and all(c["ok"] for c in body["checks"] if c["critical"])
    gaps = body["largest_gaps"]
    sizes = [abs(g["residual_kbd"]) for g in gaps]
    assert sizes == sorted(sizes, reverse=True)
    for g in gaps[:3]:
        assert g["residual_kb"] == pytest.approx(g["residual_kbd"] * pd.Timestamp(g["period"]).days_in_month)
        assert client.get("/api/lineage", params={"ref": g["ref"]}).status_code == 200


@pytest.mark.data
def test_a_past_view_lists_no_later_gap(client):
    body = client.get("/api/data/checks", params={"as_of": "2018-01-01"}).json()
    gaps = body["largest_gaps"]
    assert gaps and max(g["period"] for g in gaps) <= "2017-10-31"
    months = len(pd.date_range("2010-01-31", "2017-10-31", freq="ME")) * 6
    assert {r["months"] for r in body["reconciliation"]} == {months}, "the summary counts the same months as the list below it"


@pytest.mark.data
def test_every_month_that_rounding_cannot_explain_is_in_the_list(client):
    """The summary says how many months miss by more. A reader has to find each of them below it."""
    body = client.get("/api/data/checks").json()
    outside = {r["product"]: r["outside"] for r in body["reconciliation"]}
    listed = [g["product"] for g in body["largest_gaps"] if abs(g["residual_kb"]) > body["rounding_kb"]]
    assert {p: listed.count(p) for p in outside} == outside and 0 < len(listed) < len(body["largest_gaps"])
    assert min(g["period"] for g in body["largest_gaps"]) >= body["balanced_since"]
    for r in body["reconciliation"]:
        assert r["within_rounding"] == pytest.approx(1 - r["outside"] / r["months"])


def test_figures_that_moved_too_far_are_listed_once_they_are_public(make_repo):
    weeks = pd.date_range("2026-01-02", periods=50, freq="7D")
    r, last = make_repo({("W", "stocks_end", "DISTILLATE", "US"): pd.Series(np.arange(50.0), weeks)}), f"{weeks[-1]:%Y-%m-%d}"
    found = [{"key": "W.stocks_end.DISTILLATE.US", "name": "U.S. Ending Stocks of Distillate Fuel Oil, Weekly", "period": last, "unit": "MMbbl", "value": 49.0, "previous": 48.0, "change": 1.0,
              "usual_low": -0.2, "usual_high": 0.3, "earlier_changes": 40}]
    listed = data_router._unusual(r, found)
    assert [(f.freq, f.ref) for f in listed] == [("W", f"series:W.stocks_end.DISTILLATE.US@{last}")]
    assert data_router._unusual(r.view(weeks[-1].date()), found) == [], "a week is not public on the day it ends"
    assert data_router._unusual(r, []) == [] and data_router._unusual(r, None) is None


@pytest.mark.data
def test_an_unusual_figure_is_the_newest_of_its_series_and_opens_its_source(client, repo):
    for f in client.get("/api/data/checks").json()["unusual"] or []:
        period, value = repo.latest(f["key"])
        assert f"{period:%Y-%m-%d}" == f["period"] and value == pytest.approx(f["value"]) and not f["usual_low"] <= f["change"] <= f["usual_high"]
        assert client.get("/api/lineage", params={"ref": f["ref"]}).json()["title"] == f["name"]


def _copy(folder, name, seen_at, values):
    weeks = pd.to_datetime(["2026-12-04", "2026-12-11", "2026-12-18"])[: len(values)]
    pd.DataFrame({"key": "W.stocks_end.JET.US", "period": weeks, "native": values, "seen_at": seen_at}).to_parquet(folder / f"weekly_{name}.parquet", index=False)


def test_revisions_compare_the_two_latest_copies_by_time_not_by_name(tmp_path):
    _copy(tmp_path, "zzz", "2026-12-16T00:00:00+00:00", [100.0, 110.0])
    assert quality.revisions(tmp_path)["compared"] == 0
    _copy(tmp_path, "aaa", "2026-12-23T00:00:00+00:00", [100.0, 104.0, 120.0])
    r = quality.revisions(tmp_path)
    assert (r["compared"], r["changed"]) == (2, 1)
    assert r["rows"][0]["difference"] == pytest.approx(-6)


def test_a_past_view_knows_only_the_copies_seen_by_then(tmp_path):
    _copy(tmp_path, "a", "2026-12-16T00:00:00+00:00", [100.0, 110.0])
    _copy(tmp_path, "b", "2026-12-23T00:00:00+00:00", [100.0, 104.0, 120.0])
    before = quality.revisions(tmp_path, until=pd.Timestamp("2026-12-20", tz="UTC"))
    assert len(before["copies"]) == 1 and before["changed"] == 0


def test_a_withdrawn_value_counts_as_a_revision(tmp_path):
    _copy(tmp_path, "a", "2026-12-16T00:00:00+00:00", [100.0, 110.0])
    _copy(tmp_path, "b", "2026-12-23T00:00:00+00:00", [100.0, np.nan])
    assert quality.revisions(tmp_path)["changed"] == 1


def test_lineage_shows_what_eia_said_about_the_week_before(make_repo, tmp_path):
    """Only a changed figure counts, and a past view knows only the copies seen by then."""
    weeks = pd.to_datetime(["2026-12-04", "2026-12-11", "2026-12-18"])
    repo = make_repo({("W", "stocks_end", "JET", "US"): pd.Series([0.1, 0.104, 0.12], weeks)})
    _copy(tmp_path, "20261211_a", "2026-12-16T16:00:00+00:00", [100.0, 110.0])
    _copy(tmp_path, "20261211_b", "2026-12-17T16:00:00+00:00", [100.0, 110.0])
    _copy(tmp_path, "20261218_c", "2026-12-23T16:00:00+00:00", [100.0, 104.0, 120.0])
    said = lambda view, week: [r["value"] for r in lineage.explain(view, lineage.series_ref("W.stocks_end.JET.US", week), tmp_path)["terms"][0]["revisions"]]
    assert said(repo, "2026-12-11") == [110.0, 104.0]
    assert said(repo, "2026-12-04") == said(repo, "2026-12-18") == said(repo.view("2026-12-20"), "2026-12-11") == []


# --- refresh job ----------------------------------------------------------------

def _job(tmp_path, code: str, offline: bool = False) -> RefreshJob:
    settings = Settings(data_dir=tmp_path, host="", port=0, eia_api_key="not-a-real-key", offline=offline)
    return RefreshJob(settings, [sys.executable, "-c", code])


def _finish(job: RefreshJob) -> None:
    end = time.monotonic() + 20
    while job.running and time.monotonic() < end:
        time.sleep(0.05)
    assert not job.running


def test_refresh_runs_once_at_a_time_and_reports(tmp_path):
    job = _job(tmp_path, "import time; print('stage ok'); time.sleep(1.5)")
    job.start()
    assert job.running
    with pytest.raises(Busy):
        job.start()
    _finish(job)
    assert job.exit_code == 0 and job.tail() == ["stage ok"]
    job.start()     # free again
    _finish(job)


def test_failed_refresh_is_reported_without_secrets(tmp_path):
    job = _job(tmp_path, "import sys; print('bad url ?api_key=not-a-real-key'); sys.exit(3)")
    job.start()
    _finish(job)
    assert job.exit_code == 3
    assert job.tail() == ["bad url ?api_key=<EIA_API_KEY>"]


def test_offline_refresh_is_refused(tmp_path):
    with pytest.raises(ValueError, match="offline"):
        _job(tmp_path, "print(1)", offline=True).start()


@pytest.mark.data
def test_refresh_endpoint_refuses_other_sites(client, monkeypatch, tmp_path):
    job = _job(tmp_path, "print('done')")
    monkeypatch.setattr(data_router, "_job", job)
    assert client.post("/api/data/refresh", headers={"Origin": "https://evil.example"}).status_code == 403
    assert job.started_at is None
    assert client.post("/api/data/refresh", headers={"Origin": "http://127.0.0.1:8787"}).status_code == 200
    _finish(job)
    status = client.get("/api/data/refresh").json()
    assert status["ok"] is True and status["outcome"] == "nothing new"


@pytest.mark.data
def test_a_failed_refresh_says_why_and_which_data_was_kept(client, monkeypatch, tmp_path, repo):
    log = "INFO    stage weather        FAILED (SourceUnavailable: no answer) in 3.2s\n\nRefresh rejected. The previous dataset is still in use.\nFailed checks: row count did not collapse"
    job = _job(tmp_path, f"import sys; print({log!r}); sys.exit(1)")
    monkeypatch.setattr(data_router, "_job", job)
    client.post("/api/data/refresh")
    _finish(job)
    status = client.get("/api/data/refresh").json()
    assert (status["ok"], status["outcome"], status["dataset_version"]) == (False, "failed", repo.version)
    assert "kept" in status["message"] and status["reason"] == "Failed checks: row count did not collapse"
    assert status["built_at"] and f"{repo.latest_period('M'):%b %Y}" in status["newest"]
    assert [(s["name"], s["ok"], s["error"], s["seconds"]) for s in status["steps"]] == [("Degree days", False, "SourceUnavailable: no answer", 3.2)]


@pytest.mark.data
def test_a_new_dataset_counts_even_if_a_later_step_failed(client, monkeypatch, tmp_path):
    job = _job(tmp_path, "import sys; print('INFO    stage rates          FAILED (HTTPError: 503) in 1.0s'); sys.exit(2)")
    monkeypatch.setattr(data_router, "_job", job)
    client.post("/api/data/refresh")
    _finish(job)
    job.started_at = "2020-01-01T00:00:00+00:00"        # as if the dataset on screen had come from this refresh
    status = client.get("/api/data/refresh").json()
    assert status["ok"] is True and status["outcome"] == "partly" and "Treasury bill rates" in status["message"]


@pytest.mark.data
def test_a_refresh_that_could_not_check_a_source_does_not_say_nothing_new(client, monkeypatch, tmp_path):
    said = "EIA petroleum bulk file (PET): the last refresh could not check this source."
    job = _job(tmp_path, f"import sys; print('No newer data found.\\n  FAILED {said}'); sys.exit(2)")
    monkeypatch.setattr(data_router, "_job", job)
    client.post("/api/data/refresh")
    _finish(job)
    status = client.get("/api/data/refresh").json()
    assert status["outcome"] == "partly" and "could not check every source" in status["message"] and status["reason"] == said


@pytest.mark.data
def test_a_model_that_failed_again_is_not_called_a_source(client, monkeypatch, tmp_path):
    """A refresh without news repeats the step that failed last time. Then every source has answered."""
    said = "BARREL could not update the fair-value models, so the earlier result stays in use. The next refresh tries again."
    job = _job(tmp_path, f"import sys; print('No newer data found.\\n\\nUpdating the fair-value models...\\n  FAILED {said}'); sys.exit(2)")
    monkeypatch.setattr(data_router, "_job", job)
    client.post("/api/data/refresh")
    _finish(job)
    status = client.get("/api/data/refresh").json()
    assert status["outcome"] == "partly" and status["message"].startswith("The sources have nothing new, but a later step failed.") and status["reason"] == said


@pytest.mark.data
def test_the_top_bar_and_the_data_check_name_a_source_that_was_not_checked(client, monkeypatch):
    before = client.get("/api/data/checks").json()["warnings"]
    old = {"name": "EIA petroleum bulk file (PET)", "source": "eia_pet", "since": "2026-12-24", "text": "EIA petroleum bulk file (PET): the last refresh could not check this source."}
    monkeypatch.setattr("barrel.analytics.sources.out_of_date", lambda *_: [old])
    assert client.get("/api/data/checks").json()["warnings"] == [*before, old["text"]]
    meta = client.get("/api/meta").json()
    assert meta["stale"] is True and meta["problems"][-1] == old                    # the bar names the source and its day, and opens it on the Data screen


@pytest.mark.data
def test_the_top_bar_names_a_group_of_sources_that_failed(client, monkeypatch):
    """A failed weather source must not look like "Data is current"."""
    from barrel.api.routers import core

    report = {"stages": {"weather": {"ok": False}, "rates": {"ok": True}}, "warnings": ["Degree days: ConnectError. Kept the previous degree_days."]}
    monkeypatch.setattr("barrel.analytics.sources.out_of_date", lambda *_: [])
    found = core._problems(report)
    assert (found[0].name, found[0].text) == ("Degree days", report["warnings"][0]) and isinstance(client.get("/api/meta").json()["has_key"], bool)


@pytest.mark.data
def test_the_top_bar_and_the_data_check_name_a_step_that_failed_after_the_refresh(client, monkeypatch, tmp_path):
    before, failed = client.get("/api/data/checks").json()["warnings"], tmp_path / "failed_steps.json"
    failed.write_text('["ledger"]', encoding="utf-8")
    monkeypatch.setattr("barrel.training._failed_file", lambda: failed)
    assert client.get("/api/data/checks").json()["warnings"] == [*before, "BARREL could not update the estimate of the next weekly report in the ledger, so the earlier result stays in use. The next refresh tries again."]
    assert client.get("/api/meta").json()["stale"] is True


# --- documents and sources ----------------------------------------------------------

def test_documents_are_limited_to_a_fixed_list(client):
    for bad in ("nope", "..%2F..%2F.env", ".env"):
        assert client.get(f"/api/data/documents/{bad}").status_code == 404
    for d in client.get("/api/data/documents").json():
        assert client.get(f"/api/data/documents/{d['id']}").json()["markdown"].strip()


@pytest.mark.data
def test_sources_never_expose_a_key(client):
    text = client.get("/api/data/sources").text
    assert "api_key" not in text


@pytest.mark.data
def test_every_source_in_use_says_how_it_is_used_and_when_it_was_last_retrieved(client):
    body = client.get("/api/data/sources").json()
    register = {d["id"]: d for d in json.loads((data_router.get_settings().reference_dir / "dataset_registry.json").read_text(encoding="utf-8"))["datasets"]}
    in_use = [s for s in body["sources"] if register[s["id"]]["status"] == "in_use"]
    assert len(in_use) >= 28 and body["unregistered"] == []
    for s in in_use:
        assert s["role"] in {"dataset", "live", "map", "reference"} and s["status"] not in {"optional", "not used yet"}, s["id"]
        assert s["last_retrieved"] and s["retrieved_from"] in {"download", "map", "read"}, s["id"]
    for s in in_use:                    # every credit that a licence asks for, in full and without a gap to fill in
        words = register[s["id"]]["attribution_text"].split(" (month and year")[0].split(" [access date]")[0]
        assert s["attribution"].startswith(words) and "[" not in s["attribution"] and "month and year" not in s["attribution"], s["id"]
    of = {s["id"]: s for s in in_use}
    assert of["eia_spot_and_futures_prices"]["commercial_redistribution"] == "restricted" and "Refinitiv" in of["eia_spot_and_futures_prices"]["attribution"]
    assert (of["natural_earth"]["status"], of["refinery_complexity_factors"]["status"], of["nws_alerts"]["status"]) == ("part of the map", "reference file", "live request")
    assert "Crude oil pipelines" in [x["title"] for x in of["eia_energy_atlas"]["map_layers"]]
    assert all(s["newest"] for s in body["sources"] if s["role"] == "dataset"), "a reader wants to know how far each source of figures reaches"
    assert of["noaa_ncei_climate_divisions"]["newest"].startswith("Edition of "), "its months are only a yardstick, so the date of the file has to do"
    assert not [u for s in body["sources"] for u in s["used_for"] if "data/" in u or not u], "a trader does not know the files of this project"
    assert of["noaa_hurdat2"]["used_for"][0] == "Past storm tracks" and all(s["used_for"] for s in body["sources"])
    for s in body["sources"]:           # one source has a file for each of 575 counties
        assert len(s["files"]) == min(s["file_count"], data_router.LISTED) and (s["megabytes"] > 0) == (s["file_count"] > 0), s["id"]


@pytest.mark.data
def test_facts_from_single_pages_name_every_page(client):
    """What somebody read and wrote down has no file to download, but it has sources all the same."""
    found = {c["id"]: c for c in client.get("/api/data/sources").json()["collected"]}
    assert set(found) == {name for name, *_ in citations.FILES}
    for c in found.values():
        urls = [p["url"] for p in c["pages"]]
        assert urls and len(urls) == len(set(urls)) and all(u.startswith(("https://", "http://")) for u in urls), c["id"]
        assert c["read_on"] and c["used_for"] and c["holds"] and c["terms"] and c["public"], c["id"]
    assert len({c["holds"] for c in found.values()}) == len(found), "each file says what it holds itself, not what the group with the same terms holds"
    routes = json.loads((data_router.get_settings().reference_dir / "logistics.json").read_text(encoding="utf-8"))["routes"]
    assert found["logistics"]["holds"].startswith(f"{len(routes)} routes ") and f"{sum(r['cost']['basis'] == 'tariff' for r in routes)} of the route costs are filed tariffs" in found["logistics"]["holds"]


def test_the_copy_without_prices_names_the_same_pages(tmp_path):
    page = {"publisher": "EIA", "title": "Outages", "url": "https://www.eia.gov/a", "accessed": "2026-12-28"}
    (tmp_path / "reference").mkdir()
    (tmp_path / "reference/events.public.json").write_text(json.dumps({"events": [{"start": "2021-02-13"}, {"start": "2005-08-29"}], "sources": {
        "a": page, "b": {**page, "title": "Outages, another table"}, "c": {**page, "title": "Rules", "url": "https://www.eia.gov/rules.xml", "human_url": "https://www.eia.gov/rules", "accessed": "2026-12-29"}}}), encoding="utf-8")
    [only] = citations.collections(Settings(data_dir=tmp_path, host="", port=0, eia_api_key="", offline=True))
    assert (only["id"], only["read_on"], only["publishers"]) == ("events", "2026-12-29", 1) and only["holds"].startswith("2 storms") and only["holds"].endswith("from 2005 to 2021")
    assert [p["url"] for p in only["pages"]] == ["https://www.eia.gov/a", "https://www.eia.gov/rules"]


def _installation(tmp_path, *, raw: dict, used: dict, stages: dict):
    """A small register, map list and download folder. Returns what the source list makes of them."""
    settings = Settings(data_dir=tmp_path, host="", port=0, eia_api_key="", offline=True)
    shared = {"status": "in_use", "checked_on": "2026-12-29"}
    entries = [
        {**shared, "id": "numbers", "url": "https://a.example/", "raw_source": "bulk", "used_for": ["Balances"]},
        {**shared, "id": "roads", "url": "https://b.example/roads/0", "raw_source": "geo", "used_for": ["Roads"]},
        {**shared, "id": "ports", "url": "https://b.example/ports/0", "raw_source": "geo", "used_for": ["Ports"]},
        {**shared, "id": "plants", "url": "https://c.example/", "raw_source": "geo/plants.xlsx", "used_for": ["Plants"]},
        {**shared, "id": "paper", "url": "https://d.example/", "raw_source": None, "used_for": ["Factors"]},
        {**shared, "id": "later", "url": "https://e.example/", "raw_source": None, "used_for": ["Rules"], "status": "planned"},
    ]
    for path, body in {
        "reference/dataset_registry.json": {"datasets": entries}, "raw/bulk/_manifest.json": raw,
        "raw/geo/_manifest.json": {n: {"url": u, "checked_at": f"2026-12-2{i}T10:00:00+00:00"} for i, (n, u) in enumerate({
            "roads_p0": "https://b.example/roads/0/query?x=1", "ports_p0": "https://b.example/ports/0/query?x=1", "plants.xlsx": "https://c.example/plants.xlsx"}.items())},
        "geo/manifest.json": {"layers": [{"title": "Roads", "retrieved": "2026-12-20", "sources": [{"url": "https://b.example/roads/0", "vintage": "2025"}]},
                                         {"title": "Ports", "retrieved": "2026-12-20", "sources": [{"url": "https://b.example/ports/0", "vintage": "2014"}]}]},
    }.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(json.dumps(body), encoding="utf-8")
    found = sources.catalogue(settings, tmp_path / "curated", {"sources": used, "stages": stages})
    return {s["entry"]["id"]: s for s in found["sources"]}, found


def test_sources_find_their_date_wherever_it_is(tmp_path):
    used = {"bulk/all.zip": {"sha256": "1", "checked_at": "2026-12-01T00:00:00+00:00", "stage": "eia"}}
    of, found = _installation(tmp_path, raw={"all.zip": {"sha256": "1", "checked_at": "2026-12-24T00:00:00+00:00"}}, used=used, stages={"eia": {"ok": True}})
    assert {k: (s["role"], s["status"], s["last_retrieved"], s["retrieved_from"]) for k, s in of.items()} == {
        "numbers": ("dataset", "current", "2026-12-24T00:00:00+00:00", "download"),                 # checked again after the dataset was built
        "roads": ("map", "part of the map", "2026-12-20T10:00:00+00:00", "download"), "ports": ("map", "part of the map", "2026-12-21T10:00:00+00:00", "download"),
        "plants": ("reference", "reference file", "2026-12-22T10:00:00+00:00", "download"), "paper": ("reference", "reference file", "2026-12-29", "read"),
        "later": ("planned", "not used yet", None, None),
    }
    assert [f["name"] for f in of["roads"]["files"]] == ["geo/roads_p0"] and [x["edition"] for x in of["ports"]["layers"]] == ["2014"]      # two sources share a folder
    assert found["unregistered"] == []


def test_one_file_can_hold_the_data_of_two_owners(tmp_path):
    """EIA's petroleum file carries prices of Refinitiv and CME Group. Both entries know the file, and a check that failed is told once."""
    register = [{"id": "eia", "name": "EIA petroleum file", "url": "https://a.example/all.zip", "raw_source": "bulk/all.zip"},
                {"id": "prices", "name": "Prices inside it", "url": "https://a.example/prices", "raw_source": "bulk/all.zip"},
                {"id": "docks", "name": "Docks", "url": "https://b.example/docks", "raw_source": "geo/docks_*"}]
    files = {n: {"name": n, "url": "https://b.example/x"} for n in ("bulk/all.zip", "geo/docks_p00.json", "geo/old_list.json")}
    assert {k: [f["name"] for f in fs] for k, fs in sources._owners(register, files).items()} == {"eia": ["bulk/all.zip"], "prices": ["bulk/all.zip"], "docks": ["geo/docks_p00.json"]}
    settings = Settings(data_dir=tmp_path, host="", port=0, eia_api_key="", offline=True)
    settings.reference_dir.mkdir()
    (settings.reference_dir / "dataset_registry.json").write_text(json.dumps({"datasets": register}), encoding="utf-8")
    old = {"sources": {"bulk/all.zip": {"sha256": "1", "stale": True, "retrieved_at": "2026-12-24T16:00:00+00:00", "checked_at": "2026-12-24T16:00:00+00:00"}}}
    assert sources.unchecked(settings, old) == ["EIA petroleum file: the last refresh could not check this source. BARREL uses the copy from 24 Dec 2026."]
    assert [(x["source"], x["since"]) for x in sources.out_of_date(settings, old)] == [("eia", "2026-12-24")]


def test_a_credit_is_ready_to_print():
    assert sources._credit("Source: EIA (month and year of publication)", "2026-12-28T20:00:00+00:00", None) == "Source: EIA (December 2026)"
    assert sources._credit("Vose et al. doi:10.7289/V5M32STR [access date].", None, "2026-12-29T18:00:00+00:00") == "Vose et al. doi:10.7289/V5M32STR (accessed 29 Dec 2026)."
    assert sources._credit(None, None, None) is None


def test_sources_say_when_an_older_copy_is_in_use(tmp_path):
    used = {"bulk/all.zip": {"sha256": "1", "checked_at": "2026-12-01T00:00:00+00:00", "stage": "eia"}, "elsewhere/x.csv": {"sha256": "9", "stage": "eia"}}
    stale = {"sha256": "1", "checked_at": "2026-12-01T00:00:00+00:00", "stale": True, "error": "ConnectError: no answer"}
    of, found = _installation(tmp_path, raw={"all.zip": stale}, used=used, stages={"eia": {"ok": True}})
    assert (of["numbers"]["status"], of["numbers"]["problem"], of["numbers"]["last_retrieved"]) == ("older copy", "ConnectError: no answer", "2026-12-01T00:00:00+00:00")
    assert [f["name"] for f in found["unregistered"]] == ["elsewhere/x.csv"]
    of, _ = _installation(tmp_path, raw={"all.zip": {"sha256": "2", "checked_at": "2026-12-28T00:00:00+00:00"}}, used=used, stages={"eia": {"ok": False, "error": "BuildRejected"}})
    assert of["numbers"]["problem"] == "BuildRejected" and of["numbers"]["files"][0]["newer_copy"] and of["numbers"]["last_retrieved"] == "2026-12-01T00:00:00+00:00"


def test_a_map_without_its_downloads_still_has_a_date(tmp_path):
    """The packed copy leaves the downloaded files out."""
    _installation(tmp_path, raw={}, used={}, stages={})
    for f in (tmp_path / "raw").rglob("_manifest.json"):
        f.unlink()
    found = sources.catalogue(Settings(data_dir=tmp_path, host="", port=0, eia_api_key="", offline=True), tmp_path / "curated", {})
    roads = next(s for s in found["sources"] if s["entry"]["id"] == "roads")
    assert (roads["role"], roads["last_retrieved"], roads["retrieved_from"]) == ("map", "2026-12-20", "map")


@pytest.mark.data
def test_checks_report_a_later_build_that_was_rejected(client, repo, monkeypatch, tmp_path):
    assert client.get("/api/data/checks").json()["rejected"] is None or (repo.store.root / "last_failed_build.json").exists()
    bad = {"version": "v20991231T000000Z", "checks": [{"name": "row count did not collapse", "ok": False, "critical": True, "detail": "9 rows"}, {"name": "x", "ok": False, "critical": False}]}
    (tmp_path / "last_failed_build.json").write_text(json.dumps(bad), encoding="utf-8")
    store = type("Store", (), {"root": tmp_path})()
    rejected = data_router._rejected(type("Repo", (), {"store": store, "version": repo.version})())
    assert rejected.built_at.startswith("2099-12-31") and [c.name for c in rejected.failed] == ["row count did not collapse"]


def test_an_internal_error_is_not_reported_as_not_found():
    app = create_app()

    @app.get("/api/broken")
    def broken():
        return {}["missing"]

    app.router.routes.insert(0, app.router.routes.pop())
    r = TestClient(app, raise_server_exceptions=False).get("/api/broken")
    assert r.status_code == 500 and "KeyError" in r.json()["error"]
