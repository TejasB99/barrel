import { describe, expect, it } from "vitest";
import type { Schema } from "../api/client";
import { DEVIATION, MAGNITUDE } from "./flat/ink";
import { MEASURE_IDS, aboutOf, classOf, colourAt, edgeTexts, lastBefore, missingWhy, nameOf, playMeasure, readMeasure, seriesOf, type MeasureId, type More } from "./measures";
import fixture from "./measures.fixture.json";
import shocked from "./scenario.fixture.json";

type Answer = Schema<"RegionsResponse">;
const distillate = fixture.distillate as unknown as Answer, crude = fixture.crude as unknown as Answer;
const board = fixture.board as unknown as Schema<"TightnessBoard">, playback = fixture.playback as unknown as Schema<"Playback">;
const nowcast = fixture.nowcast as unknown as Schema<"NowcastResponse">, result = shocked.result as unknown as NonNullable<More["result"]>;
const region = (id: string) => distillate.regions.find((r) => r.id === id)!;

/** A forecast as the server sends it, with a change that grows by the same amount each week. */
const fan = (region: string, change: number): Schema<"FanResponse"> => ({ available: true, product: "DISTILLATE", region, points: [1, 4, 8].map((horizon) => ({ horizon, date: `2027-01-${horizon + 10}`, change: change * horizon, value: { value: 30 + change * horizon, unit: "MMbbl", ref: `forecast:${region}@${horizon}` } })) }) as unknown as Schema<"FanResponse">;

describe("figures on the map", () => {
  /** Where the API keeps each measure. */
  const source: Record<Exclude<MeasureId, "tightness" | "next" | "ahead" | "scenario">, (r: Schema<"RegionSummary">) => number | null | undefined> = {
    normal: (r) => r.stocks?.deviation_pct, stocks: (r) => r.stocks?.value, change: (r) => r.stocks?.change, imports: (r) => r.imports?.value, exports: (r) => r.exports?.value, days: (r) => r.days_supply?.value, cover: (r) => r.days_cover?.value, runs: (r) => r.utilization?.value,
    production: (r) => r.production?.value, demand: (r) => r.product_supplied?.value, surplus: (r) => r.production_cover, receipts: (r) => r.net_receipts?.value,
  };

  it("equal the answer of the API to the last digit, in every region", () => {
    for (const answer of [distillate, crude]) for (const id of Object.keys(source) as (keyof typeof source)[]) {
      const shown = readMeasure(id, answer);
      for (const [code, reading] of Object.entries(shown?.regions ?? {})) expect(reading.value).toBe(source[id](answer.regions.find((r) => r.id === code)!));
    }
    const shown = readMeasure("tightness", distillate, { board })!;
    for (const cell of board.cells) if (cell.region in shown.regions) expect(shown.regions[cell.region]!.value).toBe(cell.score);
    expect(Object.keys(shown.regions)).toHaveLength(7);
  });

  it("give the estimate for the next report as the API sent it, and say that it is one", () => {
    for (const answer of [distillate, crude]) {
      const { regions, period } = readMeasure("next", answer, { nowcast })!, rows = nowcast.rows.filter((r) => r.product === answer.product && r.measure === "stocks");
      expect(Object.keys(regions)).toEqual(["P1", "P2", "P3", "P4", "P5"]);
      for (const { region: code, change, estimate } of rows) if (code !== "US") expect(regions[code]).toMatchObject({ value: change, ref: estimate!.ref, detail: expect.stringMatching(/^to .+, estimate$/) });
      expect(period).toBe(nowcast.week);
    }
    expect(classOf("measure", "next")).toBe("estimated");
    expect(classOf("measure", "normal")).toBe("observed");
  });

  it("give the forecast of four weeks as the server made it, and no other horizon", () => {
    const shown = readMeasure("ahead", distillate, { fans: [fan("P1", -0.5), fan("P3", 0.25)] })!;
    expect(shown.regions.P1).toMatchObject({ value: -2, text: "\u22122.00 MMbbl", detail: "to 28.0\u00a0MMbbl, forecast", ref: "forecast:P1@4", color: DEVIATION[1] });
    expect([Object.keys(shown.regions), shown.period, shown.scale.ends]).toEqual([["P1", "P3"], "2027-01-14", ["draw", "build"]]);
    expect(classOf("measure", "ahead")).toBe("estimated");
    expect(readMeasure("ahead", { ...distillate, product: "JET" }, { fans: [fan("P1", -0.5)] })).toBeNull();
    expect(missingWhy("ahead", distillate, { fans: [{ ...fan("P1", 0), available: false, reason: "No forecast here." }] })).toBe("No forecast here.");
  });

  it("give the effect of the scenario on the last day, under its own name", () => {
    const { title, regions, period } = readMeasure("scenario", distillate, { result })!;
    expect(title).toMatch(/^Scenario/);
    expect(readMeasure("scenario", distillate, { result })!.map.isScenario).toBe(true);
    expect(readMeasure("normal", distillate)!.map.isScenario).toBeUndefined();
    expect(period).toBe(result.overlay.end);
    for (const cell of result.overlay.cells) if (cell.product === "DISTILLATE" && cell.region !== "US") expect(regions[cell.region]).toMatchObject({ value: cell.end_change, detail: expect.stringMatching(/, scenario$/) });
    expect(readMeasure("scenario", distillate)).toBeNull();
    const [cell] = result.overlay.cells.filter((c) => c.product === "DISTILLATE" && c.region === "P1"), alone = { ...result, overlay: { ...result.overlay, cells: [cell!] } };
    expect(readMeasure("scenario", distillate, { result: alone })!.regions.P4).toMatchObject({ value: 0, detail: "no change, scenario" });          // the scenario leaves it alone, and that is known
  });

  it("use the parts of the East Coast where EIA reports them, and the whole where it does not", () => {
    expect(Object.keys(readMeasure("normal", distillate)!.regions)).toEqual(["P1A", "P1B", "P1C", "P2", "P3", "P4", "P5"]);
    expect(Object.keys(readMeasure("days", distillate)!.regions)).toEqual(["P1", "P2", "P3", "P4", "P5"]);
    expect(Object.keys(readMeasure("normal", crude)!.regions)).toEqual(["P1", "P2", "P3", "P4", "P5"]);
  });

  it("count exports and shipments in days of cover, so a region that ships much looks less well supplied", () => {
    const [supply, cover] = [readMeasure("days", distillate)!, readMeasure("cover", distillate)!].map((m) => m.regions.P3!);
    expect([supply!.text, cover!.text]).toEqual(["53.1\u00a0days", "14.4\u00a0days"]);
    expect(cover!.ref).toBe("balance:M.DISTILLATE.P3.days_cover@2026-09-30");
  });

  it("show a deficit below 100% and a surplus above it, against what the product is needed for", () => {
    const { regions, scale, period, title } = readMeasure("surplus", distillate)!;
    expect(regions.P1).toMatchObject({ text: "26.2%", detail: "of implied demand", color: DEVIATION[0] });
    expect(regions.P2).toMatchObject({ text: "90.6%", color: DEVIATION[3] });
    expect(regions.P3).toMatchObject({ text: "364.2%", color: DEVIATION[6] });
    expect([title, scale.ends, period]).toEqual(["Production against demand", ["deficit", "surplus"], "2026-09-30"]);
    expect(readMeasure("surplus", crude)!).toMatchObject({ title: "Output against refinery runs", regions: { P4: { detail: "of refinery runs" } } });
    expect(aboutOf("surplus", "ETHANOL")).toContain("blending and other use");
    expect(aboutOf("surplus", "DISTILLATE")).toContain("implied demand");
    // Residual fuel on the Gulf Coast: hardly anybody uses it there, so its share runs into the thousands.
    const much = structuredClone(distillate);
    much.regions.find((r) => r.id === "P3")!.production_cover = 1132.6;
    expect(readMeasure("surplus", much)!.regions.P3).toMatchObject({ text: "11 times", detail: "implied demand", value: 1132.6 });
  });

  it("leave out a region without a value and never show zero for it", () => {
    const gap = structuredClone(distillate);
    gap.regions.find((r) => r.id === "P4")!.stocks = null;
    gap.regions.find((r) => r.id === "P1B")!.stocks!.deviation_pct = null;
    const shown = readMeasure("normal", gap)!;
    expect(shown.regions).not.toHaveProperty("P4");
    expect(shown.map.regions).not.toHaveProperty("P1B");
    expect(shown.regions).not.toHaveProperty("P1"); // The whole coast must not stand in for a missing part.
  });

  it("are written with their sign, their unit and the figure behind them", () => {
    const at = readMeasure("normal", distillate)!.regions.P1B!;
    expect(region("P1B").stocks!.deviation_pct).toBeLessThan(-25);
    expect(at.text).toBe("−27.5%");
    expect(at.detail).toBe("12.7\u00a0MMbbl");
    expect(at.ref).toBe("series:W.stocks_end.DISTILLATE.P1B@2026-12-18~vs_avg");
    expect(readMeasure("tightness", distillate, { board })!.regions.P1B).toMatchObject({ text: "90", detail: "Very tight" });
  });

  it("say so when one region's figure is older than the rest", () => {
    const late = structuredClone(distillate);
    late.regions.find((r) => r.id === "P4")!.days_supply!.period = "2026-07-31";
    const shown = readMeasure("days", late)!;
    expect(shown.period).toBe("2026-09-30");
    expect(shown.regions.P4!.detail).toContain("Jul 2026");
    expect(shown.regions.P3!.detail).not.toContain("2026");
  });

  it("explain what is not offered", () => {
    expect(missingWhy("normal", distillate)).toBeNull();
    expect(missingWhy("demand", crude)).toContain("no final use");
    expect(missingWhy("runs", distillate)).toBeNull();
    // Not loaded is not the same as not there.
    expect(missingWhy("next", distillate)).toBeNull();
    expect(missingWhy("next", { ...distillate, product: "ETHANOL" }, { nowcast })).toContain("no weekly estimate");
    expect(missingWhy("scenario", distillate)).toBe("No scenario is active.");
    expect(missingWhy("scenario", distillate, { resting: "Harvey" })).toContain("the past has none");
    expect(missingWhy("scenario", distillate, { result })).toBeNull();
    expect(nameOf("production", "CRUDE")).toBe("Refinery inputs");
    const part = { ...distillate, regions: distillate.regions.map((r) => ({ ...r, production_cover: null })) };
    expect(readMeasure("surplus", part)).toBeNull();
    expect(missingWhy("surplus", part)).toContain("count twice");
  });
});

describe("colours", () => {
  it("are grey in the middle, red for low stocks and teal for high ones", () => {
    const { scale } = readMeasure("normal", distillate)!;
    expect([-40, -20, -10, 0, 4.9, 10, 20, 40].map((v) => DEVIATION.indexOf(colourAt(scale, v) as never))).toEqual([0, 1, 2, 3, 3, 4, 5, 6]);
  });
  it("put a tight market on the red side, by the bands of the server", () => {
    const { scale, regions } = readMeasure("tightness", distillate, { board })!;
    for (const cell of board.cells) if (cell.region in regions) {
      const place = ["very_loose", "loose", "balanced", "tight", "very_tight"].indexOf(cell.band!);
      expect(regions[cell.region]!.color).toBe(scale.colours[place]);
    }
    expect(colourAt(scale, 99)).toBe(DEVIATION[0]);
  });
  it("use one hue for sizes, with round steps", () => {
    const { scale } = readMeasure("production", distillate)!;
    expect(scale.colours).toBe(MAGNITUDE);
    expect(scale.edges).toEqual([500, 1000, 1500, 2000, 2500]);
    expect(readMeasure("production", crude)!.scale.edges).toEqual([2000, 4000, 6000, 8000, 10000]);
  });
  it("write all edges of a key with the same decimals", () => {
    const of = (...edges: number[]) => edgeTexts({ edges });
    // 3 * 0.2 is 0.6000000000000001 in a computer.
    expect(of(...[-5, -3, -1, 1, 3, 5].map((k) => k * 0.2))).toEqual(["\u22121.0", "\u22120.6", "\u22120.2", "0.2", "0.6", "1.0"]);
    expect([of(500, 1000, 1500), of(0.25, 0.75, 1.25)]).toEqual([["500", "1,000", "1,500"], ["0.25", "0.75", "1.25"]]);
  });
  it("have one edge fewer than colours, in rising order", () => {
    for (const id of MEASURE_IDS) {
      const scale = readMeasure(id, distillate, { board, nowcast, result, fans: [fan("P1", -0.5)] })!.scale;
      expect(scale.edges).toHaveLength(scale.colours.length - 1);
      expect([...scale.edges].sort((a, b) => a - b)).toEqual(scale.edges);
    }
  });
});

describe("history", () => {
  it("shows the same figures in its last week as the map at rest", () => {
    for (const id of ["normal", "stocks", "change", "runs"] as const) {
      const rest = readMeasure(id, distillate)!, played = playMeasure(id, playback, playback.dates.length - 1, rest.scale);
      expect(Object.keys(played.regions)).toEqual(Object.keys(rest.regions));
      for (const [code, { value, text, color }] of Object.entries(rest.regions)) {
        // The playback answer rounds to four decimals, to stay small.
        expect(played.regions[code]!.value).toBeCloseTo(value, 3);
        expect(played.regions[code]).toMatchObject({ text, color });
      }
    }
  });

  it("uses a month from the day it has ended, and never a figure that is too old", () => {
    const scale = readMeasure("days", distillate)!.scale, history = { freq: "M" as const, dates: ["2026-08-31", "2026-09-30", "2026-10-31"], regions: { P2: [20, 21, null], P3: [40, null, 42] } };
    const at = (date: string) => playMeasure("days", { ...playback, dates: [date] }, 0, scale, history).regions;
    expect(at("2026-10-02")).toMatchObject({ P2: { value: 21 } });
    expect(at("2026-10-02")).not.toHaveProperty("P3");
    expect(at("2026-09-25").P3!.value).toBe(40);
    expect(at("2027-03-05")).toEqual({});
  });

  it("keeps the words beside a share while months go by", () => {
    const scale = readMeasure("surplus", distillate)!.scale, history = { freq: "M" as const, dates: ["2026-09-30"], regions: { P1: [26.2], P3: [1040], P4: [null] } };
    const { regions } = playMeasure("surplus", { ...playback, dates: ["2026-10-02"] }, 0, scale, history);
    expect(regions).toMatchObject({ P1: { text: "26.2%", detail: "of implied demand" }, P3: { text: "10 times", detail: "implied demand" } });
    expect(regions).not.toHaveProperty("P4");
  });

  it("asks for the series that the API names, because crude imports have a name of their own", () => {
    expect(seriesOf("imports", distillate)[0]).toBe("W.imports.DISTILLATE.P1");
    expect(seriesOf("imports", crude)).toEqual(["P1", "P2", "P3", "P4", "P5"].map((r) => `W.commercial_imports.CRUDE.${r}`));
    expect(seriesOf("production", crude)[2]).toBe("W.refinery_inputs.CRUDE.P3");
  });

  it("has no estimate and no scenario in the past", () => {
    for (const id of ["next", "scenario"] as const) expect(playMeasure(id, playback, 0).regions).toEqual({});
  });

  it("finds the last entry on or before a date", () => {
    const dates = ["2026-01-02", "2026-01-09", "2026-01-16"];
    expect(["2025-12-31", "2026-01-02", "2026-01-08", "2026-01-09", "2027-01-01"].map((d) => lastBefore(dates, d))).toEqual([-1, 0, 0, 1, 2]);
  });
});
