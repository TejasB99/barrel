import { describe, expect, it } from "vitest";
import { columnStyles, fileName, toCsv } from "./csv";

const table = { name: "Stocks", columns: [{ label: "Week ending", freq: "W" }, { label: "Stocks", unit: "MMbbl" }], rows: () => [["2026-12-18", 27.488], ["2026-12-11", null]] };

describe("CSV", () => {
  it("leaves a missing value blank", () => expect(toCsv([table])).toBe("Week ending,Stocks (MMbbl)\n2026-12-18,27.488\n2026-12-11,\n"));
  it("puts notes first and names each table when there are several", () => {
    const text = toCsv([table, { ...table, name: "Second, table" }], ["Source: EIA"]);
    expect(text.startsWith("Source: EIA\n\nStocks\nWeek ending")).toBe(true);
    expect(text).toContain('\n\n"Second, table"\n');
  });
  it("drops floating-point dust but keeps precision", () => {
    const rows = () => [[0.1 + 0.2, 1025.9333333333334, 6.9e-18, -0]];
    expect(toCsv([{ name: "", columns: ["a", "b", "c", "d"].map((label) => ({ label })), rows }])).toBe("a,b,c,d\n0.3,1025.93333333,0,0\n");
  });
  it("does not let a label run as a spreadsheet formula", () => {
    expect(toCsv([{ name: "", columns: [{ label: "x" }], rows: () => [["=HYPERLINK(1)"], ["+1"], ["plain"]] }])).toBe("x\n'=HYPERLINK(1)\n'+1\nplain\n");
  });
  it("says what its figures are, because the tags of the panel do not travel with the file", () => {
    expect(toCsv([table], ["Stocks on the East Coast"], ["SCENARIO"])).toBe("Stocks on the East Coast\nData class: scenario\n\nWeek ending,Stocks (MMbbl)\n2026-12-18,27.488\n2026-12-11,\n");
  });
  it("names the class in each heading where the columns differ", () => {
    const columns = [{ label: "Week ending" }, { label: "Baseline", unit: "MMbbl", data_class: "FORECAST" as const }, { label: "With the outage", unit: "MMbbl", data_class: "SCENARIO" as const }, { label: "Weeks" }];
    expect(toCsv([{ name: "", columns, rows: () => [["2027-01-08", 27.1, 24.9, 2]] }])).toBe("\"Data classes: forecast, scenario\"\n\nWeek ending,\"Baseline (MMbbl, forecast)\",\"With the outage (MMbbl, scenario)\",Weeks\n2027-01-08,27.1,24.9,2\n");
  });
  it("makes a tidy file name", () => expect(fileName("Ending stocks, East Coast (PADD 1)")).toBe("barrel_ending_stocks_east_coast_padd_1.csv"));
});

describe("the figures behind a chart", () => {
  const styles = (columns: { label: string; unit?: string; freq?: string }[], rows: (string | number | null | undefined)[][]) => columnStyles({ name: "", columns, rows: () => rows });
  it("puts words on the left and figures on the right, even when a figure arrives as text", () => {
    const s = styles([{ label: "From" }, { label: "Low value" }, { label: "Volume", unit: "kb/d" }], [["Imports", "1,157", 97.6], ["Refinery", "\u22120.5", null]]);
    expect(s.map((c) => c.words)).toEqual([true, false, false]);
  });
  it("prints counts without decimals, but only when there is no unit", () => {
    const s = styles([{ label: "Months" }, { label: "Flow", unit: "kb/d" }, { label: "Ratio" }], [[4, 100, 1.5], [12, 90, 2]]);
    expect(s.map((c) => c.digits)).toEqual([0, undefined, undefined]);
  });
  it("leaves room for the longest entry, within reason", () => {
    const [short, long] = styles([{ label: "A" }, { label: "B" }], [["x", "Refinery and blender net production of distillate fuel oil in the Gulf Coast"]]);
    expect([short!.width, long!.width]).toEqual([96, 210]);
  });
});
