import { describe, expect, it } from "vitest";
import { addDays } from "@/app/periods";
import { normal, periodIn, sameSeason, seasonOf, seasonSlot, slotPeriod } from "./season";

describe("seasonal position", () => {
  it("counts 52 fixed weeks and has no week 53", () => {
    expect(["2026-01-02", "2026-12-18", "2026-12-25", "2021-12-31"].map((d) => seasonSlot(d, "W"))).toEqual([1, 51, 52, 52]);
  });
  it("gives the same week in leap and ordinary years after February", () => {
    expect(seasonSlot("2024-03-04", "W")).toBe(seasonSlot("2023-03-04", "W"));
    expect(seasonSlot("2024-02-28", "W")).toBe(seasonSlot("2023-02-28", "W"));
  });
  it("finds the Friday in every week of ordinary and leap years", () => {
    for (const y of [2023, 2024, 2025, 2026, 2028]) for (let slot = 1; slot <= 52; slot++) {
      const d = slotPeriod(y, slot, "W");
      expect([new Date(d).getUTCDay(), seasonSlot(d, "W")]).toEqual([5, slot]);
    }
    expect(slotPeriod(2026, 51, "W")).toBe("2026-12-18");
    expect(slotPeriod(2026, 9, "M")).toBe("2026-09-30");
  });
  it("uses the month for monthly data", () => expect(seasonSlot("2026-09-30", "M")).toBe(9));
  it("names the last report where two weeks share the end of a year", () => {
    const of = (at: string) => periodIn({ year: 2021, freq: "W", at }, 52);
    expect([of("2021-12-31"), of("2021-12-24"), of("2021-11-05"), of("2022-12-30")]).toEqual(["2021-12-31", "2021-12-24", "2021-12-24", "2021-12-24"]);
  });
});

const months = Array.from({ length: 7 * 12 }, (_, i) => new Date(Date.UTC(2020, i + 1, 0)).toISOString().slice(0, 10));
const values = months.map((d) => Number(d.slice(0, 4)) - 2000 + Number(d.slice(5, 7)) / 100);

describe("seasonal comparison", () => {
  it("uses earlier years only", () => {
    const h = sameSeason(months, values, "M", "2026-09-30");
    expect(h.map((x) => x.year)).toEqual([2021, 2022, 2023, 2024, 2025]);
    expect(normal(h)!.avg).toBeCloseTo(23.09);
  });
  it("needs three of five years before it calls anything normal, in tables and in charts", () => {
    const since = (year: number) => values.map((v, i) => (months[i]! < `${year}` ? null : v)), of = (year: number) => sameSeason(months, since(year), "M", "2026-09-30");
    expect([of(2023).length, normal(of(2023))?.avg.toFixed(2)]).toEqual([3, "24.09"]);
    expect([of(2024).length, normal(of(2024))]).toEqual([2, null]);
    expect(seasonOf(months, since(2023), "M", "kb/d", "2026-09-30").avg[8]).toBeCloseTo(24.09);
    expect(seasonOf(months, since(2024), "M", "kb/d", "2026-09-30").avg.concat(seasonOf(months, since(2024), "M", "kb/d", "2026-09-30").max).every((x) => x === null)).toBe(true);
  });
  it("keeps gaps, and stops at the date on screen", () => {
    const s = seasonOf(months, values.map((v, i) => (i === 75 ? null : v)), "M", "kb/d", "2026-06-30");
    expect(s.current.slice(3, 8)).toEqual([null, 26.05, 26.06, null, null]);
    expect(s.max[0]).toBeCloseTo(25.01);
    expect(s.max10.every((x) => x === null)).toBe(true);
  });
  it("ends the line of a year with 53 Fridays with the last report, and compares later years with the mean of both", () => {
    const weeks = Array.from({ length: 110 }, (_, i) => addDays("2020-12-04", i * 7)), level = weeks.map((_, i) => i);
    const last = weeks.indexOf("2021-12-31");
    expect(seasonOf(weeks, level, "W", "MMbbl", "2021-12-31")).toMatchObject({ at: "2021-12-31", current: expect.arrayContaining([last]) });
    expect(seasonOf(weeks, level, "W", "MMbbl", "2021-12-31").current[51]).toBe(last);
    expect(seasonOf(weeks, level, "W", "MMbbl", "2022-12-30").previous[51]).toBe(last - 0.5);
  });
  it("averages two weeks that fall in the same slot", () => {
    const weeks = Array.from({ length: 160 }, (_, i) => addDays("2023-01-06", i * 7));
    const h = sameSeason(weeks, weeks.map(() => 1), "W", "2025-12-31", 5);
    expect(h.every((x) => x.value === 1)).toBe(true);
    expect(h.find((x) => x.year === 2023)!.periods).toEqual(["2023-12-29"]);
  });
});
