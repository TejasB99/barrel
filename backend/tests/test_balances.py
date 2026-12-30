import numpy as np
import pandas as pd
import pytest

from barrel.analytics import balances as B
from barrel.core.calendar import release_for
from barrel.core.taxonomy import DataClass

PADDS = ("P1", "P2", "P3", "P4", "P5")
MONTHS = pd.date_range("2025-10-31", periods=4, freq="ME", name="period")


@pytest.fixture
def distillate(make_repo):
    """A balance that closes exactly, with one month of exports not reported."""
    days = MONTHS.days_in_month.to_numpy()
    production, imports, receipts = np.array([300.0, 310, 290, 305]), np.array([100.0, 90, 120, 80]), np.array([700.0, 690, 710, 650])
    exports, demand = np.array([5.0, 8, np.nan, 4]), np.array([1080.0, 1090, 1130, 1050])
    change = production + imports + receipts - np.nan_to_num(exports) - demand
    stocks = 30 + np.cumsum(change * days / 1000)
    s = lambda v: pd.Series(v, index=MONTHS)
    return make_repo({("M", c, "DISTILLATE", "P1"): s(v) for c, v in {
        "refinery_production": production, "imports": imports, "net_receipts": receipts, "exports": exports, "product_supplied": demand,
        "stock_change": change, "stocks_end": stocks}.items()})


def test_closing_stocks_equal_opening_plus_change(distillate):
    b = B.compute(distillate, "DISTILLATE", "P1", "M")
    v = b.values.iloc[1:]
    assert np.allclose(v.stocks_begin + v.stock_change * v.index.days_in_month / 1000, v.stocks_end)
    assert v.residual.abs().max() < 1e-9


def test_missing_is_reported_as_missing_not_zero(distillate):
    b = B.compute(distillate, "DISTILLATE", "P1", "M")
    gap = MONTHS[2]
    assert np.isnan(b.values.loc[gap, "exports"])
    assert b.status.loc[gap, "exports"] == "not_reported"
    # No series at all for a component is also missing, never zero.
    assert b.values["biofuel_production"].isna().all()


def test_first_period_has_no_opening_stock(distillate):
    b = B.compute(distillate, "DISTILLATE", "P1", "M")
    assert np.isnan(b.values["stocks_begin"].iloc[0])


def test_opening_stock_does_not_bridge_a_gap(make_repo):
    index = pd.DatetimeIndex(["2026-01-31", "2026-02-28", "2026-05-31"])
    repo = make_repo({("M", "stocks_end", "JET", "P1"): pd.Series([10.0, 11, 12], index=index)})
    b = B.compute(repo, "JET", "P1", "M")
    assert b.values["stocks_begin"].iloc[1] == 10 and np.isnan(b.values["stocks_begin"].iloc[2])


def test_waterfall_ends_at_closing_stocks(distillate):
    b = B.compute(distillate, "DISTILLATE", "P1", "M")
    steps = B.waterfall(b, MONTHS[-1])
    moved = sum(s["value"] for s in steps if s["type"] != "total")
    assert steps[0]["value"] + moved == pytest.approx(steps[-1]["value"])


def test_attribution_explains_the_whole_difference(distillate):
    b = B.compute(distillate, "DISTILLATE", "P1", "M")
    a = B.attribution(b, MONTHS[1])
    assert sum(i["contribution_kbd"] for i in a["contributions"]) + a["unexplained_kbd"] == pytest.approx(a["difference_kbd"])
    assert abs(a["unexplained_kbd"]) < 1e-9


def test_attribution_marks_a_line_reported_in_only_one_period(distillate):
    a = B.attribution(B.compute(distillate, "DISTILLATE", "P1", "M"), MONTHS[2])
    assert {i["id"] for i in a["contributions"] if i["incomplete"]} == {"exports"}


def test_receipts_and_shipments_are_shown_but_never_counted(make_repo):
    """East Coast distillate in September 2026. Only the net figure belongs to the account."""
    s = lambda before, now: pd.Series([before, now], index=MONTHS[:2])
    b = B.compute(make_repo({("M", c, "DISTILLATE", "P1"): v for c, v in {
        "refinery_production": s(260.0, 269.3), "imports": s(100.0, 97.6), "receipts": s(700.0, 776.8), "shipments": s(80.0, 93.2), "net_receipts": s(620.0, 683.6),
        "exports": s(3.0, 2.9), "product_supplied": s(1000.0, 1025.9), "stock_change": s(-23.0, 21.7), "stocks_end": s(20.885, 21.537)}.items()}), "DISTILLATE", "P1", "M")
    now, order = b.values.iloc[1], [r.id for r in b.rows]
    assert list(now[["receipts", "shipments", "net_receipts"]]) == [776.8, 93.2, 683.6]
    assert order[order.index("receipts"):][:3] == ["receipts", "shipments", "net_receipts"]
    assert now["total_supply"] == pytest.approx(269.3 + 97.6 + 683.6) and now["residual"] == pytest.approx(0, abs=0.01)
    counted = {s["id"] for s in B.waterfall(b, MONTHS[1])} | {c["id"] for c in B.attribution(b, MONTHS[1])["contributions"]}
    assert "net_receipts" in counted and not counted & {"receipts", "shipments"}


def test_days_of_supply_and_days_of_cover_by_hand(make_repo):
    """Gulf Coast distillate in September 2026: 53 days of local use, but only 14 days of everything that leaves."""
    lines = {"refinery_production": 2900.0, "receipts": 20.0, "shipments": 814.7, "net_receipts": -794.7, "exports": 1398.4, "product_supplied": 822.1, "stocks_end": 43.617}
    b = B.compute(make_repo({("M", c, "DISTILLATE", "P3"): pd.Series(v, index=MONTHS[:2]) for c, v in lines.items()}), "DISTILLATE", "P3", "M")
    now = b.values.iloc[-1]
    assert now["days_supply"] == pytest.approx(43_617 / 822.1) and now["days_cover"] == pytest.approx(43_617 / (822.1 + 1398.4 + 814.7))
    assert [round(now[i], 1) for i in ("days_supply", "days_cover")] == [53.1, 14.4]


def test_the_implied_line_of_a_grade_is_what_the_published_lines_leave_open(make_repo):
    """East Coast CBOB. Stocks fall by 5 MMbbl in the 30 days of November, which is 166.7 kb/d."""
    s = lambda before, now: pd.Series([before, now], index=MONTHS[:2])
    monthly = {"imports": s(9.0, 9.0), "receipts": s(2010.0, 2010.0), "shipments": s(210.0, 210.0), "net_receipts": s(1800.0, 1800.0), "refinery_inputs": s(1750.0, 1750.0), "stocks_end": s(31.0, 26.0)}
    b = B.compute(make_repo({("M", c, "CBOB", "P1"): v for c, v in monthly.items()}), "CBOB", "P1", "M")
    now = b.values.iloc[1]
    assert now["implied_adjustment"] == pytest.approx(1750 - 5000 / 30 - 9 - 1800)
    assert now["total_supply"] - now["total_disposition"] == pytest.approx(now["stock_change"]) and "residual" not in now
    assert "implied" in b.row("implied_adjustment").label and b.row("implied_adjustment").data_class is DataClass.DERIVED
    assert any("no exports, product supplied or supply adjustment" in n for n in b.notes)


def test_gasoline_does_not_count_blending_components_twice(make_repo):
    s = lambda x: pd.Series([x, x], index=MONTHS[:2])
    repo = make_repo({
        ("M", "refinery_production", "GASOLINE_FIN", "P1"): s(3000.0), ("M", "refinery_inputs", "GASOLINE_BC", "P1"): s(2300.0),
        ("M", "refinery_inputs", "ETHANOL", "P1"): s(300.0), ("M", "stocks_end", "GASOLINE", "P1"): s(55.0)})
    v = B.compute(repo, "GASOLINE", "P1", "M").values.iloc[0]
    assert v["refinery_production"] == 400 and v["ethanol_blended"] == 300
    assert v["total_supply"] == 700


def test_weekly_gasoline_shows_the_published_adjustment_apart_from_the_implied_one(make_repo):
    """Like the week ending 18 December 2026: EIA gives 180 kb/d for finished gasoline and the pool closes at 87, so the components take 93 away."""
    weeks = pd.date_range("2026-12-04", periods=3, freq="7D")
    flat = lambda x: pd.Series(x, index=weeks)
    lines = {
        ("refinery_production", "GASOLINE_FIN"): flat(9200.0), ("refinery_inputs", "GASOLINE_BC"): flat(200.0), ("imports", "GASOLINE"): flat(400.0),
        ("adjustments", "GASOLINE_FIN"): flat([np.nan, np.nan, 180.0]), ("exports", "GASOLINE"): flat(700.0), ("product_supplied", "GASOLINE_FIN"): flat(8787.0),
        ("stocks_end", "GASOLINE"): flat(220.0)}
    b = B.compute(make_repo({("W", c, p, "US"): v for (c, p), v in lines.items()}), "GASOLINE", "US", "W")
    before, now = b.values.iloc[1], b.values.iloc[2]
    assert now["adjustments"] == 180 and b.row("adjustments").data_class is DataClass.REPORTED
    assert now["implied_adjustment"] == pytest.approx(87 - 180) and b.row("implied_adjustment").data_class is DataClass.DERIVED
    assert np.isnan(before["adjustments"]) and before["implied_adjustment"] == pytest.approx(87)            # EIA gave no figure, so the implied line holds both parts
    assert now["total_supply"] == before["total_supply"] == pytest.approx(now["total_disposition"]) == pytest.approx(9487)
    assert b.status["adjustments"].tolist() == ["not_reported", "not_reported", "reported"]


@pytest.mark.data
def test_the_published_weekly_adjustment_moves_no_total(repo):
    b = B.get_balance(repo, "GASOLINE", "US", "W")
    v = b.values.loc["2010-06-04":]
    assert v["adjustments"].equals(repo.series("W", "adjustments", "GASOLINE_FIN", "US").loc["2010-06-04":].rename("adjustments"))
    whole = v["product_supplied"] + v["exports"] + v["stock_change"] - v["refinery_production"] - v["ethanol_blended"] - v["imports"]
    assert (v["adjustments"] + v["implied_adjustment"]).to_numpy() == pytest.approx(whole.to_numpy())
    assert v["total_supply"].to_numpy() == pytest.approx((v["total_disposition"] + v["stock_change"]).to_numpy())
    assert "finished gasoline" in b.row("implied_adjustment").note and "monthly but not weekly" in b.row("implied_adjustment").note


@pytest.mark.data
def test_before_june_2010_the_implied_gasoline_line_is_net_of_exports_and_says_so(repo):
    """EIA then published neither exports nor its adjustment by week, so the line holds what both leave open."""
    b = B.get_balance(repo, "GASOLINE", "US", "W")
    v = b.values.loc["2005-01-07":"2010-05-28"]
    assert v[["exports", "adjustments"]].isna().all(axis=None) and v["implied_adjustment"].notna().all()
    assert v["total_supply"].to_numpy() == pytest.approx((v["product_supplied"] + v["stock_change"]).to_numpy())
    assert "Before June 2010 this line also holds that part, less exports" in b.row("implied_adjustment").note


def test_sub_padd_balances_are_refused_with_a_reason(distillate):
    """EIA has more than stocks for them: prices, and receipts by water from the Gulf Coast. That is still no balance."""
    with pytest.raises(ValueError, match="only stocks, prices and what arrives each month by tanker and barge from the Gulf Coast"):
        B.compute(distillate, "DISTILLATE", "P1B", "M")


def test_a_refusal_gives_the_true_reason(distillate):
    """EIA publishes weekly figures for finished gasoline. BARREL has no weekly balance of it alone, and that is what it says."""
    with pytest.raises(ValueError, match="No weekly balance for finished motor gasoline .* by month") as refused:
        B.compute(distillate, "GASOLINE_FIN", "P1", "W")
    assert "only stocks" not in str(refused.value)


def test_weekly_region_solves_for_the_unpublished_line(make_repo):
    weeks = pd.date_range("2026-12-04", periods=3, freq="7D")
    s = lambda v: pd.Series(v, index=weeks)
    repo = make_repo({("W", "refinery_production", "DISTILLATE", "P1"): s([280.0, 280, 280]), ("W", "imports", "DISTILLATE", "P1"): s([100.0, 100, 100]),
                      ("W", "stocks_end", "DISTILLATE", "P1"): s([28.0, 27.3, 27.3])})
    b = B.compute(repo, "DISTILLATE", "P1", "W")
    assert b.values["implied_outflow"].iloc[1] == pytest.approx(480)     # 380 of supply plus a 100 kb/d draw
    assert "residual" not in b.values and b.row("implied_outflow").data_class is DataClass.DERIVED


@pytest.mark.data
@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE", "JET", "CRUDE", "RESID", "ULSD"])
def test_real_monthly_balances_close(repo, product):
    """EIA rounds each line to a thousand barrels, so a month closes if the gap is within 10."""
    for region in ("US", *PADDS):
        r = B.get_balance(repo, product, region, "M").values["residual"]["2016":].dropna()
        closed = (r.abs() * r.index.days_in_month <= B.TOLERANCE_KB).mean()
        assert closed >= 0.97, f"{product} {region}: only {closed:.1%} of months close"
        assert (r["2018":].abs() * r["2018":].index.days_in_month).max() <= B.TOLERANCE_KB, f"{product} {region} has a gap after 2017"


@pytest.mark.data
@pytest.mark.parametrize("product", ["DISTILLATE", "JET", "RESID"])
def test_real_weekly_national_balances_close(repo, product):
    assert B.get_balance(repo, product, "US", "W").values["residual"]["2016":].abs().quantile(0.99) < 3


@pytest.mark.data
@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE", "JET", "CRUDE"])
def test_real_net_receipts_cancel_across_the_country(repo, product):
    total = pd.concat([B.get_balance(repo, product, p, "M").values["net_receipts"] for p in PADDS], axis=1)["2016":].sum(axis=1)
    assert total.abs().quantile(0.99) < 1


@pytest.mark.data
@pytest.mark.parametrize("freq", ["M", "W"])
@pytest.mark.parametrize("product", list(B.MONTHLY))
def test_the_parts_of_a_line_add_up_to_it_at_every_date(repo, product, freq):
    """Where EIA's parts leave something open, a line says how much. East Coast ethanol came by rail in 2009, and EIA itemised rail only from 2010."""
    for region in (r for r in ("US", *PADDS) if B.supported(product, r, freq) and len(B.stock_series(repo, product, r, freq))):
        b = B.get_balance(repo, product, region, freq)
        for row in b.rows:
            if parts := B.detail(repo, b, row.id):
                off = (pd.concat([d.values for d in parts], axis=1).sum(axis=1, min_count=1) - b.values[row.id])["2005":]
                assert off[b.values[row.id].notna()].abs().max() <= (0.25 if row.kind is B.Kind.STOCK else 1.51), f"{region} {row.id}"         # reformulated gasoline has no stocks for one PADD


@pytest.mark.data
def test_what_eia_does_not_itemise_is_an_amount_and_never_blank(repo):
    rest = {(p, r, f, row): next((d for d in B.detail(repo, B.get_balance(repo, p, r, f), row) if d.id == "rest"), None)
            for p, r, f, row in (("GASOLINE", "US", "W", "refinery_production"), ("ETHANOL", "P1", "M", "net_receipts"), ("DISTILLATE", "P1", "M", "receipts"))}
    gasoline, ethanol, distillate = rest.values()
    assert (gasoline.label, gasoline.values["2023-11-10"], gasoline.values["2026-12-18"]) == ("Not itemised by EIA, finished gasoline", -100, 0)
    assert ethanol.values["2009-10-31"] == pytest.approx((8648 - 65 - 53) / 31, abs=1.5) and ethanol.values["2026-09-30"] == 0 and "by rail since January 2010" in ethanol.note
    assert distillate is None


@pytest.mark.data
def test_the_countries_listed_are_those_of_the_date_on_screen(repo):
    b = B.get_balance(repo, "CRUDE", "US", "M")
    now, then = ([d.id for d in B.detail(repo, b, "imports", at and pd.Timestamp(at))] for at in (None, "2010-06-30"))
    assert "Guyana" in now and "Guyana" not in then and {"Canada", "Mexico", "Saudi Arabia", "Nigeria", "Venezuela"} < set(then)
    assert len(now) == len(then) == 7 and now[-1] == then[-1] == "rest"


@pytest.mark.data
def test_the_names_of_the_parts_are_short_enough_for_their_column(repo):
    """The parts of a line do not repeat what the line above them says."""
    named = lambda row: [d.label for d in B.detail(repo, B.get_balance(repo, "GASOLINE", "P1", "M"), row) if d.id != "rest"]            # before 2005 EIA did not split them
    assert named("refinery_production") == ["Refinery net production, finished gasoline", "Blender net production, finished gasoline", "less net inputs of blending components", "less net inputs of ethanol"]
    assert named("product_supplied") == named("adjustments") == ["Finished gasoline", "Blending components"]


@pytest.mark.data
@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE", "JET", "CRUDE", "CBOB"])
def test_real_receipts_and_shipments_are_both_sides_of_net_receipts(repo, product):
    """Total gasoline sums finished gasoline and blending components. Every side opens into the regions behind it."""
    for region in PADDS:
        b = B.get_balance(repo, product, region, "M")
        v = b.values["2016":]
        assert (v["receipts"] - v["shipments"] - v["net_receipts"]).abs().max() < 0.2, region
        for side in ("receipts", "shipments"):
            published = [repo.series("M", side, t.product, region).reindex(v.index) for t in b.row(side).terms]
            assert np.allclose(sum(published), v[side]) and len(published) == (2 if product == "GASOLINE" else 1)
            assert all(d.id == "rest" or d.id.startswith("from_" if side == "receipts" else "to_") for d in B.detail(repo, b, side)), f"{region} {side}"


@pytest.mark.data
@pytest.mark.parametrize("product, freq", [("RBOB", "M"), ("RBOB", "W"), ("CBOB", "M"), ("CBOB", "W"), ("GASOLINE_BC", "W")])
def test_real_balances_of_a_grade_close_with_one_implied_line(repo, product, freq):
    """EIA reports all blending components in full by month. By week it leaves out the same lines as for a grade."""
    for region in ("US", *PADDS):
        b = B.get_balance(repo, product, region, freq)
        v = b.values["2016":].dropna(subset=["stock_change"])       # the first period of all has no opening stocks
        assert "implied" in b.row(B.closing_line(product, region, freq)).label.lower() and "residual" not in v
        assert len(v) > 24 and np.allclose(v["total_supply"] - v["total_disposition"], v["stock_change"])
        assert not {"days_supply", "days_cover"} & set(v)        # net inputs are use less output, so they say nothing about days


@pytest.mark.data
@pytest.mark.parametrize("product, freq", [("GASOLINE_FIN", "M"), ("GASOLINE", "M"), ("GASOLINE", "W")])
def test_refinery_and_blender_output_add_up_to_the_published_total(repo, product, freq):
    """EIA rounds each figure. In one week, that of 10 November 2023, its US total misses its own two parts by 100 kb/d."""
    makers = ("refinery_only_production", "blender_production")
    for region in ("US", *PADDS):
        refinery, blender = (repo.series(freq, c, "GASOLINE_FIN", region)["2011":] for c in makers)
        total = repo.series(freq, "refinery_production", "GASOLINE_FIN", region)["2011":]
        gap = (refinery + blender - total).abs()
        assert len(total) > 180 and gap.notna().all() and (gap > 1.01).sum() <= 1, region
        assert blender.iloc[-1] > refinery.iloc[-1], f"{region}: blenders make most finished gasoline, so the two are not mixed up"
        b = B.get_balance(repo, product, region, freq)
        parts = B.detail(repo, b, "refinery_production")
        assert [d.id for d in parts][:2] == [f"{c}.GASOLINE_FIN" for c in makers]
        assert (pd.concat([d.values for d in parts], axis=1).sum(axis=1, min_count=1) - b.values["refinery_production"]).abs().max() < 1.51, region


@pytest.mark.data
def test_weekly_cover_of_a_region_by_hand(repo):
    """Stocks over the implied outflow of four weeks plus the receipts of the 12 months that EIA had published by then: the year's barrels over its days."""
    for region in PADDS:
        b = B.get_balance(repo, "DISTILLATE", region, "W")
        at, published = b.values.index[-1], lambda c: repo.series("W", c, "DISTILLATE", region)
        stocks, received = published("stocks_end"), repo.series("M", "receipts", "DISTILLATE", region)
        outflow = (published("refinery_production") + published("imports") - stocks.diff() * 1000 / 7).tail(4).mean()
        year = received[[m for m in received.index[-15:] if release_for("M", m.date()).at <= release_for("W", at.date()).at]].tail(12)
        assert b.values.loc[at, "days_cover"] == pytest.approx(1000 * stocks.iloc[-1] / (outflow + np.average(year, weights=year.index.days_in_month))), region
        assert b.row("days_cover").data_class is DataClass.ESTIMATED and "days_supply" not in b.values


@pytest.mark.data
def test_each_place_shows_the_measures_of_days_that_eia_allows(repo):
    shown = lambda *which: [i for i in ("days_supply", "days_cover") if i in B.get_balance(repo, *which).values]
    assert shown("DISTILLATE", "P3", "M") == shown("DISTILLATE", "US", "W") == shown("CRUDE", "US", "W") == ["days_supply", "days_cover"]
    assert shown("DISTILLATE", "P3", "W") == ["days_cover"]          # no weekly demand
    assert shown("CRUDE", "P3", "W") == ["days_supply"]              # no weekly exports or shipments
    assert shown("GASOLINE_BC", "P1", "M") == []                     # net inputs are use less output
    for product in ("GASOLINE", "DISTILLATE", "JET", "CRUDE", "RESID", "TOTAL"):
        for region in ("US", *PADDS):
            v = B.get_balance(repo, product, region, "M").values["2016":].dropna(subset=["days_supply", "days_cover"])
            assert len(v) > 100 and (v["days_cover"] <= v["days_supply"] + 1e-9).all(), f"{product} {region}: more leaves than local use alone"


@pytest.mark.data
def test_a_past_view_is_calculated_once_and_kept_apart_from_the_present(repo):
    past = B.get_balance(repo.view("2024-06-15"), "DISTILLATE", "P1")
    assert B.get_balance(repo.view("2024-06-15"), "DISTILLATE", "P1") is past
    assert past.values.index[-1] < B.get_balance(repo, "DISTILLATE", "P1").values.index[-1]


def test_a_new_dataset_empties_the_caches_of_the_old_one(monkeypatch, tmp_path):
    from barrel.store import repo as store_repo

    calls, live = [], {"version": "v1"}

    @store_repo.per_dataset(maxsize=8)
    def expensive(dataset):
        calls.append(dataset.version)
        return dataset.version

    class Store:
        root = tmp_path

        def __init__(self, settings):
            self.settings = settings

        def current_version(self):
            return live["version"]

    class Data:
        def __init__(self, store, version):
            self.store, self.version = store, version

    monkeypatch.setattr(store_repo, "CuratedStore", Store)
    monkeypatch.setattr(store_repo, "Repo", Data)
    monkeypatch.setattr(store_repo, "_repo", None)
    first = store_repo.get_repo()
    assert (expensive(first), expensive(first)) == ("v1", "v1") and calls == ["v1"]
    live["version"] = "v2"
    assert expensive(store_repo.get_repo()) == "v2"
    assert expensive.cache_info().currsize == 1             # nothing of the first dataset is left


def test_the_average_uses_the_same_years_for_every_line(make_repo):
    """Exports are known in three of five years only, so the average of every line rests on those three."""
    months = pd.date_range("2020-10-31", periods=61, freq="ME", name="period")
    level = pd.Series(np.where(months.month == 10, months.year - 2019.0, 1.0), index=months)      # each October is one higher than the last
    exports = level.where(months.year >= 2022)
    lines = {"refinery_production": 100 * level, "imports": level, "exports": exports, "product_supplied": 90 * level, "stock_change": 0 * level, "stocks_end": 30 + level}
    b = B.compute(make_repo({("M", c, "DISTILLATE", "P1"): s for c, s in lines.items()}), "DISTILLATE", "P1")
    a = B.attribution(b, months[-1], "average")
    by = {c["id"]: c for c in a["contributions"]}
    assert a["reference"].startswith("Average of 2022, 2023, 2024")
    assert by["refinery_production"]["reference"] == pytest.approx(100 * 4)       # 3, 4 and 5, not 1 to 5
    assert by["exports"]["reference"] == pytest.approx(4) and not by["exports"]["incomplete"]


def test_a_line_with_a_short_history_is_marked_and_has_no_average(make_repo):
    months = pd.date_range("2020-10-31", periods=61, freq="ME", name="period")
    flat = pd.Series(1.0, index=months)
    lines = {"refinery_production": 100 * flat, "imports": flat.where(months.year >= 2024), "product_supplied": 90 * flat, "stock_change": 0 * flat, "stocks_end": 30 * flat}
    b = B.compute(make_repo({("M", c, "DISTILLATE", "P1"): s for c, s in lines.items()}), "DISTILLATE", "P1")
    imports = {c["id"]: c for c in B.attribution(b, months[-1], "average")["contributions"]}["imports"]
    assert imports["reference"] is None and imports["incomplete"]
    assert B.summarise(b)["imports"]["avg"] is None and B.summarise(b)["refinery_production"]["avg"] == 100


@pytest.mark.data
def test_crude_days_of_supply_leave_out_the_strategic_reserve(repo):
    from barrel.analytics.lineage import balance_ref, explain

    monthly, weekly = B.get_balance(repo, "CRUDE", "US", "M"), B.get_balance(repo, "CRUDE", "US", "W")
    at = monthly.values.index[-1]
    commercial = repo.series("M", "stocks_commercial", "CRUDE", "US").loc[at]
    assert monthly.values["days_supply"].loc[at] == pytest.approx(1000 * commercial / monthly.values["refinery_inputs"].loc[at])
    assert abs(monthly.values["days_supply"].loc[at] - weekly.values["days_supply"].loc[at - pd.Timedelta(days=6):at + pd.Timedelta(days=6)].mean()) < 3
    sources = explain(repo, balance_ref(monthly, "days_supply", at))
    assert [x["key"] for x in sources["terms"]] == ["M.stocks_commercial.CRUDE.US"] and [x["id"] for x in sources["inputs"]] == ["refinery_inputs"]
