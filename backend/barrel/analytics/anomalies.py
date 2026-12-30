"""Unusual weeks: what moved, compared with what, and for how long.

Three detectors, because each sees something the others miss:

* **Seasonal extreme.** A robust z-score against comparable weeks in the last five years.
  An alert opens at 3 and only outside the five-year range. It closes after two weeks below 2.
* **Level shift.** A change-point test. It asks whether the last 6 to 26 weeks run at a
  different level from the year before them, allowing for season and for week-to-week carry-over.
  It finds a lasting step, such as a refinery that closed, even when no single week is extreme.
* **Unusual combination.** An Isolation Forest on every measure in a region at once. It finds
  weeks where the mix is odd even though each measure alone looks ordinary.

Two rules cut repeated alerts. The entry level is higher than the exit level, so an alert does
not flicker. And an alert that comes back within four weeks is the same alert.

Every alert at week *t* uses only weeks up to *t*. Detection says that something is unusual. It
does not say why.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.calendar import release_for
from ..core.taxonomy import CORE_PRODUCTS, PRODUCTS, DataClass, find_region
from ..store.repo import Repo
from . import signal_features as F
from .lineage import series_ref
from .seasonality import Spec, _positions

HISTORY_START = pd.Timestamp("2010-01-01")
ENTER, EXIT = 3.0, 2.0                  # robust z-scores
QUIET_WEEKS, MERGE_WEEKS = 2, 4
SHIFT_ENTER = 5.0                       # on pure noise this gives less than one alert per series in ten years; test_anomalies.py checks it
SHIFT_BEFORE, SHIFT_MIN, SHIFT_MAX = 52, 6, 26
SHIFT_KEEP = 26                         # weeks until a new level counts as normal
MIX_ENTER, MIX_EXIT = 99.0, 95.0        # percentile of the scores that earlier weeks got when they were new
#: Smallest deviation worth an alert: percent of normal stocks, of total offtake, or points of utilization.
MATERIAL = {"stocks": 5.0, "change_4w": 4.0, "flow": 3.0, "utilization": 3.0}
#: Lumpy flows are judged on four-week averages. Refinery data moves fast and is reported well, so single weeks count.
FOUR_WEEK = {"imports", "exports", "demand", "outflow"}
#: A region's net outflow leaves out what comes from other regions. Above this share of all that leaves, a percentage of the small remainder would exaggerate.
FED_BY_OTHERS = 0.25
NET_NOTE = " Receipts from other regions are taken off, so larger receipts lower it too."

METHODS = {
    "seasonal": "Robust z-score: the distance from the median of comparable weeks in the last five years, divided by their usual spread (median absolute deviation).",
    "level_shift": "Change-point test: the average of the last 6 to 26 weeks against the 52 weeks before them, after removing the season and allowing for week-to-week carry-over.",
    "combination": "Isolation Forest on every measure in the region. Weeks that are easy to separate from the rest are unusual. The model is refitted every year on earlier weeks only.",
}
#: One card can show two normals, so the difference needs a word.
LINES_NOTE = ("The balance lines behind an alert compare four-week averages with the average of the same weeks in the last five years. "
              "The alert itself compares with a wider set of weeks, so the two normals can differ a little.")
LIMITATIONS = [
    "An alert says that a number is unusual. It does not say why.",
    "Weekly figures come from a sample survey. A one-week alert is often noise or gets revised, so its confidence is low.",
    "The robust z-score compares with about 25 earlier weeks. A steady trend can hold it high for months.",
    "A level shift needs about six weeks of data before the test can see it. A small or noisy one takes months.",
    "Past alerts use today's revised data, not the figures first published.",
]


@dataclass
class Alert:
    kind: str                           # seasonal | level_shift | combination
    product: str                        # ALL for a combination
    region: str
    measure: str
    direction: int                      # +1 above normal, -1 below normal
    start: pd.Timestamp                 # first week the alert was on
    last: pd.Timestamp                  # latest week that was still beyond the exit level
    active: bool
    score: float                        # size now, in the detector's own unit
    peak: float
    peak_at: pd.Timestamp
    also: list[str] = field(default_factory=list)      # other detectors that agree
    since: pd.Timestamp | None = None   # level shift: first week at the new level
    before: float | None = None         # level shift: average before
    after: float | None = None          # level shift: average of every week since, adjusted for the season
    drivers: list[dict] = field(default_factory=list)  # combination: which measures make the week unusual
    now: pd.Timestamp | None = None     # latest week with a figure, while the alert is on
    hosts: list[Alert] = field(default_factory=list, repr=False, compare=False)  # level shift: seasonal alerts on the same series that report it

    @property
    def weeks(self) -> int:
        """How long it has lasted. A level shift counts from the first week at the new level, not from its detection."""
        begin = self.since if self.kind == "level_shift" and self.since is not None else self.start
        return int((self.last - begin).days // 7 + 1)

    @property
    def id(self) -> str:
        return f"{self.kind}:{self.product}.{self.region}.{self.measure}:{self.start:%Y-%m-%d}"

    @property
    def fading(self) -> bool:
        """The latest week is back inside the exit level. One more such week ends the alert."""
        return self.active and self.now is not None and self.now > self.last

    @property
    def repeats(self) -> bool:
        """A level shift that a seasonal alert reports already. It stands alone only while it is on and no such alert is."""
        return bool(self.hosts) and not (self.active and not any(a.active for a in self.hosts))

    @property
    def at(self) -> pd.Timestamp:
        """The week whose numbers describe the alert: the latest one while it is on, otherwise its peak."""
        return (self.now or self.last) if self.active else self.peak_at


# ---------------------------------------------------------------------------
# What is watched
# ---------------------------------------------------------------------------
def watched(repo: Repo) -> pd.DataFrame:
    """Every watched measure, one column per (product, region, measure)."""

    def build() -> pd.DataFrame:
        out = {}
        for p in CORE_PRODUCTS:
            for r in F.MAP_REGIONS:
                if not F.supported(p, r):
                    continue
                d = F.lines(repo, p, r)
                out[p, r, "stocks"], out[p, r, "change_4w"] = d["stocks"], d["stocks"].diff(4)
                for m in _flows(p, r):
                    out[p, r, m] = d[m].rolling(4, min_periods=4).mean() if m in FOUR_WEEK else d[m]
        hub = F.lines(repo, "CRUDE", "CUSHING")["stocks"]
        out["CRUDE", "CUSHING", "stocks"], out["CRUDE", "CUSHING", "change_4w"] = hub, hub.diff(4)
        return pd.DataFrame(out)

    return F.cached(repo, ("watched",), build)


def _flows(product: str, region: str) -> tuple[str, ...]:
    """Flow lines to watch. A line that repeats another, such as crude outflow and refinery runs, is left out."""
    if region not in F.FULL_REGIONS:
        return ()
    if product == "CRUDE":
        return ("production", "runs", "imports", "exports", "utilization") if region == "US" else ("runs", "imports", "utilization")
    return ("production", "imports", "demand", "exports") if region == "US" else ("production", "imports", "outflow")


def offtake(repo: Repo) -> pd.DataFrame:
    """Average daily offtake over the last year, by (product, region). It sets what counts as material."""

    def build() -> pd.DataFrame:
        out = {}
        for p in CORE_PRODUCTS:
            for r in F.FULL_REGIONS:
                leaving = F.lines(repo, p, r)["outflow"].rolling(52, min_periods=26).mean()
                out[p, r] = leaving if r == "US" or p == "CRUDE" else leaving + F.receipts_12m(repo, p, r).fillna(0.0)
        return pd.DataFrame(out)

    return F.cached(repo, ("offtake",), build)


def statistics(repo: Repo, spec: Spec = Spec()) -> dict[str, pd.DataFrame]:
    """Median, robust z-score and range for every watched measure."""
    return F.cached(repo, ("alert statistics", spec), lambda: F.SeasonalPanel(watched(repo), spec, start="2008-01-01").robust())


@dataclass
class Watch:
    """Every watched measure and its statistics as plain arrays (weeks by measures), for fast reading."""

    index: pd.DatetimeIndex
    columns: dict[tuple[str, str, str], int]
    value: np.ndarray
    median: np.ndarray
    low: np.ndarray
    high: np.ndarray
    z: np.ndarray
    may_open: np.ndarray                # outside the five-year range, and large enough to matter

    def row(self, when: pd.Timestamp) -> int:
        return int(self.index.get_loc(when))


def watch(repo: Repo, spec: Spec = Spec()) -> Watch:
    def build() -> Watch:
        if repo.latest_period("W") < HISTORY_START:
            raise LookupError(f"Alerts start in {HISTORY_START.year}. This view ends before that.")
        stats, frame = statistics(repo, spec), watched(repo)
        index, columns = stats["z"].index, {c: i for i, c in enumerate(stats["z"].columns)}
        value = frame.to_numpy()[len(frame) - len(index):]
        median, low, high, z = (stats[k].to_numpy() for k in ("median", "low", "high", "z"))
        with np.errstate(invalid="ignore"):
            outside = (value < low) | (value > high)
            big = np.abs(value - median) >= _floors(repo, index, columns, median)
        return Watch(index, columns, value, median, low, high, z, outside & big & np.asarray(index >= HISTORY_START)[:, None])

    return F.cached(repo, ("watch", spec), build)


def _floors(repo: Repo, index: pd.DatetimeIndex, columns: dict[tuple[str, str, str], int], median: np.ndarray) -> np.ndarray:
    """The smallest deviation that matters to the market, not only to the statistics."""
    base, out = offtake(repo).reindex(index), np.full(median.shape, MATERIAL["utilization"])
    daily = dict(zip(base.columns, base.to_numpy().T))
    for (p, r, m), i in columns.items():
        if m == "stocks":
            out[:, i] = MATERIAL["stocks"] / 100 * np.abs(median[:, i])
        elif m == "change_4w":
            out[:, i] = MATERIAL["change_4w"] / 100 * np.abs(median[:, columns[p, r, "stocks"]])
        elif m != "utilization":
            out[:, i] = MATERIAL["flow"] / 100 * daily[p, r]
    return out


# ---------------------------------------------------------------------------
# Alert life cycle
# ---------------------------------------------------------------------------
def episodes(score: np.ndarray, may_open: np.ndarray, enter: float = ENTER, leave: float = EXIT, quiet: int = QUIET_WEEKS, merge: int = MERGE_WEEKS) -> list[dict]:
    """Turn a weekly score into alerts that do not flicker.

    An alert opens when the size of the score reaches ``enter`` and ``may_open`` is true. It
    closes after ``quiet`` weeks in a row below ``leave``. If it opens again in the same
    direction within ``merge`` weeks, it is the same alert. Missing weeks change nothing.
    The result for any week depends only on that week and earlier ones.
    """
    out: list[dict] = []
    with np.errstate(invalid="ignore"):
        opens = np.flatnonzero((np.abs(score) >= enter) & may_open).tolist()
    score, n = score.tolist(), len(score)                      # plain numbers are quicker to walk through
    t, k = -1, 0
    while k < len(opens):
        if opens[k] <= t:
            k += 1
            continue
        t = opens[k]
        side = 1 if score[t] > 0 else -1
        if out and out[-1]["side"] == side and t - out[-1]["last"] <= merge:
            e = out[-1]
        else:
            e = {"start": t, "last": t, "side": side, "peak": 0.0, "peak_at": t, "open": True}
            out.append(e)
        below, e["open"] = 0, True
        while t < n:
            x = score[t] * side
            if x >= leave:
                e["last"], below = t, 0
                if x > e["peak"]:
                    e["peak"], e["peak_at"] = x, t
            elif x <= -enter:                                 # it jumped to the other side: close now, so the new alert is not late
                e["open"], t = False, t - 1
                break
            elif x < leave:                                   # false for a missing week, which is skipped
                below += 1
                if below >= quiet:
                    e["open"] = False
                    break
            t += 1
        else:
            break
    return out


def seasonal_alerts(repo: Repo, spec: Spec = Spec(), enter: float = ENTER, leave: float = EXIT) -> list[Alert]:
    w, out = watch(repo, spec), []
    weeks = list(w.index)
    latest = len(weeks) - 1 - np.argmax(~np.isnan(w.z[::-1]), axis=0)      # the last week with a figure, for each measure
    for (p, r, m), i in w.columns.items():
        for e in episodes(w.z[:, i], w.may_open[:, i], enter, leave):
            now = int(latest[i]) if e["open"] else e["last"]
            out.append(Alert("seasonal", p, r, m, e["side"], weeks[e["start"]], weeks[e["last"]], e["open"], float(w.z[now, i]), e["side"] * e["peak"], weeks[e["peak_at"]], now=weeks[now]))
    return out


# ---------------------------------------------------------------------------
# Level shifts
# ---------------------------------------------------------------------------
def remove_season(values: np.ndarray, slots: np.ndarray, years: int = 5, min_years: int = 3) -> np.ndarray:
    """Values without their seasonal shape. The shape comes from earlier years only, and the level is kept.

    The shape for a week is how far that time of year stood from its own year's average, in
    each of the last five years. The latest value it uses is 26 weeks old.
    """
    at = slots - slots.min()
    grid = pd.DataFrame(values).groupby(at).mean().reindex(range(at.max() + 1))
    shape = (grid.rolling(5, center=True, min_periods=3).mean() - grid.rolling(53, center=True, min_periods=40).mean()).to_numpy()
    past = np.full((years, *values.shape), np.nan)
    for k in range(1, years + 1):
        ok = at - 52 * k >= 0
        past[k - 1, ok] = shape[at[ok] - 52 * k]
    count = np.sum(~np.isnan(past), axis=0)
    return np.where(count >= min_years, values - np.nansum(past, axis=0) / np.maximum(count, 1), np.nan)


def scan_shifts(y: np.ndarray) -> dict[str, np.ndarray]:
    """For every week and series, the strongest recent change in level that data up to that week supports.

    Compares the last m weeks (m from 6 to 26) with the 52 weeks before them. The standard
    error is widened for week-to-week carry-over (first-order autocorrelation), because
    noisy but persistent series would otherwise look like steps. A year is a short sample for
    a persistent series: it understates both the carry-over and the spread, so both are
    corrected (Kendall, 1954).
    """
    n, k = y.shape
    seen = ~np.isnan(y)
    v = np.where(seen, y, 0.0)
    zero = np.zeros((1, k))
    running = lambda a: np.vstack([zero, np.cumsum(a, axis=0)])
    total, square, count = running(v), running(v * v), running(seen.astype(float))
    both = np.vstack([np.zeros((1, k), dtype=bool), seen[1:] & seen[:-1]])          # this week and the one before it
    last = np.vstack([zero, v[:-1]])
    product, sides, pairs = running(v * last * both), running((v + last) * both), running(both.astype(float))
    best, length = np.zeros((n, k)), np.zeros((n, k), dtype=int)
    before, after = np.full((n, k), np.nan), np.full((n, k), np.nan)
    # The 52 weeks before a step do not depend on how many weeks follow it, so they are measured once for every possible first week.
    mid = np.arange(SHIFT_BEFORE + 1, max(n, SHIFT_BEFORE + 1))
    first = mid - SHIFT_BEFORE
    n1 = count[mid] - count[first]
    enough, n1 = n1 >= 0.8 * SHIFT_BEFORE, np.maximum(n1, 2)
    m1 = (total[mid] - total[first]) / n1
    s1 = square[mid] - square[first] - n1 * m1**2
    joint = np.maximum(pairs[mid] - pairs[first + 1], 1)
    cov = (product[mid] - product[first + 1] - m1 * (sides[mid] - sides[first + 1])) / joint + m1**2
    carry = cov / np.maximum(s1 / n1, 1e-12)
    carry = np.clip(carry + (1 + 3 * carry) / n1, 0.0, 0.9)
    wider = (1 + carry) / (1 - carry)                         # how many weeks carry one week's worth of new information
    short = np.maximum(1 - wider / n1, 0.4)
    for m in range(SHIFT_MIN, SHIFT_MAX + 1):
        t = SHIFT_BEFORE + m                                  # the first week that has m weeks after a step and 52 before it
        if t >= n:
            break
        old = slice(0, n - t)                                 # the row whose first week at the new level is m - 1 weeks earlier
        upto, since = slice(t + 1, n + 1), slice(SHIFT_BEFORE + 1, SHIFT_BEFORE + 1 + n - t)
        n2 = count[upto] - count[since]
        ok, n2 = enough[old] & (n2 >= 0.9 * m), np.maximum(n2, 1)
        m2 = (total[upto] - total[since]) / n2
        s2 = square[upto] - square[since] - n2 * m2**2
        spread = (s1[old] + s2) / np.maximum(n1[old] + n2 - 2, 1) / short[old]
        error = np.sqrt(np.maximum(spread, 1e-12) * wider[old] * (1 / n1[old] + 1 / n2))
        size = np.where(ok, np.abs(m2 - m1[old]) / error, 0.0)
        rows, cols = np.nonzero(size > best[t:])
        w = t + rows
        best[w, cols], length[w, cols], before[w, cols], after[w, cols] = size[rows, cols], m, m1[rows, cols], m2[rows, cols]
    return {"size": best, "length": length, "before": before, "after": after}


def shift_alerts(repo: Repo, enter: float = SHIFT_ENTER) -> list[Alert]:
    """Lasting steps in weekly flows. Each stays on until the level comes halfway back, or for 26 weeks."""

    def build() -> list[Alert]:
        columns = {}
        for p in CORE_PRODUCTS:
            for r in F.FULL_REGIONS:
                d = F.lines(repo, p, r)
                columns.update({(p, r, m): d[m] for m in _flows(p, r)})
        frame = pd.DataFrame(columns)
        level = remove_season(frame.to_numpy(dtype=float), _positions(frame.index, "W"))
        usual = frame.rolling(52, min_periods=26).mean()
        first = int(frame.index.searchsorted(HISTORY_START)) - SHIFT_BEFORE - SHIFT_MAX - 4      # the season needed the earlier years, the scan does not
        frame, level, usual = frame.iloc[max(first, 0):], level[max(first, 0):], usual.iloc[max(first, 0):].to_numpy()
        index, found = frame.index, scan_shifts(level)
        recent = pd.DataFrame(level).rolling(4, min_periods=2).mean().to_numpy()
        base = offtake(repo).reindex(index)
        out: list[Alert] = []
        for i, (p, r, m) in enumerate(frame.columns):
            floor = np.full(len(index), MATERIAL["utilization"]) if m == "utilization" else MATERIAL["flow"] / 100 * base[p, r].to_numpy()
            size, step = found["size"][:, i], found["after"][:, i] - found["before"][:, i]
            with np.errstate(invalid="ignore"):
                hits = np.flatnonzero((size >= enter) & (np.abs(step) >= floor) & (index >= HISTORY_START))
            free = -1
            for t in hits:
                begin = t - found["length"][t, i] + 1
                if t <= free or begin <= free:                # the step it sees was reported already
                    continue
                side, old, new = (1 if step[t] > 0 else -1), found["before"][t, i], found["after"][t, i]
                end, active = t, True
                for u in range(t, min(t + SHIFT_KEEP, len(index))):
                    if not np.isnan(recent[u, i]) and side * (recent[u, i] - (old + new) / 2) <= 0:
                        active = False
                        break
                    end = u
                else:
                    active = t + SHIFT_KEEP > len(index)
                free = end
                normal = float(usual[begin - 1, i])           # average for the year before the step, season included
                since = float(np.nanmean(level[begin:end + 1, i]))      # every week at the new level: the first estimate is the one that looked largest
                out.append(Alert("level_shift", p, r, m, side, index[t], index[end], active, float(size[end] if size[end] else size[t]), float(size[t]), index[t],
                                 since=index[begin], before=normal, after=normal + since - float(old)))
        return out

    return F.cached(repo, ("shift alerts", enter), build)


# ---------------------------------------------------------------------------
# Unusual combinations (Isolation Forest)
# ---------------------------------------------------------------------------
def mix_columns(region: str) -> list[tuple[str, str, str]]:
    """The measures that describe a region: every watched line for the four main products."""
    return [(p, region, m) for p in CORE_PRODUCTS for m in ("stocks", "change_4w", *_flows(p, region))]


def mix_features(repo: Repo, region: str) -> pd.DataFrame:
    """Robust z-scores for one region, held within 6 either way. A missing value counts as normal (zero)."""
    def build() -> pd.DataFrame:
        z = statistics(repo)["z"]
        return pd.DataFrame(np.nan_to_num(np.clip(z.to_numpy(), -6, 6)), index=z.index, columns=z.columns)

    return F.cached(repo, ("mix features",), build)[mix_columns(region)]


class Forest:
    """A fitted Isolation Forest as plain arrays, so the application needs neither scikit-learn nor pickles to use it."""

    def __init__(self, arrays: dict[str, np.ndarray]):
        self.a = arrays

    @classmethod
    def from_sklearn(cls, model) -> "Forest":
        """Flatten the trees. ``depth`` holds each leaf's path length, with the usual allowance for unsplit points."""
        feature, threshold, left, right, depth, roots, base = [], [], [], [], [], [], 0
        for tree in (e.tree_ for e in model.estimators_):
            level, front, deep = np.zeros(tree.node_count), np.array([0]), 0
            while len(front):
                level[front] = deep
                front = np.concatenate([tree.children_left[front], tree.children_right[front]])
                front, deep = front[front >= 0], deep + 1
            leaf = tree.children_left < 0
            own = np.arange(tree.node_count)
            feature.append(np.where(leaf, 0, tree.feature)), threshold.append(tree.threshold)
            left.append(np.where(leaf, own, tree.children_left) + base), right.append(np.where(leaf, own, tree.children_right) + base)
            depth.append(level + _expected_depth(tree.n_node_samples)), roots.append(base)
            base += tree.node_count
        return cls({"feature": np.concatenate(feature).astype(np.int16), "threshold": np.concatenate(threshold).astype(np.float32), "left": np.concatenate(left).astype(np.int32),
                   "right": np.concatenate(right).astype(np.int32), "depth": np.concatenate(depth).astype(np.float32), "roots": np.array(roots, dtype=np.int32),
                   "scale": np.array([_expected_depth(np.array([model.max_samples_]))[0]]), "steps": np.array([max(e.tree_.max_depth for e in model.estimators_)])})

    def score(self, x: np.ndarray) -> np.ndarray:
        """0 to 1. Higher is easier to separate from the rest, so more unusual."""
        a = self.a
        x = np.asarray(x, dtype=np.float32)
        node = np.repeat(a["roots"][None, :], len(x), axis=0)
        rows = np.arange(len(x))[:, None]
        for _ in range(int(a["steps"][0])):
            node = np.where(x[rows, a["feature"][node]] <= a["threshold"][node], a["left"][node], a["right"][node])
        return 2.0 ** (-a["depth"][node].mean(axis=1, dtype=float) / float(a["scale"][0]))

    def percentile(self, x: np.ndarray) -> np.ndarray:
        """Share of earlier weeks that were less unusual when they were new. ``reference`` holds their scores."""
        return F.percentile_of(self.a["reference"], self.score(x))

    def drivers(self, row: np.ndarray, columns: list[tuple], top: int = 5) -> list[dict]:
        """Which measures make a week unusual: how far the score falls when each one is set back to normal."""
        trial = np.repeat(row[None, :], len(row) + 1, axis=0)
        trial[np.arange(len(row)), np.arange(len(row))] = 0.0
        scores = self.score(trial)
        drop = scores[-1] - scores[:-1]
        order = [i for i in np.argsort(-drop, kind="stable") if drop[i] > 0 and abs(row[i]) >= 1.0][:top]
        whole = sum(drop[i] for i in range(len(row)) if drop[i] > 0) or 1.0
        return [{"product": columns[i][0], "region": columns[i][1], "measure": columns[i][2], "z": float(row[i]), "share": 100 * float(drop[i] / whole)} for i in order]


def _expected_depth(n: np.ndarray) -> np.ndarray:
    """Average path length of an unsuccessful search in a binary tree of ``n`` points (Liu, Ting and Zhou, 2008)."""
    n = np.asarray(n, dtype=float)
    big = 2.0 * (np.log(np.maximum(n, 3) - 1.0) + np.euler_gamma) - 2.0 * (n - 1.0) / np.maximum(n, 1)
    return np.where(n <= 1, 0.0, np.where(n <= 2, 1.0, big))


@lru_cache(maxsize=2)
def _load_mix(folder: str, stamp: tuple[float, ...]) -> dict:
    """Stored results: past scores with yearly refits, and the latest forest for each region."""
    report = json.loads((Path(folder) / "combinations.json").read_text(encoding="utf-8"))
    forests: dict[str, dict] = {}
    with np.load(Path(folder) / "combinations.npz") as data:
        for name in data.files:
            region, _, part = name.partition("/")
            forests.setdefault(region, {})[part] = data[name]
    return {**report, "forests": {r: Forest(a) for r, a in forests.items()}, "stamp": stamp}


def mix_model() -> dict | None:
    """The stored model. Training publishes its two files one after the other, so a new time on either one makes it a new model."""
    folder = F.model_dir()
    files = [folder / "combinations.json", folder / "combinations.npz"]
    return _load_mix(str(folder), tuple(f.stat().st_mtime for f in files)) if all(f.exists() for f in files) else None


def mix_scores(repo: Repo) -> pd.DataFrame | None:
    """How unusual each region's mix was, as a percentile. Stored history, plus live scores for weeks after training."""
    model = mix_model()
    if model is None:
        return None

    def build() -> pd.DataFrame:
        out = {}
        for region, stored in model["regions"].items():
            s = pd.Series(stored["percentile"], index=pd.DatetimeIndex(stored["dates"]), dtype=float)
            x = mix_features(repo, region)
            s = s[s.index <= x.index[-1]]
            fresh = x[x.index > pd.Timestamp(model["trained_to"])]
            if len(fresh):
                s = pd.concat([s, pd.Series(model["forests"][region].percentile(fresh.to_numpy()), index=fresh.index)])
            out[region] = s
        return pd.DataFrame(out)

    return F.cached(repo, ("mix scores", model["stamp"]), build)


def mix_alerts(repo: Repo) -> list[Alert]:
    scores, model = mix_scores(repo), mix_model()
    if scores is None:
        return []
    out = []
    for region in scores:
        s, x = scores[region].dropna(), mix_features(repo, region)
        for e in episodes(s.to_numpy(), np.ones(len(s), dtype=bool), MIX_ENTER, MIX_EXIT):
            peak_at, last = s.index[e["peak_at"]], s.index[e["last"]]
            now = s.index[-1] if e["open"] else last
            out.append(Alert("combination", "ALL", region, "combination", 1, s.index[e["start"]], last, e["open"], float(s.loc[now]), e["peak"], peak_at,
                             drivers=_mix_drivers(model, region, x, now if e["open"] else peak_at), now=now))
    return out


def _mix_drivers(model: dict, region: str, x: pd.DataFrame, when: pd.Timestamp) -> list[dict]:
    """What set a week apart, by the model in force that week. The newest model has seen the years that followed, so it cannot say."""
    row = x.loc[when]
    if when > pd.Timestamp(model["trained_to"]):
        return model["forests"][region].drivers(row.to_numpy(), mix_columns(region))
    stored = model["regions"][region].get("drivers", {}).get(f"{when:%Y-%m-%d}", [])
    return [{"product": p, "region": region, "measure": m, "z": float(row[(p, region, m)]), "share": float(share)} for p, m, share in stored]


# ---------------------------------------------------------------------------
# All alerts together
# ---------------------------------------------------------------------------
def alerts(repo: Repo, spec: Spec = Spec()) -> list[Alert]:
    """Every alert since 2010, newest first.

    A level shift joins the seasonal alerts it overlaps instead of repeating them. It stays in
    this list, marked by ``repeats``, because it can outlive them: a step does not end when the
    seasonal alert does.
    """

    def build() -> list[Alert]:
        seasonal, shifts, mixes = [_copy(a) for a in seasonal_alerts(repo, spec)], shift_alerts(repo), mix_alerts(repo)
        by_series: dict[tuple, list[Alert]] = {}
        for a in seasonal:
            by_series.setdefault((a.product, a.region, a.measure, a.direction), []).append(a)
        separate = [_copy(a) for a in shifts]
        for s in separate:
            s.hosts = [a for a in by_series.get((s.product, s.region, s.measure, s.direction), []) if a.start <= s.last and s.start <= a.last]
            for a in s.hosts:
                if "level_shift" not in a.also:
                    a.also.append("level_shift")
                    a.since, a.before, a.after = s.since, s.before, s.after
        for m in mixes:
            named = {(d["product"], m.region, d["measure"]) for d in m.drivers}
            for a in (*seasonal, *separate):
                if (a.product, a.region, a.measure) in named and a.start <= m.last and m.start <= a.last and "combination" not in a.also:
                    a.also.append("combination")
        return sorted([*seasonal, *separate, *mixes], key=lambda a: (a.start, abs(a.peak)), reverse=True)

    return F.cached(repo, ("alerts", spec, (mix_model() or {}).get("stamp")), build)


def _copy(a: Alert) -> Alert:
    return Alert(**{**a.__dict__, "also": list(a.also), "hosts": list(a.hosts)})


def confidence(a: Alert) -> tuple[str, str]:
    """High, medium or low, with the reasons in words. The rule is fixed and has no fitted part."""
    points, why, on = 0, [], a.active and not a.fading
    if a.kind == "level_shift":                               # the test needs six weeks to see a step, so only the weeks after that show that it lasts
        held = (a.last - a.start).days // 7 + 1
        points += 3 if held >= 4 else 2
        why.append("The test averages at least six weeks.")
        why.append(f"The new level {'has held for' if a.active else 'held for'} {held} weeks since BARREL found it." if held >= 4 else
                   "BARREL found it less than four weeks ago, and some steps fade within a month." if a.active else "The new level did not hold for four weeks.")
    elif a.weeks >= 4:
        points += 2
        why.append(f"It has lasted {a.weeks} weeks." if a.active else f"It lasted {a.weeks} weeks.")
    elif a.weeks >= 2:
        points += 1
        why.append(f"{a.weeks} weekly reports {'show' if on else 'showed'} it.")
    else:
        why.append(f"Only one weekly report {'shows' if on else 'showed'} it.")
    if a.kind == "seasonal" and abs(a.peak) >= 1.5 * ENTER:
        points += 1
        why.append("At its peak it was far outside the usual spread.")
    if "level_shift" in a.also:                               # the Isolation Forest reads these same scores, so its agreement proves nothing new
        points += 1
        why.append("The level-shift test agrees.")
    if a.fading:
        points -= 1
        why.append("The latest week is less unusual.")
    return "high" if points >= 3 else "medium" if points >= 2 else "low", " ".join(why)


def rarity(repo: Repo, a: Alert, spec: Spec = Spec()) -> float | None:
    """Percent of earlier weeks in this series that were at least this far from normal."""
    if a.kind != "seasonal":
        return None
    w = watch(repo, spec)
    t, z = w.row(a.at), np.abs(w.z[:, w.columns[a.product, a.region, a.measure]])
    past = z[:t][~np.isnan(z[:t])]
    return 100 * float(np.mean(past >= z[t])) if len(past) >= 52 and not np.isnan(z[t]) else None


def contributors(repo: Repo, product: str, region: str, at: pd.Timestamp) -> list[dict]:
    """Balance lines behind an alert: four-week averages against the same weeks in the last five years.

    The effects add up to how much faster stocks built or drew than normal. Nothing is left
    out: what the national lines do not explain has its own line. This is arithmetic, not cause.
    """
    if product not in CORE_PRODUCTS or region not in F.FULL_REGIONS:
        return []

    def build() -> tuple[pd.DatetimeIndex, list[str], np.ndarray, np.ndarray]:
        d = F.lines(repo, product, region)
        names = [c for c in _LINES if c in d and not (c == "outflow" and ("demand" in d or "runs" in d))]
        flows = d[names].copy()
        if region == "US":                                    # a PADD has an implied line, so its lines always close
            flows["unexplained"] = d["stocks"].diff() * 1000 / 7 - sum(_LINES[c] * d[c] for c in names)
            names = [*names, "unexplained"]
        now = flows.rolling(4, min_periods=4).mean()
        normal = F.SeasonalPanel(now, start="2008-01-01").average()
        return normal.index, names, now.reindex(normal.index).to_numpy(), normal.to_numpy()

    index, names, now, normal = F.cached(repo, ("line averages", product, region), build)
    if at not in index:
        return []
    t, out = int(index.get_loc(at)), []
    for i, c in enumerate(names):
        value, usual = now[t, i], normal[t, i]
        if np.isnan(value) or np.isnan(usual):
            continue
        out.append({"id": c, "label": F.MEASURES[c].label, "value": float(value), "normal": float(usual), "difference": float(value - usual),
                    "effect": float(_LINES[c] * (value - usual)), "unit": "kb/d", "key": F.series_keys(product, region).get(c)})
    return sorted(out, key=lambda c: -abs(c["effect"]))


#: Balance lines and whether more of each adds to stocks (+1) or takes from them (-1).
_LINES = {"production": 1, "imports": 1, "spr_release": 1, "other_arrivals": 1, "unexplained": 1, "demand": -1, "exports": -1, "runs": -1, "outflow": -1}


# ---------------------------------------------------------------------------
# Words and records for the screen
# ---------------------------------------------------------------------------
def describe(repo: Repo, a: Alert, spec: Spec = Spec()) -> dict:
    """One alert with everything a trader needs to judge it."""
    level, reason = confidence(a)
    region = find_region(a.region)
    out = {
        "id": a.id, "kind": a.kind, "also": list(a.also), "product": a.product, "region": a.region, "measure": a.measure,
        "measure_label": "Unusual combination" if a.kind == "combination" else F.MEASURES[a.measure].label, "direction": "high" if a.direction > 0 else "low",
        "active": a.active, "fading": a.fading, "start": f"{a.start:%Y-%m-%d}", "detected_at": release_for("W", a.start.date()).at.isoformat(), "last": f"{a.last:%Y-%m-%d}", "weeks": a.weeks,
        "at": f"{a.at:%Y-%m-%d}", "score": a.score if a.active else a.peak, "strength": _weight(a), "peak_score": a.peak, "peak_at": f"{a.peak_at:%Y-%m-%d}", "confidence": level,
        "confidence_reason": reason, "rarity": rarity(repo, a, spec), "since": f"{a.since:%Y-%m-%d}" if a.since is not None else None, "drivers": [],
        "value": None, "normal": None, "low": None, "high": None, "difference": None, "difference_pct": None, "unit": None, "data_class": DataClass.DERIVED, "ref": None, "key": None,
        "note": None,
    }
    place = region.short if region else a.region
    if a.kind == "combination":
        out["drivers"] = [{**d, "label": F.MEASURES[d["measure"]].label if d["measure"] in {"utilization", "runs"} else f"{PRODUCTS[d['product']].short} {_plain(F.MEASURES[d['measure']].label)}",
                           "key": F.series_keys(d["product"], d["region"]).get(d["measure"])} for d in a.drivers]
        out.update(unit="percentile", value=out["score"], data_class=DataClass.ESTIMATED, key=next((d["key"] for d in out["drivers"] if d["key"]), None),
                   compared_with="How unusual earlier weeks in this region looked when they were new, since 2013.", contributors=[])
        named = " and ".join(_plain(d["label"]) for d in out["drivers"][:2])
        rank = "any earlier week" if out["score"] >= 99.95 else f"{math.floor(out['score'])}% of earlier weeks"
        out["headline"] = (f"The {place if a.region != 'US' else 'national'} mix of stocks and flows {'is' if a.active else 'was'} more unusual than in {rank}."
                           + (f" It {'stands' if a.active else 'stood'} out most in {named}." if named else "") + _duration(a))
        return out
    unit = F.MEASURES[a.measure].unit
    out["key"] = F.series_keys(a.product, a.region).get(a.measure) if a.region != "CUSHING" else F.stock_key("CRUDE", "CUSHING")
    out["unit"], out["contributors"] = unit, contributors(repo, a.product, a.region, a.at)
    name = _name(a, place)
    if a.kind == "level_shift":
        step, base = a.after - a.before, _base(repo, a, a.before)
        out.update(value=a.after, normal=a.before, difference=step, difference_pct=_percent(step, base) if unit != "%" else None,
                   compared_with=f"The average of the 52 weeks before the week ending {F.day(a.since)}.",
                   note=f"The average of the weeks ending {F.day(a.since)} to {F.day(a.last)}, adjusted for the season. It is not one week's figure.{NET_NOTE if a.measure == 'outflow' else ''}")
        out["headline"] = f"{name} stepped {'up' if a.direction > 0 else 'down'} by {_amount(step, base, unit)} from the week ending {F.day(a.since)}.{_duration(a)}"
        return out
    w = watch(repo, spec)
    at = w.row(a.at), w.columns[a.product, a.region, a.measure]
    value, normal = float(w.value[at]), float(w.median[at])
    gap, base = value - normal, _base(repo, a, normal)
    signed = a.measure == "change_4w"
    years = f"{a.at.year - spec.years} to {a.at.year - 1}"
    out.update(value=value, normal=normal, low=float(w.low[at]), high=float(w.high[at]), difference=gap,
               difference_pct=None if signed or unit == "%" else _percent(gap, base), compared_with=f"The median of the same time of year in {years}, two weeks either side.")
    if a.measure in {"stocks", "production", "runs", "utilization"} and out["key"]:
        single = not (a.measure == "production" and a.product == "GASOLINE")
        out["data_class"] = DataClass.REPORTED if single else DataClass.DERIVED
        out["ref"] = series_ref(out["key"], a.at) if single else None
    if signed:
        out["headline"] = f"{name} {_moved(value)} in four weeks{'' if a.active else f' to {F.day(a.at)}'}. {_usual(normal)}{_duration(a)}"
    else:
        if a.measure in FOUR_WEEK:                            # EIA prints another figure for the week, so the words must say which one this is
            name = f"The four-week average of {_plain(name) if a.region == 'US' else name}"
            out["note"] = f"The average of the four weeks to {F.day(a.at)}. It is not one week's figure.{NET_NOTE if a.measure == 'outflow' else ''}"
        verb = "reached" if not a.active else "are" if a.measure in {"stocks", "runs"} else "is"
        out["headline"] = f"{name} {verb} {_amount(gap, base, unit)} {'above' if gap > 0 else 'below'} normal{'' if a.active else f' in the week ending {F.day(a.at)}'}.{_duration(a)}"
    return out


def _duration(a: Alert) -> str:
    if a.fading:
        past = "one week" if a.weeks == 1 else f"{a.weeks} weeks"
        text = f"It was over the alert level for {past} and is now below it." if a.kind == "combination" else f"The gap was unusual for {past} and is now back within the usual spread."
        return f" {text} The alert ends if next week is the same."
    if a.active:
        return f" This has lasted {a.weeks} weeks." if a.weeks > 1 else " This is the first week."
    return f" The alert lasted {a.weeks} weeks." if a.weeks > 1 else " The alert lasted one week."


def _moved(change: float) -> str:
    return "barely moved" if abs(change) < 0.05 else f"{'rose' if change > 0 else 'fell'} {abs(change):.1f} MMbbl"


def _usual(change: float) -> str:
    return "They normally barely move." if abs(change) < 0.05 else f"They normally {'rise' if change > 0 else 'fall'} {abs(change):.1f} MMbbl."


def _name(a: Alert, place: str) -> str:
    place = "National" if a.region == "US" else place
    if a.measure == "utilization":
        return f"{place} refinery utilization"
    if a.measure == "runs":
        return f"{place} refinery runs"
    return f"{place} {F.product_name(a.product)} " + {"stocks": "stocks", "change_4w": "stocks", "production": "production", "imports": "imports", "exports": "exports",
                                   "demand": "implied demand", "outflow": "implied net outflow"}[a.measure]


def _base(repo: Repo, a: Alert, usual: float) -> float:
    """What a percentage is taken of. Zero means that none is shown."""
    if a.measure != "outflow":
        return usual
    receipts, whole = F.receipts_12m(repo, a.product, a.region).get(a.at, 0.0), offtake(repo)[a.product, a.region].get(a.at, np.nan)
    return 0.0 if receipts > FED_BY_OTHERS * whole else usual


def _percent(gap: float, base: float) -> float | None:
    return 100 * gap / abs(base) if abs(base) > 1e-9 else None


def _amount(gap: float, base: float, unit: str) -> str:
    """A size a trader can picture: percent where that makes sense, otherwise the volume."""
    if unit == "%":
        return f"{abs(gap):.0f} points"
    share = _percent(gap, base)
    volume = f"{abs(gap):.1f} MMbbl" if unit == "MMbbl" else f"{abs(gap):,.0f} kb/d"
    return volume if share is None or abs(share) > 150 else f"{abs(share):.0f}% ({volume})"


def _plain(label: str) -> str:
    return label[:1].lower() + label[1:]


# ---------------------------------------------------------------------------
# How well the alert rules behave
# ---------------------------------------------------------------------------
def quality(repo: Repo, spec: Spec = Spec()) -> dict:
    """Alerts per year, how long they last, and what the entry, exit and merge rules save."""

    def build() -> dict:
        w = watch(repo, spec)
        size = np.abs(w.z[np.asarray(w.index >= HISTORY_START)])
        years = len(size) * 7 / 365.25
        found = [a for a in alerts(repo, spec) if not a.repeats]
        with np.errstate(invalid="ignore"):
            over = size >= ENTER
        starts = over & ~np.vstack([np.zeros((1, over.shape[1]), dtype=bool), over[:-1]])
        ends = over & ~np.vstack([over[1:], np.zeros((1, over.shape[1]), dtype=bool)])
        lengths = np.concatenate([np.flatnonzero(ends[:, i]) - np.flatnonzero(starts[:, i]) + 1 for i in range(over.shape[1])])
        by_kind = {kind: _summary([a.weeks for a in found if a.kind == kind], years) for kind in METHODS}
        by_year: dict[str, int] = {}
        for a in found:
            by_year[str(a.start.year)] = by_year.get(str(a.start.year), 0) + 1
        tries = []
        for enter, leave in ((2.5, 1.5), (3.0, 2.0), (3.5, 2.0), (4.0, 2.5)):
            weeks = [e["last"] - e["start"] + 1 for i in w.columns.values() for e in episodes(w.z[:, i], w.may_open[:, i], enter, leave)]
            tries.append({"enter": enter, "exit": leave, "used": (enter, leave) == (ENTER, EXIT), **_summary(weeks, years)})
        return {"start": f"{HISTORY_START:%Y-%m-%d}", "years": years, "series_watched": size.shape[1], "all": _summary([a.weeks for a in found], years), "by_kind": by_kind,
                "by_year": dict(sorted(by_year.items())), "simple_rule": _summary(lengths, years), "thresholds": tries}

    return F.cached(repo, ("alert quality", spec, (mix_model() or {}).get("stamp")), build)


def _summary(weeks, years: float) -> dict:
    """Alerts a year, their middle length and how many lasted one week, from the length of each. A yearly rate needs a year."""
    weeks = np.asarray(weeks)
    return {"alerts_per_year": len(weeks) / years if years >= 1 else None, "median_weeks": float(np.median(weeks)) if len(weeks) else None, "one_week_share": 100 * float(np.mean(weeks == 1)) if len(weeks) else None}


def matching(repo: Repo, *, product: str | None = None, region: str | None = None, status: str = "active", since: str | pd.Timestamp | None = None, spec: Spec = Spec()) -> list[Alert]:
    """Alerts that fit the filters. Active ones come first, by confidence and size. Then the rest, newest first."""
    chosen = [a for a in alerts(repo, spec) if not a.repeats and (product is None or a.product in {product, "ALL"}) and (region is None or a.region == region)
              and (status == "all" or a.active == (status == "active")) and (since is None or a.last >= pd.Timestamp(since))]
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(chosen, key=lambda a: (not a.active, rank[confidence(a)[0]] if a.active else 0, -a.last.value if not a.active else -_weight(a)))


def check(product: str | None, region: str | None) -> None:
    """Refuse a market that BARREL does not watch. An empty list would read as a calm market."""
    if product is not None and product not in CORE_PRODUCTS:
        raise ValueError(f"BARREL does not watch {F.product_name(product)} for unusual weeks. It watches gasoline, distillate, jet fuel and crude.")
    if product is not None and region is not None and not (F.supported(product, region) or (product, region) == ("CRUDE", "CUSHING")):
        raise ValueError(f"BARREL does not watch {F.product_name(product)} in {F.place(region)}, because EIA publishes no weekly figures for it there.")


def select(repo: Repo, limit: int = 100, spec: Spec = Spec(), **filters) -> list[dict]:
    """The first ``limit`` matching alerts, described for the screen."""
    return [describe(repo, a, spec) for a in matching(repo, spec=spec, **filters)[:limit]]


def chart(repo: Repo, product: str, region: str, measure: str, start: str | pd.Timestamp | None = None, spec: Spec = Spec()) -> dict:
    """One watched measure with its normal band and its alerts, so an alert on a calculated line can be drawn too.

    It starts in 2015 unless ``start`` says otherwise. A view of the past gets at least five years.
    """
    values, stats = watched(repo), statistics(repo, spec)
    if (product, region, measure) not in stats["z"]:
        have = [m for p, r, m in values.columns if (p, r) == (product, region)]
        raise LookupError(f"BARREL does not watch {measure} for {F.product_name(product)} in {F.place(region)}." + (f" Choose from {', '.join(have)}." if have else ""))
    begin = pd.Timestamp(start) if start is not None else min(pd.Timestamp("2015-01-01"), values.index[-1] - pd.DateOffset(years=5))
    frame = pd.DataFrame({"value": values[product, region, measure], **{k: stats[k][product, region, measure] for k in ("median", "low", "high", "z")}}).loc[begin:]
    if frame.empty:
        raise LookupError(f"There is no data after {F.day(begin)}.")
    key = F.stock_key("CRUDE", "CUSHING") if region == "CUSHING" else F.series_keys(product, region).get(measure)
    spans = [a for a in alerts(repo, spec) if not a.repeats and (a.product, a.region, a.measure) == (product, region, measure) and a.last >= frame.index[0]]
    item, digits = F.MEASURES[measure], _digits(measure)
    # Every other figure watched in this market, in the latest week, so a screen can show what is ordinary too.
    on = {a.measure: a.id for a in alerts(repo, spec) if a.active and not a.repeats and (a.product, a.region) == (product, region)}
    measures = [{"id": m, "label": _label(m), "unit": F.MEASURES[m].unit, "alert": on.get(m), "value": _latest(values[p, r, m], _digits(m)),
                 "normal": _latest(stats["median"][p, r, m], _digits(m)), "score": _latest(stats["z"][p, r, m], 2)} for p, r, m in stats["z"].columns if (p, r) == (product, region)]
    return {
        "product": product, "region": region, "measure": measure, "label": _label(measure), "unit": item.unit, "note": item.note or None, "key": key,
        "data_class": DataClass.REPORTED if key and measure in {"stocks", "production", "runs", "utilization"} else DataClass.DERIVED,
        "dates": [f"{d:%Y-%m-%d}" for d in frame.index], **{c: F.rounded(frame[c], 2 if c == "z" else digits) for c in ("value", "median", "low", "high", "z")},
        "alerts": [{"id": a.id, "kind": a.kind, "direction": "high" if a.direction > 0 else "low", "start": f"{a.start:%Y-%m-%d}", "last": f"{a.last:%Y-%m-%d}", "active": a.active,
                    "weeks": a.weeks, "peak_score": a.peak, "since": f"{a.since:%Y-%m-%d}" if a.since is not None else None, "before": a.before, "after": a.after} for a in spans],
        "enter": ENTER, "exit": EXIT, "measures": measures}


def _label(measure: str) -> str:
    """A watched measure by name. A four-week average says so, because it differs from the figure that EIA prints for the week."""
    return F.MEASURES[measure].label + (", four-week average" if measure in FOUR_WEEK else "")


def _digits(measure: str) -> int:
    return 1 if F.MEASURES[measure].unit in {"kb/d", "%"} else 3


def _latest(series: pd.Series, digits: int) -> float | None:
    value = series.iloc[-1]
    return None if np.isnan(value) else round(float(value), digits)


def _weight(a: Alert) -> float:
    """How large an alert is against the level that opens one, which is 1. The raw scores have different units, so only this compares alerts of every kind."""
    size = a.score if a.active else a.peak
    if a.kind == "combination":
        return (size - MIX_EXIT) / (MIX_ENTER - MIX_EXIT)
    return abs(size) / (SHIFT_ENTER if a.kind == "level_shift" else ENTER)
