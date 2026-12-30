import { describe, expect, it } from "vitest";
import type { XY } from "../engine/geo";
import { countyFrom, outlineOf, roomiest, type County } from "./shapes";

/** A square county with its corner at x and y. */
const square = (fips: string, x: number, y: number, size = 10): County => {
  const ring: XY[] = [[x, y], [x + size, y], [x + size, y + size], [x, y + size], [x, y]];
  return { fips, state: "XX", polygons: [[ring]], box: [x, y, x + size, y + size] };
};
const length = (rings: readonly (readonly XY[])[]) => rings.reduce((sum, r) => sum + r.slice(1).reduce((n, p, i) => n + Math.hypot(p[0] - r[i]![0], p[1] - r[i]![1]), 0), 0);

describe("the outline of an area", () => {
  it("runs around counties that touch, and not between them", () => {
    expect(length(outlineOf([square("1", 0, 0), square("2", 10, 0)]))).toBeCloseTo(60);
    expect(length(outlineOf([square("1", 0, 0), square("2", 10, 0), square("3", 0, 10), square("4", 10, 10)]))).toBeCloseTo(80);
  });

  it("goes around each part of an area that lies in two places", () => {
    expect(length(outlineOf([square("1", 0, 0), square("2", 50, 50)]))).toBeCloseTo(80);
  });
});

describe("the place for the figure of an area", () => {
  it("lies inside the area, also where its middle does not", () => {
    // A ring of eight counties around another area.
    const ring = [[0, 0], [10, 0], [20, 0], [0, 10], [20, 10], [0, 20], [10, 20], [20, 20]].map(([x, y], i) => square(String(i), x!, y!)), { at: [x, y], reach } = roomiest(ring, outlineOf(ring));
    expect(x > 10 && x < 20 && y > 10 && y < 20).toBe(false);
    expect(x > 0 && x < 30 && y > 0 && y < 30).toBe(true);
    expect(reach).toBeCloseTo(5);
  });

  it("is the middle where the middle is part of the area", () => {
    const block = [square("1", 0, 0), square("2", 10, 0), square("3", 20, 0)], { at } = roomiest(block, outlineOf(block));
    expect(at).toEqual([15, 5]);
  });
});

it("reads a county of one piece and one of several", () => {
  const ring: XY[] = [[-90, 40], [-89, 40], [-89, 41], [-90, 41], [-90, 40]], isle: XY[] = [[-88, 40], [-87.9, 40], [-87.9, 40.1], [-88, 40]];
  const one = countyFrom({ properties: { fips: "17031", state: "IL" }, geometry: { type: "Polygon", coordinates: [ring] } } as never), two = countyFrom({ properties: { fips: "17031", state: "IL" }, geometry: { type: "MultiPolygon", coordinates: [[ring], [isle]] } } as never);
  expect([one.polygons.length, two.polygons.length]).toEqual([1, 2]);
  expect(two.box[2]).toBeGreaterThan(one.box[2]);
});
