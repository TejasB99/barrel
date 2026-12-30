import { describe, expect, it } from "vitest";
import type { XY } from "../engine/geo";
import { Courses, Rivers } from "./rivers";

/** A river that runs due east at y = 0, from the hills in the west to the sea. */
const STRAIGHT: XY[] = Array.from({ length: 21 }, (_, i) => [i * 10, 0]);
const rivers = (points: XY[] = STRAIGHT, rank = 1) => new Rivers([{ name: "Trial", rank, points }], (x) => (200 - x) / 100);

describe("the bank of a river", () => {
  it("lies between the place and the water, on the side of the place", () => {
    const north = rivers().bank(100, 5, 10)!, south = rivers().bank(100, -5, 10)!;
    expect([north.x, north.dx, north.dy]).toEqual([100, 0, -1]);
    expect(north.y).toBeGreaterThan(0);
    expect(north.y).toBeLessThan(1);
    expect(south.y).toBeCloseTo(-north.y, 9);
    expect(south.dy).toBe(1);
    expect(north.km).toBe(5);
  });

  it("is farther from the middle where the river is wide", () => {
    expect(rivers().bank(190, 5, 10)!.y).toBeGreaterThan(rivers().bank(10, 5, 10)!.y * 2);
    expect(rivers(STRAIGHT, 9).bank(190, 5, 10)!.y).toBeLessThan(rivers().bank(190, 5, 10)!.y / 3);
  });

  it("is found only within reach", () => {
    expect(rivers().bank(100, 12, 10)).toBeNull();
    expect(rivers().bank(100, 12, 13)).not.toBeNull();
  });

  it("follows the rounded bend that the reader sees, not the sharp corner of the file", () => {
    const bend = rivers([[0, 0], [20, 0], [40, 0], [40, 20], [40, 40]]), [x, y] = [41, -1];
    // The corner itself is 1.4 km away. The water has been rounded off and lies farther inside.
    expect(bend.bank(x, y, 20)!.km).toBeGreaterThan(3);
  });

  it("goes on up and down the river, nearest first, always on the same side", () => {
    const places = rivers().along(100, 5, 30, 4);
    expect(places.length).toBeGreaterThan(10);
    expect(places.every(({ x, y, dx, dy }) => y > 0 && Math.abs(dx) < 1e-9 && dy === -1 && Math.hypot(x - 100, 5) <= 30.0001)).toBe(true);
    expect(places.map((p) => p.km)).toEqual(places.map((p) => p.km).sort((a, b) => a - b));
    expect(places.some((p) => p.x < 90) && places.some((p) => p.x > 110)).toBe(true);
  });
});

describe("a place beside a river", () => {
  it("is clear when the water and its bank end before it", () => {
    const at = (y: number, room: number) => rivers().isClear(190, y, room);
    expect([at(0, 0), at(0.5, 0), at(2, 0), at(2, 3), at(40, 3)]).toEqual([false, false, true, false, true]);
  });
});

describe("channels", () => {
  it("show the way to the water, and across it for a place on the line itself", () => {
    const channels = new Courses([STRAIGHT]);
    expect(channels.towards(50, 3, 8)).toEqual({ dx: 0, dy: -1 });
    const across = channels.towards(50, 0.05, 8)!;
    expect([Math.abs(across.dx), Math.abs(across.dy)]).toEqual([0, 1]);
    expect(channels.towards(50, 9, 8)).toBeNull();
  });

  it("are found across the squares that hold them", () => {
    const channels = new Courses([[[-400, -400], [400, 400]], [[0, 100], [5, 100]]]);
    expect(channels.nearest(200, 210, 20)).toMatchObject({ line: 0 });
    expect(channels.nearest(200, 210, 20)!.km).toBeCloseTo(10 / Math.SQRT2, 9);
    expect(channels.nearest(2, 97, 20)).toMatchObject({ line: 1, km: 3 });
  });
});
