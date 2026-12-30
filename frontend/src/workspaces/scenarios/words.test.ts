import { describe, expect, it } from "vitest";
import type { Scenario, ScenarioResult } from "@/app/scenario";
import { scenarioColumns } from "./balance-columns";
import { balanceOf, baselineOf, isNothing, isTouched, onDay, type Cell } from "./shared";
import { flowBehind, placeText, responseText, shocksText, sizeText, timeText, type Options, type Response, type Shock } from "./words";

const base = { id: "s1", label: "", enabled: true, start: "2027-01-01", days: 14, recovery: "immediate", recovery_days: 0 };
const shock = (x: object) => ({ ...base, ...x }) as unknown as Shock, say = (x: object) => [sizeText(shock(x)), placeText(shock(x), (id) => (id === "r9" ? "Bayway" : undefined))];
const options = {
  corridors: [{ origin: "P3", destination: "P1", product: "DISTILLATE", rate: 800, pipeline: 75, marine: 25, rail: 0 }, { origin: "P2", destination: "P1", product: "DISTILLATE", rate: 100, pipeline: 100, marine: 0, rail: 0 }, { origin: "P3", destination: "P2", product: "GASOLINE", rate: 300, pipeline: 100, marine: 0, rail: 0 }],
  flows: [{ region: "P1", product: "GASOLINE", production: 400, imports: 250, exports: 10, receipts: 2200, shipments: 170, demand: 2900 }],
} as unknown as Options;

describe("a shock in words", () => {
  it("says how large it is and where, for every type", () => {
    expect(say({ type: "refinery_outage", region: "P3", capacity_kbd: 300, share_pct: 50 })).toEqual(["150\u00a0kb/d", "Gulf Coast"]);
    expect(say({ type: "refinery_outage", region: "P3", refinery_id: "r9", share_pct: 100 })).toEqual(["All of it", "Bayway"]);
    const half = { type: "refinery_outage", region: "P1", refinery_id: "r9", share_pct: 50 }, unit = { type: "unit_outage", region: "P1", refinery_id: "r9", capacity_kbd: null, unit: "FCC" };
    expect([half, unit].map((x) => sizeText(shock(x), () => 258))).toEqual(["129\u00a0kb/d", "258\u00a0kb/d plant"]);
    expect(say({ type: "corridor_cut", origin: "ANY", destination: "P1", product: "DISTILLATE", size: 12.5, unit: "%" })).toEqual(["\u221212.5%", "Other regions to East Coast, distillate"]);
    expect(say({ type: "demand_change", region: "P1", product: "GASOLINE", size: 5, unit: "%" })).toEqual(["+5%", "East Coast, gasoline"]);
    expect(say({ type: "export_change", region: "P3", product: "DISTILLATE", size: -40, unit: "kb/d" })).toEqual(["\u221240\u00a0kb/d", "Gulf Coast, distillate"]);
    expect([-32.5363, -238.1267, -2.25].map((size) => sizeText(shock({ type: "supply_change", region: "P1", product: "GASOLINE", size, unit: "kb/d" })))).toEqual(["\u221232.5\u00a0kb/d", "\u2212238\u00a0kb/d", "\u22122.25\u00a0kb/d"]);
    expect(say({ type: "cold_snap", region: "P1", product: "JET", degrees: 10 })).toEqual(["10 °F colder", "East Coast, jet fuel"]);
    expect(say({ type: "hurricane", region: "P3", refining_pct: 35, refinery_ids: [] })).toEqual(["35% of runs", "Gulf Coast"]);
    expect(say({ type: "import_delay", region: "P1", product: "GASOLINE", delay_days: 10 })).toEqual(["10\u00a0days late", "East Coast, gasoline"]);
  });
  it("says when, and how it comes back", () => {
    expect(timeText(shock({}))).toBe("1 to 14 Jan");
    expect(timeText(shock({ start: "2026-12-28", recovery: "gradual", recovery_days: 42 }))).toBe("28 Dec to 10 Jan, then 42 days to recover");
    expect(timeText(shock({ start: null, days: 7 }))).toBe("7 days");
  });
});

it("tells one shock in full and counts several", () => {
  const cut = shock({ type: "corridor_cut", origin: "ANY", destination: "P1", product: "DISTILLATE", size: 100, unit: "kb/d" }), storm = shock({ id: "s2", type: "hurricane", region: "P3", refining_pct: 35, start: "2027-08-25" });
  const text = (...shocks: Shock[]) => shocksText({ shocks } as unknown as Scenario);
  expect([text(cut), text(cut, storm), text({ ...cut, enabled: false } as Shock), text()]).toEqual(["\u2212100\u00a0kb/d, other regions to East Coast, distillate, 1 to 14 Jan", "2 shocks from 1 Jan: Other regions to East Coast, distillate, Gulf Coast", "No shock", "No shock"]);
});

describe("the map on one day", () => {
  const jet = (region: string, more: object) => ({ region, product: "JET", end_level: 10, end_change: 0, end_change_pct: 0, gap: 0, gap_level: 10, gap_date: "2027-01-13", ...more });
  const result = {
    dates: ["2027-01-13", "2027-01-14", "2027-01-15"], paths: [{ region: "P1", product: "JET", baseline: [10, 10.305, 10], change: [-1, -2.305, 0] }],
    overlay: { end: "2027-01-15", cells: [jet("P1", { gap: -2.3046, gap_level: 8.0004, gap_date: "2027-01-14" }), jet("P5", { end_level: 5, end_change: 1 })] },
  } as unknown as ScenarioResult;
  const on = (date: string) => { const { overlay } = onDay(result, date); return [overlay.end, ...overlay.cells.map((c) => [c.end_level, c.end_change])]; };
  it("shows the stocks of that day, with the exact figures of the headline where it has them", () => {
    expect([on("2027-01-14"), on("2027-01-13")]).toEqual([["2027-01-14", [8.0004, -2.3046], [5, 1]], ["2027-01-13", [9, -1], [10, 0]]]);           // no path is known for the second region
    expect(onDay(result, "2027-01-14").overlay.cells[0]!.end_change_pct).toBeCloseTo((100 * -2.3046) / 10.305, 9);
  });
  it("leaves the server's own day as it is", () => expect([onDay(result, "2027-01-15"), onDay(result, "2030-01-01")]).toEqual([result, result]));
  it("counts a change only when a figure can show it", () => {
    const cell = (gap: number, quiet: number, changed = true) => isTouched({ gap, gap_no_response: quiet, changed } as Cell);
    expect([cell(-0.8, -0.9), cell(0, -0.2), cell(0.003, -0.004), cell(-1, -1, false), isTouched(undefined)]).toEqual([true, true, false, false, false]);
  });
});

it("names a response like the server, whichever way the barrels move", () => {
  const say = (type: string, product: string, region = "P1", partner: string | null = null) => responseText({ type, product, region, partner } as Response, options);
  expect([say("imports", "GASOLINE"), say("exports", "JET", "P3"), say("receipts", "DISTILLATE", "P1", "P3"), say("receipts", "GASOLINE", "P3", "P2")])
    .toEqual(["More East Coast gasoline imports", "Fewer Gulf Coast jet fuel exports", "More distillate from the Gulf Coast to the East Coast", "Less gasoline from the Gulf Coast to the Midwest"]);
  expect([say("runs", "DISTILLATE"), say("runs", "DISTILLATE", "P1", "P3")]).toEqual(["Higher East Coast refinery runs, for distillate", "Higher Gulf Coast refinery runs, to send more distillate to the East Coast"]);
});

it("finds the baseline flow behind a size", () => {
  const f = (x: object) => flowBehind(shock(x), options), route = { type: "corridor_cut", destination: "P1", product: "DISTILLATE", mode: "all" };
  expect([f({ ...route, origin: "ANY" }), f({ ...route, origin: "P3" }), f({ ...route, origin: "ANY", mode: "marine" })]).toEqual([900, 800, 200]);
  expect([f({ type: "import_cut", region: "P1", product: "GASOLINE" }), f({ type: "supply_change", region: "P1", product: "GASOLINE", line: "all" }), f({ type: "supply_change", region: "P1", product: "GASOLINE", line: "receipts" }), f({ type: "import_cut", region: "P5", product: "JET" }), f({ type: "hurricane" })]).toEqual([250, 2850, 2200, null, null]);
});

describe("where a figure of the baseline comes from", () => {
  const line = (id: string, side: string, unit: string, baseline: number, recent: (number | null)[] = []) => ({ id, label: id, side, sign: 1, unit, note: "", baseline: [baseline], scenario: [baseline], change: [0], recent });
  const result = {
    baseline: { origin: "2026-12-18", flows_through: "2026-09-30", method: "The model." }, periods: [{ id: "shock", start: "2027-01-01", end: "2027-01-14", days: 14 }], paths: [{ region: "P1", product: "JET", baseline: [10, 10.5] }],
    balances: [{ region: "P1", product: "JET", rows: [
      line("stocks_begin", "position", "MMbbl", 10.5), line("imports", "supply", "kb/d", 30, [27, null, 29]), line("adjustments", "supply", "kb/d", 0, [null, null, null]), line("total_supply", "supply", "kb/d", 30),
      line("product_supplied", "disposition", "kb/d", 20, [20, 20, 20]), line("total_disposition", "disposition", "kb/d", 20), line("stocks_end", "position", "MMbbl", 10.64),
    ] }],
  } as unknown as ScenarioResult;
  const open = (id: string) => baselineOf(result, { region: "P1", product: "JET" }, id)!(), parts = (id: string) => open(id).inputs.map((i) => [i.label, i.value]);
  it("leads from a flow to the three months that EIA reported", () => {
    expect(parts("imports")).toEqual([["Jul 2026", 27], ["Aug 2026", null], ["Sep 2026", 29], ["Average", 28], ["Usual change by 1 to 14 Jan 2027", 2]]);
    expect(open("imports").inputs.map((i) => i.ref).slice(0, 3)).toEqual(["2026-07-31", "2026-08-31", "2026-09-30"].map((d) => `balance:M.JET.P1.imports@${d}`));
    expect(open("adjustments")).toMatchObject({ inputs: [], note: expect.stringContaining("reported no such flow") });
  });
  it("leads from stocks to the weekly report, and from a total to its lines", () => {
    expect(open("stocks_begin").inputs).toEqual([{ label: "Reported on 18 Dec 2026", value: 10, unit: "MMbbl", ref: "series:W.stocks_end.JET.P1@2026-12-18" }, { label: "Expected change by 1 Jan", value: 0.5, unit: "MMbbl" }]);
    const [only, ...none] = open("total_supply").inputs;
    expect([only!.label, (only!.ref as () => { title: string })().title, none]).toEqual(["imports", "imports, baseline of the scenario, 1 to 14 Jan 2027", []]);
    expect(parts("stocks_end")).toEqual([["stocks_begin", 10.5], ["total_supply", 30], ["total_disposition", 20], ["Days", 14]]);
    expect([baselineOf(result, { region: "P2", product: "JET" }, "imports"), baselineOf(result, { region: "P1", product: "JET" }, "nothing")]).toEqual([null, null]);
  });
});

describe("the scenario in the workbook", () => {
  const row = (id: string, unit: string, baseline: number, scenario: number) => ({ id, label: id, unit, note: "", side: "supply", sign: 1, baseline: [baseline], scenario: [scenario], change: [scenario - baseline] });
  const result = {
    scenario: { name: "A cut" }, baseline: { origin: "2026-12-18", flows_through: "2026-09-30", method: "The model." }, periods: [{ id: "shock", label: "While the shock lasts", start: "2027-01-01", end: "2027-01-14", days: 14 }],
    balances: [{ region: "P1", product: "DISTILLATE", rows: [row("stocks_end", "MMbbl", 28.4, 27.2), row("net_receipts", "kb/d", 821, 721), row("total_supply", "kb/d", 1352, 1256), row("balancing", "kb/d", 109, 109), row("imports", "kb/d", 158, 158)] }],
    assumptions: [{ id: "shock.s1.size", label: "Size" }], overlay: { balance: [{ region: "P1", product: "DISTILLATE", lines: [{ id: "net_receipts", assumption: "shock.s1.size" }, { id: "stocks_end", assumption: "shock.s1.size" }] }] },
  } as unknown as ScenarioResult;
  const of = (freq: string, beside?: string) => { const [group] = scenarioColumns(result, { product: "DISTILLATE", region: "P1", freq, beside }); return { group: group!.group, columns: group!.columns, at: (id: string) => group!.columns.find((c) => c.id === id)! }; };

  it("shows baseline, scenario and change for the days of the shock", () => {
    const { group, columns, at } = of("M");
    expect([group, columns.map((c) => c.header)]).toEqual(["Scenario, 1 to 14 Jan", ["Baseline", "Scenario", "Change"]]);
    expect([at("scenario-baseline").value("net_receipts"), at("scenario").value("net_receipts"), at("scenario-change").value("net_receipts")]).toEqual([821, 721, -100]);
  });
  it("opens the assumption behind a changed line, and nothing for the others", () => {
    const { at } = of("M");
    expect([typeof at("scenario").open!("net_receipts"), at("scenario").open!("imports"), at("scenario").open!("shipments")]).toEqual(["function", null, null]);
    expect([at("scenario").covers!("residual"), at("scenario").tip!("residual")]).toEqual([false, "The scenario closes exactly: its total supply includes a balancing term of 109\u00a0kb/d."]);
  });
  it("leaves out totals that the weekly report draws in another way", () => {
    const { at } = of("W");
    expect([at("scenario").covers!("total_supply"), at("scenario").value("total_supply"), at("scenario").covers!("stocks_end")]).toEqual([false, null, true]);
    expect(at("scenario").tip!("total_supply")).toContain("Choose monthly");
  });
  it("keeps to two columns beside a second region", () => expect([of("M", "East Coast").group, of("M", "East Coast").columns.length]).toEqual(["East Coast, scenario", 2]));
  it("reads the first period of the balance", () => expect([balanceOf(result, "P1", "DISTILLATE")!.figure("stocks_end"), balanceOf(result, "P2", "JET"), isNothing(-0.0004, "MMbbl"), isNothing(0.3, "kb/d")]).toEqual([{ baseline: 28.4, scenario: 27.2, change: 27.2 - 28.4 }, null, true, false]));
});
