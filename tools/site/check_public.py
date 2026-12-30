"""Search a finished site for figures that BARREL may not pass on.

    ./.venv/Scripts/python.exe -X utf8 tools/site/check_public.py output/site
    ./.venv/Scripts/python.exe -X utf8 tools/site/check_public.py output/public-data          a public data folder works as well

``data/reference/redistribution.json`` says what belongs to somebody else. This search does not trust the build that left it out. It
opens every file, also inside packed ones and inside the parcels of the engine, and looks for

* a file that a rule keeps at home, or that no rule names;
* a closed series by its name, in a table or beside a figure;
* its figures by value: a run of prices in any row of numbers, in dollars or cents, for a barrel or a gallon, by day, as the average of a
  week or a month, and also as a spread or a crack;
* a single price in an answer, beside its own day;
* a sentence that quotes a market price.

The real prices come from the full dataset, in ``data/`` or in the folder that BARREL_FULL_DATA_DIR names. Without it, the search says
so and fails, because it could not have found much. One case is no fault: on a computer that only ever had the public data, no closed
figure can get into the site. There the search looks for names and sentences, and says that it did.

``check(site)`` gives one sentence for each problem. Exit code 1 means that there is one. A program cannot read a price in a picture.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from collections.abc import Iterable, Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT / "tools"), str(ROOT / "backend"), str(Path(__file__).resolve().parent)) if p not in sys.path]

import barrel  # noqa: E402, F401  First: it limits the memory that numpy and pyarrow reserve
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import audit_public as audit  # noqa: E402
import public_data  # noqa: E402
from barrel.analytics.pricing import PRICES, SPREADS  # noqa: E402
from barrel.store import edition  # noqa: E402

SHOWN = 40                      # sentences. The search counts the rest
LONG = 20                       # figures in a row that prove a copy of a spread, which often has two digits only
#: Pictures, fonts and compiled programs. The source of BARREL's own program is searched with the files of the repository (tools/audit_public.py).
NO_FIGURES = (".png", ".webp", ".jpg", ".woff2", ".wasm", ".so", ".pyc")
#: Python and its packages, which the engine brings along.
LIBRARY = re.compile(r"/site-packages/|/lib/python[\d.]+/|python_stdlib|pyodide")
#: Units of a price. ``$/bbl of crude`` is the unit of a refining margin.
PRICE_UNIT = re.compile(r"^(?:\$|c|cents|dollars)(?:/| a | per )(?:bbl|b|barrel|gal|gallon)\b", re.IGNORECASE)
#: Names of a market with a private price. ``Cracking`` and ``crack the bottoms`` are something else.
MARKET = re.compile(r"\b(?:Brent|WTI|spot|futures?|NYMEX|NYH|USGC|cracks?(?! the)|regrade|New York Harbor|Mont Belvieu)\b")
#: Fields that say what an object of an answer is about, and fields with its day.
TITLES, DAYS = ("name", "label", "title", "text", "statement", "short", "formula"), ("period", "date", "day", "at", "week", "period_end")
#: A field with a number that says nothing about the size of a price: whether a line counts as plus or minus.
NO_SIZE = "sign"
CELL = re.compile(r"\s*[$+]?(-?\d+(?:\.\d+)?)\s*")
ISO = re.compile(r"^(?:19|20)\d\d-\d\d-\d\d")
#: BARREL's name for a price, EIA's code in the outlook, each with the period that a reference adds: ``series:STEO.BREPUUS.M@2026-10-31``.
PRICE_KEY, OUTLOOK_KEY = re.compile(r"\b[DWM]\.price_(?:spot|future\w*)\.[^@\"]+"), re.compile(r"\b(STEO\.[A-Z0-9_$]+\.[MQA])\b(?:@(\d{4}-\d\d-\d\d))?")
#: Figures that a sentence may name beside a market, because they are no price of it: crude at the place of production, and the margin
#: that the worksheet makes from two prices that the reader typed.
NO_PRICE = re.compile(r"at the lease|first purchase|^spot comparison: ", re.IGNORECASE)


# ---------------------------------------------------------------------------
# What must not be there
# ---------------------------------------------------------------------------
def ids_of_closed_series() -> frozenset[str]:
    """EIA's own ids of the closed series, such as ``PET.RWTC.D``."""
    listed = pd.read_csv(ROOT / "data" / "reference" / "eia_series_map.csv", dtype=str)
    listed = listed[listed["component"].str.startswith("price_")]
    return frozenset(x.series_id for x in listed.itertuples() if _verdict(edition.series_item(f"{x.freq}.{x.component}.{x.product}.{x.region}", "price")) == edition.NO)


def first_open_months(folder: Path) -> dict[str, str]:
    """Series of EIA's outlook that are closed in part or as a whole, each with the first month that everybody may have."""
    if not (folder / "steo_series.parquet").exists():
        return {}
    series = pd.read_parquet(folder / "steo_series.parquet", columns=["series_id", "last_updated"])
    issued = pd.to_datetime(series["last_updated"], utc=True).dt.tz_convert("US/Eastern").dt.tz_localize(None).dt.to_period("M").dt.start_time
    return {i: "9999" if verdict == edition.NO else f"{first:%Y-%m-%d}" for i, first in zip(series["series_id"].astype(str), issued) if (verdict := _verdict(f"outlook/{i}")) in (edition.NO, edition.FORECAST)}


class Closed(audit.Prices):
    """The closed figures of the full dataset: prices, spreads and cracks by day, their averages, and the past months of market prices in EIA's outlook."""

    def __init__(self, folder: Path):
        super().__init__(folder.parents[1])
        self.ids, self.first, means = ids_of_closed_series(), first_open_months(folder), {}
        for table in (self.prices, self.spreads):
            days = table.set_axis(pd.to_datetime(table.index))
            means |= {(c, step): m for step in ("W-FRI", "ME") for c, m in days.resample(step).mean().items()}
        self.means = pd.DataFrame({f"{c} {step}": m for (c, step), m in means.items()})
        self.means.index = self.means.index.strftime("%Y-%m-%d")
        rows = [self.means[c].dropna().to_numpy() * unit for c in self.means for unit in self.UNITS]
        if self.first:
            obs = pd.read_parquet(folder / "steo_obs.parquet", columns=["source_series_id", "period", "value"]).sort_values("period")
            ids, month = obs["source_series_id"].astype(str), obs["period"].dt.strftime("%Y-%m-%d")
            for id, first in self.first.items():            # codes with ``_$`` are in dollars a gallon, and the others in dollars a barrel or their own unit
                past = obs.loc[(ids == id) & (month < first), "value"].dropna().to_numpy(dtype=float)
                rows += [past * unit for unit in ((1, 42, 100) if "_$" in id else self.UNITS)]
        for rule, known in self.known.items():
            self.known[rule] = np.unique(np.concatenate([known, *(self._prints(x, *rule) for x in rows)]))
        apart = [t[c].dropna().to_numpy() / 0.42 for t in (self.spreads, self.means[[c for c in self.means if c.split()[0] in SPREADS]]) for c in t]
        self.small = np.unique(np.concatenate([_tenths(x) for x in apart] or [np.array([], "uint64")]))

    def copied(self, columns: Iterable[Iterable[float]]) -> bool:
        """Whether one of these rows holds a run of closed figures.

        A row that is printed with five digits or more must agree in four of them. Slow figures such as the stocks of the Midwest
        often share three digits with some price for a few weeks. A spread often has two digits only, so there it takes a longer run.
        """
        columns = [(c, _digits(c)) for c in (np.asarray(c if isinstance(c, np.ndarray) else list(c), float) for c in columns) if len(c) > 4]
        for digits, length in self.MANY if sum(len(c) for c, _ in columns) > self.LARGE else self.FEW:
            for c, size in columns:
                if len(c) >= length and (digits > 3 or size <= 4) and _shares(self.known[digits, length], self._prints(c, digits, length)):
                    return True
        return any(_shares(self.small, _tenths(c * unit)) for c, size in columns if len(c) >= LONG and size <= 3 for unit in (1, 100, 1 / 0.42))

    def near(self, day: str) -> np.ndarray:
        """Every closed figure of a day, or of the week or month that ends on it, in dollars a barrel."""
        return np.concatenate([t.loc[day].dropna().to_numpy(float) if day in t.index else np.empty(0) for t in (self.prices, self.spreads, self.means)])


class Names:
    """What remains to look for where nobody has the closed figures: names and sentences."""

    def __init__(self, folder: Path):
        self.ids, self.first = ids_of_closed_series(), first_open_months(folder)

    def copied(self, columns: Iterable) -> bool:
        return False

    def near(self, day: str) -> np.ndarray:
        return np.empty(0)

    columns = audit.Prices.columns
    DAY, NUMBER, np = audit.Prices.DAY, audit.Prices.NUMBER, np


@lru_cache(maxsize=None)
def _verdict(item: str) -> str | None:
    rule = edition.rule_for(item)
    return rule.public if rule else None


# ---------------------------------------------------------------------------
# The search
# ---------------------------------------------------------------------------
class Search:
    def __init__(self, closed: Closed | Names):
        self.closed, self.problems = closed, []

    def say(self, f: audit.File, what: str) -> None:
        line = f"{f.name.replace(' > content', '')}: {what}"
        if line not in self.problems:
            self.problems.append(line)

    def look(self, whole: audit.File) -> None:
        for f in audit.opened(whole):
            if not self.may_be_here(f) or f.name.endswith(NO_FIGURES) or LIBRARY.search(f.name) or f.data[:4] in (b"PK\x03\x04", b"\x28\xb5\x2f\xfd") or f.data[:2] == b"\x1f\x8b":
                continue
            if f.name.endswith(".parquet"):
                self.table(f)
            elif f.is_text and (value := _json(f)) is not None:
                self.answer(f, value)
            elif f.is_text:
                self.text(f, f.text)
                self.rows(f, [*self.closed.columns(f), *_columns(f.text)])
            else:
                self.rows(f, self.closed.columns(f) if f.name.endswith(".npy") else _floats(f.data))

    # -- files --------------------------------------------------------------------------------------------------------
    def may_be_here(self, f: audit.File) -> bool:
        item = item_of(f.name)
        if item is None:
            return True
        verdict = _verdict(item)
        if verdict is None:
            self.say(f, f"nobody has decided whether {item} may be passed on. Add a rule to data/reference/redistribution.json")
        elif verdict == edition.NO:
            self.say(f, "a rule keeps this file at home")
        elif verdict == edition.WITHOUT_PRICES and (value := _json(f)) is not None:
            try:
                left = public_data.without_prices(item, value) != value
            except public_data.Undecided:
                left = True
            if left:
                self.say(f, "it still holds the price figures that the public build takes out")
        return verdict not in (None, edition.NO)

    # -- tables and rows of figures -----------------------------------------------------------------------------------
    def table(self, f: audit.File) -> None:
        t = pd.read_parquet(io.BytesIO(f.data))
        for c in t.columns:
            if t[c].dtype.kind in "fiub" or "period" in t and c == "period":
                continue
            for name in pd.unique(t[c].astype(str)):
                if self.is_closed(name):
                    self.say(f, f"the table has rows of the closed series {name}")
        if {"source_series_id", "period"} <= set(t.columns):
            ids = t["source_series_id"].astype(str)
            for id, first in self.closed.first.items():
                if (ids.eq(id) & (t["period"] < first)).any():
                    self.say(f, f"it holds {id} for months before {first}, and those belong to somebody else")
        self.rows(f, self.closed.columns(f))

    def rows(self, f: audit.File, columns: Iterable) -> None:
        if self.closed.copied(columns):
            self.say(f, "it holds a row of market prices")

    # -- texts ---------------------------------------------------------------------------------------------------------
    def text(self, f: audit.File, words: str) -> None:
        """Sentences with a market price. Names of series alone are no secret: BARREL's own program lists them.

        The message leaves the figure out, because it goes into the log of a run, into an issue and onto the page, and everybody can read those.
        """
        for sentence in re.split(r"(?<=[.!?;])\s+|\n", words):
            if ("$" in sentence or "c/gal" in sentence or "cents" in sentence) and self.quotes(sentence):
                self.say(f, f"it quotes a market price: \"{re.sub(r'[0-9]', '#', sentence.strip()[:200])}\"")

    @staticmethod
    def quotes(sentence: str) -> bool:
        raw = sentence.encode()
        return bool(audit.QUOTE.search(raw) or audit.BARE.search(raw)) and not audit.SUPPOSED.search(raw) and not NO_PRICE.search(sentence)

    # -- answers -------------------------------------------------------------------------------------------------------
    def answer(self, f: audit.File, value: Any) -> None:
        dated, hits = 0, 0
        for x, day in _objects(value):
            named = [v for v in x.values() if isinstance(v, str)]
            has_figure = any(_is_number(v) for k, v in x.items() if k != NO_SIZE) or any(isinstance(v, list) and any(map(_is_number, v[:50])) for v in x.values())
            for v in named:
                if len(v) > 400:                            # a document, or a file that the reader can save
                    self.text(f, v)
                    self.rows(f, _columns(v))
                elif has_figure and (".price_" in v or "STEO." in v or "PET." in v) and self.is_closed(v, day):
                    self.say(f, f"it gives a figure of the closed series {v[:80]}")
                elif "$" in v or "c/gal" in v or "cents" in v:
                    self.text(f, v)
            if not (PRICE_UNIT.match(str(x.get("unit") or "")) and has_figure):
                continue
            if str(x.get("id")) in PRICES or str(x.get("id")) in SPREADS:
                self.say(f, f"it gives figures of {x['id']}, which is a market price or a spread of BARREL's price board")
            if _is_number(x.get("value")) and not x.get("ref") and day:
                dated += 1
                hits += (found := self.is_priced(x, day))
                if found and MARKET.search(" ".join(str(x.get(k) or "") for k in TITLES)):
                    self.say(f, f"it gives the market price of {day[:10]} for \"{next(str(x[k]) for k in TITLES if x.get(k))[:80]}\"")
        if hits >= 3 and hits >= 0.2 * dated:
            self.say(f, f"{hits} of its {dated} prices are market prices of their day")
        self.rows(f, audit._json_columns(value))

    def is_closed(self, name: str, day: str | None = None) -> bool:
        """Whether a text is the name of a closed series, for the period that it names itself or that stands beside it."""
        if name in self.closed.ids:
            return True
        if m := PRICE_KEY.search(name):
            return _verdict(edition.series_item(m[0], "price")) == edition.NO
        if m := OUTLOOK_KEY.search(name):
            first = self.closed.first.get(m[1])
            return first is not None and (m[2] or (day or "")[:10] or "9999") < first
        return False

    def is_priced(self, x: dict, day: str) -> bool:
        """Whether a figure equals a closed price of its day, as exactly as it is printed. A short figure such as 2.5 proves nothing."""
        value = abs(float(x["value"]))
        printed = repr(value)
        decimals = len(printed.partition(".")[2]) if "e" not in printed else 0
        if decimals < 2 or len(printed.replace(".", "").strip("0")) < 4:
            return False
        unit = str(x["unit"]).lower()
        scale = (0.42 if unit.startswith(("c/", "cents")) else 42.0) if "gal" in unit else 1.0
        real = np.abs(self.closed.near(day[:10])) / scale
        return bool((np.abs(real - value) <= 0.5001 * 10.0 ** -min(decimals, 6)).any())


def item_of(name: str) -> str | None:
    """What ``redistribution.json`` calls a file of the site or of a data folder. None for files that hold no data of their own."""
    name = name.replace(" > content", "").rsplit(" > ", 1)[-1]
    name = name.removeprefix("public data/").removesuffix(".gz")
    if m := re.match(r"geo/[0-9a-f]{10}/(.+)", name):                  # the site keeps the map files in a folder that is named after their content
        return f"geo/{m[1]}"
    if m := re.match(r"curated/[^/]+/(?!series|obs|trade_series|trade_obs|steo_)([a-z_]+)\.parquet$", name):
        return f"table/{m[1]}"
    return name if name.split("/")[0] in public_data.FOLDERS and "/" in name else None


def _json(f: audit.File) -> Any | None:
    if not f.name.replace(" > content", "").removesuffix(".gz").endswith((".json", ".geojson", ".jsonl")) and f.data[:1] not in (b"{", b"["):
        return None
    try:
        return json.loads(f.text)
    except ValueError:
        try:                                                # one object on each line, as in the ledger
            return [json.loads(line) for line in f.text.splitlines() if line.strip()] or None
        except ValueError:
            return None


def _columns(text: str) -> Iterator[list[float]]:
    """The columns of figures in a text with a table: a CSV file, or a table of a document."""
    lines = text.splitlines()
    for sign in (",", "|", "\t", ";"):
        rows = [cells for line in lines if len(cells := line.split(sign)) > 1]
        if len(rows) < 5:
            continue
        for i in range(max(map(len, rows))):
            column = [float(m[1]) for cells in rows if i < len(cells) and (m := CELL.fullmatch(cells[i]))]
            if len(column) > 4:
                yield column


def _objects(value: Any) -> Iterator[tuple[dict, str | None]]:
    """Every object of an answer, with the day that it or the nearest object around it names."""
    stack: list[tuple[Any, str | None]] = [(value, None)]
    while stack:
        x, day = stack.pop()
        if isinstance(x, dict):
            day = next((v for k in DAYS if isinstance(v := x.get(k), str) and ISO.match(v)), day)
            yield x, day
            stack += [(v, day) for v in x.values() if isinstance(v, (dict, list))]
        elif isinstance(x, list):
            stack += [(v, day) for v in x if isinstance(v, (dict, list))]
            if words := [v for v in x if isinstance(v, str)]:
                yield {str(i): v for i, v in enumerate(words)}, day


def _shares(known: np.ndarray, mine: np.ndarray) -> bool:
    """Whether one of these numbers is in the sorted list of known ones."""
    return bool(len(mine) and len(known) and (known[np.minimum(np.searchsorted(known, mine), len(known) - 1)] == mine).any())


def _tenths(row: np.ndarray) -> np.ndarray:
    """One number for each long run of a row of small figures, read in tenths. Runs that hardly move prove nothing and are left out."""
    if len(row) < LONG:
        return np.array([], "uint64")
    fits = np.isfinite(row) & (np.abs(row) < 1e5)
    runs = np.lib.stride_tricks.sliding_window_view(np.where(fits, np.rint(np.where(fits, row, 0.0) * 10), 0).astype("int64"), LONG)
    moving = (np.diff(np.sort(runs, axis=1), axis=1) != 0).sum(axis=1) >= LONG // 3
    weights = np.array([pow(1_000_003, i, 2 ** 61) for i in range(LONG)], "uint64")
    with np.errstate(over="ignore"):
        return (runs[moving].astype("uint64") * weights).sum(axis=1, dtype="uint64")


def _digits(row: np.ndarray) -> float:
    """How many digits the figures of a row usually have."""
    some = [x for x in row[:24].tolist() if x and np.isfinite(x)]
    return float(np.median([len(repr(abs(x)).partition("e")[0].replace(".", "").strip("0")) for x in some])) if some else 0.0


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _floats(data: bytes) -> Iterator[np.ndarray]:
    """What a binary file holds if it is read as figures, from every place where the first one could start."""
    for kind in ("<f4", "<f8"):
        size = int(kind[2])
        for start in range(size):
            with np.errstate(invalid="ignore", over="ignore"):
                row = np.frombuffer(data, kind, count=(len(data) - start) // size, offset=start).astype(float) if len(data) > 64 else np.empty(0)
                row = np.where(np.isfinite(row) & (np.abs(row) < 1e4) & (np.abs(row) > 1e-3), row, 0.0)
            yield from (row[i:i + 100_000] for i in range(0, len(row), 99_990))


# ---------------------------------------------------------------------------
# All of it
# ---------------------------------------------------------------------------
def full_data() -> Path:
    """The folder with the full dataset."""
    return Path(os.environ.get("BARREL_FULL_DATA_DIR") or ROOT / "data")


def check(site: Path) -> list[str]:
    """One sentence for each closed figure or file in ``site``, and an empty list if there is none."""
    data = full_data()
    try:
        folder = data / "curated" / (data / "curated" / "CURRENT").read_text(encoding="utf-8").strip()
        is_public = json.loads((folder / "build_report.json").read_text(encoding="utf-8")).get("edition") == "public"
    except (OSError, ValueError):
        return [f"The full dataset is not in {data}, so nobody can look for market prices by their value. Run this on the computer that has it, or name its folder in BARREL_FULL_DATA_DIR."]
    if is_public:
        print("This computer has the public data only, so no closed figure can get into the site from here. The search looks for names of closed series and for sentences that quote a price.")
    search = Search(Names(folder) if is_public else Closed(folder))
    for f in audit.folder("site", site):
        search.look(f)
    found = search.problems
    return found if len(found) <= SHOWN else [*found[:SHOWN], f"{len(found) - SHOWN:,} more problems of this kind."]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("site", type=Path, nargs="?", default=ROOT / "output" / "site", help="a finished site or a public data folder")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not args.site.is_dir():
        print(f"There is no folder {args.site}.")
        return 1
    found = check(args.site)
    print("\n".join(found) if found else f"No closed figure was found in {args.site}.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
