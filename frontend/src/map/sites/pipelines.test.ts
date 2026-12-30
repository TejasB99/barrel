import { beforeAll, describe, expect, it } from "vitest";
import { MapCamera } from "../engine/camera";
import { EXTENT, type XY } from "../engine/geo";
import type { Frame } from "../engine/types";
import { Inputs } from "../inputs";
import { KNOWN, SOURCES } from "./directions";
import { editionsOf, readData, serveData } from "./disk";
import { load } from "./files";
import { isGreat, PipelineLayer, systemsFrom, type System } from "./pipelines";

let systems: System[] = [], missed: string[] = [];
beforeAll(async () => {
  serveData();
  ({ systems, missed } = systemsFrom((await Promise.all([load("hglLines"), load("crudeLines"), load("productLines")])).flat()));
});
const find = (id: string) => systems.find((s) => s.id === id)!;
/** Share of the length of a system that has marks. */
const moving = (s: System) => s.lines.reduce((sum, l) => sum + (l.way ? l.miles : 0), 0) / s.miles;

describe("pipelines", () => {
  it("reads every system of the three files", () => {
    expect(systems.length).toBeGreaterThan(300);
    const isInside = ([x, y]: XY) => x > EXTENT.x0 && x < EXTENT.x1 && y > EXTENT.y0 && y < EXTENT.y1;
    expect(systems.filter((s) => !s.lines.length || s.lines.some((l) => !l.points.every(isInside))).map((s) => s.id)).toEqual([]);
  });

  it("shows the great systems on the map of the whole country", () => {
    const great = systems.filter(isGreat).map((s) => s.name);
    for (const name of ["Colonial", "Plantation", "Explorer", "Magellan", "Dixie", "SFPP South", "SFPP North", "Capline", "Seaway", "Lakehead", "Keystone"]) expect(great).toContain(name);
    expect(great.length).toBeLessThan(42);
  });

  it("finds every place that a route names on its pipeline", () => { expect(missed).toEqual([]); });

  it("gives each system a clean name that never repeats itself", () => {
    const names = systems.map((s) => s.name);
    expect(names.filter((n) => /\b([A-Za-z]{3,}) \1\b/i.test(n) || /\s{2}|^\W|\s$|undefined|\bFt[A-Z]|\b(Inc|LLC|LP)\b|, [A-Z]{2}\b|Sweeney/.test(n))).toEqual([]);
    expect(names).toEqual(expect.arrayContaining(["Permian Express Patoka - Corsicana", "Permian Express Longview - Anchorage, Louisiana", "Phillips 66 Sweeny - Pasadena"]));
    expect(find("crude-markwest-michigan-pipeline-michigan-pipeline").name).toBe("MarkWest Michigan");
    expect(find("products-phillips-66-pipeline-seminole").name).toBe("Seminoe");
    expect(Math.max(...names.map((n) => n.length))).toBeLessThan(50);
  });

  it("runs the way the sources say", () => {
    // Capline is drawn from Louisiana to Illinois and has run south since 2021.
    expect(find("crude-shell-pipeline-company-capline").lines[0]!.way).toBe(-1);
    expect(find("crude-enterprise-products-seaway").lines[0]!.way).toBe(1);
    const colonial = find("products-colonial-pipeline-co-colonial"), trunk = colonial.lines.reduce((a, b) => (b.miles > a.miles ? b : a));
    expect(trunk.way).toBe(1);
    expect(trunk.points[0]![0]).toBeLessThan(trunk.points.at(-1)![0]);
    // Spurs to towns that the source does not name are still.
    expect(moving(colonial)).toBeGreaterThan(0.65);
    // Products reach Phoenix from El Paso and from Los Angeles, so the line between them is cut there.
    const trunkSouth = find("products-kinder-morgan-sfpp-south").lines.filter((l) => l.miles > 250);
    expect(trunkSouth.map((l) => l.way)).toEqual([1, -1]);
    expect(trunkSouth[0]!.points.at(-1)).toEqual(trunkSouth[1]!.points[0]);
  });

  it("keeps lines still when no source gives one direction", () => {
    for (const s of systems) if (!s.known?.legs) expect(moving(s), s.id).toBe(0);
    for (const id of ["products-magellan-midstream-partners-magellan", "products-buckeye-partners-buckeye", "products-marathon-pipe-line-centennial-pipeline"]) expect(moving(find(id))).toBe(0);
  });

  it("writes names with room between them", () => {
    const apart = (a: System["names"][number], b: System["names"][number]) => Math.hypot(a.at[0] - b.at[0], a.at[1] - b.at[1]) * Math.max(a.from, b.from);
    expect(systems.filter((s) => s.names.some((a, i) => s.names.slice(0, i).some((b) => apart(a, b) < 500))).map((s) => s.name)).toEqual([]);
    expect(systems.flatMap((s) => s.names).length).toBeLessThan(2500);
  });
});

describe("the layer of pipelines", () => {
  const inputs = new Inputs(), camera = new MapCamera(), engine = { on: () => () => {}, get: () => undefined, invalidate() {}, camera };
  const layer = new PipelineLayer({ engine, inputs, world: { ground: () => ({ z0: 0, z1: 0 }) } } as never), row = (id: string, name: string) => layer.card({ id })!.rows.filter((r) => r.name === name);
  camera.resize(1600, 900);
  camera.jump(camera.home());
  const frame = { view: camera.view, camera, scale: camera.view.scale, bounds: camera.bounds(20), detail: 0, mix: { hex: 1, terminal: 0, fundamentals: 0, flows: 0 }, shown: () => 1 } as unknown as Frame;
  beforeAll(async () => {
    layer.update(frame);
    while (!layer.card({ id: "products-colonial-pipeline-co-colonial" })) await new Promise((done) => setTimeout(done, 5));
  });

  it("dates every route, and names its source", () => {
    for (const id of ["crude_pipelines", "product_pipelines", "hgl_pipelines"]) expect(editionsOf(id), id).toEqual(["January 2020"]);
    for (const { id } of systems) expect(layer.card({ id }), id).toMatchObject({ period: "Route as of January 2020", evidence: "observed", source: expect.stringContaining("Energy Information Administration") });
  });

  it("gives a capacity only with its date and source, and says so where nobody publishes one", () => {
    expect(row("products-colonial-pipeline-co-colonial", "Capacity")).toEqual([{ name: "Capacity", value: "2,500,000 b/d", detail: "Whole system, rounded, May 2021. EIA, Today in Energy, May 2021" }]);
    const silent = systems.filter((s) => !s.known?.capacity?.length);
    expect(silent.length).toBeGreaterThan(200);
    expect(silent.filter(({ id }) => row(id, "Capacity")[0]?.value !== "no data" || !/publishes no capacity/.test(row(id, "Capacity")[0]!.detail!)).map((s) => s.id)).toEqual([]);
  });

  it("says why a line without a stated direction is still", () => {
    expect(row(systems.find((s) => !s.known)!.id, "Direction")).toEqual([{ name: "Direction", value: "no data", detail: "No public source found, so the line is still" }]);
    expect(row("products-magellan-midstream-partners-magellan", "Direction")[0]!.detail).toBe("No single direction, so the line is still");
  });

  it("lists only the great systems on the map of the whole country", () => {
    const names = layer.list(frame).map((l) => l.name);
    expect(names).toEqual(expect.arrayContaining(["Colonial pipeline", "Keystone pipeline", "Capline pipeline"]));
    expect(names.length).toBe(systems.filter(isGreat).length);
  });

  it("marks a line that a scenario limits as a result of the model", () => {
    inputs.set({ scenario: { name: "Trial", outages: {}, stocks: {}, movements: {}, limits: [{ kind: "pipeline", id: "colonial", share: 0.3 }] } });
    expect(row("products-colonial-pipeline-co-colonial", "Scenario")).toEqual([{ name: "Scenario", value: "30% less capacity", detail: "Trial. Model result, not an observation" }]);
    inputs.set({ scenario: null });
    expect(row("products-colonial-pipeline-co-colonial", "Scenario")).toEqual([]);
  });
});

describe("facts about pipelines", () => {
  interface Record { id: string; origins: string[]; destinations: string[]; source_ids: string[]; capacity: { segment: string; value: number; as_of: string; source_ids: string[] }[] | null }
  const logistics = readData<{ systems: Record[]; sources: { id: string }[] }>("reference/logistics.json");

  it.runIf(logistics)("agree with the logistics records", () => {
    const records = new Map(logistics!.systems.map((s) => [s.id, s])), sources = new Set(logistics!.sources.map((s) => s.id));
    for (const { record, capacity = [], legs } of KNOWN) {
      const known = records.get(record)!;
      expect(known, record).toBeDefined();
      if (legs) expect(known.source_ids.length, record).toBeGreaterThan(0);
      for (const [part, kbd, date, source] of capacity) {
        const found = known.capacity?.find((c) => c.segment === part && c.as_of === date);
        expect(found, `${record}: ${part}`).toBeDefined();
        expect(found!.value).toBe(kbd);
        expect(found!.source_ids).toContain(source);
        expect(sources.has(source)).toBe(true);
        expect(SOURCES[source]).toBeTruthy();
      }
    }
  });
});
