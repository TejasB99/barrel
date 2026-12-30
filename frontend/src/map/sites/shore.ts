import type { Level } from "../engine/world";

/**
 * Where the water is. The map draws the coast along the edges of its hexagons, so a dock at its true position can lie a few
 * kilometres inland on the map. Its miniature stands at the nearest shore instead, never farther away than one hexagon.
 */
export interface Shore {
  /** Where land and water meet. */
  x: number;
  y: number;
  /** From the site towards the water, one long. */
  dx: number;
  dy: number;
  km: number;
}

const RAYS = 32, WAYS = Array.from({ length: RAYS }, (_, k) => [Math.cos((k * 2 * Math.PI) / RAYS), Math.sin((k * 2 * Math.PI) / RAYS)] as const);

/** True on water, and where this level of the map has no hexagon. */
export function wetAt(level: Level, x: number, y: number): boolean {
  const i = level.at(x, y);
  return i < 0 || level.isWater(i);
}

/** Nearest sea or lake on one level of the hexagons, or null. */
export function shoreAt(level: Level, x: number, y: number, most: number): Shore | null {
  const step = level.grid.radius / 12, wet = (px: number, py: number) => wetAt(level, px, py);
  if (wet(x, y)) {
    // Already afloat: look back for the land.
    const land = first(x, y, step, most, (px, py) => !wet(px, py));
    return land && { x: x + land.dx * land.km, y: y + land.dy * land.km, dx: -land.dx, dy: -land.dy, km: land.km };
  }
  const water = first(x, y, step, most, wet);
  return water && { x: x + water.dx * water.km, y: y + water.dy * water.km, ...water };
}

/** Where along an edge of a hexagon a quay can stand, as shares of its length from the middle. */
const ALONG = [0, -0.27, 0.27];

/** All shores within `most` km, nearest first. Each lies on a straight edge between land and water, away from the corners. */
export function shoresNear(level: Level, x: number, y: number, most: number): Shore[] {
  const { grid } = level, found: Shore[] = [], first = grid.cellAt(x, y), seen = new Set([first]);
  if (first < 0) return found;
  let ring = [first];
  for (let far = -1; far * grid.width <= most; far++) {
    const next: number[] = [];
    for (const cell of ring) {
      const i = level.slotOf(cell), [cx, cy] = grid.center(cell);
      if (i >= 0) for (let k = 0; k < 6; k++) {
        if (!((level.coast[i]! >> k) & 1)) continue;
        const dx = Math.cos((k * Math.PI) / 3), dy = Math.sin((k * Math.PI) / 3);
        for (const t of ALONG) {
          const px = cx + (dx * grid.width) / 2 - dy * t * grid.radius, py = cy + (dy * grid.width) / 2 + dx * t * grid.radius, km = Math.hypot(px - x, py - y);
          if (km <= most) found.push({ x: px, y: py, dx, dy, km });
        }
      }
      for (const other of grid.neighbors(cell)) if (other >= 0 && !seen.has(other)) { seen.add(other); next.push(other); }
    }
    ring = next;
  }
  return found.sort((a, b) => a.km - b.km);
}

/** The first circle round a point that meets something: its radius, and the middle of the widest stretch that it meets. */
function first(x: number, y: number, step: number, most: number, test: (x: number, y: number) => boolean) {
  for (let km = step; km <= most; km += step) {
    const meets = WAYS.map(([dx, dy]) => test(x + dx * km, y + dy * km));
    if (!meets.includes(true)) continue;
    // On a narrow cape there is water on several sides. The middle of all of them could be land.
    const from = Math.max(meets.indexOf(false), 0);
    let best = 0, middle = 0;
    for (let k = 0, run = 0; k < RAYS; k++) {
      run = meets[(from + k) % RAYS] ? run + 1 : 0;
      if (run > best) { best = run; middle = from + k - (run - 1) / 2; }
    }
    const a = (middle * 2 * Math.PI) / RAYS;
    return { dx: Math.cos(a), dy: Math.sin(a), km };
  }
  return null;
}

/** Turn for a model whose water side is its own south, such as a quay or a jetty. */
export const facing = (dx: number, dy: number) => Math.atan2(dx, -dy);
