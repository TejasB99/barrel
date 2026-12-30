"""The comparison of two trainings must find a single figure that differs, and must not compare what learned from other data."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from barrel.config import PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "tools"))

import repeat_training as R  # noqa: E402


def trained(root: Path, version: str, forecast: float = 5.0, weight: float = 0.5, **card) -> Path:
    folder = root / "nowcast" / "stocks" / version
    folder.mkdir(parents=True)
    about = {"version": version, "created_at": version, "seconds": len(version), "data_fingerprint": "ab", "models": [{"key": "W.a", "test": {"mae": 1.25}, "members": ["ridge"]}]} | card
    (folder / "card.json").write_text(json.dumps(about), encoding="utf-8")
    pd.DataFrame({"key": pd.Categorical(["a", "b", "c"]), "week": pd.date_range("2026-01-02", periods=3), "estimate": [1.0, np.nan, forecast]}).to_parquet(folder / "backtest.parquet")
    np.savez(folder / "models.npz", coef=np.array([weight, 2.0]))
    (root / "nowcast" / "stocks" / "CURRENT").write_text(version, encoding="utf-8")
    return root


def test_two_equal_trainings_hold_the_same_figures(tmp_path):
    [row] = R.compare(trained(tmp_path / "a", "stocks-1"), trained(tmp_path / "b", "stocks-22"), ["nowcast"])
    assert (row.name, row.first, row.second, row.different, row.largest, row.note) == ("nowcast/stocks", "stocks-1", "stocks-22", 0, 0.0, "")
    assert row.figures == 9 + 2 + 4, "nine cells, two weights, and four entries of the card that do not depend on the moment"


@pytest.mark.parametrize(("change", "largest"), [({"forecast": 5.05}, 0.01), ({"weight": 0.25}, 0.5), ({"models": [{"key": "W.a", "test": {"mae": 2.5}, "members": ["ridge"]}]}, 0.5), ({"models": [{"key": "W.a", "test": {"mae": 1.25}, "members": ["forest"]}]}, 0.0)])
def test_one_other_figure_is_found(tmp_path, change, largest):
    [row] = R.compare(trained(tmp_path / "a", "stocks-1"), trained(tmp_path / "b", "stocks-2", **change), ["nowcast"])
    assert row.different == 1 and row.largest == pytest.approx(largest, rel=0.02)


@pytest.mark.parametrize(("version", "card", "words"), [("stocks-2", {"data_fingerprint": "cd"}, "different figures"), ("stocks-1", {}, "same training")])
def test_what_proves_nothing_is_not_counted(tmp_path, version, card, words):
    rows = R.compare(trained(tmp_path / "a", "stocks-1"), trained(tmp_path / "b", version, **card), ["nowcast", "signals"])
    assert len(rows) == 1 and words in rows[0].note and rows[0].figures == 0
    R.save(rows, tmp_path / "repeated.json")
    assert json.loads((tmp_path / "repeated.json").read_text(encoding="utf-8")) == {"models": []}


def test_a_new_result_replaces_the_one_of_the_same_model_only(tmp_path):
    path, row = tmp_path / "repeated.json", lambda name, n: R.Compared("nowcast" if "nowcast" in name else "forecasts", name, "1", "2", figures=n)
    R.save([row("nowcast/stocks", 10), row("weekly/stocks", 20)], path)
    R.save([row("nowcast/stocks", 11)], path)
    assert [(m["name"], m["figures"]) for m in json.loads(path.read_text(encoding="utf-8"))["models"]] == [("weekly/stocks", 20), ("nowcast/stocks", 11)]
