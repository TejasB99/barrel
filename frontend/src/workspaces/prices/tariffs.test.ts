import { describe, expect, it } from "vitest";
import { filing, tripDays, trips, type Tariff } from "./tariffs";

const units = (bbl: number) => ({ bbl, gal: bbl / 42, cents: bbl / 0.42 });
const COLONIAL: Tariff = {
  route: "P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN", name: "Colonial Pipeline, Houston, TX to Linden, NJ", pipeline: "Colonial Pipeline", trip: "Houston, TX to Linden, NJ", fits: true, products: ["DISTILLATE"],
  cost: units(3.7031), typical: units(3.52), lowest: units(3.52), highest: units(3.52), loss_charge: units(0.1831), loss_pct: null, days: 18.5, days_low: 14, days_high: 24, days_class: "REPORTED",
  effective: "2026-09-01", data_class: "DERIVED", how: "Posted rate.", sources: [{ id: "COL", publisher: "Colonial Pipeline Company", title: "FERC No. 99.95.0", url: "https://example.com/tariff.pdf", date: "2026-07-31" }],
};
const LAUREL: Tariff = { ...COLONIAL, route: "LAUREL", name: "Laurel, Toledo, OH to Reading, PA", pipeline: "Laurel", trip: "Toledo, OH to Reading, PA", fits: false, cost: units(5.13), typical: units(5.13), lowest: units(4.19), highest: units(5.13), loss_charge: null, data_class: "REPORTED", days_class: "SCENARIO" };

describe("filed tariffs", () => {
  it("lists the trip between the two places first, with what it costs", () => {
    expect(trips([COLONIAL, LAUREL], "cents")).toEqual([
      { value: "", label: "None", brief: "Choose" },
      { value: COLONIAL.route, label: COLONIAL.name, brief: "Colonial Pipeline", group: "Joins these two places", hint: "8.82 c/gal" },
      { value: "LAUREL", label: "Toledo, OH to Reading, PA", brief: "Laurel", group: "Laurel", hint: "12.21 c/gal" },
    ]);
  });
  it("shows the parts of a tariff, its document and where the days come from", () => {
    const c = filing(COLONIAL, "cents");
    expect(c.inputs.map((i) => i.label)).toEqual(["Tariff", "Charge for losses"]);
    expect(c.inputs.reduce((sum, i) => sum + i.value!, 0)).toBeCloseTo(c.value!, 6);
    expect(c).toMatchObject({ data_class: "DERIVED", basis: "Added up from the pipeline's public tariff.", title: "Colonial Pipeline, Houston, TX to Linden, NJ. In force from 1 Sep 2026", sources: [{ publisher: "Colonial Pipeline Company", date: "31 Jul 2026" }] });
    expect(filing(LAUREL, "bbl").inputs.map((i) => i.value)).toEqual([5.13, 4.19, 5.13]);
    expect(filing(LAUREL, "bbl")).toMatchObject({ data_class: "REPORTED", basis: "Copied from the pipeline's public tariff." });
    expect(tripDays(COLONIAL)).toContain("18.5 days (14 to 24, as published)");
    expect(tripDays(LAUREL)).toContain("BARREL's assumption");
    expect(tripDays({ ...LAUREL, days: null })).toBe("");
  });
});
