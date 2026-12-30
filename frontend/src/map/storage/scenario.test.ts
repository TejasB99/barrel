import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import type { Schema } from "../../api/client";
import { MapCamera } from "../engine/camera";
import { project } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { shared } from "../engine/shading";
import type { Frame, Layer } from "../engine/types";
import { REGIONS } from "../flat/regions";
import { loadStates, stateAt } from "../flat/shapes";
import { loadWorld, type World } from "../engine/world";
import { Inputs, type MapInputs, type ScenarioImpact } from "../inputs";
import type { SceneContext } from "../scene";
import { serveData } from "../sites/disk";
import { boardFor, idsOn, WINDOWS } from "./board.fixture";
import { ScenarioLayer } from "./scenario";
import { STANDS } from "./stands";
import answers from "./stocks.fixture.json";
import { StorageLayer } from "./storage";

const gauges = answers.DISTILLATE.gauges as unknown as Schema<"Gauges">, history = answers.DISTILLATE.playback as unknown as Schema<"Playback">;
const scenario: ScenarioImpact = {
  name: "Trial", outages: {}, movements: {},
  stocks: { P1: { base: 27.633, scenario: 23.078 }, P3: { base: 46.1, scenario: 53.28 } },
  limits: [{ kind: "port", id: "houston", share: 0.4 }, { kind: "terminal", id: "bryan-mound", share: 0.6 }, { kind: "pipeline", id: "colonial", share: 0.3 }, { kind: "port", id: "long-beach", share: 0 }],
};
let world: World;
beforeAll(async () => { serveData(); world = await loadWorld(); });
afterEach(() => { vi.unstubAllGlobals(); });

/** The two layers that share a scenario, and what they ask of the regions. */
async function stage(change: Partial<MapInputs>, modes: Partial<Frame["mix"]> = {}) {
  const inputs = new Inputs(), camera = new MapCamera(), layers = new Map<string, Partial<Layer>>(), warned: string[][] = [];
  const engine = { invalidate() {}, get: (id: string) => layers.get(id), on: () => () => {}, ground: world.ground.bind(world) }, context = { engine, inputs, world } as unknown as SceneContext;
  camera.resize(1920, 1080);
  camera.jump({ x: 0, y: 1500, scale: 0.36, bearing: 0, pitch: 38 });
  const storage = new StorageLayer(context), layer = new ScenarioLayer(context);
  layers.set("measure", { isWritten: () => inputs.get("measure") !== null } as Partial<Layer>);
  layers.set("storage", storage).set("scenario", layer).set("regions", { warn: (codes: string[]) => { warned.push(codes); } } as Partial<Layer>);
  const frame = { time: 0, dt: 0, view: camera.view, camera, scale: 0.36, bounds: [-9e3, -9e3, 9e3, 9e3], detail: 0, mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0, ...modes }, shown: () => 1, quality: "high", animate: false, moving: false } as unknown as Frame;
  const draw = () => { storage.update(frame); layer.update(frame); return layer.labels(frame).map(({ text, detail }) => `${text.replace("\n", ": ")} | ${detail}`.replace(/\u00a0/g, " ")); };
  inputs.set(change);
  draw();
  // The files of the sites are read when a scenario first names one.
  for (let i = 0; i < 200 && inputs.get("scenario")?.limits.length && !layer["limits"].length; i++) await new Promise((next) => setTimeout(next, 25));
  return { inputs, engine, storage, layer, frame, draw, warned: () => warned.at(-1) };
}

describe("the scenario beside the tanks", () => {
  it("names each limited site with the share it loses, at its real place", async () => {
    const { layer, frame, draw } = await stage({ gauges, scenario }), words = draw();
    expect(words).toContain("Port of Houston | Scenario: 40% less capacity");
    expect(words.filter((w) => /less capacity/.test(w))).toHaveLength(2); // Pipelines are marked by their own layer, and a limit of nothing is none.
    const mound = layer.labels(frame).find(({ id }) => id === "limit bryan-mound")!, [x, y] = project(-95.3771, 28.9165);
    expect(Math.hypot(mound.x - x, mound.y - y)).toBeLessThan(3);
    const card = layer.card({ kind: "terminal", id: "bryan-mound" })!;
    expect([card.evidence, card.rows[0]!.value, card.rows[0]!.detail]).toEqual(["estimated", "60% less", "Trial"]);
  });

  it("tells a region only where no tank does, and warns round the one that loses stocks", async () => {
    // The model gives the East Coast as a whole, and the tanks there stand for its three parts.
    const map = await stage({ gauges, scenario: { ...scenario, limits: [] } });
    expect(map.draw()).toEqual(["PADD 1  Scenario: 23.08 MMbbl | \u2193 4.56 from 27.63"]);
    expect(map.warned()).toEqual(["P1"]);
    // Those tanks fill the land, so the figures stand at sea with a line to the middle of the region. They can be pointed at there.
    const [label] = map.layer.labels(map.frame);
    expect([stateAt(await loadStates(), label!.x, label!.y) ?? null, label!.leader]).toEqual([null, REGIONS.P1.at]);
    const board = await boardFor(map.engine);
    expect(idsOn(board, map.frame, [map.storage, map.layer], map.layer)).toEqual(["P1"]);
    const { x0, x1, y0, y1 } = board.boxOf("scenario", "P1")!, hit = map.layer.pick((x0 + x1) / 2, (y0 + y1) / 2, map.frame);
    expect(hit).toMatchObject({ kind: "storage", id: "P1" });
    expect(hit!.distance).toBeLessThan(-1000); // The plate hides the movements below it, so they do not answer in its place.
    expect(map.layer.pick(x0, y1 + 30, map.frame)).toBeNull();
    // Flat maps have no tanks, so the layer tells them all, the largest loss first and with their names.
    const flat = await stage({ gauges, scenario: { ...scenario, limits: [] } }, { hex: 0, terminal: 1 });
    expect(flat.draw()[0]).toBe("PADD 1  East Coast: 23.08 MMbbl | Scenario: \u2193 4.56 from 27.63");
    expect(flat.draw().map((w) => w.slice(0, 6))).toEqual(["PADD 1", "PADD 3"]);
    // In Fundamentals the East Coast is narrower than its text, which stands at sea too, with a line to the region.
    const plates = await stage({ gauges, scenario: { ...scenario, limits: [] } }, { hex: 0, fundamentals: 1 }), [east] = plates.layer.labels(plates.frame);
    expect([east!.kind, east!.leader, stateAt(await loadStates(), east!.x, east!.y) ?? null]).toEqual(["figure", REGIONS.P1.at, null]);
    // In Flows the figures of the movements name the regions already. The model waits until those have their place.
    const flows = await stage({ gauges, scenario: { ...scenario, limits: [] } }, { hex: 0, flows: 1 });
    expect(flows.draw()[0]).toBe("PADD 1  Scenario: 23.08 MMbbl | \u2193 4.56 from 27.63");
    expect(flows.layer.labels(flows.frame).every(({ chip, priority }) => chip && priority < PRIORITY.value)).toBe(true);
  });

  it("leaves the figures to the regions while the effect is their measure, and still warns", async () => {
    const effect = { title: "Scenario: change in stocks", unit: "MMbbl", regions: {}, isScenario: true }, modes = { hex: 0, fundamentals: 1 }, one = { gauges, scenario: { ...scenario, limits: [] } };
    const map = await stage({ ...one, measure: effect }, modes);
    expect([map.draw(), map.layer.list(map.frame), map.warned()]).toEqual([[], [], ["P1"]]);
    // Beside any other measure the regions say nothing about the scenario, so the layer does.
    expect((await stage({ ...one, measure: { ...effect, isScenario: undefined } }, modes)).draw()).toHaveLength(2);
  });

  it("has every figure written on the plates of Fundamentals, at every size of the map", async () => {
    const missing: string[] = [];
    for (const [width, height, padding] of WINDOWS) {
      const { engine, storage, layer, frame, draw } = await stage({ gauges, scenario: { ...scenario, limits: [] } }, { hex: 0, fundamentals: 1 }), { camera } = frame, board = await boardFor(engine);
      camera.resize(width, height);
      camera.padding = { ...padding };
      camera.jump(camera.home());
      Object.assign(frame, { scale: camera.view.scale });
      draw();
      const written = [...idsOn(board, frame, [storage, layer]), ...board.written().filter((l) => l.layer === "scenario").map(({ id }) => `scenario ${id}`)];
      missing.push(...["P1A", "P1B", "P1C", "P2", "P3", "P4", "P5", "scenario P1"].filter((id) => !written.includes(id)).map((id) => `${id} on ${width} by ${height}`));
    }
    expect(missing).toEqual([]);
  });

  it("has every figure written, on a small map too", async () => {
    const all = { P1: { base: 28.4, scenario: 28.18 }, P2: { base: 31.09, scenario: 31.08 }, P3: { base: 46.21, scenario: 46.21 }, P4: { base: 3.92, scenario: 3.92 }, P5: { base: 12.19, scenario: 12.18 } };
    const usual = shared.uRelief.value, missing: string[] = [];
    shared.uRelief.value = 1;
    for (const [width, height, padding] of WINDOWS) {
      const { engine, storage, layer, frame, draw } = await stage({ gauges, scenario: { ...scenario, stocks: all, limits: [] } }), { camera } = frame, board = await boardFor(engine);
      camera.resize(width, height);
      camera.padding = { ...padding };
      camera.jump(camera.home());
      Object.assign(frame, { scale: camera.view.scale });
      draw();
      const written = [...idsOn(board, frame, [storage, layer]), ...board.written().filter((l) => l.layer === "scenario").map(({ id }) => `plate ${id}`)];
      // The search for a place and the board agree about the height of a text, with two to four lines.
      for (const { reading: { id }, rooms } of storage["tanks"]) { const box = board.boxOf("storage", id); if (box) expect(box.y1 - box.y0, `${id} on ${width} by ${height}`).toBeCloseTo(rooms[storage["cut"]]!.high, 6); }
      missing.push(...["P1A", "P1B", "P1C", "P2", "P3", "P4", "P5", "plate P1"].filter((id) => !written.includes(id)).map((id) => `${id} on ${width} by ${height}`));
    }
    shared.uRelief.value = usual;
    expect(missing).toEqual([]);
  });

  it("gets shorter texts only where that makes room, not because a tank stands at the edge of the screen", async () => {
    const { storage, frame, draw } = await stage({ gauges, scenario: { ...scenario, limits: [] } }), { camera } = frame, detail = () => { draw(); return storage.labels(frame).find(({ id }) => id === "P3")!.detail!.replace(/\u00a0/g, " "); };
    expect(detail()).toBe("Scenario: \u2191 7.18 from 46.10\nReported 44.8 on 18 Dec");
    for (const [scale, text] of [[1.25, "Scenario: \u2191 7.18 from 46.10\nReported 44.8 on 18 Dec"], [0.14, "Scenario: \u2191 7.18\nReported 44.8"]] as const) {
      // The tank of the Gulf Coast stands at the left edge, and most others are out of view.
      camera.jump({ x: STANDS.P3!.at[0] + 900 / scale, y: STANDS.P3!.at[1], scale });
      Object.assign(frame, { scale: camera.view.scale });
      expect(detail(), `scale ${scale}`).toBe(text);
    }
  });

  it("steps back while history plays, because it starts from the latest week", async () => {
    const map = await stage({ gauges, scenario });
    map.inputs.set({ playback: { data: history, week: 2 } });
    expect(map.draw()).toEqual([]);
    expect(map.warned()).toEqual([]);
    expect([map.layer.list(map.frame), map.layer.object.visible]).toEqual([[], false]);
    map.inputs.set({ playback: null });
    expect(map.draw()).toHaveLength(3);
  });
});
