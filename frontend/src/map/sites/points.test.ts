import { describe, expect, it } from "vitest";
import { MapCamera, SCALE_RANGE } from "../engine/camera";
import type { Frame, Ground, Hit, Label } from "../engine/types";
import { Inputs, type ScenarioImpact } from "../inputs";
import type { SceneContext } from "../scene";
import { SOLID } from "./order";
import { Floors, SiteLayer, type Site, type SiteGroup } from "./points";

const Y = 1500, GROUND = { z0: 0, z1: 0 };
const site = (id: string, x: number, rank: number, more: Partial<Site> = {}): Site => ({
  id, kind: "terminal", x, y: Y, real: [x, Y], ground: GROUND, size: 0.5, parts: [{ model: "tank", x: 0, y: 0, size: 0.4, beacon: true }], from: 1, rank,
  mark: { shape: "square", size: 10, fill: "#87959c" }, name: `Terminal ${id}`, detail: "1 million bbl", label: { kind: "asset", priority: 600, from: 1 }, amount: "1 million bbl", weight: 10,
  card: (also) => ({ title: id, evidence: "observed", rows: [{ name: "Also here", value: String(also.length) }], period: "2021", source: "Test", note: "A note." }), ...more,
});

/** A layer on a map without a picture. `draw` shows it at a scale until the order on the ground is settled. */
function stage(groups: SiteGroup[], ground: (x: number, y: number) => Ground = () => GROUND) {
  const camera = new MapCamera(), inputs = new Inputs(), hover: ((hit: Hit | null) => void)[] = [];
  camera.resize(1600, 900);
  let asked = 0;
  const engine = { stats: { frames: 0 }, invalidate() { asked++; }, get: () => undefined, on: (_: string, run: (hit: Hit | null) => void) => { hover.push(run); return () => {}; } };
  const context = { engine, inputs, world: { ground } } as unknown as SceneContext, floors = new Floors(context.engine, SCALE_RANGE[1], () => {}), layer = new SiteLayer(context, floors, "terminals", groups);
  const frameAt = (scale: number, isFlat = false): Frame => {
    camera.jump({ x: 0, y: Y, scale, pitch: 0, bearing: 0 });
    engine.stats.frames++;
    const mix = { hex: isFlat ? 0 : 1, terminal: isFlat ? 1 : 0, fundamentals: 0, flows: 0 };
    return { time: 0, dt: 0, view: camera.view, camera, scale, bounds: camera.bounds(20), detail: 0, mode: isFlat ? "terminal" : "hex", mix, shown: () => 1, quality: "high", animate: true, moving: false };
  };
  const rest = () => new Promise((done) => setTimeout(done, 0));
  const draw = async (scale: number, isFlat = false, waits = true) => {
    for (let i = 0; i < 2; i++) { layer.update(frameAt(scale, isFlat)); await rest(); }
    while (waits && floors.isBusy) await rest();
    layer.update(frameAt(scale, isFlat));
    return frameAt(scale, isFlat);
  };
  return { layer, inputs, floors, draw, pictures: () => asked, point: (hit: Hit | null) => hover.forEach((run) => run(hit)), ids: () => layer.list().map((l) => l.hit.id).sort() };
}
const one = (sites: Site[], from = 0): SiteGroup[] => [{ from, read: async () => sites }];

describe("a layer of sites", () => {
  it("reads its files once, when the reader comes near the scale where its sites appear", async () => {
    let read = 0;
    const { draw, ids } = stage([{ from: 0.8, read: async () => { read++; return [site("a", 0, 5)]; } }]);
    await draw(0.5);
    expect(read).toBe(0);
    await draw(2);
    await draw(3);
    expect([read, ids()]).toEqual([1, ["a"]]);
  });

  it("draws once when all places are known, and not for each slice of the work", async () => {
    const { draw, pictures, ids } = stage(one(Array.from({ length: 1500 }, (_, i) => site(String(i), i * 9, i))));
    await draw(3);
    expect(ids().length).toBeGreaterThan(10);
    // One when the sites arrive, and one for each of the two orders.
    expect(pictures()).toBeLessThan(6);
  });

  it("lets a large site stand and names what has no room beside it", async () => {
    const { layer, draw, ids } = stage(one([site("large", 0, 9), site("small", 0.01, 5)]));
    await draw(3);
    expect(ids()).toEqual(["large"]);
    expect(layer.card({ id: "large" })!.rows[0]!.value).toBe("1");
  });

  it("keeps every site in its place while more of them arrive", async () => {
    const { layer, floors, draw, ids } = stage([{ from: 0, read: async () => [site("a", 0, 5), site("b", 60, 5)] }, { from: 2.5, read: async () => [site("c", 120, 5)] }]);
    await draw(2);
    expect(ids()).toEqual(["a", "b"]);
    // The new order takes a while. Until then nothing may vanish, and the new site has no place yet.
    const settle = floors.solid.settle.bind(floors.solid);
    floors.solid.settle = () => true;
    await draw(3, false, false);
    expect(ids()).toEqual(["a", "b"]);
    floors.solid.settle = settle;
    await draw(3);
    expect(ids()).toEqual(["a", "b", "c"]);
    expect(layer.clears(3)).toHaveLength(3);
  });

  it("moves a covered site aside, says so, and keeps its real place", async () => {
    const { layer, draw } = stage(one([site("large", 0, 9), site("hub", 0.01, 7, { others: () => [{ shift: [1.5, 0], from: 1 }] })]));
    await draw(3);
    const hub = layer.list().find((l) => l.hit.id === "hub")!.hit;
    expect(hub.x).toBeCloseTo(0.01 + 1.5 * SOLID.km(1, 3), 5);
    expect(hub.real).toEqual([0.01, Y]);
    expect(layer.card(hub)!.note).toBe("A note. It stands beside its real place, which something larger covers at this scale.");
    expect(layer.card({ id: "large" })!.note).toBe("A note.");
  });

  it("stands on the ground that is under it, not on that of its real place", async () => {
    const steps = (x: number): Ground => (x > 5 ? { z0: 3, z1: 4 } : GROUND), own = site("a", 0, 5, { shift: [1, 0], follows: true });
    const { draw } = stage(one([own]), steps);
    await draw(3);
    expect(own.ground).toEqual({ z0: 3, z1: 4 });
  });

  it("shows a symbol at the real place on the flat maps", async () => {
    const { layer, draw } = stage(one([site("large", 0, 9), site("hub", 20, 7, { others: () => [{ shift: [1.5, 0], from: 1 }] })]));
    const frame = await draw(3, true), hub = layer.list().find((l) => l.hit.id === "hub")!.hit, { x, y } = frame.camera.screenOf(20, Y, 0);
    expect([hub.x, hub.y]).toEqual([20, Y]);
    expect(layer.pick(x, y, frame)).toMatchObject({ id: "hub", kind: "terminal" });
  });

  it("shows the symbol of a site that waits for the small hexagons only as a miniature", async () => {
    const { draw, ids } = stage(one([site("coast", 0, 9, { from: 3, markFrom: 1.5 })]));
    await draw(2);
    expect(ids()).toEqual([]);
    await draw(2, true);
    expect(ids()).toEqual(["coast"]);
    await draw(3.5);
    expect(ids()).toEqual(["coast"]);
  });

  it("finds a miniature under the pointer, also one that stands aside", async () => {
    const { layer, draw } = stage(one([site("large", 0, 9), site("hub", 0.01, 7, { others: () => [{ shift: [1.5, 0], from: 1 }] })]));
    const frame = await draw(3), { x, y } = frame.camera.screenOf(0.01 + 1.5 * SOLID.km(1, 3), Y, 0);
    expect(layer.pick(x, y, frame)?.id).toBe("hub");
    expect(layer.pick(x, y + 200, frame)).toBeNull();
  });

  it("shows a site that the reader points at from any distance, with a strong name", async () => {
    const { inputs, layer, draw, ids } = stage(one([site("a", 0, 5)]));
    await draw(0.5);
    expect(ids()).toEqual([]);
    inputs.set({ pointed: { kind: "terminal", id: "a" } });
    await draw(0.5);
    expect(ids()).toEqual(["a"]);
    expect(layer.labels()[0]).toMatchObject({ text: "Terminal a", strong: true });
    inputs.set({ pointed: null });
    await draw(0.5);
    expect(ids()).toEqual([]);
  });

  it("marks a site that a scenario limits, on the map and in its card", async () => {
    const { inputs, layer, draw } = stage(one([site("a", 0, 5), site("b", 60, 5)])), scenario: ScenarioImpact = { name: "Trial", outages: {}, stocks: {}, movements: {}, limits: [{ kind: "terminal", id: "a", share: 0.4 }] };
    inputs.set({ scenario });
    await draw(3);
    const names: readonly Label[] = layer.labels();
    expect(names.find((l) => l.text === "Terminal a")!.detail).toBe("Scenario: 40% less capacity");
    expect(names.find((l) => l.text === "Terminal b")!.detail).toBe("1 million bbl");
    expect(layer.card({ id: "a" })!.rows.at(-1)).toEqual({ name: "Scenario", value: "40% less capacity", detail: "Trial. Model result, not an observation" });
    inputs.set({ scenario: null });
    await draw(3);
    expect(layer.card({ id: "a" })!.rows).toHaveLength(1);
  });

  it("never writes into a list that the board of names still holds, while the map rests", async () => {
    const { inputs, layer, draw } = stage(one([site("a", 0, 5), site("b", 60, 5)])), limit = (share: number): ScenarioImpact => ({ name: "Trial", outages: {}, stocks: {}, movements: {}, limits: [{ kind: "terminal", id: "a", share }] });
    await draw(3);
    await draw(3);
    const held = layer.labels(), before = structuredClone(held);
    // The board asks only every few frames, so places can change more than once between two questions.
    for (const share of [0.2, 0.4]) { inputs.set({ scenario: limit(share) }); await draw(3); }
    expect(layer.labels()).not.toBe(held);
    expect(held).toEqual(before);
  });

  it("writes an important name around its site, and a small one below", async () => {
    const { layer, draw } = stage(one([site("a", 0, 5), site("b", 60, 5, { label: { kind: "note", priority: 100, from: 1 } })]));
    await draw(3);
    const [a, b] = ["a", "b"].map((id) => layer.labels().find((l) => l.text === `Terminal ${id}`)!) as [Label, Label], half = 0.5 * SOLID.km(1, 3);
    expect(a.lift).toBeUndefined();
    expect([a.x, a.y]).toEqual([0, Y]);
    expect(a.covers!.every((v) => v > 10)).toBe(true);
    expect(b.lift).toBeLessThan(0);
    expect(b.y).toBeCloseTo(Y - 0.8 * half, 5);
  });
});
