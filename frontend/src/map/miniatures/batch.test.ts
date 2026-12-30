import { type BufferAttribute, type InstancedBufferGeometry, Mesh, type Object3D, Scene } from "three";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MapCamera } from "../engine/camera";
import { unitKm } from "../engine/detail";
import { shared } from "../engine/shading";
import type { Frame } from "../engine/types";
import { Batch, type Copy } from "./batch";
import type { ModelId } from "./models";
import { plant, type Units } from "./plant";
import fixture from "./plant.fixture.json";
import { kindOf, ledger } from "./tables";
import { Works } from "./works";

// The first copy of a model prepares it, which takes a while on a busy computer.
vi.setConfig({ testTimeout: 30_000 });

const WIDTH = 1720, HEIGHT = 1000, SCALE = 6, Y = 1500, FLAT = { z0: 0, z1: 0 };
const real = fixture as unknown as Units[];

/** What the engine hands to a layer. The camera looks straight down, so one km is `scale` pixels in both directions. */
function frameAt(scale = SCALE, change: Partial<Frame> = {}, view = {}): Frame {
  const camera = new MapCamera();
  camera.resize(WIDTH, HEIGHT);
  camera.jump({ x: 0, y: Y, scale, pitch: 0, bearing: 0, ...view });
  shared.uCanvas.value.set(WIDTH, HEIGHT);
  return {
    time: 0, dt: 0, view: camera.view, camera, scale, bounds: camera.bounds(100), detail: 0, mode: "hex", mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0 },
    shown: () => 1, quality: "high", animate: true, moving: false, ...change,
  };
}
const sizeOf = (px: number, scale = SCALE) => px / (unitKm(scale) * scale);
/** A place in pixels from the middle of the picture. */
const at = (px: number, py: number, wide: number): Pick<Copy, "x" | "y" | "ground" | "size"> => ({ x: px / SCALE, y: Y + py / SCALE, ground: FLAT, size: sizeOf(wide) });

/** Every call that a picture would need: triangles of one copy, and how many copies. */
function calls(root: Object3D): { triangles: number; copies: number }[] {
  const out: { triangles: number; copies: number }[] = [];
  root.traverseVisible((o) => {
    if (!(o instanceof Mesh)) return;
    const { index, instanceCount: copies = 1 } = o.geometry as InstancedBufferGeometry;
    if (copies) out.push({ triangles: index!.count / 3, copies });
  });
  return out;
}
const total = (root: Object3D) => calls(root).reduce((sum, { triangles, copies }) => sum + triangles * copies, 0);

const open: { dispose(): void }[] = [];
const batch = (model: ModelId, capacity = 8) => { const b = new Batch(model, capacity); open.push(b); return b; };
afterEach(() => { for (const b of open.splice(0)) b.dispose(); });

describe("Batch", () => {
  it("draws only copies in view", () => {
    const tanks = batch("tank").set(0, at(0, 0, 40)).set(1, at(WIDTH, 0, 40)).set(2, at(0, HEIGHT / 2 + 10, 40));
    tanks.update(frameAt());
    expect(calls(tanks.object)).toEqual([{ triangles: kindOf("tank").shape(1).triangles, copies: 2 }]);
  });

  it("chooses the form by the width on screen", () => {
    const tanks = batch("tank").set(0, at(0, 0, 100)).set(1, at(200, 0, 40)).set(2, at(300, 0, 10)).set(3, at(400, 0, 1));
    tanks.update(frameAt());
    expect(calls(tanks.object).map((c) => c.triangles).sort((a, b) => b - a)).toEqual(([0, 1, 2] as const).map((form) => kindOf("tank").shape(form).triangles));
    expect(calls(tanks.object).every((c) => c.copies === 1)).toBe(true);
  });

  it("asks for a place and a size first, and stays inside its capacity", () => {
    const tanks = batch("tank", 2);
    expect(() => tanks.set(0, { lamps: 1 })).toThrow(/needs x, y, ground and size/);
    expect(() => tanks.set(2, at(0, 0, 40))).toThrow(/outside this batch of 2/);
  });

  it("changes only what is named", () => {
    const tanks = batch("gauge").set(0, { ...at(0, 0, 40), lamps: 0.5, fill: 0.7, tick: 0.4, tint: "#102030" }), record = () => [...ledger.data.slice(0, 20)];
    const before = record();
    tanks.set(0, { highlight: 1 });
    expect(record()).toEqual(before.map((v, i) => (i === 15 ? 1 : v)));
  });

  it("sends nothing while nothing changes", () => {
    const scene = new Scene(), tanks = batch("tank").set(0, at(0, 0, 40)), frame = frameAt();
    scene.add(tanks.object);
    const picture = (f: Frame) => { tanks.update(f); (scene.onBeforeRender as () => void)(); };
    const sent = () => { const all = [ledger.texture.version]; scene.traverse((o) => { if (o instanceof Mesh) all.push((o.geometry.getAttribute("entry") as BufferAttribute | undefined)?.version ?? 0); }); return all; };
    picture(frame);
    const before = sent();
    picture(frame);
    picture(frameAt(SCALE, {}, { x: 1 })); // The camera moves, and the same copy stays in view.
    expect(sent()).toEqual(before);
    tanks.set(0, { highlight: 1 });
    picture(frame);
    expect(sent()).not.toEqual(before);
  });

  it("asks for more pictures only while something in view moves", () => {
    const tanks = batch("tank").set(0, at(0, 0, 40)), pumps = batch("pumpjack").set(0, at(0, 0, 40));
    expect([tanks.update(frameAt()), pumps.update(frameAt())]).toEqual([false, true]);
    expect(pumps.update(frameAt(SCALE, { animate: false }))).toBe(false);
    pumps.set(0, { size: sizeOf(5) });
    expect(pumps.update(frameAt())).toBe(false); // Too small to see it walk.
    expect(tanks.set(0, { alarm: 1 }).update(frameAt())).toBe(true);
    expect(tanks.update(frameAt(SCALE, {}, { x: 2000 }))).toBe(false);
  });

  it("grows copies in and out between two scales, and with the width of their plant", () => {
    const tanks = batch("tank").set(0, { ...at(0, 0, 40), from: 3, to: 12 }).set(1, { ...at(50, 0, 40), between: [100, 300], whole: sizeOf(200) });
    const seen = (scale: number) => { tanks.update(frameAt(scale)); return tanks.ground.count; };
    expect([seen(1), seen(6), seen(30)]).toEqual([0, 2, 0]);
  });

  it("finds the copy under the pointer", () => {
    const tanks = batch("tank").set(0, at(-100, 0, 60)).set(1, at(100, 0, 60)), frame = frameAt();
    tanks.update(frame);
    expect([-100, 0, 110].map((px) => tanks.pick(WIDTH / 2 + px, HEIGHT / 2, frame))).toEqual([0, -1, 1]);
  });

  it("draws the edge of marked copies once more, and their shadow with all others", () => {
    const scene = new Scene(), tanks = batch("tank").set(0, at(0, 0, 40)).set(1, { ...at(100, 0, 40), highlight: 1 }), crude = batch("crude").set(0, at(200, 0, 40));
    scene.add(tanks.object, crude.object);
    for (const b of [tanks, crude]) b.update(frameAt());
    (scene.onBeforeRender as () => void)();
    expect(calls(tanks.object)).toHaveLength(3);
    // Two calls for shadows, one for light pools and one for glows, for both batches together.
    expect(calls(scene)).toHaveLength(3 + 1 + 4);
  });

  it("shares no buffer between geometries, because three.js deletes them one geometry at a time", () => {
    const scene = new Scene(), tanks = batch("tank").set(0, { ...at(0, 0, 40), highlight: 1 }), ship = batch("tankerSmall").set(0, at(100, 0, 40));
    scene.add(tanks.object, ship.object);
    for (const b of [tanks, ship]) b.update(frameAt());
    const owner = new Map<unknown, unknown>();
    scene.traverse((o) => {
      if (!(o instanceof Mesh)) return;
      for (const buffer of [o.geometry.index, ...Object.values(o.geometry.attributes)]) expect(owner.get(buffer) ?? o.geometry).toBe(o.geometry), owner.set(buffer, o.geometry);
    });
    expect(owner.size).toBeGreaterThan(12);
  });

  it("builds one near form a picture while nothing changes", () => {
    const scene = new Scene(), models: ModelId[] = ["jetty", "quay", "barges"], picture = () => (scene.onBeforeRender as () => void)();
    models.forEach((model, i) => { const b = batch(model).set(0, at(i * 100, 0, 40)); scene.add(b.object); b.update(frameAt()); });
    for (let i = 0; i < 3; i++) picture(); // The first one gathers the lists.
    expect(models.map((model) => kindOf(model).ready())).toEqual([false, false, true]);
  });

  it("drops the last copies when the count falls", () => {
    const tanks = batch("tank").set(0, at(0, 0, 40)).set(1, at(100, 0, 40));
    tanks.count = 1;
    tanks.update(frameAt());
    expect([tanks.count, calls(tanks.object)[0]!.copies]).toEqual([1, 1]);
    expect(() => tanks.set(1, { lamps: 1 })).toThrow();
  });
});

describe("Works", () => {
  const plants = (n: number, wide: number, step: number, across: number) => Array.from({ length: n }, (_, i) => {
    const { parts, turn } = plant(real[i % 100]!);
    return { parts, turn, ...at(((i % across) - (across - 1) / 2) * step, HEIGHT / 2 - 40 - Math.floor(i / across) * step, wide) };
  });
  const build = (n: number, wide: number, step: number, across: number) => { const works = new Works(plants(n, wide, step, across)); open.push(works); return works; };

  it("handles a refinery as one thing", () => {
    const works = build(2, 200, 400, 2), frame = frameAt();
    works.update(frame);
    expect([-200, 0, 200].map((px) => works.pick(WIDTH / 2 + px, 40, frame))).toEqual([0, -1, 1]);
    const plain = calls(works.object).length;
    works.set(0, { highlight: 1, alarm: 1 }).update(frame);
    expect(calls(works.object).length).toBeGreaterThan(plain);
    const top = works.spot(0, "crude", SCALE)!;
    expect(Math.abs((top.x * SCALE) + 200)).toBeLessThan(100);
    expect(top.z).toBeGreaterThan(0);
    expect(works.spot(0, "no such unit", SCALE)).toBeNull();
  });

  it("keeps 150 refineries and 250 other things under 450,000 triangles and 70 calls", () => {
    const scene = new Scene(), works = build(150, 60, 63, 27), frame = frameAt();
    scene.add(works.object);
    works.update(frame);
    const others: ModelId[] = ["tankerLarge", "tankerMedium", "tankerSmall", "barges", "jetty", "quay", "platform", "floater", "pumpjack", "railRack", "tank", "coneTank", "gauge", "ethanol", "pumpStation", "cavern"];
    others.forEach((model, k) => {
      const b = batch(model, 16);
      for (let i = 0; i < 16; i++) b.set(i, at((i - 7.5) * 100, (k - 7.5) * 55, 26));
      scene.add(b.object);
      b.update(frame);
    });
    (scene.onBeforeRender as () => void)();
    expect(calls(scene).length).toBeLessThanOrEqual(70);
    expect(total(scene)).toBeLessThan(450_000);
  });
});
