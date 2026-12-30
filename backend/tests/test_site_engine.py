"""The builder of the browser's engine: how files travel, and in which parcel each one comes. Nothing is downloaded or compiled here."""

import io
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools" / "site"), str(ROOT / "tools")]

import engine as E  # noqa: E402
import engine_test as T  # noqa: E402
from barrel.store import frames  # noqa: E402


def test_files_travel_together_and_come_out_as_they_were():
    files = [("/barrel/data/a.json", b"{}"), ("/barrel/data/\u00e4.frame", bytes(range(256))), ("/barrel/empty", b"")]
    assert E.opened(E.joined(files)) == files
    assert E.opened(E.joined([])) == []


@pytest.mark.parametrize("name, parcel", [
    ("curated/v20261230T001625Z/trade_obs.frame", "trade"), ("curated/v20261230T001625Z/trade_series.frame", "trade"), ("curated/v20261230T001625Z/state_demand.frame", "state-demand"),
    ("models/weekly/stocks/stocks-20261229T180634Z/card.json", "weekly-stocks"), ("models/weekly/stocks/stocks-20261229T180634Z/models.npz", "weekly-stocks"),
    ("models/weekly/stocks/stocks-20261229T180634Z/backtest.frame", "weekly-stocks-backtest"), ("models/weekly/product_supplied/product_supplied-20261229T181222Z/metrics.frame", "weekly-product-supplied"),
    ("models/signals/regimes_jet.json", "signals-regimes-jet"), ("reference/events.json", "events"), ("geo/base/us_counties.geojson", "shapes"), ("geo/storms.json", "storms"), ("vintages/weekly_20261218_ab.frame", "saved-weeks"),
])
def test_files_that_are_read_together_share_a_parcel(name, parcel):
    assert E._parcel_of(name) == parcel


def test_a_wheel_leaves_its_tests_and_headers_at_home_but_not_its_licence():
    stays = ["pandas/tests/test_a.py", "numpy/_core/include/numpy/ndarraytypes.h", "numpy/__init__.pyi", "scipy/stats/_stats.py", "tzdata/zoneinfo/Asia/Tokyo"]
    goes = ["pandas/core/frame.py", "pandas/plotting/__init__.py", "numpy/f2py/__init__.py", "numpy/testing/__init__.py", "scipy/optimize/_linprog.py", "scipy/_lib/_util.py", "tzdata/zoneinfo/America/New_York",
            "pandas-3.0.2.dist-info/METADATA", "pandas-3.0.2.dist-info/LICENSE", "scipy-1.18.0.dist-info/LICENSE.txt", "anyio-4.13.0.dist-info/licenses/LICENSE"]
    left_out = lambda n: bool(E.UNUSED.search(n) or E.ZONES.search(n))
    assert [n for n in stays if not left_out(n)] == [] and [n for n in goes if left_out(n)] == []
    assert all(E.LICENCE.search(n) for n in goes[-3:])


def test_every_download_is_pinned():
    pins = E._pins()
    assert pins["npm"].startswith("https://registry.npmjs.org/pyodide/-/pyodide-" + pins["version"]) and re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", pins["integrity"])
    assert pins["wheels"].startswith("https://") and pins["version"] in pins["wheels"]
    assert all(re.fullmatch(r"[0-9a-f]{64}", x["sha256"]) and x["text"].startswith("https://") for x in pins["without_a_wheel"])


def test_a_file_that_is_not_the_right_one_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "KEPT", tmp_path)
    monkeypatch.setattr(E.urllib.request, "urlopen", lambda *a, **k: open(ROOT / "README.md", "rb") if (ROOT / "README.md").exists() else open(__file__, "rb"))
    with pytest.raises(E.NoEngine, match="not the file"):
        E._fetch("https://example.org/x.whl", "x.whl", lambda b: False)
    assert not (tmp_path / "downloads").exists()


def test_the_full_data_never_become_an_engine_by_accident(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "get_settings", lambda: type("S", (), {"public": False})())
    with pytest.raises(E.NoEngine, match="may not be passed on"):
        E.collect(tmp_path)


def test_a_parcel_opens_to_the_same_bytes_and_says_what_it_weighs(tmp_path, monkeypatch):
    monkeypatch.setattr(E, "KEPT", tmp_path / "kept")
    folder = E.Folder(tmp_path / "engine")
    folder.parcel("events", [("/barrel/data/events.json", b"[1]")], "events")
    about = folder.parcels["events"]
    packed = (tmp_path / "engine" / about["file"]).read_bytes()
    assert re.fullmatch(r"events\.[0-9a-f]{16}\.zst", about["file"]) and about["bytes"] == len(packed)
    assert E.opened(frames.unsqueeze(packed)) == [("/barrel/data/events.json", b"[1]")]


def test_a_search_can_look_into_a_parcel():
    table = pd.DataFrame({"key": ["a", "b"], "value": [1.25, 2.5]})
    files = dict(E.contents(frames.squeeze(E.joined([("/barrel/data/obs.frame", frames.frame_bytes(table)), ("/barrel/data/a.json", b"[1]")]))))
    assert files["public data/a.json"] == b"[1]"
    pd.testing.assert_frame_equal(pd.read_parquet(io.BytesIO(files["public data/obs.parquet"])), table)


# -- comparing the engine with the server --------------------------------------------------------------------------------
def answer(content, status=200):
    return {"method": "GET", "url": "/api/x", "body": None, "status": status, "text": content if isinstance(content, str) else json.dumps(content)}


@pytest.mark.parametrize("server, engine, faults", [
    ({"a": 1.0, "now": "10:00"}, {"a": 1.0000005, "now": "10:01"}, 0), ({"a": 1.0}, {"a": 1.00001}, 1), ({"a": None}, {"a": 0}, 1), ({"a": True}, {"a": 1}, 1), ({"a": [1, 2]}, {"a": [1]}, 1), ({"a": 1}, {"b": 1}, 1),
    ({"t": "Stocks fell by 1.25 MMbbl."}, {"t": "Stocks fell by 1.26 MMbbl."}, 0), ({"t": "Stocks fell by 1.25 MMbbl."}, {"t": "Stocks fell by 1.35 MMbbl."}, 1), ({"t": "3 weeks"}, {"t": "4 weeks"}, 1),
    ("\ufeffa,1.5\r\nb,2.0\r\n", "a,1.5\nb,2.0\n", 0), ("a,1.5\n", "a,1.9\n", 1),
])
def test_what_counts_as_the_same_answer(server, engine, faults):
    assert len(T.compare([answer(server)], [answer(engine)])) == faults


def test_a_different_status_and_an_error_of_the_server_are_faults():
    assert len(T.compare([answer({}, 200)], [answer({"error": "No."}, 422)])) == 1
    assert len(T.compare([answer({"error": "?"}, 500)], [answer({"error": "?"}, 500)])) == 1


def test_an_older_model_stays_while_it_still_answers(tmp_path):
    """The first update at GitHub failed on 30 December 2026, because the engine had only the new nowcast model, which starts a week later."""
    import json
    from datetime import date, timedelta

    import engine

    for version, card in (("stocks-1", {}), ("stocks-2", {}), ("stocks-3", {"before": "stocks-2", "first_report": f"{date.today() + timedelta(days=2)}"})):
        (tmp_path / version).mkdir()
        (tmp_path / version / "card.json").write_text(json.dumps(card), encoding="utf-8")
    (tmp_path / "CURRENT").write_text("stocks-3", encoding="utf-8")
    kept = {p.parent.name for p in engine._live(tmp_path) if p.name == "card.json"}
    assert kept == {"stocks-3", "stocks-2"}
    (tmp_path / "stocks-3" / "card.json").write_text(json.dumps({"before": "stocks-2", "first_report": f"{date.today() - timedelta(days=30)}"}), encoding="utf-8")
    assert {p.parent.name for p in engine._live(tmp_path) if p.name == "card.json"} == {"stocks-3"}


def test_the_engine_has_the_ports_that_a_refinery_page_lists():
    import engine

    assert not engine.DATA_UNUSED.search("geo/water/principal_ports.geojson") and not engine.DATA_UNUSED.search("geo/water/petroleum_docks.geojson")
    assert engine.DATA_UNUSED.search("geo/water/waterways.geojson") and engine.DATA_UNUSED.search("geo/hex/level0.bin")
