import { describe, expect, it } from "vitest";
import text from "../../../../data/geo/base/us_states.geojson?raw";
import { insetAt, project } from "../engine/geo";
import { FINEST, REGIONS } from "./regions";
import { cutToBox, holds, seams, stateAt, statesFrom, toEdge, triangles } from "./shapes";

type States = Parameters<typeof statesFrom>[0];
const states = statesFrom((JSON.parse(text) as { features: States }).features);
const regionAt = (lon: number, lat: number) => stateAt(states, ...project(lon, lat))?.region ?? null;

describe("region under a point", () => {
  // Towns within a few kilometres of a border between regions, and one beside each coast.
  it.each([
    ["Texarkana, Texas", -94.07, 33.42, "P3"],
    ["Durant, Oklahoma, north of the Red River", -96.38, 33.99, "P2"],
    ["Denison, Texas, south of the Red River", -96.54, 33.75, "P3"],
    ["Memphis, Tennessee", -90.03, 35.13, "P2"],
    ["Southaven, Mississippi", -90.0, 34.97, "P3"],
    ["Greenwich, Connecticut", -73.63, 41.03, "P1A"],
    ["Port Chester, New York", -73.68, 41.0, "P1B"],
    ["Alexandria, Virginia", -77.07, 38.81, "P1C"],
    ["Washington, D.C.", -77.02, 38.9, "P1B"],
    ["Julesburg, Colorado", -102.27, 40.98, "P4"],
    ["Big Springs, Nebraska", -102.08, 41.06, "P2"],
    ["Raton, New Mexico", -104.44, 36.9, "P3"],
    ["Trinidad, Colorado", -104.5, 37.17, "P4"],
    ["Wendover, Utah", -114.02, 40.735, "P4"],
    ["West Wendover, Nevada", -114.08, 40.74, "P5"],
    ["Anchorage, in its inset", -149.7, 61.15, "P5"],
    ["Honolulu, in its inset", -157.8, 21.35, "P5"],
  ])("%s", (_, lon, lat, region) => expect(regionAt(lon, lat)).toBe(region));

  it.each([["the Gulf", -91, 27.5], ["Ontario", -81, 46.5], ["Coahuila", -101.5, 27.5]])("is nothing in %s", (_, lon, lat) => {
    expect(regionAt(lon, lat)).toBeNull();
  });

  it("gives each region name a place inside its own region", () => {
    for (const code of FINEST) expect(stateAt(states, ...REGIONS[code].at)?.region).toBe(code);
    expect(stateAt(states, ...REGIONS.P1.at)?.region).toMatch(/^P1/);
  });

  it("sets the figures of small regions beside them, over Canada", () => {
    for (const code of ["P1A", "P1B"] as const) expect(stateAt(states, ...REGIONS[code].aside!)).toBeNull();
  });

  it("knows how far the name of a state may move and stay in that state", () => {
    for (const state of states) {
      const [x, y] = state.label, far = toEdge(state, x, y);
      const around = (r: number) => Array.from({ length: 720 }, (_, i) => holds(state, x + r * Math.cos((i * Math.PI) / 360), y + r * Math.sin((i * Math.PI) / 360)));
      expect(around(far * 0.999), state.code).not.toContain(false);
      expect(around(far * 1.05), state.code).toContain(false);
    }
  });

  it("covers every state once", () => {
    expect(states).toHaveLength(51);
    for (const { region } of states) expect(FINEST).toContain(region);
  });
});

describe("shapes", () => {
  it("fills a state with triangles of the same area as its outline", () => {
    const area = (ring: readonly (readonly [number, number])[]) => ring.reduce((sum, [x, y], i) => sum + (i ? ring[i - 1]![0] * y - x * ring[i - 1]![1] : 0), 0) / 2;
    for (const code of ["TX", "LA", "MI", "AK"]) {
      const state = states.find((s) => s.code === code)!, { points, index } = triangles([{ polygons: state.polygons, tag: 0 }]);
      let sum = 0;
      for (let i = 0; i < index.length; i += 3) {
        const [a, b, c] = [index[i]! * 2, index[i + 1]! * 2, index[i + 2]! * 2] as const;
        sum += Math.abs((points[b]! - points[a]!) * (points[c + 1]! - points[a + 1]!) - (points[c]! - points[a]!) * (points[b + 1]! - points[a + 1]!)) / 2;
      }
      const outline = state.polygons.reduce((total, [outer, ...holes]) => total + Math.abs(area(outer!)) - holes.reduce((h, r) => h + Math.abs(area(r)), 0), 0);
      expect(sum / outline).toBeCloseTo(1, 3);
    }
  });

  it("finds each border once and leaves out the coast", () => {
    const lines = seams(states, (a, b) => (b === null ? null : [states[a]!.code, states[b]!.code].sort().join("-")));
    expect(lines.has("LA-TX")).toBe(true);
    expect(lines.has("CA-TX")).toBe(false);
    // The Red River and the panhandle: about 1,100 km as the file draws it.
    const length = lines.get("OK-TX")!.reduce((sum, line) => sum + line.reduce((s, p, i) => s + (i ? Math.hypot(p[0] - line[i - 1]![0], p[1] - line[i - 1]![1]) : 0), 0), 0);
    expect(length).toBeGreaterThan(900);
    expect(length).toBeLessThan(1500);
  });

  it("cuts a shape to a box", () => {
    const cut = cutToBox([[-5, -5], [5, -5], [5, 5], [-5, 5], [-5, -5]], [0, 0, 10, 10]);
    expect(cut.every(([x, y]) => x >= 0 && y >= 0 && x <= 5 && y <= 5)).toBe(true);
    expect(cutToBox([[-5, -5], [-1, -5], [-1, -1], [-5, -5]], [0, 0, 10, 10])).toEqual([]);
  });

  it("keeps Alaska and Hawaii inside their frames", () => {
    for (const code of ["AK", "HI"]) for (const [outer] of states.find((s) => s.code === code)!.polygons)
      for (const [x, y] of outer!) expect(insetAt(x, y)?.id).toBe(code);
  });

  it("does not take a lake for land", () => {
    expect(holds({ box: [0, 0, 9, 9], polygons: [[[[0, 0], [9, 0], [9, 9], [0, 9], [0, 0]], [[3, 3], [6, 3], [6, 6], [3, 6], [3, 3]]]] }, 4, 4)).toBe(false);
  });
});
