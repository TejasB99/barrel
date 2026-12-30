import { beforeAll, expect, it } from "vitest";
import { MapCamera } from "./engine/camera";
import { LAYERS, type LayerInfo } from "./engine/layers";
import type { Frame } from "./engine/types";
import { loadWorld, type World } from "./engine/world";
import { layersOf } from "./hud/LayerPanel";
import { Inputs } from "./inputs";
import type { SceneContext } from "./scene";
import { serveData } from "./sites/disk";
import { PipelineLayer } from "./sites/pipelines";

let world: World;
beforeAll(async () => { serveData(); world = await loadWorld(); });

it("leaves out the kinds of pipelines that are switched off, in lists and names too", async () => {
  const context = { engine: { on: () => () => {}, invalidate() {}, camera: { view: { x: 0, y: 1500 } } }, inputs: new Inputs(), world } as unknown as SceneContext, layer = new PipelineLayer(context), camera = new MapCamera(), off = new Set<string>();
  camera.resize(1440, 900);
  camera.jump({ x: 0, y: 1500, scale: 1 });
  const frame = { time: 0, dt: 0, view: camera.view, camera, scale: 1, bounds: [-9e3, -9e3, 9e3, 9e3], detail: 0, mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0 }, shown: (id: string) => (off.has(id) ? 0 : 1), animate: false, moving: false } as unknown as Frame;
  const kinds = () => { layer.update(frame); return new Set(layer.list(frame).map(({ hit }) => hit.id.split("-")[0])); }, named = () => new Set(layer.labels(frame).map(({ id }) => id.split("-")[0]));
  layer.update(frame);
  while (!layer.list(frame).length) await new Promise((next) => setTimeout(next, 20));
  expect(kinds()).toEqual(new Set(["products", "crude", "hgl"]));
  off.add("crudeLines").add("gasLines");
  expect([kinds(), named()]).toEqual([new Set(["products"]), new Set(["products"])]);
  off.clear();
  expect([kinds(), named()].map((s) => s.size)).toEqual([3, 3]);
  layer.dispose();
});

it("lists a part under its layer and nowhere else", () => {
  const parts = Object.entries(LAYERS as Record<string, LayerInfo>).filter(([, l]) => l.partOf);
  expect(parts.length).toBeGreaterThan(4);
  for (const [id, { partOf, group, evidence }] of parts) {
    expect([id, LAYERS]).toEqual([id, expect.objectContaining({ [partOf!]: expect.objectContaining({ group }) })]);
    expect(evidence).toBeUndefined(); // The layer itself carries the class.
    for (const mode of ["hex", "terminal", "fundamentals", "flows"] as const) expect(layersOf(mode).flatMap(([, list]) => list.map(([other]) => other))).not.toContain(id);
  }
});
