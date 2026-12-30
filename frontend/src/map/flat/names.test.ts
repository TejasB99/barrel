import { afterEach, describe, expect, it, vi } from "vitest";
import text from "../../../../data/geo/base/us_states.geojson?raw";
import { MapCamera } from "../engine/camera";
import { HexGrid } from "../engine/geo";
import type { MapEngine } from "../engine/engine";
import { LabelCanvas } from "../engine/labels";
import type { Frame, Label, Layer } from "../engine/types";
import { apart, ashore, isAfloat, stateLabels } from "./names";
import { holds, statesFrom } from "./shapes";

const river = (text: string, x: number, priority: number, from = 1, to = 2): Label => ({ id: `${text} ${x} ${from}`, kind: "water", text, x, y: 0, from, to, priority });
const ids = (labels: readonly Label[]) => apart(labels).map(({ id }) => id).sort();

/** A board on a sheet of paper that only knows how wide text is: capitals of the narrow letter, with the space between them. */
async function blankBoard(roundRect: () => void = () => undefined) {
  const face: Record<string, unknown> = { font: "10px", letterSpacing: "0px", roundRect };
  const measureText = (words: string) => ({ width: words.length * (0.56 * Number(/([\d.]+)px/.exec(String(face.font))![1]) + parseFloat(String(face.letterSpacing))) });
  const ink: object = new Proxy(face, {
    get: (all, key: string) => (key === "measureText" ? measureText : key in all ? all[key] : () => undefined),
    set: (all, key: string, value) => { all[key] = value; return true; },
  });
  vi.stubGlobal("document", { createElement: () => ({ getContext: () => ink, setAttribute() {}, style: {} }), fonts: { load: async () => [] } });
  const board = new LabelCanvas({ invalidate() {}, get: () => undefined } as unknown as MapEngine);
  await new Promise((done) => setTimeout(done, 5)); // The board waits for its fonts.
  return board;
}
const frameOf = (camera: MapCamera): Frame =>
  ({ time: 0, dt: 0.016, view: camera.view, camera, scale: camera.view.scale, bounds: camera.bounds(200), detail: 0, mode: "terminal", mix: { hex: 0, terminal: 1, fundamentals: 0, flows: 0 }, shown: () => 1, quality: "high", animate: false, moving: false });

describe("names of states", () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it("stay in their own state at every tilt and turn, also where a refinery takes their place", async () => {
    const states = statesFrom((JSON.parse(text) as { features: Parameters<typeof statesFrom>[0] }).features), names = states.flatMap(stateLabels);
    const plants = states.map(({ code, label: [x, y] }): Label => ({ id: code, kind: "asset", text: "Refinery", detail: "100,000 b/d", x, y, covers: [12, 10, 6], priority: 650 }));
    const layer = { id: "names", update() {}, dispose() {}, labels: () => [...names, ...plants] } satisfies Layer;
    const camera = new MapCamera(), board = await blankBoard();
    camera.resize(1440, 900);
    board.resize(1440, 900, 1);
    let far = 0;
    for (const pitch of [0, 40, 60]) for (const bearing of [0, 35, 90, 200]) for (const scale of [0.4, 0.7, 1.4]) for (const x of [-1200, 0, 1200]) {
      camera.jump({ x, y: 1500, scale, bearing, pitch });
      board.draw(frameOf(camera), [layer]);
      for (const { id, kind, box, ...label } of board.written()) if (kind === "state") {
        const px = (box.x0 + box.x1) / 2, py = (box.y0 + box.y1) / 2, state = states.find(({ code }) => id.startsWith(`state ${code} `))!;
        expect(holds(state, ...camera.groundAt(px, py)!), `${state.name}, tilt ${pitch}, turn ${bearing}, scale ${scale}`).toBe(true);
        if (Math.abs(py - camera.screenOf(label.x, label.y, 0).y) > 24) far++;
      }
    }
    expect(far).toBeGreaterThan(20); // Where there is room, a name goes two rows aside.
  });
});

describe("sizes of a state's name", () => {
  const states = statesFrom((JSON.parse(text) as { features: Parameters<typeof statesFrom>[0] }).features), sizes = (code: string) => stateLabels(states.find((s) => s.code === code)!);
  it("follow one another without a gap, and never come before the name fits", () => {
    for (const { code, name, box } of states) {
      const list = sizes(code), room = Math.min(box[2] - box[0], 1.6 * (box[3] - box[1]));
      // The District of Columbia is too small for a name of its own. Its city has one.
      expect(list.length > 0, code).toBe(code !== "DC");
      if (!list.length) continue;
      list.slice(1).forEach(({ from }, i) => expect(from).toBe(list[i]!.to));
      for (const { from, spread } of list) expect((name.length * (8.4 + 7.5 * spread!)) / (from! * room), `${name}, spread ${spread}`).toBeLessThan(spread ? 0.7 : 1);
      expect(list.at(-1)!.to).toBe(5);
    }
  });
  it("grow with the state, and not at the scale of the whole country", () => {
    const at = (code: string, scale: number) => sizes(code).find(({ from, to }) => scale >= from! && scale < to!)?.spread;
    expect(["TX", "WY"].map((code) => at(code, 0.48))).toEqual([0, 0]);
    expect(["TX", "WY", "CT"].map((code) => at(code, 1.1))).toEqual([1, 1, 0]);
  });
});

describe("a name that grows with its area", () => {
  afterEach(() => { vi.unstubAllGlobals(); });
  const states = statesFrom((JSON.parse(text) as { features: Parameters<typeof statesFrom>[0] }).features), texas = states.find(({ code }) => code === "TX")!;
  /** A reader who looks at Texas at one scale after the other. */
  async function reader() {
    const board = await blankBoard(), camera = new MapCamera(), [x, y] = texas.label;
    camera.resize(1440, 900);
    board.resize(1440, 900, 1);
    return (scale: number, ...more: Label[]) => {
      camera.jump({ x, y, scale, bearing: 0, pitch: 0 });
      board.draw(frameOf(camera), [{ id: "names", update() {}, dispose() {}, labels: () => [...stateLabels(texas), ...more] } satisfies Layer]);
      return board.written().filter((label) => label.text === "Texas").map(({ box }) => box.x1 - box.x0);
    };
  }

  it("is written once, also at the very scale where one size follows the other", async () => {
    const see = await reader();
    for (const scale of [0.5, 0.61, 0.62, 0.64, 0.99, 1, 1.02, 1.05, 1, 0.96, 0.62, 0.6]) expect(see(scale), `scale ${scale}`).toHaveLength(1);
  });

  it("falls back to the usual size where a plant is in the way, and grows again when that is gone", async () => {
    const see = await reader(), [x, y] = texas.label, [wide] = see(1.5);
    // Two plants that leave room for the small name only.
    const plants = [-46, 46].map((dx): Label => ({ id: `plant ${dx}`, kind: "asset", text: "", x: x + dx / 1.5, y, covers: [12, 90, 90], priority: 650 }));
    const [small] = see(1.5, ...plants);
    expect(small).toBeLessThan(wide! * 0.7);
    expect(see(1.5)).toEqual([wide]);
  });
});

describe("a table of figures", () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it("takes its ground along when it goes", async () => {
    let grounds = 0;
    const board = await blankBoard(() => { grounds++; }), camera = new MapCamera();
    camera.resize(1440, 900);
    board.resize(1440, 900, 1);
    camera.jump({ x: 0, y: 1500, scale: 0.35, bearing: 0, pitch: 0 });
    const row = (id: string, lift: number): Label => ({ id, kind: "flow", text: id, x: 0, y: 1500, align: "left", lift, priority: 650 });
    const see = (...labels: Label[]) => { grounds = 0; board.draw(frameOf(camera), [{ id: "trade", update() {}, dispose() {}, labels: () => labels } satisfies Layer]); return grounds > 0; };
    expect(see(row("341  Northwest Europe", 0), row("80.3  Mediterranean", -15))).toBe(true);
    expect(see()).toBe(false);
    expect(see(row("341  Northwest Europe", 0))).toBe(false); // One line alone is no table.
  });
});

describe("names of regions", () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it("step back where a figure names the region already, as the totals of Flows do", async () => {
    const written = async (...labels: Label[]) => {
      const board = await blankBoard(), camera = new MapCamera(), layer = { id: "names", update() {}, dispose() {}, labels: () => labels } satisfies Layer;
      camera.resize(1440, 900);
      board.resize(1440, 900, 1);
      camera.jump({ x: 0, y: 1500, scale: 0.35, bearing: 0, pitch: 0 });
      board.draw(frameOf(camera), [layer]);
      return board.written().map(({ id }) => id).sort();
    };
    const name = (id: string, text: string, x: number): Label => ({ id, kind: "region", text, x, y: 1500, priority: 800, reach: 900 });
    const midwest = name("P2", "PADD 2\nMidwest", 0), rockies = name("P4", "PADD 4\nRocky Mountain", -900), total: Label = { id: "total P2", kind: "value", text: "Midwest\n166", x: 0, y: 1500, priority: 900 };
    expect(await written(midwest, rockies)).toEqual(["P2", "P4"]);
    expect(await written(midwest, rockies, total)).toEqual(["P4", "total P2"]);
  });
});

describe("cities on the hexagon coast", () => {
  const grid = new HexGrid(24), sea = grid.cellAt(0, 0), [x, y] = grid.center(sea), level = { grid, at: (px: number, py: number) => grid.cellAt(px, py), isWater: (cell: number) => cell === sea };
  const city = (px: number, py: number): Label => ({ id: "Port", kind: "city", text: "Port", x: px, y: py, priority: 500 });
  it("step out of the water by the shortest way", () => {
    const { x: ax, y: ay } = ashore(city(x + 12, y), level);
    expect(level.isWater(level.at(ax, ay))).toBe(false);
    expect(ay).toBeCloseTo(y, 6);
    expect(ax - x).toBeLessThan(32);
  });
  it("leaves the name of a water away where no hexagon shows any", () => {
    expect(isAfloat({ x, y }, level)).toBe(true);
    expect(isAfloat({ x: x + 44, y }, level)).toBe(true); // Right beside the water.
    expect(isAfloat({ x: x + 90, y }, level)).toBe(false);
  });
  it("keep their true place where it is dry", () => {
    const inland = city(x + 40, y);
    expect(ashore(inland, level)).toBe(inland);
  });
});

describe("names along rivers", () => {
  it("keeps two names of one river well apart, the more important one first", () => {
    const near = [river("Missouri River", 0, 50), river("Missouri River", 60, 70), river("Missouri River", 900, 40)];
    expect(ids(near)).toEqual(["Missouri River 60 1", "Missouri River 900 1"]);
  });
  it("leaves two different rivers side by side", () => {
    expect(ids([river("Ohio River", 0, 50), river("Wabash River", 20, 40)])).toHaveLength(2);
  });
  it("lets a name return in the same place at the next scale", () => {
    expect(ids([river("Ohio River", 0, 50, 1, 2), river("Ohio River", 10, 40, 2, 4)])).toHaveLength(2);
  });
});
