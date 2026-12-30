import { describe, expect, it } from "vitest";
import { LARGE } from "../engine/geo";
import { COVER, type Level } from "../engine/world";
import { links, plateEdges } from "./plates";

const CODES = ["", "P1A", "P2", "P3"];

/** A small patch of hexagons. `region` gives the number of the region, 0 for the sea and -1 for a lake inside P2. */
function patch(region: (col: number, row: number) => number): Level {
  const cells: number[] = [];
  for (let row = 10; row < 20; row++) for (let col = 10; col < 20; col++) cells.push(row * LARGE.cols + col);
  const kinds = cells.map((c) => region(c % LARGE.cols - 10, Math.floor(c / LARGE.cols) - 10));
  const slots = new Map(cells.map((c, i) => [c, i]));
  return {
    grid: LARGE, count: cells.length, cell: Uint32Array.from(cells), region: Uint8Array.from(kinds, (k) => (k < 0 ? 2 : k)),
    cover: Uint8Array.from(kinds, (k) => (k < 0 ? COVER.lake : k ? COVER.grass : COVER.ocean)),
    slotOf: (c: number) => slots.get(c) ?? -1, isWater: (i: number) => kinds[i]! <= 0,
  } as unknown as Level;
}
const steps = (line: readonly (readonly [number, number])[]) => line.slice(1).map((p, i) => Math.hypot(p[0] - line[i]![0], p[1] - line[i]![1]));

describe("plateEdges", () => {
  it("draws the border between two regions once, along the sides of the hexagons", () => {
    const { region: between } = plateEdges(patch((col) => (col < 5 ? 2 : 3)), CODES);
    expect(between).toHaveLength(1);
    // Ten rows of hexagons: a zigzag with one side for each row and one for each step between rows.
    expect(between[0]!.sides).toEqual(["P3", "P2"]);
    expect(steps(between[0]!.points)).toHaveLength(19);
    for (const step of steps(between[0]!.points)) expect(step).toBeCloseTo(LARGE.radius, 6);
  });

  it("closes the outline of an island", () => {
    const { sea: [ring, ...more], region, abroad } = plateEdges(patch((col, row) => (col === 4 && row === 4 ? 1 : 0)), CODES);
    expect([more, region, abroad]).toEqual([[], [], []]);
    expect(ring!.sides).toEqual(["P1A", null]);
    expect(ring!.points).toHaveLength(7);
    expect(ring!.points[0]).toEqual(ring!.points[6]);
  });

  it("gives a lake inside a region no outline", () => {
    const { sea: whole } = plateEdges(patch(() => 2), CODES), { sea: withLake } = plateEdges(patch((col, row) => (col === 5 && row === 5 ? -1 : 2)), CODES);
    expect(withLake.flatMap(({ points }) => steps(points)).length).toBe(whole.flatMap(({ points }) => steps(points)).length);
  });
});

describe("links", () => {
  const border = { points: [[0, 0], [0, 90]], sides: ["P2", "P3"] } as const, other = { points: [[0, 0], [-80, 0]], sides: ["P2", "P4"] } as const;
  const coast = [{ points: [[-70, 110], [10, 104]], sides: ["P2", null] }, { points: [[10, 104], [90, 110]], sides: ["P3", null] }, { points: [[1, 95], [3, 97]], sides: ["P1C", null] }] as const;
  const lines = <T>(list: readonly T[]) => list as unknown as Parameters<typeof links>[0];

  it("joins an open border to the corner where its two regions meet the sea", () => {
    expect(links(lines([border, other]), lines(coast), 40)).toEqual([{ points: [[0, 90], [10, 104]], sides: ["P2", "P3"] }]);
  });
  it("leaves a border open when no such corner is near", () => {
    expect(links(lines([border, other]), lines(coast), 10)).toEqual([]);
  });
});
