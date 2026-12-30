import { Mesh, type InstancedBufferGeometry, type Object3D } from "three";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { MapCamera } from "../engine/camera";
import { appear, FROM, refineryKm, unitKm } from "../engine/detail";
import type { MapEngine } from "../engine/engine";
import { project } from "../engine/geo";
import { LabelCanvas } from "../engine/labels";
import { PLACES, viewOf, type PlaceId } from "../engine/places";
import { shared } from "../engine/shading";
import type { Frame, MapMode } from "../engine/types";
import { loadWorld, type Level, type World } from "../engine/world";
import { Inputs, type MapInputs } from "../inputs";
import { Kit, type Form } from "../miniatures/kit";
import { plant } from "../miniatures/plant";
import { serveData } from "../sites/disk";
import { AREAS, centreOf, centresOf, isCentre, shortNames, type Refinery } from "./centres";
import { fullPlan, smallPlan } from "./district";
import { Fleet } from "./fleet";
import { fall, seen } from "./glow";
import { RefineryLayer } from "./layer";
import { CLOSE } from "./layout";
import { lampsFor, partLight, runsOf } from "./light";
import fixture from "./plants.fixture.json";
import { openOf, reportsAt, stillShare, type Reports } from "./reports";
import { BASE_DEEP, skyline } from "./skyline";
import { Stands, type Spot } from "./stands";
import { capacityLine, capacityOf, cardOf, troubleLine, UNITS } from "./words";

const plants = fixture.refineries as unknown as Refinery[], total = fixture.total_bcd;
let world: World, stands: Stands;
beforeAll(async () => {
  serveData();
  world = await loadWorld();
  stands = new Stands(plants, world);
}, 60_000);

/** One picture of the engine, as a layer sees it. */
function frameOf(camera: MapCamera, mode: MapMode, moving = false): Frame {
  const { scale, x, y } = camera.view, detail = scale > 0.95 ? 1 : 0, { z0, z1 } = world.ground(x, y);
  shared.uRelief.value = mode === "hex" ? 1 : 0;
  shared.uDetail.value = detail;
  camera.lift((z0 + (z1 - z0) * detail) * shared.uRelief.value, 1e9);
  const mix = { hex: 0, terminal: 0, fundamentals: 0, flows: 0, [mode]: 1 };
  return { time: 0, dt: 0.016, view: camera.view, camera, scale, bounds: camera.bounds(80 + 60 / scale), detail, mode, mix, shown: () => 1, quality: "high", animate: false, moving } as unknown as Frame;
}
/** An engine without a picture. */
const still = () => ({ on: () => () => {}, invalidate() {}, get: () => undefined, ground: world.ground.bind(world) }) as unknown as MapEngine;

/** Everything on the map at a scale, with half its footprint in km. */
const placed = (at: Stands, scale: number) =>
  at.things.map((t, i) => ({ id: t.id, ...at.at(i, scale) })).filter((s) => s.size > 0).map((s) => ({ ...s, half: (at.things.find((t) => t.id === s.id)!.full * s.grown * refineryKm(scale)) / 2 }));

describe("refining centres", () => {
  it("hold every plant exactly once", () => {
    const members = centresOf(plants).flatMap((c) => c.members.map((m) => m.id));
    expect(members).toHaveLength(plants.length);
    expect(new Set(members).size).toBe(plants.length);
  });

  it("add up to the total of the report", () => {
    const centres = centresOf(plants);
    expect(centres.reduce((sum, c) => sum + c.capacity, 0)).toBe(total);
    expect(plants.reduce((sum, p) => sum + p.capacity_bcd, 0)).toBe(total);
  });

  it("have a name a trader would use, and a plant alone keeps its own", () => {
    const centres = centresOf(plants), named = new Set(AREAS.map((a) => a.name));
    expect(centres.slice(0, 5).map((c) => c.name)).toEqual(["Houston and Texas City", "Beaumont and Port Arthur", "New Orleans", "Corpus Christi", "Los Angeles"]);
    for (const c of centres) {
      expect(isCentre(c.id)).toBe(c.members.length > 1);
      expect(named.has(c.name)).toBe(c.members.length > 1);
    }
    // No area is empty: each one names a place that exists in the report.
    expect(centres.filter((c) => isCentre(c.id))).toHaveLength(AREAS.length);
  });

  it("tell the stage where to fly", () => {
    const houston = centreOf(plants, "centre:houston")!, [x0, y0, x1, y1] = houston.box;
    expect(houston.members[0]!.capacity_bcd).toBe(Math.max(...houston.members.map((m) => m.capacity_bcd)));
    for (const m of houston.members) {
      const [x, y] = project(m.lon, m.lat);
      expect(x > x0 && x < x1 && y > y0 && y < y1).toBe(true);
    }
    expect(centreOf(plants, "centre:nowhere")).toBeNull();
  });
});

describe("places", () => {
  it("leave no miniature inside another", () => {
    // Centres open between 0.52 and 1.05: things come and go there, and a touch of a few hundredths is not visible.
    for (const [scale, spare] of [[0.2, 0.02], [0.27, 0.02], [0.36, 0.02], [0.48, 0.02], [0.6, 0.15], [0.75, 0.1], [0.9, 0.1], [1.25, 0.02], [3, 0.02], [11, 0.02], [42, 0.02]] as const) {
      const all = placed(stands, scale), half = refineryKm(scale) / 2;
      let worst = 0, pair = "";
      for (let i = 0; i < all.length; i++) for (let j = 0; j < i; j++) {
        const a = all[i]!, b = all[j]!, inside = ((a.half + b.half) * CLOSE - Math.hypot(a.x - b.x, a.y - b.y)) / half;
        if (inside > worst) { worst = inside; pair = `${a.id} and ${b.id}`; }
      }
      expect(worst, `scale ${scale}: ${pair}`).toBeLessThan(spare);
    }
  });

  it("are the same every time", () => {
    const again = new Stands(plants, world), read = (s: Stands) => [0.27, 0.6, 1.25, 6].flatMap((scale) => s.things.map((_, i): Spot => ({ ...s.at(i, scale) })));
    expect(read(again)).toEqual(read(stands));
    for (const { id, members } of stands.things) {
      expect(smallPlan(id, members)).toEqual(smallPlan(id, members));
      expect(fullPlan(members)).toEqual(fullPlan(members));
    }
  });

  it("come home as the map comes close, without a jump on the way", () => {
    let before = stands.things.map((_, i) => ({ ...stands.at(i, 0.12) })), last = 0.12;
    for (let scale = 0.12; scale < 42; scale *= 1.02) {
      stands.things.forEach((t, i) => {
        const now = stands.at(i, scale), was = before[i]!;
        // Pixels that the shift moves in one small step of the wheel.
        if (now.size && was.size) expect(Math.hypot(now.dx * scale - was.dx * last, now.dy * scale - was.dy * last), `${t.id} at ${scale.toFixed(2)}`).toBeLessThan(14);
        before[i] = { ...now };
      });
      last = scale;
    }
  });

  it("show a selected plant beside its closed centre", () => {
    const own = new Stands(plants, world), i = own.things.findIndex((t) => t.id === "baytown-tx");
    expect(own.at(i, 0.27).size).toBe(0);
    own.choose(i);
    expect(own.ease(i, 1)).toBe(false);
    const all = placed(own, 0.27), plant = all.find((s) => s.id === "baytown-tx")!;
    for (const other of all) if (other !== plant) expect(Math.hypot(other.x - plant.x, other.y - plant.y), other.id).toBeGreaterThan((other.half + plant.half) * CLOSE * 0.97);
    own.ease(-1, 1);
    expect(own.at(i, 0.27).size).toBe(0);
  });

  it("lie on land in the state of the report", () => {
    const { coarse, fine, manifest } = world, stateAt = (level: Level, x: number, y: number) => {
      const i = level.at(x, y);
      return i < 0 ? "outside" : level.isWater(i) ? "water" : manifest.states[level.state[i]!]!;
    };
    let abroad = 0;
    for (const p of plants) {
      const [x, y] = project(p.lon, p.lat), large = stateAt(coarse, x, y);
      expect(stateAt(fine, x, y), p.id).toBe(p.state);
      expect(["water", "outside"], p.id).not.toContain(large);
      if (large !== p.state) abroad++;
    }
    // A large hexagon is 42 km wide and belongs to the state with most of it. Whiting, Bayway and a few others stand right at a border.
    expect(abroad).toBeLessThanOrEqual(8);
  });
});

describe("models for small pictures", () => {
  for (const [id, model] of Object.entries(skyline)) it(`${id} stays small and inside its circle`, () => {
    ([0, 1, 2] as Form[]).forEach((form, k) => {
      const kit = new Kit(form);
      model.build(kit);
      let reach = 0, low = 0;
      for (let i = 0; i < kit.position.length; i += 3) {
        const [x, y, z] = kit.position.slice(i, i + 3) as [number, number, number];
        expect(Number.isFinite(x + y + z)).toBe(true);
        reach = Math.max(reach, Math.hypot(x, y));
        low = Math.min(low, z);
      }
      expect(kit.triangles, `${id} form ${form}`).toBeLessThanOrEqual([1700, 640, 150][k]!);
      expect(reach).toBeLessThanOrEqual(1.02);
      expect(low).toBeGreaterThanOrEqual(id === "skyBase" ? -BASE_DEEP - 0.001 : -0.02);
    });
  });
});

describe("plans", () => {
  it("draw the units that a plant reports and no others", () => {
    const kinds: Record<string, readonly string[]> = { crude: ["crude"], vacuum: ["vacuum", "visbreaking"], coking: ["coking"], catalytic_cracking: ["catalytic_cracking"],
      desulfurization: ["desulfurization", "hydrocracking", "reforming", "lubricants"], alkylation: ["alkylation", "isomerization", "aromatics"] };
    for (const { id, members } of stands.things) {
      const reported = new Set(UNITS.map((u) => u.id).filter((unit) => members.some((m) => capacityOf(m, unit) !== null)));
      const { small, turn } = smallPlan(id, members), full = fullPlan(members);
      for (const { unit } of small) if (unit) expect(kinds[unit]!.some((u) => reported.has(u)), `${id} shows ${unit} from far away`).toBe(true);
      // Close up nothing is missing either.
      const drawn = new Set(full.flatMap(({ unit }) => unit ?? []));
      if (members.length > 1) continue;
      expect([...drawn].sort(), id).toEqual([...reported].sort());
      // Both pictures stand the same way round, or the plant would jump where they change places.
      expect(turn, id).toBeCloseTo(plant(members[0]!).turn, 12);
    }
  });
});

describe("the change from the small picture to the full plan", () => {
  const membersOf = (id: string) => stands.things.find((t) => t.id === id)!.members;
  const finish = (steps: Generator<void, void>) => { let n = 0; while (!steps.next().done) n++; return n; };

  it("is over for every plant, large or small, when the units get their names", () => {
    expect(appear(FROM.unitNames, FROM.fullPlans)).toBeGreaterThan(0.95);
    // The standard view of Chicago still shows small pictures, so no plant there stands half open.
    expect(appear(7, FROM.fullPlans)).toBeLessThan(0.004);
  });

  it("keeps the name of a unit on top of its block", () => {
    const fleet = new Fleet([smallPlan("baytown-tx", membersOf("baytown-tx"))]), full = fullPlan(membersOf("baytown-tx")), scale = 11, half = unitKm(scale) / 2, land = { z0: 0, z1: 0 };
    fleet.place(0, 100, 200, land, 1.4, scale);
    expect(fleet.topOf(0, "crude", scale)).toBeNull(); // The full plan comes later, in many small steps.
    expect(finish(fleet.complete([full]))).toBeGreaterThan(10);
    fleet.place(0, 100, 200, land, 1.4, scale);
    for (const { unit } of full) if (unit) {
      const top = fleet.topOf(0, unit, scale)!;
      expect(Math.hypot(top.x - 100, top.y - 200), unit).toBeLessThan(1.4 * half);
      expect(top.z, unit).toBeGreaterThan(0);
    }
    expect(fleet.topOf(0, "a unit that nobody reports", scale)).toBeNull();
    fleet.dispose();
  });
});

describe("light", () => {
  it("leaves idle blocks dark, and all of an idle plant", () => {
    const plant = (capacity: number, idle: number) => ({ capacity, members: [{ ...plants[0]!, capacity_bcd: capacity, idle_bcd: idle }] });
    const share = (capacity: number, idle: number) => { const light = partLight(stillShare(plant(capacity, idle), new Map()), 4); return Array.from({ length: 4 }, () => light({ model: "crude", unit: "crude", x: 0, y: 0, size: 1 })); };
    expect(share(400000, 0)).toEqual([1, 1, 1, 1]);
    expect(share(400000, 400000).every((v) => v === 0)).toBe(true);
    const half = share(400000, 200000);
    expect(half.reduce((a, b) => a + b, 0)).toBeCloseTo(2, 5);
  });

  it("ends on the land where nobody can see it any more", () => {
    for (const strength of [2, 1, 0.5, 0.2, 0.05, 0.01]) expect(strength * fall(seen(strength))).toBeLessThan(0.004);
    expect(seen(0.5) ** 2).toBeLessThan(0.72);
  });

  it("follows the utilization of the region, and says nothing where there is no figure", () => {
    expect(lampsFor({ percent: null, week: null })).toBeGreaterThan(0.4);
    expect(lampsFor({ percent: 96, week: "2026-01-02" })).toBeGreaterThan(lampsFor({ percent: 70, week: "2026-01-02" }));
    expect(runsOf("P3", null, null).percent).toBeNull();
    expect(runsOf("P3", { P3: 91.2 }, null).percent).toBe(91.2);
  });
});

describe("public reports about single plants", () => {
  const thing = (id: string) => stands.things.find((t) => t.id === id)!, known = reportsAt(plants, null), NOTHING: Reports = new Map();
  const names = () => new Map(stands.things.map((t) => [t.id, t.name]));
  const about = (id: string) => cardOf({ thing: thing(id), names: names(), total: total - 145000, source: fixture.source, runs: { percent: 88, week: null }, reports: known, scenario: null });

  it("exist for a few plants only, and never come from EIA's label of last January", () => {
    expect([...known.keys()].sort()).toEqual(["benicia-ca", "corpus-christi-citgo-tx"]);
    expect(known.get("benicia-ca")).toMatchObject({ state: "shutdown", isClosed: true });
    expect(known.get("corpus-christi-citgo-tx")).toMatchObject({ state: "partial", isClosed: false });
  });

  it("turn a closed plant dark, and take it out of the figures of its centre", () => {
    const bay = thing("centre:san-francisco-bay"), benicia = thing("benicia-ca");
    expect(stillShare(benicia, known)).toBe(1);
    expect(stillShare(benicia, NOTHING)).toBe(0);
    expect(stillShare(bay, known)).toBeCloseTo(145000 / bay.capacity, 6);
    expect(capacityLine(bay, known)).toMatch(/^401,671\sb\/d, 2 refineries$/);
    expect(capacityLine(bay, NOTHING)).toMatch(/^546,671\sb\/d, 3 refineries$/);
    // Nobody reported how much of the other plant stands still, so its lamps follow the region like all others.
    expect(stillShare(thing("corpus-christi-citgo-tx"), known)).toBe(0);
    // Open and closed plants of all centres together hold what the list of EIA holds.
    expect(centresOf(plants).map((c) => openOf(c, known)).reduce((sum, c) => sum + c.capacity + c.closed.reduce((s, m) => s + m.capacity_bcd, 0), 0)).toBe(total);
  });

  it("stand above the name and on the card, with their source", () => {
    expect(troubleLine(known.get("corpus-christi-citgo-tx")!)).toBe("Partly shut, 28 Dec 2026");
    expect(troubleLine(known.get("benicia-ca")!)).toBe("Closed by Nov 2026");
    expect(troubleLine({ ...known.get("benicia-ca")!, month: "2026-04" })).toBe("Closed Apr 2026");
    expect(troubleLine({ ...known.get("benicia-ca")!, isClosed: false, state: "normal" })).toBeNull();
    const citgo = about("corpus-christi-citgo-tx"), status = citgo.rows.find((r) => r.name === "Status")!;
    expect(status.value).toBe("Partly shut");
    expect(status.detail).toMatch(/power loss.*Source: SquawkNews, 28 Dec 2026$/);
    expect(citgo.link!.url).toContain("https://");
    expect(JSON.stringify(about("benicia-ca").rows)).not.toContain("brightness"); // It has no lamps that could follow the region.
    const bay = about("centre:san-francisco-bay").rows;
    expect(bay.find((r) => r.name === "Closed")!.detail).toContain("Benicia: closed by Nov 2026");
    expect(bay.map((r) => r.name)).not.toContain("Benicia");
  });

  it("leave a plant running in the years before it closed, while time plays", () => {
    const list = plants.map((p) => (p.id === "benicia-ca" ? { ...p, closed: "2026-04" } : p)), at = (date: string, all = list) => [...reportsAt(all, { week: 0, data: { dates: [date] } } as unknown as MapInputs["playback"]).keys()];
    expect(at("2019-06-07")).toEqual([]);
    expect(at("2026-04-24")).toEqual([]); // The month in which it closed still counts.
    expect(at("2026-05-01")).toEqual(["benicia-ca"]); // Today's news about the other plant says nothing about that week.
    expect(at("2026-05-01", plants)).toEqual([]); // Without the month nobody can tell.
  });
});

/** A sheet of paper that only knows how wide text is. */
function paper() {
  const face = { font: "", letterSpacing: "0px" } as Record<string, unknown>;
  const measureText = (text: string) => ({ width: text.length * Number(/([\d.]+)px/.exec(String(face.font))?.[1] ?? 12) * (String(face.font).includes("Mono") ? 0.6 : 0.485) });
  const ink = new Proxy(face, { get: (all, key) => (key === "measureText" ? measureText : key in all ? all[key as string] : () => undefined), set: (all, key, value) => { all[key as string] = value; return true; } });
  return { createElement: () => ({ getContext: () => ink, setAttribute() {}, style: {} }), fonts: { load: async () => [] } };
}

describe("the layer", () => {
  it("draws everything in its own turn, apart from the light on the land", () => {
    const inputs = new Inputs(), layer = new RefineryLayer({ engine: still(), world, inputs });
    inputs.set({ refineries: fixture as never });
    const groups: number[] = [];
    // A group inside a layer without a turn of its own is drawn first, and then the land covers it.
    layer.object.traverse((o) => { if (o !== layer.object && "isGroup" in o) groups.push(o.renderOrder); });
    expect(groups).toHaveLength(1);
    expect(groups[0]).toBeGreaterThan(0);
    layer.dispose();
  });

  it("keeps to its share of the picture in every standard view", () => {
    const inputs = new Inputs(), layer = new RefineryLayer({ engine: still(), world, inputs }), camera = new MapCamera();
    inputs.set({ refineries: fixture as never });
    camera.resize(1920, 1080);
    for (const mode of ["hex", "terminal"] as const) for (const place of ["home", ...Object.keys(PLACES)] as ("home" | PlaceId)[]) {
      camera.jump({ ...(place === "home" ? camera.home() : viewOf(place)), ...(mode === "terminal" && { pitch: 0 }) });
      layer.update(frameOf(camera, mode));
      // Shadows, light on the ground and the glow of lamps are drawn once for the miniatures of all layers, in four calls.
      let calls = 4, triangles = 0;
      const count = (o: Object3D) => {
        if (!o.visible) return;
        if (o instanceof Mesh) { const { index, instanceCount } = o.geometry as InstancedBufferGeometry; calls++; triangles += (index!.count / 3) * instanceCount; }
        o.children.forEach(count);
      };
      count(layer.object);
      expect(calls, `draw calls, ${place} in ${mode}`).toBeLessThanOrEqual(40);
      expect(triangles, `triangles, ${place} in ${mode}`).toBeLessThanOrEqual(380_000);
    }
    layer.dispose();
  });

  it("names the units of a small plant only while it is selected, or close up", () => {
    const { id, lon, lat } = fixture.refineries.find((r) => r.id === "laurel-mt")!, inputs = new Inputs(), layer = new RefineryLayer({ engine: still(), world, inputs }), camera = new MapCamera();
    const units = (scale: number) => {
      const [x, y] = project(lon, lat);
      camera.jump({ x, y, scale });
      layer.update(frameOf(camera, "hex"));
      return layer.labels().filter((l) => l.kind === "part").length;
    };
    camera.resize(1440, 900);
    inputs.set({ refineries: fixture as never });
    expect(units(10)).toBe(0);
    expect(units(36)).toBeGreaterThan(3);
    inputs.set({ selected: { kind: "refinery", id } });
    expect(units(10)).toBeGreaterThan(3);
    layer.dispose();
  });

  it("shows the full plan at once to somebody who flies straight down to a plant", () => {
    const inputs = new Inputs(), layer = new RefineryLayer({ engine: still(), world, inputs }), camera = new MapCamera(), look = (scale: number) => {
      const [x, y] = project(-95.022404, 29.73934);
      camera.jump({ x, y, scale });
      layer.update(frameOf(camera, "hex"));
      return layer.labels().filter((l) => l.kind === "part").map((l) => l.text);
    };
    camera.resize(1440, 900);
    inputs.set({ refineries: fixture as never });
    expect(look(3)).toEqual([]);
    expect(look(11)).toContain("Crude distillation");
    layer.dispose();
  });

  it("tells the legend about shut, partly shut and dark plants only while one is in view", () => {
    const inputs = new Inputs(), layer = new RefineryLayer({ engine: still(), world, inputs }), camera = new MapCamera(), look = (lon: number, lat: number, mode: MapMode) => {
      const [x, y] = project(lon, lat);
      camera.jump({ x, y, scale: 6, bearing: 0, pitch: mode === "hex" ? 40 : 0 });
      layer.update(frameOf(camera, mode));
      return layer.signs;
    };
    camera.resize(1440, 900);
    inputs.set({ refineries: fixture as never });
    for (const mode of ["hex", "terminal"] as const) {
      expect(look(-122.14, 38.07, mode), `Benicia in ${mode}`).toEqual({ isShut: true, isPartlyShut: false, isDark: true });
      expect(look(-97.48, 27.8, mode), `Corpus Christi in ${mode}`).toEqual({ isShut: false, isPartlyShut: true, isDark: false });
      expect(look(-90.4, 30.05, mode), `New Orleans in ${mode}`).toEqual({ isShut: false, isPartlyShut: false, isDark: false });
    }
    layer.dispose();
  });

  it("answers for every plant and every centre under the pointer, near and far", () => {
    const inputs = new Inputs(), layer = new RefineryLayer({ engine: still(), world, inputs }), camera = new MapCamera();
    inputs.set({ refineries: fixture as never });
    camera.resize(1440, 900);
    const silent: string[] = [], ask = (mode: MapMode, ids: ReadonlySet<string>) => {
      const frame = frameOf(camera, mode);
      layer.update(frame);
      for (const { hit } of layer.list(frame)) {
        if (!ids.has(hit.id)) continue;
        const { z0, z1 } = world.ground(hit.x, hit.y), at = camera.screenOf(hit.x, hit.y, (z0 + (z1 - z0) * frame.detail) * shared.uRelief.value);
        if (at.x < 0 || at.y < 0 || at.x > 1440 || at.y > 900) continue;
        // Two circles can share one spot, as at Commerce City. The smaller one lies on top, and the larger one answers beside it.
        const found = [0, 5, -5].flatMap((dx) => [0, 5, -5].map((dy) => layer.pick(at.x + dx, at.y + dy, frame))).find((h, i) => h?.id === hit.id && (i === 0 || mode === "terminal"));
        if (!found) silent.push(`${hit.id} in ${mode} at ${frame.scale.toFixed(2)}`);
        else if (!layer.card(found)?.rows.length) silent.push(`${hit.id} has no card`);
      }
    };
    for (const mode of ["hex", "terminal"] as const) {
      camera.jump(camera.home(mode === "hex" ? undefined : 0));
      ask(mode, new Set(stands.things.slice(stands.plants).map((t) => t.id)));
      for (const { id, lon, lat } of plants) {
        const [x, y] = project(lon, lat);
        camera.jump({ x, y, scale: 14, pitch: mode === "hex" ? 40 : 0 });
        ask(mode, new Set([id]));
      }
    }
    expect(silent).toEqual([]);
    layer.dispose();
  });
});

describe("names", () => {
  /** Every layer rents room for its miniatures in one shared table, so it has to give it back. */
  const open: RefineryLayer[] = [], close = () => open.splice(0).forEach((layer) => layer.dispose());
  /** A reader who goes from view to view, and drags the map by so many pixels. Gives the names on screen, with their places. */
  async function reader(outages?: Record<string, number>, [width, height] = [1920, 1080]) {
    vi.stubGlobal("document", paper());
    const engine = still(), inputs = new Inputs(), camera = new MapCamera();
    const layer = new RefineryLayer({ engine, world, inputs }), board = new LabelCanvas(engine);
    open.push(layer);
    inputs.set({ refineries: fixture as never, ...(outages && { scenario: { name: "Trial", outages, stocks: {}, movements: {}, limits: [] } }) });
    camera.resize(width, height);
    board.resize(width, height, 1);
    await new Promise((done) => setTimeout(done, 5)); // The board waits for its fonts.
    return (place: PlaceId | "home", mode: MapMode = "hex", drag = 0) => {
      const flat = mode === "hex" ? {} : { pitch: 0 }, from = place === "home" ? camera.home(mode === "hex" ? undefined : 0) : { ...viewOf(place), ...flat };
      camera.jump({ ...from, x: from.x + drag / from.scale });
      for (const moving of [true, false]) {
        const frame = frameOf(camera, mode, moving);
        layer.update(frame);
        board.draw(frame, [layer]);
      }
      const written = board.written().map(({ text, box }) => ({ text, x: box.x0, y: box.y0, wide: box.x1 - box.x0 })).sort((a, b) => (a.text < b.text ? -1 : 1));
      return { written, words: written.map(({ text }) => text), wanted: layer.labels().length };
    };
  }
  afterEach(() => { close(); vi.unstubAllGlobals(); });

  it("are complete in a view, however the reader got there", async () => {
    const straight = await reader(), around = await reader();
    for (const place of ["houston", "home", "california"] as const) around(place);
    const { words } = around("gulf");
    expect(words).toEqual(straight("gulf").words);
    expect(words).toContain("Motiva Port Arthur"); // The largest refinery of the country is never the one without a name.
  });

  it("stay where they are while the reader drags the map a little", async () => {
    const see = await reader(), before = see("midwest").written, after = new Map(see("midwest", "hex", 30).written.map((name) => [name.text, name]));
    // Names at the edge of the window have to make way.
    const inside = before.filter(({ x, y }) => x > 250 && x < 1550 && y > 150 && y < 900);
    expect(inside.length).toBeGreaterThan(10);
    for (const { text, x, y } of inside) expect(Math.hypot(after.get(text)!.x + 30 - x, after.get(text)!.y - y), text).toBeLessThan(4);
  });

  it("find room for every refining centre at the home view, on a small screen too, with a shorter line where it is tight", async () => {
    const short: string[] = [];
    for (const size of [[1280, 640], [1352, 700], [1440, 900], [1920, 1080]] as [number, number][]) for (const mode of ["hex", "terminal"] as const) {
      const see = await reader(undefined, size), { written, words, wanted } = see("home", mode);
      // On the smallest map the circles of Terminal, with many more names around them, leave no room for one of the 29.
      expect(written.length, `${size.join(" by ")}, ${mode}`).toBeGreaterThanOrEqual(size[0] < 1300 && mode === "terminal" ? wanted - 1 : wanted);
      expect(words).toEqual(expect.arrayContaining(["Houston and Texas City", "Beaumont and Port Arthur", "New Orleans", "Corpus Christi", "Los Angeles"]));
      short.push(...written.filter(({ wide }) => wide < 80).map(({ text }) => text));
      close();
    }
    expect(short).toContain("Baton Rouge");
  });

  it("say what a scenario takes offline, in every view and mode, and leave room for the units", async () => {
    const see = await reader({ "baytown-tx": 0.4429 }), says = ({ words }: { words: string[] }) => words.some((name) => /^Scenario: 250,017\sb\/d offline\nBaytown$/.test(name));
    for (const [place, mode] of [["gulf", "hex"], ["houston", "hex"], ["gulf", "terminal"], ["gulf", "fundamentals"], ["gulf", "flows"]] as const) expect(says(see(place, mode)), `${place}, ${mode}`).toBe(true);
    const { words } = see("houston");
    for (const unit of ["Crude distillation", "Vacuum distillation", "Catalytic cracking"]) expect(words).toContain(unit);
  });
});

describe("cards", () => {
  it("name source and evidence, and never show a zero for a figure that is missing", () => {
    const names = new Map(stands.things.map((t) => [t.id, t.name])), about = (i: number) => cardOf({ thing: stands.things[i]!, names, total, source: fixture.source, runs: { percent: null, week: null }, reports: new Map(), scenario: null });
    for (let i = 0; i < stands.things.length; i++) {
      const text = JSON.stringify(about(i));
      expect(text).toContain("EIA");
      expect(text, stands.things[i]!.id).not.toMatch(/[" ]0 b\/d/);
    }
  });

  it("say in a past view that EIA published the list later", () => {
    const remark = "EIA published it on 26 June 2026, after the date you chose.";
    for (const thing of stands.things) {
      const about = (note: string | null) => cardOf({ thing, names: new Map(thing.members.map((m) => [m.id, m.name])), total, source: fixture.source, runs: { percent: null, week: null }, reports: new Map(), scenario: null, note }).note!;
      expect(about(remark)).toBe(`${remark} ${about(null)}`);
    }
  });

  it("give every plant a name of its own", () => {
    const names = shortNames(plants);
    expect(new Set(names).size).toBe(names.length);
  });
});
