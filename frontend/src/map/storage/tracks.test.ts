import { describe, expect, it } from "vitest";
import { MapCamera } from "../engine/camera";
import { project, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { readData } from "../sites/disk";
import type { SceneContext } from "../scene";
import type { Frame, Hit } from "../engine/types";
import { Inputs, type StormTrack } from "../inputs";
import { NearbyMarks } from "./nearby";
import { stormCard, StormLayer } from "./storms";
import { categoryOf, daysOf, fallsAt, fixesOf, runsOf, sitesNear, strongest, type StormFacts } from "./tracks";

interface Storms { metadata: { source: string }; features: { properties: StormFacts & { id: string; name: string; year: number; max_wind_kt: number; wind_kt: number[] }; geometry: { coordinates: [number, number][] } }[] }
const file = readData<Storms>("geo/storms.json");
const trackOf = ({ properties: p, geometry }: Storms["features"][number]): StormTrack =>
  ({ id: p.id, name: p.name, active: false, source: file!.metadata.source, points: p.times.map((time, i) => [...geometry.coordinates[i]!, p.wind_kt[i]!, time]) });

/** Straight north along one meridian, with a report every six hours. */
const north: StormTrack = { id: "T", name: "Trial", active: false, source: "test", points: [0, 1, 2, 3, 4].map((i) => [-90, 26 + i, 60 + 20 * i, `2020-08-0${1 + Math.floor(i / 4)}T${String((i % 4) * 6).padStart(2, "0")}:00Z`]) };

describe("storm tracks", () => {
  it("use the limits of the Saffir-Simpson scale", () => {
    expect([33, 34, 63, 64, 82, 83, 95, 96, 112, 113, 136, 137].map(categoryOf)).toEqual([-1, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5]);
  });

  it.runIf(file)("agree with the file about the strongest stage of every storm", () => {
    for (const f of file!.features) {
      const { max_category, max_wind_kt, name, year } = f.properties, fixes = fixesOf(trackOf(f), f.properties);
      expect(strongest(fixes)!.wind, `${name} ${year}`).toBe(max_wind_kt);
      expect(Math.max(...fixes.map((x) => x.category), 0), `${name} ${year}`).toBe(max_category ?? 0);
    }
  });

  it("are split where the category changes, and join up again", () => {
    const fixes = fixesOf(north), runs = runsOf(fixes);
    expect(fixes.map((f) => f.category)).toEqual([0, 1, 3, 4, 5]);
    expect(runs.map((r) => r.category)).toEqual([0, 1, 3, 4]); // The last report has no way ahead of it.
    runs.slice(1).forEach(({ points }, i) => expect(points[0]).toBe(runs[i]!.points.at(-1)));
    expect([runs[0]!.points[0], runs.at(-1)!.points.at(-1)]).toEqual([fixes[0]!.at, fixes.at(-1)!.at]);
    expect(daysOf(fixes).map((f) => f.time)).toEqual(["2020-08-01T00:00Z", "2020-08-02T00:00Z"]);
  });

  it("break where the map jumps to the frame of Hawaii", () => {
    const far: StormTrack = { ...north, points: [[-150, 15, 70, "a"], [-152, 17, 70, "b"], [-156, 20, 70, "c"], [-158, 21, 70, "d"]] };
    const runs = runsOf(fixesOf(far)), longest = (points: XY[]) => Math.max(...points.slice(1).map((p, i) => Math.hypot(p[0] - points[i]![0], p[1] - points[i]![1])));
    expect(runs).toHaveLength(2);
    for (const { points } of runs) expect(longest(points)).toBeLessThan(400);
  });

  it("leave their names a free side, however the map is turned", () => {
    const camera = new MapCamera(), fixes = fixesOf({ points: [[-88, 24, 80, "a"], [-90, 26, 80, "b"], [-92.5, 27.5, 80, "c"]] }), middle = fixes[1]!;
    camera.resize(1600, 900);
    for (const bearing of [0, 25, 70, 110, 160, 215, -60]) {
      camera.jump({ x: middle.at[0], y: middle.at[1], scale: 1, bearing, pitch: 40 });
      const a = camera.screenOf(...fixes[0]!.at, 0), b = camera.screenOf(...fixes[2]!.at, 0);
      expect(fallsAt(fixes, middle, bearing), `turned by ${bearing}`).toBe((b.x - a.x) * (b.y - a.y) >= 0);
    }
  });

  it("find the sites within 100 km, nearest first", () => {
    // One degree of longitude is 111.32 km times the cosine of the latitude.
    const east = (km: number, lat: number) => ({ id: `${km} km`, lon: -90 + km / (111.32 * Math.cos((lat * Math.PI) / 180)), lat });
    const found = sitesNear(north, [east(101, 28.5), east(99, 27.5), east(-20, 29), east(0, 32)]);
    expect(found.map(({ site, km, time }) => [site.id, Math.round(km), time])).toEqual([["-20 km", 20, "2020-08-01T18:00Z"], ["99 km", 99, expect.any(String)]]);
    expect(sitesNear({ points: [[-90, 28, 80, "now"]] }, [east(50, 28)])).toHaveLength(1);
  });

  it("claim nothing about the sites on the card", () => {
    const card = stormCard(north, fixesOf(north), undefined, [{ capacity_bcd: 250_000 }, { capacity_bcd: 100_000 }]);
    expect(card.rows.find((r) => r.name.startsWith("Refineries"))).toMatchObject({ value: "2", detail: "350\u00a0kb/d of reported crude capacity. An open circle marks each." });
    expect(card.note).toMatch(/does not say whether any site was hit/);
    expect(card.evidence).toBe("observed");
  });
});

describe("marks on refineries near a track", () => {
  const plant = (id: string, capacity_bcd: number) => ({ id, capacity_bcd });
  /** Two plants that stand alone, and a centre of three. Each miniature stands 40 km east of its real place. */
  const things = [[plant("a", 9e4)], [plant("b", 0)], [plant("c", 3e5), plant("d", 2e5), plant("e", 1e5)]].map((members, i) => ({ id: i < 2 ? members[0]!.id : "centre:x", members, x: 100 * i, y: 500 }));
  let names = things.map(({ id }) => ({ id, covers: [20, 30, 10] }));
  const layer = {
    stands: { things, at: (i: number) => ({ x: things[i]!.x + 40, y: 500, z0: 1, z1: 1, size: 1 }) }, labels: () => names,
    list: (frame: Frame) => things.map(({ id, x, y }) => ({ hit: { id, x: frame.mix.hex > 0.5 ? x + 40 : x, y } })),
  };
  const camera = new MapCamera(), marks = new NearbyMarks({ get: () => layer } as never, "#ffffff"), frame = { camera, scale: 1, mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0 }, shown: () => 1, animate: false } as unknown as Frame;
  const drawn = () => { marks.update(frame, 1); const { data, count } = marks["marks"] as unknown as { data: Float32Array; count: number }; return Array.from({ length: count }, (_, i) => [data[i * 28], data[i * 28 + 5], data[i * 28 + 17]]); };

  it("stand over the miniature in Hex World and round the circle on the flat maps", () => {
    marks.choose(["a", "b"]);
    expect(drawn()).toEqual([[40, 9, 39], [140, 9, 39]]); // Place, width, height over the ground.
    // Names of plants keep clear of the marks, up to their dark edge.
    expect(marks.rooms.map(({ text, x, covers }) => [text, x, covers])).toEqual([["", 40, [7, 46, 1]], ["", 140, [7, 46, 1]]]);
    Object.assign(frame, { mix: { ...frame.mix, hex: 0, terminal: 1 } });
    names = [...names];
    expect(drawn()).toEqual([[0, 46, 0], [100, 46, 0]]);
    marks.choose([]);
    drawn();
    expect(marks["marks"].object.visible).toBe(false);
    expect(marks.rooms).toEqual([]);
  });

  it("are drawn in the order of their layer", () => {
    // three.js goes by the innermost group. One of their own would come first, and the flat ground would then hide them.
    expect(marks.object).not.toHaveProperty("isGroup");
  });

  it("mark a refining centre only when most of its capacity is near", () => {
    marks.choose(["d", "e"]);
    expect(drawn()).toHaveLength(1);
    marks.choose(["d"]);
    expect(drawn()).toHaveLength(0);
  });
});

describe("the storm layer", () => {
  const active: StormTrack = { id: "A", name: "Now", active: true, source: "test", points: [[-88, 25, 90, "2026-09-07T09:00Z"], [-89, 26, 95, "2026-09-07T15:00Z"]] };
  function stage(storms: StormTrack[]) {
    const inputs = new Inputs(), camera = new MapCamera(), heard: ((hit: Hit | null) => void)[] = [];
    camera.resize(1600, 900);
    camera.jump({ x: 500, y: 700, scale: 0.5, bearing: 0, pitch: 40 });
    inputs.set({ storms });
    const layer = new StormLayer({ engine: { invalidate() {}, get: () => undefined, on: (_: string, run: (hit: Hit | null) => void) => { heard.push(run); return () => {}; } }, inputs, world: { ground: () => ({ z0: 1, z1: 2 }) } } as unknown as SceneContext);
    const frame = { time: 0, dt: 0, view: camera.view, camera, scale: 0.5, bounds: [-9e3, -9e3, 9e3, 9e3], detail: 0, mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0 }, shown: () => 1, quality: "high", animate: false, moving: false } as unknown as Frame;
    layer["isAsked"] = true; // The file is not needed here.
    layer.update(frame);
    return { layer, frame, camera, inputs, hover: (hit: Hit | null) => { heard.forEach((run) => run(hit)); layer.update(frame); } };
  }

  it("names a past storm with its year and strongest stage, and an active one with its last report", () => {
    const { layer, frame } = stage([north, active]), words = layer.labels(frame).map(({ text, detail }) => [text, detail!.replace(/\u00a0/g, " ")]);
    expect(words).toEqual([["Now", "95 kt, 7 Sep, 15:00 UTC"], ["Trial 2020", "category 5, 140 kt"]]);
    // A replay of an earlier year uses the same card, so it gives the year and never says "now".
    expect(layer.card({ id: "A" })).toMatchObject({ subtitle: "Active system", period: "7 Sep 2026, 15:00 UTC", note: expect.stringMatching(/last report, not a forecast/) });
  });

  it("names the great storms before the industry below them, and weaker ones after it", () => {
    const weak: StormTrack = { ...north, id: "W", points: north.points.map(([lon, lat, , time]) => [lon - 5, lat, 50, time]) }, { layer, frame } = stage([north, weak]);
    const rank = (id: string) => layer.labels(frame).find((l) => l.id === id)!.priority;
    expect(rank("T")).toBeGreaterThan(PRIORITY.asset + 99);
    expect(rank("T")).toBeLessThan(PRIORITY.region);
    expect(rank("W")).toBeLessThan(PRIORITY.asset);
  });

  it("writes the name at another report where an active system or a stronger storm has the place", () => {
    // Two tracks along one meridian, the second one weaker, and an active system where the first was strongest.
    const second: StormTrack = { ...north, id: "S", points: north.points.map(([lon, lat, wind, time]) => [lon, lat, wind - 5, time]) }, here: StormTrack = { ...active, points: [[-90, 30, 90, "2026-09-07T15:00Z"]] };
    const places = (...storms: StormTrack[]) => { const { layer, frame } = stage(storms); return Object.fromEntries(layer.labels(frame).map(({ id, y }) => [id, y])); }, latOf = (lat: number) => project(-90, lat)[1];
    expect(places(north)).toEqual({ T: latOf(30) });
    expect(places(north, here)).toEqual({ A: latOf(30), T: latOf(28) });
    expect(places(second, north)).toEqual({ T: latOf(30), S: latOf(28) });
  });

  it("is found on its line and at the eye of an active system", () => {
    const { layer, frame, camera } = stage([north, active]), near = (lon: number, lat: number) => { const p = camera.screenOf(...project(lon, lat), 1); return layer.pick(p.x + 2, p.y, frame)?.id; };
    expect([near(-90, 28.4), near(-89, 26), near(-97, 33)]).toEqual(["T", "A", undefined]);
  });

  it("follows history with one set of dots: a dot for each day, and the chart mark at the last report", () => {
    const start = (n: number): StormTrack => ({ ...north, active: true, points: north.points.slice(0, n) });
    const { layer, frame, inputs } = stage([north]), dots = layer["dots"]!, shapes = () => { const { data, count } = dots as unknown as { data: Float32Array; count: number }; return Array.from({ length: count }, (_, i) => data[i * 28 + 4]); };
    expect(shapes()).toEqual([0, 0]); // Two discs, for two midnights.
    for (const [n, want] of [[1, [8]], [3, [0, 8]], [5, [0, 8]]] as const) {
      inputs.set({ storms: [start(n)] });
      layer.update(frame);
      expect(shapes(), `${n} reports`).toEqual(want);
    }
    // A new set for each report would stop the map for a moment.
    expect(layer["dots"]).toBe(dots);
  });

  it("takes the marks off the refineries when the storm leaves the map", () => {
    const { layer, frame, inputs, hover } = stage([north, active]), near = () => layer["nearby"]["plants"].size;
    inputs.set({ refineries: { refineries: [{ id: "a", lon: -90, lat: 28, capacity_bcd: 1e5 }, { id: "b", lon: -80, lat: 28, capacity_bcd: 1e5 }] } as never });
    hover({ layer: "storms", kind: "storm", id: "T", x: 0, y: 0, distance: 0 });
    expect(near()).toBe(1);
    inputs.set({ storms: [active] });
    layer.update(frame);
    expect(near()).toBe(0);
  });

  it("dates the days of the storm that the reader points at, and of no other", () => {
    const { layer, frame, hover } = stage([north, active]), dates = () => layer.labels(frame).filter((l) => l.kind === "note").map((l) => l.text);
    expect(dates()).toEqual([]);
    hover({ layer: "storms", kind: "storm", id: "T", x: 0, y: 0, distance: 0 });
    expect(dates()).toEqual(["1 Aug"]); // The name stands at the second day, where the storm was strongest.
    hover(null);
    expect(dates()).toEqual([]);
  });
});
