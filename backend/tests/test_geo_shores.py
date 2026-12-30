"""The fine shores of the flat map: what counts as a shore, which region a piece of land belongs to, where rivers end, and what is left out."""

from __future__ import annotations

import sys

import numpy as np
import pytest
import shapely

from barrel.config import PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "tools"))

G = pytest.importorskip("geo_shores", reason="The tools that build the map need shapely and pyproj.")

COL, ROW = 20, 10
X, Y = G.square(COL, ROW)[:2]


def box(x0: float, y0: float, x1: float, y1: float):
    """A box in km from the lower left corner of the square."""
    return shapely.box(X + x0, Y + y0, X + x1, Y + y1)


def away(number: int) -> int:
    return -(number + 1) // 2 if number & 1 else number // 2


def read(data) -> list[tuple[str, list[tuple[float, float]], list[str]]]:
    """Every ring of a square: its region, its points in km, and what the edge after each point is."""
    numbers, at, out = data.tolist(), 1, []
    for _ in range(numbers[0]):
        region, rings = numbers[at], numbers[at + 1]
        at += 2
        for _ in range(rings):
            n, pairs = numbers[at], numbers[at + 1:at + 1 + 2 * numbers[at]]
            at += 1 + 2 * n
            x = y = G.SQUARE * G.STEPS // 2                      # Each point is a step from the one before, and the first from the middle.
            points = []
            for dx, dy in zip(pairs[::2], pairs[1::2]):
                x, y = x + away(dx >> 1), y + away(dy >> 1)
                points.append((x / G.STEPS, y / G.STEPS))
            out.append((G.REGIONS[region - 1], points,
                        ["bank" if y & 1 else "sea" if x & 1 else "" for x, y in zip(pairs[::2], pairs[1::2])]))
    assert at == len(numbers)
    return out


def shores(rings, *kinds: str) -> set[frozenset]:
    return {frozenset((points[i], points[(i + 1) % len(points)])) for _, points, edges in rings for i, kind in enumerate(edges) if kind in (kinds or ("sea", "bank"))}


NOTHING = shapely.Polygon()


def test_an_edge_is_a_shore_only_where_land_meets_water():
    size = G.SQUARE
    rings = read(G.packed({"P2": box(0, 0, 80, 100), "P3": box(80, 0, size, 100)}, (X, Y), NOTHING, NOTHING))
    assert {region for region, *_ in rings} == {"P2", "P3"}
    assert max(max(part) for part in ([*data] for data in [G.packed({"P2": box(0, 0, 80, 100)}, (X, Y), NOTHING, NOTHING)])) < 2 ** 16
    # The upper side is a coast. The border between the regions and the sides of the square are not.
    assert shores(rings) == {frozenset({(0, 100), (80, 100)}), frozenset({(80, 100), (size, 100)})}


def test_a_long_edge_gets_a_point_in_the_middle_that_its_neighbour_shares():
    size = G.SQUARE
    rings = read(G.packed({"P2": box(0, 0, size, 80), "P3": box(0, 80, size, 120)}, (X, Y), NOTHING, NOTHING))
    middle = (size / 2, 80)
    assert all(middle in points for _, points, _ in rings), "a side of the square is twice as long as the file allows"
    assert shores(rings) == {frozenset({(0, 120), (size / 2, 120)}), frozenset({(size / 2, 120), (size, 120)})}


def test_a_land_border_is_no_shore():
    north = shapely.LineString([(X, Y + 100), (X + G.SQUARE, Y + 100)])
    assert G.packed({"P2": box(0, 0, G.SQUARE, 100)}, (X, Y), north, NOTHING) is None, "a square without any shore needs no fine land"


def test_a_river_bank_is_not_the_outline_of_a_region():
    """The map marks a region along its coast. A river that runs through it is no part of its outline."""
    counties, river = box(0, 0, G.SQUARE, 100), box(40, 0, 41, 100)
    rings = read(G.packed({"P1B": shapely.difference(counties, river)}, (X, Y), NOTHING, shapely.boundary(counties)))
    kilometres = lambda kind: sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in map(tuple, shores(rings, kind)))
    assert kilometres("bank") == 2 * 100, "both banks, from the south to the coast"
    assert kilometres("sea") == G.SQUARE - 1, "the whole coast, without the mouth of the river"
    assert all({x for x, _ in edge} <= {40, 41} for edge in shores(rings, "bank"))


def test_a_square_that_is_all_land_is_left_out():
    assert G.packed({"P4": box(0, 0, G.SQUARE, G.SQUARE)}, (X, Y), NOTHING, NOTHING) is None


def test_land_beyond_the_usual_shapes_belongs_to_the_nearest_region():
    regions = {"P1B": box(0, 0, 50, 50), "P1A": box(50, 0, 100, 50)}
    fine = shapely.union_all([box(0, 0, 100, 50), box(10, 50, 20, 53), box(90, 50, 95, 54)])         # Two spits that the usual shapes lack.
    parts = G.by_region(fine, regions)
    assert parts["P1B"].area == pytest.approx(50 * 50 + 30) and parts["P1A"].area == pytest.approx(50 * 50 + 20)
    assert not shapely.intersection(parts["P1A"], parts["P1B"]).area


def test_specks_disappear_and_harbours_stay():
    side = 0.03 ** 0.5
    land = shapely.difference(box(0, 0, 40, 40), shapely.union_all([box(10, 10, 10.3, 10.3), box(20, 20, 22, 21)]))      # A pond and a basin.
    kept = G.clean(shapely.union_all([land, box(60, 60, 60 + side * 0.9, 60 + side * 0.9), box(70, 70, 71, 71)]), 0.03)
    assert len(shapely.get_parts(kept)) == 2, "the speck is gone, the island stays"
    assert sum(len(p.interiors) for p in shapely.get_parts(kept)) == 1, "the pond is gone, the basin stays"


def test_a_channel_stays_and_a_creek_goes():
    river, creek = box(0, 20, 30, 20.3), box(10, 5, 10.05, 20)                                    # 300 metres wide, and 50.
    pier = box(20, 20, 20.05, 20.2)
    water = G.calm(shapely.difference(shapely.union_all([river, creek]), pier), 0.08)
    assert water.area == pytest.approx(river.area, rel=0.01)
    assert not water.contains(shapely.Point(X + 10.02, Y + 10)) and water.contains(shapely.Point(X + 20.02, Y + 20.1)), "the creek is land, the pier is water"


@pytest.mark.parametrize(("kind", "square_metres", "counts"), [
    ("H3010", 30_000, True), ("H3010", 10_000, False),          # A reach of a river, and a ditch.
    ("H3020", 30_000, True), ("H2051", 300_000, True),          # A canal and a small bay.
    ("H2030", 2_000_000, False), ("H2030", 5_000_000, True),    # A marsh pond and a lake.
    ("H2030", None, False)])
def test_rivers_and_harbours_count_and_marsh_ponds_do_not(kind, square_metres, counts):
    assert G.is_wide({"MTFCC": kind, "AWATER": square_metres}) is counts


def beyond(river: list[tuple[float, float]], *waters) -> list[list[tuple[float, float]]]:
    """The parts of a river that are left beside these waters: the first and last point of each, in km from the corner."""
    water = G.Water([(G.square(COL, ROW), shapely.union_all(waters))])
    parts = G.beyond_water(np.array(river, float) + (X, Y), water)
    return [[(round(x - X, 2), round(y - Y, 2)) for x, y in (part.coords[0], part.coords[-1])] for part in parts]


def test_a_river_steps_back_beside_its_true_course():
    """The usual line runs 1.5 km north of the channel. Drawn next to it, it would look like a second river."""
    channel = box(50, 20, 100, 20.3)
    [[start, end]] = beyond([(0, 21.8), (100, 21.8)], channel)
    assert start == (0, 21.8) and end == (50, 20.3), "it comes from the west and ends at the head of the channel"


def test_a_gap_in_the_wide_water_keeps_its_river():
    assert beyond([(0, 21), (90, 21)], box(0, 20, 30, 20.3), box(45, 20, 90, 20.3)) == [[(30, 20.3), (45, 20.3)]]


def test_a_lake_near_by_does_not_take_a_river():
    river = [(0, 20), (100, 20)]
    assert beyond(river, box(40, 21, 43, 23), box(46, 16, 49, 18)) == [river]


@pytest.mark.parametrize("mouth", [48.5, 52])                      # The usual line stops short of the true river, or runs across it.
def test_a_tributary_ends_at_the_true_bank(mouth):
    assert beyond([(0, 40), (mouth, 40)], box(50, 0, 50.3, 100)) == [[(0, 40), (50, 40)]]


def test_the_rivers_of_a_square_follow_its_land(monkeypatch):
    monkeypatch.setattr(G, "read_shapes", lambda *_, **__: [({"rank": 3}, shapely.MultiLineString([[(X + 80, Y - 40), (X + 80, Y + 98)], [(X + 900, Y), (X + 900, Y + 50)]]))])
    rivers = G.Rivers({(COL, ROW): box(0, 0, G.SQUARE, 100)}, NOTHING)              # The sea begins at 100 km.
    count, rank, n, *numbers = rivers.packed(COL, ROW).tolist()
    assert (count, rank, len(numbers)) == (1, 3, 2 * n), "the river far away belongs to no square"
    assert not any(number & 1 for number in numbers), "a river is no shore"
    steps = np.array([away(number >> 1) for number in numbers]).reshape(-1, 2).cumsum(axis=0) / G.STEPS + G.SQUARE / 2
    assert steps[0].tolist() == [80, 0] and steps[-1].tolist() == [80, 100], "from the side of the square to the coast"


def test_a_crack_along_a_land_border_is_no_water(monkeypatch):
    """Two sets of shapes meet to within some metres. Taken for water, that gap would swallow the Rio Grande."""
    monkeypatch.setattr(G, "read_shapes", lambda *_, **__: [({"rank": 4}, shapely.LineString([(X + 10, Y + 60), (X + 150, Y + 60.5)]))])
    rivers = G.Rivers({(COL, ROW): box(0, 0, G.SQUARE, 60)}, box(0, 60.005, G.SQUARE, G.SQUARE))
    assert [round(line.length) for line in rivers.tree.geometries] == [140]
