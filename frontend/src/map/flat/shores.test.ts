import { Mesh } from "three";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { MapCamera } from "../engine/camera";
import type { MapEngine } from "../engine/engine";
import { EXTENT, project, type XY } from "../engine/geo";
import type { Frame } from "../engine/types";
import { serveData } from "../sites/disk";
import { fill } from "./fill";
import { Marks } from "./marks";
import { WATERS } from "./names";
import { REGIONS, type FineRegion } from "./regions";
import { ShoreFile, Shores, runs } from "./shores";
import { COLUMNS, FINE, SQUARE, shares } from "./squares";
import { boxOf, holds, triangles, type Ring } from "./shapes";

/** A file with one square: a piece of the Gulf Coast with a pond and a river, and the sea to the south of it. */
function small(): ArrayBuffer {
  const away = (d: number) => (d < 0 ? -2 * d - 1 : 2 * d) << 1;
  const ring = (...points: [x: number, y: number, edge: "" | "coast" | "bank"][]) =>
    [points.length, ...points.flatMap(([x, y, edge], i) => { const [px, py] = i ? points[i - 1]! : [16000, 16000]; return [away(x - px) | Number(edge !== ""), away(y - py) | Number(edge === "bank")]; })];
  const part = [1, 5, 2, ...ring([0, 32000, ""], [0, 16000, ""], [0, 8000, "coast"], [16000, 4000, "coast"], [32000, 8000, ""], [32000, 16000, ""], [32000, 32000, ""], [16000, 32000, ""]), ...ring([9000, 20000, "bank"], [9000, 21000, "bank"], [10000, 20000, "bank"]),
    1, 7, ...ring([16000, 32000, ""], [15000, 20000, ""], [16000, 4000, ""])];
  const head = [0x524f4853, 4, SQUARE, 200, 1, 18, 4, 0, part.length], bytes = new ArrayBuffer(head.length * 4 + part.length * 2);
  new Uint32Array(bytes, 0, head.length).set(head);
  new Uint16Array(bytes, head.length * 4).set(part);
  return bytes;
}

describe("the file with the fine shores", () => {
  const place = 4 * COLUMNS + 18, x0 = EXTENT.x0 + 18 * SQUARE, y0 = EXTENT.y0 + 4 * SQUARE;

  it("gives land with its region, and knows which edges are shores", () => {
    const file = new ShoreFile(small()), { land, shores } = file.read(place);
    expect([file.has(place), file.has(place + 1)]).toEqual([true, false]);
    expect(land).toHaveLength(1);
    expect(land[0]!.tag).toBe(FINE + 5);
    expect(land[0]!.polygons[0]![0]!.at(0)).toEqual([x0, y0 + 160]);
    expect(land[0]!.polygons[0]![0]!.at(-1)).toEqual([x0, y0 + 160]); // Closed again.
    // The coast can light up with its region. The bank of the pond cannot: it is no part of the region's outline.
    expect(shores.map(({ points, sides }) => [points.length, sides])).toEqual([[3, ["P3", null]], [4, undefined]]);
    expect(shores[0]!.points).toEqual([[x0, y0 + 40], [x0 + 80, y0 + 20], [x0 + 160, y0 + 40]]);
  });

  it("gives the rivers that are not cut out of the land", () => {
    expect(new ShoreFile(small()).read(place).rivers).toEqual([{ rank: 7, points: [[x0 + 80, y0 + 160], [x0 + 75, y0 + 100], [x0 + 80, y0 + 20]] }]);
  });

  it("refuses a file of another form", () => {
    const other = small();
    new Uint32Array(other, 0, 2)[1] = 9;
    expect(() => new ShoreFile(other)).toThrow("another form");
  });

  it("does not cut a shore where its ring closes", () => {
    const ring: Ring = [[0, 0], [1, 0], [2, 0], [3, 0], [0, 0]];
    expect(runs(ring, [true, true, false, true])).toEqual([[[3, 0], [0, 0], [1, 0], [2, 0]]]);
    expect(runs(ring, [false, false, false, false])).toEqual([]);
    expect(runs(ring, [true, true, true, true])).toEqual([ring]);
  });
});

describe("fine shores of real harbours", () => {
  let file: ShoreFile;
  beforeAll(async () => {
    serveData();
    file = new ShoreFile(await (await fetch("geo/base/shores.bin")).arrayBuffer());
  });
  const squareOf = ([x, y]: XY) => Math.floor((y - EXTENT.y0) / SQUARE) * COLUMNS + Math.floor((x - EXTENT.x0) / SQUARE);
  const at = (lon: number, lat: number) => {
    const point = project(lon, lat), found = file.read(squareOf(point)).land.find(({ polygons }) => holds({ polygons, box: boxOf(polygons.map((p) => p[0]!)) }, ...point));
    return found ? Object.keys(REGIONS).filter((code) => code !== "P1")[found.tag - FINE - 1] : "water";
  };

  it.each<[string, number, number, FineRegion | "water"]>([
    ["Upper New York Bay", -74.045, 40.665, "water"], ["Newark Bay", -74.135, 40.68, "water"], ["the East River at Astoria", -73.92, 40.785, "water"], ["the Hudson at Yonkers", -73.915, 40.93, "water"],
    ["Bayway refinery", -74.215, 40.64, "P1B"], ["Bayonne", -74.115, 40.67, "P1B"], ["Staten Island", -74.15, 40.58, "P1B"], ["Stamford", -73.54, 41.06, "P1A"],
    ["Galveston Bay", -94.85, 29.5, "water"], ["the Houston Ship Channel at Deer Park", -95.13, 29.734, "water"], ["Deer Park refinery", -95.125, 29.715, "P3"], ["Galveston", -94.8, 29.295, "P3"], ["Texas City", -94.91, 29.38, "P3"], ["the Gulf off Galveston", -94.6, 29.2, "water"],
    ["the Golden Gate", -122.48, 37.82, "water"], ["Richmond, California", -122.36, 37.95, "P5"], ["the Carquinez Strait", -122.179, 38.056, "water"], ["the Mississippi at Norco", -90.42, 29.994, "water"], ["Norco refinery", -90.408, 30.007, "P3"], ["Lake Pontchartrain", -90.1, 30.2, "water"], ["the harbour of Los Angeles", -118.22, 33.735, "water"],
    ["the Delaware at Marcus Hook", -75.4, 39.8, "water"], ["Trainer refinery", -75.405, 39.825, "P1B"], ["Chesapeake Bay", -76.42, 38.6, "water"], ["Honolulu", -157.85, 21.32, "P5"],
  ])("%s", (_, lon, lat, found) => expect(at(lon, lat)).toBe(found));

  /** Kilometres from a place to the nearest line of a river in its square. */
  const toRiver = (lon: number, lat: number) => {
    const [x, y] = project(lon, lat);
    return Math.min(...file.read(squareOf([x, y])).rivers.flatMap(({ points }) => points.slice(1).map(([bx, by], i) => {
      const [ax, ay] = points[i]!, dx = bx - ax, dy = by - ay, t = Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)));
      return Math.hypot(ax + dx * t - x, ay + dy * t - y);
    })));
  };
  it.each([["the Hudson at Albany", -73.75, 42.65], ["the Mississippi at Memphis", -90.08, 35.13], ["the Ohio at Huntington", -82.45, 38.43]])("has %s as water, and no second river beside it", (_, lon, lat) => {
    expect(toRiver(lon, lat)).toBeGreaterThan(10);
  });
  it.each([["the Brazos west of Houston", -95.6, 29.32], ["the Mohawk above Schenectady", -74.35, 42.93]])("has %s as a line, because its banks are not in the file", (_, lon, lat) => {
    expect(toRiver(lon, lat)).toBeLessThan(3);
  });
});

describe("names of waters", () => {
  it("stand on water, also in the fine shapes that close views show", async () => {
    serveData();
    const file = new ShoreFile(await (await fetch("geo/base/shores.bin")).arrayBuffer()), ashore: string[] = [];
    for (const [name, lon, lat, , to] of WATERS) {
      const point = project(lon, lat), place = Math.floor((point[1] - EXTENT.y0) / SQUARE) * COLUMNS + Math.floor((point[0] - EXTENT.x0) / SQUARE);
      if (to > 5 && file.has(place) && file.read(place).land.some(({ polygons }) => holds({ polygons, box: boxOf(polygons.map((p) => p[0]!)) }, ...point))) ashore.push(name);
    }
    expect(ashore).toEqual([]);
  });
});

describe("squares in view", () => {
  it("come one by one, take over from the usual land, and give it back", async () => {
    serveData();
    const shores = new Shores({ invalidate() {} } as unknown as MapEngine), camera = new MapCamera(), marks = new Marks();
    const land = fill(triangles([{ polygons: [[[[0, 0], [1, 0], [1, 1], [0, 0]]]], tag: 1 }]), "void main() {}");
    shores.under(land);
    camera.resize(1440, 900);
    const [x, y] = project(-74.1, 40.6);
    const draw = (scale: number, moving = false) => {
      camera.jump({ x, y, scale, bearing: 0, pitch: 40 });
      const frame = { time: 0, dt: 0.1, view: camera.view, camera, scale, bounds: camera.bounds(80), detail: 0, mode: "terminal", mix: { hex: 0, terminal: 1, fundamentals: 0, flows: 0 }, shown: () => 1, quality: "high", animate: true, moving } as unknown as Frame;
      return shores.update(frame, 1, marks);
    };
    const drawn = () => land.children.filter((mesh) => mesh instanceof Mesh && mesh.visible).length, sum = () => shares.reduce((a, b) => a + b, 0);
    draw(5);
    // Once the file is there, something is still to come. But nothing is prepared while the map moves.
    await vi.waitFor(() => expect(draw(5, true)).toBe(true), 5000);
    expect(land.children).toHaveLength(0);
    const counts = Array.from({ length: 20 }, () => { draw(5); return land.children.length; });
    expect(counts.slice(0, 3)).toEqual([1, 2, 3]);
    expect(draw(5)).toBe(false); // All there: a still map draws nothing more.
    expect(sum()).toBe(255 * land.children.length);
    // At rest a square is there or not, never halfway: the usual land would show through the finer water.
    const rest = (scale: number) => { for (let i = 0; i < 30; i++) draw(scale); return new Set(Array.from(shares).filter((share) => share > 0)); };
    expect([rest(3.4), rest(3.2), rest(3.4), rest(3.7)]).toEqual([new Set([255]), new Set(), new Set(), new Set([255])]);
    // Far away the usual land is enough again.
    for (let i = 0; i < 6; i++) draw(2);
    expect([drawn(), sum(), draw(2)]).toEqual([0, 0, false]);
    shores.dispose();
    expect(land.children).toHaveLength(0);
  });
});
