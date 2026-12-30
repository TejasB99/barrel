"""What BARREL said before each report, and how it turned out.

    python -m barrel.forecasting.ledger                         check the ledger and print the results so far
    python -m barrel.forecasting.ledger --seen FINGERPRINT      also check that it still holds a fingerprint you noted

Run it from the ``backend`` folder. ``python -m barrel.forecasting.nowcast --record`` adds estimates.

    data/ledger/forecasts.jsonl       one line for each estimate
    data/ledger/outcomes.jsonl        one line for each figure that EIA published later
    data/ledger/checkpoints.jsonl     one line for each write: the length of both files and their last hashes

Rules
-----
* Lines are added and never changed. A newer estimate for the same report is a new line.
* The ledger stamps the time itself. A line made before the report is ``prospective``, and any
  other line is ``retrospective``. The caller cannot choose the label.
* If one report has several estimates, the last one made before it came out counts.
* The outcome is the figure that EIA published first, not a later revision.
* Backtests do not go in here, and the two kinds of line never share an accuracy figure.

How a change shows up
---------------------
Each line ends with the SHA-256 hash of its own text, and that text includes the hash of the
line before it. So changing, moving or removing a line breaks the chain. Cutting lines off the
end does not break it, which is why every write also adds a checkpoint.

A change to any one file is found. Somebody who rewrites all three can still hide a change. The
answer to that is the fingerprint: the hash of the newest checkpoint, which depends on every
line before it. Keep a copy somewhere else and pass it to ``verify(seen=...)`` later.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.units import KB_PER_MMBBL
from ..store.frames import read_table, tables
from ..store.repo import Repo
from .registry import utc_now

PROSPECTIVE, RETROSPECTIVE = "prospective", "retrospective"
FORECASTS, OUTCOMES, CHECKPOINTS = "forecasts", "outcomes", "checkpoints"
FILES = (FORECASTS, OUTCOMES, CHECKPOINTS)
#: Every estimate states these. The ledger adds the number, the kind, the time and the hashes.
NEEDED = ("target", "name", "week", "release_at", "previous", "estimate", "unit", "low80", "high80", "low95", "high95", "rules", "model", "dataset", "inputs")
OWN = {"n", "kind", "created_at", "prev", "hash"}          # only the ledger sets these
#: A line without one of these is broken.
_KEYS = {FORECASTS: {*NEEDED, *OWN}, OUTCOMES: {"n", "recorded_at", "target", "name", "week", "actual", "unit", "source", "prev", "hash"}, CHECKPOINTS: {"n", "at", "prev", "hash"}}
_END = ',"hash":"'


def seal(body: dict, previous: str) -> tuple[bytes, str]:
    """One finished line and its hash. The hash covers the exact text before ``,"hash"``, with a closing bracket."""
    text = json.dumps({**body, "prev": previous}, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f'{text[:-1]}{_END}{digest}"}}\n'.encode("utf-8"), digest


@dataclass
class _File:
    """One file as it is on disk."""

    path: Path
    rows: list[dict] = field(default_factory=list)         # empty for a line that somebody changed, so no figure can use it
    hashes: list[str] = field(default_factory=list)         # as stated at the end of each line
    problems: list[str] = field(default_factory=list)
    cut: bytes = b""                                        # text after the last complete line

    @property
    def head(self) -> str:
        return self.hashes[-1] if self.hashes else ""


@dataclass(frozen=True)
class Check:
    ok: bool
    text: str                       # the result in one or two sentences
    problems: list[str]
    notes: list[str]                # writes that were cut short and finished later
    forecasts: int
    outcomes: int
    last_write: str | None
    fingerprint: str | None


@dataclass(frozen=True)
class Record:
    """One estimate with its outcome, if EIA has published it."""

    line: dict
    counts: bool                    # False if a later estimate of the same kind replaced it
    outcome: dict | None

    @property
    def actual(self) -> float | None:
        return self.outcome["actual"] if self.outcome else None

    @property
    def error(self) -> float | None:
        """Estimate minus actual."""
        return None if self.actual is None else self.line["estimate"] - self.actual

    def inside(self, level: int) -> bool | None:
        low, high = self.line[f"low{level}"], self.line[f"high{level}"]
        return None if self.actual is None or low is None or high is None else low <= self.actual <= high


@dataclass(frozen=True)
class Accuracy:
    """How one series did, for one kind of record. Only the estimates that count."""

    target: str
    name: str
    unit: str
    kind: str
    reports: int
    miss: float                     # average size of the error
    bias: float
    inside80: float | None          # share of outcomes inside the 80% band
    right_way: float | None         # share of reports where the direction was right
    rules: dict[str, float]         # average miss of each simple rule on the same reports


class Ledger:
    def __init__(self, folder: Path | None = None, clock: Callable[[], datetime] = utc_now):
        self.folder = Path(folder) if folder else get_settings().ledger_dir
        self.clock = clock

    # -- reading -------------------------------------------------------------
    def _load(self, name: str) -> _File:
        f = _File(self.folder / f"{name}.jsonl")
        if not f.path.exists():
            return f
        *lines, f.cut = f.path.read_bytes().split(b"\n")
        for i, raw in enumerate(lines, 1):
            text, mark, end = raw.decode("utf-8", "replace").rpartition(_END)
            stated = end.removesuffix('"}')
            try:
                row = json.loads(raw)
            except ValueError:
                row = None
            if not mark or hashlib.sha256(f"{text}}}".encode("utf-8")).hexdigest() != stated or not isinstance(row, dict) or not _KEYS[name] <= row.keys():
                f.problems.append(f"Line {i} of {f.path.name} no longer matches its hash. Somebody or something changed it.")
                row = {}
            elif row.get("prev") != f.head or row.get("n") != i:
                f.problems.append(f"Line {i} of {f.path.name} does not follow the line before it. A line was changed, moved, added or removed.")
            f.rows.append(row)
            f.hashes.append(stated)
        if f.cut:
            f.problems.append(f"The last line of {f.path.name} is incomplete, because a write was cut short. BARREL will set it aside at the next write.")
        return f

    def _files(self) -> dict[str, _File]:
        return {name: self._load(name) for name in FILES}

    def verify(self, seen: str | None = None) -> Check:
        """Look for any change to the ledger. ``seen`` is a fingerprint you noted earlier, or at least its first 12 characters."""
        if seen and len(seen.strip()) < 12:
            raise ValueError("Give at least the first 12 characters of the fingerprint.")
        if not self.folder.exists():
            return Check(True, "The ledger is empty. BARREL has not recorded an estimate yet.", [], [], 0, 0, None, None)
        with self._lock():
            files = self._files()
        checkpoints, problems = files[CHECKPOINTS], [p for f in files.values() for p in f.problems]
        problems += _check_lengths(files) + _check_times(files)
        if seen and not any(h.startswith(seen.strip().lower()) for h in checkpoints.hashes):
            problems.append("The ledger does not contain the fingerprint you gave. Either the fingerprint is wrong or somebody rewrote the ledger.")
        made, known = len(files[FORECASTS].rows), len(files[OUTCOMES].rows)
        holds = f"{made:,} {'estimate' if made == 1 else 'estimates'} and {known:,} {'outcome' if known == 1 else 'outcomes'}"
        if problems:
            text = f"The ledger failed its check. {len(problems)} {'problem was' if len(problems) == 1 else 'problems were'} found in {holds}. BARREL leaves changed lines out of its figures."
        elif not made and not known:
            text = "The ledger is empty. BARREL has not recorded an estimate yet."
        else:
            text = f"The ledger passed its check. All {holds} are as BARREL wrote them." + (" It still contains the fingerprint you gave." if seen else "")
        return Check(not problems, text, problems, [r["note"] for r in checkpoints.rows if r.get("note")], made, known, checkpoints.rows[-1].get("at") if checkpoints.rows else None, checkpoints.head or None)

    def records(self, until: datetime | None = None) -> list[Record]:
        """Every estimate, oldest first, with its outcome. ``until`` leaves out lines written later and reports that came out later."""
        seen = lambda at: until is None or datetime.fromisoformat(at) <= until
        rows = [r for r in self._load(FORECASTS).rows if r and seen(r["created_at"])]
        out = {(r["target"], r["week"]) for r in rows if seen(r["release_at"])}
        outcomes = {(o["target"], o["week"]): o for o in reversed(self._load(OUTCOMES).rows) if o and (o["target"], o["week"]) in out}      # the first outcome stands
        newest = {(r["target"], r["week"], r["kind"]): r["n"] for r in rows}
        return [Record(r, newest[r["target"], r["week"], r["kind"]] == r["n"], outcomes.get((r["target"], r["week"]))) for r in rows]

    # -- writing -------------------------------------------------------------
    def add(self, estimates: list[dict], late: bool = False) -> int:
        """Write new estimates. Skips one that repeats the newest line for the same report. Returns the number of new lines.

        An estimate for a report that is already out raises ``ValueError``. With ``late=True`` the ledger
        takes it and marks it retrospective.
        """
        for e in estimates:
            absent = [k for k in NEEDED if k not in e]
            if absent:
                raise ValueError(f"An estimate for the ledger must state: {', '.join(absent)}.")
        with self._lock():
            now, release = self._now(), lambda e: datetime.fromisoformat(e["release_at"]).astimezone(timezone.utc)
            if not late and any(now >= release(e) for e in estimates):
                raise ValueError("The report is already out, so this estimate is not a forecast. Nothing was recorded.")
            same = lambda r: (r["target"], r["week"], r["kind"], r["model"], r["estimate"], r["low80"], r["high80"])
            newest = {(r["target"], r["week"], r["kind"]): r for r in self._load(FORECASTS).rows if r}
            lines = [{"kind": PROSPECTIVE if now < release(e) else RETROSPECTIVE, "created_at": now.isoformat(), **{k: v for k, v in e.items() if k not in OWN}, "release_at": release(e).isoformat()} for e in estimates]
            fresh = [r for r in lines if (r["target"], r["week"], r["kind"]) not in newest or same(newest[r["target"], r["week"], r["kind"]]) != same(r)]
            self._write(FORECASTS, fresh, now)
        return len(fresh)

    def settle(self, repo: Repo, vintages: Path | None = None) -> int:
        """Add the published figure for every report that has come out since it was estimated. Returns the number of new lines."""
        if not self.folder.exists():
            return 0
        with self._lock():
            now, newest = self._now(), repo.latest_period("W")
            known = {(o["target"], o["week"]) for o in self._load(OUTCOMES).rows if o}
            waiting = {(r["target"], r["week"]): r for r in self._load(FORECASTS).rows
                       if r and (r["target"], r["week"]) not in known and pd.Timestamp(r["week"]) <= newest and datetime.fromisoformat(r["release_at"]) <= now}
            published = first_published(vintages or get_settings().vintages_dir, waiting) if waiting else {}
            lines = []
            for (target, week), r in waiting.items():
                value, seen_at, source = published.get((target, week)) or (repo.get(target).get(pd.Timestamp(week)), None, f"dataset {repo.version}, which can include a revision")
                if value is not None and np.isfinite(value):
                    lines.append({"recorded_at": now.isoformat(), "target": target, "name": r["name"], "week": week, "actual": round(float(value), 4), "unit": r["unit"], "first_seen_at": seen_at, "source": source})
            self._write(OUTCOMES, lines, now)
        return len(lines)

    def _now(self) -> datetime:
        """The time for new lines. Refuses to go back in time."""
        now = self.clock().astimezone(timezone.utc)
        rows = self._load(CHECKPOINTS).rows
        last = rows[-1].get("at") if rows else None
        if last and now < datetime.fromisoformat(last):
            raise ValueError(f"The clock of this computer says {now:%Y-%m-%d %H:%M} UTC, but the ledger already has a line from {last[:16].replace('T', ' ')} UTC. Correct the clock, then try again.")
        return now

    def _write(self, name: str, bodies: list[dict], now: datetime) -> None:
        """Add lines to one file, then a checkpoint. Call it with the lock held."""
        if not bodies:
            return
        files, notes = self._files(), []
        for f in files.values():
            if f.cut:                                       # a power cut in the middle of a write. The only time that text leaves a file
                aside = f.path.with_suffix(f".cut-short-{now:%Y%m%dT%H%M%S}.txt")
                aside.write_bytes(f.cut)
                os.truncate(f.path, f.path.stat().st_size - len(f.cut))
                notes.append(f"An incomplete last line was moved from {f.path.name} to {aside.name}.")
        last = files[CHECKPOINTS].rows[-1] if files[CHECKPOINTS].rows else dict.fromkeys(FILES, 0)
        for data in (FORECASTS, OUTCOMES):
            extra = len(files[data].rows) - last.get(data, len(files[data].rows))
            if extra > 0:
                notes.append(f"{extra} lines of {data}.jsonl had no checkpoint, because the write before this one was cut short.")
        self._append(files[name], bodies)
        state = {data: len(files[data].rows) for data in (FORECASTS, OUTCOMES)} | {f"{data}_hash": files[data].head for data in (FORECASTS, OUTCOMES)}
        self._append(files[CHECKPOINTS], [{"at": now.isoformat(), **state} | ({"note": f"{now:%Y-%m-%d %H:%M} UTC: " + " ".join(notes)} if notes else {})])

    @staticmethod
    def _append(f: _File, bodies: list[dict]) -> None:
        block = b""
        for body in bodies:
            line, digest = seal({"n": len(f.rows) + 1, **body}, f.head)
            block += line
            f.rows.append(body)
            f.hashes.append(digest)
        with open(f.path, "ab") as out:
            out.write(block)
            out.flush()
            os.fsync(out.fileno())

    @contextmanager
    def _lock(self, wait: float = 20.0) -> Iterator[None]:
        """Let one process at a time read or write. The lock ends with the process, even after a crash."""
        self.folder.mkdir(parents=True, exist_ok=True)
        handle, deadline = open(self.folder / ".lock", "a+"), time.monotonic() + wait
        try:
            while True:
                try:
                    handle.seek(0)
                    if os.name == "nt":
                        import msvcrt

                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise TimeoutError("Another program is still using the ledger. Try again in a moment.") from None
                    time.sleep(0.05)
            yield
        finally:
            handle.close()


# ---------------------------------------------------------------------------
# Checks across the files
# ---------------------------------------------------------------------------
def _check_lengths(files: dict[str, _File]) -> list[str]:
    """Compare both data files with every checkpoint. Reports the first difference in each file."""
    problems, checkpoints = [], files[CHECKPOINTS].rows
    for name in (FORECASTS, OUTCOMES):
        f, covered = files[name], 0
        for c in checkpoints:
            covered = c.get(name, 0)
            if covered > len(f.rows):
                problems.append(f"{covered - len(f.rows)} lines are missing from the end of {f.path.name}.")
                break
            if covered and f.hashes[covered - 1] != c.get(f"{name}_hash"):
                problems.append(f"Line {covered} of {f.path.name} is not the line that BARREL wrote on {str(c.get('at'))[:10]}.")
                break
        else:
            if len(f.rows) > covered:
                problems.append(f"The last {len(f.rows) - covered} lines of {f.path.name} have no checkpoint. A write was cut short, or somebody added them by hand.")
    return problems


def _check_times(files: dict[str, _File]) -> list[str]:
    """The label of each line must fit its times, and time must run forwards."""
    problems = []
    for name, stamp in ((FORECASTS, "created_at"), (OUTCOMES, "recorded_at")):
        before = ""
        for i, row in enumerate(files[name].rows, 1):
            if not row:
                continue
            at = str(row.get(stamp))
            if at < before:
                problems.append(f"Line {i} of {files[name].path.name} is dated earlier than the line before it.")
            if name == FORECASTS and (row.get("kind") == PROSPECTIVE) != (at < str(row.get("release_at"))):
                problems.append(f"Line {i} of {files[name].path.name} is marked {row.get('kind')}, but its times say otherwise.")
            before = max(at, before)
    return problems


# ---------------------------------------------------------------------------
# Outcomes and accuracy
# ---------------------------------------------------------------------------
def first_published(folder: Path, wanted: dict[tuple[str, str], dict]) -> dict[tuple[str, str], tuple[float, str, str]]:
    """The first figure that this computer saw for each series and week: value, when, and in which snapshot."""
    first = min(week for _, week in wanted).replace("-", "")
    copies = [read_table(p).assign(source=f"vintages/{p.name}") for p in tables(folder, "weekly_*") if p.name.split("_")[1] >= first]
    if not copies:
        return {}
    keys = {target for target, _ in wanted}
    seen = pd.concat([c[c["key"].astype(str).isin(keys) & (c["period"] >= pd.Timestamp(first))] for c in copies]).dropna(subset="native").sort_values("seen_at", kind="stable")
    out: dict[tuple[str, str], tuple[float, str, str]] = {}
    for key, period, native, at, source in zip(seen["key"].astype(str), seen["period"], seen["native"], seen["seen_at"].astype(str), seen["source"]):
        pair = (key, f"{period:%Y-%m-%d}")
        if pair in wanted and pair not in out:
            out[pair] = (float(native) / (KB_PER_MMBBL if wanted[pair]["unit"] == "MMbbl" else 1.0), at, source)
    return out


def accuracy(records: list[Record], kind: str = PROSPECTIVE) -> list[Accuracy]:
    """How each series did, for one kind of record. The two kinds are never mixed."""
    groups: dict[str, list[Record]] = {}
    for r in records:
        if r.line["kind"] == kind and r.counts and r.error is not None:
            groups.setdefault(r.line["target"], []).append(r)
    out = []
    for target, rs in groups.items():
        errors = np.array([r.error for r in rs])
        inside = [r.inside(80) for r in rs if r.inside(80) is not None]
        ways = [(r.line["estimate"] > r.line["previous"]) == (r.actual > r.line["previous"]) for r in rs if r.actual != r.line["previous"] and r.line["estimate"] != r.line["previous"]]
        rules = {name: float(np.mean([abs(r.line["rules"][name] - r.actual) for r in rs])) for name in rs[0].line["rules"] if all(r.line["rules"].get(name) is not None for r in rs)}
        out.append(Accuracy(target, rs[-1].line["name"], rs[-1].line["unit"], kind, len(rs), float(np.abs(errors).mean()), float(errors.mean()), float(np.mean(inside)) if inside else None, float(np.mean(ways)) if ways else None, rules))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Check the forecast ledger.")
    p.add_argument("--ledger", type=Path, metavar="FOLDER", help="use another ledger folder")
    p.add_argument("--seen", metavar="FINGERPRINT", help="a fingerprint you noted earlier")
    args = p.parse_args(argv)
    ledger = Ledger(args.ledger)
    check = ledger.verify(args.seen)
    print(check.text)
    for line in check.problems + check.notes:
        print(f"  {line}")
    if check.fingerprint:
        print(f"Fingerprint: {check.fingerprint}\nKeep a copy of it somewhere else. It proves later that nobody rewrote the ledger.")
    for kind in (PROSPECTIVE, RETROSPECTIVE):
        rows = accuracy(ledger.records(), kind)
        if rows:
            print(f"\n{kind.capitalize()} estimates\n{'':60}{'reports':>8}{'average miss':>14}{'in the 80% band':>17}")
            for a in rows:
                print(f"{a.name:60}{a.reports:8d}{a.miss:14.2f}{'' if a.inside80 is None else f'{100 * a.inside80:.0f}%':>17}")
    return 0 if check.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
