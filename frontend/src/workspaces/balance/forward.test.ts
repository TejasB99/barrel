import { describe, expect, it } from "vitest";
import type { ForecastState } from "@/app/forecast";
import type { Line } from "./data";
import { isIdle, summarise } from "./facts";
import { changeAhead, figureAhead, nextMonth, outliersAhead, stepsAhead } from "./forward";

const months = ["2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30"], kinds = ["reported", "reported", "estimated", "forecast"];
const row = (id: string, sign: number, values: (number | null)[], normal: number | null) => ({ id, label: id, sign, unit: id.startsWith("stocks") ? "MMbbl" : "kb/d", cells: values.map((value, i) => ({ value, normal, ref: `forecast:${id}@${months[i]}` })) });
// In November: 300 of supply less 250 of demand and 10 of exports is a build of 40 a day, or 1.2 MMbbl in 30 days.
const data = {
  product: "DISTILLATE", region: "P1", last_month: "2026-09-30", months: months.map((month, i) => ({ month, kind: kinds[i] })),
  rows: [
    row("stocks_begin", 0, [20, 20.5, 21, 22], 24), row("refinery_production", 1, [90, 95, 100, 120], 100), row("net_receipts", 1, [150, 150, 170, 180], 200), row("total_supply", 0, [240, 245, 270, 300], 300),
    row("exports", -1, [5, 4, null, 10], null), row("product_supplied", -1, [230, 230, 240, 250], 280), row("stock_change", 0, [5, 11, 30, 40], 20), row("stocks_end", 0, [20.5, 21, 22, 23.2], 25),
  ],
};
const state = (month: string) => ({ months: data.months.slice(2), month: data.months.find((m) => m.month === month), data }) as unknown as ForecastState;
const frame = { product: "DISTILLATE", region: "P1", freq: "M", at: "2026-09-30" }, next = nextMonth(state("2026-11-30"), frame)!;

const periods = Array.from({ length: 72 }, (_, i) => new Date(Date.UTC(2020, 9 + i + 1, 0)).toISOString().slice(0, 10));       // Oct 2020 to Sep 2026
const line = (id: string, value: (p: string) => number | null): Line => { const values = periods.map(value); return { id, label: id, unit: "kb/d", data_class: "REPORTED", kind: "flow", sign: 1, values, summary: summarise(periods, values, "M"), about: "", expandable: false, ref: () => null }; };
const lines = [line("refinery_production", (p) => 90 + Number(p.slice(3, 4))), line("net_receipts", () => 200), line("exports", () => null), line("product_supplied", () => 260), line("stock_change", () => 30)];

describe("the panels for a month after the last report", () => {
  it("follow the top bar only from the last report on", () => {
    expect([next.index, next.isForecast, nextMonth(state("2026-10-31"), frame)!.isForecast]).toEqual([3, true, false]);
    expect([nextMonth(state("2026-11-30"), { ...frame, at: "2026-08-31" }), nextMonth(state("2026-11-30"), { ...frame, region: "P3" }), nextMonth(state("2026-11-30"), { ...frame, freq: "W" }), nextMonth(null, frame)]).toEqual([null, null, null, null]);
  });
  it("go from opening to closing stocks, with each daily flow counted for every day of the month", () => {
    const { at, steps } = stepsAhead(next);
    expect(at).toBe("2026-11-30");
    expect(steps.map((x) => x.id)).toEqual(["stocks_begin", "refinery_production", "net_receipts", "exports", "product_supplied", "stocks_end"]);
    expect(steps.map((x) => Number(x.value!.toFixed(2)))).toEqual([22, 3.6, 5.4, -0.3, -7.5, 23.2]);
    expect(steps.slice(0, -1).reduce((n, x) => n + x.value!, 0)).toBeCloseTo(23.2, 9);
    expect(steps[4]!.rate_kbd).toBe(-250);
  });
  it("say which lines move the stock change against the month before, the largest first, and leave nothing open", () => {
    const c = changeAhead(next, lines, periods, "previous");
    expect([c.reference, c.stock_change_reference, c.stock_change_now, c.difference_kbd]).toEqual(["2026-10-31", 30, 40, 10]);
    expect(c.contributions.map((x) => [x.id, x.contribution_kbd, x.incomplete])).toEqual([["refinery_production", 20, false], ["net_receipts", 10, false], ["exports", -10, true], ["product_supplied", -10, false]]);
    expect(c.unexplained_kbd).toBeCloseTo(0, 9);
  });
  it("take last year from the published lines, and the average from the forward balance", () => {
    const year = changeAhead(next, lines, periods, "year_ago"), usual = changeAhead(next, lines, periods, "average");
    expect([year.reference, year.stock_change_reference, year.contributions.find((x) => x.id === "refinery_production")!.reference]).toEqual(["2025-11-30", 30, 95]);
    expect([usual.reference, usual.stock_change_reference, usual.contributions.find((x) => x.id === "product_supplied")!.contribution_kbd]).toEqual(["2026-11-30", 20, 30]);
  });
  it("name what is expected outside the range of the same month in five years", () => {
    expect(outliersAhead(next, lines, periods).map((o) => [o.line.id, o.side, o.value, o.min, o.max])).toEqual([["refinery_production", "above", 120, 91, 95], ["stock_change", "above", 40, 30, 30], ["net_receipts", "below", 180, 200, 200], ["product_supplied", "below", 250, 260, 260]]);
    expect(figureAhead(next, "stock_change")).toEqual({ ref: "forecast:stock_change@2026-11-30", normal: 20 });
    expect(figureAhead(next, "residual")).toEqual({ ref: null, normal: null });
  });
});

it("a line without a barrel for a year steps back, and one with a single month does not", () => {
  expect([isIdle(line("x", () => null), "M"), isIdle(line("x", () => 0), "M"), isIdle(line("x", (p) => (p === "2026-02-28" ? 0.4 : null)), "M")]).toEqual([true, true, false]);
  expect(isIdle(line("x", (p) => (p < "2025-01-01" ? 5 : 0)), "M")).toBe(true);
});
