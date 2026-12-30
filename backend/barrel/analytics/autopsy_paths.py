"""What a figure would normally have done after a date, worked out from earlier data only.

The **expected path** starts where the figure stood before the event: stocks at the last figure, flows
at the average of the last four weeks, because one week of a flow is noisy. It then adds the usual
change for the time of year: the middle one of 25 earlier paths, taken from the same weeks one to five
years before, each begun up to two weeks earlier or later. Nothing after the starting week goes into it.

The method then marks its own work. It makes the same forecast from every second week of the five
years before the event and measures how far it missed. The **band** held 80% of those misses. A week counts as
**abnormal** when its gap is at least twice as wide as the band, and large enough to matter.

This is a simple yardstick on purpose. It answers "is this more than the season and the usual noise?"
It does not know about prices, weather or other news, so a gap alone does not say what caused it.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import numpy as np

HELD = 80.0                             # percent of earlier misses inside the band
ABNORMAL = 2.0                          # times the band


@dataclass(frozen=True)
class Rhythm:
    """How one kind of figure repeats: weekly or monthly."""

    cycle: int                          # periods in a year
    pool: int                           # start up to this many periods earlier or later
    years: int
    tests: int                          # the starts that measure the usual miss go back this many periods
    step: int                           # periods between two of those starts; neighbours miss by almost the same amount
    smooth: int                         # periods in the starting level of a flow; one period of a flow is noisy

    @property
    def offsets(self) -> np.ndarray:
        return np.array([-self.cycle * y + d for y in range(1, self.years + 1) for d in range(-self.pool, self.pool + 1)])

    @property
    def history(self) -> int:
        """Periods that must come before the starting one to fill every path and every test."""
        return self.tests + self.cycle * self.years + self.pool + self.smooth


WEEKLY = Rhythm(cycle=52, pool=2, years=5, tests=260, step=2, smooth=4)
MONTHLY = Rhythm(cycle=12, pool=1, years=5, tests=60, step=1, smooth=3)

METHOD = ("The expected path starts where a figure stood before the event: stocks at their last figure, flows at the average of the last four weeks. "
          "It adds the usual change for the time of year: the middle one of up to 25 earlier paths from the five years before. "
          "It uses nothing from after that week. The band held 80% of the misses that this method made in the five years before the event. "
          "Where EIA's figures begin later, both use the years that there are, three at least. "
          "A week is abnormal when it is at least twice as far from the path as the edge of the band, and when the gap is large enough to matter.")
MONTHLY_METHOD = ("Monthly routes work in the same way: the average of the three months before, plus the usual change for the time of year, "
                  "with a band that held 80% of the misses of the five years before.")


@dataclass(frozen=True)
class Path:
    """One figure after its starting period. Every array holds one entry for each period ahead, the first being the period after the start."""

    level: float                        # where the path starts
    actual: np.ndarray
    expected: np.ndarray
    band: np.ndarray                    # half its width
    floor: float                        # a smaller gap does not matter, however rare it is
    usual_move: float | None            # middle size of a change from one period to the next, before the event
    false_alarms: float | None          # percent of earlier starts that would have shown an abnormal period within the first eight
    until: int                          # periods in which a gap can belong to the event; later ones only serve to see it close

    @cached_property
    def gap(self) -> np.ndarray:
        return self.actual - self.expected

    @cached_property
    def factor(self) -> np.ndarray:
        """The gap as a multiple of the band."""
        with np.errstate(invalid="ignore", divide="ignore"):
            return self.gap / self.band

    @cached_property
    def abnormal(self) -> np.ndarray:
        with np.errstate(invalid="ignore"):
            return (np.abs(self.factor) >= ABNORMAL) & (np.abs(self.gap) >= self.floor)

    @cached_property
    def first(self) -> int | None:
        """The first abnormal period."""
        return int(np.argmax(self.abnormal)) if self.abnormal.any() else None

    @cached_property
    def last(self) -> int | None:
        """The last period of the gap: the one before it closed, or the last one that can belong to the event."""
        if self.first is None:
            return None
        return max(self.first, min(self.until, len(self.gap) if self.back is None else self.back) - 1)

    @cached_property
    def worst(self) -> int | None:
        """The widest gap between the first and the last period, in the direction of the first gap."""
        if self.first is None:
            return None
        return self.first + int(np.nanargmax(np.sign(self.gap[self.first]) * self.gap[self.first: self.last + 1]))

    @cached_property
    def back(self) -> int | None:
        """The first of two periods in a row in which the gap had closed, or had turned to the other side. None means that it stayed open in the time covered."""
        if self.first is None:
            return None
        with np.errstate(invalid="ignore"):
            inside = np.sign(self.gap[self.first]) * self.gap <= self.band
        return next((i for i in range(self.first + 1, len(inside) - 1) if inside[i] and inside[i + 1]), None)

    @cached_property
    def widest(self) -> int | None:
        """The widest gap that can belong to the event, abnormal or not."""
        window = np.abs(self.gap[: self.until])
        return int(np.nanargmax(window)) if np.isfinite(window).any() else None

    @cached_property
    def nearness(self) -> float:
        """How near the widest gap came to abnormal, where 1 means that it got there. A gap must be both rare and large enough to matter, so the smaller of the two decides."""
        if self.widest is None or not np.isfinite(self.factor[self.widest]):
            return 0.0
        size = abs(float(self.gap[self.widest]))
        return min(abs(float(self.factor[self.widest])) / ABNORMAL, size / self.floor if self.floor > 0 else np.inf)


def middle(ordered: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Median along the last axis of sorted values, where the ``n`` real ones come before the missing ones."""
    pick = lambda i: np.take_along_axis(ordered, np.maximum(i, 0)[..., None], axis=-1)[..., 0]
    return np.where(n > 0, 0.5 * (pick((n - 1) // 2) + pick(n // 2)), np.nan)


def follow(values: np.ndarray, start: int, ahead: int, *, flow: bool, floor: float = 0.0, until: int | None = None, rhythm: Rhythm = WEEKLY) -> Path | None:
    """The expected path of one series from row ``start``, for ``ahead`` periods. None when earlier data is too short.

    ``values`` stands on an unbroken index. Rows after ``start`` serve only as the actual outcome. The widest gap is
    looked for in the first ``until`` periods, because later on other news is more likely.
    """
    known = values[: start + 1]                                   # nothing below this line may read ``values`` except for ``actual``
    first = max(start - rhythm.history, 0)
    levels = _levels(known, rhythm.smooth if flow else 1)
    if not np.isfinite(levels[start]):
        return None
    ahead_of = _changes(known, levels, first, start, ahead)       # ahead_of[i, h]: change over h + 1 periods from row first + i
    offsets, steps = rhythm.offsets, np.arange(1, ahead + 1)
    allowed = steps[None, :] <= -offsets[:, None]                 # a path from last year may not run past the starting period
    starts = np.arange(start, max(start - rhythm.tests, first) - 1, -rhythm.step)[::-1]      # the last one is the event itself
    rows = starts[:, None] + offsets[None, :] - first
    paths = np.where((rows >= 0)[..., None] & allowed[None, ...], ahead_of[np.maximum(rows, 0)], np.nan)
    ordered = np.sort(np.moveaxis(paths, 1, 2), axis=-1)
    n = np.isfinite(ordered).sum(axis=-1)
    usual = np.where(n >= 2 * (2 * rhythm.pool + 1), middle(ordered, n), np.nan)      # paths from two years at least
    miss = np.abs(ahead_of[starts[:-1] - first] - usual[:-1])
    band = _band(miss, rhythm.cycle // rhythm.step)
    if not np.isfinite(usual[-1]).any() or not np.isfinite(band).any():
        return None
    actual = np.full(ahead, np.nan)
    later = values[start + 1: start + 1 + ahead]
    actual[: len(later)] = later
    moves = np.abs(np.diff(known[-rhythm.tests - 1:]))
    moves = moves[np.isfinite(moves)]
    with np.errstate(invalid="ignore"):
        early = (miss[:, :8] >= np.maximum(ABNORMAL * band[:8], floor)).any(axis=1)[np.isfinite(miss[:, :8]).all(axis=1)]
    return Path(float(levels[start]), actual, levels[start] + usual[-1], band, floor, float(np.median(moves)) if len(moves) >= rhythm.cycle else None,
                100.0 * float(early.mean()) if len(early) >= rhythm.cycle // rhythm.step else None, ahead if until is None else until)


def _levels(known: np.ndarray, smooth: int) -> np.ndarray:
    """The level at each row: the figure itself, or the average of the latest few."""
    if smooth == 1:
        return known
    rows = np.stack([np.r_[np.full(k, np.nan), known[: len(known) - k]] for k in range(smooth)])
    n = np.isfinite(rows).sum(axis=0)
    return np.where(n >= smooth - 1, np.nansum(rows, axis=0) / np.maximum(n, 1), np.nan)


def _changes(known: np.ndarray, levels: np.ndarray, first: int, start: int, ahead: int) -> np.ndarray:
    """For each row from ``first`` to ``start``: the figure 1 to ``ahead`` periods later, less the level at that row."""
    padded = np.r_[known, np.full(ahead, np.nan)]
    rows = np.arange(first, start + 1)
    return padded[rows[:, None] + np.arange(1, ahead + 1)[None, :]] - levels[rows][:, None]


def _band(miss: np.ndarray, enough: int) -> np.ndarray:
    """Half the width of the band for each period ahead. It never narrows, because a longer look ahead cannot be surer."""
    ordered = np.sort(miss, axis=0)
    n = np.isfinite(ordered).sum(axis=0)
    at = (np.maximum(n, 1) - 1) * HELD / 100.0                    # the percentile, between two sorted misses
    low, column = np.floor(at).astype(int), np.arange(miss.shape[1])
    below, above = ordered[low, column], ordered[np.minimum(low + 1, np.maximum(n, 1) - 1), column]
    out = np.where(n >= enough, below + (above - below) * (at - low), np.nan)
    return np.where(np.isfinite(out), np.fmax.accumulate(out), np.nan)
