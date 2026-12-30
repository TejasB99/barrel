import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


def test_every_router_loads(client):
    assert client.app.state.failed_routers == {}


def test_meta_describes_the_dataset(client):
    m = client.get("/api/meta").json()
    failed = [c for c in client.get("/api/data/checks").json()["checks"] if not c["ok"]]
    assert m["checks_total"] - m["checks_passed"] == len(failed)
    assert not [c["name"] for c in failed if c["critical"]]
    assert {p["id"] for p in m["products"] if p["core"]} == {"GASOLINE", "DISTILLATE", "JET", "CRUDE"}
    whole = {p["id"]: p["no_split"] for p in m["products"] if p["no_split"]}
    assert whole["TOTAL"].startswith("Refineries turn crude into products") and "CBOB" in whole and not {"GASOLINE", "DISTILLATE", "CRUDE"} & set(whole)
    assert [r["freq"] for r in m["releases"]] == ["W", "M"]


def test_balance_returns_missing_as_null(client):
    d = client.get("/api/balance", params={"product": "DISTILLATE", "region": "P4", "periods": 24}).json()
    rows = {r["id"]: r for r in d["rows"]}
    for r in d["rows"]:
        assert len(r["values"]) == len(r["status"]) == len(d["periods"]) == 24
        assert all((v is None) == (s == "not_reported") for v, s in zip(r["values"], r["status"])), r["id"]
    assert rows["stocks_end"]["data_class"] == "REPORTED" and rows["total_supply"]["data_class"] == "DERIVED"


def test_a_past_date_hides_later_data(client):
    d = client.get("/api/balance", params={"product": "DISTILLATE", "region": "P1", "freq": "W", "as_of": "2017-08-30"}).json()
    assert d["at"] == "2017-08-25"


@pytest.mark.parametrize("column", [None, "previous", "change", "year_ago", "yoy", "avg", "vs_avg"])
def test_lineage_agrees_with_the_number_on_screen(client, column):
    d = client.get("/api/balance", params={"product": "GASOLINE", "region": "P1"}).json()
    for row in d["rows"]:
        shown = row["summary"][column or "current"]
        e = client.get("/api/lineage", params={"ref": f"{row['ref']}@{d['at']}" + (f"~{column}" if column else "")}).json()
        assert e["value"] == pytest.approx(shown) if shown is not None else e["value"] is None, row["id"]


@pytest.mark.parametrize("product", ["DISTILLATE", "CBOB"])
def test_every_line_of_a_weekly_regional_balance_has_a_lineage(client, product):
    """It has no demand, so its computed lines are built from fewer parts than the monthly ones."""
    d = client.get("/api/balance", params={"product": product, "region": "P1", "freq": "W"}).json()
    for row in d["rows"]:
        e = client.get("/api/lineage", params={"ref": f"{row['ref']}@{d['at']}"})
        assert e.status_code == 200 and e.json()["value"] == pytest.approx(row["summary"]["current"]), row["id"]


@pytest.mark.parametrize("freq", ["M", "W"])
@pytest.mark.parametrize("product", ["RBOB", "CBOB"])
def test_the_two_main_grades_of_blendstock_have_a_balance(client, product, freq):
    """EIA publishes imports, inputs and stocks of both, and by month what moves between regions. One line is implied."""
    d = client.get("/api/balance", params={"product": product, "region": "P1", "freq": freq}).json()
    rows = {r["id"]: r for r in d["rows"]}
    reported = {i for i, r in rows.items() if r["data_class"] == "REPORTED"}
    assert reported >= {"imports", "refinery_inputs", "stocks_end"} | ({"receipts", "shipments", "net_receipts"} if freq == "M" else set())
    assert "implied" in rows[d["closing"]]["label"].lower() and any("no exports, product supplied or supply adjustment" in n for n in d["notes"])


def test_days_of_cover_name_every_figure_behind_them(client):
    """The region table, the workbook and the lineage give one figure. Its parts give the same one by hand."""
    region = next(r for r in client.get("/api/regions", params={"product": "DISTILLATE"}).json()["regions"] if r["id"] == "P3")
    for row, formula in (("days_supply", lambda x: x["stocks_end"] / x["product_supplied"]), ("days_cover", lambda x: x["stocks_end"] / (x["total_disposition"] + x["shipments"]))):
        shown = region[row]
        e = client.get("/api/lineage", params={"ref": shown["ref"]}).json()
        assert e["value"] == pytest.approx(shown["value"]) == pytest.approx(1000 * formula({i["id"]: i["value"] for i in e["inputs"]}))
        assert shown["note"].startswith("How long stocks would last") and shown["note"].count(".") == 1
    assert region["days_cover"]["value"] < region["days_supply"]["value"] / 2, "the Gulf Coast ships and exports most of its output"


def test_a_figure_that_was_not_public_yet_says_when_it_came(client):
    """EIA published January 2020 on 31 March. A view of 1 March must not say that EIA reported nothing."""
    ask = lambda ref, day: client.get("/api/lineage", params={"ref": f"{ref}@2020-01-31", "as_of": day})
    series, later = "series:M.stocks_end.DISTILLATE.P1", "Not published yet on 1 March 2020. The release date was 31 March 2020"
    before, after = ask(series, "2020-03-01").json(), ask(series, "2020-03-31").json()
    assert before["value"] is None and before["terms"][0]["missing_reason"] == later and before["class_meaning"] == "Not published yet."
    assert after["value"] > 0 and after["terms"][0]["missing_reason"] is None
    balance = ask("balance:M.DISTILLATE.P1.stocks_end", "2020-03-01")
    assert balance.status_code == 404 and balance.json()["error"] == f"{later}."


def test_freshness_is_judged_at_the_date_of_the_view(client):
    state = lambda period: client.get("/api/lineage", params={"ref": f"series:M.stocks_end.DISTILLATE.P1@{period}", "as_of": "2020-03-01"}).json()["freshness"]
    assert [state(p) for p in ("2019-11-30", "2019-12-31", "2020-01-31")] == ["historical", "current", "unpublished"]


def test_the_last_figure_of_a_series_that_ended_does_not_promise_a_newer_one(client, repo):
    """EIA stopped its oil futures in April 2024. "A newer one is due" would be wrong for ever."""
    key = "D.price_future_2.WTI.NYMEX"
    last = repo.get(key).index[-1]
    state = lambda **view: client.get("/api/lineage", params={"ref": f"series:{key}@{last:%Y-%m-%d}", **view}).json()["freshness"]
    assert state() == "ended" and state(as_of=f"{last + pd.Timedelta(days=30):%Y-%m-%d}") == "ageing"
    assert client.get("/api/lineage", params={"ref": f"series:{key}@{last:%Y-%m-%d}"}).json()["terms"][0]["component"] == "Futures price, contract 2"


def test_problems_are_explained_in_plain_language(client):
    r = client.get("/api/balance", params={"product": "DISTILLATE", "region": "P1B"})
    assert r.status_code == 422 and "EIA publishes only stocks, prices and" in r.json()["error"]
    assert client.get("/api/balance", params={"product": "UNICORN"}).status_code == 404


def test_csv_has_units_and_leaves_missing_cells_blank(client):
    text = client.get("/api/balance/export.csv", params={"product": "DISTILLATE", "region": "P1", "periods": 6}).text
    lines = text.splitlines()
    assert "public domain" in lines[1] and lines[4].startswith("Line,Unit,Classification")
    assert any(",kb/d,REPORTED,PET." in x for x in lines)
    names = [x.split(",")[0] for x in lines[5:]]
    assert names[names.index("Net domestic receipts") - 2:][:3] == ["Receipts from other PADDs", "Shipments to other PADDs", "Net domestic receipts"]


def test_a_series_key_may_contain_a_comma(client):
    cushing, stocks = "D.price_spot.WTI.Cushing, OK", "W.stocks_end.DISTILLATE.US"
    for keys in ([cushing], [cushing, stocks], [stocks, cushing]):
        lines = client.get("/api/series", params={"keys": ",".join(keys), "start": "2026-11-01"}).json()["lines"]
        assert [line["key"] for line in lines] == keys


def test_other_host_names_are_refused(client):
    assert client.get("/api/meta", headers={"host": "example.com"}).status_code == 400


def test_regions_carry_utilization_and_shares(client):
    d = {r["id"]: r for r in client.get("/api/regions", params={"product": "DISTILLATE"}).json()["regions"]}
    assert 20 < d["P3"]["utilization"]["value"] <= 105
    assert d["P1"]["receipts_share"] > 30 and d["P1B"]["net_receipts"] is None


def test_regions_name_the_week_and_the_month_of_their_figures(client):
    """A month end is not the end of a week, and the end of a week is not the end of a month."""
    for at, week, month in (("2017-08-31", "2017-08-25", "2017-08-31"), ("2017-08-25", "2017-08-25", "2017-07-31")):
        d = client.get("/api/regions", params={"product": "GASOLINE", "at": at}).json()
        us = next(r for r in d["regions"] if r["id"] == "US")
        assert (d["weekly_period"], d["monthly_period"]) == (us["stocks"]["period"], us["days_supply"]["period"]) == (week, month)


def test_parts_of_the_east_coast_show_what_arrives_from_the_gulf_and_call_it_no_total(client, repo):
    """EIA publishes receipts by tanker and barge for them. The region panel and the flows screen show the same figure."""
    at = "2026-09-30"
    d = {r["id"]: r for r in client.get("/api/regions", params={"product": "DISTILLATE", "at": at}).json()["regions"]}
    lower = d["P1C"]["gulf_receipts"]
    assert lower["value"] == pytest.approx(repo.get("M.move_marine.DISTILLATE.P1C.P3")[at]) and lower["value"] == pytest.approx(97.9, abs=0.05) and lower["data_class"] == "REPORTED"
    assert client.get("/api/lineage", params={"ref": lower["ref"]}).json()["value"] == pytest.approx(lower["value"]) and "not its whole supply" in lower["note"]
    north = d["P1A"]["gulf_receipts"]
    assert north["value"] is None and north["data_class"] == "UNAVAILABLE" and north["note"].startswith("EIA lists nothing that came by tanker and barge from the Gulf Coast in September 2026.")
    assert all(d[r]["gulf_receipts"] is None for r in ("US", "P1", "P2", "P3", "P4", "P5"))
    line = next(x for x in client.get("/api/flows/corridor", params={"product": "DISTILLATE", "origin": "P3", "destination": "P1", "at": at}).json()["detail"] if x["id"] == "P3>P1C:marine")
    assert line["values"][line["dates"].index(at)] == pytest.approx(lower["value"])


def test_past_views_hide_rows_that_were_not_public_yet(repo):
    """Weather and interest rates of later days must not leak into a past view."""
    for name, column in (("degree_days", "known_at"), ("rates", "date")):
        past, today = repo.view("2024-03-01").table(name), repo.table(name)
        limit = pd.Timestamp("2024-03-02", tz="US/Eastern") if column == "known_at" else pd.Timestamp("2024-03-02")
        assert 0 < len(past) < len(today) and past[column].max() < limit


@pytest.mark.data
def test_every_whole_table_follows_the_date(repo):
    """A table without a rule in ``Repo._public`` would show later figures in a past view."""
    describe = {"series", "trade_series", "steo_series", "refinery_units"}         # they hold no figure with a date of its own
    view = repo.view("2018-01-01")
    for name in set(repo.store.report(repo.version)["tables"]) - describe - {"obs", "trade_obs"}:
        past, today = view.table(name), repo.table(name)
        if "released" in today:
            assert len(past) == len(today), "the only edition stays, and the answer says so"
            continue
        assert 0 < len(past) < len(today), name
        for column in {"period", "date"} & set(past):
            assert past[column].max() < pd.Timestamp("2018-01-01"), name
    assert view.table("balance_residuals").period.max() == pd.Timestamp("2017-10-31"), "EIA's report for November came out later"


def test_a_past_view_takes_the_newest_edition_that_was_out(make_repo):
    weeks = pd.date_range("2024-01-05", periods=8, freq="7D")
    repo = make_repo({("W", "stocks_end", "DISTILLATE", "US"): pd.Series(1.0, weeks)})
    repo.store.tables["refineries"] = pd.DataFrame({"refinery_id": ["a", "a", "b"], "released": pd.to_datetime(["2024-06-28", "2025-06-27", "2025-06-27"])})
    for as_of, year, plants in (("2024-07-01", 2024, 1), ("2025-06-26", 2024, 1), ("2025-06-27", 2025, 2), ("2023-01-01", 2024, 1)):
        shown = repo.view(as_of).table("refineries")
        assert set(shown.released.dt.year) == {year} and len(shown) == plants, as_of


def test_release_times_are_remembered_and_complete(repo):
    """Asking for more dates later adds them; it never changes an earlier answer."""
    view = repo.view(pd.Timestamp("2026-06-10T15:00:00Z"))
    weeks = pd.date_range("2026-04-03", "2026-07-31", freq="W-FRI")
    some, every = view._released("W", weeks[4:8]), view._released("W", weeks)
    assert list(every[4:8]) == list(some)
    assert weeks[every][-1] == pd.Timestamp("2026-06-05") and not every[-1]


@pytest.mark.data
@pytest.mark.parametrize(("freq", "word"), [("W", "weekly"), ("M", "monthly"), ("D", "daily")])
def test_a_date_before_the_first_figures_is_refused_in_words(repo, freq, word):
    """The message goes to the reader, so it must not hold a code."""
    with pytest.raises(LookupError, match=f"^EIA had published no {word} figures by 2 January 1910.$"):
        repo.view("1910-01-02").latest_period(freq)
