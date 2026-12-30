"""Does a second training give the same models? Compare every stored figure of two trainings.

    ./.venv/Scripts/python.exe -X utf8 tools/repeat_training.py                      train everything again, then compare. It takes as long as a training
    ./.venv/Scripts/python.exe -X utf8 tools/repeat_training.py --only nowcast       one or more stages
    ./.venv/Scripts/python.exe -X utf8 tools/repeat_training.py --with FOLDER        compare with models that were trained elsewhere, without a new training

The second training runs in a folder of its own, so the models in use stay as they are. The result goes to
``data/models/repeated.json``, and MODEL_VALIDATION.md quotes it.

A repeat proves something only on the same figures. So a model that learned from other ones is left out, and the script says so.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import barrel  # noqa: E402, F401  First: it limits the memory that numpy and pandas reserve
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from barrel import training  # noqa: E402
from barrel.config import get_settings  # noqa: E402
from barrel.forecasting.registry import utc_now  # noqa: E402
from barrel.store.curated import CuratedStore  # noqa: E402
from barrel.store.raw import atomic_write_json  # noqa: E402

RESULT = "repeated.json"
#: What a card says about the moment and the tools of its training, and not about its result.
ORIGIN = {"version", "created_at", "trained_at", "seconds", "dataset", "dataset_version", "weekly_models", "first_report", "before", "packages", "code_fingerprint", "code_files"}
#: What a card says about the figures behind a model. Without these, two trainings on the same dataset count as comparable.
FIGURES = ("data_fingerprint", "data", "release_times")
#: Where each stage keeps its models.
FOLDERS = {"forecasts": ("weekly", "forward"), "nowcast": ("nowcast",), "fairvalue": ("fairvalue",), "signals": ("signals",)}


@dataclass
class Compared:
    """Two trainings of one set of models."""

    stage: str
    name: str                               # such as weekly/stocks
    first: str                              # version, or the time of the training
    second: str
    figures: int = 0                        # everything that both hold: predictions, errors, fitted numbers and names
    different: int = 0
    largest: float = 0.0                    # largest difference, as a share of the larger figure
    note: str = ""                          # why the two were not compared


def _arrays(a: np.ndarray, b: np.ndarray, into: Compared) -> None:
    if a.shape != b.shape:
        size = max(a.size, b.size)
        into.figures, into.different, into.largest = into.figures + size, into.different + size, 1.0
        return
    into.figures += a.size
    if a.dtype.kind not in "fiub" or b.dtype.kind not in "fiub":
        into.different += int(np.sum(a.astype(str) != b.astype(str)))
        return
    a, b = a.astype(float), b.astype(float)
    apart = ~((a == b) | np.isnan(a) & np.isnan(b))
    into.different += int(apart.sum())
    if apart.any():
        share = np.abs(a - b)[apart] / np.maximum(np.abs(a), np.abs(b))[apart]
        into.largest = max(into.largest, float(np.where(np.isfinite(share), share, 1.0).max()))


def _values(a: Any, b: Any, into: Compared) -> None:
    """Two parts of a card, down to the single figure."""
    number = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if isinstance(a, dict) and isinstance(b, dict):
        for key in (a.keys() & b.keys()) - ORIGIN:              # a newer version of BARREL can write more on a card
            _values(a[key], b[key], into)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for x, y in zip(a, b):
            _values(x, y, into)
    elif number(a) and number(b):
        _arrays(np.array([a]), np.array([b]), into)
    else:
        into.figures, into.different = into.figures + 1, into.different + (a != b)


def _files(first: Path, second: Path, into: Compared) -> None:
    for path in sorted(p for p in first.iterdir() if p.suffix in {".json", ".npz", ".parquet"}):
        other = second / path.name
        if not other.exists():
            into.note = f"The second training has no {path.name}."
        elif path.suffix == ".parquet":
            a, b = pd.read_parquet(path), pd.read_parquet(other)
            for column in dict.fromkeys([*a, *b]):
                _arrays(*(t[column].to_numpy() if column in t else np.array([]) for t in (a, b)), into)
        elif path.suffix == ".npz":
            with np.load(path) as a, np.load(other) as b:
                for name in dict.fromkeys([*a.files, *b.files]):
                    _arrays(*(t[name] if name in t.files else np.array([]) for t in (a, b)), into)
        else:
            _values(*(json.loads(p.read_text(encoding="utf-8")) for p in (path, other)), into)


def _pairs(first: Path, second: Path, kinds: tuple[str, ...]) -> Iterator[tuple[str, Path, Path]]:
    """The same models in both folders: the version in use where a model has versions, else the whole folder."""
    for kind in kinds:
        pointers = sorted((first / kind).glob("*/CURRENT"))
        for pointer in pointers:
            other = second / pointer.relative_to(first)
            if other.exists():
                yield f"{kind}/{pointer.parent.name}", *(p.parent / p.read_text(encoding="utf-8").strip() for p in (pointer, other))
        if not pointers and (first / kind).is_dir() and (second / kind).is_dir():
            yield kind, first / kind, second / kind


def _card(folder: Path) -> dict:
    """What a set of models says about itself. A folder without a card has one or more reports, and the first of them speaks for it."""
    path = folder / "card.json" if (folder / "card.json").exists() else next(iter(sorted(folder.glob("*.json"))), None)
    return json.loads(path.read_text(encoding="utf-8")) if path else {}


def compare(first: Path, second: Path, stages: list[str]) -> list[Compared]:
    """Both folders have the layout of ``data/models``."""
    out = []
    for stage in stages:
        for name, a, b in _pairs(first, second, FOLDERS[stage]):
            one, two = _card(a), _card(b)
            called = [str(card.get("version") or card.get("trained_at") or card.get("created_at") or "") for card in (one, two)]
            row = Compared(stage, name, *called)
            if called[0] == called[1]:
                row.note = "Both folders hold the same training."
            elif any(one.get(k) != two.get(k) for k in FIGURES):
                row.note = "The two learned from different figures."
            else:
                _files(a, b, row)
            out.append(row)
    return out


def train_again(stages: list[str], folder: Path) -> Path:
    """Train in a data folder that holds only the live dataset and the reference files. Returns its models."""
    live, version = get_settings(), CuratedStore().current_version()
    shutil.copytree(live.curated_dir / version, folder / "curated" / version)
    (folder / "curated" / "CURRENT").write_text(version, encoding="utf-8")
    shutil.copytree(live.reference_dir, folder / "reference")
    for stage in (s for s in training.STAGES if s.name in stages):
        print(f"\nTraining again: {stage.what}", flush=True)
        if subprocess.run(training.command(stage), cwd=ROOT / "backend", env={**os.environ, "BARREL_DATA_DIR": str(folder)}, check=False).returncode:
            raise SystemExit(f"The second training of this stage failed: {stage.name}.")
    return folder / "models"


def save(rows: list[Compared], path: Path) -> None:
    """Add the new results. Models that were not compared this time keep the earlier one."""
    fresh = [{**asdict(r), "at": utc_now().isoformat()} for r in rows if not r.note]
    before = json.loads(path.read_text(encoding="utf-8"))["models"] if path.exists() else []
    kept = [m for m in before if m["name"] not in {m["name"] for m in fresh}]
    atomic_write_json(path, {"models": sorted([*kept, *fresh], key=lambda m: (list(FOLDERS).index(m["stage"]), m["name"]))})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", nargs="+", choices=list(FOLDERS), default=list(FOLDERS), metavar="STAGE", help="stages to compare: " + ", ".join(FOLDERS))
    p.add_argument("--with", dest="other", type=Path, metavar="FOLDER", help="models from another training, in the layout of data/models")
    args = p.parse_args(argv)
    live = get_settings().models_dir
    with tempfile.TemporaryDirectory(prefix="barrel-repeat-", ignore_cleanup_errors=True) as folder:
        rows = compare(live, args.other or train_again(args.only, Path(folder)), args.only)
    for r in rows:
        print(f"{r.name:26} {r.note or f'{r.figures:>11,} figures, {r.different:,} different' + (f', by {100 * r.largest:.2g}% at most' if r.different else '')}")
    save(rows, live / RESULT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
