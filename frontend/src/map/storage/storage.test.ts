import { afterEach, describe, expect, it, vi } from "vitest";
import type { Schema } from "../../api/client";
import { withUnit } from "../../ui/format";
import { MapCamera } from "../engine/camera";
import { GROUP_TEXTS, groupKm } from "../engine/detail";
import { project } from "../engine/geo";
import { shared } from "../engine/shading";
import type { Frame, Hit } from "../engine/types";
import { loadStates, stateAt } from "../flat/shapes";
import { REGIONS, within } from "../flat/regions";
import { Inputs, type ScenarioImpact } from "../inputs";
import { Kit, type Form } from "../miniatures/kit";
import type { SceneContext } from "../scene";
import { corridorOf } from "../movement/corridors";
import { readData, serveData } from "../sites/disk";
import { boardFor, idsOn, WINDOWS } from "./board.fixture";
import { changesOf, impactText } from "./impact";
import { read, reportedWeek, textOf } from "./levels";
import { LIQUIDS, liquidOf } from "./liquids";
import { stockGroup, TANK } from "./model";
import { STANDS } from "./stands";
import answers from "./stocks.fixture.json";
import { StorageLayer } from "./storage";

type Product = "DISTILLATE" | "CRUDE";
const PRODUCTS: Product[] = ["DISTILLATE", "CRUDE"];
const gaugesOf = (product: Product) => answers[product].gauges as unknown as Schema<"Gauges">;
const historyOf = (product: Product) => answers[product].playback as unknown as Schema<"Playback">;

/** The layer itself, without a screen. */
function stage(change: Parameters<Inputs["set"]>[0]) {
  const inputs = new Inputs(), camera = new MapCamera(), lit: (string | null)[] = [], heard: ((hit: Hit | null) => void)[] = [];
  const ground = () => ({ z0: 1, z1: 2 }), engine = { camera, ground, invalidate() {}, get: (id: string) => (id === "regions" ? { point: (code: string | null) => lit.push(code) } : undefined), on: (_: string, run: (hit: Hit | null) => void) => { heard.push(run); return () => {}; } };
  camera.resize(1920, 1080);
  camera.jump({ x: 0, y: 1500, scale: 0.36, bearing: 0, pitch: 38 });
  const layer = new StorageLayer({ engine, inputs, world: { ground } } as unknown as SceneContext);
  const frame = { time: 0, dt: 0, view: camera.view, camera, scale: 0.36, bounds: [-9e3, -9e3, 9e3, 9e3], detail: 0, mode: "hex", mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0 }, shown: () => 1, quality: "high", animate: false, moving: false } as unknown as Frame;
  const set = (next: typeof change) => { inputs.set(next); layer.update(frame); };
  set(change);
  const order = () => layer.list(frame).map(({ hit }) => hit.id);
  return {
    layer, frame, set, engine,
    /** Move the pointer onto something. */
    hover: (hit: Hit | null) => heard.forEach((run) => run(hit)),
    /** Regions whose border was lit, one after the other. */
    lit,
    /** What the graphics chip gets for one tank: level, average and the level without the scenario. */
    drawn(id: string) {
      const { array } = layer["contents"].object.geometry.getAttribute("aLevel"), i = layer["tanks"].findIndex((t) => t.reading.id === id);
      return [...array.slice(i * 4, i * 4 + 3)] as [number, number, number];
    },
    text: (id: string) => { const { text, detail } = layer.labels(frame).find((l) => l.id === id)!; return { text, detail }; },
    fact: (id: string, name: string) => layer.card({ id })!.rows.find((r) => plain(r.name).startsWith(name)),
    order,
  };
}
const NONE = -99, plain = (text: string | undefined) => (text ?? "").replace(/\u00a0/g, " ");
afterEach(() => { vi.unstubAllGlobals(); });

describe("levels", () => {
  it("stand at the value of the API at ten points of the range, with its lowest and its highest week", () => {
    for (const product of PRODUCTS) {
      const data = historyOf(product), { region } = answers[product], stocks = data.stocks.find((s) => s.id === region)!, map = stage({ playback: { data, week: 0 } });
      const places = data.dates.map((_, week) => {
        map.set({ playback: { data, week } });
        const [level] = map.drawn(region), value = stocks.values[week]!;
        expect(level).toBeCloseTo(stocks.fill[week]!, 6);
        expect(level).toBeCloseTo((value - stocks.low!) / (stocks.high! - stocks.low!), 3);
        return level;
      });
      expect(places.length).toBeGreaterThanOrEqual(10);
      expect(Math.min(...places)).toBe(0);
      expect(Math.max(...places)).toBe(1);
    }
  });

  it("follow the API for today's stocks and their average in every region", () => {
    for (const product of PRODUCTS) {
      const gauges = gaugesOf(product), map = stage({ gauges });
      for (const g of gauges.gauges) {
        const [level, average] = map.drawn(g.id);
        expect(level).toBeCloseTo(g.fill!, 6);
        expect(average).toBeCloseTo(g.average_fill!, 6);
      }
    }
  });

  it("draw no level where nothing is reported, and never a zero", () => {
    const gauges = gaugesOf("DISTILLATE"), map = stage({ gauges: { ...gauges, gauges: gauges.gauges.map((g) => (g.id === "P4" ? { ...g, stock: null, fill: null } : g)) } as Schema<"Gauges"> });
    expect(map.drawn("P4")[0]).toBe(NONE);
    expect(map.text("P4").text).toMatch(/\nno data$/);
    expect(map.fact("P4", "Stock")!.value).toBe("no data");
    expect(map.drawn("P3")[0]).toBeGreaterThan(0);
  });
});

describe("words", () => {
  it("repeat the figure of the API: every digit on the card, and the shared rounding on the map", () => {
    for (const product of PRODUCTS) {
      const gauges = gaugesOf(product), map = stage({ gauges });
      expect(map.order().sort()).toEqual(gauges.gauges.map((g) => g.id).sort());
      for (const { id, stock } of gauges.gauges) {
        expect(Number(map.fact(id, "Stock")!.value.replace(/[^\d.]/g, ""))).toBe(stock!.value);
        expect(map.text(id).text.split("\n")[1]).toBe(withUnit(stock!.value, "MMbbl"));
        expect(plain(map.text(id).detail)).toBe(`${stock!.deviation_pct! < 0 ? "\u2193" : "\u2191"} ${Math.abs(stock!.deviation_pct!).toFixed(1)}% vs 5-yr avg`);
        expect(map.layer.card({ id })!.period).toMatch(/18 Dec 2026/);
      }
    }
  });

  it("say how long the stocks last, and that a part of the East Coast shows the days of all of it", () => {
    const map = stage({ gauges: gaugesOf("DISTILLATE") }), row = (id: string, name: string) => { const { value, detail } = map.fact(id, name)!; return [value, detail].map(plain); };
    expect(row("P3", "Days of cover, all outflow")).toEqual([
      "13.9 days", "How long stocks would last if exports and shipments to other regions went on as well as local use, with no new supply. The average for the same week is 14.1 days. BARREL estimates it.",
    ]);
    expect(row("P1B", "Days of cover, all outflow, all of PADD 1")[0]).toBe("23.2 days");
    map.set({ gauges: gaugesOf("CRUDE") });
    expect(row("P3", "Days of supply")).toEqual(["24.7 days", "How long stocks would last at local use alone, with no new supply. The average for the same week is 26.2 days."]);
    expect(map.fact("CUSHING", "Days")).toBeUndefined();
  });

  it("belong to a reported week while the level glides on to the next", () => {
    const data = historyOf("DISTILLATE"), stocks = data.stocks.find((s) => s.id === "P1B")!, map = stage({ playback: { data, week: 3 } }), before = map.text("P1B");
    for (const part of [0.25, 0.5, 0.99]) {
      map.set({ playback: { data, week: 3 + part } });
      const [a, b] = [stocks.fill[3]!, stocks.fill[4]!];
      expect(map.drawn("P1B")[0]).toBeCloseTo(a + (b - a) * part, 6);
      expect(map.text("P1B")).toEqual(before);
      expect(map.layer.card({ id: "P1B" })!.ref).toBe(`series:${stocks.key}@${data.dates[3]}`);
    }
    map.set({ playback: { data, week: 4 } });
    expect(map.text("P1B").text).toContain(withUnit(stocks.values[4]!, "MMbbl"));
    expect(map.text("P1B").text).not.toBe(before.text);
    // The clock counts in small steps and may stop just short of a whole week.
    expect([3 - 1e-9, 2.999, data.dates.length + 4, -2].map((w) => reportedWeek(w, data.dates.length))).toEqual([3, 2, data.dates.length - 1, 0]);
  });

  it("leave a gap in the history empty, whatever its neighbours say", () => {
    const data = structuredClone(historyOf("DISTILLATE")), stocks = data.stocks.find((s) => s.id === "P3")!;
    stocks.values[2] = stocks.fill[2] = stocks.deviation_pct[2] = null;
    const at = (week: number) => read({ gauges: null, scenario: null, playback: { data, week } })!.items.find((r) => r.id === "P3")!;
    expect([at(2).value, at(2.5).level]).toEqual([null, null]);
    expect(at(1.5).level).toBe(stocks.fill[1]);
  });
});

describe("scenario", () => {
  const gauges = gaugesOf("DISTILLATE"), scenario: ScenarioImpact = {
    name: "Trial", outages: {}, movements: {}, limits: [],
    stocks: { P1: { base: 27.633, scenario: 23.078 }, P2: { base: 31.187, scenario: 31.139 }, P3: { base: 46.1, scenario: 53.28 }, P4: { base: 3.813, scenario: 3.81 }, US: { base: 120, scenario: 122 } },
  };

  it("shows both values, on the map and on the card, beside the reported one", () => {
    const map = stage({ gauges, scenario }), { low, high, stock } = gauges.gauges.find((g) => g.id === "P3")!, [level, average, baseline] = map.drawn("P3");
    expect(level).toBeCloseTo((53.28 - low!) / (high! - low!), 6);
    expect(baseline).toBeCloseTo((46.1 - low!) / (high! - low!), 6);
    expect(average).toBe(NONE);
    expect(plain(map.text("P3").text)).toMatch(/\n53\.28 MMbbl$/);
    // The reported stock stays in view under the two figures of the model.
    expect(plain(map.text("P3").detail)).toBe("Scenario: \u2191 7.18 from 46.10\nReported 44.8 on 18 Dec");
    expect(plain(map.text("P4").detail)).toBe("Scenario: no change from 3.81\nReported 3.61 on 18 Dec");
    // A region without a result says what its figure is. An arrow for its gap to the average would pass for an effect of the scenario.
    expect([map.text("P1B").text, map.text("P1B").detail].map(plain)).toEqual([expect.stringMatching(/\n12\.7 MMbbl$/), "Reported on 18 Dec"]);
    expect(plain(stage({ gauges, scenario: { ...scenario, stocks: {} } }).text("P1B").detail)).toBe("\u2193 27.5% vs 5-yr avg");
    const names = map.layer.card({ id: "P3" })!;
    expect([names.evidence, names.source]).toEqual(["estimated", "EIA, Weekly Petroleum Status Report; BARREL scenario model"]);
    expect(names.note).toMatch(/stand for the same day/);
    map.set({ scenario: { ...scenario, day: "2027-04-17" } });
    const { note, period, rows } = map.layer.card({ id: "P3" })!;
    expect(note).toMatch(/^Both model figures stand for 17 Apr 2027\. They are not observations\./);
    expect([period, rows[0]!.detail]).toEqual(["17 Apr 2027", "Week to 18 Dec 2026"]); // Two dates on one card, each with its own figures.
    expect(names.rows.slice(0, 3).map((r) => plain(r.value))).toEqual([`${stock!.value} MMbbl`, "46.100 MMbbl", "53.280 MMbbl"]);
    // A region that the scenario does not name keeps its reported figure and its average.
    expect(map.drawn("P1B")).toEqual([expect.closeTo(0.1275, 3), expect.closeTo(0.2729, 3), NONE]);
    expect(map.layer.card({ id: "P1B" })!.evidence).toBe("observed");
  });

  it("writes figures that add up, also where a region hardly changes", () => {
    const words = (base: number, value: number) => { const { main, by } = impactText({ base, value }, "MMbbl"); return [main, by].map(plain); };
    expect(words(28.36, 28.41)).toEqual(["28.41 MMbbl", "\u2191 0.05 from 28.36"]); // Not "28.4, up 0.05 from 28.4".
    expect(words(27.633, 23.078)).toEqual(["23.08 MMbbl", "\u2193 4.56 from 27.63"]);
    expect(words(255.64, 243.21)).toEqual(["243.2 MMbbl", "\u2193 12.4 from 255.6"]);
    expect(words(3.813, 3.81)).toEqual(["3.81 MMbbl", "no change from 3.81"]);
  });

  it("warns only where stocks clearly fall, with the largest loss first, and leaves out the total of the country", () => {
    expect(changesOf(scenario).map(({ id, isWarned }) => [id, isWarned])).toEqual([["P1", true], ["P2", false], ["P4", false], ["P3", false]]);
    expect(changesOf(null)).toEqual([]);
  });

  it("gives way to history while time plays", () => {
    const data = historyOf("DISTILLATE");
    expect(read({ gauges, scenario, playback: { data, week: 1 } })!.items.every((r) => r.scenario === null)).toBe(true);
  });
});

describe("tanks", () => {
  it("stand inside their own region, by the true shape of the states", async () => {
    serveData();
    const states = await loadStates();
    for (const [id, { at, isRegion }] of Object.entries(STANDS)) if (isRegion) expect(within(stateAt(states, ...at)?.region ?? "", id), id).toBe(true);
    expect(stateAt(states, ...STANDS.CUSHING!.at)?.code).toBe("OK");
    // Close to Cushing its real tank farms need the ground, so its tank stands about 30 km from them with a line to the town.
    const [town] = STANDS.CUSHING!.sites!, hub = project(-96.767, 35.985);
    expect(town).toEqual(hub);
    expect(Math.hypot(STANDS.CUSHING!.at[0] - hub[0], STANDS.CUSHING!.at[1] - hub[1])).toBeLessThan(35);
    // The Reserve stands inland of its four sites. The lines lead to the places in the file.
    expect(stateAt(states, ...STANDS.SPR!.at)?.code).toBe("LA");
    const file = readData<{ features: { geometry: { coordinates: [number, number] } }[] }>("geo/infra/spr_sites.geojson");
    if (!file) return;
    const real = file.features.map(({ geometry: { coordinates } }) => project(...coordinates));
    for (const [x, y] of STANDS.SPR!.sites!) expect(Math.min(...real.map((p) => Math.hypot(p[0] - x, p[1] - y)))).toBeLessThan(3);
  });

  it("leaves the refineries round Cushing in sight at medium scales", () => {
    const camera = new MapCamera(), [x, y] = STANDS.CUSHING!.at;
    camera.resize(1920, 1080);
    for (const scale of [1.25, 2.4, 3.3, 5]) {
      camera.jump({ x, y, scale, bearing: 0, pitch: 40 });
      // The wall, and half a refinery of the usual size beside it.
      const half = (groupKm(scale) / 2) * scale, foot = camera.screenOf(x, y, 0), roof = foot.y - half * (Math.sin(0.7) * TANK.rim + Math.cos(0.7) * TANK.outer);
      for (const [name, lon, lat] of [["Ponca City", -97.09, 36.69], ["Tulsa", -96.02, 36.13]] as const) {
        const at = camera.screenOf(...project(lon, lat), 0);
        expect(Math.abs(at.x - foot.x) > half * TANK.outer + 8 || at.y < roof, `${name} at ${scale}`).toBe(true);
      }
    }
  });

  it("leave the pipelines from the Gulf Coast to the East Coast in sight at the home view", () => {
    const camera = new MapCamera(), path = corridorOf("P3", "P1", "pipeline", "DISTILLATE").legs.flatMap(({ points }) => points);
    for (const [width, height] of [[1256, 758], [1736, 938]] as const) {
      camera.resize(width, height);
      camera.jump(camera.home());
      const { scale, pitch } = camera.view, tilt = (pitch * Math.PI) / 180, half = (groupKm(scale) / 2) * scale;
      for (const id of ["P1", "P1C"]) {
        const [x, y] = STANDS[id]!.at, foot = camera.screenOf(x, y, 0), roof = foot.y - half * (Math.sin(tilt) * TANK.rim + Math.cos(tilt) * TANK.outer), near = foot.y + half * Math.cos(tilt) * TANK.outer;
        const hidden = path.map(([px, py]) => camera.screenOf(px, py, 0)).filter((p) => Math.abs(p.x - foot.x) < half * TANK.outer + 2 && p.y > roof - 2 && p.y < near + 2);
        // On a laptop the tanks are larger against the land. There a tip of one may touch the way, and no more.
        expect(hidden.length / path.length, `${id} on ${width} by ${height}`).toBeLessThanOrEqual(width < 1500 ? 0.02 : 0);
      }
    }
  });

  it("write the Lower Atlantic on the sea side of those pipelines, on a laptop and on a large screen", () => {
    // The whole window at 1440 by 900 and at 1920 by 1080, beside the menu and with the legend. On the other side the text would lie on the largest ribbon of the map.
    for (const [width, height] of [[1256, 832], [1736, 1012]] as const) {
      const { layer, frame } = stage({ gauges: gaugesOf("DISTILLATE") }), { camera } = frame;
      camera.resize(width, height);
      camera.padding = { ...WINDOWS[0][2] };
      camera.jump(camera.home());
      Object.assign(frame, { scale: camera.view.scale });
      layer.update(frame);
      expect(layer.labels(frame).find(({ id }) => id === "P1C")?.align, `${width} by ${height}`).toBe("left"); // It begins at the right of its tank.
    }
  });

  it("keep clear of each other in every product", () => {
    // 86 pixels wide at the home view is 240 km on the ground.
    const near = (ids: string[]) => ids.flatMap((a, i) => ids.slice(i + 1).map((b) => Math.hypot(STANDS[a]!.at[0] - STANDS[b]!.at[0], STANDS[a]!.at[1] - STANDS[b]!.at[1])));
    for (const product of PRODUCTS) expect(Math.min(...near(gaugesOf(product).gauges.map((g) => g.id)))).toBeGreaterThan(300);
  });

  it("carry their texts on the side chosen by eye, and on the other side where a small window needs that", () => {
    const map = stage({ gauges: gaugesOf("CRUDE") }), sides = () => Object.fromEntries(map.layer.labels(map.frame).map(({ id, align }) => [id, align === "left" ? "right" : "left"]));
    const usual = Object.fromEntries(gaugesOf("CRUDE").gauges.map(({ id }) => [id, STANDS[id]!.side])), look = (width: number, height: number) => {
      map.frame.camera.resize(width, height);
      const home = map.frame.camera.home();
      map.frame.camera.jump(home);
      Object.assign(map.frame, { scale: home.scale });
      map.layer.update(map.frame);
    };
    look(1920, 1080);
    expect(sides()).toEqual(usual);
    look(900, 560);
    const now = sides();
    expect(now.P1).toBe("left"); // To the right of it the window ends.
    // While the map moves nothing changes sides.
    look(1920, 1080);
    Object.assign(map.frame, { moving: true });
    expect(sides()).toEqual(now);
    Object.assign(map.frame, { moving: false });
    expect(sides()).toEqual(usual);
  });

  it("are all written by the label board, on a screen of 1280 by 720 pixels and where the map is only a part of the screen", async () => {
    const usual = shared.uRelief.value;
    shared.uRelief.value = 1;
    const missing: string[] = [];
    for (const [width, height, padding] of WINDOWS) for (const product of PRODUCTS) {
      const { layer, frame, engine } = stage({ gauges: gaugesOf(product) }), { camera } = frame, board = await boardFor(engine);
      camera.resize(width, height);
      camera.padding = { ...padding };
      camera.jump(camera.home());
      Object.assign(frame, { scale: camera.view.scale });
      layer.update(frame);
      const written = idsOn(board, frame, [layer]);
      missing.push(...gaugesOf(product).gauges.filter(({ id }) => !written.includes(id)).map(({ id }) => `${id}, ${product} on ${width} by ${height}`));
    }
    shared.uRelief.value = usual;
    expect(missing).toEqual([]);
  });

  it("stand as large figures on the plates of Fundamentals, and answer there to the pointer", async () => {
    const { layer, frame, engine } = stage({ gauges: gaugesOf("DISTILLATE") }), board = await boardFor(engine);
    Object.assign(frame, { mix: { hex: 0, terminal: 0, fundamentals: 1, flows: 0 }, mode: "fundamentals" });
    layer.update(frame);
    const labels = layer.labels(frame), of = (id: string) => labels.find((l) => l.id === id)!;
    expect(labels.every(({ kind }) => kind === "figure")).toBe(true);
    // The smallest regions cannot hold a large figure from afar: it stands beside them, where the measures write theirs.
    expect([of("P1B").leader, [of("P1B").x, of("P1B").y], of("P2").leader]).toEqual([REGIONS.P1B.at, REGIONS.P1B.aside, undefined]);
    expect(idsOn(board, frame, [layer])).toEqual(["P1A", "P1B", "P1C", "P2", "P3", "P4", "P5"]);
    const { x0, y0, x1, y1 } = board.boxOf("storage", "P2")!;
    expect(layer.pick((x0 + x1) / 2, (y0 + y1) / 2, frame)).toMatchObject({ kind: "storage", id: "P2" });
    expect(layer.pick(x1 + 40, y1 + 40, frame)).toBeNull();
    // The mark of a small refinery beside its middle does not push a figure off its place.
    const dot = { id: "dot", kind: "asset", text: "", x: of("P3").x, y: of("P3").y, covers: [5, 5, 5], priority: 610 } as const, marks = { id: "marks", update() {}, dispose() {}, labels: () => [dot] };
    const again = await boardFor(engine);
    idsOn(again, frame, [layer, marks]);
    expect(again.boxOf("storage", "P3")).toEqual(board.boxOf("storage", "P3"));
    // Whoever reads the list instead of the picture gets the same figures.
    expect(layer.list(frame).map(({ name, size }) => `${name}: ${plain(size)}`)).toContain("Stocks, PADD 2 Midwest: 27.2 MMbbl, \u2191 0.8% vs 5-yr avg");
  });

  it("say less on a small map, but always the region, the stock with its unit and the deviation", () => {
    const { layer, frame } = stage({ gauges: gaugesOf("DISTILLATE") }), at = (scale: number) => { Object.assign(frame, { scale }); const { text, detail } = layer.labels(frame).find((l) => l.id === "P1B")!; return [text, detail].map(plain); };
    expect(at(GROUP_TEXTS.whole)).toEqual(["PADD 1B  Central Atlantic\n12.7 MMbbl", "\u2193 27.5% vs 5-yr avg"]);
    expect(at(GROUP_TEXTS.short)).toEqual(["PADD 1B\n12.7 MMbbl", "\u2193 27.5% vs avg"]);
    expect(at(0.1)).toEqual(["12.7 MMbbl", "PADD 1B \u2193 27.5%"]);
  });

  it("name a reported stock beside the results of a scenario at every size of the map", () => {
    const scenario = { name: "Trial", outages: {}, movements: {}, limits: [], stocks: { P1: { base: 28, scenario: 27 } } }, reading = read({ gauges: gaugesOf("DISTILLATE"), playback: null, scenario })!.items.find((r) => r.id === "P1B")!;
    expect((["whole", "short", "tiny"] as const).map((form) => textOf(reading, "MMbbl", form).second)).toEqual(["Reported on 18 Dec", "Reported", "now"]);
  });

  it("shrink with a small country, so that they stay as far apart", () => {
    expect(groupKm(0.36) * 0.36).toBeCloseTo(86, 6);
    expect(groupKm(0.1)).toBe(groupKm(0.2));
  });

  it("light the border of their region under the pointer, and so does the figure of a scenario", () => {
    const map = stage({ gauges: gaugesOf("DISTILLATE") }), on = (layer: string, kind: Hit["kind"], id: string) => map.hover({ layer, kind, id, x: 0, y: 0, distance: 0 });
    on("storage", "storage", "P1B");
    on("scenario", "storage", "P1");
    on("refineries", "refinery", "P3");
    expect(map.lit).toEqual(["P1B", "P1", null]);
  });

  it("stay inside the drawing budget", () => {
    const counts = ([0, 1, 2] as Form[]).map((form) => { const kit = new Kit(form); stockGroup.build(kit); return kit.triangles; });
    // Twelve tanks at once, each drawn once more for its shadow, and what is in them.
    const inside = stage({ gauges: gaugesOf("CRUDE") }).layer["contents"].object.geometry.index!.count / 3;
    expect(12 * (2 * counts[0]! + inside)).toBeLessThan(60_000);
    expect(counts[1]!).toBeLessThanOrEqual(700);
    expect(counts[2]!).toBeLessThanOrEqual(160);
  });

  it("hold the colours of the design system", async () => {
    const node = "node:fs", { readFileSync } = (await import(/* @vite-ignore */ node)) as { readFileSync(path: string, coding: string): string }, css = readFileSync("src/styles/tokens.css", "utf8");
    for (const [token, colour] of Object.entries(LIQUIDS)) expect(css, token).toMatch(new RegExp(`${token}:\\s*${colour}`, "i"));
    expect(new Set(["DISTILLATE", "GASOLINE", "JET", "CRUDE"].map(liquidOf)).size).toBe(4);
  });
});
