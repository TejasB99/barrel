"""An independent check of the balance engine, straight from the bulk file that EIA publishes.

Every balance is worked out here a second time. Nothing comes from ``balances.py``, the series map or the curated tables: the series codes, the sums, the
days in a month and the comparison columns are written out again below. Each line must then equal what ``/api/balance`` answers. A row that this file does
not know fails the test, so no line goes unchecked.

EIA's codes name an area in two ways. Older ones say US and P1 to P5, newer ones NUS and R10 to R50.
"""

import re

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app
from barrel.config import get_settings
from barrel.connectors import eia_bulk

pytestmark = pytest.mark.data

AREAS = {"US": r"U\. ?S\.", "P1": r"East Coast \(PADD ?(?:1|I)\)", "P2": r"Midwest \(PADD ?(?:2|II)\)", "P3": r"Gulf Coast \(PADD ?(?:3|III)\)", "P4": r"(?:Rocky )?Mountains? \(PADD ?(?:4|IV)\)",
         "P5": r"West Coast \(PADD ?(?:5|V)\)"}
GRADES = ("RBOB", "CBOB")                   # EIA publishes no exports, product supplied or adjustment for these
NETTED = (*GRADES, "COMPONENTS")            # for these it nets what refineries make against what blenders use, so nobody can say how many days stocks last
PRODUCTS = ("GASOLINE", "CRUDE", "DISTILLATE", "JET", "RESID", "ETHANOL", *NETTED)
ASKED = {"COMPONENTS": "GASOLINE_BC"}       # BARREL's own name, where this file has another
WINDOW = {"M": 261, "W": 520}               # since January 2005 by month, ten years by week

# ---------------------------------------------------------------------------
# EIA's codes. Monthly figures are thousand barrels, weekly flows are thousand barrels a day.
# ---------------------------------------------------------------------------
def _old(code: str, **more: str) -> dict[str, str]:
    """The lines of a product with one of EIA's older codes, such as MDIRPUS1 and MDIRPP11."""
    ending = {"made": "RP", "imports": "IM", "receipts": "MR", "shipments": "MS", "net": "NR", "exports": "EX", "supplied": "UP", "change": "SC", "stocks": "ST"}
    return {**{line: f"M{code}{e}{{old}}1" for line, e in ending.items()}, **more}


MONTHLY = {
    "CRUDE": _old("CR", made="MCRFP{old}1", inputs="MCRRI{old}1", adjustment="MCRUA_{new}_1", transfers="M_EPC0_TVP_{new}_MBBL", commercial="MCEST{old}1"),
    "DISTILLATE": _old("DI", biofuel="M_EPD0_YNP_{new}_MBBL", adjustment="M_EPD0_VUA_{new}_1"),
    "JET": _old("KJ", biofuel="M_EPJK_YNP_{new}_MBBL"),
    "RESID": _old("RE"),
    "FINISHED": _old("GF", biofuel="M_EPM0F_YNP_{new}_MBBL", adjustment="MGFUA_{new}_1", refiners="MGFRX_{new}_1", blenders="MGFRZ_{new}_1"),
    "COMPONENTS": _old("BC", made="", biofuel="M_EPOBG_YNP_{new}_MBBL", adjustment="MBCUA_{new}_1", inputs="MBCRI{old}1"),
    "GASOLINE": {"stocks": "MGTST{old}1"},
    "ETHANOL": {"biofuel": "M_EPOOXE_YNP_{new}_MBBL", "imports": "MFEIM{old}1", "receipts": "M_EPOOXE_TNR_{new}-Z0P_MBBL", "shipments": "M_EPOOXE_TNS_{new}-Z0P_MBBL", "net": "M_EPOOXE_VNR_{new}-Z0P_MBBL",
                "adjustment": "M_EPOOXE_VUA_{new}_MBBL", "inputs": "MFERI{old}1", "exports": "M_EPOOXE_EEX_{new}-Z00_MBBL", "supplied": "M_EPOOXE_VPP_{new}_MBBL", "change": "M_EPOOXE_SCG_{new}_MBBL", "stocks": "MFEST{old}1"},
    "CBOB": {"imports": "MO6IM_{new}-Z00_1", "receipts": "MO6MX_{new}-Z0P_1", "shipments": "MO6MS_{new}-Z0P_1", "net": "MO6NR_{new}-Z0P_1", "inputs": "MO6RI_{new}_1", "stocks": "MO6ST_{new}_1"},
    "RBOB": {"imports": "M_EPOBGRR_IM0_{new}-Z00_MBBL", "receipts": "M_EPOBGRR_TNR_{new}-Z0P_MBBL", "shipments": "M_EPOBGRR_TNS_{new}-Z0P_MBBL", "net": "M_EPOBGRR_VNR_{new}-Z0P_MBBL",
             "inputs": "M_EPOBGRR_YIR_{new}_MBBL", "stocks": "M_EPOBGRR_SAE_{new}_MBBL"},
}
WEEKLY = {
    "CRUDE": {"made": "WCRFP{old}2", "imports": "WCEIM{old}2", "inputs": "WCRRI{old}2", "exports": "WCREX{old}2", "stocks": "WCEST{old}1", "commercial": "WCEST{old}1"},
    "DISTILLATE": {"made": "WDIRP{old}2", "imports": "WDIIM_{new}-Z00_2", "exports": "WDIEX{old}2", "supplied": "WDIUP{old}2", "stocks": "WDIST{old}1"},
    "JET": {"made": "WKJRP{old}2", "imports": "WKJIM_{new}-Z00_2", "exports": "WKJEX{old}2", "supplied": "WKJUP{old}2", "stocks": "WKJST{old}1"},
    "RESID": {"made": "WRERP{old}2", "imports": "WREIM_{new}-Z00_2", "exports": "WREEX{old}2", "supplied": "WREUP{old}2", "stocks": "WREST{old}1"},
    "FINISHED": {"made": "WGFRP{old}2", "adjustment": "W_EPM0F_VUA_{new}_MBBLD", "supplied": "WGFUP{old}2", "refiners": "W_EPM0F_YPY_{new}_MBBLD", "blenders": "W_EPM0F_YPB_{new}_MBBLD"},
    "COMPONENTS": {"imports": "WBCIM_{new}-Z00_2", "inputs": "WBCRI_{new}_2", "stocks": "WBCST_{new}_1"},
    "GASOLINE": {"imports": "WGTIM_{new}-Z00_2", "exports": "W_EPM0F_EEX_{new}-Z00_MBBLD", "stocks": "WGTST{old}1"},
    "ETHANOL": {"biofuel": "W_EPOOXE_YOP_{new}_MBBLD", "imports": "W_EPOOXE_IM0_{new}-Z00_MBBLD", "inputs": "W_EPOOXE_YIR_{new}_MBBLD", "exports": "W_EPOOXE_EEX_{new}-Z00_MBBLD", "stocks": "W_EPOOXE_SAE_{new}_MBBL"},
    "CBOB": {"imports": "WO6IM_{new}-Z00_2", "inputs": "WO6RI_{new}_2", "stocks": "WO6ST_{new}_1"},
    "RBOB": {"imports": "W_EPOBGRR_IM0_{new}-Z00_MBBLD", "inputs": "W_EPOBGRR_YIR_{new}_MBBLD", "stocks": "W_EPOBGRR_SAE_{new}_MBBL"},
}
#: Where EIA leaves its own pattern. The weekly crude account of the country counts the strategic reserve, and its unadjusted gasoline output has a newer code.
ODD = {
    "WCEIMUS2": "WCRIMUS2", "WDIIM_NUS-Z00_2": "WDIIMUS2", "WKJIM_NUS-Z00_2": "WKJIMUS2", "WREIM_NUS-Z00_2": "WREIMUS2", "WGTIM_NUS-Z00_2": "WGTIMUS2", "WGFRPUS2": "W_EPM0F_YPR_NUS_MBBLD", "WBCIM_NUS-Z00_2": "WBCIMUS2", "WBCST_NUS_1": "WBCSTUS1",
    "MFEIMP11": "MFEIM_R10-Z00_1", "MFEIMP41": "MFEIM_R40-Z00_1", "MBCMSP41": "MBCMS_R40-Z0P_1", "MREMRP41": "M_EPPR_TNR_R40-Z0P_MBBL", "MREMSP41": "M_EPPR_TNS_R40-Z0P_MBBL",
}
NAMES = {"CRUDE": "Crude Oil", "DISTILLATE": "(?:Total Distillate|Distillate Fuel Oil)", "JET": "Kerosene-Type Jet Fuel", "RESID": "Residual Fuel Oil", "ETHANOL": "Fuel Ethanol",
         "FINISHED": "Finished (?:Motor )?Gasoline", "COMPONENTS": "Gasoline Blending Components", "GASOLINE": "Total (?:Motor )?Gasoline", "CBOB": "Conventional CBOB Gasoline Blending Components",
         "RBOB": "(?:Motor Gasoline Blending Components,? (?:Reformulated )?RBOB|Reformulated RBOB Gasoline Blending Components|Reformulated Gasoline Blending Components, RBOB)"}
WORDS = {"made": "(?:Field|Refiner(?:y)? and Blender Net) Production of {p}", "biofuel": "(?:Biofuels Plant Net|Renewable Fuels? (?:Plant )?(?:&|and) Oxygenate Plant Net|Oxygenate Plant) Production of {p}", "imports": "(?:Imports of {p}|Imports from All Countries of {p}|Commercial {p} Imports Excluding SPR)",
         "receipts": "Receipts by .+ from (?:Other PADDs|All PADD's) of {p}", "shipments": "Shipments by .+ to (?:Other PADDs|All PADD's) of ?{p}", "net": "Net Receipts by .+ from (?:Other PADDs|All PADD's) of {p}",
         "adjustment": "Supply Adjustment of {p}", "transfers": "Transfers to Crude Oil Supply of {p}", "inputs": "(?:Refiner|Refiner(?:y)? and Blender) Net Input of {p}", "exports": "Exports of {p}",
         "supplied": "Product Supplied of {p}", "change": "{p} Stock Change", "stocks": "Ending Stocks (?:excluding SPR )?of {p}", "commercial": "Ending Stocks excluding SPR of {p}",
         "refiners": "Refiner(?:y)? Net Production of {p}", "blenders": "Blender Net Production of {p}"}


def code(freq: str, product: str, region: str, line: str) -> str | None:
    if freq == "W" and (product, region, line) == ("CRUDE", "US", "stocks"):
        return "PET.WCRSTUS1.W"                                                     # with the strategic reserve
    template = (MONTHLY if freq == "M" else WEEKLY)[product].get(line)
    if not template:
        return None
    name = template.format(old=region, new="NUS" if region == "US" else f"R{region[1]}0")
    return f"PET.{ODD.get(name, name)}.{freq}"


class Raw:
    """The bulk file's own figures, on demand."""

    def __init__(self) -> None:
        self.meant = {code(f, p, r, line): (p, r, line) for f, table in (("M", MONTHLY), ("W", WEEKLY)) for p, lines in table.items() for line in lines for r in AREAS}
        self.meant.pop(None, None)
        table, self.meta = eia_bulk.read_series(get_settings().raw_dir / "eia_bulk" / "PET.zip", set(self.meant))
        known = table.dropna(subset="value")
        values = known.set_index("period")["value"]
        self.figures = {k: values.iloc[at] for k, at in known.groupby("source_series_id").indices.items()}

    def get(self, freq: str, product: str, region: str, line: str, index: pd.DatetimeIndex | None = None) -> pd.Series:
        s = self.figures.get(code(freq, product, region, line), pd.Series(dtype=float, index=pd.DatetimeIndex([])))
        return s if index is None else s.reindex(index)


def plus(*parts: pd.Series) -> pd.Series:
    """A sum of what EIA published. Nothing published gives nothing, never zero."""
    return parts[0] if len(parts) == 1 else pd.concat(parts, axis=1).sum(axis=1, min_count=1)


def of(v: pd.DataFrame, *lines: str) -> pd.Series:
    return v[[x for x in lines if x in v]].sum(axis=1, min_count=1)


INTO = ("field_production", "refinery_production", "ethanol_blended", "biofuel_production", "imports", "commercial_imports", "net_receipts", "adjustments", "transfers")
AWAY = ("refinery_inputs", "exports", "product_supplied")


# ---------------------------------------------------------------------------
# The balances, worked out by hand
# ---------------------------------------------------------------------------
def by_month(eia: Raw, product: str, region: str) -> pd.DataFrame:
    stocks = eia.get("M", product, region, "stocks")
    index, parts, grade = stocks.index, ("FINISHED", "COMPONENTS") if product == "GASOLINE" else (product,), product in GRADES
    kb = lambda line: plus(*[eia.get("M", p, region, line, index) for p in parts])
    v = pd.DataFrame({"imports": kb("imports")})
    if product == "GASOLINE":                                   # finished gasoline less what was blended into it: components and ethanol
        ethanol = eia.get("M", "ETHANOL", region, "inputs", index)
        v["refinery_production"], v["ethanol_blended"] = plus(kb("made"), -eia.get("M", "COMPONENTS", region, "inputs", index), -ethanol), ethanol
    elif product in {"DISTILLATE", "JET", "RESID"}:
        v["refinery_production"] = kb("made")
    else:
        v["refinery_inputs"] = kb("inputs")
    if product == "CRUDE":
        v["field_production"], v["transfers"] = kb("made"), kb("transfers")
    elif not grade:
        v["biofuel_production"] = kb("biofuel")
    if region != "US":
        v["receipts"], v["shipments"], v["net_receipts"] = kb("receipts"), kb("shipments"), kb("net")
    if not grade:
        v["adjustments"], v["exports"], v["product_supplied"], v["stock_change"] = kb("adjustment"), kb("exports"), kb("supplied"), kb("change")
    v = v.div(index.days_in_month, axis=0)
    if grade:                                                   # EIA has no stock change for a grade, so stocks at the end less stocks at the start
        v["stock_change"] = (stocks - _before(stocks)) / index.days_in_month
    return _close(v, stocks, eia.get("M", "CRUDE", region, "commercial", index) if product == "CRUDE" else stocks, product, region, "M")


def by_week(eia: Raw, product: str, region: str) -> pd.DataFrame:
    stocks = eia.get("W", product, region, "stocks")
    index, us = stocks.index, region == "US"
    get = lambda line, p=product: eia.get("W", p, region, line, index)
    v = pd.DataFrame({"commercial_imports" if product == "CRUDE" and not us else "imports": get("imports"), "stock_change": (stocks - _before(stocks)) / 7})
    if product == "GASOLINE":
        ethanol = get("inputs", "ETHANOL")
        v["refinery_production"], v["ethanol_blended"] = plus(get("made", "FINISHED"), -get("inputs", "COMPONENTS"), -ethanol), ethanol
    elif product in {"DISTILLATE", "JET", "RESID"}:
        v["refinery_production"] = get("made")
    else:
        v["refinery_inputs"] = get("inputs")
    if product == "ETHANOL":
        v["biofuel_production"] = get("biofuel")
    if us and product == "CRUDE":
        v["field_production"] = get("made")
    if us and product == "GASOLINE":
        v["adjustments"], v["product_supplied"] = get("adjustment", "FINISHED"), get("supplied", "FINISHED")
    if us and product in {"DISTILLATE", "JET", "RESID"}:
        v["product_supplied"] = get("supplied")
    if us and product not in NETTED:
        v["exports"] = get("exports")
    v = _close(v, stocks, get("commercial") if product == "CRUDE" else stocks, product, region, "W")
    if product in {"GASOLINE", "DISTILLATE", "JET", "RESID"} and not us:
        for name, late in (("days_cover", -2), ("days_cover_before", 12)):
            gone = _four(v["total_disposition"]) + _receipts(eia, product, region, index, late)
            v[name] = (stocks / gone).where(gone > 0)
    return v


def _four(s: pd.Series) -> pd.Series:
    return s.rolling(4).mean()


def _before(stocks: pd.Series) -> pd.Series:
    """Stocks one month or one week earlier. Nothing where EIA skipped a period."""
    return stocks.shift(1).where(stocks.index.to_series().diff().dt.days <= 31)


def _close(v: pd.DataFrame, stocks: pd.Series, counted: pd.Series, product: str, region: str, freq: str) -> pd.DataFrame:
    """Totals, the line that EIA leaves out, stocks and the two measures of days."""
    v["stocks_end"], v["stocks_begin"] = stocks / 1000, _before(stocks) / 1000
    supply, away = of(v, *INTO), of(v, *AWAY)
    over = supply - (away if set(AWAY) & set(v) else 0) - v["stock_change"]        # what came in, and neither left nor went into a tank
    partial, us = product in GRADES or product == "COMPONENTS" and freq == "W", region == "US"
    if not partial and (freq == "M" or us and product in {"DISTILLATE", "JET", "RESID"}):
        v["residual"] = over
    elif us or partial and freq == "M":
        v["implied_adjustment"], supply = -over, supply - over
    elif partial or product == "CRUDE":
        v["implied_outflow"], supply = -over, supply - over
    else:
        v["implied_outflow"], away = over, (away + over if "refinery_inputs" in v else over)
    v["total_supply"], v["total_disposition"] = supply, away
    used = None if product in NETTED else v["refinery_inputs"] if product in {"CRUDE", "ETHANOL"} else v.get("product_supplied")
    average = _four if freq == "W" else lambda s: s
    if used is not None:
        v["days_supply"] = (counted / average(used)).where(average(used) > 0)
    if product not in NETTED and (freq == "M" or us and product != "ETHANOL"):     # EIA has had weekly ethanol exports only since May 2023
        gone = average(away + (v["shipments"] if "shipments" in v else 0))
        v["days_cover"] = (counted / gone).where(gone > 0)
    return v


def _receipts(eia: Raw, product: str, region: str, weeks: pd.DatetimeIndex, late: int) -> np.ndarray:
    """Receipts from other PADDs over the latest 12 months that were out when a week's report appeared, about five days after the week.
    EIA's monthly report is due at the end of the second month after. ``late`` moves that day, because either report can slip."""
    months = plus(*[eia.get("M", p, region, "receipts") for p in (("FINISHED", "COMPONENTS") if product == "GASOLINE" else (product,))]).dropna()
    year = months.rolling(12).sum() / months.index.days_in_month.to_series(index=months.index).rolling(12).sum()
    due = year.index + pd.offsets.MonthEnd(2)
    return year.to_numpy()[np.searchsorted((due + pd.Timedelta(days=late)).to_numpy(), (weeks + pd.Timedelta(days=5)).to_numpy(), side="right") - 1]


# ---------------------------------------------------------------------------
# The columns, the bar chart and the explanation beside a balance, for its last period
# ---------------------------------------------------------------------------
def _same_time(v: pd.DataFrame, freq: str) -> pd.DataFrame:
    """The same month, or the same of 52 places in the year, in the five years before. 29 February does not count. One row a year."""
    dates, at = v.index, v.index[-1]
    place = dates.month if freq == "M" else np.minimum((dates.dayofyear - (dates.is_leap_year & (dates.month > 2)) - 1) // 7, 51)
    past = v[(place == place[-1]) & (dates.year < at.year) & (dates.year >= at.year - 5)]
    return past.groupby(past.index.year).mean()


def _year_ago(v: pd.DataFrame) -> pd.Series:
    return v[abs((v.index - (v.index[-1] - pd.DateOffset(years=1))).days) <= 3].iloc[0]


def _columns(v: pd.DataFrame, freq: str) -> pd.DataFrame:
    """The period before, the year before, and the average, low and high of the five years before if at least three are known."""
    now, past = v.iloc[-1], _same_time(v, freq)
    known = past.notna().sum() >= 3
    c = pd.DataFrame({"current": now, "previous": v.iloc[-2], "year_ago": _year_ago(v), "avg": past.mean()[known], "min": past.min()[known], "max": past.max()[known]})
    return c.assign(change=now - c["previous"], yoy=now - c["year_ago"], vs_avg=now - c["avg"], history_years=past.notna().sum())


def _signs(v: pd.DataFrame, product: str) -> dict[str, int]:
    """The lines that move stocks, and which way. Totals, gross receipts and shipments are not among them."""
    ways = {**dict.fromkeys(INTO, 1), **dict.fromkeys(AWAY, -1), "implied_adjustment": 1, "implied_outflow": 1 if product in {"CRUDE", *NETTED} else -1}
    return {line: ways[line] for line in v if line in ways}


# ---------------------------------------------------------------------------
# The comparison
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def eia():
    return Raw()


@pytest.fixture(scope="module")
def ask():
    """The real application with this one part of it. Loading the rest would take longer than half of the sums here."""
    client = TestClient(create_app(only={"balance"}), headers={"accept-encoding": "identity"})
    return lambda path, **query: client.get(f"/api/balance{path}", params=query).json()


def _same(shown: pd.DataFrame, ours: pd.DataFrame, where: str, within: float = 0.001) -> None:
    """Equal beyond rounding, and empty in the same places."""
    assert set(shown) == set(ours) and set(shown.index) == set(ours.index), where
    a, b = shown.to_numpy(dtype=float), ours.loc[shown.index, list(shown)].to_numpy(dtype=float)
    wrong = (np.isnan(a) != np.isnan(b)) | (np.abs(a - b) > within)
    for k in np.flatnonzero(wrong.any(axis=0)):
        pytest.fail(f"{where} {shown.columns[k]}:\n{pd.DataFrame({'shown': a[:, k], 'raw': b[:, k]}, shown.index)[wrong[:, k]].tail(3)}")


def _beside(answer: dict) -> pd.DataFrame:
    """The comparison columns of an answer. A note about an average is text, so it has no figure to compare."""
    return pd.DataFrame({r["id"]: {k: x for k, x in r["summary"].items() if k != "avg_note"} for r in answer["rows"]}, dtype=float).T


def test_every_code_means_what_this_file_says(eia):
    """EIA's own title of each series names the region, the line and the product."""
    assert len(eia.meta) > 550
    for sid, about in eia.meta.items():
        product, region, line = eia.meant[sid]
        title = re.sub(r"\s+", " ", about.name)
        assert re.fullmatch(rf"{AREAS[region]} {WORDS[line].format(p=NAMES[product])}, (?:Monthly|Weekly)", title, re.I), f"{sid} is {title}, not the {line} of {product} in {region}"


@pytest.mark.parametrize("freq", ["M", "W"])
@pytest.mark.parametrize("product", PRODUCTS)
def test_every_figure_of_every_balance_equals_the_raw_file(eia, ask, product, freq):
    """Each line since 2005 by month or over ten years by week, and each comparison column of the latest period."""
    for region in ("US", "P1", "P3") if product in NETTED else AREAS:
        rows = ask("", product=ASKED.get(product, product), region=region, freq=freq, periods=WINDOW[freq])
        shown = pd.DataFrame({r["id"]: r["values"] for r in rows["rows"]}, index=pd.DatetimeIndex(rows["periods"]), dtype=float)
        ours = (by_month if freq == "M" else by_week)(eia, product, region).reindex(shown.index)
        if "days_cover_before" in ours:                                             # a monthly report came out in that very week, or was late
            other = ours.pop("days_cover_before")
            ours["days_cover"] = ours["days_cover"].where((shown["days_cover"] - ours["days_cover"]).abs() <= (shown["days_cover"] - other).abs(), other)
        _same(shown, ours, f"{product} {region} {freq}")
        _same(_beside(rows), _columns(ours, freq), f"{product} {region} {freq}, comparison columns,", 0.002)


@pytest.mark.parametrize("product, region, freq", [("GASOLINE", "P1", "M"), ("CRUDE", "US", "M"), ("CBOB", "P1", "M"), ("GASOLINE", "US", "W"), ("CRUDE", "P3", "W"), ("DISTILLATE", "P1", "W")])
def test_the_bar_chart_and_the_explanation_equal_the_raw_file(eia, ask, product, region, freq):
    """Opening stocks plus every line give closing stocks. The difference from another period is the sum of the differences of the lines."""
    v = (by_month if freq == "M" else by_week)(eia, product, region)
    now, signs = v.iloc[-1], _signs(v, product)
    moves = {line: sign * now[line] for line, sign in signs.items() if pd.notna(now[line])}
    steps = ask("/waterfall", product=product, region=region, freq=freq)["steps"]
    assert {s["id"]: s["value"] for s in steps if s["type"] == "step"} == pytest.approx({k: x * (now.name.day if freq == "M" else 7) / 1000 for k, x in moves.items()}, abs=1e-5)
    assert steps[0]["value"] == pytest.approx(now["stocks_begin"]) and steps[-1]["value"] == pytest.approx(now["stocks_end"])
    assert sum(s["value"] for s in steps[:-1]) == pytest.approx(now["stocks_end"], abs=0.0005)

    past = _same_time(v, freq)
    usual = past[[line for line in (*moves, "stock_change") if past[line].notna().sum() >= 3]].dropna()      # the same years for every line
    for versus, then in {"previous": v.iloc[-2], "year_ago": _year_ago(v), "average": usual.mean().reindex(v.columns)}.items():
        told = ask("/attribution", product=product, region=region, freq=freq, versus=versus)
        ours = {line: sign * (np.nan_to_num(now[line]) - np.nan_to_num(then[line])) for line, sign in signs.items() if pd.notna(now[line]) or pd.notna(then[line])}
        assert {c["id"]: c["contribution_kbd"] for c in told["contributions"]} == pytest.approx(ours, abs=0.002), versus
        assert told["difference_kbd"] == pytest.approx(now["stock_change"] - then["stock_change"], abs=0.002)
        assert told["unexplained_kbd"] == pytest.approx(told["difference_kbd"] - sum(ours.values()), abs=0.002)


@pytest.mark.parametrize("freq", ["M", "W"])
def test_refineries_and_blenders_equal_the_raw_file_and_add_up(eia, ask, freq):
    """EIA rounds each figure. Its US total of one week, that of 10 November 2023, misses its own two parts by 100 kb/d."""
    for region in AREAS:
        told = ask("/detail", product="GASOLINE", region=region, freq=freq, row="refinery_production", periods=WINDOW[freq])
        index = pd.DatetimeIndex(told["periods"])
        shown = {p["id"]: pd.Series(p["values"], index, dtype=float) for p in told["parts"]}
        raw = {line: eia.get(freq, p, region, line, index) / (index.days_in_month if freq == "M" else 1)
               for p, line in (("FINISHED", "refiners"), ("FINISHED", "blenders"), ("FINISHED", "made"))}
        for line, part in (("refiners", "refinery_only_production"), ("blenders", "blender_production")):
            assert raw[line].notna().all() and np.allclose(shown[f"{part}.GASOLINE_FIN"], raw[line], atol=0.001), f"{region} {line}"
        off = (raw["refiners"] + raw["blenders"] - raw["made"]).abs() > 1.01
        assert list(index[off]) == ([pd.Timestamp("2023-11-10")] if (region, freq) == ("US", "W") else []), region
