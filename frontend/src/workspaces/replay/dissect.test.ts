import { describe, expect, it } from "vitest";
import { blankOf, digitsOf, figureOf, figuresOf, headLength, isSigned, leadOf, marksOf, shortDates, spanOf, unitsOf, type Entry, type Report, type StepTable } from "./dissect";

const dates = ["2022-05-06", "2022-05-13", "2022-05-20", "2022-05-27"];
const report = {
  dates, base_index: 1,
  lines: [
    { id: "stocks.DISTILLATE.P1", measure: "stocks", label: "East Coast distillate stocks", unit: "MMbbl", data_class: "REPORTED", values: [23, 22, 24, 25], expected: [null, 22, 22.5, 23], low: [null, 22, 21, 20], high: [null, 22, 24, 26], judged: true, first: null, worst: null, back: null },
    { id: "stocks.DISTILLATE.P1C", measure: "stocks", label: "Lower Atlantic distillate stocks", unit: "MMbbl", data_class: "REPORTED", values: [12, 12, 14, 13], expected: [null, 12, 12, 12], low: null, high: null, judged: true, first: "2022-05-20", worst: "2022-05-20", back: "2022-05-27" },
    { id: "imports.DISTILLATE.P3", measure: "imports", label: "Gulf Coast distillate imports", unit: "kb/d", data_class: "REPORTED", values: [1, 2, 3, 4], expected: [null, 2, 2, 2], low: null, high: null, judged: false, first: null, worst: null, back: null },
  ],
  price_lines: [{ id: "ULSD_NYH_USGC", name: "NYH \u2212 USGC ULSD", unit: "c/gal", kind: "spread", data_class: "DERIVED", days: ["2022-05-05", "2022-05-06", "2022-05-13", "2022-05-16", "2022-05-26"], values: [100, 110, 140, 130, 7], base_index: 2 }],
  steps: [{ id: "prices", tables: [{ title: "Change", columns: [{ label: "Before", unit: null }, { label: "Largest change in 29 days", unit: null }, { label: "Largest change", unit: "times the usual" }], rows: [{ name: "NYH \u2212 USGC ULSD", unit: "c/gal", line: "ULSD_NYH_USGC", cells: [{ value: 140 }, { value: -133 }, { value: 12.5 }] }] }] }],
} as unknown as Report;
const entry = (date: string, lane: string, text: string) => ({ date, lane, text, step: "shock" }) as unknown as Entry;

describe("figures of a report", () => {
  const figures = figuresOf(report);
  it("says in words how far each one went", () => {
    expect([...figures.values()].map((f) => f.status)).toEqual(["Stayed near its path", "Left its path 20 May, back 27 May", "Shown, not judged", "Largest change \u2212133.00 c/gal"]);
  });
  it("compares a price with the last one before the event", () => {
    const price = figures.get("ULSD_NYH_USGC")!;
    expect([price.against, price.lines[0]!.name]).toEqual([[null, null, 140, 140, 140], "140.00 on 13 May 2022"]);
  });
  it("knows which dates the chart will show", () => {
    expect(spanOf(figures.get("ULSD_NYH_USGC")!, report)).toEqual(["2022-05-06", "2022-05-26"]);
    expect(spanOf(figures.get("stocks.DISTILLATE.P1")!, report)).toEqual(["2022-05-06", "2022-05-27"]);
  });
  it("opens a step with the figure that its finding names first", () => {
    const own = [...figures.values()], lead = (finding: string) => leadOf(finding, own)?.id;
    expect(lead("Lower Atlantic distillate stocks went 2 MMbbl above their expected path. East Coast distillate stocks stayed near theirs.")).toBe("stocks.DISTILLATE.P1C");
    expect([lead("No region stands out in the week to 27 May 2022."), leadOf("Nothing", [])]).toEqual(["stocks.DISTILLATE.P1", null]);
  });
  it("finds the figure that an entry of the timeline is about", () => {
    expect(figureOf(entry("2022-05-20", "data", "Lower Atlantic distillate stocks left their expected path."), figures)).toBe("stocks.DISTILLATE.P1C");
    expect(figureOf(entry("2022-05-31", "price", "Largest change: NYH \u2212 USGC ULSD fell 12.34 c/gal."), figures)).toBe("ULSD_NYH_USGC");
    expect(figureOf(entry("2022-05-14", "event", "The storm begins."), figures)).toBeNull();
  });
});

describe("the timeline", () => {
  it("puts entries in rows, and those of one day on one mark", () => {
    const rows = marksOf([entry("2022-05-14", "event", "a"), entry("2022-05-14", "source", "b"), entry("2022-05-20", "data", "c"), entry("2022-05-21", "event", "d")]);
    expect(rows.map((r) => [r.id, r.marks])).toEqual([["event", [{ date: "2022-05-14", entries: [0, 1] }, { date: "2022-05-21", entries: [3] }]], ["data", [{ date: "2022-05-20", entries: [2] }]]]);
  });
});

describe("tables of a report", () => {
  it("writes a sign on changes and distances only", () => {
    type Head = [step: string, label: string, unit: string | null];
    const signed: Head[] = [["shock", "Change", null], ["before", "Difference", "%"], ["stocks", "Gap", "times the band"], ["prices", "After 20 days", null], ["prices", "Largest change in 29 days", null], ["recovery", "Widest gap", null], ["comparison", "Production", "%"], ["stocks", "Contribution", null]];
    const plain: Head[] = [["before", "Stocks", null], ["before", "Rank in five years", "percentile"], ["prices", "Largest change", "times the usual"], ["recovery", "Gap opened, week to", null], ["recovery", "Weeks open", "weeks"], ["stocks", "Expected", null], ["order", "Days after the start", "days"]];
    expect(signed.map((c) => isSigned(...c))).toEqual(signed.map(() => true));
    expect(plain.map((c) => isSigned(...c))).toEqual(plain.map(() => false));
  });
  it("names a unit once: for the table if all rows share it, and for each row otherwise", () => {
    const table = (units: (string | null)[]) => ({ columns: [{ label: "Before", unit: null }, { label: "Gap", unit: "%" }], rows: units.map((unit) => ({ unit, cells: [{ value: 1 }, { value: 2 }] })) }) as unknown as StepTable;
    expect([unitsOf(table(["MMbbl", "MMbbl"])), unitsOf(table(["$/gal", "c/gal", "$/gal"])), unitsOf(table([null]))]).toEqual([["MMbbl"], ["$/gal", "c/gal"], []]);
    expect(["22 September 2017", "31 May 2022", "Yes"].map(shortDates)).toEqual(["22 Sep 2017", "31 May 2022", "Yes"]);
  });
  it("says why a cell is empty, and never leaves it blank", () => {
    const cell = (more: object) => ({ value: null, text: null, data_class: "DERIVED", ref: null, ...more }) as Parameters<typeof blankOf>[1];
    expect([blankOf("Weeks open", cell({}))?.text, blankOf("Weeks open", cell({}))?.tip, blankOf("Times the usual", cell({}))?.tip]).toEqual(["n/a", "The gap was still open in the last week covered here.", "There is too little earlier data to work this out."]);
    expect([blankOf("Before", cell({ data_class: "REPORTED" }))?.text, blankOf("Gap closed", cell({ text: "Not yet" })), blankOf("Gap", cell({ value: 0 }))]).toEqual(["n/r", null, null]);
  });
  it("breaks a heading where it takes the least room, and never inside a unit", () =>
    expect([headLength("Gap", "times the band"), headLength("Refinery utilization", "points"), headLength("Largest change in 29 days", null), headLength("On", null)]).toEqual([14, 18, 14, 2]));
  it("prints counts without decimals", () => expect([digitsOf("days", 41), digitsOf("times the usual", 151.6), digitsOf("times", 3.05), digitsOf("MMbbl", 2), digitsOf(null, 2)]).toEqual([0, 0, 1, undefined, undefined]));
});
