import pandas as pd
import pytest

from barrel.core import units as U


def test_42_gallons_in_a_barrel():
    assert U.GALLONS_PER_BARREL == 42
    assert U.gal_to_bbl_price(2.50) == pytest.approx(105.0)


def test_100_kbd_for_14_days_is_1_4_mmbbl():
    assert U.kbd_to_mmbbl(100, 14) == pytest.approx(1.4)


@pytest.mark.parametrize("month,days", [("2024-02-29", 29), ("2026-02-28", 28), ("2026-09-30", 30), ("2026-12-31", 31)])
def test_monthly_rates_use_the_real_number_of_days(month, days):
    assert U.kb_month_to_kbd(1000.0, pd.Timestamp(month)) == pytest.approx(1000.0 / days)


def test_price_units_convert_both_ways():
    assert U.convert_price(1.0, "$/gal", "c/gal") == pytest.approx(100)
    assert U.convert_price(84.0, "$/bbl", "$/gal") == pytest.approx(2.0)
    assert U.convert_price(U.convert_price(3.17, "$/gal", "$/bbl"), "$/bbl", "$/gal") == pytest.approx(3.17)
