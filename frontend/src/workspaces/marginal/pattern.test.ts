import { describe, expect, it } from "vitest";
import type { Flow, Network } from "./data";
import { fromText, inRegion, isUsed, leadOf, money, optionText, ordered, patternOnMap, regionOf, shiftScale, startsOf, valueOnMap, whyText, type Region } from "./pattern";

const amount = (value: number | null, unit = "kb/d") => ({ value, unit, data_class: "SCENARIO", ref: null, period: null, note: null });
const NAMES: Record<string, string> = { P1: "East Coast", P2: "Midwest", P3: "Gulf Coast", P5: "West Coast" };
const flow = (id: string, moved: number | null, then: number, more: Partial<Record<keyof Flow, unknown>> = {}) => {
  const [pair, mode = "marine"] = id.startsWith("TR:") ? [id] : id.split(":"), [from, to] = pair!.split(">") as [string, string];
  return { id, kind: id.startsWith("TR:") ? "import" : "domestic", origin: { id: from, name: NAMES[from] ?? from.slice(3) }, destination: { id: to, name: NAMES[to] }, mode, actual: amount(moved), optimised: amount(then), change: amount(then - (moved ?? 0)), ...more } as unknown as Flow;
};
const flows = [flow("P3>P1:pipeline", 631, 624), flow("TR:Eastern Canada>P1", 98, 105), flow("TR:India>P1", 0, 0), flow("P3>P5:pipeline", 41, 32), flow("TR:Western Canada>P5", 12, 30), flow("P2>P3:marine", null, 0)];

describe("the list of movements", () => {
  it("keeps the movements into one region together, with the region on screen first and the largest change on top", () => {
    expect(ordered(flows, "US").map((f) => f.id)).toEqual(["P3>P1:pipeline", "TR:Eastern Canada>P1", "TR:India>P1", "P2>P3:marine", "TR:Western Canada>P5", "P3>P5:pipeline"]);
    expect(ordered(flows, "P5").map((f) => f.destination.id)).toEqual(["P5", "P5", "P1", "P1", "P1", "P3"]);
    expect(ordered(flows, "P1B")[0]!.destination.id).toBe("P1");
  });

  it("leaves out routes that stay empty, and never takes a missing figure for barrels", () => {
    expect(flows.filter(isUsed).map((f) => f.id)).toEqual(["P3>P1:pipeline", "TR:Eastern Canada>P1", "P3>P5:pipeline", "TR:Western Canada>P5"]);
  });

  it("names a movement without its destination", () => {
    expect(flows.map(fromText)).toEqual(["Gulf Coast, pipeline", "Eastern Canada", "India", "Gulf Coast, pipeline", "Western Canada", "Midwest, water"]);
    expect(optionText({ id: "draw:P5", name: "Draw more from stocks: West Coast" } as Region["options"][number], flows)).toBe("Draw more from stocks");
  });

  it("puts zero on the scale of the changes, and draws none when nothing changes", () => {
    const scale = shiftScale(flows)!;
    expect(scale.ticks).toContain(0);
    expect(scale.min).toBeLessThan(-9);
    expect(scale.max).toBeGreaterThan(18);
    expect(shiftScale([flow("P3>P1:pipeline", 600, 600)])).toBeNull();
  });
});

describe("the map", () => {
  it("shows the changes alone, without those that are small beside the largest", () => {
    const { alone, movements } = patternOnMap({ flows: [...flows, flow("P1>P2:pipeline", 93, 93.6)] });
    expect(alone).toBe(true);
    expect(movements).toEqual({ "P3>P1:pipeline": { base: 631, scenario: 624 }, "TR:Eastern Canada>P1": { base: 98, scenario: 105 }, "P3>P5:pipeline": { base: 41, scenario: 32 }, "TR:Western Canada>P5": { base: 12, scenario: 30 } });
  });

  it("shades the regions from the smallest saving to the largest", () => {
    const region = (id: string, value: number | null) => ({ id, one_more: { value: amount(value, "$/bbl") } }) as unknown as Region;
    const { regions } = valueOnMap({ regions: [region("P1", 2.14), region("P3", -0.97), region("P4", 5.47), region("P5", null)] }, (token) => token);
    expect(regions).toMatchObject({ P1: { text: "2.14" }, P3: { text: "\u22120.97" }, P4: { text: "5.47" } });
    expect(regions.P5).toBeUndefined();
    expect(regions.P3!.color).not.toBe(regions.P4!.color);
    expect(new Set(Object.values(valueOnMap({ regions: [region("P1", 1), region("P2", 1)] }, (t) => t).regions).map((r) => r.color)).size).toBe(1);
  });
});

describe("the large figure", () => {
  const net = (totals: Record<string, number | null>) => ({ totals: Object.fromEntries(["actual", "optimised", "saving", "demand_cost", "demand_per_bbl"].map((k) => [k, totals[k] === undefined ? null : amount(totals[k]!, "$ million")]).concat([["saving_pct", (totals.saving_pct ?? null) as never]])) }) as unknown as Network;
  it("is the saving, the cost of a change in demand, or the cost within the reader's limits", () => {
    expect(leadOf(net({ actual: 117.6, optimised: 108.8, saving: 8.8, saving_pct: 7.5 }))).toMatchObject({ what: "saving", text: "$8.8 million", words: "7.5% less than the month" });
    expect(leadOf(net({ actual: -27, optimised: -112.1, saving: 85.1 }))).toMatchObject({ text: "$85.1 million", words: "less than the month" });
    expect(leadOf(net({ actual: 117.6, optimised: 133, demand_cost: 24.2 }))).toMatchObject({ what: "demand", text: "+$24.2 million" });
    expect(leadOf(net({ actual: 117.6, optimised: 140.4, saving: -22.8, saving_pct: -19 }))).toMatchObject({ what: "pattern", text: "$140 million" });
  });

  it("writes amounts of money with one decimal below a hundred million", () => {
    expect([money(8.802), money(117.65), money(-3.2), money(0.04, true), money(24.17, true), money(null)]).toEqual(["$8.8 million", "$118 million", "\u2212$3.2 million", "$0.0 million", "+$24.2 million", "n/r"]);
  });
});

describe("the words about a region and a limit", () => {
  it("says what a barrel is worth where a way starts, once for each region and never for an import", () => {
    const way = (id: string, trip: number, delivered: number) => ({ id, trip, delivered }) as Region["options"][number];
    const starts = startsOf({ options: [way("P3>P1:pipeline", 3.11, 2.14), way("TR:Eastern Canada>P1", 2.14, 2.14), way("P2>P3:marine", 4.41, 7.18), way("draw:P1", 20, 20), way("P3>P5:pipeline", 5.21, 4.24)] }, flows);
    expect(starts.map(([name, value]) => [inRegion(name), Number(value.toFixed(2))])).toEqual([["on the Gulf Coast", -0.97], ["in the Midwest", 2.77]]);
  });

  it("leaves out of a reason what the columns before it say", () => {
    expect(whyText("At its limit. Highest observed month in five years, June 2025. This is not a capacity. One more barrel of room would save $3.26.")).toBe("Highest observed month in five years, June 2025. This is not a capacity.");
    expect(whyText("Kept. Those barrels serve different places. One barrel less of this rule would save $7.49.")).toBe("Those barrels serve different places.");
    expect(whyText("At its minimum. Your minimum. Each barrel costs $1.95 more than the model's next best way.")).toBe("Your minimum. Each barrel costs $1.95 more than the model's next best way.");
  });
});

it("knows the region of the model that a choice belongs to", () => expect(["P1", "P1B", "P5", "US", "CUSHING"].map(regionOf)).toEqual(["P1", "P1", "P5", null, null]));
