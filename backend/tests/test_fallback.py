"""The small reference set: what BARREL shows on a computer that could not download anything.

BARREL runs here in a process of its own, with its own data folder. So nothing that this process has read from the
real dataset can reach it, and it cannot change the real dataset.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT, get_settings
from barrel.ingest.fallback import FILE, build_reference_set
from barrel.store.curated import CuratedStore

WEEK = "2026-12-18"
EXAMPLES = {"measure": "stocks", "key": "W.stocks_end.DISTILLATE.P1", "component": "stocks_end", "id": "methodology", "ref": f"series:W.stocks_end.DISTILLATE.P1@{WEEK}"}
QUESTIONS = {
    "/api/assistant/ask": {"question": "How much distillate is in storage on the East Coast?"},
    "/api/network/optimize": {},
    "/api/marginal/run": {},
    "/api/scenario/run": {},
    "/api/scenario/reverse": {},
    "/api/replay/decisions": {"product": "DISTILLATE", "region": "P1", "measure": "stocks", "week": WEEK, "weeks_ahead": 2, "direction": "up"},
}


def ask_everything() -> dict:
    """Build the reference set, then ask every endpoint that reads. Runs in the process of its own."""
    from fastapi.testclient import TestClient

    from barrel import training
    from barrel.api.main import create_app
    from barrel.ingest import build

    exit_code = build.main(["--fallback"])
    app = create_app()
    client = TestClient(app, raise_server_exceptions=False)
    answers = []
    for path, methods in app.openapi()["paths"].items():
        if "get" not in methods:
            continue
        url, needed, optional = path, {}, {}
        for p in methods["get"].get("parameters", []):
            name, kind = p["name"], p["schema"]
            if p["in"] == "path":
                url = url.replace(f"{{{name}}}", EXAMPLES.get(name, "x"))
            elif p.get("required"):
                needed[name] = EXAMPLES.get(name) or (kind["enum"][0] if "enum" in kind else 1 if kind.get("type") in ("integer", "number") else WEEK)
            elif name in ("product", "region", "freq"):
                optional[name] = {"product": "DISTILLATE", "region": "P1", "freq": "W"}[name]
        for params in ({}, optional, {**optional, "region": "US"} if "region" in optional else {}):
            r = client.get(url, params=needed | params)
            answers.append({"path": path, "params": params, "status": r.status_code, "error": r.json().get("error") if r.status_code >= 400 else None})
    for path, body in QUESTIONS.items():
        r = client.post(path, json=body)
        answers.append({"path": path, "params": body, "status": r.status_code, "error": r.json().get("error") if r.status_code >= 400 else None})
    return {
        "exit_code": exit_code, "failed_routers": app.state.failed_routers, "answers": answers, "trained": training.main([]),
        "meta": client.get("/api/meta").json(), "checks": client.get("/api/data/checks").json(),
        "balance": client.get("/api/balance", params={"product": "DISTILLATE", "region": "P1"}).json(),
    }


@pytest.fixture(scope="module")
def shown(tmp_path_factory):
    folder = tmp_path_factory.mktemp("reference_set")
    data = PROJECT_ROOT / "data"
    shutil.copytree(data / "reference", folder / "reference")
    shutil.copytree(data / "geo" / "reference", folder / "geo" / "reference")
    for name in ("manifest.json", "storms.json"):
        shutil.copy2(data / "geo" / name, folder / "geo" / name)
    env = {**os.environ, "BARREL_DATA_DIR": str(folder), "BARREL_OFFLINE": "1", "PYTHONPATH": str(PROJECT_ROOT / "backend"), "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, __file__, str(folder / "shown.json")], env=env, capture_output=True, text=True, encoding="utf-8", timeout=600)
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads((folder / "shown.json").read_text(encoding="utf-8"))


def test_the_balance_answers_from_the_reference_figures(shown):
    assert (shown["exit_code"], shown["failed_routers"]) == (0, {})
    given = {f["key"]: f["value"] for f in json.loads((get_settings().reference_dir / FILE).read_text(encoding="utf-8"))["observations"]}
    rows = {r["id"]: r["values"] for r in shown["balance"]["rows"]}
    assert shown["balance"]["periods"] == ["2026-09-30"]
    assert rows["stocks_end"] == pytest.approx([given["M.stocks_end.DISTILLATE.P1"] / 1000])              # million barrels
    assert rows["product_supplied"] == pytest.approx([given["M.product_supplied.DISTILLATE.P1"] / 30])    # thousand barrels a day
    assert abs(rows["residual"][0]) * 30 <= 1.01        # one thousand barrels in the month: the rounding of the parts
    assert "small reference set" in shown["balance"]["notes"][0]


def test_every_screen_gets_an_answer_and_never_a_fault(shown):
    assert [a for a in shown["answers"] if a["status"] >= 500] == []
    silent = [a for a in shown["answers"] if a["status"] >= 400 and not a["error"]]
    assert silent == []


def test_a_gap_in_the_reference_figures_is_not_blamed_on_eia(shown):
    """EIA does publish US stocks. The small set leaves them out, and the inventory screen has to say so."""
    ours = [a["error"] for a in shown["answers"] if a["path"].startswith("/api/inventory/") and a["status"] == 404]
    assert any("small reference set has no weekly" in e for e in ours) and not any("EIA does not publish" in e for e in ours), ours


def test_barrel_says_that_these_are_not_current_figures(shown):
    assert shown["meta"]["reference_set"] == "September to December 2026"
    assert any("not current data" in note for note in shown["checks"]["notes"])
    assert shown["meta"]["checks_passed"] == shown["meta"]["checks_total"]


def test_no_model_is_trained_on_the_reference_figures(shown):
    assert shown["trained"] == 1
    fan = next(a for a in shown["answers"] if a["path"] == "/api/forecast/fan")
    assert fan["status"] == 404


def test_it_holds_only_the_figures_of_the_brief(tmp_path):
    settings = dataclasses.replace(get_settings(), data_dir=tmp_path)
    settings.reference_dir.mkdir()
    for name in (FILE, "eia_series_map.csv"):
        shutil.copy2(get_settings().reference_dir / name, settings.reference_dir / name)
    build_reference_set(settings)
    given = pd.DataFrame(json.loads((settings.reference_dir / FILE).read_text(encoding="utf-8"))["observations"])
    kept = CuratedStore(settings).read("obs")
    assert len(kept) == len(given)
    wanted = {(k, pd.Timestamp(p)): v for k, p, v in zip(given.key, given.period, given.value)}
    native = {(k, p): v for k, p, v in zip(kept.key, kept.period, kept.native)}
    assert native == pytest.approx(wanted)


def test_it_never_replaces_downloaded_data(tmp_path):
    settings = dataclasses.replace(get_settings(), data_dir=tmp_path)
    store = CuratedStore(settings)
    with store.build() as build:
        build.write("series", pd.DataFrame({"key": ["W.stocks_end.CRUDE.US"]}))
    live = store.current_version()
    with pytest.raises(ValueError, match="Downloaded data is in use"):
        build_reference_set(settings)
    assert store.current_version() == live


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps(ask_everything()), encoding="utf-8")
