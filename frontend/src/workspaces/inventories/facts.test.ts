import { describe, expect, it } from "vitest";
import type { ForecastState } from "@/app/forecast";
import type { ProductMeta, RegionMeta, Vocab } from "@/app/meta";
import type { Calculation } from "@/app/store";
import { hasAny, stockGap, weekOf, wider, type Reading, type SameWeekTable, type Season } from "./data";
import { againstAverage, aheadOf, aheadOfAverage, changeOver, cushing, direction, followed, movedNormal, newer, ofAverage, rangeOf, regionScale, restatement, noChange, standing, untilLow, withoutReserve, withReserve } from "./facts";

const reading = (more: object = {}, stocks: object = {}): Reading => ({
  key: "W.stocks_end.DISTILLATE.P1", freq: "W", at: "2026-12-18", stocks: { value: 27.488, unit: "MMbbl", min: 28.482, max: 42.75, avg: 33.96, deviation_pct: -19.1, ref: "series:W.stocks_end.DISTILLATE.P1@2026-12-18", ...stocks },
  restated: [], extreme: { side: "low", since: null, first: 1990 }, normal_shift: { pct: -36, recent: 32.3, earlier: 50.4, recent_years: [2021, 2025], earlier_years: [2016, 2020], against_earlier_pct: -45.9 },
  levels: [{ periods: 0, date: "2026-12-18", deviation_pct: -19.1 }, { periods: 13, date: "2026-09-18", deviation_pct: -31.8 }], moves: [{ periods: 4, change: 3.27, normal: 2.77, excess: 0.5 }],
  days_to_low: 0, low_date: null, low_note: "Stocks are already below the five-year low.", compared: [], ...more,
} as unknown as Reading);
const behind = (year: number, value: number, dates = [`${year}-12-18`], levels = [value]) => ({ year, value, data_class: "REPORTED", reports: dates.map((date, i) => ({ date, ref: `series:X@${date}`, value: levels[i], data_class: "REPORTED" })) });

describe("where stocks stand", () => {
  it("goes beyond the chosen years only when the level is outside their range", () => {
    expect(standing(reading(), 5)).toBe("Below the five-year range, and the lowest for this week of the year since figures began in 1990.");
    expect(standing(reading({ extreme: { side: "low", since: 2008, first: 1990 } }), 5)).toBe("Below the five-year range, and the lowest for this week of the year since 2008.");
    expect(standing(reading({}, { value: 30 }), 5)).toBe("Inside the five-year range for this week of the year.");
    expect(standing(reading({ freq: "M", extreme: { side: "high", since: 2024, first: 1981 } }, { value: 50 }), 5)).toBe("Above the five-year range for this month of the year.");
  });
  it("says how close it is when the level prints like the end of the range", () => {
    const gasoline = (value: number) => standing(reading({ extreme: { side: "high", since: null, first: 1990 } }, { value, min: 80.3, max: 88.08 }), 5);
    expect(gasoline(88.14)).toBe("Just above the five-year range, and the highest for this week of the year since figures began in 1990.");
    expect(gasoline(88.6)).toMatch(/^Above the five-year range/);
    expect(standing(reading({ extreme: null }, { value: 28.46 }), 5)).toBe("Just below the five-year range for this week of the year.");
  });
  it("counts the years that the average really holds", () => {
    const early = reading({ compared: [1984, 1983, 1982, 1981].map((y) => behind(y, 40)) }, { value: 30 });
    expect([standing(early, 5), standing(early, 3)]).toEqual(["Inside the four-year range for this week of the year.", "Inside the three-year range for this week of the year."]);
  });
  it("does not call a level normal or unusual when there are too few years", () => {
    expect(standing(reading({}, { min: null, max: null, avg: null }), 5)).toBe("There are too few earlier years to say what is normal.");
  });
  it("says whether the distance from average grows, shrinks or changed sides", () => {
    expect(direction(reading())).toBe("The gap to average has narrowed. It was 31.8% a quarter ago.");
    const from = (now: number | null, then: number | null) => direction(reading({ levels: [{ periods: 0, deviation_pct: now }, { periods: 13, deviation_pct: then }] }));
    expect(from(-31.8, -19.1)).toBe("The gap to average has widened. It was 19.1% a quarter ago.");
    expect(from(4, -6)).toBe("A quarter ago stocks were 6.0% below average.");
    expect(from(-6.2, -6)).toBe("The gap to average is about the same as a quarter ago.");
    expect([from(null, -6), from(-6, null)]).toEqual(["", ""]);
  });
  it("warns that normal has moved only when the shift is large", () => {
    expect(movedNormal(reading())).toBe("The 2021\u20132025 average is 36% below that of 2016\u20132020. Against those earlier years, stocks are 46% below normal.");
    expect(movedNormal(reading({ normal_shift: { pct: -6, recent_years: [2021, 2025], earlier_years: [2016, 2020], against_earlier_pct: -9 } }))).toBeNull();
    expect(movedNormal(reading({ normal_shift: null }))).toBeNull();
  });
  it("says where total petroleum stands without the reserve", () => {
    const rest = (deviation_pct: number | null) => withoutReserve(reading({ without_reserve: { value: 1226.1, avg: 1230.4, deviation_pct, reserve: 259.4, reserve_ref: "series:W.stocks_spr.CRUDE.US@2026-12-18" } }), 5);
    expect([-0.35, 2.85, 0.04, null].map((x) => rest(x)?.text)).toEqual(["0.4% below average", "2.9% above average", "at their average", undefined]);
    expect(rest(-0.35)!.sum.inputs.map((i) => i.value)).toEqual([27.488, 259.4, 1230.4]);
    expect(withoutReserve(reading({ without_reserve: null }), 5)).toBeNull();
  });
  it("explains why the balance above the screen has another figure for crude", () => {
    const whole = withReserve(reading({ with_reserve: { value: 704.894, avg: 853.09, deviation_pct: -17.372, ref: "series:M.stocks_end.CRUDE.US@2026-09-30" } }), 5)!;
    expect(whole.text).toBe("17.4% below average");
    expect(whole.sum.inputs.map((i) => [i.value, i.ref])).toEqual([[704.894, "series:M.stocks_end.CRUDE.US@2026-09-30"], [853.09, undefined]]);
    expect(withReserve(reading({ with_reserve: null }), 5)).toBeNull();
  });
  it("names Cushing, with or without an average to compare with", () => {
    const hub = (deviation_pct: number | null) => cushing(reading({ cushing: { value: 25.452, unit: "MMbbl", deviation_pct, ref: "series:W.stocks_commercial.CRUDE.CUSHING@2026-12-18" } }));
    expect(hub(-7.058)).toEqual({ level: "25.5\u00a0MMbbl", ref: "series:W.stocks_commercial.CRUDE.CUSHING@2026-12-18", rest: ", 7.1% below average" });
    expect([hub(0.02)!.rest, hub(null)!.rest, cushing(reading({ cushing: null }))]).toEqual([", at its average", "", null]);
  });
  it("says what the weekly report adds to a monthly screen", () => {
    expect(newer(reading())).toEqual({ short: "Latest weekly: 27.5\u00a0MMbbl on 18 Dec, \u221219.1%", full: "EIA's weekly report has stocks of 27.5\u00a0MMbbl for the week ending 18 Dec 2026, 19.1% below average. Monthly figures come out about two months after the month." });
    expect(newer(reading({}, { deviation_pct: null })).short).toBe("Latest weekly: 27.5\u00a0MMbbl on 18 Dec");
  });
  it("says when EIA changed what it counts, for as long as those years are compared", () => {
    const crude = (at: string, years = 5) => restatement(reading({ freq: "M", at, restated: [{ date: "1983-01-31", size: 1.4 }, { date: "2005-01-31", size: -16.395 }] }), years);
    expect(crude("2008-06-30")).toEqual({ when: "Jan 2005", text: "The level stepped by \u221216.4 MMbbl, so earlier years do not compare in full." });
    expect(crude("2004-12-31")).toBeNull();
    expect([crude("2016-09-30"), crude("2016-09-30", 15)?.when]).toEqual([null, "Jan 2005"]);
  });
  it("gives the reason when a change cannot be worked out", () => {
    const steps = [{ date: "2005-01-31", size: -16.395 }];
    expect(noChange(steps, "2004-12-31", "2005-01-31", "M")).toBe("EIA restated these stocks in Jan 2005, so the two levels do not compare.");
    expect(noChange(steps, "2005-01-31", "2005-02-28", "M")).toBe("A figure is missing in this stretch of time.");
  });
  it("gives a date for the low only when stocks are heading there", () => {
    expect(untilLow(reading())).toBe("already below");
    expect(untilLow(reading({ days_to_low: 35, low_date: "2027-01-22" }))).toBe("35 days, 22 Jan");
    expect(untilLow(reading({ days_to_low: null, low_note: "Stocks are not falling." }))).toBe("not falling");
  });
});

const year = (y: number, level: number | null, more: object = {}) => ({ year: y, date: `${y}-12-18`, ref: `series:X@${y}-12-18`, level, deviation_pct: null, change: null, after_4: null, after_8: null, left_out: false, ...more });
const table = (more: object = {}) => ({ key: "X", freq: "W", unit: "MMbbl", rows: [year(2026, 20), year(2025, 24), year(2024, 26), year(2023, 40, { left_out: true }), year(2022, 90)], average_after_4: 1.4, average_after_8: -2.06, builds_after_4: 10, draws_after_4: 5, years_after_4: 15, ...more }) as unknown as SameWeekTable;

describe("how a figure was worked out", () => {
  it("lists the years that the server compared, so that they add up to its average", () => {
    const c = againstAverage(reading({ compared: [behind(2025, 24), behind(2024, 26), behind(2022, 28)] }, { avg: 26 }));
    expect(c.inputs.map((i) => [i.label, i.value])).toEqual([["Stocks, 18 Dec 2026", 27.488], ["18 Dec 2025", 24], ["18 Dec 2024", 26], ["18 Dec 2022", 28]]);
    expect([c.title, c.note]).toEqual(["Stocks against the three-year average, 18 Dec 2026", "The average of these 3 years is 26.0\u00a0MMbbl."]);
  });
  it("shows both weeks where a year has 53", () => {
    const last = againstAverage(reading({ compared: [behind(2021, 227.7, ["2021-12-24", "2021-12-31"], [222.7, 232.8])] })).inputs[1]!, both = (last.ref as () => Calculation)();
    expect([last.label, last.value]).toEqual(["Last two weeks of 2021, average", 227.7]);
    expect(both.inputs.map((i) => [i.label, i.value, i.ref])).toEqual([["24 Dec 2021", 222.7, "series:X@2021-12-24"], ["31 Dec 2021", 232.8, "series:X@2021-12-31"]]);
  });
  it("finds the week in which a month ends", () => {
    expect(["2026-06-30", "2026-07-31", "2026-09-30", "2021-12-31"].map(weekOf)).toEqual(["2026-07-03", "2026-07-31", "2026-10-02", "2021-12-31"]);
  });
  it("finds the level that a change started from", () => {
    const c = changeOver(reading(), 4, "change");
    expect(c.inputs[1]).toMatchObject({ label: "Stocks, 20 Nov 2026", ref: "series:W.stocks_end.DISTILLATE.P1@2026-11-20" });
    expect(c.inputs[1]!.value).toBeCloseTo(24.218, 3);
    expect(changeOver(reading(), 4, "excess").inputs.map((i) => i.value)).toEqual([27.488, expect.closeTo(24.218, 3), 2.77]);
  });
  it("says what followed in the words of the majority", () => {
    expect(followed(table())).toBe("Over the next four weeks stocks rose in 10 of 15 earlier years. The average change was +1.40 MMbbl, and \u22122.06 over eight weeks.");
    expect(followed(table({ freq: "M", builds_after_4: 5, draws_after_4: 10, average_after_4: -0.88 }))).toBe("Over the next month stocks fell in 10 of 15 earlier years. The average change was \u22120.88 MMbbl, and \u22122.06 over two months.");
    expect(followed(table({ years_after_4: 0 }))).toBe("No earlier year has figures for the weeks that followed.");
  });
  it("names both sides when neither has a majority, and never counts a year without a change as a draw", () => {
    expect(followed(table({ builds_after_4: 10, draws_after_4: 10, years_after_4: 20 }))).toMatch(/^Over the next four weeks stocks rose in 10 and fell in 10 of 20 earlier years\./);
    expect(followed(table({ builds_after_4: 1, draws_after_4: 0, years_after_4: 20 }))).toMatch(/^Over the next four weeks stocks rose in 1 and fell in 0 of 20 earlier years\./);
  });
  it("writes a range without decimals from 1,000 on", () => {
    expect(rangeOf({ min: 28.482, max: 42.75, unit: "MMbbl" } as Reading["stocks"])).toBe("28.5 to 42.8");
    expect(rangeOf({ min: 1583.52, max: 1799.9, unit: "MMbbl" } as Reading["stocks"])).toBe("1,584 to 1,800");
  });
});

const months = (y: number) => Array.from({ length: 12 }, (_, i) => new Date(Date.UTC(y, i + 1, 0)).toISOString().slice(0, 10));
const chartOf = (y: number, key = "M.stocks_end.DISTILLATE.P1") => ({ key, year: y, dates: months(y), avg: months(y).map(() => 40) }) as unknown as Season;
const forecast = (month: string | null): ForecastState => {
  const when = ["2026-09-30", "2026-10-31", "2026-11-30", "2026-12-31", "2027-01-31"], kinds = ["reported", "estimated", "estimated", "forecast", "forecast"], all = when.map((m, i) => ({ month: m, kind: kinds[i], lead: null, covered: null }));
  const line = (id: string, values: number[]) => ({ id, dates: when, values });
  return {
    months: all.slice(1), month: all.find((m) => m.month === month) ?? null,
    data: { product: "DISTILLATE", region: "P1", months: all, stocks: [line("history", []), line("forecast", [21.5, 23.4, 27, 30.2, 27.3]), line("low80", [21.5, 22.2, 25.8, 28.1, 23.3]), line("high80", [21.5, 24.6, 28.2, 32.3, 31.4])], rows: [{ id: "days_supply", cells: [21, 20.8, 23.5, 24.5, 22].map((value) => ({ value })) }] },
  } as unknown as ForecastState;
};

describe("the months ahead", () => {
  it("starts at the last reading, and says which months are estimates", () => {
    const a = aheadOf(forecast("2026-12-31"), chartOf(2026))!;
    expect(a.values).toEqual([...Array<null>(8).fill(null), 21.5, 23.4, 27, 30.2]);
    expect([a.low[11], a.high[11], a.chosen]).toEqual([28.1, 32.3, 11]);
    expect(a.kinds!.slice(8)).toEqual([null, "Estimate from weekly reports", "Estimate from weekly reports", "Forecast"]);
    expect(a.estimates!.slice(8)).toEqual([false, true, true, false]);
  });
  it("goes on in the chart of the next year", () => {
    const a = aheadOf(forecast("2027-01-31"), chartOf(2027))!;
    expect([a.values.slice(0, 2), a.chosen]).toEqual([[27.3, null], 0]);
  });
  it("has no range for days of supply, because the model gives none", () => {
    const a = aheadOf(forecast("2026-12-31"), chartOf(2026, "M.days_supply.DISTILLATE.P1"))!;
    expect([a.values.slice(8), a.high.some((v) => v !== null)]).toEqual([[21, 20.8, 23.5, 24.5], false]);
  });
  it("never stands on the chart of another market, or on a date that was reported", () => {
    expect(aheadOf(forecast("2026-12-31"), chartOf(2026, "M.stocks_end.DISTILLATE.P3"))).toBeNull();
    expect([aheadOf(forecast(null), chartOf(2026)), aheadOf(null, chartOf(2026))]).toEqual([null, null]);
  });
  it("turns into percent of average with the chart", () => {
    const share = aheadOfAverage(aheadOf(forecast("2026-12-31"), chartOf(2026))!, chartOf(2026).avg);
    expect([share.values[11], share.low[11], share.values[0]]).toEqual([expect.closeTo(-24.5, 6), expect.closeTo(-29.75, 6), null]);
  });
});

describe("percent of normal", () => {
  it("never divides by nothing", () => {
    const line = [20, 30, 5, null], season = { freq: "W", unit: "MMbbl", year: 2026, dates: ["a", "b", "c", "d"], history_years: [2025], avg: [40, 20, 0, 10], current: line, previous: line, min: line, max: line, min10: line, max10: line, p10: line, p25: line, p75: line, p90: line, years: { 2020: line } } as unknown as Season;
    const of = ofAverage(season);
    expect([of.current, of.avg, of.years[2020]]).toEqual([[-50, 50, null, null], [0, 0, null, 0], [-50, 50, null, null]]);
    expect(of.max10).toEqual([null, null, null, null]);
  });
  it("shares a scale that holds every line and cuts off a far range", () => {
    const region = (current: number[], max: number[]) => ({ current, previous: current, min: [-20], max });
    expect(regionScale([region([-30, 12], [25]), region([5], [217])])).toEqual([-30, 30]);
    const [low, high] = regionScale([region([-30, 80], [90]), region([5], [217])]);
    expect(low).toBeLessThanOrEqual(-30);
    expect(high).toBeGreaterThanOrEqual(90);
  });
});

describe("markets without stocks", () => {
  const product = (id: string, name: string, more: object) => ({ id, name, short: name, monthly_regions: [], weekly_regions: [], stock_regions: [], ...more }) as unknown as ProductMeta;
  const region = (id: string, name: string, short: string, level: string, parent: string | null) => ({ id, name, short, level, parent }) as unknown as RegionMeta;
  const regions = [region("US", "United States", "US", "national", null), region("P1", "East Coast (PADD 1)", "East Coast", "padd", "US"), region("P1A", "New England (PADD 1A)", "New England", "subpadd", "P1")];
  const products = [product("JET", "Kerosene-type jet fuel", { monthly_regions: ["US", "P1"], stock_regions: ["US", "P1"] }), product("TOTAL", "Crude oil and petroleum products", { monthly_regions: ["US", "P1"], stock_regions: ["US"] })];
  const vocab = { products, regions, product: (id: string) => products.find((p) => p.id === id), region: (id: string) => regions.find((r) => r.id === id) } as unknown as Vocab;
  it("offers the region around it, or the other frequency for the same place", () => {
    expect(stockGap(vocab, "JET", "P1", "W")).toBeNull();
    expect(stockGap(vocab, "JET", "P1A", "W")).toEqual({ reason: "EIA does not publish weekly stocks of kerosene-type jet fuel in New England.", fix: { label: "Show East Coast", patch: { region: "P1" } } });
    expect(stockGap(vocab, "TOTAL", "P1", "W")?.fix).toEqual({ label: "Show monthly", patch: { freq: "M" } });
  });
  it("offers the other frequency only where it has more regions", () => {
    expect(wider(vocab, "TOTAL", "W")).toEqual({ label: "Show monthly, 2 regions", patch: { freq: "M" } });
    expect([wider(vocab, "TOTAL", "M"), wider(vocab, "JET", "W")]).toEqual([null, null]);
  });
  it("knows a product that has no stocks anywhere at one frequency", () => {
    const bio = [product("BIODIESEL", "Biodiesel", { monthly_regions: ["US", "P1"] })], other = { ...vocab, products: bio, product: (id: string) => bio.find((p) => p.id === id) } as unknown as Vocab;
    expect([hasAny(other, "BIODIESEL", "W"), hasAny(other, "BIODIESEL", "M"), hasAny(vocab, "JET", "W")]).toEqual([false, true, true]);
  });
  it("does not blame EIA for what the small reference set leaves out", () => {
    const small = [product("JET", "Kerosene-type jet fuel", { stock_regions: ["P1"] })], few = { ...vocab, products: small, product: (id: string) => small.find((p) => p.id === id) } as unknown as Vocab;
    expect(stockGap(few, "JET", "US", "M", true)).toEqual({ reason: "BARREL's small reference set has no monthly stocks of kerosene-type jet fuel in the United States.", fix: { label: "Show East Coast, weekly", patch: { region: "P1", freq: "W" } } });
  });
});
