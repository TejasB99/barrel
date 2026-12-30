import { describe, expect, it } from "vitest";
import { roomFor } from "./columns";
import { awayOf, cellOf, chosenIn, classesIn, corridorOf, covers, diagram, largest, matrix, movements, origins, percent, shade, shareInNetwork, sumOf, tradeOf, verdict, type Answer, type Edge, type Network } from "./facts";
import { partnerRows, rowOf } from "./partners";
import { copies, frame, labels, project } from "./world";

const PERIOD = "2026-09-30";
const quantity = (value: number | null, ref: string | null = null) => ({ value, unit: "kb/d", data_class: "REPORTED" as const, ref, period: PERIOD, note: null });
const seasonal = (value: number | null, avg: number | null = value) => ({
  ...quantity(value, value === null ? null : "series:X@2026-09-30"), previous: value, change: 0, change_4: 0, yoy: 0, avg, min: avg, max: avg, years: 5, streak: null, percentile: 50, z: 0, robust_z: 0,
  deviation: value === null || avg === null ? null : value - avg, deviation_pct: value === null || !avg ? null : (100 * (value - avg)) / avg,
});

// ---------------------------------------------------------------- one region: 1,000 in and 1,000 out
type Part = [other: string, value: number, kind: Answer["nodes"][number]["kind"], edge?: string];
/** As from the server: corrections have no share of the total. */
function region(into: Part[], out: Part[]): Answer {
  const node = (id: string, kind: Part[2], layer: number) => ({ id, name: id.replace(/^\w+:/, ""), kind, layer, place: null, note: null });
  const link = (source: string, target: string, [id, value, kind, edge]: Part) => ({ source, target, name: id, volume: quantity(value), keys: [], edge: edge ?? null, share: kind === "gap" || id.endsWith("adjustments") ? null : value / 10 });
  return {
    region: "P1", nodes: [...into.map(([id, , kind]) => node(id, kind, 0)), node("P1", "region", 1), ...out.map(([id, , kind]) => node(id, kind, 2))],
    links: [...into.map((p) => link(p[0], "P1", p)), ...out.map((p) => link("P1", p[0], p))],
  };
}
const EAST = region(
  [["in:refinery_production", 260, "supply"], ["in:P3", 700, "receipts", "P3>P1"], ["in:TR:Eastern Canada", 30, "import", "TR:Eastern Canada>P1"], ["in:TR:India", 6, "import", "TR:India>P1"], ["in:TR:Mexico", 4, "import", "TR:Mexico>P1"]],
  [["out:product_supplied", 900, "use"], ["out:P2", 90, "shipments", "P1>P2"], ["out:TR:Caribbean", 7, "export", "P1>TR:Caribbean"], ["out:residual", 2, "gap"], ["out:adjustments", 1, "use"]],
);
const none = new Set<string>();

describe("the diagram", () => {
  it("adds small flows together and still balances", () => {
    const d = diagram(EAST, { keep: none, all: false });
    expect([d.into, d.out, d.gap]).toEqual([1000, 1000, 0]);
    // Two origins and two lines of the balance. The only small destination has nothing to join, so it keeps its name.
    expect(d.folded).toBe(4);
    expect(d.nodes.map((n) => n.name)).toEqual(expect.arrayContaining(["2 smaller origins", "2 small lines", "TR:Caribbean"]));
    expect(d.flows.find((f) => f.group && f.to === "P1")).toMatchObject({ value: 10, corridors: ["TR:India>P1", "TR:Mexico>P1"], corridor: null });
  });
  it("keeps the server's shares, adds them up in a group, and gives a correction none", () => {
    const share = (id: string, all = false) => diagram(EAST, { keep: none, all }).flows.find((f) => f.id === id)?.share;
    expect(share("in:P3|P1")).toBe(70);
    expect(share("group:in:trade|P1")).toBeCloseTo(1, 9);
    expect([share("P1|out:adjustments", true), share("P1|group:out:other")]).toEqual([null, null]);
  });
  it("keeps the chosen corridor on its own, however small", () => {
    const d = diagram(EAST, { keep: new Set(["TR:Mexico>P1"]), all: false });
    expect(d.flows.find((f) => f.corridor === "TR:Mexico>P1")?.value).toBe(4);
    expect(chosenIn(d, new Set(["TR:Mexico>P1"]))).toBe("in:TR:Mexico|P1");
    expect([d.into, d.out]).toEqual([1000, 1000]);
  });
  it("counts trade without a country as trade, on a line of its own", () => {
    const d = diagram(region([["in:P3", 960, "receipts", "P3>P1"], ["in:TR:India", 6, "import", "TR:India>P1"], ["in:imports_gap", 34, "gap"]], [["out:product_supplied", 990, "use"], ["out:imports_gap", 10, "gap"]]), { keep: none, all: false });
    const colour = (id: string) => d.nodes.find((n) => n.id === id)?.colour;
    expect([colour("in:imports_gap"), colour("out:imports_gap")]).toEqual([colour("in:TR:India"), "--ink-3"]);
    expect(d.folded).toBe(0);
  });
  it("shows every flow when asked", () => {
    const d = diagram(EAST, { keep: none, all: true });
    expect(d.folded).toBe(0);
    expect(d.flows).toHaveLength(EAST.links.length);
  });
  it("puts all trade of the country into one place on each side", () => {
    const place = (id: string, kind: Answer["nodes"][number]["kind"], layer: number) => ({ id, name: id, kind, layer, place: null, note: null });
    const link = (source: string, target: string, value: number, edge: string | null = null) => ({ source, target, name: `${source} ${target}`, volume: quantity(value), keys: [], edge, share: null });
    const us: Answer = {
      region: "US", nodes: [place("in:TR:Canada", "import", 0), place("in:TR:Mexico", "import", 0), place("in:refinery_production", "supply", 0), place("sup:P1", "region", 1), place("sup:P3", "region", 1), place("use:P1", "region", 2), place("use:P3", "region", 2), place("out:TR:Mexico", "export", 3), place("out:product_supplied", "use", 3)],
      links: [link("in:TR:Canada", "sup:P1", 50, "TR:Canada>P1"), link("in:TR:Mexico", "sup:P3", 10, "TR:Mexico>P3"), link("in:refinery_production", "sup:P3", 940), link("sup:P1", "use:P1", 50), link("sup:P3", "use:P1", 700, "P3>P1"), link("sup:P3", "use:P3", 250),
        link("use:P1", "out:product_supplied", 750), link("use:P3", "out:TR:Mexico", 100, "P3>TR:Mexico"), link("use:P3", "out:product_supplied", 150)],
    };
    const d = diagram(us, { keep: none, all: false });
    expect(d.nodes.map((n) => n.id)).toEqual(expect.arrayContaining(["in:imports", "out:exports"]));
    expect([d.into, d.out, d.gap]).toEqual([1000, 1000, 0]);
    expect(diagram(us, { keep: new Set(["P3>TR:Mexico"]), all: false }).flows.find((f) => f.corridor === "P3>TR:Mexico")?.value).toBe(100);
    // Mexico to the Gulf Coast is chosen: what is left of the imports is not all of them, and the exports still are.
    const names = diagram(us, { keep: new Set(["TR:Mexico>P3"]), all: false }).nodes.map((n) => n.name);
    expect(names).toEqual(expect.arrayContaining(["in:TR:Mexico", "Other imports", "Exports"]));
  });
});

// ---------------------------------------------------------------- the network
const NAMES: Record<string, string> = { P1: "East Coast", P2: "Midwest", P3: "Gulf Coast", P4: "Rocky Mountain", P5: "West Coast" };
const edge = (id: string, value: number | null, more: Partial<Edge> = {}): Edge => {
  const [origin = "", destination = ""] = id.split(">"), abroad = [origin, destination].find((x) => x.startsWith("TR:"));
  return {
    id, kind: !abroad ? "domestic" : abroad === origin ? "import" : "export", origin, destination, origin_name: NAMES[origin] ?? origin.slice(3), destination_name: NAMES[destination] ?? destination.slice(3), product: "DISTILLATE", mode: abroad ? "trade" : "all", mode_name: "All modes",
    volume: seasonal(value), high: { value, month: PERIOD, share: 100, months: 60, note: "" }, destination_share: null, keys: [], members: [], months_reported: 60, ways: [], ...more,
  };
};
const node = (id: string, receipts: number, shipments: number, imports: number, exports: number): Network["nodes"][number] => ({
  id, kind: "region", name: NAMES[id]!, long_name: null, lon: null, lat: null, place: null, iso3: null, trade_region: null, note: null,
  receipts: quantity(receipts), shipments: quantity(shipments), net_receipts: quantity(receipts - shipments), imports: quantity(imports), exports: quantity(exports),
});
const member = (id: string, name: string, value: number) => ({ id, name, value, data_class: "REPORTED" as const });
const EDGES = [
  edge("P3>P1", 700, { destination_share: 70 }), edge("P3>P2", 40), edge("P2>P1", 50), edge("P1>P2", 90), edge("P4>P2", null),
  edge("TR:Eastern Canada>P1", 95, { members: [member("CAN-E", "Eastern Canada", 95)] }), edge("TR:Northwest Europe>P1", 5, { members: [member("NLD", "Netherlands", 5)] }),
  edge("P3>TR:Northwest Europe", 300, { members: [member("NLD", "Netherlands", 200), member("GBR", "United Kingdom", 100)] }), edge("P1>TR:Northwest Europe", 3, { members: [member("NLD", "Netherlands", 3)] }),
];
const NET = {
  period: PERIOD, mode: "all", edges: EDGES, nodes: [node("P1", 750, 90, 100, 3), node("P2", 130, 50, 0, 0), node("P3", 0, 740, 0, 300), node("P4", 0, 0, 0, 0), node("P5", 0, 0, 0, 0)],
} as unknown as Network;

describe("choosing a corridor", () => {
  it("knows which way trade goes", () => {
    expect(tradeOf("P3>NLD")).toEqual({ home: "P3", abroad: "NLD", direction: "exports" });
    expect(tradeOf("TR:Eastern Canada>P1")).toEqual({ home: "P1", abroad: "TR:Eastern Canada", direction: "imports" });
    expect([tradeOf("P3>P1"), tradeOf("nonsense")]).toEqual([null, null]);
  });
  it("reads a movement of the map without cutting the name of a trade region", () => {
    expect(["P3>P1:pipeline", "P3>P1:marine", "P2>P1", "P3>TR:Mexico", "P3>TR:Northwest Europe", "TR:India>P1", "P3>TR:Caribbean:trade"].map(corridorOf)).toEqual(["P3>P1", "P3>P1", "P2>P1", "P3>TR:Mexico", "P3>TR:Northwest Europe", "TR:India>P1", "P3>TR:Caribbean"]);
  });
  it("finds a country inside its trade region, and all regions for the country as a whole", () => {
    expect([...covers("P3>NLD", NET)]).toEqual(["P3>TR:Northwest Europe"]);
    expect([...covers("US>NLD", NET)]).toEqual(["P3>TR:Northwest Europe", "P1>TR:Northwest Europe"]);
    expect([...covers("CAN>US", NET)]).toEqual(["TR:Eastern Canada>P1"]);
    expect([...covers("P3>P1", NET)]).toEqual(["P3>P1"]);
  });
  it("starts with the largest corridor of the region", () => {
    expect([largest(EDGES, "P1"), largest(EDGES, "US"), largest(EDGES, "P5")]).toEqual(["P3>P1", "P3>P1", null]);
  });
});

describe("movements of a product whose supply cannot be split", () => {
  it.each(["P1", "P3", "US"])("balance for %s", (id) => {
    const d = diagram(movements(NET, id, none), { keep: none, all: true });
    expect(d.into).toBeCloseTo(d.out, 9);
    expect(d.gap).toBeCloseTo(0, 9);
  });
  it("give a chosen country its own place in the national diagram, and leave the totals as they are", () => {
    const total = diagram(movements(NET, "US", none), { keep: none, all: false }), keep = covers("US>NLD", NET), d = diagram(movements(NET, "US", keep), { keep, all: false });
    expect(total.nodes.map((n) => n.name)).not.toContain("Northwest Europe");
    expect(d.nodes.find((n) => n.id === chosenIn(d, keep))?.name).toBe("Northwest Europe");
    expect([d.into, d.out]).toEqual([total.into, total.out]);
    expect(d.flows.find((f) => f.from === "sup:P3" && f.to === "out:TR:Northwest Europe")).toMatchObject({ value: 300, corridor: "P3>TR:Northwest Europe" });
    expect(d.nodes.map((n) => n.id)).not.toContain("out:exports");                    // nothing is left of the total
  });
  it("close a region with its net inflow, which is no share of what went out", () => {
    const d = diagram(movements(NET, "P1", none), { keep: none, all: true });
    expect(d.into).toBe(850);
    expect(d.flows.find((f) => f.to === "out:kept")).toMatchObject({ value: 757, share: null });
    expect(d.flows.find((f) => f.corridor === "P3>P1")?.share).toBeCloseTo(100 * 700 / 850, 9);
    expect(d.flows.filter((f) => f.from === "P1").reduce((sum, f) => sum + (f.share ?? 0), 0)).toBeCloseTo(100, 9);
  });
});

describe("the table of corridors", () => {
  const row = (id: string, mode = "all") => matrix(NET, mode).find((r) => r.id === id)!;
  it("uses the published totals for all modes and adds up the rest", () => {
    expect(row("all").cells.P1?.value).toBe(750);
    expect(row("all").cells.shipments?.value).toBe(880);
    expect(row("all").cells.exports?.value).toBe(303);
    expect(row("P4").cells.P2).toMatchObject({ value: null });
    expect(row("P5").cells.P1?.why).toContain("no movement");
  });
  it("adds up one mode from its own rows, and leaves out trade, which EIA does not split by transport", () => {
    expect(row("P3", "pipeline").cells.shipments?.value).toBe(740);
    expect(row("all", "pipeline").cells.P1?.value).toBe(750);
    expect(matrix(NET, "pipeline").map((r) => r.id)).toEqual(["P1", "P2", "P3", "P4", "P5", "all"]);
    expect(matrix(NET, "pipeline").every((r) => !("exports" in r.cells))).toBe(true);
  });
  it("puts imports last, so that their countries push nothing out of sight", () => expect(matrix(NET, "all").slice(-3).map((r) => r.id)).toEqual(["all", "net", "imports"]));
  it("gives a corridor the share that its own panel gives", () => {
    const share = (id: string) => shareInNetwork(EDGES.find((e) => e.id === id)!, NET);
    expect(share("P3>P1")).toEqual({ of: "East Coast supply", value: 70 });
    expect(share("P3>TR:Northwest Europe")).toEqual({ of: "Gulf Coast exports", value: 100 });
    expect(share("P2>P1")).toBeNull();
  });
  it("follows a sum to its lines, and a single line straight to its source", () => {
    const line = (name: string, value: number) => ({ name, volume: quantity(value, `balance:${name}@2026-09-30`) }), sum = sumOf("Own production", [line("refinery", 1201), line("biofuel", -0.1)]);
    expect(sumOf("Imports", [line("imports", 11.2)])).toBe("balance:imports@2026-09-30");
    expect(sumOf("Nothing", [])).toBeUndefined();
    expect(typeof sum === "function" && sum()).toMatchObject({ value: 1200.9, inputs: [{ label: "refinery", ref: "balance:refinery@2026-09-30" }, { label: "biofuel" }] });
  });
  it("names the classes of the figures on screen", () => {
    expect(classesIn([quantity(1), { ...quantity(2), data_class: "DERIVED" }, null])).toEqual(["REPORTED", "DERIVED"]);
    expect(classesIn([quantity(1), { ...quantity(null), data_class: "DERIVED" }])).toEqual(["REPORTED"]);
  });
  it("finds the cell of any choice", () => {
    expect(cellOf("P3>P1", false, NET)).toEqual({ row: "P3", column: "P1" });
    expect(cellOf("P3>NLD", false, NET)).toEqual({ row: "P3", column: "exports" });
    expect(cellOf("NLD>P1", false, NET)).toEqual({ row: "imports", column: "P1" });
    expect(cellOf("NLD>P1", true, NET)).toEqual({ row: "TR:Northwest Europe", column: "P1" });
    expect(cellOf("NLD>US", true, NET)).toBeNull();
    expect(origins(NET).map((r) => r.name)).toEqual(["Eastern Canada", "Northwest Europe"]);
  });
  it("does not call a check failed that nobody could make", () => {
    const say = (...passed: (boolean | null)[]) => verdict(passed.map((x) => ({ passed: x })));
    expect([say(true, true), say(true, null, true), say(false, null, true), say(null, null)]).toEqual(["Movements add up", "Movements add up in 2 of 3 checks", "1 of 3 checks failed", "Movements not checked"]);
  });
  it("colours only what is worth a look", () => {
    expect([shade(seasonal(60, 100)), shade(seasonal(85, 100)), shade(seasonal(95, 100)), shade(seasonal(115, 100)), shade(seasonal(140, 100))]).toEqual(["lower", "low", undefined, "high", "higher"]);
    expect([shade(seasonal(0.9, 2.8)), shade(seasonal(17.5, 13.3))]).toEqual([undefined, "higher"]);         // a batch a month is the least that anybody trades
    expect([awayOf(seasonal(0.03, 0.01)), awayOf(seasonal(30, 20)), awayOf(null)]).toEqual([null, 50, null]);
    expect([0, 0.2, 0.5, 42.4, 99.8, 100].map(percent)).toEqual(["0%", "<1%", "1%", "42%", ">99%", "100%"]);
  });
});

describe("trade partners", () => {
  const partner = (id: string, name: string, trade_region: string, value: number) => ({ id, rank: 1, partner: id, name, iso3: null, trade_region, lon: 0, lat: 0, place: null, basis: "reference" as const, note: null, volume: seasonal(value), average_12: quantity(value), previous_12: quantity(value - 1), change_12: 1, share: value, share_12: value, months_active: 12, last_month: PERIOD, keys: [] });
  const group = (name: string, value: number) => ({ id: `TR:${name}`, name, volume: seasonal(value), average_12: quantity(value), previous_12: quantity(value), share: value, share_12: value, countries: 1, months_active: 12 });
  const rows = partnerRows({
    region: "P3", direction: "exports", total: seasonal(110), average_12: quantity(120), previous_12: quantity(100), trade_regions: [group("Mexico", 40), group("Northwest Europe", 60)],
    partners: [partner("P3>MEX", "Mexico", "Mexico", 40), partner("P3>NLD", "Netherlands", "Northwest Europe", 60)],
  });
  it("puts the published total first, not the sum of the list", () => {
    expect(rows.map((r) => r.name)).toEqual(["All countries", "Northwest Europe", "Mexico"]);
    expect([rows[0]!.volume?.value, rows[0]!.average, rows[0]!.before]).toEqual([110, 120, 100]);
  });
  it("gives a country that is a trade region of its own one row", () => {
    expect(rows[2]).toMatchObject({ id: "P3>TR:Mexico", alone: "P3>MEX", kind: "country", countries: [] });
    expect([rowOf(rows, "P3>MEX"), rowOf(rows, "P3>NLD"), rowOf(rows, "P3>JPN")]).toEqual([{ id: "P3>TR:Mexico", parent: null }, { id: "P3>NLD", parent: "P3>TR:Northwest Europe" }, null]);
  });
});

describe("the columns of a table", () => {
  const column = (id: string, width: number, need: number) => ({ id, header: id, width, need, value: () => null });
  const all = [column("name", 100, 0), column("month", 70, 0), column("share", 60, 3), column("normal", 70, 1), column("highest", 60, 2), column("date", 40, 4)];
  const shown = (width: number) => roomFor(all, width).map((c) => c.id);
  it("keep their order, and the least important go first", () => {
    expect(shown(400)).toEqual(["name", "month", "share", "normal", "highest", "date"]);
    expect(shown(300)).toEqual(["name", "month", "normal", "highest"]);
    expect(shown(250)).toEqual(["name", "month", "normal"]);
    expect(shown(90)).toEqual(["name", "month"]);
  });
});

describe("the map of partners", () => {
  const houston = project(-95, 29.7), rotterdam = project(4.5, 51.9), santos = project(-46.3, -24), singapore = project(103.8, 1.3), jamnagar = project(70, 22.5);
  const inside = (points: (readonly [number, number])[], width: number, height: number) => { const v = frame(points, width, height); return points.every(([x, y]) => (x - v.x) * v.scale > 0 && (x - v.x) * v.scale < width && (y - v.y) * v.scale > 0 && (y - v.y) * v.scale < height); };
  it("runs from Asia over the Americas to Europe", () => expect([singapore, houston, rotterdam, jamnagar].map(([x]) => x)).toEqual([singapore, houston, rotterdam, jamnagar].map(([x]) => x).sort((a, b) => a - b)));
  it.each([[560, 270], [660, 150], [300, 420], [1100, 180]])("shows every partner in a panel of %i by %i", (width, height) => {
    expect(inside([houston, rotterdam, santos], width, height)).toBe(true);
    expect(inside([houston, rotterdam, santos, singapore, jamnagar], width, height)).toBe(true);
  });
  it("does not fill the panel with one neighbour, and covers it with land from edge to edge", () => {
    expect(frame([houston, houston], 600, 300).scale).toBeCloseTo(600 / 320, 6);
    const v = frame([houston, rotterdam, singapore, jamnagar], 1200, 120), at = copies(v, 1200);
    expect(at[0]!).toBeLessThanOrEqual(v.x);
    expect(at.at(-1)! + 1000).toBeGreaterThanOrEqual(v.x + 1200 / v.scale);
  });
  it("shows no continent twice in a low panel if a little less room above and below avoids it", () => {
    const vancouver = project(-123, 49.3), panama = project(-79.9, 9), valparaiso = project(-71.6, -33), low = [vancouver, singapore, panama, valparaiso];
    expect(frame(low, 640, 182).scale).toBeGreaterThanOrEqual(640 / 1000);
    expect(inside(low, 640, 182)).toBe(true);
    expect(inside(low, 640, 90)).toBe(true);
  });
  it("keeps the circles at the top and the bottom whole", () => {
    const r = 17, low = [project(-123, 49.3), project(103.8, 1.3), project(-71.6, -33)].map(([x, y]) => [x, y, r] as const), v = frame(low, 640, 182);
    for (const [, y] of low) { expect((y - v.y) * v.scale).toBeGreaterThanOrEqual(r); expect((y - v.y) * v.scale).toBeLessThanOrEqual(182 - r); }
    expect(v.scale).toBeGreaterThan(0.95 * 0.64);
  });
  it("names the largest circles and never writes one name over another", () => {
    const spot = (id: string, x: number, value: number) => ({ id, name: id, x, y: 50, r: 6, value });
    const names = labels([spot("Large", 50, 9), spot("Close", 62, 8), spot("Far", 200, 7)], 300, 100, (t) => t.length * 6, null);
    expect(names.map((n) => n.id)).toContain("Large");
    expect(names.map((n) => n.id)).toContain("Far");
  });
});
