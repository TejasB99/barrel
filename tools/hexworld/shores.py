"""Keep narrow land, narrow water and small islands on the map.

"Land when at least half of it is land" is right for most of the coast, but it cuts everything that is narrower than a
hexagon: the arm of Cape Cod, the bird's foot of the Mississippi, Puget Sound, the Golden Gate. A map without them is
hard to recognise. So five more rules follow, each decided hexagon by hexagon, clearest case first:

1. A port or city gives its hexagon back to the water where it would plug a bay. New Haven would close Long Island Sound.
2. A channel stays open where water really runs through a hexagon from one side to the other, and land does not.
3. A neck of land stays whole where land really runs through.
4. An island gets as many hexagons as its area is worth.
5. A peninsula reaches as far as the last hexagon with a fair share of land.
"""

from __future__ import annotations

import numpy as np
import rasters as R
from geo import HexGrid
from scipy.ndimage import binary_dilation, label

PLUG = 0.65                    # share of water from which a port or city gives way, if land lies on at least five sides
CHANNEL = 0.3                  # share of sea or lake from which a channel stays open
NECK = 0.25                    # share of dry land from which a neck of land stays whole
SOLID = 0.2                    # share of dry land that a tip or an island needs in each hexagon
MAINLAND = 10_000              # km2 on the map. Smaller pieces of land are islands
FULL = np.ones((3, 3), bool)   # pixels that touch at a corner count as connected


def groups(ring: np.ndarray) -> int:
    """How many separate groups of True there are around a hexagon."""
    return int((ring & ~np.roll(ring, 1)).sum())


class Shores:
    """Land and water of one grid while the rules change them."""

    def __init__(self, grid: HexGrid, land: np.ndarray, outline: np.ndarray, dry: np.ndarray, fixed: np.ndarray) -> None:
        self.grid, self.outline, self.dry, self.fixed = grid, outline, dry, fixed
        self.land = np.append(land, False)                          # the extra last place stands for "outside the grid"
        self.inner = (grid.neighbors >= 0).all(axis=1)
        # The official coast and the lakes decide what connects. Ponds in a marsh would cut the delta of the Mississippi to pieces.
        self.wet = (np.asarray(R.load("owner")) == 0) | (np.asarray(R.load("lake")) > 0)

    def around(self, cell: int) -> np.ndarray:
        return self.land[self.grid.neighbors[cell]]

    def order(self, chosen: np.ndarray, share: np.ndarray) -> np.ndarray:
        cells = np.flatnonzero(chosen & self.inner)
        return cells[np.argsort(-share[cells], kind="stable")]

    def passes(self, cell: int, water: bool) -> bool:
        """True if water, or land, runs through a hexagon from one group of neighbours to another group."""
        grid, wanted = self.grid, self.around(cell) != water
        x, y = (float(c[cell]) for c in grid.centers)
        reach = grid.radius + 2
        c0, r0, size = int(x - reach - R.X0), int(y - reach - R.Y0), int(2 * reach) + 2
        part = self.wet[r0:r0 + size, c0:c0 + size] == water
        owner = grid.cell_at(*np.meshgrid(R.X0 + c0 + np.arange(part.shape[1]) + 0.5, R.Y0 + r0 + np.arange(part.shape[0]) + 0.5))
        group = np.cumsum(wanted & ~np.roll(wanted, 1))
        group[group == 0] = group.max()                             # the ring closes: its first places belong to the last group
        pieces, count = label(part & (owner == cell), FULL)
        for piece in range(1, count + 1):
            near = binary_dilation(pieces == piece, FULL) & part
            if len({int(group[k]) for k, n in enumerate(grid.neighbors[cell]) if wanted[k] and (near & (owner == n)).any()}) > 1:
                return True
        return False

    def free(self, cell: int) -> bool:
        """True if a water hexagon may turn into land without closing a channel."""
        return bool(self.inner[cell]) and not self.land[cell] and not (groups(self.around(cell)) > 1 and self.passes(cell, True))

    def plugs(self, places: np.ndarray) -> None:
        for c in self.order(places & self.land[:-1] & ~self.fixed & (self.dry <= 1 - PLUG), -self.dry):
            if self.around(c).sum() >= 5:
                self.land[c] = False

    def channels(self) -> None:
        for c in self.order(self.land[:-1] & ~self.fixed & (1 - self.outline >= CHANNEL), 1 - self.outline):
            if groups(self.around(c)) > 1 and self.passes(c, True) and not self.passes(c, False):
                self.land[c] = False

    def necks(self) -> None:
        for c in self.order(~self.land[:-1] & (self.dry >= NECK), self.dry):
            if groups(self.around(c)) > 1 and self.passes(c, False):
                self.land[c] = True

    def islands(self) -> np.ndarray:
        """Give islands their hexagons. Returns the share of each hexagon that belongs to the mainland."""
        grid = self.grid
        pieces, count = label(~self.wet, FULL)
        area = np.bincount(pieces.ravel(), minlength=count + 1)
        area[0] = 0
        row, col = np.nonzero(((area > 0) & (area < MAINLAND))[pieces])
        island, cell = pieces[row, col].astype(np.int64), grid.cell_at(R.X0 + col + 0.5, R.Y0 + row + 0.5)
        island, cell = island[cell >= 0], cell[cell >= 0]
        pairs, pixels = np.unique(island * grid.size + cell, return_counts=True)
        owner, cells = np.divmod(pairs, grid.size)
        for i in (i for i in np.unique(owner) if area[i] >= grid.area / 2):
            own = cells[owner == i][np.argsort(-pixels[owner == i], kind="stable")]
            share = np.sort(pixels[owner == i])[::-1] / grid.area
            lacking = round(area[i] / grid.area) - int(self.land[own[share >= 0.25]].sum())
            for c in [c for c, s in zip(own, share) if min(s, self.dry[c]) >= SOLID and self.free(c)][:max(lacking, 0)]:
                self.land[c] = True
        return self.outline - np.bincount(cell, minlength=grid.size) / grid.area

    def tips(self, main: np.ndarray, limit: float) -> None:
        for _ in range(4):                                          # a peninsula grows by one hexagon each time
            for c in self.order(~self.land[:-1] & (main >= limit) & (self.dry >= SOLID), self.dry):
                if self.around(c).sum() == 1 and self.free(c):
                    self.land[c] = True


def refine(grid: HexGrid, land: np.ndarray, outline: np.ndarray, dry: np.ndarray, fixed: np.ndarray, places: np.ndarray, tip: float) -> np.ndarray:
    """Land or water after the five rules.

    ``outline`` is the share of each hexagon inside the official coast, ``dry`` the share without its bays and lakes.
    ``fixed`` hexagons stay land, ``places`` do unless they plug a bay or close a channel. ``tip`` is the outline share that
    a peninsula needs in its last hexagon.
    """
    shores = Shores(grid, land, outline, dry, fixed)
    shores.plugs(places)
    shores.channels()
    shores.necks()
    shores.tips(shores.islands(), tip)
    shores.necks()                                                  # a new tip can end one hexagon away from the next land
    return shores.land[:-1]


def closed_in(grid: HexGrid, sea: np.ndarray) -> np.ndarray:
    """Sea hexagons that no other sea hexagon joins to the rim of the map."""
    reached = sea & (grid.neighbors < 0).any(axis=1)
    while True:
        more = sea & ~reached & np.append(reached, False)[grid.neighbors].any(axis=1)
        if not more.any():
            return sea & ~reached
        reached |= more
