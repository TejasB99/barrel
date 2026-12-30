"""Degree days: right weights, right weeks, right normals, and nothing known too early."""

from __future__ import annotations

import calendar
import json
import re
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT, Settings, get_settings
from barrel.connectors import weather
from barrel.connectors.weather import (build_table, by_calendar_month, compare_with_ncei, daily_normals, degree_days_known_at, for_warmer_values,
                                       in_normal_years, load_weights, monthly_means, newest_edition, parse_ncei, parse_table, parse_weekly_report,
                                       regional_means, stuck_states, week_ending)
from barrel.core.calendar import release_for
from barrel.core.taxonomy import STATE_TO_PADD
from barrel.ingest.build import IngestContext
from barrel.store.curated import CuratedStore, DatasetBuild
from barrel.store.raw import RawStore, SourceUnavailable

WEIGHTS_FILE = PROJECT_ROOT / "data" / "reference" / "padd_weather_weights.json"
WEIGHTS_DOC = json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))
WEIGHTS = load_weights(WEIGHTS_DOC)
STATES = sorted(WEIGHTS["US"].index)


# --- reading CPC files ------------------------------------------------------------

def cpc_file(kind: str, days: pd.DatetimeIndex, cells, issued: date | None = None) -> bytes:
    """Text in CPC's own layout. ``cells`` is one value for all, or {state: list of values}."""
    title = f"Product: Daily {kind} Degree Days" + (f" Forecast Based on NDFD Data Issued 0000UTC {issued:%Y%m%d}" if issued else "")
    header = "|".join(["Region", *days.strftime("%Y%m%d"), *(["Total"] if issued else [])])
    rows = {s: [cells] * len(days) for s in STATES} if not isinstance(cells, dict) else cells
    body = [f"{state}|{'|'.join(map(str, values))}" + ("|999" if issued else "") for state, values in rows.items()]
    return "\n".join([title, "Regions: CPC::Regions::StatesCONUS", "Weights: Population", header, *body]).encode()


def test_missing_codes_never_become_zero():
    days = pd.date_range("2024-01-01", periods=6)
    table, _ = parse_table(cpc_file("Heating", days, {"TX": [0, -9999, 9999, "", "M", 12]}), "Heating")
    assert table["TX"].isna().tolist() == [False, True, True, True, True, False]
    assert table["TX"].iloc[0] == 0, "a real zero stays a zero"


def test_the_forecast_total_is_not_read_as_a_day():
    days = pd.date_range("2026-12-29", periods=7)
    table, issued = parse_table(cpc_file("Cooling", days, 1, issued=date(2026, 12, 29)), "Cooling")
    assert table.index.equals(days) and table.shape == (7, 48)
    assert issued == date(2026, 12, 29)


@pytest.mark.parametrize("data", [
    b"<html>Service unavailable</html>",
    cpc_file("Cooling", pd.date_range("2024-01-01", periods=2), 1),
    cpc_file("Heating", pd.date_range("2024-01-01", periods=2), 1).replace(b"Population", b"UtilityGas"),
    cpc_file("Heating", pd.date_range("2024-01-01", periods=3), {"TX": [1, 2, 3], "LA": [1, 2]}),
    cpc_file("Heating", pd.DatetimeIndex(["2024-01-01", "2024-01-01"]), 1),
])
def test_other_files_are_refused(data):
    with pytest.raises(ValueError):
        parse_table(data, "Heating")


# --- reading NCEI files -----------------------------------------------------------

def ncei_file(measure: str, value: float, last: str, odd: dict[str, float] | None = None) -> bytes:
    """Text in NCEI's own layout, with ``value`` degree days a day up to the month ``last``. ``odd`` changes single months."""
    lines = []
    for number in (*range(1, 49), 110):         # 110 is the whole country, which BARREL does not use
        for year in range(1990, int(last[:4]) + 1):
            line = f"{number:03d}0{weather.NCEI_KINDS[measure]}{year}"
            for month in range(1, 13):
                name, days = f"{year}-{month:02d}", 28 if month == 2 else calendar.monthrange(year, month)[1]
                line += f"{(odd or {}).get(name, value) * days if name <= last else -9999:6.0f}."
            lines.append(line)
    return "\n".join(lines).encode()


def test_ncei_months_become_daily_means():
    table = parse_ncei(ncei_file("hdd", 10, "2024-11", {"2024-03": 7}), "hdd")
    assert table.shape == (12 * 34 - 1, 48) and set(table.columns) == set(STATES)
    assert (str(table.index[0]), str(table.index[-1])) == ("1991-01", "2024-11"), "the missing-value code for December is not a month"
    assert table.loc["2024-02"].eq(10).all(), "NCEI counts 28 days in February 2024, which had 29"
    assert table.loc["2024-03"].eq(7).all() and table.loc["2024-04"].eq(10).all()


@pytest.mark.parametrize("data", [b"", b"<html>Service unavailable</html>", ncei_file("cdd", 1, "2024-11")])
def test_other_files_are_not_taken_for_ncei(data):
    with pytest.raises(ValueError):
        parse_ncei(data, "hdd")


def test_the_newest_ncei_file_is_chosen():
    names = "climdiv-hddcst-v1.0.0-20261107 climdiv-hddcst-v1.1.0-20261207 climdiv-hdddv-v1.0.0-20270101 climdiv-cddcst-v1.0.0-20261208"
    assert newest_edition(names.encode(), "hdd") == "climdiv-hddcst-v1.1.0-20261207"
    with pytest.raises(ValueError):
        newest_edition(b"<html>Moved</html>", "cdd")


# --- states to regions ------------------------------------------------------------

def test_weights_file_adds_up():
    population = WEIGHTS_DOC["population"]
    assert set(population) == set(STATE_TO_PADD), "every state and the District of Columbia"
    assert sum(population.values()) == 331_449_281, "the 2020 Census count"
    for region, shares in WEIGHTS_DOC["share_of_region"].items():
        assert sum(shares.values()) == pytest.approx(1, abs=0.001)
        assert {s: round(w / WEIGHTS[region].sum(), 4) for s, w in WEIGHTS[region].items()} == pytest.approx(shares, abs=0.0001)


def test_maryland_row_stands_for_the_district_too():
    people = WEIGHTS_DOC["population"]
    assert WEIGHTS["P1B"]["MD"] == people["MD"] + people["DC"]
    assert "DC" not in WEIGHTS["US"].index and len(WEIGHTS["US"]) == 48


def test_a_region_is_weighted_by_people_not_by_states():
    row = pd.DataFrame([{**dict.fromkeys(STATES, 0.0), "NY": 100.0}])
    people = WEIGHTS_DOC["population"]
    share = people["NY"] / sum(people[s] for s in ("NY", "NJ", "PA", "MD", "DE", "DC"))
    assert regional_means(row, WEIGHTS)["P1B"][0] == pytest.approx(100 * share)


def test_a_small_gap_is_filled_by_the_neighbours_and_a_large_one_is_not():
    row = pd.DataFrame([dict.fromkeys(STATES, 10.0)])
    without_vermont = regional_means(row.assign(VT=np.nan), WEIGHTS).iloc[0]
    assert without_vermont["P1A"] == pytest.approx(10), "missing people must not count as zero degree days"
    without_massachusetts = regional_means(row.assign(MA=np.nan), WEIGHTS).iloc[0]
    assert np.isnan(without_massachusetts["P1A"]) and without_massachusetts["US"] == pytest.approx(10)


# --- normals ----------------------------------------------------------------------

def test_normals_use_1991_to_2020_only():
    days = pd.date_range("1991-01-01", "2026-12-31")
    history = pd.DataFrame({"US": np.where(days.year <= 2020, 10.0, 1000.0)}, index=days)
    normals = daily_normals(history)
    assert len(normals) == 366
    assert normals["US"].to_numpy() == pytest.approx(np.full(366, 10.0))


def test_smoothing_keeps_the_annual_total_and_29_february_is_the_midpoint():
    days = pd.date_range("1991-01-01", "2020-12-31")
    rng = np.random.default_rng(7)
    history = pd.DataFrame({"US": 20 + 15 * np.cos(2 * np.pi * days.dayofyear / 365.25) + rng.normal(0, 6, len(days))}, index=days)
    normals = daily_normals(history)["US"]
    plain = history["US"].groupby([days.month, days.day]).mean()
    ordinary = normals.index != (2, 29)
    assert normals[ordinary].sum() == pytest.approx(plain[plain.index != (2, 29)].sum())
    assert normals[2, 29] == pytest.approx((normals[2, 28] + normals[3, 1]) / 2)
    assert abs(normals[12, 31] - normals[1, 1]) < 0.5, "the year has no seam"
    assert normals.diff().abs().max() < 1 < plain.diff().abs().max(), "day-to-day noise is gone"


def test_normals_refuse_a_short_history():
    days = pd.date_range("2005-01-01", "2020-12-31")
    with pytest.raises(ValueError, match="too much is missing"):
        daily_normals(pd.DataFrame({"US": 1.0}, index=days))


# --- weeks and the table ------------------------------------------------------------

def test_an_eia_week_runs_from_saturday_to_friday():
    days = pd.date_range("2026-12-18", "2026-12-26")        # Friday, then a whole week, then Saturday
    assert week_ending(days).strftime("%m-%d").tolist() == ["12-18"] + ["12-25"] * 7 + ["01-01"]


def states_table(first: str, last: str, value: float) -> pd.DataFrame:
    return pd.DataFrame(value, index=pd.date_range(first, last), columns=STATES)


def ordinary(last: str = "2020-12-31") -> dict[str, pd.DataFrame]:
    """The same 20 HDD and 1 CDD in every state on every day since 1991."""
    return {"hdd": states_table("1991-01-01", last, 20.0), "cdd": states_table("1991-01-01", last, 1.0)}


def table_of(observed: dict, ncei: dict | None = None, forecast: dict | None = None, issued: datetime | None = None, warmer: float = 0) -> pd.DataFrame:
    """Build the table. Without its own record, NCEI agrees with CPC in every month."""
    comparison = compare_with_ncei(observed, ncei or {m: monthly_means(t) for m, t in observed.items()}, WEIGHTS)
    known = pd.Series(issued, index=forecast["hdd"].index) if forecast else pd.Series(dtype="datetime64[ns, UTC]")
    return build_table(observed, forecast or {}, known, WEIGHTS, comparison, pd.Series(warmer, index=list(WEIGHTS), dtype=float))


@pytest.fixture(scope="module")
def table() -> pd.DataFrame:
    """Observed to Wednesday 10 March 2021 at 20 HDD a day, then a colder seven-day forecast."""
    observed = ordinary("2021-03-10")
    observed["hdd"].loc["2021-03-01", "CA"] = np.nan        # most of P5's people, and more than 5% of the US
    observed["cdd"].loc["2020-06-10", "VT"] = np.nan        # too few people to matter
    forecast = {"hdd": states_table("2021-03-11", "2021-03-17", 30.0), "cdd": states_table("2021-03-11", "2021-03-17", 0.0)}
    return table_of(observed, forecast=forecast, issued=datetime(2021, 3, 12, 14, tzinfo=timezone.utc))


def pick(table: pd.DataFrame, freq: str, region: str, period: str, basis: str = "observed") -> pd.Series:
    hit = table[(table.freq == freq) & (table.region == region) & (table.period == period) & (table.basis == basis)]
    assert len(hit) == 1
    return hit.iloc[0]


def test_a_whole_week_adds_up_seven_days(table):
    week = pick(table, "W", "P1", "2021-02-26")
    assert (week.hdd, week.cdd, week.hdd_normal, week.days, week.complete) == (140, 7, 140, 7, True)
    assert week.known_at == pick(table, "D", "P1", "2021-02-26").known_at, "a week is public when its Friday is"


def test_part_of_a_week_is_compared_with_the_normal_for_the_same_days(table):
    week = pick(table, "W", "US", "2021-03-12")
    assert (week.days, week.complete) == (5, False)
    assert (week.hdd, week.hdd_normal) == (100, 100), "five normal days are not a warm week"


def test_observed_and_forecast_never_overlap_and_make_a_whole_week_together(table):
    assert not table.duplicated(["freq", "region", "period", "basis"]).any()
    daily = table[table.freq == "D"]
    assert not daily.duplicated(["region", "period"]).any()
    seen, ahead = (pick(table, "W", "P3", "2021-03-12", basis) for basis in ("observed", "forecast"))
    assert seen.days + ahead.days == 7 and seen.hdd + ahead.hdd == 5 * 20 + 2 * 30


def test_a_region_without_data_is_missing_not_zero(table):
    day = pick(table, "D", "P5", "2021-03-01")
    assert np.isnan(day.hdd) and (day.days, day.complete) == (0, False)
    week = pick(table, "W", "P5", "2021-03-05")
    assert (week.hdd, week.hdd_normal, week.days, week.complete) == (120, 120, 6, False)
    assert pick(table, "D", "P1A", "2020-06-10").complete


def test_numbers_are_plain_floats_rounded_to_three_decimals(table):
    for column in weather.MEASURES:
        assert table[column].dtype == "float64"
        assert (table[column].dropna() == table[column].dropna().round(3)).all()
    assert str(table.known_at.dtype) == "datetime64[ns, UTC]" and table.known_at.notna().all()


# --- the same footing for values and normals ------------------------------------------

def test_normals_follow_a_lasting_change_in_cpc_and_the_values_stay_as_published():
    observed = ordinary()
    ncei = {m: monthly_means(t) for m, t in observed.items()}           # NCEI saw no change in the weather
    observed["hdd"].loc["2012-06-01":] += 0.8                           # but CPC's method changed
    days = table_of(observed, ncei).query("freq == 'D' and region == 'US'").set_index("period")
    assert days.complete.all(), "a lasting change is not a wrong month"
    assert days.hdd["2012-05-31"] == 20 and days.hdd["2012-06-01"] == 20.8
    assert days.hdd_normal[:"2012-05-15"].to_numpy() == pytest.approx(20.0, abs=0.02)
    assert days.hdd_normal["2012-06-16":].to_numpy() == pytest.approx(20.8, abs=0.02)
    assert days.cdd_normal.to_numpy() == pytest.approx(1.0)


def normals_of_the_time(last: str = "2020-12-31", seen: str = "2020-12") -> dict[str, pd.DataFrame]:
    """Ordinary weather in which CPC reads 0.4 degrees F colder from June 2012 on. CPC's days end at ``last`` and NCEI's months at ``seen``."""
    observed = {m: t.loc[:last] for m, t in ordinary().items()}
    noise = np.random.default_rng(5).normal(0, 6, 11_000)[: len(observed["hdd"])]
    observed["hdd"] = observed["hdd"].add(noise, axis=0).clip(lower=2)
    ncei = {m: monthly_means(t).loc[:seen] for m, t in observed.items()}
    observed["hdd"].loc["2012-06-01":] += 0.4
    regions = {m: regional_means(t, WEIGHTS) for m, t in observed.items()}
    return weather.normals_then(observed["hdd"].index, regions, compare_with_ncei(observed, ncei, WEIGHTS))


@pytest.mark.parametrize(("last", "seen"), [("2012-07-08", "2012-05"), ("2012-12-31", "2012-11"), ("2015-02-20", "2015-01")])
def test_the_normal_of_the_time_uses_nothing_that_came_out_later(last, seen):
    """Work it out from everything, and again from what was public on one day. No earlier day may differ."""
    whole, then = normals_of_the_time(), normals_of_the_time(last, seen)
    for m in weather.KINDS:
        assert then[m]["US"].loc["1999":].notna().all()
        pd.testing.assert_frame_equal(whole[m].loc[:last], then[m])


def test_the_normal_of_the_time_follows_a_lasting_change_in_cpc_within_a_year():
    normal = normals_of_the_time()["hdd"]["US"]
    away = normal - normal["2011-06-01":"2012-05-31"].mean()
    assert away["2012-06-01":"2012-07-09"].abs().max() < 0.3, "nobody can know of the change before NCEI's first month is out"
    assert away["2013-07-10":"2016"].mean() == pytest.approx(0.4, abs=0.1)
    assert normal[:"1998-12-31"].isna().all(), "too few earlier years"


def test_a_wrong_month_is_left_out_and_does_not_touch_the_normals():
    observed = ordinary()
    ncei = {m: monthly_means(t) for m, t in observed.items()}
    west, plains = list(WEIGHTS["P5"].index), list(WEIGHTS["P4"].index)
    observed["hdd"].loc["2004-12", west] = 33.0                          # missing temperatures stored as 32 degrees F
    observed["hdd"].loc["2012-01", plains] = 22.0                        # too few people to matter for the country
    wrong = compare_with_ncei(observed, ncei, WEIGHTS).wrong.stack()
    assert {(str(month), region) for month, region in wrong.index[wrong]} == {("2004-12", "P5"), ("2004-12", "US"), ("2012-01", "P4")}
    table = table_of(observed, ncei)
    day = pick(table, "D", "P5", "2004-12-10")
    assert np.isnan(day.hdd) and np.isnan(day.cdd) and not day.complete and day.hdd_normal == 20
    assert pick(table, "D", "P2", "2004-12-10").complete and pick(table, "D", "US", "2012-01-10").complete
    assert pick(table, "D", "P5", "2020-12-10").hdd_normal == 20, "33 HDD in 2004 must not raise the normal"


def test_a_forecast_is_compared_with_normals_on_its_own_footing():
    normals = {"hdd": pd.DataFrame({"US": [20.0, 6.0, 0.1]}), "cdd": pd.DataFrame({"US": [0.0, 2.0, 9.9]})}
    moved = for_warmer_values(normals, pd.Series({"US": 1.0}))
    assert moved["hdd"].US.tolist() == pytest.approx([19.0, 5.25, 0.09]) and moved["cdd"].US.tolist() == pytest.approx([0.0, 2.25, 10.89])
    forecast = {"hdd": states_table("2021-01-01", "2021-01-07", 19.0), "cdd": states_table("2021-01-01", "2021-01-07", 1.0)}
    table = table_of(ordinary(), forecast=forecast, issued=datetime(2021, 1, 1, 14, tzinfo=timezone.utc), warmer=1.0)
    seen, ahead = pick(table, "D", "US", "2020-12-31"), pick(table, "D", "US", "2021-01-01", "forecast")
    assert (seen.hdd_normal, seen.cdd_normal) == (20, 1)
    assert (ahead.hdd_normal, ahead.cdd_normal) == pytest.approx((20 - 20 / 21, 1 + 1 / 21), abs=0.001)


def test_forecast_footing_covers_every_region():
    footing = WEIGHTS_DOC["forecast_footing"]
    assert set(footing["degrees_f"]) == set(footing["standard_error_f"]) == set(WEIGHTS)
    assert all(0 < degrees < 2 for degrees in footing["degrees_f"].values())
    assert footing["first_month"] < footing["last_month"]


def test_missing_temperatures_stored_as_freezing_are_noticed():
    days = states_table("2026-10-01", "2026-12-27", 0.0).add(np.arange(88) % 5 + 20, axis=0)      # no value repeats
    assert stuck_states(days) == []
    days.loc["2026-12-01":"2026-12-09", "WA"] = 33.0
    assert stuck_states(days) == [], "nine cold days alike can happen"
    days.loc["2026-12-10", "WA"] = 33.0
    assert stuck_states(days) == ["WA"]
    days["FL"] = 0.0
    assert stuck_states(days) == ["WA"], "no heating for weeks is ordinary in Florida"


# --- when it became public ------------------------------------------------------------

def is_late(day: date) -> bool:
    return any(first <= day <= last for first, last, _ in weather.LATE_RUNS)


def test_no_day_is_public_before_it_is_over():
    for day in pd.date_range("1991-01-01", "2026-12-31"):
        assert degree_days_known_at(day) >= day.tz_localize("UTC") + timedelta(days=2)


def test_a_whole_week_is_normally_public_before_the_eia_report():
    fridays = [f.date() for f in pd.date_range("2000-01-07", "2026-12-25", freq="W-FRI")]
    too_late = [f for f in fridays if not is_late(f) and degree_days_known_at(f) >= release_for("W", f).at]
    assert not too_late


def test_known_late_runs_are_later_than_the_usual_delay():
    for first, last, public in weather.LATE_RUNS:
        assert first <= last and degree_days_known_at(first) == degree_days_known_at(last) == public
        assert public > datetime.combine(last, datetime.min.time(), tzinfo=timezone.utc) + weather.OBSERVED_DELAY
    # CPC's values for the week to 6 November 2026 came out after that week's EIA report. A nowcast could not have used them.
    assert degree_days_known_at(date(2026, 11, 6)) > release_for("W", date(2026, 11, 6)).at


# --- the whole stage, without a network -------------------------------------------------

REPORT = """
          LAST DATE OF DATA COLLECTION PERIOD IS {day}
{rows}
 UNITED STATES     {us:>3}   -3   70     782  -182  -119   -19   -13
              BOTTLED TANK OR LP GAS HOME HEATING CUSTOMER WEIGHTED
 ALABAMA           999   -3   70     782  -182  -119   -19   -13
"""
NAMES = {code: f"State {chr(65 + i // 26)}{chr(65 + i % 26)}" for i, code in enumerate(STATES)}


class FakeNOAA:
    """Answers like the servers of CPC and NCEI on one day, with the same made-up value for each state and day."""

    def __init__(self, today: date, hdd: int = 9, cdd: int = 3):
        self.today, self.value, self.down, self.asked = today, {"Heating": hdd, "Cooling": cdd}, (), []
        self.odd: dict[str, float] = {}         # months for which NCEI has another HDD than CPC

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/htdocs/degree_days/weighted/").removeprefix("/monitoring-content/data/us/")
        self.asked.append(path)
        kind = "Cooling" if "ooling" in path or "cdd" in path else "Heating"
        if any(word in path for word in self.down):
            return httpx.Response(503)
        if path.startswith("climdiv/"):
            edition = (self.today - timedelta(days=7)).replace(day=7)       # out a week after the month before it ended
            if path.endswith("/"):
                return httpx.Response(200, text="".join(f'<a href="climdiv-{m}cst-v1.0.0-{edition:%Y%m%d}">' for m in weather.KINDS))
            last = f"{edition.replace(day=1) - timedelta(days=1):%Y-%m}"
            return httpx.Response(200, content=ncei_file("hdd" if kind == "Heating" else "cdd", self.value[kind], last, self.odd if kind == "Heating" else None))
        if path == "daily_data/regions/StatesCONUS.txt":
            return httpx.Response(200, text="ST|State\n" + "\n".join(f"{c}|{n}" for c, n in NAMES.items()) + "\nWY|Wyoming\n")
        if path.startswith("legacy_files/"):
            rows = "\n".join(f" {n.upper():<16} {7 * self.value[kind]:>4}   -3   70     782  -182  -119   -19   -13" for n in NAMES.values())
            friday = week_ending(pd.DatetimeIndex([self.last_day]))[0] - (timedelta(days=7) if self.last_day.weekday() != 4 else timedelta(0))
            return httpx.Response(200, text=REPORT.format(day=f"{friday:%b %d, %Y}".upper(), rows=rows, us=7 * self.value[kind]))
        if found := re.match(r"daily_data/(\d{4})/", path):
            days = pd.date_range(f"{found[1]}-01-01", min(date(int(found[1]), 12, 31), self.last_day))
            return httpx.Response(200, content=cpc_file(kind, days, self.value[kind])) if len(days) else httpx.Response(404)
        issued = self.today if "/latest/" in path else datetime.strptime(path[21:31], "%Y/%m/%d").date()
        colder = self.value[kind] + (5 if issued == self.today else 1)
        return httpx.Response(200, content=cpc_file(kind, pd.date_range(issued, periods=7), colder, issued), headers={"last-modified": f"{issued:%a, %d %b %Y} 13:37:00 GMT"})

    @property
    def last_day(self) -> date:
        return self.today - timedelta(days=2)


def run_stage(folder: Path, noaa: FakeNOAA) -> tuple[pd.DataFrame, dict[str, dict], dict]:
    """Run the weather stage against fake servers. ``folder`` keeps its downloads from one run to the next."""
    settings = Settings(data_dir=folder, host="127.0.0.1", port=0, eia_api_key=None, offline=False)
    for sub in (settings.reference_dir, folder / "build"):
        sub.mkdir(exist_ok=True)
    footing = WEIGHTS_DOC["forecast_footing"] | {"first_month": "2019-01", "last_month": "2020-11"}      # the fake history ends in 2021
    (settings.reference_dir / WEIGHTS_FILE.name).write_text(json.dumps(WEIGHTS_DOC | {"forecast_footing": footing}), encoding="utf-8")
    build = DatasetBuild(folder / "build", "test")
    raw = RawStore(settings, httpx.Client(transport=httpx.MockTransport(noaa)))
    weather.ingest(IngestContext(settings, raw, build, CuratedStore(settings)), noaa.today)
    return pd.read_parquet(folder / "build" / "degree_days.parquet"), {c["name"]: c for c in build.report["checks"]}, build.report


@pytest.fixture(scope="module")
def new_year(tmp_path_factory):
    """The first run ever, on 2 January. CPC has no file for the new year yet."""
    folder = tmp_path_factory.mktemp("noaa")
    return folder, *run_stage(folder, FakeNOAA(date(2021, 1, 2)))


@pytest.fixture
def folder(new_year, tmp_path) -> Path:
    """A folder that already holds the finished years. Its list of NCEI's files is out of date."""
    shutil.copytree(new_year[0] / "raw", tmp_path / "raw")
    manifest = tmp_path / "raw" / "noaa_ncei" / "_manifest.json"
    files = json.loads(manifest.read_text(encoding="utf-8"))
    files["editions.html"]["checked_at"] = "2021-01-02T12:00:00+00:00"
    manifest.write_text(json.dumps(files), encoding="utf-8")
    return tmp_path


def test_stage_works_before_the_first_file_of_a_new_year(new_year):
    _, table, checks, report = new_year
    assert table[table.basis == "observed"].query("freq == 'D'").period.max() == pd.Timestamp("2020-12-31")
    assert all(c["ok"] for c in checks.values()), checks
    assert len(report["sources"]) == 2 * 30 + 4 + 3 + 3, "each year, two forecast issues, three files from NCEI, and three for the comparison with CPC"


def test_stage_adds_new_days_and_does_not_download_finished_files_again(folder):
    noaa = FakeNOAA(date(2021, 2, 9))
    table, checks, report = run_stage(folder, noaa)
    assert all(c["ok"] for c in checks.values()) and not report["warnings"], checks
    assert {"weather has no unexplained gaps", "degree days are in a believable range", "weekly HDD matches CPC's printed report"} <= set(checks)
    days = table[(table.freq == "D") & (table.region == "US")].set_index("period")
    assert days.basis.value_counts().to_dict() == {"observed": 10_996, "forecast": 8}
    assert days.hdd["2021-02-07":"2021-02-10"].tolist() == pytest.approx([9, 10, 14, 14]), "observed, the day between, then the newest forecast"
    assert days.known_at["2021-02-08"] < days.known_at["2021-02-09"], "the day between comes from the forecast issued that day"
    assert {path for path in noaa.asked if path.startswith("daily_data/2")} == {f"daily_data/2021/StatesCONUS.{k}.txt" for k in ("Heating", "Cooling")}
    assert sum("climdiv" in path for path in noaa.asked) == 3, "NCEI has a new edition since January"
    again = FakeNOAA(date(2021, 2, 9))
    run_stage(folder, again)
    assert not any("climdiv" in path for path in again.asked)


def test_stage_leaves_out_a_wrong_month_and_warns(folder):
    noaa = FakeNOAA(date(2021, 2, 9))
    noaa.odd = {"2020-11": 12}
    table, checks, _ = run_stage(folder, noaa)
    empty = table[(table.freq == "D") & ~table.complete]
    assert set(empty.period.dt.strftime("%Y-%m")) == {"2020-11"} and empty.region.nunique() == 9 and len(empty) == 9 * 30
    warning = checks["no weather month of the last two years is wrong"]
    assert not warning["ok"] and "The US is empty in 2020-11." in warning["detail"]
    assert checks["weather has no unexplained gaps"]["ok"] and not any(c["critical"] for c in checks.values() if not c["ok"])


def test_stage_uses_the_last_ncei_file_when_the_site_is_down(folder):
    noaa = FakeNOAA(date(2021, 2, 9))
    noaa.down = ("climdiv",)
    table, checks, report = run_stage(folder, noaa)
    assert all(c["ok"] for c in checks.values()) and pick(table, "D", "US", "2021-02-07").hdd == 9
    assert report["sources"]["noaa_ncei/editions.html"]["stale"], "the refresh and the top bar name the source from this mark"


def test_stage_works_without_a_forecast_and_says_so(folder):
    noaa = FakeNOAA(date(2021, 2, 9))
    noaa.down = ("daily_forecasts",)
    for old in (folder / "raw" / "noaa_cpc").glob("forecast_*"):
        old.unlink()
    table, checks, report = run_stage(folder, noaa)
    assert set(table.basis) == {"observed"} and "forecast did not download" in report["warnings"][0]
    warning = checks["weather forecast follows the last observed day"]
    assert not warning["ok"] and not warning["critical"]


def test_an_old_forecast_is_not_passed_off_as_the_day_between(folder):
    """If CPC is unreachable the cache returns last month's forecast. Its days are over, so it adds nothing."""
    noaa = FakeNOAA(date(2021, 2, 9))
    noaa.down = ("daily_forecasts",)
    table, checks, _ = run_stage(folder, noaa)
    assert set(table.basis) == {"observed"} and not checks["weather forecast follows the last observed day"]["ok"]


def test_stage_stops_when_a_past_year_is_missing(folder):
    noaa = FakeNOAA(date(2021, 2, 9))
    noaa.down = ("daily_data/2010",)
    (folder / "raw" / "noaa_cpc" / "states_heating_2010.txt").unlink()
    with pytest.raises(SourceUnavailable):
        run_stage(folder, noaa)


def test_printed_report_ignores_the_home_heating_section():
    day, totals = parse_weekly_report(REPORT.format(day="FEB 05, 2021", rows="", us=250))
    assert day == date(2021, 2, 5) and totals == {"UNITED STATES": 250}


# --- the real table ---------------------------------------------------------------------

@pytest.fixture(scope="module")
def live(repo) -> pd.DataFrame:
    if not repo.store.has("degree_days", repo.version):
        pytest.skip("The dataset has no weather yet. Run the weather stage first.")
    return repo.table("degree_days")


#: US heating degree days as CPC printed them, two days after each week ended.
CPC_WEEKS = {"2015-02-20": 246, "2018-01-05": 274, "2021-02-19": 250, "2022-12-23": 220, "2024-01-19": 254, "2026-01-30": 273, "2026-12-18": 160, "2026-12-25": 161}


@pytest.mark.data
def test_weekly_us_totals_match_cpc(live):
    """BARREL uses 2020 weights and CPC uses 2010, so people have moved south since. That lowers HDD by up to 2.5%."""
    for week, printed in CPC_WEEKS.items():
        ours = pick(live, "W", "US", week)
        assert ours.complete and -0.025 * printed <= ours.hdd - printed <= 1, week


@pytest.mark.data
def test_history_is_complete_apart_from_the_wrong_months(live):
    daily = live[(live.freq == "D") & (live.basis == "observed")]
    days = daily.groupby("region").period.agg(["min", "max", "nunique"])
    assert (days["min"] == "1991-01-01").all() and days["nunique"].nunique() == 1
    assert days["nunique"].iloc[0] == (days["max"].iloc[0] - days["min"].iloc[0]).days + 1
    empty = daily[~daily.complete & (daily.period < "2027")]
    months = empty.groupby("region").period.agg(lambda days: sorted(days.dt.strftime("%Y-%m").unique()))
    assert months["US"] == ["2002-06", "2004-12", "2008-05", "2016-09", "2016-10", "2018-04", "2018-05"]
    assert len(empty) < 0.015 * len(daily) and empty.period.max() < pd.Timestamp("2019-06-01")
    assert (empty.groupby(["region", empty.period.dt.to_period("M")]).period.nunique() >= 28).all(), "whole months only"


@pytest.mark.data
def test_climate_makes_sense(live):
    year = live[(live.freq == "D") & (live.period.dt.year == 2025)].groupby("region")[weather.MEASURES].sum()
    heat, cool = year.hdd_normal, year.cdd_normal
    assert heat["P1A"] > heat["P1B"] > heat["P1C"] and heat["P4"] > heat["P2"] > heat["P3"]
    assert cool["P3"] == cool.max() and cool["P1A"] < cool["P1B"] < cool["P1C"]
    freeze = pick(live, "W", "P3", "2021-02-19")
    assert freeze.hdd > 2 * freeze.hdd_normal, "the February 2021 freeze"


@pytest.mark.data
@pytest.mark.parametrize("measure", weather.KINDS)
def test_departures_from_normal_agree_with_ncei_in_every_three_years(live, measure):
    """A change in how CPC works must not look like a change in the weather. Without the moving normals this difference reaches 1.1."""
    file = get_settings().raw_dir / weather.NCEI / f"states_{measure}.txt"
    if not file.exists():
        pytest.skip("NCEI's file is not on this computer.")
    ncei = regional_means(parse_ncei(file.read_bytes(), measure), WEIGHTS)
    theirs = ncei - by_calendar_month(in_normal_years(ncei), ncei.index)
    days = live[(live.freq == "D") & (live.basis == "observed") & live.complete]
    ours = (days[measure] - days[f"{measure}_normal"]).groupby([days.period.dt.to_period("M"), days.region]).mean().unstack()
    apart = (ours - theirs).rolling(36, min_periods=24).mean().loc["2000":]
    assert apart.shape[1] == 9 and apart.abs().max().max() < 0.2


@pytest.mark.data
@pytest.mark.parametrize("measure", weather.KINDS)
def test_the_normal_of_the_time_agrees_with_ncei_a_year_after_the_last_change(live, measure):
    """Both sides compare with the average of the years before. Without the correction, the difference reaches 1.0 in the Rocky Mountains."""
    file = get_settings().raw_dir / weather.NCEI / f"states_{measure}.txt"
    if not file.exists():
        pytest.skip("NCEI's file is not on this computer.")
    ncei = regional_means(parse_ncei(file.read_bytes(), measure), WEIGHTS)
    theirs = ncei - ncei.groupby(ncei.index.month).transform(lambda years: years.expanding().mean().shift(1))
    days = live[(live.freq == "D") & (live.basis == "observed") & live.complete]
    ours = (days[measure] - days[f"{measure}_normal_then"]).groupby([days.period.dt.to_period("M"), days.region]).mean().unstack()
    apart = (ours - theirs).loc["2023-07":].mean()
    assert len(apart) == 9 and apart.abs().max() < 0.25


@pytest.mark.data
def test_monthly_us_totals_track_eias_own_series(live, repo):
    """EIA publishes US degree days in its Short-Term Energy Outlook.

    The levels drift apart by up to 4%, because EIA updates its population weights each year and CPC changed its method.
    """
    steo = repo.table("steo_obs")
    eia = steo[steo.source_series_id == "STEO.ZWHDPUS.M"].set_index("period").value
    us = live[(live.freq == "D") & (live.region == "US") & (live.basis == "observed")].set_index("period").hdd
    months = pd.DataFrame({"ours": us.groupby(us.index + pd.offsets.MonthEnd(0)).sum(min_count=28), "eia": eia}).loc["2000-01-31":"2025-12-31"].dropna()
    assert len(months) == 312 - 7 and months.corr().iloc[0, 1] > 0.998
    assert months.groupby(months.index.year).sum().eval("ours / eia").between(0.95, 1.04).all()
