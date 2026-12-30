"""What lies inside each hexagon: counts and heights from the 1 km rasters.

This step only measures. ``rules.py`` decides what the numbers mean, so limits can change without measuring again.
"""

from __future__ import annotations

import sys

import geo
import numpy as np
import rasters as R
from geo import LARGE, SMALL, HexGrid
from scipy.ndimage import maximum_filter, minimum_filter
from sources import BARE_NONE, WORK

from barrel.store.raw import replace_when_free  # noqa: E402

STATES = 52                    # 50 states and the District of Columbia, plus none
#: Land cover classes of the source, in the order of the columns of ``cover``.
CLASSES = (0, 11, 12, 21, 22, 23, 24, 31, 41, 42, 43, 51, 52, 71, 72, 73, 74, 81, 82, 90, 95)
SEA_FLOOR = -100               # metres. A height below this under a land pixel is sea floor that the coarser coast let in
LOCAL = 7                      # km. Local relief is the highest minus the lowest point of a square of this size


def measure(grid: HexGrid) -> dict[str, np.ndarray]:
    """One row of results for every cell of a grid."""
    n = grid.size
    out = {
        "pixels": np.zeros(n, np.uint16), "states": np.zeros((n, STATES), np.uint16), "lake_states": np.zeros((n, STATES), np.uint16),
        "foreign": np.zeros(n, np.uint16), "sea": np.zeros(n, np.uint16), "lake": np.zeros(n, np.uint16), "lake_id": np.zeros(n, np.uint8),
        "mean": np.zeros(n, np.float32), "spread": np.zeros(n, np.float32), "depth": np.zeros(n, np.float32),
        "low": np.zeros(n, np.float32), "middle": np.zeros(n, np.float32), "high": np.zeros(n, np.float32), "top": np.zeros(n, np.float32), "local": np.zeros(n, np.float32),
        "bare": np.full(n, -1, np.float32),
        "cover": np.zeros((n, len(CLASSES)), np.uint16),
    }
    height, owner, lake, cover, bare = (R.load(name) for name in ("height", "owner", "lake", "cover", "bare"))
    column = np.zeros(256, np.uint8)
    column[list(CLASSES)] = np.arange(len(CLASSES))
    xs, ys = R.axes()
    step, margin = 2 * LARGE.rise, LOCAL // 2
    batch = round(step / grid.rise)
    for first in range(0, grid.rows, batch):
        last = min(first + batch, grid.rows)
        low = geo.EXTENT.y0 + first * grid.rise - grid.radius
        top = geo.EXTENT.y0 + (last - 1) * grid.rise + grid.radius
        r0, r1 = max(int(low - R.Y0), 0), min(int(np.ceil(top - R.Y0)), R.ROWS)
        cell = np.concatenate([grid.cell_at(*np.meshgrid(xs[c:c + 1600], ys[r0:r1])).astype(np.int32) for c in range(0, R.COLS, 1600)], axis=1)
        keep = (cell >= first * grid.cols) & (cell < last * grid.cols)
        base, size = first * grid.cols, (last - first) * grid.cols
        here = slice(base, base + size)
        cell = cell[keep] - base
        who, wet = np.asarray(owner[r0:r1])[keep], np.asarray(lake[r0:r1])[keep]

        # Local relief, with a few rows more on each side so that no edge shows.
        a, b = max(r0 - margin, 0), min(r1 + margin, R.ROWS)
        block = np.maximum(np.asarray(height[a:b]), 0)
        local = (maximum_filter(block, LOCAL) - minimum_filter(block, LOCAL))[r0 - a:r1 - a][keep]
        metres = np.asarray(height[r0:r1])[keep].astype(np.float32)

        def count(select, columns=None, among=None):
            if columns is None:
                return np.bincount(cell[select], minlength=size)
            return np.bincount(cell[select] * among + columns[select], minlength=size * among).reshape(size, among)

        land, is_lake = (who > 0) & (wet == 0), wet > 0
        ours = land & (who != R.FOREIGN)
        sea = (who == 0) & ~is_lake
        out["pixels"][here] = count(slice(None))
        out["states"][here] = count(ours, who.astype(np.int32), STATES)
        out["lake_states"][here] = count(is_lake & (who > 0) & (who != R.FOREIGN), who.astype(np.int32), STATES)
        out["foreign"][here], out["sea"][here], out["lake"][here] = count(land & ~ours), count(sea), count(is_lake)
        if is_lake.any():
            out["lake_id"][here] = count(is_lake, wet.astype(np.int32), 256)[:, 1:].argmax(axis=1) + 1
            out["lake_id"][here][out["lake"][here] == 0] = 0
        out["cover"][here] = count(ours, column[np.asarray(cover[r0:r1])[keep]].astype(np.int32), len(CLASSES))

        empty = np.asarray(bare[r0:r1])[keep]
        known = ours & (empty != BARE_NONE)
        number = np.bincount(cell[known], minlength=size)
        some = number > 0
        out["bare"][here][some] = np.bincount(cell[known], empty[known], size)[some] / number[some]

        under = sea & (metres < 0)
        total = np.bincount(cell[under], metres[under], size)
        out["depth"][here] = total / np.maximum(np.bincount(cell[under], minlength=size), 1)

        solid = land & (metres > SEA_FLOOR)
        where, value = cell[solid], metres[solid]
        number = np.bincount(where, minlength=size)
        some = np.maximum(number, 1)
        mean = np.bincount(where, value, size) / some
        out["mean"][here] = mean
        out["spread"][here] = np.sqrt(np.bincount(where, (value - mean[where]) ** 2, size) / some)
        start = np.cumsum(number) - number
        ordered = value[np.lexsort((value, where))]
        rugged = local[solid]
        rugged = rugged[np.lexsort((rugged, where))]
        full = number > 0
        for name, series, share in (("low", ordered, 0.1), ("middle", ordered, 0.6), ("high", ordered, 0.9), ("top", ordered, 1), ("local", rugged, 0.5)):
            out[name][base + np.flatnonzero(full)] = series[(start[full] + share * (number[full] - 1)).astype(int)]
    return out


def lake_levels() -> np.ndarray:
    """Surface height of every lake, in metres, by its number in ``lakes.geojson`` (from 1)."""
    height, lake, names = R.load("height"), R.load("lake"), R.lake_names()
    found: list[list[np.ndarray]] = [[] for _ in range(len(names) + 1)]
    for rows in R.strips():
        ids = np.asarray(lake[rows])
        wet = ids > 0
        if wet.any():
            i, h = ids[wet], np.asarray(height[rows])[wet]
            for k in np.unique(i):
                found[k].append(h[i == k])
    # The surface is flat and is the lowest ground around, so a low percentile finds it even when the outline is a little too wide.
    levels = [0.0] + [R.GREAT_LAKES.get(name) or (np.percentile(np.concatenate(f), 25) if f else 0) for name, f in zip(names, found[1:])]
    return np.array(levels, np.float32)


def build() -> None:
    for name, grid in (("large", LARGE), ("small", SMALL)):
        np.savez(WORK / f"hex_{name}.part.npz", **measure(grid))
        replace_when_free(WORK / f"hex_{name}.part.npz", WORK / f"hex_{name}.npz")
    np.save(WORK / "lake_levels.npy", lake_levels())


if __name__ == "__main__":
    import time

    began = time.perf_counter()
    build()
    print(f"measured in {time.perf_counter() - began:.1f} s", file=sys.stderr)
