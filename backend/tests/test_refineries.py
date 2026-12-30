"""The refinery list: EIA's workbook, positions, complexity, and the checks against EIA's own totals.

The plants in the first part are invented, and no test reaches the network. The second part
covers the real reference files and the tool that maintains them. Tests marked ``data`` read
the published tables.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import date

import httpx
import numpy as np
import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT, Settings
from barrel.connectors import refineries as R
from barrel.core.taxonomy import PADDS, STATE_TO_PADD
from barrel.ingest.build import IngestContext
from barrel.store.curated import CuratedStore, DatasetBuild
from barrel.store.raw import RawStore, SourceUnavailable

REFERENCE = PROJECT_ROOT / "data" / "reference"
FACTORS = json.loads((REFERENCE / R.FACTORS).read_text(encoding="utf-8"))
RELEASED = date(2026, 6, 26)

# EIA's words, typed out again here so that the tests do not depend on the connector's own list.
CRUDE_CD = "Atmospheric Crude Distillation Capacity (barrels per calendar day)"
CRUDE_SD = "Atmospheric Crude Distillation Capacity (barrels per stream day)"
CHARGE_CD = "Downstream Charge Capacity, Current Year (barrels per calendar day)"
CHARGE_SD = "Downstream Charge Capacity, Current Year (barrels per stream day)"
CHARGE_NEXT = "Downstream Charge Capacity, Next Year (barrels per stream day)"
MADE = "Production Capacity, Current Year (barrels per steam day except sulfur and hydrogen)"      # "steam" is EIA's typing error
MADE_NEXT = "Production Capacity, Next Year (barrels per stream day except sulfur and hydrogen)"


def crude(operating: int, idle: int = 0) -> list[tuple[str, str, int]]:
    """The crude lines of one plant. Stream-day capacity is a tenth higher here. EIA leaves out lines that are zero."""
    parts = {"OPERATING CAPACITY": operating, "IDLE CAPACITY": idle, "TOTAL OPERABLE CAPACITY": operating + idle}
    lines = [(label, supply, n * tenths // 10) for label, n in parts.items() for supply, tenths in ((CRUDE_CD, 10), (CRUDE_SD, 11)) if n]
    return [*lines, ("TOTAL OPER CAP (PROJECTED, NEXT YEAR)", CRUDE_SD, (operating + idle) * 11 // 10)]


#: Seven invented plants: owner, company, town, state, PADD and district, then the lines of the workbook.
PLANTS = {
    "port-town-alpha-tx": (("ALPHA CORP", "ALPHA REFINING CO", "PORT TOWN", "Texas", "3", "Texas Gulf Coast"), [
        *crude(100_000),
        ("VACUUM DISTILLATION", CHARGE_SD, 50_000),
        ("CAT CRACKING: FRESH FEED", CHARGE_CD, 38_000), ("CAT CRACKING: FRESH FEED", CHARGE_SD, 40_000), ("CAT CRACKING: FRESH FEED", CHARGE_NEXT, 41_000),
        ("CAT CRACKING: RECYCLED FEED", CHARGE_SD, 1_000),
        ("CAT REFORMING: LOW PRESSURE", CHARGE_SD, 15_000), ("CAT REFORMING: HIGH PRESSURE", CHARGE_SD, 5_000),
        ("DESULFURIZATION, DIESEL FUEL", CHARGE_SD, 30_000), ("DESULFURIZATION, HEAVY GAS OIL", CHARGE_SD, 10_000),
        ("ALKYLATES", MADE, 9_000), ("ISOMERIZATION (ISOBUTANE)", MADE, 2_000), ("ISOMERIZATION (ISOPENTANE/ISOHEXANE)", MADE, 3_000),
        ("HYDROGEN (MMCFD)", MADE, 50), ("SULFUR (SHORT TONS/DAY)", MADE, 200), ("SULFUR (SHORT TONS/DAY)", MADE_NEXT, 220)]),
    "port-town-beta-tx": (("BETA GROUP", "BETA OIL LLC", "PORT TOWN", "Texas", "3", "Texas Gulf Coast"),
                          [*crude(45_000, idle=15_000), ("ASPHALT & ROAD OIL", MADE, 5_000)]),
    "split-city-tx": (("DELTA LP", "DELTA CHEMICALS LP", "SPLIT CITY", "Texas", "3", "Texas Gulf Coast"),
                      [("CAT REFORMING: LOW PRESSURE", CHARGE_SD, 8_000)]),
    "quiet-river-nj": (("GAMMA INC", "GAMMA INC", "QUIET RIVER", "New Jersey", "1", "East Coast"), crude(0, idle=30_000)),
    "plains-ks": (("EPSILON CO", "EPSILON CO", "PLAINS", "Kansas", "2", "Oklahoma-Kansas-Missouri"), crude(20_000)),
    "basin-ut": (("ZETA CO", "ZETA CO", "BASIN", "Utah", "4", "Rocky Mountain"), crude(15_000)),
    "sound-wa": (("ETA CO", "ETA CO", "SOUND", "Washington", "5", "West Coast"), crude(25_000)),
}
POSITIONS = {"port-town-alpha-tx": (29.50, -94.90), "port-town-beta-tx": (29.51, -94.92), "split-city-tx": (29.90, -93.90), "quiet-river-nj": (39.80, -75.20),
             "plains-ks": (37.80, -96.90), "basin-ut": (40.80, -111.90), "sound-wa": (48.50, -122.60)}
POSTAL = {"Texas": "TX", "New Jersey": "NJ", "Kansas": "KS", "Utah": "UT", "Washington": "WA"}

#: What EIA would publish about these plants, added up by hand: line and unit code -> value in each state.
#: ``4`` is barrels per calendar day, ``5`` barrels per stream day, ``6`` MMcf/d, ``S`` short tons per day and ``C`` a count.
PUBLISHED = {
    ("8O0", "C"): {"NJ": 1, "KS": 1, "TX": 3, "UT": 1, "WA": 1},
    ("8OO", "C"): {"NJ": 0, "KS": 1, "TX": 3, "UT": 1, "WA": 1},
    ("8OI", "C"): {"NJ": 1, "KS": 0, "TX": 0, "UT": 0, "WA": 0},
    ("8D0", "4"): {"NJ": 30_000, "KS": 20_000, "TX": 160_000, "UT": 15_000, "WA": 25_000},
    ("8DO", "4"): {"NJ": 0, "KS": 20_000, "TX": 145_000, "UT": 15_000, "WA": 25_000},
    ("8DI", "4"): {"NJ": 30_000, "KS": 0, "TX": 15_000, "UT": 0, "WA": 0},
    ("8D0", "5"): {"NJ": 33_000, "KS": 22_000, "TX": 176_000, "UT": 16_500, "WA": 27_500},
    ("8DO", "5"): {"NJ": 0, "KS": 22_000, "TX": 159_500, "UT": 16_500, "WA": 27_500},
    ("8DI", "5"): {"NJ": 33_000, "KS": 0, "TX": 16_500, "UT": 0, "WA": 0},
    ("8CCF", "5"): {"TX": 40_000}, ("8CR0", "5"): {"TX": 28_000}, ("8PH", "6"): {"TX": 50}, ("8PS", "S"): {"TX": 200},
}
PADD_AREA = {"NJ": "R10", "KS": "R20", "TX": "R30", "UT": "R40", "WA": "R50"}
#: BARREL's monthly operable capacity for the same plants, in kb/d.
MONTHLY = {"US": 250, "P1": 30, "P2": 20, "P3": 160, "P4": 15, "P5": 25, "RD_EC": 30, "RD_2C": 20, "RD_3B": 160}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def report(year: str = "26") -> pd.DataFrame:
    """The invented plants in the layout of EIA's workbook, where every label is text."""
    return pd.DataFrame([
        {"CORPORATION": owner, "SURVEY": "820", "PERIOD": year, "COMPANY_NAME": company, "RDIST_LABEL": district, "STATE_NAME": state,
         "SITE": site, "PADD": padd, "PRODUCT": product, "SUPPLY": supply, "QUANTITY": quantity}
        for (owner, company, site, state, padd, district), lines in PLANTS.values() for product, supply, quantity in lines])


def workbook(rows: pd.DataFrame) -> bytes:
    out = io.BytesIO()
    rows.to_excel(out, index=False)
    return out.getvalue()


def location_rows() -> pd.DataFrame:
    """A location list for the invented plants, as text, the way the CSV file holds it."""
    return pd.DataFrame([
        {"refinery_id": plant, "name": plant.title(), "company": company, "site": site, "state": POSTAL[state], "operator": company.title(),
         "site_name": site.title(), "lat": str(POSITIONS[plant][0]), "lon": str(POSITIONS[plant][1]), "location_basis": "atlas",
         "source_publisher": "Test", "source_url": "https://example.test/", "source_record": "row 1"}
        for plant, ((_, company, site, state, *_), _) in PLANTS.items()])


def capacities(**values: float) -> pd.DataFrame:
    """The units of one plant, in the columns that the complexity index needs."""
    return pd.DataFrame([{"refinery_id": "plant", "unit_id": unit, "value": value, "unit": R.OWN_UNIT.get(unit, "b/sd"), "year_basis": "current"}
                         for unit, value in values.items()])


def results(ctx: IngestContext) -> dict[str, bool]:
    return {c["name"]: c["ok"] for c in ctx.build.report["checks"]}


def assert_units_are_never_mixed(units: pd.DataFrame) -> None:
    own = {"HYDROGEN": {"MMcf/d"}, "SULFUR": {"st/d"}}
    for unit_id, found in units.groupby("unit_id").unit.unique().items():
        assert set(found) <= own.get(unit_id, {"b/cd", "b/sd"}), unit_id
    assert (units.groupby("unit_id").basis.nunique() == 1).all()
    assert not units.duplicated(["refinery_id", "source_label", "unit", "year_basis"]).any()


@pytest.fixture
def read(tmp_path):
    """Save rows as a workbook and read it back with the connector."""

    def make(rows: pd.DataFrame | None = None) -> pd.DataFrame:
        path = tmp_path / "refcap26.xlsx"
        path.write_bytes(workbook(report() if rows is None else rows))
        table, year = R.read_report(path)
        assert year == 2026
        return table

    return make


@pytest.fixture
def places(tmp_path) -> pd.DataFrame:
    path = tmp_path / R.LOCATIONS
    location_rows().to_csv(path, index=False)
    return R.load_locations(path)


@pytest.fixture
def tables(read, places):
    def make(rows: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
        plants, units = R.build_tables(read(rows), 2026, RELEASED, places, {"ALPHA CORP": "Alpha Corp"}, FACTORS)
        return plants.set_index("refinery_id"), units

    return make


@pytest.fixture
def raw_store(tmp_path):
    """A file store whose web requests are answered by ``reply``."""

    def make(reply) -> RawStore:
        settings = Settings(data_dir=tmp_path, host="127.0.0.1", port=0, eia_api_key=None, offline=False)
        return RawStore(settings, httpx.Client(transport=httpx.MockTransport(reply)))

    return make


def only_2026(content: bytes):
    """A web server that has the report for 2026 and nothing else."""
    return lambda request: httpx.Response(200, content=content) if request.url.path.endswith("/refcap26.xlsx") else httpx.Response(404)


# ---------------------------------------------------------------------------
# Reading the workbook
# ---------------------------------------------------------------------------
def test_each_line_keeps_its_basis_unit_and_year(read):
    alpha = read().query("company == 'ALPHA REFINING CO'").set_index(["source_label", "unit", "year_basis"])
    expected = {
        ("TOTAL OPERABLE CAPACITY", "b/cd", "current"): ("CDU", "charge", 100_000),
        ("TOTAL OPERABLE CAPACITY", "b/sd", "current"): ("CDU", "charge", 110_000),
        ("TOTAL OPER CAP (PROJECTED, NEXT YEAR)", "b/sd", "next"): ("CDU", "charge", 110_000),
        ("CAT CRACKING: FRESH FEED", "b/cd", "current"): ("FCC", "charge", 38_000),
        ("CAT CRACKING: FRESH FEED", "b/sd", "current"): ("FCC", "charge", 40_000),
        ("CAT CRACKING: FRESH FEED", "b/sd", "next"): ("FCC", "charge", 41_000),
        ("ALKYLATES", "b/sd", "current"): ("ALKY", "production", 9_000),
        ("HYDROGEN (MMCFD)", "MMcf/d", "current"): ("HYDROGEN", "production", 50),
        ("SULFUR (SHORT TONS/DAY)", "st/d", "next"): ("SULFUR", "production", 220),
    }
    assert {key: tuple(alpha.loc[key, ["unit_id", "basis", "value"]]) for key in expected} == expected


def test_places_use_barrels_own_codes(read):
    found = read().drop_duplicates("company").set_index("site")[["state", "padd", "district"]]
    assert found.loc["QUIET RIVER"].tolist() == ["NJ", "P1", "RD_EC"]
    assert found.loc["BASIN"].tolist() == ["UT", "P4", "P4"]        # PADD 4 is one refining district


def test_eias_typing_error_makes_no_difference(read):
    """One label in the 2026 workbook says 'steam day'. A corrected workbook must read the same."""
    rows = report()
    fixed = rows.assign(SUPPLY=rows.SUPPLY.str.replace("steam day", "stream day"))
    assert (rows.SUPPLY != fixed.SUPPLY).any()
    pd.testing.assert_frame_equal(read(rows), read(fixed))


@pytest.mark.parametrize("column, value", [
    ("PRODUCT", "SUPERCRITICAL CRACKING"), ("SUPPLY", "Storage Capacity (barrels)"), ("STATE_NAME", "Texarkana"), ("RDIST_LABEL", "Texas Hill Country")])
def test_an_unknown_word_stops_the_stage(read, column, value):
    """It could be a new kind of unit or a new unit of measure. Guessing would put a wrong number on a named plant."""
    rows = report()
    rows.loc[0, column] = value
    with pytest.raises(ValueError, match=f"{column}.*{re.escape(value)}"):
        read(rows)


@pytest.mark.parametrize("damage, message", [
    (lambda r: r.drop(columns="PADD"), "no column PADD"),
    (lambda r: r.assign(SURVEY="810"), "survey 820"),
    (lambda r: r.assign(PERIOD=["25", *r.PERIOD[1:]]), "one year"),
    (lambda r: r.assign(QUANTITY=[None, *r.QUANTITY[1:]]), "empty cells in value"),
    (lambda r: r.assign(QUANTITY=[-1, *r.QUANTITY[1:]]), "negative"),
    (lambda r: pd.concat([r, r[:1]]), "appear twice.*ALPHA REFINING CO"),
    (lambda r: r.assign(CORPORATION=["OTHER CORP", *r.CORPORATION[1:]]), "more than one owner.*ALPHA REFINING CO"),
    (lambda r: r.assign(PADD=r.PADD.replace("4", "5")), "do not agree.*ZETA CO"),
])
def test_a_damaged_workbook_stops_the_stage(read, damage, message):
    with pytest.raises(ValueError, match=message):
        read(damage(report()))


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def test_operating_partly_idle_and_idle_plants_are_told_apart(tables):
    plants, _ = tables()
    crude_columns = ["cdu_operable_bcd", "cdu_operating_bcd", "cdu_idle_bcd", "cdu_bsd"]
    assert plants.loc["port-town-beta-tx", crude_columns].tolist() == [60_000, 45_000, 15_000, 66_000]
    assert plants.loc["quiet-river-nj", crude_columns].tolist() == [30_000, 0, 30_000, 33_000]
    labels = plants.operating_classification.to_dict()
    assert labels.pop("port-town-beta-tx") == "partly idle" and labels.pop("quiet-river-nj") == "idle"
    assert set(labels.values()) == {"operating"}


def test_operating_and_idle_capacity_must_add_up(tables):
    rows = report()
    rows.loc[(rows.PRODUCT == "IDLE CAPACITY") & (rows.COMPANY_NAME == "BETA OIL LLC"), "QUANTITY"] = 1
    with pytest.raises(ValueError, match="do not add up for port-town-beta-tx"):
        tables(rows)


def test_shares_add_up_to_one(tables):
    plants, _ = tables()
    assert plants.groupby("padd").padd_share.sum().to_dict() == pytest.approx(dict.fromkeys(PADDS, 1))
    assert plants.us_share.sum() == pytest.approx(1)
    alpha = plants.loc["port-town-alpha-tx"]
    assert (alpha.padd_share, alpha.us_share) == pytest.approx((100 / 160, 100 / 250))


def test_a_plant_that_distils_no_crude_is_listed_without_a_share_or_an_index(tables):
    splitter = tables()[0].loc["split-city-tx"]
    assert not splitter.has_cdu and splitter.cdu_operable_bcd == 0 and splitter.us_share == 0
    assert splitter.has_reformer and splitter.reformer_bsd == 8_000
    assert np.isnan(splitter.complexity_index) and splitter.complexity_basis.startswith("UNAVAILABLE")


def test_units_of_measure_are_never_mixed(tables):
    plants, units = tables()
    assert_units_are_never_mixed(units)
    alpha = plants.loc["port-town-alpha-tx"]
    assert alpha.fcc_bsd == 40_000              # not the calendar-day line, not recycled feed, not next year
    assert alpha.reformer_bsd == 20_000         # high and low pressure together
    assert alpha.isomerization_bsd == 5_000
    assert alpha.hydrotreater_bsd == 40_000
    assert (alpha.hydrogen_mmcfd, alpha.sulfur_std) == (50, 200)


def test_operating_and_idle_capacity_are_not_listed_as_units(tables):
    """They are parts of operable capacity. As units of their own they would count crude capacity twice."""
    _, units = tables()
    assert set(units.unit_id) <= set(R.UNITS)
    beta = units[(units.refinery_id == "port-town-beta-tx") & (units.unit_id == "CDU")]
    assert beta[["value", "unit", "year_basis"]].values.tolist() == [[66_000, "b/sd", "next"], [60_000, "b/cd", "current"], [66_000, "b/sd", "current"]]


def test_two_companies_in_one_town_stay_apart(tables):
    town = tables()[0].query("site == 'Port Town'")
    assert town.index.tolist() == ["port-town-alpha-tx", "port-town-beta-tx"]
    assert not town.duplicated(["lat", "lon"]).any()


def test_a_plant_without_a_position_stops_the_stage_and_is_named(read, places):
    with pytest.raises(ValueError, match="1 of the plants.*BETA OIL LLC at PORT TOWN, TX"):
        R.build_tables(read(), 2026, RELEASED, places[places.refinery_id != "port-town-beta-tx"], {}, FACTORS)


def test_an_owner_without_a_tidy_name_keeps_eias_text(tables):
    plants, _ = tables()
    assert plants.parent["port-town-alpha-tx"] == "Alpha Corp"
    assert plants.parent["port-town-beta-tx"] == "BETA GROUP"


def test_every_row_says_which_day_it_describes_and_when_it_was_published(tables):
    plants, _ = tables()
    assert set(plants.capacity_date) == {pd.Timestamp("2026-01-01")}
    assert set(plants.released) == {pd.Timestamp("2026-06-26")}


# ---------------------------------------------------------------------------
# Positions
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("change, message", [
    ({"lat": ""}, "missing for port-town-alpha-tx"),
    ({"source_record": ""}, "missing for port-town-alpha-tx"),
    ({"location_basis": "guess"}, "missing for port-town-alpha-tx"),
    ({"lat": "41.9"}, "outside the state for port-town-alpha-tx"),
    ({"lon": "94.9"}, "outside the state for port-town-alpha-tx"),        # a lost minus sign
    ({"state": "ZZ"}, "'ZZ'"),
    ({"refinery_id": "port-town-beta-tx"}, "the same refinery_id"),
    ({"company": "BETA OIL LLC"}, "the same company and site and state"),
    ({"lat": "29.51", "lon": "-94.92"}, "the same lat and lon"),
])
def test_a_bad_row_in_the_location_list_is_refused(tmp_path, change, message):
    rows = location_rows()
    rows.loc[0, list(change)] = list(change.values())
    rows.to_csv(tmp_path / R.LOCATIONS, index=False)
    with pytest.raises(ValueError, match=message):
        R.load_locations(tmp_path / R.LOCATIONS)


def test_a_missing_position_is_not_inside_any_state():
    assert R.in_state(pd.DataFrame({"state": ["TX", "TX"], "lat": [29.5, None], "lon": [-94.9, None]})).tolist() == [True, False]


# ---------------------------------------------------------------------------
# Complexity
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("example", FACTORS["worked_examples"], ids=lambda e: e["refinery"])
def test_the_index_repeats_the_worked_examples_of_the_paper(example):
    """The paper gives thousand barrels per day, but MMcf/d for hydrogen. EIA does not report every unit that it counts."""
    capacity = example["capacity"]
    index = R.complexity(capacities(**{u: v if u == "HYDROGEN" else v * 1000 for u, v in capacity.items()}), FACTORS).complexity_index.item()
    not_reported = sum(u["capacity"] * u["factor"] for u in example.get("other", {}).values()) / capacity["CDU"]
    assert index + not_reported == pytest.approx(example["index"], abs=0.05)


def test_a_plant_that_only_distils_scores_one():
    assert R.complexity(capacities(CDU=50_000), FACTORS).complexity_index.item() == 1


def test_units_without_a_factor_are_named_and_not_scored():
    out = R.complexity(capacities(CDU=100_000, SDA=10_000, SULFUR=500, PETCOKE=5_000, FCC_RECYCLE=1_000), FACTORS).loc["plant"]
    assert out.complexity_index == 1
    assert out.complexity_unscored == "SDA, SULFUR"             # coke and recycled feed are counted through other units
    assert out.complexity_basis.startswith("ESTIMATED")


def test_calendar_days_and_next_year_do_not_enter_the_index():
    units = capacities(CDU=100_000, FCC=50_000)
    extra = units.assign(value=99_000, unit="b/cd"), units.assign(value=99_000, year_basis="next")
    pd.testing.assert_frame_equal(R.complexity(pd.concat([units, *extra]), FACTORS), R.complexity(units, FACTORS))


def test_a_unit_that_the_factor_file_does_not_mention_stops_the_stage():
    factors = {**FACTORS, "no_factor": {"SULFUR": "no published factor"}}
    with pytest.raises(ValueError, match="neither a factor nor a reason for SDA"):
        R.complexity(capacities(CDU=100_000, SDA=10_000), factors)


def test_a_factor_is_used_only_with_its_own_unit_of_measure():
    with pytest.raises(ValueError, match="another unit of measure for HYDROGEN"):
        R.complexity(capacities(CDU=100_000, HYDROGEN=50).assign(unit="b/sd"), FACTORS)


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("today, years", [
    (date(2026, 1, 5), [2026]), (date(2026, 12, 29), [2026]), (date(2027, 5, 31), [2026]), (date(2027, 6, 1), [2027, 2026]), (date(2028, 3, 1), [2027, 2026])])
def test_the_newest_report_is_tried_first(today, years):
    assert list(R.report_years(today)) == years


@pytest.mark.parametrize("answer", [lambda: httpx.Response(404), lambda: httpx.Response(200, text="<!DOCTYPE html><title>Page not found</title>")], ids=["404", "web page"])
def test_the_old_report_stays_in_use_until_the_new_one_is_out(raw_store, caplog, answer):
    """EIA publishes in summer. Until then, each refresh from June asks for a report that is not out, and that is no failure."""
    offered = only_2026(workbook(report()))
    f, year = R.fetch_report(raw_store(lambda request: answer() if request.url.path.endswith("/refcap27.xlsx") else offered(request)), date(2027, 6, 10))
    assert year == 2026 and f.url == "https://www.eia.gov/petroleum/refinerycapacity/refcap26.xlsx"
    assert not f.stale and "Refresh failed" not in caplog.text


@pytest.mark.parametrize("content", [lambda: b"<html>We cannot find that page</html>", lambda: workbook(report(year="25"))], ids=["web page", "another year"])
def test_only_the_right_workbook_is_accepted(raw_store, content):
    with pytest.raises(SourceUnavailable):
        R.fetch_report(raw_store(only_2026(content())), date(2026, 12, 29))


# ---------------------------------------------------------------------------
# The whole stage, with its checks
# ---------------------------------------------------------------------------
@pytest.fixture
def context(tmp_path, raw_store):
    """Everything the stage needs, in a temporary folder: the workbook, EIA's published totals and BARREL's monthly series."""

    def make(rows: pd.DataFrame | None = None, published: dict = PUBLISHED, march: dict | None = None, monthly: dict = MONTHLY) -> IngestContext:
        raw = raw_store(only_2026(workbook(report() if rows is None else rows)))
        reference, bulk, folder = raw.settings.reference_dir, raw.settings.raw_dir / "eia_bulk", tmp_path / "build"
        for path in (reference, bulk, folder):
            path.mkdir(parents=True)
        location_rows().to_csv(reference / R.LOCATIONS, index=False)
        pd.DataFrame([{"corporation": owner, "parent": owner.title()} for (owner, *_), _ in PLANTS.values()]).to_csv(reference / R.PARENTS, index=False)
        ratings = {"port-town-alpha-tx": 9.0, "port-town-beta-tx": 1.5, "plains-ks": 1.0}
        comparison = {"ratings": {plant: {"rating": rating} for plant, rating in ratings.items()}}
        (reference / R.FACTORS).write_text(json.dumps({**FACTORS, "comparison": comparison}), encoding="utf-8")

        lines = []
        for (code, unit), by_state in published.items():
            areas = {**{f"S{s}": n for s, n in by_state.items()}, **{PADD_AREA[s]: n for s, n in by_state.items()}, "NUS": sum(by_state.values())}
            lines += [json.dumps({"series_id": f"PET.8_NA_{code}_{area}_{unit}.A", "f": "A", "data": [["2026", n], ["2025", 7]]}, separators=(",", ":"))
                      for area, n in areas.items()]
        with zipfile.ZipFile(bulk / "PET.zip", "w") as z:
            z.writestr("PET.txt", "\n".join(lines))

        months = {"2026-01-31": monthly, "2026-02-28": monthly, "2026-03-31": {**monthly, **(march or {})}}
        other_series = {"key": "M.stocks_end.DISTILLATE.US", "period": pd.Timestamp("2026-01-31"), "value": 120.0}
        pd.DataFrame([other_series, *({"key": f"M.capacity_operable.CRUDE.{region}", "period": pd.Timestamp(month), "value": float(n)}
                                      for month, values in months.items() for region, n in values.items())]).to_parquet(folder / "obs.parquet")
        return IngestContext(raw.settings, raw, DatasetBuild(folder, "test"), CuratedStore(raw.settings))

    return make


def test_the_stage_writes_both_tables_and_agrees_with_eia(context):
    ctx = context()
    R.ingest(ctx)
    assert [name for name, ok in results(ctx).items() if not ok] == []
    details = {c["name"]: c["detail"] for c in ctx.build.report["checks"]}
    assert details["refinery count matches EIA's published count"].startswith("7 refineries on 1 January 2026: 6 operating and 1 idle")
    assert details["refinery crude capacity matches EIA's published total"].startswith("250,000 barrels per calendar day and 275,000 per stream day")
    assert "P3 160.0 against 160 kb/d (+0.00%)" in details["refinery capacity by PADD matches January's monthly data"]
    plants, units = (pd.read_parquet(ctx.build.folder / f"{name}.parquet") for name in ("refineries", "refinery_units"))
    assert len(plants) == plants.refinery_id.nunique() == 7
    assert set(units.refinery_id) == set(plants.refinery_id)
    assert ctx.build.report["sources"].keys() == {"eia_refcap/refcap26.xlsx"}


def test_a_plant_that_is_missing_from_the_workbook_blocks_the_new_tables(context):
    rows = report()
    ctx = context(rows[rows.SITE != "PLAINS"])
    R.ingest(ctx)
    assert {c["name"] for c in ctx.build.failures} == {"refinery count matches EIA's published count", "refinery crude capacity matches EIA's published total"}
    assert not results(ctx)["every plant in the location list is in the report"]


def test_a_wrong_unit_capacity_is_reported(context):
    rows = report()
    rows.loc[rows.PRODUCT == "CAT CRACKING: FRESH FEED", "QUANTITY"] += 1
    ctx = context(rows)
    R.ingest(ctx)
    check = next(c for c in ctx.build.report["checks"] if c["name"] == "refinery units match EIA's published totals")
    assert not check["ok"] and "8CCF NUS 5: 40,001 against 40,000" in check["detail"]


def test_totals_that_eia_does_not_publish_cannot_pass_as_equal(context):
    """If EIA renamed its series, a comparison of nothing with nothing must not count as agreement."""
    ctx = context(published={key: value for key, value in PUBLISHED.items() if key != ("8O0", "C")})
    R.ingest(ctx)
    assert "refinery count matches EIA's published count" in {c["name"] for c in ctx.build.failures}


def test_a_plant_that_closes_after_the_report_gives_a_warning(context):
    ctx = context(march={"P5": 10, "US": 235})
    R.ingest(ctx)
    check = next(c for c in ctx.build.report["checks"] if c["name"] == "refinery list still matches the latest monthly capacity")
    assert not check["ok"] and not check["critical"]
    assert "By March 2026 operable capacity had changed by -15 kb/d in P5." in check["detail"]
    assert not ctx.build.failures


def test_a_gap_from_the_january_series_gives_a_warning(context):
    ctx = context(monthly={**MONTHLY, "P3": 150})
    R.ingest(ctx)
    check = next(c for c in ctx.build.report["checks"] if c["name"] == "refinery capacity by PADD matches January's monthly data")
    assert not check["ok"] and "P3 160.0 against 150 kb/d (+6.67%)" in check["detail"]


def test_missing_monthly_data_gives_a_warning_and_not_a_crash(context):
    ctx = context(monthly={})
    R.ingest(ctx)
    assert not results(ctx)["refinery capacity by PADD matches January's monthly data"]
    assert not ctx.build.failures and "refineries" in ctx.build.report["tables"]


def test_a_new_plant_without_a_position_leaves_nothing_half_written(context):
    ctx = context(pd.concat([report(), report().query("SITE == 'PLAINS'").assign(SITE="NEW TOWN")]))
    with pytest.raises(ValueError, match="EPSILON CO at NEW TOWN, KS"):
        R.ingest(ctx)
    assert ctx.build.report["tables"] == {}


# ---------------------------------------------------------------------------
# The real reference files, and the tool that maintains them
# ---------------------------------------------------------------------------
def test_the_location_list_has_evidence_for_every_plant():
    places = R.load_locations(REFERENCE / R.LOCATIONS)      # refuses duplicates, empty cells and points outside the state
    assert places.refinery_id.str.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)+").all()
    assert (places.refinery_id.str[-2:] == places.state.str.lower()).all()
    assert places.source_url.str.startswith("https://").all()
    by_hand = places.location_basis == "manual"
    assert (places.note[by_hand] != "").all(), "a point placed by hand must say why"
    assert (places.eia_site_id[~by_hand] != "").all()
    assert not places[["lat", "lon"]].round(3).duplicated().any(), "two plants less than about 100 metres apart"


def test_tidy_owner_names_change_the_spelling_and_not_the_owner():
    owners = pd.read_csv(REFERENCE / R.PARENTS, dtype=str)
    assert owners.corporation.is_unique and owners.notna().all(axis=None)
    capitals = owners[owners.basis == "capitals"]
    assert (capitals.corporation == capitals.parent.str.upper()).all()
    assert set(owners.basis) == {"capitals", "abbreviation", "report_table_5"}
    assert owners.source_url.str.startswith("https://www.eia.gov/petroleum/refinerycapacity/").all()


def test_every_unit_has_a_factor_or_a_reason_and_the_factors_are_cited():
    assert sorted([*FACTORS["factors"], *FACTORS["no_factor"], *FACTORS["counted_elsewhere"]]) == sorted(R.UNITS)
    assert FACTORS["classification"] == "ESTIMATED"
    assert FACTORS["source"]["url"].startswith("https://")
    assert all(f["factor"] > 0 and f["unit"] == R.OWN_UNIT.get(unit, "b/sd") for unit, f in FACTORS["factors"].items())


def test_the_connector_covers_every_state_and_unit():
    assert set(R.STATE_BOXES) == set(STATE_TO_PADD)
    assert {unit for unit, _ in R.LABELS.values()} - {"CDU_OPERATING", "CDU_IDLE"} == set(R.UNITS)
    assert {unit for _, units in R.SUMMARY.values() for unit in units} <= set(R.UNITS)


@pytest.fixture
def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(PROJECT_ROOT / "tools"))
    import match_refineries

    return match_refineries


def test_the_tool_never_moves_a_point_that_was_placed_by_hand(tool):
    rows = location_rows()[:2].assign(source_title="", source_date="", accessed="2026-12-29", eia_site_id=["1", "2"], epa_ghgrp_id="", check_source="", check_km="")
    rows.loc[1, "location_basis"] = "manual"
    layer = pd.DataFrame({"lat": [29.6, 29.7], "lon": [-94.8, -94.7]}, index=[1, 2])
    after = tool.refresh(rows, layer, pd.DataFrame(), date(2027, 7, 1))
    assert after.loc[0, ["lat", "lon", "accessed"]].tolist() == ["29.6", "-94.8", "2027-07-01"]
    pd.testing.assert_series_equal(after.loc[1], rows.loc[1])


def test_the_tool_recognises_a_plant_with_a_new_name(tool):
    renamed = pd.Series({"company": "ALPHA ENERGY LLC", "site": "PORT TOWN", "state": "TX"})
    same_name_elsewhere = location_rows()[:1].assign(refinery_id="port-town-alpha-ca", state="CA")
    found = tool.candidates(renamed, pd.concat([same_name_elsewhere, location_rows()]))
    assert found.refinery_id.tolist() == ["port-town-alpha-tx", "port-town-beta-tx"]        # the best match first, and only this state


# ---------------------------------------------------------------------------
# The published tables
# ---------------------------------------------------------------------------
#: EIA's own count and total for each report: plants, idle plants and barrels per calendar day.
EIA_SAYS = {2026: (130, 2, 18_160_493)}


@pytest.fixture(scope="module")
def published(repo) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not repo.store.has("refineries", repo.version):
        pytest.skip("The refinery stage has not run yet.")
    return repo.table("refineries"), repo.table("refinery_units")


@pytest.mark.data
def test_every_us_refinery_is_published(published):
    plants, units = published
    year = plants.capacity_date.dt.year.unique().item()
    if year in EIA_SAYS:
        assert (len(plants), (plants.operating_classification == "idle").sum(), plants.cdu_operable_bcd.sum()) == EIA_SAYS[year]
    assert plants.refinery_id.is_unique and plants.name.is_unique
    assert set(plants.refinery_id) == set(units.refinery_id)
    assert (plants.cdu_operating_bcd + plants.cdu_idle_bcd == plants.cdu_operable_bcd).all()
    assert (plants.cdu_bsd >= plants.cdu_operable_bcd).all()


@pytest.mark.data
def test_every_published_plant_has_a_position_inside_its_state(published):
    plants, _ = published
    assert R.in_state(plants).all()
    assert not plants.duplicated(["lat", "lon"]).any()
    assert plants.location_basis.isin(R.LOCATION_BASES).all()


@pytest.mark.data
def test_published_shares_add_up_to_one(published):
    plants, _ = published
    assert plants.groupby("padd").padd_share.sum().to_dict() == pytest.approx(dict.fromkeys(PADDS, 1))
    assert plants.us_share.sum() == pytest.approx(1)


@pytest.mark.data
def test_published_units_agree_with_the_plant_columns(published):
    plants, units = published
    assert_units_are_never_mixed(units)
    now = units[units.year_basis == "current"]
    for name, (suffix, unit_ids) in R.SUMMARY.items():
        rows = now[now.unit_id.isin(unit_ids) & (now.unit == R.COLUMN_UNIT[suffix])]
        column = plants.set_index("refinery_id")[f"{name}_{suffix}"]
        assert rows.groupby("refinery_id").value.sum().reindex(column.index, fill_value=0).equals(column), name
        assert (plants[f"has_{name}"] == (plants[f"{name}_{suffix}"] > 0)).all(), name


@pytest.mark.data
def test_one_plant_repeats_eias_printed_report(published):
    """Citgo Lake Charles in table 3 of the printed 2026 report, which EIA prepares separately from the workbook."""
    plants, units = published
    if plants.capacity_date.dt.year.iloc[0] != 2026:
        pytest.skip("These figures are from the 2026 report.")
    now = units[(units.refinery_id == "lake-charles-citgo-la") & (units.year_basis == "current")].groupby(["unit_id", "unit"]).value.sum()
    printed = {("CDU", "b/cd"): 471_200, ("CDU", "b/sd"): 496_000, ("VDU", "b/sd"): 241_000, ("COKER", "b/sd"): 110_000, ("FCC", "b/sd"): 148_000,
               ("FCC_RECYCLE", "b/sd"): 3_000, ("HCU", "b/sd"): 51_200, ("HDT_NAPHTHA", "b/sd"): 135_000, ("HDT_GASOLINE", "b/sd"): 85_400,
               ("HDT_KEROSENE", "b/sd"): 70_300, ("HDT_DISTILLATE", "b/sd"): 103_000}
    assert {key: now[key] for key in printed} == printed


@pytest.mark.data
def test_complexity_is_plausible_and_marked_as_an_estimate(published):
    plants, _ = published
    with_crude = plants[plants.has_cdu]
    assert with_crude.complexity_index.between(1, 20).all()
    assert with_crude.complexity_basis.str.startswith("ESTIMATED").all()
    assert plants[~plants.has_cdu].complexity_index.isna().all()
