import { describe, expect, it } from "vitest";
import { balanceGap, inPlace, laterDate, titleOf, type ProductMeta, type RegionMeta, type Vocab } from "./meta";
import type { Freq } from "./store";

const PADDS = ["US", "P1", "P2", "P3", "P4", "P5"], SUB = ["P1A", "P1B", "P1C"];
const region = (id: string, name: string, short: string, parent: string | null) => ({ id, name, short, parent }) as RegionMeta;
const product = (id: string, name: string, parent: string | null, monthly: string[], weekly: string[], stocks: string[]) =>
  ({ id, name, short: name, parent, monthly_regions: monthly, weekly_regions: weekly, stock_regions: stocks }) as ProductMeta;

const regions = [
  region("US", "United States", "US", null), region("P1", "East Coast (PADD 1)", "East Coast", "US"), region("P1A", "New England (PADD 1A)", "New England", "P1"),
  region("P1B", "Central Atlantic (PADD 1B)", "Central Atlantic", "P1"), region("P1C", "Lower Atlantic (PADD 1C)", "Lower Atlantic", "P1"), region("P2", "Midwest (PADD 2)", "Midwest", "US"),
  region("P3", "Gulf Coast (PADD 3)", "Gulf Coast", "US"), region("P4", "Rocky Mountain (PADD 4)", "Rocky Mountain", "US"), region("P5", "West Coast (PADD 5)", "West Coast", "US"),
];
const products = [
  product("GASOLINE", "Total motor gasoline", null, PADDS, PADDS, [...PADDS, ...SUB]), product("GASOLINE_BC", "Motor gasoline blending components", "GASOLINE", PADDS, PADDS, PADDS),
  product("RBOB", "Reformulated blendstock (RBOB)", "GASOLINE_BC", PADDS, PADDS, PADDS), product("GTAB", "Gasoline treated as blendstock (GTAB)", "GASOLINE_BC", [], [], PADDS), product("GASOLINE_RFG", "Reformulated motor gasoline", "GASOLINE", PADDS.filter((r) => r !== "P4"), [], PADDS),
  product("DIST_HS", "Distillate, above 500 ppm sulfur", null, PADDS, [], [...PADDS, ...SUB]), product("JET", "Kerosene-type jet fuel", null, PADDS, PADDS, PADDS),
  product("RENEWABLE_DIESEL", "Renewable diesel", null, PADDS, [], []),
];
const vocab: Vocab = { products, regions, product: (id) => products.find((p) => p.id === id), region: (id) => regions.find((r) => r.id === id) };
const gap = (p: string, r: string, f: Freq) => { const g = balanceGap(vocab, p, r, f); return g && [g.reason, g.fix?.label, g.fix?.patch]; };

describe("a view without a balance", () => {
  it("is not a gap where there is a balance", () => expect([gap("GASOLINE", "P1", "W"), gap("RBOB", "P1", "M"), gap("RBOB", "P1", "W"), gap("RBOB", "P9", "M")]).toEqual([null, null, null, null]));
  it("offers the other frequency first", () => {
    expect(gap("DIST_HS", "P1", "W")).toEqual(["BARREL balances distillate, above 500 ppm sulfur, by month only.", "Show monthly", { freq: "M" }]);
  });
  it("offers the region around a sub-region, with the frequency that exists there", () => {
    expect(gap("GASOLINE", "P1A", "M")).toEqual(["EIA publishes inventories but no balance for total motor gasoline in New England.", "Show East Coast", { region: "P1" }]);
    expect(gap("DIST_HS", "P1C", "W")).toEqual(["EIA publishes inventories but no balance for distillate, above 500 ppm sulfur, in the Lower Atlantic.", "Show East Coast, monthly", { region: "P1", freq: "M" }]);
    expect(gap("RENEWABLE_DIESEL", "P1A", "W")).toEqual(["BARREL has no figures for renewable diesel in New England.", "Show East Coast, monthly", { region: "P1", freq: "M" }]);
    expect(gap("GASOLINE_RFG", "P4", "M")).toEqual(["EIA publishes inventories but no balance for reformulated motor gasoline in the Rocky Mountain region.", "Show the United States", { region: "US" }]);
  });
  it("offers the wider product for a grade that has inventories only", () => {
    expect(gap("GTAB", "P1", "M")).toEqual(["EIA publishes inventories but no balance for gasoline treated as blendstock (GTAB).", "Show motor gasoline blending components", { product: "GASOLINE_BC" }]);
    expect(gap("GTAB", "P1", "W")?.slice(1)).toEqual(["Show motor gasoline blending components", { product: "GASOLINE_BC" }]);
  });
  it("offers inventories where the screen has nothing at all", () => expect(gap("RBOB", "P1A", "W")).toEqual(["BARREL has no figures for reformulated blendstock (RBOB) in New England.", "Show East Coast", { region: "P1" }]));
  it("offers the first place with a balance when nothing around the choice has one", () => {
    const few = { ...vocab, product: (id: string) => ({ ...vocab.product(id)!, monthly_regions: ["P1", "P3"], weekly_regions: ["P2"], stock_regions: ["P1", "P2", "P3"] }) };
    expect(balanceGap(few, "JET", "US", "M")?.fix).toEqual({ label: "Show East Coast", patch: { region: "P1" } });
    expect(balanceGap({ ...few, product: (id) => ({ ...few.product(id), monthly_regions: [] }) }, "JET", "US", "M")?.fix).toEqual({ label: "Show Midwest, weekly", patch: { region: "P2", freq: "W" } });
  });
  it("never offers a view that has no figures", () => {
    for (const p of products) for (const r of regions) for (const f of ["M", "W"] as const) {
      const fix = balanceGap(vocab, p.id, r.id, f)?.fix, to = { product: p.id, region: r.id, freq: f, ...fix?.patch };
      if (fix) expect([p.id, r.id, f, !balanceGap(vocab, to.product, to.region, to.freq) || vocab.product(to.product)!.stock_regions.includes(to.region)]).toEqual([p.id, r.id, f, true]);
    }
  });
});

it("names places as people say them", () => {
  expect(["US", "P3", "P2", "P1A", "P4"].map((id) => inPlace(vocab.region(id)!))).toEqual(["in the United States", "on the Gulf Coast", "in the Midwest", "in New England", "in the Rocky Mountain region"]);
});
it("offers a later date only when the screen is on an earlier one", () => {
  expect(laterDate("2003-01-31", null, "M")).toEqual({ label: "Show the latest month", patch: { at: null } });
  expect([laterDate(null, "2010-01-01", "W")?.label, laterDate(null, null, "W")]).toEqual(["Back to today", null]);
});

describe("the name of a product in a title", () => {
  it("says what the product is", () => {
    expect(titleOf({ short: "Conventional", name: "Conventional motor gasoline" })).toBe("Conventional motor gasoline");
    expect(titleOf({ short: "Distillate", name: "Distillate fuel oil" })).toBe("Distillate");
  });
});
