"""The arbitrage worksheet: arithmetic, limits and what it claims."""

from dataclasses import replace
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from barrel.analytics import arbitrage as A
from barrel.core.calendar import EASTERN
from barrel.store.repo import Repo

DEAL = A.Deal(origin=100.0, destination=108.0, freight=2.0, tariff=0.5, storage_per_month=0.6, terminal=0.25, other=0.1, quality=0.4, loss_pct=0.5, rate_pct=7.3, transit_days=20, storage_days=15)


def test_margin_matches_a_hand_calculation():
    interest = 100 * 0.073 * 35 / 365                                        # 0.70
    storage = 0.6 * 15 / 30                                                  # 0.30
    expected = (108 + 0.4) * 0.995 - 100 - 2 - 0.5 - storage - 0.25 - 0.1 - interest
    assert interest == pytest.approx(0.70) and DEAL.interest == pytest.approx(interest)
    assert DEAL.margin == pytest.approx(expected)
    assert replace(DEAL, day_count=360).interest == pytest.approx(100 * 0.073 * 35 / 360)


def test_the_worksheet_adds_up():
    rows = {r["id"]: r for r in A.worksheet(DEAL)}
    costs = rows["origin"]["value"] + sum(r["value"] for r in rows.values() if r["kind"] == "cost")
    assert rows["landed"]["value"] == pytest.approx(costs)
    assert rows["margin"]["value"] == pytest.approx(rows["destination"]["value"] - rows["landed"]["value"]) == pytest.approx(DEAL.margin)
    assert rows["quality"]["value"] == -0.4                                  # a better grade lowers the cost


def test_break_evens_leave_no_margin():
    for changed in (replace(DEAL, destination=DEAL.break_even_destination), replace(DEAL, origin=DEAL.break_even_origin), replace(DEAL, freight=DEAL.break_even_freight)):
        assert changed.margin == pytest.approx(0, abs=1e-9)


def test_sensitivities_are_full_recalculations():
    found = {s["id"]: s["value"] for s in A.sensitivities(DEAL)}
    assert found["freight"] == pytest.approx(-0.42)
    assert found["destination"] == pytest.approx(-0.42 * 0.995)              # the lost volume does not feel the price
    assert found["origin"] == pytest.approx(-0.42 * (1 + 0.073 * 35 / 365))  # a dearer cargo also costs more interest
    assert found["transit_days"] == pytest.approx(-100 * 0.073 * 5 / 365)
    assert found["loss_pct"] == pytest.approx(-0.1084)


@pytest.mark.parametrize("unit, words, per_barrel", [("$/bbl", "$1 a barrel", 1.0), ("$/gal", "$0.01 a gallon", 0.42), ("c/gal", "1 c/gal", 0.42)])
def test_sensitivities_move_a_price_by_a_round_step_in_the_unit_on_screen(unit, words, per_barrel):
    freight = {s["id"]: s for s in A.sensitivities(DEAL, unit)}["freight"]
    assert freight["label"] == f"Freight rises by {words}" and freight["value"] == pytest.approx(-per_barrel)


def test_the_grid_contains_the_result():
    g = A.grid(DEAL)
    row, column = [i for i, f in enumerate(g["freight"]) if f == pytest.approx(2.0)][0], [i for i, p in enumerate(g["destination"]) if p == pytest.approx(108.0)][0]
    assert g["margin"][row][column] == pytest.approx(DEAL.margin)
    assert A.grid(DEAL, "$/bbl")["destination"] == pytest.approx([103, 105.5, 107, 108, 109, 110.5, 113])


@pytest.mark.parametrize("freight, rates", [(9.5, [5.5, 7.5, 9.5, 11.5, 13.5]), (3, [0, 1, 3, 5, 7]), (1, [0, 1, 3, 5, 7]), (0, [0, 2, 4, 6, 8])])
def test_a_low_freight_leaves_as_many_rows_as_a_high_one(freight, rates):
    """Freight cannot be negative, so the table goes on upwards. A move without freight then shows how much it can bear."""
    d = replace(DEAL, freight=freight * 0.42)
    g = A.grid(d, "c/gal")
    assert [f / 0.42 for f in g["freight"]] == pytest.approx(rates) and g["margin"][rates.index(freight)][3] == pytest.approx(d.margin)


@pytest.mark.parametrize("change, message", [
    ({"loss_pct": 25}, "Losses"), ({"rate_pct": 90}, "interest rate"), ({"transit_days": -1}, "Transit"), ({"freight": -1}, "Freight cannot be negative"),
    ({"origin": 4200.0}, "wrong unit"), ({"day_count": 364}, "360 or 365"),
])
def test_impossible_inputs_are_refused(change, message):
    with pytest.raises(ValueError, match=message):
        A.check(replace(DEAL, **change))


def test_the_sale_price_is_the_first_one_on_or_after_the_sale_date():
    s = pd.Series(np.arange(10.0), pd.bdate_range("2026-12-07", periods=10))  # two weeks, Monday to Friday
    sold = A.price_on_sale(s, 5)
    assert sold.iloc[0] == 5                                                 # Monday plus 5 days is a Saturday, so Monday's price
    assert sold.iloc[-5:].isna().all()                                       # those days have not come yet


def test_history_separates_the_spot_view_from_what_happened():
    i = pd.bdate_range(end="2026-12-22", periods=800)
    origin, destination = pd.Series(100.0, i), pd.Series(np.where(np.arange(800) % 20 < 10, 110.0, 95.0), i)
    h = A.compare_history(origin, destination, A.Deal(0, 0, transit_days=14))      # ten trading days later the price has switched
    assert h["share_positive"] == pytest.approx(50, abs=1) and h["held_up"] == pytest.approx(0, abs=3)
    assert A.compare_history(origin, destination, A.Deal(0, 0))["held_up"] == 100


def test_price_risk_counts_falls_that_leave_a_loss():
    i = pd.bdate_range(end="2026-12-22", periods=1200)
    s = pd.Series(100.0 - np.arange(1200) * 0.01, i)                         # falls a little every day
    assert A.price_risk(s, 14, room=0.05)["share_wiped_out"] == 100
    assert A.price_risk(s, 14, room=1.0)["share_wiped_out"] == 0
    assert A.price_risk(s, 14, room=-1.0)["share_wiped_out"] == 100          # the price has to rise first, and it never does
    assert A.price_risk(s, 0, room=1.0) is None and A.price_risk(s, 14, room=None)["share_wiped_out"] is None
    assert A.price_risk(s.iloc[:0], 14, room=1.0) is None                    # an imported price can start after the loading date


def test_an_unsold_barrel_falls_from_the_market_price_not_the_price_typed():
    """The chance of losing money without a sale or a hedge cannot depend on the forward price someone enters."""
    spot = 109.0
    room = A.room_to_fall(DEAL, spot)
    assert A.room_to_fall(replace(DEAL, destination=130.0), spot) == room == pytest.approx(spot - DEAL.break_even_destination)
    assert replace(DEAL, destination=spot - room).margin == pytest.approx(0, abs=1e-9)
    assert A.room_to_fall(DEAL) == pytest.approx(DEAL.margin / DEAL.delivered)      # a spot comparison starts from its own price
    assert A.room_to_fall(DEAL, 90.0) < 0 and A.room_to_fall(replace(DEAL, destination=95.0), spot) is None


@pytest.mark.parametrize("origin, destination, says", [
    ("ULSD_USGC", "ULSD_NYH", None), ("GASOLINE_USGC", "GASOLINE_NYH", None), ("WTI", "WTI", None), ("user:mine", "WTI", None), (None, "WTI", None),
    ("WTI", "ULSD_NYH", "use the crack spreads"), ("JET_USGC", "ULSD_USGC", "different products"), ("GASOLINE_USGC", "HEATING_OIL_NYH", "different products"),
    ("ULSD_USGC", "HEATING_OIL_NYH", "different grades"), ("ULSD_USGC", "DIESEL_LA", "different grades"), ("BRENT", "WTI", "different grades"),
])
def test_prices_that_do_not_compare_are_named(origin, destination, says):
    found = A.mismatch(origin, destination)
    assert found is None if says is None else says in found
    assert A.different_products(origin, destination) == ("different products" in (found or ""))


def test_a_spot_comparison_is_never_called_executable():
    when = pd.Timestamp("2026-12-22")
    assert "not an arbitrage you can execute" in A.statement(False, DEAL, when, True) and "nobody knows yet" in A.statement(False, DEAL, when, True)
    assert "not an arbitrage you can execute" in A.statement(False, A.Deal(1, 2), when, True)
    assert "only if you can sell" in A.statement(True, DEAL, when, True)


class _Rates:
    """The part of a repo that ``bill_rate`` reads."""

    def __init__(self, as_of=None, table=None):
        self.as_of = as_of
        self._table = table
        self.reads = 0

    def _base(self):
        return self

    worked_out = Repo.worked_out

    def table(self, name):
        self.reads += 1
        if self._table is None:
            raise FileNotFoundError(name)
        return self._table


def test_the_bill_rate_fits_the_holding_period_and_respects_the_view():
    rows = [(d, t, r + (0 if b == "coupon_equivalent" else -0.1), b) for d, base in (("2026-12-21", 4.0), ("2026-12-22", 5.0)) for t, r in (("4W", base), ("13W", base + 0.2), ("26W", base + 0.4))
            for b in ("coupon_equivalent", "bank_discount")]
    table = pd.DataFrame(rows, columns=["date", "tenor", "pct", "basis"]).assign(date=lambda x: pd.to_datetime(x["date"]))
    assert A.bill_rate(_Rates(table=table), 20).pct == 5.0 and A.bill_rate(_Rates(table=table), 100).pct == 5.2 and A.bill_rate(_Rates(table=table), 400).term == "26-week"
    noon = pd.Timestamp("2026-12-22 12:00", tz="America/New_York").to_pydatetime()
    assert A.bill_rate(_Rates(noon, table), 20).pct == 4.0                   # that day's rate comes out after 3:30 p.m.
    assert A.bill_rate(_Rates(table=table), 20, on=pd.Timestamp("2026-12-21")).pct == 4.0
    one = _Rates(table=table)
    assert [A.bill_rate(one, d).pct for d in (20, 100)] == [5.0, 5.2] and one.reads == 1      # the file is read once, not for every request
    assert A.bill_rate(_Rates(), 20) is None and A.bill_rate(_Rates(table=table), 20, on=pd.Timestamp("2001-01-01")) is None


# -- pipeline tariffs on file ------------------------------------------------
LINDEN = "P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN"


def test_the_tariff_that_joins_two_prices_comes_first():
    found = A.filed_tariffs(_Rates(), "ULSD_USGC", "ULSD_NYH")
    first = found[0]
    assert first.fits and first.route.id == LINDEN and not any(x.fits for x in found[1:])
    assert first.route.cost.span.mid == 3.52 and first.cost == pytest.approx(3.52 + 0.1831)      # the charge for losses is extra
    assert first.data_class == "DERIVED" and next(x for x in found if not x.loss_charge).data_class == "REPORTED"
    assert "Colonial" in first.text and "1 September 2026" in first.text and "$0.18 for losses" in first.text
    assert A.wrong_place(first, "ULSD_USGC", "ULSD_NYH") is None
    assert all("DISTILLATE" in x.route.products and x.route.mode == "pipeline" and x.route.cost.basis == "tariff" for x in found)


def test_a_tariff_for_another_place_carries_a_warning():
    tulsa = next(x for x in A.filed_tariffs(_Rates(), "ULSD_USGC", "ULSD_NYH") if x.route.destination == "tulsa")
    assert "ends in Tulsa" in A.wrong_place(tulsa, "ULSD_USGC", "ULSD_NYH") and A.wrong_place(tulsa, "ULSD_USGC", "import:my-price") is None
    assert not any(x.fits for x in A.filed_tariffs(_Rates(), "ULSD_USGC", "import:my-price"))     # BARREL does not know where an imported price applies


def test_a_view_of_the_past_has_no_later_tariff():
    before = datetime(2026, 8, 15, 12, tzinfo=EASTERN)
    assert LINDEN not in [x.route.id for x in A.filed_tariffs(_Rates(before), "ULSD_USGC", "ULSD_NYH")]
    assert A.filed_tariffs(_Rates(datetime(2020, 1, 2, tzinfo=EASTERN))) == []


def test_no_text_says_that_tariffs_are_not_public():
    assert not any("no public source for" in x and "tariff" in x for x in A.LIMITATIONS)
