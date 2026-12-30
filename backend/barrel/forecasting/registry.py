"""Where trained models live, and how to read them back.

    data/models/weekly/<measure>/CURRENT          name of the live version
    data/models/weekly/<measure>/<version>/
        card.json          what was trained, on what, when, and how well it did
        models.npz         the fitted numbers
        metrics.parquet    error measures for every model, series, horizon and period
        backtest.parquet   every walk-forward forecast, one row for each origin week
    data/models/forward/                           the same idea for the monthly balance

A version is written in full and then switched on by replacing CURRENT, so a reader never
sees half a model and a failed run changes nothing. The two newest versions are kept. A run
that trains several models saves them in one ``Batch``, so they are switched on together.

An estimate in the ledger stands. So the card of a nowcast can name a ``first_report`` that lies
further ahead than the next one. The version called ``before`` on that card serves until then, and
it is kept as well.

``card.json`` holds one entry in ``models`` for each series and horizon: the model in use,
why it was chosen, its settings, the feature list, the training period, the dataset version
and its validation and test errors. Monitoring can read everything it needs from there.
"""

from __future__ import annotations

import io
import json
import shutil
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ..config import Settings, get_settings
from ..store.frames import read_table
from ..store.raw import atomic_write_bytes, atomic_write_json, replace_when_free

KEEP = 2
LARGE = 3_000_000           # bytes. Only the monthly balance is larger: 4.6 MB on disk and 8 MB in memory. The others have 1.3 MB at most
LEFT_BEHIND = 24 * 3600     # seconds after which an unfinished version belongs to a run that was stopped, and not to one that still works


class NotTrained(LookupError):
    """There is no trained model yet."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


@dataclass
class Bundle:
    """One trained version, read from disk on demand."""

    folder: Path

    @property
    def version(self) -> str:
        return self.folder.name.removeprefix(".staging-")

    @cached_property
    def card(self) -> dict[str, Any]:
        return json.loads((self.folder / "card.json").read_text(encoding="utf-8"))

    @cached_property
    def _arrays(self) -> dict[str, np.ndarray]:
        with np.load(self.folder / "models.npz", allow_pickle=False) as data:
            return {k: data[k] for k in data.files}

    def params(self, name: str, keep: bool | None = None) -> dict[str, Any]:
        """A fitted model by name, for example ``h4/ridge/W.stocks_end.JET.US``. Empty if there is none.

        The file stays in memory, because a weekly forecast asks for many small models. ``keep=False`` reads only these numbers and
        forgets them: for a large model that is asked once, and whose result is kept. Without ``keep``, the size of the file decides.
        """
        start = f"{name}/"
        if (self.folder / "models.npz").stat().st_size < LARGE if keep is None else keep:
            out = {k[len(start):]: v for k, v in self._arrays.items() if k.startswith(start)}
        else:
            with np.load(self.folder / "models.npz", allow_pickle=False) as data:
                out = {k[len(start):]: data[k] for k in data.files if k.startswith(start)}
        return {k: (v.item() if v.ndim == 0 else v.tolist() if v.dtype.kind == "U" else v) for k, v in out.items()}

    def table(self, name: str, **kw) -> pd.DataFrame:
        return read_table(self.folder / f"{name}.parquet", **kw)

    def entry(self, key: str, horizon: int) -> dict[str, Any] | None:
        """The card entry for one series and horizon."""
        return self._entries.get((key, horizon))

    @cached_property
    def _entries(self) -> dict[tuple[str, int], dict[str, Any]]:
        return {(m["key"], m["horizon"]): m for m in self.card["models"]}


@lru_cache(maxsize=16)
def _opened(folder: Path) -> Bundle:
    """A live version is never changed, so everybody shares one copy: the files of a model take 5 to 50 ms to read, and up to 8 MB. Treat it as read-only."""
    return Bundle(folder)


class Batch:
    """New versions that go live together, when the ``with`` block ends. If it fails, none does, and the earlier models stay in use.

    Until then only a :class:`Registry` with the same batch sees them.
    """

    def __init__(self) -> None:
        self.waiting: dict[Path, str] = {}      # folder of a model -> its new version

    def __enter__(self) -> Batch:
        return self

    def __exit__(self, failed: type[BaseException] | None, *_: Any) -> None:
        if failed:
            for folder, version in self.waiting.items():
                shutil.rmtree(_staging(folder, version), ignore_errors=True)
        else:
            _go_live(self.waiting)


def _staging(folder: Path, version: str) -> Path:
    return folder / f".staging-{version}"


def _go_live(versions: dict[Path, str]) -> None:
    """Switch to these finished versions, and remove all but the newest few of each model, with what a stopped run has left there."""
    for folder, version in versions.items():
        replace_when_free(_staging(folder, version), folder / version)
    for folder, version in versions.items():
        atomic_write_bytes(folder / "CURRENT", version.encode("utf-8"))
    for folder, version in versions.items():
        serves = json.loads((folder / version / "card.json").read_text(encoding="utf-8")).get("before")
        for old in sorted(p for p in folder.iterdir() if p.is_dir() and p.name.startswith(f"{folder.name}-"))[:-KEEP]:
            if old.name != serves:
                shutil.rmtree(old, ignore_errors=True)
        for left in [p for p in folder.glob(".staging-*") if time.time() - p.stat().st_mtime > LEFT_BEHIND]:
            shutil.rmtree(left, ignore_errors=True)


class Registry:
    def __init__(self, kind: str = "weekly", settings: Settings | None = None, batch: Batch | None = None):
        self.root = (settings or get_settings()).models_dir / kind
        self.batch = batch

    def names(self) -> list[str]:
        return sorted(p.parent.name for p in self.root.glob("*/CURRENT")) if self.root.exists() else []

    def current(self, name: str) -> Bundle:
        """The live version, or the new one of this batch. Raises :class:`NotTrained` if there is none."""
        folder = self.root / name
        if self.batch and folder in self.batch.waiting:
            return Bundle(_staging(folder, self.batch.waiting[folder]))
        pointer = folder / "CURRENT"
        if not pointer.exists():
            raise NotTrained(r"These forecasts have not been trained on this computer yet. Run: .\train.ps1")
        return _opened(folder / pointer.read_text(encoding="utf-8").strip())

    def serving(self, name: str, week: pd.Timestamp) -> Bundle:
        """The version that estimates the report for this week: the live one, or the one before it if the live one starts with a later report."""
        bundle = self.current(name)
        before, first = bundle.card.get("before"), bundle.card.get("first_report")
        if before and week < pd.Timestamp(first) and (self.root / name / before / "card.json").exists():
            older = _opened(self.root / name / before)
            if week > pd.Timestamp(older.card["trained_through"]):          # for a week that both have learned from, the live version has the test
                return older
        return bundle

    def stamp(self) -> tuple[str, ...]:
        """Changes whenever any model is replaced. Use it in cache keys."""
        return tuple(f"{n}:{(self.root / n / 'CURRENT').read_text(encoding='utf-8').strip()}" for n in self.names())

    def cards(self) -> list[dict[str, Any]]:
        """Every live model card entry, with the version it belongs to."""
        return [{**entry, "version": self.current(n).version} for n in self.names() for entry in self.current(n).card["models"]]

    def save(self, name: str, card: dict[str, Any], params: dict[str, dict[str, Any]], tables: dict[str, pd.DataFrame]) -> str:
        """Write a new version and switch to it, now or at the end of the batch. Returns the version."""
        version = utc_now().strftime(f"{name}-%Y%m%dT%H%M%SZ")
        staging = _staging(self.root / name, version)
        staging.mkdir(parents=True, exist_ok=True)
        try:
            flat = {f"{model}/{k}": np.asarray(v) for model, values in params.items() for k, v in values.items()}
            buffer = io.BytesIO()
            np.savez_compressed(buffer, **flat)
            (staging / "models.npz").write_bytes(buffer.getvalue())
            for table, frame in tables.items():
                frame.to_parquet(staging / f"{table}.parquet", index=False, compression="zstd")
            atomic_write_json(staging / "card.json", {"name": name, "version": version, "created_at": utc_now().isoformat(), **card})
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        if self.batch is None:
            _go_live({self.root / name: version})
        else:
            self.batch.waiting[self.root / name] = version
        return version
