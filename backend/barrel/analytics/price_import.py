"""Prices the user brings in from their own licensed sources.

A file has one price on each line and these four columns, in any order:

    date,series,value,unit
    2026-12-22,NYH RBOB barge,2.3150,$/gal

Files stay on this computer, under ``data/user/prices/``. Nothing here opens a network
connection. A file is saved only if every line in it is valid, so a bad file never leaves a
half-updated series behind.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import pandas as pd

from ..core.units import convert_price
from ..store.raw import atomic_write_bytes, atomic_write_json

COLUMNS = ("date", "series", "value", "unit")
MAX_BYTES = 5_000_000
MAX_ROWS = 200_000
MAX_SERIES = 100
MAX_PROBLEMS = 25
#: Above this, a price is almost certainly in the wrong unit.
CEILING_PER_BARREL = 1000.0
#: Marks an imported series wherever a price id is expected.
PREFIX = "user:"
SOURCE = "your file"

_UNITS = {
    "$/bbl": "$/bbl", "usd/bbl": "$/bbl", "us$/bbl": "$/bbl", "$/b": "$/bbl", "$/barrel": "$/bbl",
    "$/gal": "$/gal", "usd/gal": "$/gal", "us$/gal": "$/gal", "$/gallon": "$/gal",
    "c/gal": "c/gal", "cpg": "c/gal", "¢/gal": "c/gal", "cents/gal": "c/gal", "usc/gal": "c/gal", "cents/gallon": "c/gal",
}
_NAME = re.compile(r"[^\W_][\w .,()&/+%'\-]{0,59}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Problem:
    line: int                       # line in the file, counting the header as 1
    text: str


@dataclass
class Parsed:
    """A checked file. It can be saved only when ``problems`` is empty."""

    series: dict[str, pd.DataFrame] = field(default_factory=dict)      # id -> period, value
    names: dict[str, str] = field(default_factory=dict)
    units: dict[str, str] = field(default_factory=dict)
    rows: int = 0
    blank_values: int = 0
    repeated: int = 0
    problems: list[Problem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _count(n: int, noun: str) -> str:
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


def series_id(name: str) -> str:
    """A safe identifier from a series name. Only letters, digits and hyphens reach the disk."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "series-" + hashlib.sha256(name.encode()).hexdigest()[:8]


def parse(text: str, today: date | None = None) -> Parsed:
    """Read and check a file. Whole-file mistakes raise ``ValueError``; mistakes on one line are listed with its number."""
    if len(text.encode("utf-8", "replace")) > MAX_BYTES:
        raise ValueError(f"The file is larger than {MAX_BYTES // 1_000_000} MB. Split it into smaller files.")
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise ValueError("The file is empty.")
    if "\0" in text:
        raise ValueError("This is not a text file. Save the sheet as CSV first.")
    header_line = text.lstrip().splitlines()[0]
    delimiter = max(",;\t", key=header_line.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = [h.strip().lower() for h in next((r for r in reader if any(c.strip() for c in r)), [])]
    missing = [c for c in COLUMNS if c not in header]
    if missing:
        raise ValueError(f"The first line must name the columns {', '.join(COLUMNS)}. Missing: {', '.join(missing)}.")
    if len(set(header)) != len(header):
        raise ValueError("The first line names a column twice.")
    at = {c: header.index(c) for c in COLUMNS}
    latest = (today or datetime.now(timezone.utc).date()) + timedelta(days=1)

    out, seen = Parsed(), {}
    try:
        for cells in reader:
            if not any(c.strip() for c in cells):
                continue
            out.rows += 1
            if out.rows > MAX_ROWS:
                raise ValueError(f"The file has more than {MAX_ROWS:,} lines. Split it into smaller files.")
            _read_line(out, seen, cells, at, reader.line_num, latest)
            if len(out.problems) >= MAX_PROBLEMS:
                out.problems.append(Problem(reader.line_num, f"Stopped after {MAX_PROBLEMS} problems. Fix these first, then try again."))
                break
    except csv.Error as e:
        raise ValueError(f"The file could not be read as CSV: {e}.") from None
    if not out.rows:
        raise ValueError("The file has column names but no prices.")
    if len(out.names) > MAX_SERIES:
        raise ValueError(f"The file has more than {MAX_SERIES} series. Split it into smaller files.")
    points = pd.DataFrame([(sid, d, v) for (sid, d), v in seen.items()], columns=["id", "period", "value"])
    points["period"] = pd.to_datetime(points["period"])
    found = {str(sid): frame[["period", "value"]].reset_index(drop=True) for sid, frame in points.sort_values("period").groupby("id")}
    for sid in (s for s in out.names if s in found):
        out.series[sid] = found[sid]
        out.warnings += _suspicions(out.names[sid], found[sid]["value"], out.units[sid])
    if out.blank_values:
        out.warnings.append(f"Skipped {_count(out.blank_values, 'line')} with no value. A blank is missing data, not zero.")
    if out.repeated:
        out.warnings.append(f"Skipped {_count(out.repeated, 'line')} that repeated an earlier line exactly.")
    if not out.problems and not out.series:
        raise ValueError("Every value in the file is blank.")
    return out


def _read_line(out: Parsed, seen: dict, cells: list[str], at: dict[str, int], line: int, latest: date) -> None:
    problem = lambda text: out.problems.append(Problem(line, text))
    if len(cells) <= max(at.values()):
        return problem("This line has too few columns.")
    raw_date, name, raw_value, raw_unit = (cells[at[c]].strip() for c in COLUMNS)

    if not _DATE.fullmatch(raw_date):
        return problem(f"Write the date as YYYY-MM-DD. '{raw_date[:20]}' could be read in more than one way.")
    try:
        day = date.fromisoformat(raw_date)
    except ValueError:
        return problem(f"{raw_date} is not a real date.")
    if day > latest:
        return problem(f"{raw_date} is in the future. Import observed prices here, and enter forward prices in the arbitrage worksheet.")
    if day.year < 1970:
        return problem(f"{raw_date} is too early. Prices before 1970 are not supported.")

    if not _NAME.fullmatch(name):
        return problem("Give the series a name of 1 to 60 letters, digits, spaces or simple punctuation.")
    sid = series_id(name)
    if out.names.setdefault(sid, name) != name:
        return problem(f"'{name}' and '{out.names[sid]}' are too similar. Use exactly the same name, or make them clearly different.")

    unit = _UNITS.get(raw_unit.lower().replace(" ", ""))
    if unit is None:
        return problem(f"Unknown unit '{raw_unit[:20]}'. Use $/bbl, $/gal or c/gal.")
    if out.units.setdefault(sid, unit) != unit:
        return problem(f"'{name}' uses both {out.units[sid]} and {unit}. Use one unit for each series.")

    if raw_value == "":
        out.blank_values += 1
        return None
    try:
        value = float(raw_value) if re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", raw_value) else math.nan
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        return problem(f"'{raw_value[:20]}' is not a number. Use digits and a decimal point only.")
    per_barrel = convert_price(value, unit, "$/bbl")
    if abs(per_barrel) > CEILING_PER_BARREL:
        return problem(f"{raw_value} {unit} equals ${per_barrel:,.0f} a barrel. Check the unit.")

    if (sid, day) in seen:
        if seen[sid, day] != value:
            return problem(f"'{name}' has two different values for {raw_date}.")
        out.repeated += 1
        return None
    seen[sid, day] = value
    return None


def _suspicions(name: str, values: pd.Series, unit: str) -> list[str]:
    """Things that are allowed but worth a second look."""
    out = []
    if (values <= 0).any():
        out.append(f"{name}: {_count(int((values <= 0).sum()), 'price')} at or below zero.")
    ratio = (values / values.shift(1)).where((values > 0) & (values.shift(1) > 0))
    jumps = int(((ratio > 3) | (ratio < 1 / 3)).sum())
    if jumps:
        out.append(f"{name}: the price tripled or fell by two thirds between neighbouring dates {_count(jumps, 'time')}. Check that the unit is {unit} throughout.")
    return out


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Imported:
    """One saved series."""

    id: str                         # with the prefix, as used in the interface
    name: str
    unit: str
    rows: int
    start: str
    end: str
    imported_at: str
    file: str | None
    sha256: str


class UserPrices:
    """Imported prices on disk: one CSV for each series and an index."""

    _lock = threading.Lock()

    def __init__(self, folder: Path, until: date | None = None):
        """``until`` hides every price after that day."""
        self.folder, self.until = folder, until
        self._index = folder / "index.json"

    def _read_index(self) -> dict[str, dict]:
        if not self._index.exists():
            return {}
        try:
            return json.loads(self._index.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            raise ValueError("The list of your imported prices is damaged. Delete the folder data/user/prices and import your files again.") from None

    def list(self) -> list[Imported]:
        return [Imported(id=PREFIX + sid, **info) for sid, info in sorted(self._read_index().items(), key=lambda x: x[1]["name"].lower())]

    def fingerprint(self) -> str:
        """Changes whenever an import changes, so cached results can depend on it."""
        return hashlib.sha256(self._index.read_bytes()).hexdigest()[:16] if self._index.exists() else ""

    def info(self, id_: str) -> Imported:
        found = next((s for s in self.list() if s.id == id_), None)
        if found is None:
            raise LookupError(f"There is no imported series called {id_.removeprefix(PREFIX)}.")
        return found

    def read(self, id_: str, unit: str | None = None, as_of: datetime | None = None) -> pd.Series:
        """One imported series. With ``as_of``, each price counts as known from the day it carries."""
        info = self.info(id_)
        try:
            s = _load(self.folder / f"{id_.removeprefix(PREFIX)}.csv", info.sha256)
        except (FileNotFoundError, _Changed):
            raise ValueError(f"The stored file for {info.name} is missing or was changed outside BARREL, so its prices are not shown. "
                             "Import it again and choose to replace the stored dates, or delete it.") from None
        for last in (as_of and as_of.date(), self.until):
            s = s[s.index <= pd.Timestamp(last)] if last else s
        return s if unit is None or unit == info.unit else convert_price(s, info.unit, unit)

    def save(self, parsed: Parsed, file: str | None = None, replace_all: bool = False) -> list[dict]:
        """Store a checked file. New dates are added, and a repeated date takes the new value unless ``replace_all`` starts afresh."""
        if parsed.problems:
            raise ValueError("The file has problems, so nothing was saved.")
        with self._lock:
            index, report = self._read_index(), []
            for sid, frame in parsed.series.items():
                new = pd.Series(frame["value"].to_numpy(dtype=float), index=pd.DatetimeIndex(frame["period"]))
                old = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
                if sid in index and not replace_all:
                    old = self.read(PREFIX + sid, unit=parsed.units[sid])
                shared = old.index.intersection(new.index)
                changed = int((~(old.reindex(shared) - new.reindex(shared)).abs().le(1e-9)).sum())
                merged = new.combine_first(old).sort_index() if len(old) else new
                body = "date,value\n" + "".join(f"{d:%Y-%m-%d},{v!r}\n" for d, v in zip(merged.index, merged.tolist()))
                data = body.encode("utf-8")
                atomic_write_bytes(self.folder / f"{sid}.csv", data)
                index[sid] = {"name": parsed.names[sid], "unit": parsed.units[sid], "rows": int(len(merged)), "start": f"{merged.index[0]:%Y-%m-%d}",
                              "end": f"{merged.index[-1]:%Y-%m-%d}", "imported_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                              "file": _file_label(file), "sha256": hashlib.sha256(data).hexdigest()}
                report.append({"id": PREFIX + sid, "added": int(len(merged) - len(old)), "changed": changed})
            atomic_write_json(self._index, index)
        return report

    def remove(self, id_: str) -> None:
        with self._lock:
            info, index = self.info(id_), self._read_index()
            sid = info.id.removeprefix(PREFIX)
            index.pop(sid)
            atomic_write_json(self._index, index)
            (self.folder / f"{sid}.csv").unlink(missing_ok=True)


class _Changed(Exception):
    """A stored file no longer matches the checksum taken when it was saved."""


@lru_cache(maxsize=MAX_SERIES)
def _load(path: Path, sha256: str) -> pd.Series:
    """One stored file, checked against the checksum in the index. Treat the result as read-only."""
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise _Changed
    frame = pd.read_csv(io.BytesIO(data), parse_dates=["date"])
    return pd.Series(frame["value"].to_numpy(dtype=float), index=pd.DatetimeIndex(frame["date"], name="period"))


def _file_label(name: str | None) -> str | None:
    """The file's own name for display, without any folder."""
    return re.sub(r"[^\w .()\-]", "", re.split(r"[\\/]", name)[-1])[:80] or None if name else None
