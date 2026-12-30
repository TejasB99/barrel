"""The decision log of a blind replay: an expectation, written down before anybody looks.

The user stops a blind replay at one week, says which way a figure will move, and only then reveals
what happened. Three rules keep the log honest:

* An entry never changes after it is written. A reveal only adds the outcome.
* The outcome is not worked out, stored or returned before the user reveals it.
* An entry for a week whose future the user has already revealed is marked, and the score leaves it out.

The score compares the user with two simple rivals that need no skill: "no change", and "the usual
change for this time of year". The log lives in ``data/user/replay/decisions.json``.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.calendar import release_for
from ..core.taxonomy import PRODUCTS, REGIONS, DataClass
from ..store.raw import atomic_write_json
from ..store.repo import Repo
from . import brief_text as X
from . import events as E
from . import pricing as P
from . import replay as R
from . import signal_features as F
from .lineage import series_ref

log = logging.getLogger("barrel.decisions")

HORIZONS = (1, 2, 4, 8, 13, 26)
DIRECTIONS = ("up", "flat", "down")
LIMIT = 2000
NOTE_LENGTH = 2000
#: Fewer revealed entries than this say nothing about skill.
ENOUGH = 20
#: "Little change" is less than this share of the usual move, so each of the three answers is right about a third of the time.
LITTLE = 0.5
HISTORY = 260                           # weeks of earlier moves that say what is usual
NOTE = ("The log stays on this computer. An entry never changes after you write it. BARREL works out the result only when you reveal it. "
        "The score leaves out an entry if you had already revealed a later week of the same figure.")
_LOCK = threading.Lock()


@dataclass(frozen=True)
class Subject:
    """One figure that a user can have an expectation about."""

    id: str                             # stocks | production | imports | utilization | price:ULSD_NYH
    product: str
    region: str

    @property
    def price(self) -> str | None:
        return self.id.removeprefix("price:") if self.id.startswith("price:") else None

    @property
    def unit(self) -> str:
        return P.definition(self.price).unit if self.price else F.MEASURES[self.id].unit

    @property
    def label(self) -> str:
        return P.definition(self.price).name if self.price else X.capital(R.phrase(self.product, self.region, self.id))

    @property
    def key(self) -> str | None:
        """The published series, or None for a figure that BARREL works out, such as a price difference."""
        if self.price:
            return getattr(P.definition(self.price), "key", None)
        return F.stock_key(self.product, self.region) if self.id == "stocks" else F.series_keys(self.product, self.region)[self.id]

    @property
    def data_class(self) -> DataClass:
        return DataClass.REPORTED if self.key else DataClass.DERIVED

    def values(self, repo: Repo, c: R.Clock) -> pd.Series:
        """What a blind replay shows for each week of a clock."""
        if self.price:
            return pd.Series(R.price_at(repo, self.price, c)[0], index=c.weeks)
        return F.lines(repo, self.product, self.region)[self.id].reindex(c.weeks)

    def at(self, repo: Repo, week: pd.Timestamp) -> tuple[float, str | None]:
        """The figure that a blind replay shows for one week, with its reference. A price is the last trading day that was public."""
        c = R.clock(repo, f"{week:%Y-%m-%d}", f"{week:%Y-%m-%d}", "blind")
        value, day = float(self.values(repo, c).iloc[0]), R.price_at(repo, self.price, c)[1][0] if self.price else week
        return value, series_ref(self.key, day) if self.key and day is not None else None


def choices(product: str, region: str) -> list[Subject]:
    """What a user can log for one market. Figures that EIA does not publish weekly are left out, and so are spot prices in the public edition."""
    measures = ["stocks"] if F.supported(product, region) or (product, region) == ("CRUDE", "CUSHING") else []
    if measures and region in F.FULL_REGIONS:
        measures += ["runs", "imports", "utilization"] if product == "CRUDE" else ["production", "imports", "utilization"]
    prices = () if get_settings().public else R.price_ids(product)
    return [Subject(m, product, region) for m in (*measures, *(f"price:{p}" for p in prices))]


class Decisions:
    """Reads and writes one log. Tests pass their own folder, so they never touch the user's file."""

    def __init__(self, folder: Path | None = None):
        self.path = (folder or get_settings().user_dir / "replay") / "decisions.json"

    def read(self) -> list[dict]:
        """Every entry, newest first."""
        if not self.path.exists():
            return []
        try:
            return list(json.loads(self.path.read_text(encoding="utf-8"))["decisions"])
        except (OSError, ValueError, TypeError, KeyError) as e:
            log.warning("the decision log could not be read: %s", type(e).__name__)
            raise ValueError("BARREL cannot read your decision log, and it left the file as it is. "
                             "Move data/user/replay/decisions.json somewhere safe to start a new log.") from None

    def _write(self, entries: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.path, {"decisions": entries})

    def record(self, repo: Repo, *, product: str, region: str, measure: str, week: str, weeks_ahead: int, direction: str,
               change: float | None = None, confidence: int | None = None, note: str | None = None) -> dict:
        """Write down one expectation. The answer says nothing about the outcome."""
        subject = _subject(product, region, measure)
        if weeks_ahead not in HORIZONS:
            raise ValueError(f"Choose {', '.join(str(h) for h in HORIZONS[:-1])} or {HORIZONS[-1]} weeks ahead.")
        if direction not in DIRECTIONS:
            raise ValueError("Choose up, flat or down.")
        if change is not None and ((direction == "up" and change < 0) or (direction == "down" and change > 0)):
            raise ValueError("The expected change points the other way from the direction.")
        at = _at(repo, subject, week)
        usual, typical = _usual(repo, subject, at.week, weeks_ahead)
        with _LOCK:
            entries = self.read()
            if len(entries) >= LIMIT:
                raise ValueError(f"The log is full: it holds {LIMIT:,} decisions. Move data/user/replay/decisions.json somewhere safe to start a new log.")
            target = at.week + pd.Timedelta(weeks=weeks_ahead)
            entry = {
                "id": uuid.uuid4().hex[:12], "recorded_at": _now(), "product": product, "region": region, "measure": measure, "label": subject.label, "unit": subject.unit,
                "data_class": subject.data_class, "week": f"{at.week:%Y-%m-%d}", "seen_until": at.seen_until, "value": at.value, "ref": at.ref, "weeks_ahead": weeks_ahead,
                "target_week": f"{target:%Y-%m-%d}",
                "direction": direction, "change": change, "confidence": confidence, "note": (note or "").strip()[:NOTE_LENGTH] or None,
                "usual_change": usual, "little": None if typical is None else LITTLE * typical, "informed": _informed(entries, product, region, measure, at.week),
                "revealed_at": None, "outcome": None,
            }
            self._write([entry, *entries])
        return entry

    def reveal(self, repo: Repo, id: str) -> dict:
        """Work out what happened and add it to the entry. A second reveal gives the same answer."""
        with _LOCK:
            entries = self.read()
            entry = next((e for e in entries if e["id"] == id), None)
            if entry is None:
                raise LookupError("The log has no such decision.")
            if entry["outcome"] is None:
                entry["outcome"], entry["revealed_at"] = _outcome(repo, entry), _now()
                self._write(entries)
        return entry


# ---------------------------------------------------------------------------
# Working out
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class _At:
    week: pd.Timestamp
    seen_until: str
    value: float
    ref: str | None


def _subject(product: str, region: str, measure: str) -> Subject:
    if product not in PRODUCTS or not (region in REGIONS or region == "CUSHING"):
        raise LookupError("BARREL does not know this product or region.")
    known = {s.id: s for s in choices(product, region)}
    if measure not in known:
        raise ValueError(f"The log cannot follow this figure for {F.product_name(product)} and {F.place(region)}. Choose from {', '.join(known)}.")
    return known[measure]


def _at(repo: Repo, subject: Subject, week: str) -> _At:
    c = R.clock(repo, week, week, "blind")
    value, ref = subject.at(repo, c.weeks[0])
    if not np.isfinite(value):
        raise LookupError(f"{subject.label} has no figure for the week to {F.day(c.weeks[0])}.")
    return _At(c.weeks[0], c.moments[0].isoformat(), value, ref)


def _usual(repo: Repo, subject: Subject, week: pd.Timestamp, ahead: int) -> tuple[float | None, float | None]:
    """The average change over the same weeks of the five years before, and the middle size of any move of this length.

    Both use only figures up to ``week``. Prices have no season worth an average, so their usual change is none.
    """
    first = max(F.FIRST_WEEK, week - pd.Timedelta(weeks=HISTORY + ahead))
    c = R.Clock(pd.date_range(first, week, freq="7D"), tuple(release_for("W", w.date()) for w in pd.date_range(first, week, freq="7D")), True)
    s = subject.values(repo, c).to_numpy(dtype=float)
    moves = np.abs(s[ahead:] - s[:-ahead])
    moves = moves[np.isfinite(moves)]
    typical = float(np.median(moves)) if len(moves) >= 52 else None
    if subject.price:
        return 0.0, typical
    last = len(s) - 1
    past = [s[last - 52 * k + ahead] - s[last - 52 * k] for k in range(1, 6) if last - 52 * k >= 0]
    past = [x for x in past if np.isfinite(x)]
    return (float(np.mean(past)) if len(past) >= 3 else None), typical


def _informed(entries: list[dict], product: str, region: str, measure: str, week: pd.Timestamp) -> bool:
    """Whether the user had already revealed a later figure of the same series."""
    same = lambda e: (e["product"], e["region"], e["measure"]) == (product, region, measure)
    return any(e["revealed_at"] is not None and same(e) and pd.Timestamp(e["target_week"]) > week for e in entries)


def _outcome(repo: Repo, entry: dict) -> dict:
    subject, target = Subject(entry["measure"], entry["product"], entry["region"]), pd.Timestamp(entry["target_week"])
    release = release_for("W", target.date())
    if target > repo.latest_period("W"):
        raise ValueError(f"This figure is not public yet. EIA should publish it on {F.day(pd.Timestamp(release.at.date()))}.")
    value, ref = subject.at(repo, target)
    if not np.isfinite(value):
        raise LookupError(f"{subject.label} has no figure for the week to {F.day(target)}, so there is no outcome.")
    change, little = value - entry["value"], entry["little"] or 0.0
    went = "flat" if abs(change) <= little else "up" if change > 0 else "down"
    unit, usual = entry["unit"], entry["usual_change"]
    text = (f"{entry['label']} {_went(change, unit)} in {entry['weeks_ahead']} week{'s' if entry['weeks_ahead'] > 1 else ''}, "
            f"from {X.level(entry['value'], unit)} to {X.level(value, unit)}.")
    if usual and not subject.price:
        text += f" The usual change for the time of year was a {'rise' if usual > 0 else 'fall'} of {X.amount(usual, unit)}."
    return {"value": value, "ref": ref, "change": change, "direction": went, "right": went == entry["direction"],
            "error": None if entry["change"] is None else abs(change - entry["change"]), "no_change_error": abs(change),
            "usual_error": None if usual is None else abs(change - usual), "public_on": f"{release.at:%Y-%m-%d}", "text": text,
            "dataset": repo.version, "events": _between(entry["product"], pd.Timestamp(entry["week"]), target)}


def _went(change: float, unit: str) -> str:
    return "did not change" if X.is_zero(change, unit) else f"{'rose' if change > 0 else 'fell'} {X.amount(change, unit)}"


def _between(product: str, week: pd.Timestamp, target: pd.Timestamp) -> list[dict]:
    """Documented events that began, or became public, between the two weeks. After the reveal their real names may show."""
    first, last = f"{week:%Y-%m-%d}", f"{target:%Y-%m-%d}"
    try:
        events = E.library().events
    except LookupError:
        return []
    inside = [e for e in events if E.concerns(e, product) and any(first < d <= last for d in (e.start, e.first_public) if d)]
    return [{"id": e.id, "title": e.name, "start": e.start, "summary": e.summary} for e in sorted(inside, key=lambda e: (e.kind == "refinery", e.start))[:6]]


def score(entries: list[dict]) -> dict:
    """How the revealed expectations did, beside two rivals that need no skill."""
    done = [e for e in entries if e["outcome"] and not e["informed"]]
    sized = [e for e in done if e["outcome"]["error"] is not None and e["outcome"]["usual_error"] is not None]
    sure = [e["confidence"] for e in done if e["confidence"] is not None]
    right = sum(e["outcome"]["right"] for e in done)
    mean = lambda name: float(np.mean([e["outcome"][name] / (e["little"] or np.nan) for e in sized])) if sized and all(e["little"] for e in sized) else None
    if not done:
        text = "No revealed decisions yet."
    else:
        text = f"{X.capital(X.count(right))} of {X.count(len(done))} revealed decision{'s' if len(done) > 1 else ''} had the right direction. Guessing gets about one in three."
        text += f" With fewer than {ENOUGH}, this says little about skill." if len(done) < ENOUGH else ""
    return {"revealed": len(done), "right": right, "share_right": 100 * right / len(done) if done else None, "average_confidence": float(np.mean(sure)) if sure else None,
            "error": mean("error"), "no_change_error": mean("no_change_error"), "usual_error": mean("usual_error"), "sized": len(sized),
            "left_out": sum(bool(e["informed"]) for e in entries), "text": text}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
