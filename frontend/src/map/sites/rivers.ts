import { project, projectMain, type XY } from "../engine/geo";
import type { World } from "../engine/world";
import { smooth } from "../terrain/rivers";
import { linesOf, load } from "./files";

/**
 * Rivers and channels near a site. The rivers of the map are coarser than the positions of docks and tank farms: a dock on
 * the Ohio can lie two kilometres beside the water that the reader sees, and a tank farm in it. So docks and river ports
 * move to the bank, and everything else on land keeps off the water.
 */

/** A place on the bank of a river. */
export interface Bank {
  x: number;
  y: number;
  /** Towards the water, one long. */
  dx: number;
  dy: number;
  /** From the site to the middle of the river. */
  km: number;
}

/** The nearest point of a line: its place, and how far it is. */
interface Near { x: number; y: number; km: number; /** The point of the line where this piece ends. */ piece: number }

function nearestOn(line: readonly XY[], x: number, y: number): Near {
  const best: Near = { x: line[0]![0], y: line[0]![1], km: Infinity, piece: 1 };
  for (let i = 1; i < line.length; i++) keepNearer(best, line[i - 1]!, line[i]!, x, y, i);
  return best;
}

/** Puts the nearest point of one piece into `best` if it is nearer than what is there. */
function keepNearer(best: Near, a: XY, b: XY, x: number, y: number, piece: number): boolean {
  const ux = b[0] - a[0], uy = b[1] - a[1], t = Math.min(1, Math.max(0, ((x - a[0]) * ux + (y - a[1]) * uy) / Math.max(ux * ux + uy * uy, 1e-12)));
  const px = a[0] + ux * t, py = a[1] + uy * t, km = Math.hypot(px - x, py - y);
  if (km >= best.km) return false;
  Object.assign(best, { x: px, y: py, km, piece });
  return true;
}

/** Side of a square in km. */
const SIDE = 30;

/** Lines of water, sorted into squares, so that the nearest one is found at once. */
export class Courses {
  /** Line and piece of everything in a square, one after the other. */
  private readonly squares = new Map<string, number[]>();

  constructor(readonly lines: readonly (readonly XY[])[]) {
    lines.forEach((line, n) => {
      for (let i = 1; i < line.length; i++) {
        const a = line[i - 1]!, b = line[i]!, parts = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / (SIDE / 3)), seen = new Set<string>();
        for (let k = 0; k <= parts; k++) {
          const key = `${Math.floor((a[0] + ((b[0] - a[0]) * k) / Math.max(parts, 1)) / SIDE)},${Math.floor((a[1] + ((b[1] - a[1]) * k) / Math.max(parts, 1)) / SIDE)}`;
          if (seen.has(key)) continue;
          seen.add(key);
          const square = this.squares.get(key);
          if (square) square.push(n, i); else this.squares.set(key, [n, i]);
        }
      }
    });
  }

  /** The nearest line within `most` km. */
  nearest(x: number, y: number, most: number): (Near & { line: number }) | null {
    const best = { x, y, km: most, piece: 0, line: -1 };
    for (let c = Math.floor((x - most) / SIDE); c <= Math.floor((x + most) / SIDE); c++) for (let r = Math.floor((y - most) / SIDE); r <= Math.floor((y + most) / SIDE); r++) {
      const square = this.squares.get(`${c},${r}`);
      if (square) for (let k = 0; k < square.length; k += 2) {
        const line = this.lines[square[k]!]!, i = square[k + 1]!;
        if (keepNearer(best, line[i - 1]!, line[i]!, x, y, i)) best.line = square[k]!;
      }
    }
    return best.line < 0 ? null : best;
  }

  /** Direction to the nearest line within `most` km. A point on the line itself looks across it. */
  towards(x: number, y: number, most: number): { dx: number; dy: number } | null {
    const near = this.nearest(x, y, most);
    if (!near) return null;
    if (near.km > 0.15) return { dx: (near.x - x) / near.km, dy: (near.y - y) / near.km };
    const a = this.lines[near.line]![near.piece - 1]!, b = this.lines[near.line]![near.piece]!, long = Math.max(Math.hypot(b[0] - a[0], b[1] - a[1]), 1e-6);
    return { dx: (a[1] - b[1]) / long, dy: (b[0] - a[0]) / long };
  }
}

/** Width in km near the source and at the mouth, by rank. The same figures as in `terrain/rivers.ts`: nothing may stand in water that the reader sees. */
const SPAN: readonly (readonly [number, number])[] = [[0.5, 1.7], [0.42, 1.25], [0.36, 1.05], [0.32, 0.85], [0.28, 0.66], [0.22, 0.5], [0.18, 0.4], [0.15, 0.3], [0.12, 0.22]];
/** From the middle of a river to the outer edge of its dark bank, against its width. */
const BANK = 0.68, WIDEST = BANK * SPAN[0]![1];
/** The terrain rounds the corners of a river. That moves the water by a few kilometres at most, and depends on this many points to each side. */
const ROUNDED = 5, AROUND = 3;

export interface River { name: string; /** 1 is the Mississippi, 9 the smallest. */ rank: number; points: readonly XY[] }

export class Rivers {
  private readonly courses: Courses;
  /** Lowest and highest ground along each river, by its name. */
  private readonly ends = new Map<string, [low: number, high: number]>();

  constructor(private readonly rivers: readonly River[], private readonly heightAt: (x: number, y: number) => number) {
    this.courses = new Courses(rivers.map((r) => r.points));
    for (const { name, points } of rivers) {
      let [low, high] = this.ends.get(name) ?? [Infinity, -Infinity];
      for (const [x, y] of points) { const z = heightAt(x, y); low = Math.min(low, z); high = Math.max(high, z); }
      this.ends.set(name, [low, high]);
    }
  }

  /** From the middle of a river to its bank, in km. A river is widest at its lowest point. */
  private halfAt(line: number, x: number, y: number): number {
    const { name, rank } = this.rivers[line]!, [low, high] = this.ends.get(name)!, [source, mouth] = SPAN[Math.min(Math.max(rank, 1), SPAN.length) - 1]!;
    const down = high - low < 0.4 ? 0.6 : Math.min(1, Math.max(0, (high - this.heightAt(x, y)) / (high - low))) ** 1.6;
    return BANK * (source + (mouth - source) * down);
  }

  /** The nearest point in the middle of the water as it is drawn, and how far the bank is from there. */
  private water(x: number, y: number, most: number): (Near & { half: number }) | null {
    const near = this.courses.nearest(x, y, most + ROUNDED);
    if (!near) return null;
    const at = nearestOn(smooth(this.rivers[near.line]!.points.slice(Math.max(0, near.piece - AROUND), near.piece + AROUND)), x, y);
    return at.km <= most ? { ...at, half: this.halfAt(near.line, at.x, at.y) } : null;
  }

  /** The bank nearest to a place, on the side where the place lies. */
  bank(x: number, y: number, most: number): Bank | null {
    const at = this.water(x, y, most);
    if (!at) return null;
    // In the middle of the water both banks are as good.
    const { km, half } = at, [dx, dy] = km > 0.05 ? [(at.x - x) / km, (at.y - y) / km] : [0, -1];
    return { x: at.x - dx * half, y: at.y - dy * half, dx, dy, km };
  }

  /** True when no water comes closer to a place than `room` km. */
  isClear(x: number, y: number, room: number): boolean {
    const at = this.water(x, y, room + WIDEST);
    return !at || at.km - at.half > room;
  }

  /** Places up and down the same bank within `most` km, `step` km apart, the nearest first. */
  along(x: number, y: number, most: number, step: number): Bank[] {
    const near = this.courses.nearest(x, y, most + ROUNDED);
    if (!near) return [];
    const { points } = this.rivers[near.line]!, isNear = (i: number) => Math.hypot(points[i]![0] - x, points[i]![1] - y) < most + ROUNDED;
    let from = near.piece - 1, to = near.piece;
    while (from > 0 && isNear(from)) from--;
    while (to < points.length - 1 && isNear(to)) to++;
    const line = smooth(points.slice(from, to + 1)), here = nearestOn(line, x, y), a = line[here.piece - 1]!, b = line[here.piece]!;
    const side = (b[0] - a[0]) * (y - here.y) - (b[1] - a[1]) * (x - here.x) < 0 ? -1 : 1, found: Bank[] = [];
    let left = 0;
    for (let i = 1; i < line.length; i++) {
      const p = line[i - 1]!, q = line[i]!, long = Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (long < 1e-9) continue;
      const ux = (q[0] - p[0]) / long, uy = (q[1] - p[1]) / long, dx = side * uy, dy = -side * ux;
      for (; left < long; left += step) {
        const px = p[0] + ux * left, py = p[1] + uy * left, km = Math.hypot(px - x, py - y), half = this.halfAt(near.line, px, py);
        if (km <= most) found.push({ x: px - dx * half, y: py - dy * half, dx, dy, km });
      }
      left -= long;
    }
    return found.sort((m, n) => m.km - n.km);
  }
}

let reading: Promise<Rivers> | null = null;
/** The rivers of the map, read once. Without them the sites still stand, only less well. */
export const loadRivers = (world: World): Promise<Rivers> => (reading ??= load("rivers").then((features) => new Rivers(
  features.flatMap((f, i) => linesOf(f).map((line): River => ({ name: f.properties.name || String(i), rank: f.properties.rank, points: onPlane(line as XY[]) }))),
  (x, y) => world.ground(x, y).z0,
)).catch((error) => {
  console.error(error);
  reading = null;
  return new Rivers([], () => 0);
}));

/** The terrain keeps each river in one projection, so that none tears at the frame of Alaska. */
function onPlane(line: readonly XY[]): XY[] {
  const [lon, lat] = line[Math.floor(line.length / 2)]!, isInset = lat > 50 && lon < -141;
  return line.map(([x, y]) => (isInset ? project(x, y) : projectMain(x, y)));
}
