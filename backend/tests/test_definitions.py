"""An average that reaches back across a change in EIA's definitions says so, and no other average does."""

import json
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import balances as B
from barrel.analytics import definitions as D
from barrel.analytics.lineage import explain
from barrel.api.main import create_app
from barrel.config import get_settings

START = pd.Timestamp("1981-01-31")
TRANSFERS = "Since January 2022, EIA shows transfers to crude oil supply on a line of their own"
TOO_LOW = "The average includes weeks that EIA calls wrong. From November 2021 to February 2022"


@pytest.fixture(scope="module")
def file() -> dict:
    return json.loads((get_settings().reference_dir / "definition_changes.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


def test_every_change_has_a_date_a_page_of_eia_and_its_words(file):
    entries = [*file["changes"], *file["wrong_weeks"]]
    ids = [c["id"] for c in entries]
    assert len(ids) == len(set(ids)) >= 2 and {"crude_transfers", "weekly_exports"} <= set(ids)
    assert all(date.fromisoformat(c["date"]) < date.fromisoformat(c["until"]) for c in file["wrong_weeks"])
    for c in entries:
        source = file["sources"][c["source"]]
        assert date.fromisoformat(c["date"]) and c["series"] and c["what"].endswith(".") and len(c["label"]) <= 28, c["id"]
        assert source["url"].startswith("https://www.eia.gov/") and "archive" not in source["url"] and len(c["quote"].split()) >= 8, "EIA closes its archive to automated tools"
        assert source["url"] != "https://www.eia.gov/about/new/", "that page shows only the news of the last weeks, so nobody finds an old notice there"


@pytest.mark.data
def test_every_change_names_series_that_exist(file, repo):
    keys = repo.store.read("series", repo.version, columns=["key"]).key
    for c in [*file["changes"], *file["wrong_weeks"]]:
        for pattern in c["series"]:
            assert any(D.fnmatchcase(k, pattern) for k in keys), f"{c['id']}: no series is called {pattern}"


@pytest.mark.parametrize(("month", "mixed"), [("2021-12-31", False), ("2022-01-31", True), ("2026-12-31", True), ("2027-01-31", False)])
def test_the_note_stands_from_the_change_until_the_last_old_year_leaves_the_average(month, mixed):
    note = D.average_note(["M.adjustments.CRUDE.US"], month, START)
    assert bool(note) is mixed and (not mixed or (TRANSFERS in note and note.startswith("The average mixes two definitions.")))


@pytest.mark.parametrize(("week", "wrong"), [("2021-12-17", False), ("2022-07-01", False), ("2022-11-04", True), ("2026-12-18", True), ("2027-02-26", True), ("2027-03-12", False), ("2027-11-05", False)])
def test_weeks_that_eia_calls_wrong_count_only_at_their_time_of_the_year(week, wrong):
    """An average takes the same week of each year. In July it holds none of the wrong weeks, and after five years it never does."""
    note = D.average_note(["W.product_supplied.DISTILLATE.US"], week, START) or ""
    assert (TOO_LOW in note) is wrong
    assert D.average_note(["W.imports.DISTILLATE.US", "M.exports.DISTILLATE.US", "W.exports.JET.US"], week, START) is None, "EIA names neither imports nor jet, and its monthly figures are right"


@pytest.mark.data
def test_the_wrong_weeks_are_wrong_in_the_data(repo):
    """EIA has not corrected them: its weekly exports still lie more than a million barrels a day below its own monthly figures. The months around them do not."""
    weekly, monthly = (repo.get(f"{f}.exports.TOTAL.US") for f in "WM")
    days = weekly.reindex(pd.date_range(weekly.index[0], weekly.index[-1])).bfill()
    gap = (days.resample("ME").mean() - monthly).loc["2021-06":"2022-06"]
    (weeks,) = D.wrong_weeks(["W.exports.TOTAL.US"])
    inside = (gap.index >= weeks.date) & (gap.index <= weeks.until + pd.offsets.MonthEnd(0))
    assert inside.sum() == 4 and (gap[inside] < -1000).all() and (gap[~inside] > -600).all(), gap.round()


def test_a_series_that_began_after_the_change_and_other_lines_have_no_note():
    assert D.average_note(["M.adjustments.CRUDE.US"], "2026-09-30", pd.Timestamp("2022-01-31")) is None
    assert D.average_note(["M.imports.CRUDE.US", "W.adjustments.CRUDE.US"], "2026-09-30", START) is None
    assert D.average_note(["M.adjustments.CRUDE.US"], "2026-09-30", START, years=3) is None, "three years no longer reach the old figures"


@pytest.mark.data
def test_the_crude_adjustment_line_shows_it(client):
    answer = client.get("/api/balance", params={"product": "CRUDE", "region": "US", "at": "2026-09-30", "periods": 120}).json()
    rows = {r["id"]: r for r in answer["rows"]}
    assert TRANSFERS in rows["adjustments"]["summary"]["avg_note"]
    (change,) = rows["adjustments"]["definition_changes"]
    assert change["date"] == "2022-01-01" and change["url"].startswith("https://www.eia.gov/petroleum/supply/monthly/")
    assert rows["imports"]["summary"]["avg_note"] is None and rows["imports"]["definition_changes"] == []
    before = client.get("/api/balance", params={"product": "CRUDE", "region": "US", "at": "2021-06-30", "periods": 24}).json()
    old = next(r for r in before["rows"] if r["id"] == "adjustments")
    assert old["summary"]["avg_note"] is None and old["definition_changes"] == [], "in 2021 nothing had changed yet"


@pytest.mark.data
def test_the_weekly_balance_marks_the_wrong_weeks(client):
    answer = client.get("/api/balance", params={"product": "DISTILLATE", "region": "US", "freq": "W", "at": "2026-12-18", "periods": 520}).json()
    rows = {r["id"]: r for r in answer["rows"]}
    assert all(rows[i]["summary"]["avg_note"].startswith(TOO_LOW) for i in ("exports", "product_supplied", "days_supply")) and rows["imports"]["summary"]["avg_note"] is None
    assert [(c["date"], c["label"]) for c in rows["exports"]["definition_changes"]] == [("2021-11-05", "Exports too low")]


@pytest.mark.data
def test_the_trace_of_an_average_says_it_too(repo):
    ref = "balance:M.CRUDE.US.adjustments@2026-09-30"
    assert TRANSFERS in explain(repo, f"{ref}~avg")["note"] and TRANSFERS in explain(repo, f"{ref}~vs_avg")["note"]
    assert TRANSFERS not in explain(repo, ref)["note"], "one month follows one definition"


@pytest.mark.data
def test_the_seasonal_answer_carries_the_note(client):
    ask = lambda key, **more: client.get("/api/seasonal", params={"key": key, **more}).json()["stats"]["note"]
    assert TRANSFERS in ask("M.adjustments.CRUDE.P3", at="2026-09-30")
    assert "include blending components" in ask("W.exports.GASOLINE.US", at="2026-12-18")
    assert "customs records" in ask("W.exports.DISTILLATE.US", at="2018-06-01") and ask("W.exports.DISTILLATE.US", at="2026-06-26") is None
    assert ask("W.exports.DISTILLATE.US", at="2026-12-18").startswith(TOO_LOW)
    assert ask("W.stocks_end.DISTILLATE.P1") is None


@pytest.mark.data
def test_the_region_table_carries_the_note_beside_its_own(client):
    regions = lambda at: {r["id"]: r for r in client.get("/api/regions", params={"product": "DISTILLATE", "at": at}).json()["regions"]}
    then, now = regions("2023-09-01")["P1"], regions("2026-12-18")["P1"]
    assert "unreported biodiesel" in then["product_supplied"]["note"] and now["product_supplied"]["note"] is None
    assert then["days_supply"]["note"].startswith(now["days_supply"]["note"]) and "unreported biodiesel" in then["days_supply"]["note"]


@pytest.mark.data
def test_days_of_supply_follow_the_definition_of_demand(repo, client):
    """In 2023 the average still held years in which EIA counted unreported biodiesel as demand for distillate."""
    b = B.get_balance(repo, "DISTILLATE", "US", "M")
    stats = B.summarise(b, pd.Timestamp("2023-06-30"))
    assert "no longer adds unreported biodiesel" in stats["product_supplied"]["avg_note"] and stats["days_supply"]["avg_note"] == stats["product_supplied"]["avg_note"]
    assert stats["stocks_end"]["avg_note"] is None
    assert "unreported biodiesel" in client.get("/api/seasonal", params={"key": "M.days_supply.DISTILLATE.US", "at": "2023-06-30"}).json()["stats"]["note"]
