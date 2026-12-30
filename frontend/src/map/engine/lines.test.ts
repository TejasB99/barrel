import type { InterleavedBufferAttribute, Mesh } from "three";
import { describe, expect, it } from "vitest";
import { LARGE, SMALL, type HexGrid, type XY } from "./geo";
import { LineSet, curve, drape, lengthOf, pointAt, simplify } from "./lines";

/** Made-up ground: each hexagon has its own height, so a piece on the wrong hexagon cannot pass. */
const height = (grid: HexGrid, x: number, y: number) => 1 + (grid.cellAt(x, y) % 101) / 8;
const world = { ground: (x: number, y: number) => ({ z0: height(LARGE, x, y), z1: height(SMALL, x, y) }) };

/** Distance in km from a point to the nearest edge of the hexagon it lies in. */
function toEdge(grid: HexGrid, x: number, y: number) {
  const [cx, cy] = grid.center(grid.cellAt(x, y));
  let inner = Infinity;
  for (let k = 0; k < 6; k++) inner = Math.min(inner, grid.width / 2 - (x - cx) * Math.cos((k * Math.PI) / 3) - (y - cy) * Math.sin((k * Math.PI) / 3));
  return Math.abs(inner);
}

const ROUTES: Record<string, XY[]> = {
  "a short pipe": [[94.7, 741], [131.2, 768.4]],
  "a line with bends": [[-1020, 1788], [-930.5, 1812], [-915, 1704.2], [-640, 1650]],
  "a line due east through hexagon centres": [[...LARGE.center(3000)], [LARGE.center(3000)[0] + 400, LARGE.center(3000)[1]]],
  "a line due north along edges": [[LARGE.center(3000)[0] + LARGE.width / 2, 900], [LARGE.center(3000)[0] + LARGE.width / 2, 1300]],
  "a line across the coast to the edge of the map": [[578, 782], [820, 120], [1480, -300]],
};
const pieces = (line: Float32Array) => Array.from({ length: line.length / 4 - 1 }, (_, i) => [...line.slice(i * 4, i * 4 + 6)] as [number, number, number, number, number, number]);

describe("drape", () => {
  for (const [name, points] of Object.entries(ROUTES)) {
    it(`cuts ${name} only on hexagon edges`, () => {
      const line = drape(points, world);
      let cuts = 0;
      for (let i = 0; i < line.length; i += 4) {
        const x = line[i]!, y = line[i + 1]!;
        if (points.some(([px, py]) => Math.hypot(px - x, py - y) < 1e-3)) continue;
        expect(Math.min(toEdge(LARGE, x, y), toEdge(SMALL, x, y))).toBeLessThan(2e-3);
        cuts++;
      }
      expect(cuts).toBeGreaterThan(2);
    });

    it(`keeps every piece of ${name} on one hexagon, at its height, at both levels`, () => {
      for (const [ax, ay, z0, z1, bx, by] of pieces(drape(points, world))) {
        for (const t of [0.02, 0.5, 0.98]) {
          const x = ax + (bx - ax) * t, y = ay + (by - ay) * t;
          if (Math.min(toEdge(LARGE, x, y), toEdge(SMALL, x, y)) < 2e-3) continue; // Runs along an edge: either side is right.
          expect(z0).toBeCloseTo(height(LARGE, x, y), 5);
          expect(z1).toBeCloseTo(height(SMALL, x, y), 5);
        }
      }
    });
  }

  it("cuts at large hexagons only when asked", () => {
    const line = drape(ROUTES["a line with bends"]!, world, false);
    expect(line.length).toBeLessThan(drape(ROUTES["a line with bends"]!, world).length / 2);
    for (const [ax, ay, z0, , bx, by] of pieces(line)) expect(z0).toBeCloseTo(height(LARGE, (ax + bx) / 2, (ay + by) / 2), 5);
  });

  it("leaves a line alone without ground, and drops repeated points", () => {
    expect([...drape([[0, 0], [0, 0], [30, 0], [30, 40]], null)]).toEqual([0, 0, 0, 0, 30, 0, 0, 0, 30, 40, 0, 0]);
  });

  it("keeps the length", () => {
    expect(lengthOf(drape([[0, 0], [300, 400], [300, 1000]], world))).toBeCloseTo(1100, 2);
  });
});

describe("points along a line", () => {
  const line = drape([[0, 0], [100, 0], [100, 50]], null);
  it("finds a place by distance", () => {
    expect(pointAt(line, 40)).toMatchObject({ x: 40, y: 0, angle: 0 });
    expect(pointAt(line, 120)).toMatchObject({ x: 100, y: 20, angle: Math.PI / 2 });
  });
  it("stops at both ends", () => {
    expect(pointAt(line, -5)).toMatchObject({ x: 0, y: 0 });
    expect(pointAt(line, 900)).toMatchObject({ x: 100, y: 50 });
  });
});

describe("shape of a line", () => {
  const wavy: XY[] = Array.from({ length: 400 }, (_, i) => [i, Math.sin(i / 9) * 6 + (i % 2) * 0.05]);
  it("stays within the tolerance when simplified", () => {
    const short = simplify(wavy, 0.2);
    expect(short.length).toBeLessThan(110);
    for (const [x, y] of wavy) {
      const i = short.findIndex((p) => p[0] >= x), a = short[Math.max(i - 1, 0)]!, b = short[i]!;
      const t = b[0] === a[0] ? 0 : (x - a[0]) / (b[0] - a[0]);
      expect(Math.abs(y - (a[1] + (b[1] - a[1]) * t))).toBeLessThan(0.3);
    }
  });
  it("keeps a ring closed and open inside", () => {
    const ring: XY[] = Array.from({ length: 73 }, (_, i) => [Math.cos((i * Math.PI) / 36) * 50, Math.sin((i * Math.PI) / 36) * 50]);
    const short = simplify(ring, 1);
    expect(short.length).toBeGreaterThan(10);
    expect(short.at(-1)).toEqual(ring.at(-1));
  });
  it("draws a smooth curve through every point", () => {
    const stops: XY[] = [[0, 0], [100, 80], [260, 60], [300, -90]], line = curve(stops, 5);
    for (const [x, y] of stops) expect(line.some((p) => Math.hypot(p[0] - x, p[1] - y) < 1e-6)).toBe(true);
    for (let i = 2; i < line.length; i++) {
      const turn = Math.atan2(line[i]![1] - line[i - 1]![1], line[i]![0] - line[i - 1]![0]) - Math.atan2(line[i - 1]![1] - line[i - 2]![1], line[i - 1]![0] - line[i - 2]![0]);
      expect(Math.abs(Math.atan2(Math.sin(turn), Math.cos(turn)))).toBeLessThan(0.35);
    }
  });
});

describe("LineSet", () => {
  const strip: XY[] = [[0, 0], [200, 0], [200, 3], [0, 3], [0, 0]];
  const island: XY[] = Array.from({ length: 73 }, (_, i) => [Math.cos((i * Math.PI) / 36) * 40, Math.sin((i * Math.PI) / 36) * 40]);
  /** Numbers of the lines that the first range of scales draws, and how many points it holds. */
  const drawn = (coarse: number) => {
    const set = new LineSet([strip, island].map((points, i) => ({ id: String(i), points, color: "#fff", width: 1 })), { coarse });
    set.prepare();
    const { array, stride } = ((set.object.children[0] as Mesh).geometry.getAttribute("q1") as InterleavedBufferAttribute).data;
    return { lines: new Set(Array.from(array).filter((_, i) => i % stride === 5)), points: array.length / stride };
  };

  it("draws every line as it is", () => expect(drawn(1).lines).toEqual(new Set([0, 1])));
  it("leaves the corners that all sets share when one set goes", () => {
    const set = new LineSet([{ id: "a", points: island, color: "#fff", width: 1 }]), lost: string[] = [];
    set.prepare();
    const { geometry } = set.object.children[0] as Mesh;
    // three.js deletes whatever a shape still holds at this moment.
    geometry.addEventListener("dispose", () => lost.push(...Object.keys(geometry.attributes), String(geometry.index)));
    set.dispose();
    expect(lost).toContain("p1");
    expect(lost).not.toContain("corner");
    expect(lost).toContain("null");
  });
  it("makes a coarse outline calmer and drops islands too narrow to see", () => {
    expect(drawn(4).lines).toEqual(new Set([1]));
    expect(drawn(4).points).toBeLessThan(drawn(1).points / 1.5);
  });
});
