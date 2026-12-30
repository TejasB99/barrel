"""State demand (EIA SEDS), Treasury bill rates and the dataset registry.

The first two parts run offline on small synthetic files. Tests marked ``data`` use the
real dataset.
"""

from __future__ import annotations

import dataclasses
import io
import json
import zipfile
from datetime import date, datetime

import httpx
import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT, get_settings
from barrel.connectors import eia_seds as SEDS
from barrel.connectors import treasury as T
from barrel.core.taxonomy import STATE_TO_PADD, SUPPLIERS
from barrel.ingest.build import STAGES, IngestContext
from barrel.store.curated import CuratedStore, DatasetBuild
from barrel.store.raw import RawStore, SourceUnavailable


@pytest.fixture
def context(tmp_path):
    """An ingest context in a temporary folder. ``reply`` answers every web request, so nothing reaches the network."""

    def make(reply) -> IngestContext:
        settings = dataclasses.replace(get_settings(), data_dir=tmp_path, offline=False)
        folder = tmp_path / "build"
        folder.mkdir(exist_ok=True)
        raw = RawStore(settings, client=httpx.Client(transport=httpx.MockTransport(reply)))
        return IngestContext(settings, raw, DatasetBuild(folder, "test"), CuratedStore(settings))

    return make


def results(ctx: IngestContext) -> dict[str, bool]:
    return {c["name"]: c["ok"] for c in ctx.build.report["checks"]}


# ---------------------------------------------------------------------------
# State demand
# ---------------------------------------------------------------------------
FEW_STATES = {s: STATE_TO_PADD[s] for s in ("CA", "HI", "NV", "TX", "WY")}


def seds_lines(edit=None) -> dict[str, dict]:
    """A small SEDS file in EIA's own line format: every series for 2023 and 2024, 10 thousand barrels per sector and state."""
    states = SEDS.STATE_TO_PADD
    sectors = {p: sum(1 for q, s, _ in SEDS.SERIES.values() if q == p and s != "TOTAL") for p, _, _ in SEDS.SERIES.values()}
    lines = {}
    for code, (product, sector, words) in SEDS.SERIES.items():
        for place in (*states, "US"):
            value = 10 * (sectors[product] if sector == "TOTAL" else 1) * (len(states) if place == "US" else 1)
            sid = f"SEDS.{code}.{place}.A"
            lines[sid] = {"series_id": sid, "name": f"{words.capitalize()}, {place}", "units": "Thousand barrels", "f": "A",
                          "start": "2023", "end": "2024", "data": [["2024", value], ["2023", value]]}
    if edit:
        edit(lines)
    return lines


def seds_zip(edit=None) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("SEDS.txt", "\n".join(json.dumps(d, separators=(",", ":")) for d in seds_lines(edit).values()))
    return out.getvalue()


@pytest.fixture
def few_states(monkeypatch):
    """Five states are enough for most tests, and ten times faster."""
    monkeypatch.setattr(SEDS, "STATE_TO_PADD", FEW_STATES)


@pytest.fixture
def seds_table(tmp_path, few_states):
    def make(edit=None) -> pd.DataFrame:
        path = tmp_path / "SEDS.zip"
        path.write_bytes(seds_zip(edit))
        return SEDS.read_file(path)

    return make


def pick(table: pd.DataFrame, **where) -> pd.DataFrame:
    for column, value in where.items():
        table = table[table[column] == value]
    return table


def test_daily_rate_uses_the_real_length_of_the_year(seds_table):
    texas = pick(seds_table(), state="TX", product="GASOLINE", sector="TOTAL").set_index("year")
    assert texas.kb.tolist() == [30, 30]
    assert texas.kbd[2023] == pytest.approx(30 / 365) and texas.kbd[2024] == pytest.approx(30 / 366)
    assert set(texas.source_series_id) == {"SEDS.MGTCP.TX.A"}


def test_a_reported_zero_stays_and_a_missing_value_is_left_out(seds_table):
    def edit(lines):
        lines["SEDS.RFTCP.WY.A"]["data"] = [["2024", 0], ["2023", "NA"]]

    resid = pick(seds_table(edit), state="WY", product="RESID", sector="TOTAL")
    assert resid[["year", "kb"]].values.tolist() == [[2024, 0]]


@pytest.mark.parametrize("field, value", [("name", "Aviation gasoline total consumption, TX"), ("units", "Billion Btu")])
def test_a_changed_series_stops_the_build(seds_table, field, value):
    """A wrong name or unit would put one fuel's numbers under another fuel's label."""
    with pytest.raises(ValueError, match="MGTCP.TX"):
        seds_table(lambda lines: lines["SEDS.MGTCP.TX.A"].update({field: value}))


def test_a_dropped_state_stops_the_build(seds_table):
    with pytest.raises(ValueError, match="DFTCP.HI: missing"):
        seds_table(lambda lines: lines.pop("SEDS.DFTCP.HI.A"))


def test_renewable_diesel_has_a_total(seds_table):
    rows = pick(seds_table(), state="CA", product="RENEWABLE_DIESEL", year=2024).set_index("sector").kb
    assert rows.to_dict() == {"TOTAL": 10, "TRANSPORTATION": 10}


def test_gaps_find_a_state_that_does_not_add_up(seds_table):
    table = seds_table(lambda lines: lines["SEDS.JFTCP.NV.A"]["data"].__setitem__(0, ["2024", 110]))
    assert SEDS.state_sum_gap(table)["JET", "TOTAL", 2024] == 100
    assert SEDS.sector_gap(table)["NV", "JET", 2024] == 100
    assert SEDS.state_sum_gap(table).drop(("JET", "TOTAL", 2024)).abs().max() == 0


def test_comparison_with_monthly_data_needs_twelve_months(seds_table):
    def months(year, count, kb):
        periods = pd.date_range(f"{year}-01-31", periods=count, freq="ME")
        return pd.DataFrame({"key": "M.product_supplied.JET.US", "period": periods, "native": kb / 12})

    monthly = pd.concat([months(2023, 12, 50.0), months(2024, 9, 50.0)])
    gap = SEDS.monthly_gap(seds_table(), monthly)
    assert gap[["product", "year"]].values.tolist() == [["JET", 2023]]
    assert gap.gap_kb.iloc[0] == pytest.approx(0)


def test_state_demand_stage_writes_states_only(context):
    ctx = context(lambda request: httpx.Response(200, content=seds_zip()))
    SEDS.ingest(ctx)
    table = pd.read_parquet(ctx.build.folder / "state_demand.parquet")
    assert list(table.columns) == SEDS.COLUMNS
    assert set(table.state) == set(STATE_TO_PADD) and len(STATE_TO_PADD) == 51
    assert not table.duplicated(["state", "year", "product", "sector"]).any()
    assert all(results(ctx).values()) and "eia_bulk/SEDS.zip" in ctx.build.report["sources"]


def test_state_demand_stage_fails_when_states_and_us_disagree(context, few_states):
    data = seds_zip(lambda lines: lines["SEDS.MGTCP.US.A"]["data"].__setitem__(0, ["2024", 9999]))
    ctx = context(lambda request: httpx.Response(200, content=data))
    SEDS.ingest(ctx)
    assert "states add up to the US" in {c["name"] for c in ctx.build.failures}


def test_an_error_page_never_replaces_the_seds_file(context, few_states):
    with pytest.raises(SourceUnavailable):
        SEDS.ingest(context(lambda request: httpx.Response(200, content=b"<html>Service unavailable</html>")))
    good = context(lambda request: httpx.Response(200, content=seds_zip()))
    SEDS.ingest(good)
    later = context(lambda request: httpx.Response(200, content=b"<html>Service unavailable</html>"))
    SEDS.ingest(later)
    assert later.build.report["sources"]["eia_bulk/SEDS.zip"]["stale"] is True and all(results(later).values())


@pytest.mark.data
def test_real_state_demand_adds_up_to_us_product_supplied(repo):
    table = repo.table("state_demand")
    assert set(table.state) == set(STATE_TO_PADD)
    totals = pick(table, sector="TOTAL").groupby(["product", "year"]).kb.sum()
    for product, (key, _) in SEDS.MONTHLY_TWIN.items():
        monthly = repo.get(key, native=True)
        for year in (2021, 2022, 2023, 2024):
            assert totals[product, year] == pytest.approx(monthly[str(year)].sum(), rel=0.001), (product, year)


@pytest.mark.data
def test_real_state_demand_looks_like_the_market(repo):
    latest = pick(repo.table("state_demand"), sector="TOTAL", year=2024)
    order = {p: g.sort_values("kbd", ascending=False).state.tolist() for p, g in latest.groupby("product")}
    assert order["GASOLINE"][:2] == ["TX", "CA"] and order["JET"][0] == "CA"
    assert 850 < pick(latest, state="CA", product="GASOLINE").kbd.item() < 860
    biofuels = latest[(latest.state == "CA") & latest["product"].isin(["BIODIESEL", "RENEWABLE_DIESEL"])].kbd.sum()
    assert 0.4 < biofuels / (biofuels + pick(latest, state="CA", product="DISTILLATE").kbd.item()) < 0.5


# ---------------------------------------------------------------------------
# Treasury bill rates
# ---------------------------------------------------------------------------
def bill_csv(year: int, rows: list[str] | None = None) -> bytes:
    """One year's file with an extra tenor between ours, as the Treasury added in 2018 and 2025."""
    head = 'Date,"4 WEEKS BANK DISCOUNT","4 WEEKS COUPON EQUIVALENT","6 WEEKS BANK DISCOUNT","6 WEEKS COUPON EQUIVALENT",' \
           '"13 WEEKS BANK DISCOUNT","13 WEEKS COUPON EQUIVALENT","26 WEEKS BANK DISCOUNT","26 WEEKS COUPON EQUIVALENT"'
    rows = rows or [f"01/05/{year},4.16,4.23,9.99,9.99,4.36,4.47,4.51,4.68", f"01/02/{year},4.16,4.23,9.99,9.99,4.36,4.47,4.51,4.68"]
    rows = [r for r in rows if datetime.strptime(r[:10], "%m/%d/%Y").weekday() < 5]
    return "\n".join([head, *rows]).encode()


def test_columns_are_read_by_name():
    table = T.parse(bill_csv(2026))
    assert set(table.tenor) == {"4W", "13W", "26W"} and 9.99 not in set(table.pct)
    day = pick(table, date=pd.Timestamp("2026-01-05"))
    assert pick(day, tenor="13W", basis="coupon_equivalent").pct.item() == 4.47
    assert pick(day, tenor="26W", basis="bank_discount").pct.item() == 4.51


def test_blank_rates_are_left_out_but_zero_and_negative_rates_stay():
    table = T.parse(bill_csv(2020, ["03/25/2020,-0.05,-0.05,,,0.00,0.00,,"]))
    assert dict(zip(table.tenor, table.pct)) == {"4W": -0.05, "13W": 0.0}


@pytest.mark.parametrize("data", [b"<!doctype html><html>Page not found</html>", bill_csv(2025), b'Date,"4 WEEKS BANK DISCOUNT"\n01/02/2026,4.1\n'])
def test_wrong_files_are_refused(data):
    with pytest.raises(ValueError):
        T._check_file(2026)(data)


@pytest.mark.parametrize("quote, tenor, published", [(4.16, "4W", 4.23), (4.36, "13W", 4.47), (4.51, "26W", 4.68)])
def test_yield_formula_reproduces_the_treasury_rates_of_28_december_2026(quote, tenor, published):
    assert T.coupon_equivalent(quote, T.DAYS[tenor]) == pytest.approx(published, abs=0.005)


def test_yield_is_above_the_discount_quote():
    """The discount quote understates the cost of money, which is why the module tells callers not to use it."""
    assert all(T.coupon_equivalent(5.0, days) > 5.0 for days in T.DAYS.values())


def year_in(request: httpx.Request) -> int:
    return int(request.url.params["field_tdr_date_value"])


def test_rates_stage_downloads_finished_years_once(context, monkeypatch):
    this_year = datetime.now(T.EASTERN).year
    monkeypatch.setattr(T, "FIRST_YEAR", this_year - 3)
    asked = []

    def reply(request):
        asked.append(year_in(request))
        return httpx.Response(200, content=bill_csv(year_in(request)))

    ctx = context(reply)
    T.ingest(ctx)
    table = pd.read_parquet(ctx.build.folder / "rates.parquet")
    assert list(table.columns) == ["date", "tenor", "pct", "basis"] and table.date.is_monotonic_increasing
    assert asked == list(range(this_year - 3, this_year + 1)) and not ctx.build.failures
    asked.clear()
    T.ingest(context(reply))
    assert this_year in asked and not {this_year - 3, this_year - 2} & set(asked)


def test_a_missing_file_is_normal_only_in_the_first_days_of_a_year(context, monkeypatch):
    def today_is(*parts):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(*parts, 9, 0, tzinfo=tz)

        monkeypatch.setattr(T, "datetime", Clock)

    def reply(request):
        year = year_in(request)
        return httpx.Response(200, content=bill_csv(year)) if year < 2027 else httpx.Response(404, content=b"<html>Not found</html>")

    monkeypatch.setattr(T, "FIRST_YEAR", 2025)
    today_is(2027, 1, 2)
    ctx = context(reply)
    T.ingest(ctx)
    assert any("no bill rates for 2027" in n for n in ctx.build.report["notes"]) and not ctx.build.report["warnings"]
    today_is(2027, 3, 1)
    with pytest.raises(SourceUnavailable):
        T.ingest(context(reply))


@pytest.mark.data
def test_real_rates_cover_2015_to_today_for_every_tenor(repo):
    recent = pick(repo.table("rates"), basis="coupon_equivalent")
    recent = recent[recent.date >= "2015-01-01"]
    days = recent.groupby("tenor").date.nunique()
    assert set(days.index) == {"4W", "13W", "26W"} and days.min() >= 2900
    assert recent.date.dt.weekday.max() <= 4 and recent.pct.between(-0.5, 10).all()
    assert pick(recent, date=pd.Timestamp("2026-12-24"), tenor="13W").pct.item() == 4.45
    assert T.basis_gap(repo.table("rates")).abs().max() <= T.BASIS_TOLERANCE


# ---------------------------------------------------------------------------
# Dataset registry
# ---------------------------------------------------------------------------
FIELDS = {"id", "name", "publisher", "url", "frequency", "historical_coverage", "units", "geographic_resolution", "publication_lag", "licence", "licence_url",
          "licence_evidence", "commercial_redistribution", "attribution_text", "quality_limitations", "used_for", "raw_source", "tables", "status", "checked_on"}


@pytest.fixture(scope="module")
def registry() -> dict:
    return json.loads((get_settings().reference_dir / "dataset_registry.json").read_text(encoding="utf-8"))


def places(entry: dict) -> list[str]:
    """Where a dataset's copy lies under ``data/raw``: folders, or single files such as ``eia_bulk/PET.zip``."""
    raw = entry["raw_source"]
    return raw if isinstance(raw, list) else [raw] if raw else []


def test_every_dataset_is_fully_described(registry):
    ids = [d["id"] for d in registry["datasets"]]
    assert len(ids) == len(set(ids)) >= 17
    for d in registry["datasets"]:
        assert FIELDS <= set(d), (d["id"], FIELDS - set(d))
        assert d["commercial_redistribution"] in {"yes", "yes_with_attribution", "restricted", "unknown"}
        assert d["status"] in {"in_use", "optional", "planned"} and not (d["status"] == "planned" and (d["tables"] or places(d))), d["id"]
        assert d["url"].startswith("https://") and d["licence_url"].startswith("https://")
        assert d["licence_evidence"].strip() and d["quality_limitations"] and d["used_for"], d["id"]
        assert date.fromisoformat(d["checked_on"]) >= date(2026, 12, 29)


def test_rejected_sources_give_a_reason_and_are_not_used(registry):
    rejected = {r["name"]: r for r in registry["considered_and_rejected"]}
    assert any("FRED" in name for name in rejected)
    assert all(r["reason"].strip() and r["url"].startswith("https://") for r in rejected.values())
    assert not any("stlouisfed.org" in d["url"] for d in registry["datasets"])


def test_prices_that_eia_only_passes_on_are_not_called_public_domain(registry):
    """EIA republishes spot prices of Refinitiv and futures prices of CME Group with permission. That permission does not reach the next reader."""
    prices = next(d for d in registry["datasets"] if d["id"] == "eia_spot_and_futures_prices")
    assert prices["commercial_redistribution"] == "restricted" and prices["raw_source"] == "eia_bulk/PET.zip"
    assert all(name in prices["publisher"] and name in prices["attribution_text"] for name in SUPPLIERS.values())


def test_every_credit_that_a_licence_asks_for_stands_in_the_sources_document(registry):
    text = (PROJECT_ROOT / "DATA_SOURCES.md").read_text(encoding="utf-8")
    assert [d["id"] for d in registry["datasets"] if d["commercial_redistribution"] in ("yes_with_attribution", "restricted") and d["status"] == "in_use" and d["attribution_text"] not in text] == []
    credit = {d["id"]: d["attribution_text"] for d in registry["datasets"]}
    assert "Arndt, Derek (2014)" in credit["noaa_ncei_climate_divisions"], "NOAA asks for all nine authors"
    assert all(part in credit["refinery_complexity_factors"] for part in ("Mark J. Kaiser", "https://doi.org/10.1007/s12182-016-0137-y", "https://creativecommons.org/licenses/by/4.0/")), "CC BY asks for the author, the work and the licence"


def test_every_refresh_stage_is_in_the_registry(registry):
    """A table without a registry entry would reach the screen without a licence or a limitation."""
    listed = {t for d in registry["datasets"] for t in d["tables"]}
    assert {t for stage in STAGES for t in stage.tables} <= listed


@pytest.mark.data
def test_every_download_is_in_the_registry(registry, repo):
    """A new source needs an entry, with a licence that somebody has read, before its data reaches the screen."""
    known = [place for d in registry["datasets"] for place in places(d)]
    files = [f for f in repo.store.report(repo.version)["sources"] if not any(f == place or f.startswith(place + "/") for place in known)]
    folders = {f.name for f in get_settings().raw_dir.iterdir() if f.is_dir()} - {place.split("/")[0] for place in known}
    assert not files and not folders, f"Add an entry to data/reference/dataset_registry.json for {sorted(folders) or files}."
