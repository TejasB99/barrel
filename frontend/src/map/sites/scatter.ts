import type { XY } from "../engine/geo";
import { dice } from "./points";

/** Evenly spread places inside real outlines, the same ones every time. */

/** One ring for the edge, more for holes. */
export type Outline = readonly (readonly XY[])[];

/** Inside the edge and outside every hole: count how often a line to the east crosses the rings. */
export function holds(outline: Outline, x: number, y: number): boolean {
  let inside = false;
  for (const ring of outline) for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const a = ring[i]!, b = ring[j]!;
    if (a[1] > y !== b[1] > y && x < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0]) inside = !inside;
  }
  return inside;
}

/** Side of a square in km. The edge of several outlines is worked out on a grid of them. */
const CELL = 4;
/** The edge lies this far outside the outlines, in km. So slits close between plays that nearly share a border. */
const OUT = 1.2;
/** Shorter rings, in km, are splinters of the drawing and not fields. */
const SHORTEST = 45;
/** Nodes of the grid from one end of the map to the other, and more. */
const ACROSS = 4096;
/** Only nodes this close to an outline count, in km: that is every corner of a square through which an edge can run. */
const NEAR = 2 * CELL;

const numberOf = (i: number, j: number) => (i + ACROSS / 2) * ACROSS + j + ACROSS / 2;
const nodeOf = (number: number) => [Math.floor(number / ACROSS) - ACROSS / 2, (number % ACROSS) - ACROSS / 2] as const;

/** Distance in km from an outline to every node near it. */
function around(outline: Outline): Map<number, number> {
  const found = new Map<number, number>();
  for (const ring of outline) for (let k = 1; k < ring.length; k++) {
    const [ax, ay] = ring[k - 1]!, dx = ring[k]![0] - ax, dy = ring[k]![1] - ay, square = Math.max(dx * dx + dy * dy, 1e-12), pieces = Math.ceil(Math.sqrt(square) / NEAR);
    // A long side goes in pieces, so that few nodes far from it are looked at.
    for (let n = 0; n < pieces; n++) {
      const [x, y, u, v] = [ax + (dx * n) / pieces, ay + (dy * n) / pieces, ax + (dx * (n + 1)) / pieces, ay + (dy * (n + 1)) / pieces];
      for (let i = Math.ceil((Math.min(x, u) - NEAR) / CELL); i * CELL <= Math.max(x, u) + NEAR; i++) for (let j = Math.ceil((Math.min(y, v) - NEAR) / CELL); j * CELL <= Math.max(y, v) + NEAR; j++) {
        const px = i * CELL - ax, py = j * CELL - ay, t = Math.min(1, Math.max(0, (px * dx + py * dy) / square)), far = Math.hypot(px - dx * t, py - dy * t), number = numberOf(i, j);
        if (far < (found.get(number) ?? NEAR)) found.set(number, far);
      }
    }
  }
  return found;
}

/**
 * The edge of several outlines together: closed rings with the field on their left. Plays of one basin lie on top of each
 * other, and the borders of all of them would be a tangle. Each node of a grid knows how deep it lies inside the outlines,
 * and the edge runs where the depth passes zero.
 */
export function edgeOf(outlines: readonly Outline[]): XY[][] {
  const depths = new Map<number, number>(), depth = (i: number, j: number) => depths.get(numberOf(i, j)), boxes = outlines.map(boxOf), distances = outlines.map(around);
  for (const near of distances) for (const number of near.keys()) if (!depths.has(number)) {
    const [i, j] = nodeOf(number), x = i * CELL, y = j * CELL;
    let deepest = -NEAR;
    for (let k = 0; k < outlines.length && deepest < NEAR; k++) {
      const [x0, y0, x1, y1] = boxes[k]!, far = distances[k]!.get(number) ?? NEAR, isIn = x >= x0 && x <= x1 && y >= y0 && y <= y1 && holds(outlines[k]!, x, y);
      deepest = Math.max(deepest, isIn ? far : -far);
    }
    depths.set(number, deepest + OUT);
  }
  const points = new Map<number, XY>(), next = new Map<number, number>();
  /** The point where the edge crosses the side of a square that starts at a node and runs east (0) or north (1). */
  const cross = (i: number, j: number, north: number) => {
    const id = numberOf(i, j) * 2 + north, here = depth(i, j)!, t = here / (here - depth(i + 1 - north, j + north)!);
    points.set(id, [(i + t * (1 - north)) * CELL, (j + t * north) * CELL]);
    return id;
  };
  for (const number of depths.keys()) {
    // Round the square: along the sides that lead out of the field the edge comes in, and along those that lead back it goes on.
    const [i, j] = nodeOf(number), corners = [depth(i, j)!, depth(i + 1, j)!, depth(i + 1, j + 1)!, depth(i, j + 1)!];
    if (corners.includes(undefined!)) continue;
    const sides: readonly Parameters<typeof cross>[] = [[i, j, 0], [i + 1, j, 1], [i, j + 1, 0], [i, j, 1]];
    const leading = (out: boolean) => [0, 1, 2, 3].filter((k) => corners[k]! > 0 === out && corners[(k + 1) % 4]! > 0 !== out), out = leading(true), back = leading(false);
    for (const k of out) {
      // Two opposite corners inside belong together if the middle of the square lies inside too.
      const on = back.length < 2 ? back[0]! : (k + (corners.reduce((sum, d) => sum + d, 0) > 0 ? 1 : 3)) % 4;
      next.set(cross(...sides[k]!), cross(...sides[on]!));
    }
  }
  const rings: XY[][] = [];
  while (next.size) {
    const ring: XY[] = [];
    // The walk ends where it began, because by then that step is gone.
    for (let at = next.keys().next().value; at !== undefined;) { ring.push(points.get(at)!); const to = next.get(at); next.delete(at); at = to; }
    if (ring.reduce((sum, p, i) => (i ? sum + Math.hypot(p[0] - ring[i - 1]![0], p[1] - ring[i - 1]![1]) : 0), 0) >= SHORTEST) rings.push(ring);
  }
  return rings;
}

/** The rings of an edge as polygons: each field with the holes in it. */
export function piecesOf(edge: readonly XY[][]): XY[][][] {
  const pieces = edge.filter((ring) => turnOf(ring) > 0).map((ring) => [ring]);
  for (const hole of edge) if (turnOf(hole) < 0) pieces.find(([ring]) => holds([ring!], ...hole[0]!))?.push(hole);
  return pieces;
}

const boxOf = ([edge]: Outline) => { const xs = edge!.map((p) => p[0]), ys = edge!.map((p) => p[1]); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)] as const; };
/** Twice the area inside a ring: above zero when it runs anticlockwise. */
const turnOf = (ring: readonly XY[]) => ring.reduce((sum, [x, y], i) => { const [px, py] = ring[(i || ring.length) - 1]!; return sum + px * y - x * py; }, 0);
const areaOf = ([edge]: Outline) => Math.abs(turnOf(edge!)) / 2;

const CHOICES = 26, TRIES = 4000;

/**
 * Each new place is the one of several random places that lies farthest from those already taken: even like a planted
 * wood, but without rows. A place depends only on the ones before it, so more output adds pumpjacks and moves none.
 *
 * `fits` says where a place may be, from strict (0) to generous (2).
 */
export function scatter(outlines: readonly Outline[], count: number, seed: string, fits: (x: number, y: number, ease: number) => boolean): XY[] {
  const roll = dice(seed), found: XY[] = [], areas = outlines.map(areaOf), all = areas.reduce((sum, a) => sum + a, 0);
  const boxes = outlines.map(boxOf);
  const any = (ease: number): XY | null => {
    for (let t = 0; t < TRIES / CHOICES; t++) {
      let left = roll() * all;
      const k = Math.max(0, areas.findIndex((a) => (left -= a) < 0)), [x0, y0, x1, y1] = boxes[k]!, x = x0 + (x1 - x0) * roll(), y = y0 + (y1 - y0) * roll();
      if (holds(outlines[k]!, x, y) && fits(x, y, ease)) return [x, y];
    }
    return null;
  };
  while (found.length < count) {
    let best: XY | null = null, widest = -1;
    for (let ease = 0; ease <= 2 && !best; ease++) for (let c = 0; c < CHOICES; c++) {
      const at = any(ease);
      if (!at) break;
      const gap = found.reduce((least, p) => Math.min(least, Math.hypot(p[0] - at[0], p[1] - at[1])), Infinity);
      if (gap > widest) { widest = gap; best = at; }
    }
    if (!best) break;
    found.push(best);
  }
  return found;
}
