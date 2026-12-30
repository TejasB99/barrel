import { expect, it } from "vitest";
import { decimalsOf, roundYears, valueAxis, yearMarks } from "./axis";

const months = (from: number, n: number) => Array.from({ length: n }, (_, i) => new Date(Date.UTC(from, i + 1, 0)).toISOString().slice(0, 10));

it("marks a long run of months by its years, and by fewer of them where there is little room", () => {
  const dates = months(1982, 45 * 12), shown = (width: number) => { const m = yearMarks(dates, width)!; return dates.flatMap((_, i) => (m.axisLabel.interval(i) ? [m.axisLabel.formatter("", i)] : [])); };
  expect(shown(1400).slice(0, 3)).toEqual(["1982", "1984", "1986"]);
  expect(shown(420)).toEqual(["1985", "1990", "1995", "2000", "2005", "2010", "2015", "2020", "2025"]);
  expect(yearMarks(months(2025, 14), 600)).toBeUndefined();
});

it("names round years on an axis of more than thirty years, as many as fit", () => {
  const day = (y: number, m = 0, d = 1) => Date.UTC(y, m, d), years = (from: number, to: number, width: number) => roundYears(from, to, width)?.map((x) => new Date(x).getUTCFullYear()), now = day(2026, 8, 30);
  expect(years(day(1945), now, 800)).toEqual([1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020]);
  expect(years(day(1981), now, 1400)).toEqual([1985, 1990, 1995, 2000, 2005, 2010, 2015, 2020, 2025]);
  expect(years(day(1980, 5, 30), now, 800)![0]).toBe(1985);
  expect(years(day(2006), now, 800)).toBeUndefined();
});

it("keeps lines inside a scale whose limits fit few round steps", () => {
  const step = (min: number, max: number, height: number) => (valueAxis({ width: 800, height }, { min, max }) as unknown as { interval: number }).interval;
  expect([step(50, 100, 170), step(0, 100, 170), step(0, 100, 330), step(0.5, 1, 170), step(45, 70, 170)]).toEqual([25, 50, 20, 0.25, 5]);
});

it("gives every label of a scale the decimals of the finest one", () => {
  expect([[0.5, 0.6, 1], [0, 0.5, 1, 1.5], [2, 2.25, 2.5], [0, 30, 60], [500, 1000], [0.1 + 0.2, 1]].map(decimalsOf)).toEqual([1, 1, 2, 0, 0, 1]);
});
