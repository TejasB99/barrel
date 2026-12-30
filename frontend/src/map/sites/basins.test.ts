import type { Mesh, ShaderMaterial } from "three";
import { beforeAll, describe, expect, it, onTestFinished } from "vitest";
import { MapCamera, SCALE_RANGE } from "../engine/camera";
import { project, type XY } from "../engine/geo";
import { shared } from "../engine/shading";
import type { Frame } from "../engine/types";
import { COVER, loadWorld, type World } from "../engine/world";
import { toEdge } from "../flat/shapes";
import { Inputs } from "../inputs";
import plants from "../refineries/plants.fixture.json";
import type { SceneContext } from "../scene";
import { ASIDE, BasinLayer, gapNear, isGood, jacksFor, LARGE_BASIN, outlinesOf, type Neighbour } from "./basins";
import { serveData } from "./disk";
import { load, type Feature, type FieldFields } from "./files";
import { Floors } from "./points";
import { edgeOf, holds, piecesOf, scatter, type Outline } from "./scatter";

/** Crude output for November 2026 in thousand b/d, from EIA's Short-Term Energy Outlook of 8 December 2026. */
const OUTPUT: Record<string, number> = { PERMIAN: 6864.9, BAKKEN: 1237.8, EAGLE_FORD: 1112.2, APPALACHIA: 216.4, HAYNESVILLE: 32.6, OTHER_LOWER_48: 2112.7 };
const COUNT: Record<string, number> = { PERMIAN: 68, BAKKEN: 12, EAGLE_FORD: 11, APPALACHIA: 2, HAYNESVILLE: 0, OTHER_LOWER_48: 21 };

let world: World, fields: Feature<FieldFields>[], neighbours: Neighbour[];
const outlines = new Map<string, Outline[]>(), found = new Map<string, XY[]>();
beforeAll(async () => {
  serveData();
  world = await loadWorld();
  fields = await load("fields");
  neighbours = plants.refineries.map(({ lon, lat }) => { const [x, y] = project(lon, lat); return { x, y, km: 20 }; });
  for (const id of Object.keys(OUTPUT)) {
    outlines.set(id, outlinesOf(id, fields));
    found.set(id, scatter(outlines.get(id)!, jacksFor(OUTPUT[id]!), id, (x, y, ease) => isGood(world, neighbours, x, y, ease)));
  }
});
const isDry = (x: number, y: number) => !world.coarse.isWater(world.coarse.at(x, y)) && (world.fine.at(x, y) < 0 || !world.fine.isWater(world.fine.at(x, y)));

describe("pumpjacks", () => {
  it("stand for 100,000 b/d each, rounded down", () => {
    expect([99.9, 100, 299.9, 6864.9].map(jacksFor)).toEqual([0, 1, 2, 68]);
    expect(jacksFor(null)).toBe(0);
    for (const [id, count] of Object.entries(COUNT)) expect(found.get(id), id).toHaveLength(count);
  });

  it("stand inside the outline of their own basin, on dry land and in this country", () => {
    const { coarse, fine } = world, isAbroad = (x: number, y: number) => coarse.cover[coarse.at(x, y)] === COVER.foreign || fine.cover[fine.at(x, y)] === COVER.foreign;
    for (const [id, places] of found) for (const [x, y] of places) {
      expect(outlines.get(id)!.some((outline) => holds(outline, x, y)), `${id} ${x} ${y}`).toBe(true);
      expect(isDry(x, y), `${id} ${x} ${y}`).toBe(true);
      expect(isAbroad(x, y), `${id} ${x} ${y}`).toBe(false);
    }
  });

  it("spread evenly", () => {
    for (const id of ["PERMIAN", "BAKKEN", "EAGLE_FORD"]) {
      const places = found.get(id)!, gaps = places.map((a) => Math.min(...places.filter((b) => b !== a).map((b) => Math.hypot(a[0] - b[0], a[1] - b[1]))));
      expect(Math.min(...gaps), id).toBeGreaterThan(9);
      expect(Math.max(...gaps) / Math.min(...gaps), id).toBeLessThan(4);
    }
  });

  it("stay where they are when output grows", () => {
    const fits = (x: number, y: number, ease: number) => isGood(world, neighbours, x, y, ease), more = scatter(outlines.get("BAKKEN")!, 15, "BAKKEN", fits);
    expect(more.slice(0, 12)).toEqual(found.get("BAKKEN"));
  });

  it("have their group inside the outline too, where it does not stand in the middle", () => {
    for (const [id, at] of Object.entries(ASIDE)) {
      const [x, y] = project(...at);
      expect(outlines.get(id)!.some((outline) => holds(outline, x, y)), id).toBe(true);
      expect(isDry(x, y), id).toBe(true);
    }
  });
});

describe("the layer", () => {
  const ALL = { ...OUTPUT, GULF: 2042, ALASKA: 493 }, frameAt = (scale: number, isFlat = false, at = { x: 0, y: 1500 }) => {
    const camera = new MapCamera();
    camera.resize(1600, 900);
    camera.jump({ ...at, scale });
    return { view: camera.view, camera, scale, bounds: camera.bounds(20), detail: 0, mix: { hex: isFlat ? 0 : 1, terminal: isFlat ? 1 : 0, fundamentals: 0, flows: 0 }, shown: () => 1, quality: "high", animate: true, moving: false } as unknown as Frame;
  };
  async function stage(outputs: Record<string, number | null> = ALL) {
    const inputs = new Inputs(), engine = { on: () => () => {}, get: () => undefined, invalidate() {}, stats: { frames: 0 } }, context = { engine, inputs, world } as unknown as SceneContext;
    const layer = new BasinLayer(context, new Floors(context.engine, SCALE_RANGE[1], () => {}));
    const basins = Object.entries(outputs).map(([id, output]) => ({ id, name: id, output, series: `STEO.${id}.M` }));
    inputs.set({ basins: { basins, month: "2026-11-30", released: "2026-12-08", source: "EIA, Short-Term Energy Outlook", data_class: "REPORTED", note: null } as never });
    layer.update(frameAt(1));
    await load("fields");
    await new Promise((done) => setTimeout(done, 0));
    return Object.assign(layer, { inputs });
  }

  it("names each large basin exactly once at every scale up to a few counties", async () => {
    const layer = await stage();
    for (const scale of [0.2, 0.3, 0.48, 0.5, 0.53, 0.55, 0.56, 0.6, 0.8, 1.5, 4]) {
      const names = layer.labels({ scale }).filter(({ from = 0, to = Infinity }) => scale >= from && scale <= to).map((l) => l.id.replace(/ group$/, ""));
      expect(names.length, String(scale)).toBe(new Set(names).size);
      for (const [id, output] of Object.entries(ALL)) if (output >= LARGE_BASIN && id !== "OTHER_LOWER_48") expect(names, `${id} at ${scale}`).toContain(id);
    }
  });

  it("tells output, month and source, and that the places are illustrative", async () => {
    const card = (await stage()).card({ id: "PERMIAN" })!;
    expect(card).toMatchObject({ evidence: "observed", period: "In November 2026", ref: "STEO.PERMIAN.M", note: "One pumpjack stands for 100,000 b/d. Positions are illustrative." });
    expect(card.rows.slice(0, 2)).toMatchObject([{ name: "Output", value: "6,865 kb/d" }, { name: "Pumpjacks", value: "68" }]);
    expect(card.source).toMatch(/released December 8, 2026$/);
  });

  it("shows outlines, names and output on the flat map, and no word about pumpjacks", async () => {
    const layer = await stage(), [x, y] = project(-102.6, 31.8), frame = frameAt(1.6, true, { x, y });
    shared.uRelief.value = 0;
    onTestFinished(() => { shared.uRelief.value = 1; });
    let pictures = 0;
    while (layer.update(frame)) pictures++;
    expect(pictures, "one for each basin, and then the map stands still").toBe(Object.keys(OUTPUT).length);
    const names = layer.labels(frame).filter(({ from = 0, to = Infinity }) => 1.6 >= from && 1.6 <= to);
    expect(names.map((l) => l.id).sort()).toEqual(["ALASKA", "APPALACHIA", "BAKKEN", "EAGLE_FORD", "GULF", "HAYNESVILLE", "PERMIAN"]);
    expect(names.find((l) => l.id === "PERMIAN")).toMatchObject({ text: "PERMIAN", detail: "6,865 kb/d crude" });
    const card = layer.card({ id: "PERMIAN" })!;
    expect(card.rows.map((r) => r.name)).toEqual(["Output", "Area"]);
    expect(card.note).toBeUndefined();
    // The field answers at its edge and at its name, and leaves the rest to the region below.
    const at = ([east, north]: XY) => { const p = frame.camera.screenOf(east, north, 0); return layer.pick(p.x, p.y, frame)?.id; }, inView = ([east, north]: XY) => { const p = frame.camera.screenOf(east, north, 0); return p.x > 20 && p.x < 1580 && p.y > 20 && p.y < 880; };
    const edge = edgeOf(outlines.get("PERMIAN")!).flat().filter(inView), name = names.find((l) => l.id === "PERMIAN")!;
    expect(edge.length).toBeGreaterThan(100);
    expect(edge.filter((_, i) => i % 40 === 0).map(at).filter((id) => id !== "PERMIAN")).toEqual([]);
    expect(at([name.x, name.y])).toBe("PERMIAN");
    expect(found.get("PERMIAN")!.filter(inView).filter((p) => at(p)).length).toBeLessThan(found.get("PERMIAN")!.length / 4);
  });

  it("names every field on the flat map once at each scale, and steps back where the regions have colours", async () => {
    const layer = await stage(), named = Object.keys(ALL).filter((id) => id !== "OTHER_LOWER_48").sort();
    for (const scale of [0.2, 0.36, 0.5, 0.57, 0.7, 1.5, 4]) {
      while (layer.update(frameAt(scale, true)));
      expect(layer.labels({ scale }).filter(({ from = 0, to = Infinity }) => scale >= from && scale <= to).map((l) => l.id.replace(/ group$/, "")).sort(), String(scale)).toEqual(named);
    }
    const strength = () => { layer.update(frameAt(1, true)); return Math.max(...layer.object.children.map((o) => ((o as Mesh).material as ShaderMaterial | undefined)?.uniforms?.uSand ? ((o as Mesh).material as ShaderMaterial).uniforms.uShown!.value as number : 0)); }, before = strength();
    layer.inputs.set({ measure: {} as never });
    expect(strength()).toBeLessThan(before / 2);
    expect(strength()).toBeGreaterThan(0);
  });

  it("says no data for a basin without a figure, and draws nothing for it", async () => {
    const layer = await stage({ PERMIAN: null, BAKKEN: 1237.8 });
    expect(layer.card({ id: "PERMIAN" })!.rows[0]).toMatchObject({ value: "no data" });
    expect(layer.labels({ scale: 1 }).map((l) => l.id)).toEqual(["BAKKEN"]);
    expect(layer.clears(1)).toHaveLength(12);
  });
});

describe("the name across a field", () => {
  it("stands in a gap between pumpjacks, not far from the middle", () => {
    for (const id of ["PERMIAN", "BAKKEN", "EAGLE_FORD"]) {
      const places = found.get(id)!, middle: XY = [places.reduce((sum, p) => sum + p[0], 0) / places.length, places.reduce((sum, p) => sum + p[1], 0) / places.length], at = gapNear(places, middle);
      expect(Math.min(...places.map((p) => Math.max(Math.abs(p[0] - at[0]) / 2.5, Math.abs(p[1] - at[1])))), id).toBeGreaterThan(8);
      expect(Math.hypot(at[0] - middle[0], at[1] - middle[1]), id).toBeLessThan(95);
    }
  });
});

describe("outlines", () => {
  it("cover every basin that EIA reports, except Alaska", () => {
    for (const id of Object.keys(OUTPUT)) expect(outlines.get(id)!.length, id).toBeGreaterThan(0);
    expect(outlinesOf("ALASKA", fields)).toEqual([]);
  });

  const square = (x: number, r: number): Outline => [[[x - r, -r], [x + r, -r], [x + r, r], [x - r, r], [x - r, -r]]];

  it("have one edge together, without the borders inside", () => {
    const edge = edgeOf([square(0, 20), square(24, 20), square(6, 4)]), xs = edge[0]!.map((p) => p[0]), ys = edge[0]!.map((p) => p[1]);
    // Two squares that overlap make one box. The small one inside has no edge of its own.
    expect(edge).toHaveLength(1);
    expect(edge[0]![0]).toEqual(edge[0]!.at(-1));
    for (const [value, right] of [[Math.min(...xs), -20], [Math.max(...xs), 44], [Math.min(...ys), -20], [Math.max(...ys), 20]] as const) expect(Math.abs(value - right)).toBeLessThan(1.5);
  });

  it("have no slits where two plays nearly share a border, and keep real holes", () => {
    expect(edgeOf([square(0, 20), square(41, 20)])).toHaveLength(1);
    expect(edgeOf([square(0, 20), square(50, 20)])).toHaveLength(2);
    const frame: Outline = [square(0, 60)[0]!, [...square(0, 30)[0]!].reverse()], pieces = piecesOf(edgeOf([frame]));
    expect(pieces.map((piece) => piece.length)).toEqual([2]);
  });

  it("lie close to the outlines of the source, never inside them", () => {
    for (const id of Object.keys(OUTPUT)) {
      const own = outlines.get(id)!, edge = edgeOf(own), far = (at: XY) => Math.min(...own.map((o) => toEdge({ polygons: [o as XY[][]] }, ...at)));
      expect(edge.length, id).toBeGreaterThan(0);
      expect(edge.every((ring) => ring[0] === ring.at(-1)), id).toBe(true);
      const points = edge.flat().filter((_, i) => i % 7 === 0);
      expect(points.filter(([x, y]) => own.some((o) => holds(o, x, y))), id).toEqual([]);
      expect(Math.max(...points.map(far)), id).toBeLessThan(3);
    }
    // Each of these had a hundred loose ends when the borders of its plays were only cut where they cross.
    expect(edgeOf(outlines.get("BAKKEN")!)).toHaveLength(1);
    expect(edgeOf(outlines.get("PERMIAN")!).length).toBeLessThan(4);
  });

  it("know a hole from the land around it", () => {
    const ring = (r: number): XY[] => [[-r, -r], [r, -r], [r, r], [-r, r]], outline: Outline = [ring(10), ring(4)];
    expect([holds(outline, 7, 0), holds(outline, 0, 0), holds(outline, 11, 0)]).toEqual([true, false, false]);
  });
});
