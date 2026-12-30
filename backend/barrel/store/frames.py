"""Tables that numpy and pandas can read without pyarrow.

BARREL keeps its tables as Parquet, and pyarrow reads them. A web browser runs Python too, but pyarrow there is larger than
the rest of the program. So the public edition gives the browser each table as a *frame*: the same rows, columns and types in
a small format of our own. ``tools/site/engine.py`` writes the frames from the Parquet files.

``read_table`` is the one way to open a table. It takes ``name.parquet`` where pyarrow is, and ``name.frame`` where it is not.
Everybody else names the Parquet file and need not know which of the two is there.

A frame is a piece of JSON that describes the columns, then the columns themselves, each packed on its own:

* A figure with few decimals is stored as a whole number and a power of ten. EIA's figures have three decimals at most, so
  this is exact, and the writer proves it for each column. Every other figure is stored bit for bit.
* A text is stored as its position in a list of the different texts.
* A date is stored as the days, or the smallest unit that is exact, since the row before.
* The normalised value of an observation follows from the published one: the same, or divided by 1000, or by the days of the
  month. The frame stores which of the three it is.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np
import pandas as pd

SUFFIX = ".frame"
MAGIC = b"BARREL FRAME 1\n"
LEVEL = 19                          # of zstd: slow to write, and as fast to read as any other
#: How a normalised value follows from the published one, in the order that the frame counts them.
RULES: tuple[Callable[[np.ndarray, np.ndarray], np.ndarray], ...] = (
    lambda native, days: native, lambda native, days: native / 1000.0, lambda native, days: native / days)
#: Units of time from coarse to fine, in nanoseconds.
TICKS = (86_400_000_000_000, 1_000_000_000, 1_000, 1)
MISSING_TIME = np.iinfo(np.int64).min


# ---------------------------------------------------------------------------
# Which file there is
# ---------------------------------------------------------------------------
def table_file(path: Path) -> Path:
    """The file that holds this table here. ``path`` names the Parquet file."""
    return path if path.exists() else path.with_suffix(SUFFIX)


def has_table(path: Path) -> bool:
    return table_file(path).exists()


def tables(folder: Path, pattern: str) -> list[Path]:
    """The tables of a folder whose name fits ``pattern``, such as ``weekly_*``, as the Parquet files they stand for."""
    return sorted({p.with_suffix(".parquet") for kind in (".parquet", SUFFIX) for p in folder.glob(pattern + kind)})


def read_table(path: Path, columns: list[str] | None = None, *, filters: list[tuple[str, str, Any]] | None = None,
               read_dictionary: Iterable[str] | None = None) -> pd.DataFrame:
    """A stored table. ``filters`` are ``(column, "==" or "in", value)`` and must all hold. Columns in ``read_dictionary`` become categories."""
    file = table_file(path)
    if file.suffix != SUFFIX:
        return pd.read_parquet(file, columns=columns, filters=filters, read_dictionary=list(read_dictionary) if read_dictionary else None)
    needed = None if columns is None else list(dict.fromkeys([*columns, *(name for name, _, _ in filters or ())]))
    table = read_frame(file.read_bytes(), needed, read_dictionary or ())
    for name, rule, value in filters or ():
        keep = table[name].isin(list(value)) if rule == "in" else table[name] == value
        table = table[keep.to_numpy(dtype=bool)].reset_index(drop=True)
    return table if columns is None else table[list(columns)]


def largest(path: Path, column: str) -> Any:
    """The largest value of a column, or None if there is no such table or column. A Parquet file answers from its statistics."""
    file = table_file(path)
    if not file.exists():
        return None
    if file.suffix == SUFFIX:
        blob = file.read_bytes()
        if column not in (c["name"] for c in _head(blob)[0]["columns"]):
            return None
        values = read_frame(blob, [column])[column].dropna()
        return values.max() if len(values) else None
    import pyarrow.parquet as pq

    stored = pq.ParquetFile(file)
    if column not in stored.schema_arrow.names:
        return None
    i, meta = stored.schema_arrow.names.index(column), stored.metadata
    stats = [meta.row_group(g).column(i).statistics for g in range(meta.num_row_groups)]
    return max((s.max for s in stats if s is not None and s.has_min_max), default=None)


# ---------------------------------------------------------------------------
# Packing
# ---------------------------------------------------------------------------
def squeeze(data: bytes, level: int = LEVEL) -> bytes:
    """Packed with zstd, which Python has from version 3.14 on. Before that, pyarrow has it."""
    try:
        from compression import zstd            # Python 3.14
    except ImportError:
        import pyarrow as pa

        return pa.Codec("zstd", compression_level=level).compress(data, asbytes=True)
    return zstd.compress(data, level)


def unsqueeze(data: bytes | memoryview, size: int | None = None) -> bytes:
    """The opposite of ``squeeze``. ``size`` is the length of the result. pyarrow is quicker if it knows it."""
    try:
        from compression import zstd
    except ImportError:
        import pyarrow as pa

        return pa.CompressedInputStream(pa.py_buffer(data), "zstd").read() if size is None else pa.decompress(data, size, "zstd", asbytes=True)
    return zstd.decompress(data)


def _planes(a: np.ndarray) -> bytes:
    """The first bytes of all numbers, then all second bytes, and so on. Neighbours are alike, so they pack much better."""
    return a.reshape(-1, 1).view(np.uint8).T.tobytes() if a.itemsize > 1 else a.tobytes()


def _from_planes(data: bytes, dtype: np.dtype, n: int) -> np.ndarray:
    if dtype.itemsize == 1:
        return np.frombuffer(data, dtype=dtype)
    return np.ascontiguousarray(np.frombuffer(data, dtype=np.uint8).reshape(dtype.itemsize, n).T).view(dtype).reshape(n)


def _smallest(a: np.ndarray) -> np.ndarray:
    """The same whole numbers in the smallest type that holds them."""
    low, high = (int(a.min()), int(a.max())) if len(a) else (0, 0)
    kinds = (np.uint8, np.uint16, np.uint32) if low >= 0 else (np.int8, np.int16, np.int32)
    return a.astype(next((k for k in kinds if np.iinfo(k).min <= low and high <= np.iinfo(k).max), np.int64))


class _Writer:
    def __init__(self) -> None:
        self.parts: list[bytes] = []
        self.size = 0

    def add(self, data: bytes) -> list[int]:
        """Where the packed data stands: first byte, length and length when open."""
        packed = squeeze(data)
        at, self.size = self.size, self.size + len(packed)
        self.parts.append(packed)
        return [at, len(packed), len(data)]

    def whole(self, a: np.ndarray) -> dict:
        """Whole numbers, as they are or as steps from one to the next, whichever is smaller."""
        a = a.astype(np.int64)
        ways = [(steps, _smallest(b)) for steps, b in ((False, a), (True, np.diff(a, prepend=np.int64(0))))]
        steps, best = min(ways, key=lambda w: len(squeeze(_planes(w[1]), 3)))      # a quick try shows which way is smaller
        return {"steps": steps, "type": best.dtype.str, "at": self.add(_planes(best))}

    def gaps(self, missing: np.ndarray) -> dict:
        return {"gaps": self.add(np.packbits(missing).tobytes())} if missing.any() else {}


def _digits(v: np.ndarray) -> int | None:
    """The number of decimals that writes every figure exactly, or None."""
    for d in range(7):
        whole = np.round(v * 10.0**d)
        if (np.abs(whole) < 2**53).all() and np.array_equal(whole / 10.0**d, v) and not (np.signbit(v) & (v == 0)).any():
            return d
    return None


def _same(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a == b) & (np.signbit(a) == np.signbit(b)) | np.isnan(a) & np.isnan(b)


def _write_column(w: _Writer, s: pd.Series, plain: bool) -> dict:
    if isinstance(s.dtype, pd.CategoricalDtype):
        return {"kind": "text", "category": not plain, "ordered": bool(s.cat.ordered), "texts": s.cat.categories.tolist(), "codes": w.whole(s.cat.codes.to_numpy())}
    if isinstance(s.dtype, pd.DatetimeTZDtype) or s.dtype.kind == "M":
        zone = str(s.dt.tz) if isinstance(s.dtype, pd.DatetimeTZDtype) else None
        ns = pd.DatetimeIndex(s).as_unit("ns").asi8
        missing = ns == MISSING_TIME
        known = np.where(missing, 0, ns)
        tick = next(t for t in TICKS if not (known % t).any())
        return {"kind": "time", "zone": zone, "tick": tick, "values": w.whole(known // tick), **w.gaps(missing)}
    if s.dtype.kind == "b":
        return {"kind": "bool", "at": w.add(np.packbits(s.to_numpy()).tobytes())}
    if s.dtype.kind in "iu":
        return {"kind": "int", "type": s.dtype.str, "values": w.whole(s.to_numpy())}
    if s.dtype.kind == "f":
        v = s.to_numpy()
        missing = np.isnan(v)
        filled = np.where(missing, 0, v).astype(v.dtype)
        digits = _digits(filled) if v.dtype == np.float64 and np.isfinite(filled).all() else None
        if digits is None:
            return {"kind": "float", "type": v.dtype.str, "at": w.add(_planes(v))}
        return {"kind": "decimal", "digits": digits, "values": w.whole(np.round(filled * 10.0**digits)), **w.gaps(missing)}
    codes, texts = pd.factorize(s.to_numpy(dtype=object), use_na_sentinel=True)
    if not all(isinstance(t, str) for t in texts):
        raise TypeError(f"the column {s.name} holds something other than text")
    return {"kind": "text", "category": False, "texts": list(texts), "codes": w.whole(codes)}


def _follows(df: pd.DataFrame) -> np.ndarray | None:
    """The number of the rule by which ``value`` follows from ``native``, for each row. None if a row follows none of them exactly."""
    if not {"native", "value", "period"} <= set(df.columns) or not (df["native"].dtype == df["value"].dtype == np.float64):
        return None
    native, value, days = df["native"].to_numpy(), df["value"].to_numpy(), pd.DatetimeIndex(df["period"]).days_in_month.to_numpy(dtype=float)
    rule = np.full(len(df), -1, dtype=np.int64)
    for i, work_out in reversed(list(enumerate(RULES))):
        rule[_same(work_out(native, days), value)] = i
    return rule if len(df) and (rule >= 0).all() else None


def frame_bytes(df: pd.DataFrame, plain: Iterable[str] = ()) -> bytes:
    """A table as a frame. ``plain`` names the columns that are text in the Parquet file, although they are categories in ``df`` to save memory.

    The caller compares what ``read_frame`` makes of the result with the table: see ``tools/site/engine.py``.
    """
    index = [] if isinstance(df.index, pd.RangeIndex) and df.index.start == 0 and df.index.step == 1 else [str(n) for n in df.index.names]
    if index:
        df = df.reset_index()
    w, columns, rule = _Writer(), [], _follows(df)
    for name in df.columns:
        packed = {"kind": "follows", "rule": w.whole(rule)} if rule is not None and name == "value" else _write_column(w, df[name], name in set(plain))
        columns.append({"name": str(name), **packed})
    head = json.dumps({"rows": len(df), "index": index, "columns": columns}, ensure_ascii=False, separators=(",", ":")).encode()
    packed_head = squeeze(head)
    return b"".join([MAGIC, len(packed_head).to_bytes(4, "little"), len(head).to_bytes(4, "little"), packed_head, *w.parts])


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def _head(blob: bytes) -> tuple[dict, int]:
    """What the frame says about its columns, and where they start."""
    if not blob.startswith(MAGIC):
        raise ValueError("This file is not a table that BARREL wrote.")
    at = len(MAGIC)
    packed, size = (int.from_bytes(blob[i:i + 4], "little") for i in (at, at + 4))
    end = at + 8 + packed
    return json.loads(unsqueeze(blob[at + 8:end], size)), end


def read_frame(blob: bytes, columns: list[str] | None = None, categories: Iterable[str] = ()) -> pd.DataFrame:
    """The table in a frame. ``columns`` leaves out the others. Texts named in ``categories`` become categories, as with Parquet."""
    head, start = _head(blob)
    n, body, as_categories = head["rows"], memoryview(blob)[start:], set(categories)

    def take(at: list[int]) -> bytes:
        return unsqueeze(body[at[0]:at[0] + at[1]], at[2])

    def whole(c: dict, dtype: Any = np.int64) -> np.ndarray:
        a = _from_planes(take(c["at"]), np.dtype(c["type"]), n)
        return np.cumsum(a, dtype=np.int64).astype(dtype, copy=False) if c["steps"] else a.astype(dtype)

    def gaps(c: dict) -> np.ndarray | None:
        return np.unpackbits(np.frombuffer(take(c["gaps"]), dtype=np.uint8), count=n).astype(bool) if "gaps" in c else None

    def read(c: dict) -> Any:
        kind = c["kind"]
        if kind == "text":
            texts, codes = c["texts"], whole(c["codes"])
            if c["category"] or c["name"] in as_categories:
                return pd.Categorical.from_codes(codes, pd.Index(texts, dtype=object if all(isinstance(t, str) for t in texts) else None), ordered=c.get("ordered", False))
            return np.array([*texts, None], dtype=object)[codes]             # -1, for a missing text, takes the last one
        if kind == "time":
            ns, missing = whole(c["values"]) * c["tick"], gaps(c)
            if missing is not None:
                ns[missing] = MISSING_TIME
            times = pd.DatetimeIndex(ns.view("datetime64[ns]"))
            return times.tz_localize("UTC").tz_convert(c["zone"]) if c["zone"] else times
        if kind == "bool":
            return np.unpackbits(np.frombuffer(take(c["at"]), dtype=np.uint8), count=n).astype(bool)
        if kind == "int":
            return whole(c["values"], np.dtype(c["type"]))
        if kind == "float":
            return _from_planes(take(c["at"]), np.dtype(c["type"]), n)
        v, missing = whole(c["values"], np.float64), gaps(c)
        if c["digits"]:
            v /= 10.0 ** c["digits"]
        if missing is not None:
            v[missing] = np.nan
        return v

    wanted = {c["name"]: c for c in head["columns"] if columns is None or c["name"] in {*columns, *head["index"]}}
    done: dict[str, Any] = {}
    for name, c in wanted.items():
        if c["kind"] != "follows":
            done[name] = read(c)
    for name, c in wanted.items():
        if c["kind"] == "follows":
            by_name = {x["name"]: x for x in head["columns"]}
            native, period = (done[x] if x in done else read(by_name[x]) for x in ("native", "period"))
            rule, days = whole(c["rule"]), pd.DatetimeIndex(period).days_in_month.to_numpy(dtype=float)
            done[name] = np.select([rule == i for i in range(len(RULES))], [work_out(native, days) for work_out in RULES])
    order = [c["name"] for c in head["columns"] if c["name"] in done]
    table = pd.DataFrame({name: done[name] for name in order}, copy=False)
    if head["index"]:
        table = table.set_index(head["index"])
        table.index.names = [None if x == "index" else x for x in head["index"]]
    return table
