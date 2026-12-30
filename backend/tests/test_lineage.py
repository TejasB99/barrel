"""A trace must hold everything a reader needs to repeat the figure by hand."""

import pandas as pd
import pytest

from barrel.analytics import balances as B
from barrel.analytics.lineage import balance_ref, explain
from barrel.core.taxonomy import PADDS

pytestmark = pytest.mark.data


def by_hand(trace: dict) -> float:
    """Days from the trace alone: stocks in thousand barrels, divided by what leaves in a day."""
    inputs = {i["id"]: i["value"] for i in trace["inputs"]}
    stocks = inputs.pop("stocks_end") if "stocks_end" in inputs else trace["terms"][0]["value"]          # crude counts commercial stocks only
    weeks = [inputs.pop(i) for i in list(inputs) if "@" in i]
    if weeks:
        assert len(weeks) == 4 and inputs["average"] == pytest.approx(sum(weeks) / 4)
    returned = inputs.pop("refinery_inputs") if "total_disposition" in inputs and "refinery_inputs" in inputs else 0.0         # oil that comes back as products
    return 1000 * stocks / (sum(inputs.values()) - returned)


@pytest.mark.parametrize("freq", ["M", "W"])
@pytest.mark.parametrize("product", list(B.MONTHLY))
def test_days_can_be_repeated_from_the_trace_alone(repo, product, freq):
    for region in (r for r in ("US", *PADDS) if B.supported(product, r, freq) and len(B.stock_series(repo, product, r, freq))):
        b = B.get_balance(repo, product, region, freq)
        for row in {"days_supply", "days_cover"} & set(b.values):
            shown = b.values[row].dropna()
            for at in {shown.index[-1], shown.index[len(shown) // 2], shown.index[0]}:
                trace = explain(repo, balance_ref(b, row, at))
                assert by_hand(trace) == pytest.approx(shown[at]) == pytest.approx(trace["value"]), (region, row, at)
                for i in trace["inputs"]:
                    assert i["ref"] is None or explain(repo, i["ref"])["value"] == pytest.approx(i["value"]), (region, row, at, i["label"])


@pytest.mark.parametrize(("ref", "file"), [("series:W.stocks_end.DISTILLATE.P1@2026-12-18", "eia_bulk/PET.zip"), ("balance:M.CRUDE.US.adjustments@2026-09-30", "eia_bulk/PET.zip"),
                                           ("series:STEO.WTIPUUS.M@2026-09-30", "eia_bulk/STEO.zip")])
def test_a_trace_says_that_its_file_could_not_be_checked(repo, monkeypatch, ref, file):
    """A refresh that cannot reach EIA builds no new dataset, so the build report cannot know of it. The record of the downloads does."""
    for missed in ({}, {file: {}}):
        monkeypatch.setattr("barrel.analytics.sources.missed", lambda *_: missed)
        assert explain(repo, ref)["stale"] is bool(missed)


def test_a_trace_names_the_company_that_supplies_a_price(repo):
    """The panel opens from every screen that shows a price, so this one line reaches them all."""
    publisher = lambda ref: explain(repo, ref)["terms"][0]["publisher"]
    assert publisher("series:D.price_spot.WTI.Cushing, OK@2026-12-22") == "U.S. Energy Information Administration, from Refinitiv"
    assert publisher("series:D.price_future_1.WTI.NYMEX@2024-04-05") == "U.S. Energy Information Administration, from CME Group"
    assert publisher("series:W.stocks_end.DISTILLATE.US@2026-12-18") == "U.S. Energy Information Administration"


@pytest.mark.parametrize("ref, said", [
    ("series:M.move_all.DISTILLATE.P1.P3@2026-09-30", ("Movement between regions", "from Gulf Coast (PADD 3)")),
    ("series:M.move_pipeline.DISTILLATE.P1.P3@2026-09-30", ("Movement by pipeline", "from Gulf Coast (PADD 3)")),
    ("series:M.move_rail.ETHANOL.P1.P2@2026-09-30", ("Movement by rail", "from Midwest (PADD 2)")),
    ("series:M.imports_from.DISTILLATE.P1.Canada@2026-09-30", ("Imports", "from Canada")),
    ("series:M.exports_to.DISTILLATE.P3.Mexico@2026-09-30", ("Exports", "to Mexico")),
    ("series:M.receipts.DISTILLATE.P1@2026-09-30", ("Gross domestic receipts", None)),
])
def test_movements_and_trade_have_names_not_codes(repo, ref, said):
    term = explain(repo, ref)["terms"][0]
    assert (term["component"], term["partner"]) == said


@pytest.mark.parametrize("key, at", [("W.stocks_end.DISTILLATE.P1", "2026-12-18"), ("W.stocks_end.GASOLINE.P1A", "2017-09-08"), ("W.stocks_commercial.CRUDE.US", "2022-06-24"), ("M.imports.JET.P5", "2026-09-30")])
def test_a_comparison_of_a_series_shows_the_figures_behind_it(repo, key, at):
    """Lists of stocks link to a change or to the distance from the average. The panel must open that figure, and not the level."""
    s, seen = repo.get(key, end=at), lambda column: explain(repo, f"series:{key}@{at}~{column}")
    level, average, away = float(s.iloc[-1]), seen("avg"), seen("vs_avg")
    years = [h["value"] for h in average["comparison"]["history"]]
    assert len(years) == 5 and average["value"] == pytest.approx(sum(years) / 5) and away["value"] == pytest.approx(level - average["value"])
    assert seen("previous")["value"] == pytest.approx(s.iloc[-2]) and seen("change")["value"] == pytest.approx(level - s.iloc[-2])
    assert seen("year_ago")["value"] + seen("yoy")["value"] == pytest.approx(level)
    assert {away["class"], average["class"]} == {"DERIVED"} and away["comparison"]["current"] == pytest.approx(level)


def test_a_comparison_of_a_series_equals_that_of_the_balance(repo):
    for column in ("avg", "vs_avg", "change"):
        own, balance = (explain(repo, f"{ref}@2026-12-18~{column}")["value"] for ref in ("series:W.stocks_end.DISTILLATE.P1", "balance:W.DISTILLATE.P1.stocks_end"))
        assert own == pytest.approx(balance), column


def test_a_daily_price_has_no_such_comparison(repo):
    with pytest.raises(ValueError, match="weekly and monthly"):
        explain(repo, "series:D.price_spot.WTI.Cushing, OK@2026-12-22~avg")


def test_the_trace_of_weekly_days_lists_its_four_weeks(repo):
    trace = explain(repo, "balance:W.DISTILLATE.US.days_supply@2026-12-18")
    weeks = [i for i in trace["inputs"] if "week ending" in i["label"]]
    assert [i["label"].rsplit("ending ", 1)[1] for i in weeks] == ["27 November 2026", "4 December 2026", "11 December 2026", "18 December 2026"]
    assert all(i["ref"].startswith("balance:W.DISTILLATE.US.product_supplied@") for i in weeks) and len({i["id"] for i in trace["inputs"]}) == 6


def test_the_receipts_behind_regional_cover_name_their_months(repo):
    """A report of December knows the months up to September."""
    receipts = explain(repo, "balance:W.DISTILLATE.P1.days_cover@2026-12-18")["inputs"][-1]
    assert receipts["label"].endswith("average of October 2025 to September 2026")
    published = repo.series("M", "receipts", "DISTILLATE", "P1").loc["2025-10-31":"2026-09-30"]
    assert len(published) == 12 and receipts["value"] == pytest.approx(published.mean(), rel=0.01)


def test_before_weekly_exports_the_outflow_is_supply_less_stock_change(repo):
    """EIA's weekly exports begin in June 2010. Until then only demand stands on the disposition side, and that is not the whole outflow."""
    b, at = B.get_balance(repo, "DISTILLATE", "US", "W"), pd.Timestamp("2009-06-05")
    trace = explain(repo, balance_ref(b, "days_cover", at))
    weeks = [i for i in trace["inputs"] if "@" in i["id"]]
    assert all(i["label"].startswith("Supply less stock change, week ending") and i["ref"] is None for i in weeks)
    assert weeks[-1]["value"] == pytest.approx(b.values.loc[at, "total_supply"] - b.values.loc[at, "stock_change"])
    assert by_hand(trace) == pytest.approx(b.values.loc[at, "days_cover"])


def test_a_title_keeps_the_capitals_of_an_abbreviation(repo):
    assert explain(repo, "balance:M.CBOB.P1.imports@2026-09-30")["title"] == "Imports, conventional blendstock (CBOB), East Coast (PADD 1)"
