"""EIA Open Data bulk files (no API key needed).

``PET.zip`` holds every petroleum series EIA publishes, one JSON object per line.
The file is streamed, never loaded whole, so memory use stays low.
"""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np
import pandas as pd

from ..store.raw import RawFile, RawStore

SOURCE = "eia_bulk"
BASE_URL = "https://www.eia.gov/opendata/bulk"
FILES = {"PET": "PET.zip", "STEO": "STEO.zip"}
SERIES_PAGE = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s={code}&f={freq}"


@dataclass(frozen=True)
class SeriesMeta:
    series_id: str
    name: str
    units: str
    freq: str
    start: str
    end: str
    n: int
    last_updated: str


def _check_zip(data: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if not z.namelist():
            raise ValueError("archive is empty")


def download(store: RawStore, which: str = "PET") -> RawFile:
    name = FILES[which]
    return store.fetch(SOURCE, name, f"{BASE_URL}/{name}", check=_check_zip)


def _lines(path: Path) -> Iterator[bytes]:
    """The lines as they are in the file. Callers skip most of them, so decoding all would only cost time."""
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        yield from io.BufferedReader(f, 1 << 18)


def _series_id(line: bytes) -> str | None:
    """Read the id without parsing the whole line. Bulk lines start with it."""
    if not line.startswith(b'{"series_id":"'):
        return None
    return line[14:line.index(b'"', 14)].decode()


def iter_meta(path: Path) -> Iterator[SeriesMeta]:
    """Metadata for every series in the file."""
    for line in _lines(path):
        if _series_id(line) is None:
            continue
        d = json.loads(line)
        yield SeriesMeta(
            d["series_id"], d.get("name", ""), d.get("unitsshort") or d.get("units") or "", d.get("f", ""),
            str(d.get("start", "")), str(d.get("end", "")), len(d.get("data") or []), d.get("last_updated", ""),
        )


def parse_period(text: str, freq: str) -> pd.Timestamp:
    """EIA period code to the last day it covers."""
    if freq == "A":
        return pd.Timestamp(int(text), 12, 31)
    if freq == "M":
        return pd.Timestamp(int(text[:4]), int(text[4:6]), 1) + pd.offsets.MonthEnd(0)
    if freq == "Q":
        return pd.Timestamp(int(text[:4]), int(text[5]) * 3, 1) + pd.offsets.MonthEnd(0)
    return pd.Timestamp(int(text[:4]), int(text[4:6]), int(text[6:8]))


def _value(raw: object) -> tuple[float, str]:
    """Numeric value and flag. Non-numeric markers become missing with the flag kept, never zero."""
    if raw is None:
        return float("nan"), "missing"
    if isinstance(raw, (int, float)):
        return float(raw), ""
    text = str(raw).strip()
    try:
        return float(text), ""
    except ValueError:
        return float("nan"), text or "missing"


def read_series(path: Path, wanted: set[str]) -> tuple[pd.DataFrame, dict[str, SeriesMeta]]:
    """Observations and metadata for the requested series ids.

    Returns a long table with ``source_series_id, period, value, flag``. Series that
    are not in the file are simply absent from the metadata, so callers can detect them.
    """
    frames: list[pd.DataFrame] = []
    meta: dict[str, SeriesMeta] = {}
    periods: dict[tuple[str, str], np.datetime64] = {}   # the same dates repeat across thousands of series

    def period_of(text: str, freq: str) -> np.datetime64:
        key = (freq, text)
        if key not in periods:
            periods[key] = parse_period(text, freq).to_datetime64()
        return periods[key]

    for line in _lines(path):
        sid = _series_id(line)
        if sid is None or sid not in wanted:
            continue
        d = json.loads(line)
        freq = d.get("f", "")
        data = d.get("data") or []
        meta[sid] = SeriesMeta(
            sid, d.get("name", ""), d.get("unitsshort") or d.get("units") or "", freq,
            str(d.get("start", "")), str(d.get("end", "")), len(data), d.get("last_updated", ""),
        )
        if not data:
            continue
        data.reverse()   # the file lists newest first
        parsed = [_value(v) for _, v in data]
        frames.append(pd.DataFrame({
            "source_series_id": sid,
            "period": np.array([period_of(str(p), freq) for p, _ in data], dtype="datetime64[ns]"),
            "value": np.array([v for v, _ in parsed], dtype=float),
            "flag": [f for _, f in parsed],
        }))
    if not frames:
        empty = pd.DataFrame({"source_series_id": pd.Series(dtype=str), "period": pd.Series(dtype="datetime64[ns]"),
                              "value": pd.Series(dtype=float), "flag": pd.Series(dtype=str)})
        return empty, meta
    return pd.concat(frames, ignore_index=True), meta


def series_url(series_id: str) -> str:
    """Human-readable EIA history page for a bulk series id such as ``PET.WDISTP11.W``."""
    parts = series_id.split(".")
    if len(parts) == 3 and parts[0] == "PET":
        return SERIES_PAGE.format(code=parts[1], freq=parts[2])
    if len(parts) == 3 and parts[0] == "STEO":
        return "https://www.eia.gov/outlooks/steo/data/browser/"
    return "https://www.eia.gov/opendata/"
