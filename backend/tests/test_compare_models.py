"""New models are held against the old ones on the same past reports, and a step back is named first."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "site"))

import compare_models as C  # noqa: E402

WEEKS = pd.date_range("2021-01-01", periods=260, freq="W-FRI")


def model(root: Path, version: str, miss: float, weeks: pd.DatetimeIndex = WEEKS) -> None:
    """A model for two series that always misses by ``miss``. The simple rule misses by 4."""
    folder = root / "weekly" / "stocks" / version
    folder.mkdir(parents=True)
    keys = ("W.stocks_end.DISTILLATE.US", "W.stocks_end.DISTILLATE.P1")
    card = {"label": "Closing stocks", "test_start": "2022-01-01", "models": [{"key": k, "name": f"Distillate stocks, {k[-2:]}", "horizon": h, "model": "blend", "rule": "last_value"} for k in keys for h in (1, 4)]}
    (folder / "card.json").write_text(json.dumps(card), encoding="utf-8")
    actual = 100 + np.arange(len(weeks), dtype=float)
    # Before 2022 the model misses by much more. Those years were used to choose it, so they do not count.
    error = np.where(weeks < "2022-01-01", 50.0, miss)
    pd.concat([pd.DataFrame({"key": k, "horizon": h, "week": weeks, "actual": actual, "blend": actual + error, "last_value": actual - 4}) for k in keys for h in (1, 4)]).to_parquet(folder / "backtest.parquet")
    (root / "weekly" / "stocks" / "CURRENT").write_text(version, encoding="utf-8")


@pytest.mark.parametrize(("new", "first", "change"), [(1.9, "**No model misses by clearly more than before.**", "-5.0%"), (3.0, "**Look closely: Closing stocks misses by more than before.**", "+50.0%")])
def test_old_and_new_models_meet_on_the_same_reports(tmp_path, new, first, change):
    model(tmp_path / "old", "stocks-1", 2.0)
    model(tmp_path / "new", "stocks-2", new, WEEKS[20:].append(pd.date_range(WEEKS[-1] + pd.Timedelta(weeks=1), periods=52, freq="W-FRI")))
    text = C.report(tmp_path / "old", tmp_path / "new")
    shared = int((WEEKS >= "2022-01-01").sum())
    assert text.startswith(first) and f"| Weekly forecasts: Closing stocks | {shared} | {change} |" in text
    assert f"| {100 * (new / 4 - 1):+.1f}% |" in text, "and against the simple rule"
    assert "Distillate stocks, US, 4 weeks ahead" in text


def test_models_that_were_not_trained_again_are_named(tmp_path):
    model(tmp_path / "old", "stocks-1", 2.0)
    shutil.copytree(tmp_path / "old", tmp_path / "new")
    text = C.report(tmp_path / "old", tmp_path / "new")
    assert text.startswith("**No model was trained again.**") and "Not trained again: weekly/stocks." in text


@pytest.mark.data
def test_the_models_in_use_can_be_compared(tmp_path):
    """The real files have the form that this comparison expects, and a model is as good as itself."""
    root = ROOT / "data" / "models"
    for name, folder in C.live(root).items():
        if (folder / "backtest.parquet").exists():
            card, table = C.misses(folder)
            assert table["miss"].notna().any() and set(table["horizon"]) == {e["horizon"] for e in card["models"]}
            assert C.compare(name, folder, folder).change == 1
