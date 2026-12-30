import { describe, expect, it } from "vitest";
import type { ProductMeta, RegionMeta, Vocab } from "@/app/meta";
import { homeAverage, homeRoute, homeRow, legsOf, partsOf, priceDay, rank, spreadSum, toneOf, type Detail } from "./data";
import { OWN } from "./deal";

const products = [["DISTILLATE", "Distillate fuel oil"], ["DIST_HS", "Distillate, above 500 ppm sulfur", "DISTILLATE"], ["GASOLINE", "Total motor gasoline"], ["GASOLINE_BC", "Blending components", "GASOLINE"], ["CBOB", "Conventional blendstock (CBOB)", "GASOLINE_BC"], ["JET", "Kerosene-type jet fuel"], ["CRUDE", "Crude oil"], ["ETHANOL", "Fuel ethanol"]].map(([id, name, parent]) => ({ id, name, short: name, parent }) as unknown as ProductMeta);
const regions = [["US", "United States"], ["P1", "East Coast", "US"], ["P1A", "New England", "P1"], ["P2", "Midwest", "US"], ["P3", "Gulf Coast", "US"], ["P5", "West Coast", "US"]].map(([id, short, parent]) => ({ id, name: short, short, parent }) as unknown as RegionMeta);
const vocab: Vocab = { products, regions, product: (id) => products.find((p) => p.id === id), region: (id) => regions.find((r) => r.id === id) };

describe("the day of the prices", () => {
  it("is the newest one while the date on screen has not come yet, as in forecast mode", () => {
    expect(priceDay("2027-01-31", null, "2026-12-29")).toBeNull();
    expect(priceDay("2026-11-30", null, "2026-12-29")).toBe("2026-11-30");
    expect(priceDay(null, null, "2026-12-29")).toBeNull();
    // A view of the past ends on its own day.
    expect(priceDay("2023-03-31", "2023-03-01", "2026-12-29")).toBeNull();
    expect(priceDay("2022-12-31", "2023-03-01", "2026-12-29")).toBe("2022-12-31");
  });
});

describe("the price that belongs to a product and region", () => {
  it("is the one quoted there, for grades and parts of a region too", () => {
    expect(homeRow(vocab, "DISTILLATE", "P1")).toEqual({ id: "ULSD_NYH" });
    expect(homeRow(vocab, "DIST_HS", "P1A")).toEqual({ id: "ULSD_NYH" });
    expect(homeRow(vocab, "CBOB", "P5")).toEqual({ id: "GASOLINE_LA" });
    expect(homeRow(vocab, "CRUDE", "P2")).toEqual({ id: "WTI" });
  });
  it("is known before the names have loaded, so that the wrong price is never asked for", () => {
    const none: Vocab = { products: [], regions: [], product: () => undefined, region: () => undefined };
    expect(homeRow(none, "DISTILLATE", "P1")).toEqual({ id: "ULSD_NYH" });
    expect(homeRow(none, "JET", "P1")).toEqual({ id: "JET_USGC" });
  });
  it("is the nearest market when nobody publishes one there, and the screen says so", () => {
    expect(homeRow(vocab, "DISTILLATE", "P2")).toEqual({ id: "ULSD_USGC", note: "No public diesel price in the Midwest, so the Gulf Coast price is selected." });
    expect(homeRow(vocab, "JET", "P1").note).toBe("No public jet fuel price on the East Coast, so the Gulf Coast price is selected.");
    expect(homeRow(vocab, "ETHANOL", "P1")).toEqual({ id: "WTI", note: "BARREL has no public price for fuel ethanol, so WTI is selected." });
    // The whole country has no price of its own. The largest market stands for it without a warning.
    expect(homeRow(vocab, "GASOLINE", "US")).toEqual({ id: "GASOLINE_USGC", note: undefined });
  });
  it("is an older one on a date when the usual one had not started", () => {
    const row = (id: string, short: string) => ({ id, short }), group = (id: string, ...rows: { id: string; short: string }[]) => ({ id, rows });
    const board = { groups: [group("crude", row("WTI", "WTI")), group("gasoline", row("GASOLINE_NYH", "NYH gasoline"), row("GASOLINE_USGC", "USGC gasoline")), group("diesel", row("HEATING_OIL_NYH", "NYH heating oil"))] } as unknown as Parameters<typeof homeRow>[3];
    expect(homeRow(vocab, "DISTILLATE", "P1", board)).toEqual({ id: "HEATING_OIL_NYH", note: "No public diesel price on the East Coast on this date, so NYH heating oil is selected." });
    expect(homeRow(vocab, "JET", "US", board)).toEqual({ id: "WTI", note: "No public jet fuel price on this date, so WTI is selected." });
    expect(homeRow(vocab, "GASOLINE", "P1", board)).toEqual({ id: "GASOLINE_NYH" });
  });
  it("sets the usual route, and leaves a side open that has no public price", () => {
    expect(homeRoute(vocab, "DISTILLATE", "P1B")).toEqual({ from: "ULSD_USGC", to: "ULSD_NYH" });
    expect(homeRoute(vocab, "GASOLINE", "P5")).toEqual({ from: "GASOLINE_USGC", to: "GASOLINE_LA" });
    expect(homeRoute(vocab, "JET", "P1")).toEqual({ from: "JET_USGC", to: OWN });
    expect(homeRoute(vocab, "ETHANOL", "P2")).toEqual({ from: OWN, to: OWN });
  });
});

describe("the averages of the public edition", () => {
  it("open on the product in the top bar, for its grades too", () => {
    expect(["DISTILLATE", "DIST_HS", "GASOLINE", "CBOB", "JET", "ETHANOL"].map((p) => homeAverage(vocab, p).id)).toEqual(["ULSD", "ULSD", "GASOLINE", "GASOLINE", "JET", "CRUDE"]);
  });
  it("are dashed from the first month that EIA estimated, without a gap", () => {
    const line = { id: "ULSD", name: "Diesel", unit: "$/gal", dates: ["2022-02-28", "2022-03-31", "2022-04-30", "2022-05-31"], values: [2.5, 3, 3.5, 4] };
    expect(partsOf(line, "2022-04-30").map((l) => [l.data_class, l.dates, l.values])).toEqual([["REPORTED", ["2022-02-28", "2022-03-31"], [2.5, 3]], ["ESTIMATED", ["2022-03-31", "2022-04-30", "2022-05-31"], [3, 3.5, 4]]]);
    expect(partsOf(line, "2022-01-31").map((l) => [l.data_class, l.dates.length])).toEqual([["ESTIMATED", 4]]);
    expect(partsOf(line, undefined)).toEqual([line]);
  });
});

describe("a percentile", () => {
  it("never rounds up to a record", () => {
    expect([null, 0, 0.4, 2.5, 71.38, 99.4, 99.92, 100].map(rank)).toEqual(["n/r", "lowest", "under 1st", "3rd", "71st", "over 99th", "over 99th", "highest"]);
  });
  it("is shaded only near the ends", () => {
    expect([null, 3, 9, 50, 91, 98].map(toneOf)).toEqual([undefined, "lower", "low", undefined, "high", "higher"]);
  });
});

describe("the parts of a spread", () => {
  const leg = (id: string, weight: number, value: number, unit: string) => ({ id, name: id, weight, price: { value, unit, data_class: "REPORTED", ref: `series:${id}`, note: null }, flags: [] });
  // Invented prices. The daily spot prices belong to others, so no real one stands in a stored file.
  const crack = { row: { name: "3-2-1", unit: "$/bbl", value: 28.8, date: "2026-12-22", formula: "(2 × gasoline + 1 × ULSD) ÷ 3 − WTI", note: "" }, legs: [leg("gasoline", 2 / 3, 2.5, "$/gal"), leg("ULSD", 1 / 3, 3.2, "$/gal"), leg("WTI", -1, 86, "$/bbl")] } as unknown as Detail;
  it("are in the unit of the spread, so that they add up to it", () => {
    const legs = legsOf(crack);
    expect(legs.map((l) => `${l.sign}${l.part}`)).toEqual(["+2/3", "+1/3", "\u2212"]);
    expect(legs[0]!.value).toBeCloseTo(105, 6);
    expect(crack.legs.reduce((sum, l, i) => sum + l.weight * legs[i]!.value!, 0)).toBeCloseTo(28.8, 6);
  });
  it("open their own sources from the sum", () => {
    const sum = spreadSum(crack)();
    expect(sum).toMatchObject({ title: "3-2-1, 22 Dec 2026", value: 28.8, unit: "$/bbl", formula: "(2 × gasoline + 1 × ULSD) ÷ 3 − WTI" });
    expect(sum.inputs.map((i) => [i.label, i.ref])).toEqual([["Plus 2/3 of gasoline", "series:gasoline"], ["Plus 1/3 of ULSD", "series:ULSD"], ["Minus WTI", "series:WTI"]]);
  });
});
