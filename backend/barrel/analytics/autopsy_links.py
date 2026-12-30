"""Lead and lag: how two weekly figures moved together before an event.

Both figures first lose their season: a weekly change counts only as far as it differs from the
average change of the same week in the five years before. Then the ranks of the two are compared at
every shift of up to six weeks. This is association. It never shows that one figure drives the other.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import brief_text as X

LAGS = 6                                # weeks to look ahead and back
WEEKS = 260                             # five years
ENOUGH = 104                            # pairs of weeks without which nothing is said


@dataclass
class Pair:
    """How two weekly figures moved together in the five years before the event."""

    first: str
    second: str
    lags: list[int]                     # weeks by which the first figure leads the second
    correlation: list[float | None]
    limit: float                        # a correlation inside plus or minus this could be chance
    best: int | None                    # lag of the strongest correlation, if it passes the limit
    text: str


def pair(first: str, x: np.ndarray, second: str, y: np.ndarray) -> Pair | None:
    """Compare two figures on the same weeks. None when they share too few of them."""
    a, b = surprises(x), surprises(y)
    lags, values, n = list(range(-LAGS, LAGS + 1)), [], 0
    for k in lags:                                                       # k > 0: x moves k weeks before y
        u, v = (a[: len(a) - k], b[k:]) if k >= 0 else (a[-k:], b[: len(b) + k])
        ok = np.isfinite(u) & np.isfinite(v)
        n = max(n, int(ok.sum()))
        values.append(rank_correlation(u[ok], v[ok]) if ok.sum() >= ENOUGH else None)
    if n < ENOUGH or all(c is None for c in values):
        return None
    limit = 3.0 / np.sqrt(n)                                             # wider than the usual 2, because thirteen lags are tested
    at = max((i for i, c in enumerate(values) if c is not None), key=lambda i: abs(values[i]))
    best = lags[at] if abs(values[at]) > limit else None
    return Pair(first, second, lags, [None if c is None else round(c, 3) for c in values], round(float(limit), 3), best, _text(first, second, best, values[at], limit, n))


def _text(first: str, second: str, best: int | None, value: float, limit: float, weeks: int) -> str:
    since = "In the five years before" if weeks >= 0.9 * WEEKS else f"In the {weeks} weeks before that can be compared"         # some lines of EIA began in 2010
    if best is None:
        return f"{since}, changes in {first} and {second} showed no clear link at any lag up to {X.count(LAGS)} weeks."
    way = "the same" if value > 0 else "the opposite"
    when = "in the same week" if best == 0 else f"{X.count(abs(best))} week{'' if abs(best) == 1 else 's'} {'later' if best > 0 else 'earlier'}"
    size = f"{X.MINUS if value < 0 else ''}{abs(value):.2f}"
    return (f"{since}, a change in {first} tended to come with {way} kind of change in {second} {when} "
            f"(rank correlation {size}, chance limit {limit:.2f}).")


def surprises(known: np.ndarray) -> np.ndarray:
    """Weekly changes less the average change of the same week in the five years before, for the last five years."""
    change = np.r_[np.nan, np.diff(known)]
    past = np.stack([np.r_[np.full(52 * k, np.nan), change[: len(change) - 52 * k]] for k in range(1, 6)])
    n = np.isfinite(past).sum(axis=0)
    return np.where(n >= 3, change - np.nansum(past, axis=0) / np.maximum(n, 1), np.nan)[-WEEKS:]


def rank_correlation(a: np.ndarray, b: np.ndarray) -> float | None:
    """Spearman's correlation. Ranks keep one storm from setting the result."""
    r, q = pd.Series(a).rank().to_numpy(), pd.Series(b).rank().to_numpy()
    return float(np.corrcoef(r, q)[0, 1]) if r.std() > 0 and q.std() > 0 else None
