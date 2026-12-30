"""The last search before the website goes out. It must find a price that belongs to somebody else in every disguise, and stay quiet about the rest."""

from __future__ import annotations

import gzip
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT

sys.path[:0] = [str(PROJECT_ROOT / "tools"), str(PROJECT_ROOT / "tools" / "site")]

import check_public as C  # noqa: E402

ISSUED = "2025-06-10T12:00:00-04:00"


@pytest.fixture(scope="module")
def full(tmp_path_factory) -> Path:
    """Made-up prices in the layout of the full dataset."""
    data, days, walk = tmp_path_factory.mktemp("full"), pd.bdate_range("2024-01-01", periods=380), np.random.default_rng(7)
    values = {"D.price_spot.WTI.Cushing, OK": np.round(70 + walk.normal(0, 1.1, 380).cumsum(), 2), "D.price_spot.ULSD.NYH": np.round(2.4 + walk.normal(0, 0.03, 380).cumsum(), 3)}
    values["D.price_spot.ULSD.USGC"] = np.round(values["D.price_spot.ULSD.NYH"] - 0.2 - walk.normal(0, 0.01, 380).cumsum(), 3)
    folder = data / "curated" / "v1"
    folder.mkdir(parents=True)
    (data / "curated" / "CURRENT").write_text("v1", encoding="utf-8")
    (folder / "build_report.json").write_text("{}", encoding="utf-8")
    pd.DataFrame({"key": list(values), "kind": "price", "unit": ["$/bbl", "$/gal", "$/gal"]}).to_parquet(folder / "series.parquet")
    pd.concat([pd.DataFrame({"key": k, "period": days, "value": v}) for k, v in values.items()]).to_parquet(folder / "obs.parquet")
    months = pd.date_range("2024-01-31", periods=30, freq="ME")
    pd.DataFrame({"series_id": ["STEO.WTIPUUS.M", "STEO.RACPUUS.M"], "last_updated": ISSUED}).to_parquet(folder / "steo_series.parquet")
    pd.concat([pd.DataFrame({"source_series_id": i, "period": months, "value": np.round(v + walk.normal(0, 3, 30), 2)}) for i, v in (("STEO.WTIPUUS.M", 71.0), ("STEO.RACPUUS.M", 69.0))]).to_parquet(folder / "steo_obs.parquet")
    return data


@pytest.fixture(scope="module")
def closed(full) -> C.Closed:
    return C.Closed(full / "curated" / "v1")


def found(closed, name: str, content: str | bytes) -> list[str]:
    search = C.Search(closed)
    search.look(C.audit.File("site", name, content.encode() if isinstance(content, str) else content))
    return search.problems


def _parquet(**columns) -> bytes:
    out = io.BytesIO()
    pd.DataFrame(columns).to_parquet(out)
    return out.getvalue()


def _npz(**arrays) -> bytes:
    out = io.BytesIO()
    np.savez_compressed(out, **arrays)
    return out.getvalue()


# ---------------------------------------------------------------------------
# By value
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("name", "make"), [
    ("prices of days", lambda c: c.prices["D.price_spot.WTI.Cushing, OK"].iloc[40:60].to_list()),
    ("dollars a gallon, as the screens print them", lambda c: (c.prices["D.price_spot.ULSD.NYH"].iloc[40:60] / 42).round(4).to_list()),
    ("cents a gallon", lambda c: (c.prices["D.price_spot.ULSD.NYH"].iloc[40:60] / 0.42).round(2).to_list()),
    ("averages of weeks", lambda c: c.means["D.price_spot.WTI.Cushing, OK W-FRI"].dropna().iloc[10:22].round(2).to_list()),
    ("averages of months", lambda c: c.means["D.price_spot.ULSD.NYH ME"].dropna().iloc[2:12].round(2).to_list()),
    ("a spread", lambda c: (c.spreads["ULSD_NYH_USGC"].iloc[100:120] / 0.42).round(2).to_list()),
    ("a crack", lambda c: c.spreads["CRACK_ULSD_USGC_WTI"].iloc[100:120].round(2).to_list()),
])
def test_a_run_of_closed_figures_is_found_in_every_unit_and_average(closed, name, make):
    row = make(closed)
    assert any("a row of market prices" in x for x in found(closed, "snapshot/v1/a.json", json.dumps({"lines": [{"values": row}]}))), name
    assert any("a row of market prices" in x for x in found(closed, "snapshot/v1/a.json", json.dumps([{"day": i, "x": v} for i, v in enumerate(row)]))), name


def test_past_months_of_the_outlook_are_found_and_its_forecast_is_not(closed, full):
    obs = pd.read_parquet(full / "curated" / "v1" / "steo_obs.parquet")
    wti = obs[obs["source_series_id"] == "STEO.WTIPUUS.M"].set_index("period")["value"]
    assert closed.first == {"STEO.WTIPUUS.M": "2025-06-01"}
    assert any("a row of market prices" in x for x in found(closed, "a.json", json.dumps({"values": wti[:"2025-05"].to_list()})))
    assert found(closed, "a.json", json.dumps({"values": wti["2025-06":].to_list()})) == []


@pytest.mark.parametrize("pack", [
    lambda row: ("a.json.gz", gzip.compress(json.dumps(row).encode())), lambda row: ("a.parquet", _parquet(week=np.arange(len(row)), level=row)),
    lambda row: ("a.npz", _npz(inputs=np.column_stack([np.arange(float(len(row))), row]))), lambda row: ("geo/x.bin", b"\x01\x02\x03" + np.asarray(row, "<f4").tobytes() + b"\x00" * 9),
    lambda row: ("assets/app.js", f"const p={row};"), lambda row: ("page.html", "<td>" + "</td><td>".join(map(str, row)) + "</td>"),
])
def test_packing_hides_nothing(closed, pack):
    name, data = pack(closed.prices["D.price_spot.WTI.Cushing, OK"].iloc[200:230].to_list())
    assert any("a row of market prices" in x for x in found(closed, name, data)), name


def test_a_price_in_a_column_of_a_file_is_found(closed):
    """The site saves files such as a CSV export inside an answer. There a price stands between the figures of other columns."""
    prices = closed.prices["D.price_spot.WTI.Cushing, OK"].iloc[200:230]
    csv = "date,stocks,price,note\n" + "\n".join(f"{day},{i * 7.31:.2f},{p},x" for i, (day, p) in enumerate(prices.items()))
    table = "| Day | Stocks | Price |\n|---|---|---|\n" + "\n".join(f"| {day} | {i * 7.31:.2f} | ${p} |" for i, (day, p) in enumerate(prices.items()))
    for name, content in (("a.json", json.dumps({"file": "x.csv", "type": "text/csv", "text": csv})), ("x.csv", csv), ("a.json", json.dumps({"markdown": table}))):
        assert any("a row of market prices" in x for x in found(closed, name, content)), name


def test_an_archive_in_an_archive_is_opened(closed):
    inner, outer = io.BytesIO(), io.BytesIO()
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("deep.json", json.dumps(closed.prices["D.price_spot.WTI.Cushing, OK"].iloc[5:30].to_list()))
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("inner.zip", inner.getvalue())
    assert any("deep.json" in x for x in found(closed, "engine/data.zip", outer.getvalue()))


def test_a_parcel_of_the_engine_is_opened(closed):
    engine = pytest.importorskip("engine")
    from barrel.store import frames

    try:
        parcel = frames.squeeze(engine.joined([(f"{engine.HOME}/data/reference/logistics.json", json.dumps({"x": closed.prices["D.price_spot.ULSD.NYH"].iloc[5:30].to_list()}).encode())]))
    except (ImportError, ModuleNotFoundError):
        pytest.skip("This Python cannot write zstd.")
    assert any("logistics.json" in x and "a row of market prices" in x for x in found(closed, "engine/data.0123456789abcdef.zst", parcel))


# ---------------------------------------------------------------------------
# By name, by day and in words
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(("record", "is_closed"), [
    ({"ref": "series:D.price_spot.WTI.Cushing, OK@2025-03-03", "value": 1.0}, True), ({"key": "W.price_spot.ULSD.NYH", "values": [1, 2]}, True), ({"id": "PET.RWTC.D", "value": 3}, True),
    ({"key": "D.price_spot.WTI.Cushing, OK", "fit": "hub"}, False), ({"ref": "series:W.price_retail.RETAIL_DIESEL.US@2025-03-03", "value": 3.5}, False),
    ({"ref": "series:STEO.WTIPUUS.M@2025-05-31", "value": 1.0}, True), ({"ref": "series:STEO.WTIPUUS.M@2025-07-31", "value": 1.0}, False), ({"ref": "series:STEO.RACPUUS.M@2025-02-28", "value": 1.0}, False),
    ({"key": "STEO.WTIPUUS.M", "period": "2025-03-31", "sign": 1, "value": None}, False), ({"key": "STEO.WTIPUUS.M", "period": "2025-03-31", "sign": 1, "value": 2.0}, True),
    ({"id": "ULSD_NYH", "unit": "$/gal", "value": 1.0}, True), ({"id": "ULSD_NYH_USGC", "unit": "c/gal", "values": [1.0]}, True), ({"id": "ULSD", "unit": "$/gal", "value": 1.0}, False),
])
def test_a_closed_series_is_found_by_its_name_beside_a_figure(closed, record, is_closed):
    assert bool(found(closed, "a.json", json.dumps({"rows": [record]}))) is is_closed


def test_a_table_with_a_closed_series_is_found(closed):
    rows = {"period": pd.to_datetime(["2025-05-31", "2025-07-31"]), "value": [1.0, 2.0]}
    assert any("closed series D.price_spot" in x for x in found(closed, "public data/curated/v1/obs.parquet", _parquet(key=["D.price_spot.WTI.Cushing, OK"] * 2, **rows)))
    assert any("months before 2025-06-01" in x for x in found(closed, "public data/curated/v1/steo_obs.parquet", _parquet(source_series_id=["STEO.WTIPUUS.M"] * 2, **rows)))
    late = {"period": rows["period"][1:], "value": [2.0]}
    assert found(closed, "public data/curated/v1/steo_obs.parquet", _parquet(source_series_id=["STEO.WTIPUUS.M"], **late)) == []


def test_a_single_price_is_found_beside_its_day(closed):
    day = closed.prices.index[150]
    price = float(closed.prices.loc[day, "D.price_spot.WTI.Cushing, OK"])
    at = lambda **more: json.dumps({"rows": [{"period": day, "unit": "$/bbl", "value": price, **more}]})
    assert any("market price of" in x for x in found(closed, "a.json", at(name="WTI crude at Cushing")))
    assert found(closed, "a.json", at(name="Freight from Houston")) == [], "one figure alone can be the same by chance"
    others = [{"period": d, "unit": "$/bbl", "value": float(closed.prices.loc[d, "D.price_spot.WTI.Cushing, OK"])} for d in closed.prices.index[150:160:3]]
    assert any("are market prices of their day" in x for x in found(closed, "a.json", json.dumps(others)))
    assert found(closed, "a.json", at(name="WTI crude at Cushing", ref="series:STEO.RACPUUS.M@2025-01-31")) == [], "a figure with an open source speaks for itself"


#: An amount that nobody paid. The sentences take it from here, so this file quotes no market price itself.
PAID = "$56.78"


@pytest.mark.parametrize(("sentence", "quotes"), [
    (f"Brent spot prices reached {PAID} to {PAID} a barrel around 15 September.", True), (f"New York Harbor diesel futures close: {PAID}/gal.", True), (f"Los Angeles spot gasoline rose {PAID[1:3]} cents a gallon in under a week.", True),
    ("This public edition has no spot prices. The closest is EIA's US average for wholesale diesel: $4.14/gal in November 2026.", False),
    ("Average gasoline prices at the pump rose to $2.68 a gallon.", False), ("What if WTI rises $10 a barrel?", False), (f"WTI at the lease was {PAID}/bbl in September 2026.", False), ("Crude costs $85.06 at the refinery.", False), (f"Spot comparison: a margin of {PAID[1:]} c/gal, or {PAID} a barrel.", False),
])
def test_a_sentence_that_quotes_a_market_price(closed, sentence, quotes):
    for name, text in (("a.json", json.dumps({"text": sentence})), ("a.html", f"<p>\n{sentence}\n</p>"), ("a.md", sentence)):
        said = found(closed, name, text)
        assert bool(said) is quotes, name
        assert not any(PAID[1:] in x or PAID[1:3] in x for x in said), "the log of a run is public, so the message must not repeat the price"


# ---------------------------------------------------------------------------
# What may be there
# ---------------------------------------------------------------------------
def test_other_figures_are_left_in_peace(closed):
    walk = np.random.default_rng(3)
    stocks = np.round(120 + walk.normal(0, 1.5, 520).cumsum(), 3).tolist()
    assert found(closed, "a.json", json.dumps({"values": stocks, "unit": "MMbbl"})) == []
    assert found(closed, "a.json", json.dumps({"flat": [70.0] * 40, "count": list(range(40)), "shares": [0.8, 0.85, 0.9, 0.95, 1.0]})) == []
    assert found(closed, "geo/x.bin", walk.normal(0, 40, 4000).astype("<f4").tobytes()) == []


def test_slow_figures_share_three_digits_with_a_price_and_no_more(closed):
    """Stocks of crude in the Midwest once looked like heating oil in cents a gallon: eight weeks agreed in three digits."""
    cents = closed.prices["D.price_spot.ULSD.NYH"].iloc[60:75] / 0.42
    close = [round(float(np.floor(x)) + 0.137 + 0.01 * i, 3) for i, x in enumerate(cents)]
    assert found(closed, "a.json", json.dumps({"values": close, "unit": "MMbbl"})) == []


@pytest.mark.parametrize(("name", "problem"), [
    ("public data/models/fairvalue/20260101T000000Z.json", "keeps this file at home"), ("public data/reference/broker_quotes.json", "nobody has decided"), ("geo/0123456789/terrain/5/3/2.webp", "keeps this file at home"),
    ("public data/reference/logistics.json", None), ("geo/0123456789/base/padds.geojson.gz", None), ("snapshot/v1/0a1b.json", None), ("index.html", None), ("public data/curated/v1/broker.parquet", "nobody has decided"),
])
def test_every_data_file_needs_a_rule(closed, name, problem):
    data = _parquet(x=[1.0]) if name.endswith(".parquet") else gzip.compress(b"{}") if name.endswith(".gz") else b"{}"
    said = found(closed, name, data)
    assert any(problem in x for x in said) if problem else said == []


def test_an_event_library_with_prices_is_not_the_public_one(closed):
    if not (Path(__file__).resolve().parents[2] / "data" / "reference" / "events.json").exists():
        pytest.skip("The event library with quoted prices stays on the author's computer.")
    event = {"id": "x", "summary": "A refinery stopped.", "facts": [{"statement": "Crude on the day.", "value": 119.5, "unit": "$/bbl"}]}
    library = lambda facts: json.dumps({"sources": {}, "events": [{**event, "facts": facts}]})
    assert any("price figures that the public build takes out" in x for x in found(closed, "public data/reference/events.json", library(event["facts"])))
    assert found(closed, "public data/reference/events.json", library([])) == []


# ---------------------------------------------------------------------------
# The command
# ---------------------------------------------------------------------------
@pytest.fixture
def site(tmp_path) -> Path:
    (tmp_path / "site" / "snapshot").mkdir(parents=True)
    (tmp_path / "site" / "index.html").write_text("<h1>BARREL</h1>", encoding="utf-8")
    return tmp_path / "site"


def test_the_check_gives_one_sentence_for_each_problem(full, site, closed, monkeypatch):
    monkeypatch.setenv("BARREL_FULL_DATA_DIR", str(full))
    assert C.check(site) == []
    (site / "snapshot" / "a.json").write_text(json.dumps({"values": closed.prices["D.price_spot.WTI.Cushing, OK"].iloc[:30].to_list()}), encoding="utf-8")
    assert C.check(site) == ["snapshot/a.json: it holds a row of market prices"]


def test_without_the_full_dataset_the_check_fails_and_says_why(site, tmp_path, monkeypatch):
    monkeypatch.setenv("BARREL_FULL_DATA_DIR", str(tmp_path / "nothing"))
    said = C.check(site)
    assert len(said) == 1 and "BARREL_FULL_DATA_DIR" in said[0]


def test_where_only_public_data_exist_names_and_sentences_still_count(site, tmp_path, monkeypatch, capsys):
    folder = tmp_path / "public" / "curated" / "v1"
    folder.mkdir(parents=True)
    (folder.parent / "CURRENT").write_text("v1", encoding="utf-8")
    (folder / "build_report.json").write_text(json.dumps({"edition": "public"}), encoding="utf-8")
    pd.DataFrame({"series_id": ["STEO.WTIPUUS.M"], "last_updated": [ISSUED]}).to_parquet(folder / "steo_series.parquet")
    monkeypatch.setenv("BARREL_FULL_DATA_DIR", str(tmp_path / "public"))
    assert C.check(site) == [] and "public data only" in capsys.readouterr().out
    (site / "snapshot" / "a.json").write_text(json.dumps([{"ref": "series:D.price_spot.WTI.Cushing, OK", "value": 1.5}, {"text": f"WTI cost {PAID} a barrel."}, {"ref": "series:STEO.WTIPUUS.M@2025-01-31", "value": 2.5}]), encoding="utf-8")
    assert len(C.check(site)) == 3
