import { hexCorner, type XY } from "../engine/geo";
import { COVER, type Level } from "../engine/world";
import type { Course } from "./edges";
import type { FineRegion } from "./regions";
import { joined } from "./shapes";

/** What lies beyond a side of a region: another region, the sea, or another country. */
export type Beyond = "region" | "sea" | "abroad";

/**
 * A true border stops at the true coast, and the coast of the hexagons runs a little beside it. These short links lead from
 * the open end of each border to the corner where the hexagons change region, so an outline closes. `reach` is in km.
 */
export function links(borders: readonly Course[], coast: readonly Course[], reach: number): Course[] {
  const endsOf = ({ points }: Course) => [points[0]!, points.at(-1)!], key = ([x, y]: XY) => `${x.toFixed(3)} ${y.toFixed(3)}`;
  const meeting = new Map<string, number>();
  for (const line of borders) for (const end of endsOf(line)) meeting.set(key(end), (meeting.get(key(end)) ?? 0) + 1);
  const corners = coast.flatMap((line) => {
    const [a, b] = endsOf(line) as [XY, XY];
    return key(a) === key(b) ? [] : [a, b].map((at) => ({ at, region: line.sides![0] }));
  });
  const open = borders.flatMap((line) => endsOf(line).filter((end) => meeting.get(key(end)) === 1).map((end) => ({ end, sides: line.sides! })));
  const pairs = open.flatMap(({ end, sides }) => corners.filter(({ region }) => sides.includes(region)).map(({ at }) => ({ end, at, sides, away: Math.hypot(at[0] - end[0], at[1] - end[1]) })));
  // The nearest pairs first, and each end and corner once. Otherwise the islands of a river mouth would all lead to one corner.
  const used = new Set<string>();
  return pairs.filter(({ away }) => away < reach).sort((a, b) => a.away - b.away).flatMap(({ end, at, sides }): Course[] => {
    if (used.has(key(end)) || used.has(`corner ${key(at)}`)) return [];
    used.add(key(end)).add(`corner ${key(at)}`);
    return [{ points: [end, at], sides }];
  });
}

/**
 * The outline of every region along the edges of its hexagons. Hexagons have no true coast, so where the map shows
 * hexagons, a mark on a region has to follow these edges.
 */
export function plateEdges(level: Level, codes: readonly string[]): Record<Beyond, Course[]> {
  const { grid, cell, region, cover } = level, found = new Map<string, [XY, XY][]>();
  const regionOf = (slot: number) => (slot < 0 || level.isWater(slot) ? 0 : region[slot]!);
  for (let i = 0; i < level.count; i++) {
    const own = regionOf(i);
    if (!own) continue;
    const [x, y] = grid.center(cell[i]!);
    grid.neighbors(cell[i]!).forEach((next, k) => {
      const slot = level.slotOf(next), other = regionOf(slot);
      // Two regions meet at one edge, so only one of them reports it. A lake inside a region has no outline.
      if (other === own || other > own || (!other && slot >= 0 && region[slot] === own)) return;
      const beyond: Beyond = other ? "region" : slot >= 0 && cover[slot] === COVER.foreign ? "abroad" : "sea";
      const [ax, ay] = hexCorner(k), [bx, by] = hexCorner(k + 1), key = `${beyond} ${codes[own]} ${other ? codes[other] : ""}`;
      const list = found.get(key) ?? [];
      found.set(key, list);
      list.push([[x + ax * grid.radius, y + ay * grid.radius], [x + bx * grid.radius, y + by * grid.radius]]);
    });
  }
  const out: Record<Beyond, Course[]> = { region: [], sea: [], abroad: [] };
  for (const [key, edges] of found) {
    const [beyond, own, other] = key.split(" ") as [Beyond, FineRegion, FineRegion | ""];
    for (const points of joined(edges)) out[beyond].push({ points, sides: [own, other || null] });
  }
  return out;
}
