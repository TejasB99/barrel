"""Versioned analytical tables.

Each build writes a complete set of Parquet tables into its own folder. Only when
every validation passes does the ``CURRENT`` pointer move to it. Readers follow
the pointer, so they see either the old complete dataset or the new one, never a
mixture, and a failed build leaves the last valid dataset untouched.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

import pandas as pd

from ..config import Settings, get_settings
from .frames import has_table, read_table
from .raw import atomic_write_bytes, atomic_write_json, replace_when_free

log = logging.getLogger("barrel.curated")
KEEP_VERSIONS = 5       # small on disk, and a long-running reader keeps its version while new ones are published
#: Texts that repeat up to two million times. They are read as categories, which takes a third of the time and a fifth of the memory.
REPEATED = {"obs": ["key", "flag"], "trade_obs": ["key", "flag"]}
VERSION_FORMAT = "v%Y%m%dT%H%M%SZ"
VERSION_NAME = re.compile(r"v\d{8}T\d{6}Z")


class NoCuratedData(RuntimeError):
    """No validated dataset has been published yet."""


class MissingTable(LookupError, FileNotFoundError):
    """The live dataset does not hold this table: its source has never been downloaded, or this is the small reference set."""


class BuildRejected(RuntimeError):
    """The new dataset failed validation and was not published."""


def in_words(checks: list[dict]) -> str:
    """Checks with what each one found, for a message."""
    return "; ".join(f"{c['name']} ({c['detail']})" if c["detail"] else c["name"] for c in checks)


class DatasetBuild:
    """A dataset being written. Published only if the ``with`` block succeeds."""

    def __init__(self, folder: Path, version: str):
        self.folder, self.version = folder, version
        self.report: dict = {"version": version, "tables": {}, "checks": [], "sources": {}, "warnings": [], "notes": []}

    def write(self, table: str, df: pd.DataFrame) -> None:
        df.to_parquet(self.folder / f"{table}.parquet", index=False, compression="zstd")
        self.report["tables"][table] = {"rows": int(len(df)), "columns": list(map(str, df.columns))}

    def check(self, name: str, ok: bool, detail: str = "", *, critical: bool = True) -> bool:
        """Record a validation result. A failed critical check blocks publication."""
        self.report["checks"].append({"name": name, "ok": bool(ok), "critical": critical, "detail": detail})
        if not ok:
            log.warning("Check failed (%s): %s %s", "critical" if critical else "warning", name, detail)
        return ok

    @property
    def failures(self) -> list[dict]:
        return [c for c in self.report["checks"] if c["critical"] and not c["ok"]]


class CuratedStore:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.root = self.settings.curated_dir
        self.pointer = self.root / "CURRENT"

    def current_version(self) -> str:
        if not self.pointer.exists():
            raise NoCuratedData("No dataset has been built. Run ./refresh.ps1 first.")
        version = self.pointer.read_text(encoding="utf-8").strip()
        if not (self.root / version).is_dir():
            raise NoCuratedData(f"Dataset {version} is missing from disk. Run ./refresh.ps1.")
        return version

    def versions(self) -> list[str]:
        if not self.root.exists():
            return []
        return sorted(p.name for p in self.root.iterdir() if p.is_dir() and VERSION_NAME.fullmatch(p.name))

    def folder(self, version: str | None = None) -> Path:
        return self.root / (version or self.current_version())

    def has(self, table: str, version: str | None = None) -> bool:
        return has_table(self.folder(version) / f"{table}.parquet")

    def read(self, table: str, version: str | None = None, columns: list[str] | None = None, filters: list[tuple] | None = None) -> pd.DataFrame:
        path = self.folder(version) / f"{table}.parquet"
        if not has_table(path):
            raise MissingTable(f"The data on this computer has no {table.replace('_', ' ')}. Run refresh.ps1 to download it.")
        return read_table(path, columns, filters=filters, read_dictionary=REPEATED.get(table))

    def report(self, version: str | None = None) -> dict:
        return json.loads((self.folder(version) / "build_report.json").read_text(encoding="utf-8"))

    def add_warning(self, message: str) -> None:
        """Add to the report of the live dataset. For a step that can run only after publication."""
        report = self.report()
        report["warnings"].append(message)
        atomic_write_json(self.folder() / "build_report.json", report)

    @contextmanager
    def build(self) -> Iterator[DatasetBuild]:
        """Write a new version. It goes live only if no critical check fails."""
        started = datetime.now(timezone.utc)
        version = self._new_version(started)
        staging = self.root / f".staging-{version}"
        staging.mkdir(parents=True)
        build = DatasetBuild(staging, version)
        try:
            yield build
            build.report["seconds"] = round((datetime.now(timezone.utc) - started).total_seconds(), 1)
            if build.failures:
                atomic_write_json(self.root / "last_failed_build.json", build.report)
                raise BuildRejected(f"New dataset not published. Failed checks: {in_words(build.failures)}")
            atomic_write_json(staging / "build_report.json", build.report)
            replace_when_free(staging, self.root / version)
            atomic_write_bytes(self.pointer, version.encode("utf-8"))
            log.info("Published dataset %s", version)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        self._prune()

    def _new_version(self, now: datetime) -> str:
        """A name from the clock that sorts after every existing version, even if the clock was set back."""
        existing = self.versions()
        if existing:
            latest = datetime.strptime(existing[-1], VERSION_FORMAT).replace(tzinfo=timezone.utc)
            now = max(now, latest + timedelta(seconds=1))
        return now.strftime(VERSION_FORMAT)

    def clear_leftovers(self) -> None:
        """Remove half-built folders from a build that was killed. Call only while holding the build lock."""
        for path in self.root.glob(".staging-v*"):
            log.warning("Removing %s, left by a build that did not finish.", path.name)
            shutil.rmtree(path, ignore_errors=True)

    def _prune(self) -> None:
        """Remove versions this store created, beyond the most recent few."""
        current = self.current_version()
        for name in self.versions()[:-KEEP_VERSIONS]:
            if name != current:
                shutil.rmtree(self.root / name, ignore_errors=True)
