import { describe, expect, it } from "vitest";
import type { ForecastState } from "@/app/forecast";
import { linesOf, paired, type Balance, type Line } from "./data";
import { aheadIn, calculation, expected, inSight, oneSided, outliers, outside, share, stockLine, summarise } from "./facts";

const periods = Array.from({ length: 72 }, (_, i) => new Date(Date.UTC(2020, 9 + i + 1, 0)).toISOString().slice(0, 10));       // Oct 2020 to Sep 2026
const values = periods.map((p) => Number(p.slice(0, 4)) - 2000 + (p === "2026-09-30" ? -10 : 0));
const line = (more: Partial<Line> = {}): Line => {
  const l: Line = { id: "imports/CANADA", label: "Canada", unit: "kb/d", data_class: "REPORTED", kind: "flow", sign: 1, values, summary: summarise(periods, values, "M"), about: "", expandable: false, ref: (p) => `series:X@${p}`, ...more };
  return l;
};

describe("comparisons for a part of a line", () => {
  it("compares with the month before, last year and the five years before", () => {
    expect(line().summary).toEqual({ current: 16, previous: 26, change: -10, year_ago: 25, yoy: -9, avg: 23, vs_avg: -7, min: 21, max: 25, history_years: 5 });
  });
  it("says nothing about normal when too few years were reported", () => {
    const short = summarise(periods, values.map((v, i) => (i < 48 ? null : v)), "M");
    expect([short.avg, short.vs_avg, short.min, short.change]).toEqual([null, null, null, -10]);
  });
  it("shows the figures behind each comparison, with their references", () => {
    const c = calculation(line(), periods, "M", "vs_avg");
    expect(c.value).toBe(-7);
    expect(c.inputs.map((i) => i.label)).toEqual(["Sep 2026", "Sep 2021", "Sep 2022", "Sep 2023", "Sep 2024", "Sep 2025"]);
    expect(c.inputs[1]!.ref).toBe("series:X@2021-09-30");
    expect(calculation(line(), periods, "M", "yoy").inputs.map((i) => i.value)).toEqual([16, 25]);
  });
});

describe("what counts as unusual", () => {
  it("needs a difference that shows in the printed figure", () => {
    const l = line();
    expect(outside(l, 20, { min: 21, max: 25 })).toBe("below");
    expect(outside(l, 25.4, { min: 21, max: 25 })).toBe("above");
    expect(outside(l, 20.98, { min: 21, max: 25 })).toBeNull();
    expect(outside(l, null, { min: 21, max: 25 })).toBeNull();
    expect(outside(l, 20, { min: null, max: null })).toBeNull();
    expect(outside({ id: "residual", unit: "kb/d" }, 9, { min: 0, max: 0.1 })).toBeNull();
  });
  it("lists the furthest out first and no fact twice", () => {
    const near = line({ id: "exports", summary: { ...line().summary, current: 20 } }), far = line({ id: "imports" }), again = ["total_supply", "receipts", "shipments", "days_cover"].map((id) => line({ id }));
    expect(outliers([near, ...again, far]).map((o) => o.line.id)).toEqual(["imports", "exports"]);
  });
  it("gives no share for net figures or for nothing", () => {
    expect(share(line({ id: "imports" }))).toBeCloseTo(-30.43, 2);
    expect(share(line({ id: "net_receipts" }))).toBeNull();
    expect(share(line({ id: "implied_outflow" }))).toBeNull();
    expect(share(line({ id: "refinery_inputs", summary: { ...line().summary, current: -444, vs_avg: -467 } }))).toBeNull();
    expect(share(line({ id: "biofuel_production", summary: { ...line().summary, avg: 0.004, vs_avg: -0.004 } }))).toBeNull();
  });
});

describe("what the parts of a line leave open", () => {
  const weeks = ["2023-11-10", "2026-12-11", "2026-12-18"], rest = (values: number[]) => ({ id: "refinery_production/rest", values, summary: summarise(weeks, values, "W") });
  it("has a line only where some of it is in the columns on screen", () => {
    expect(inSight(rest([-100, 0, 0]), weeks, new Set(["line", "2026-12-11", "current"]))).toBe(false);
    expect(inSight(rest([-100, 0, 0]), weeks, new Set(["line", "2023-11-10", "current"]))).toBe(true);
    expect(inSight(rest([0, 0, 3]), weeks, new Set(["line", "current"]))).toBe(true);
    expect(inSight({ ...rest([0, 0, 0]), id: "imports/Canada" }, weeks, new Set(["line"]))).toBe(true);
  });
});

describe("the months ahead of a line", () => {
  const month = (m: string, kind: string) => ({ month: m, kind }), cell = (value: number | null, half?: number) => ({ value, ...(half !== undefined && value !== null && { low80: value - half, high80: value + half }) });
  const data = { product: "DISTILLATE", region: "P1", last_month: "2026-09-30", months: [month("2026-08-31", "reported"), month("2026-09-30", "reported"), month("2026-10-31", "estimated"), month("2026-12-31", "forecast"), month("2027-01-31", "forecast")], rows: [{ id: "stocks_end", cells: [cell(20.9), cell(21.5), cell(23.4, 1), cell(30.2, 2), cell(27.3, 4)] }, { id: "total_supply", cells: [cell(1), cell(2), cell(3), cell(4), cell(5)] }] };
  const state = (shown: string) => ({ months: data.months.slice(2), month: month(shown, "forecast"), data }) as unknown as ForecastState, frame = { product: "DISTILLATE", region: "P1", freq: "M", at: "2026-09-30" };
  const year = (y: number) => Array.from({ length: 12 }, (_, i) => new Date(Date.UTC(y, i + 1, 0)).toISOString().slice(0, 10));
  it("starts after the last report and says what each month is", () => {
    const e = expected(state("2026-12-31"), frame, "stocks_end")!;
    expect([e.dates, e.median, e.low80]).toEqual([["2026-10-31", "2026-12-31", "2027-01-31"], [23.4, 30.2, 27.3], [22.4, 28.2, 23.3]]);
    expect([e.last, e.kinds[0], e.kinds[1], e.shown]).toEqual([{ date: "2026-09-30", value: 21.5 }, "Estimate from weekly reports", "Forecast", "2026-12-31"]);
  });
  it("stays away from an earlier balance, another market and a line that it does not have", () => {
    const f = state("2026-12-31");
    expect([expected(f, { ...frame, at: "2026-08-31" }, "stocks_end"), expected(f, { ...frame, region: "P3" }, "stocks_end"), expected(f, frame, "residual"), expected(null, frame, "stocks_end"), expected({ ...f, month: null }, frame, "stocks_end")]).toEqual([null, null, null, null, null]);
  });
  it("joins the last report in a seasonal chart, and is of the year that holds the month on screen", () => {
    const e = expected(state("2026-12-31"), frame, "stocks_end")!, this_ = aheadIn(e, year(2026))!, next = aheadIn(e, year(2027))!;
    expect(this_.values.slice(7)).toEqual([null, 21.5, 23.4, null, 30.2]);
    expect([this_.low[8], this_.high[8], this_.kinds?.[8], this_.chosen]).toEqual([21.5, 21.5, null, 11]);
    expect([next.values.slice(0, 2), next.chosen, aheadIn(e, year(2025))]).toEqual([[27.3, null], -1, null]);
    expect(aheadIn(expected(state("2026-12-31"), frame, "total_supply")!, year(2026))!.high.every((v) => v === null)).toBe(true);        // no range where none was worked out
  });
});

describe("inventories where there is no balance", () => {
  const series = { id: "W.stocks_end.DISTILLATE.P1A", key: "W.stocks_end.DISTILLATE.P1A", name: "", unit: "MMbbl", data_class: "REPORTED" as const, dates: ["2026-11-27", "2026-12-04", "2026-12-18"], values: [3.4, 3.6, 3.3] };
  it("keeps a week that EIA skipped as a gap, so that a change is always between neighbouring weeks", () => {
    const { line: l, frame } = stockLine(series, "W", "2026-12-18")!;
    expect(frame.periods).toEqual(["2026-11-27", "2026-12-04", "2026-12-11", "2026-12-18"]);
    expect(l.values).toEqual([3.4, 3.6, null, 3.3]);
    expect([l.summary.current, l.summary.previous, l.summary.change]).toEqual([3.3, null, null]);
    expect(l.ref("2026-12-18")).toBe("series:W.stocks_end.DISTILLATE.P1A@2026-12-18");
  });
  it("stops at the date on screen, and says nothing before the first figure", () => {
    expect(stockLine(series, "W", "2026-12-04")!.frame.at).toBe("2026-12-04");
    expect(stockLine(series, "W", "2026-11-27")!.line.values).toEqual([null, 3.4]);
    expect(stockLine(series, "W", "2026-11-20")).toBeNull();
    expect(stockLine({ ...series, dates: [], values: [] }, "W", "2026-12-18")).toBeNull();
  });
});

describe("why the balance changed", () => {
  const step = (label: string, now: number | null, reference: number | null) => ({ label, now, reference, incomplete: (now === null) !== (reference === null) });
  it("says when a step rests on one of the two periods only", () => {
    expect(oneSided([step("Imports", 6.5, null), step("Exports", 1398, 1494)], "Sep 2026", "Aug 2026")).toEqual(["Aug 2026 has no figure for imports, so that step shows Sep 2026 alone."]);
    expect(oneSided([step("Imports", 6.5, null), step("Adjustments", 2, null), step("Exports", null, 3)], "Sep 2026", "the five-year average")).toEqual([
      "The five-year average has no figure for imports or adjustments, so those steps show Sep 2026 alone.", "Sep 2026 has no figure for exports, so that step shows the five-year average alone.",
    ]);
    expect(oneSided([step("Imports", 6.5, 7)], "Sep 2026", "Aug 2026")).toEqual([]);
  });
});

describe("the first period of all", () => {
  const first = { product: "DISTILLATE", region: "P1", freq: "M", at: "1981-01-31", periods: ["1981-01-31"], rows: [{ ...line(), ref: "balance:M.DISTILLATE.P1.imports", values: [270], status: ["reported"] }] } as unknown as Balance;
  it("gets an empty month before it, so that the screen can compare two", () => {
    const b = paired(first);
    expect(b.periods).toEqual(["1980-12-31", "1981-01-31"]);
    expect([linesOf(b)[0]!.values, linesOf(b)[0]!.status]).toEqual([[null, 270], ["not_reported", "reported"]]);
  });
  it("leaves every other balance alone", () => { const b = paired(first); expect(paired(b)).toBe(b); });
});
