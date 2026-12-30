import type { Schema } from "@/api/client";
import { monthEnd, addDays } from "@/app/periods";

/** Figures for a seasonal chart. The answer from `/api/seasonal` has this shape, and so does `seasonOf`. */
export type SeasonData = Pick<Schema<"SeasonalChart">, "freq" | "unit" | "year" | "dates" | "current" | "previous" | "avg" | "min" | "max" | "min10" | "max10"> & Partial<Pick<Schema<"SeasonalChart">, "history_years" | "p10" | "p25" | "p75" | "p90" | /** The last period with a figure. */ "at">>;
type Values = (number | null)[];

const isLeap = (y: number) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;

/**
 * Position in the year: month 1 to 12, or one of 52 fixed weeks counted from 1 January. The same rule as
 * `season_week` in core/calendar.py, so a comparison made here agrees with one from the server.
 */
export function seasonSlot(iso: string, freq: string): number {
  const y = Number(iso.slice(0, 4)), m = Number(iso.slice(5, 7));
  if (freq === "M") return m;
  const day = Math.round((Date.UTC(y, m - 1, Number(iso.slice(8, 10))) - Date.UTC(y, 0, 1)) / 86_400_000) + 1;
  return Math.min(Math.floor((day - (isLeap(y) && day >= 60 ? 1 : 0) - 1) / 7) + 1, 52);
}

/** The period that ends in a given slot of a given year: a month end, or the Friday inside that week. */
export function slotPeriod(year: number, slot: number, freq: string): string {
  if (freq === "M") return monthEnd(year, slot - 1);
  for (let i = 0; i < 9; i++) {
    const d = addDays(`${year}-01-01`, (slot - 1) * 7 + i);
    if (new Date(d).getUTCDay() === 5 && seasonSlot(d, freq) === slot) return d;
  }
  return addDays(`${year}-01-01`, (slot - 1) * 7);
}

/** The period that a slot of the chart stands for. In a year with 53 Fridays two weeks share the last slot, and the line ends with the last report. */
export const periodIn = ({ year, freq, at }: Pick<SeasonData, "year" | "freq" | "at">, slot: number): string => (at && Number(at.slice(0, 4)) === year && seasonSlot(at, freq) === slot ? at : slotPeriod(year, slot, freq));

const indexes = new WeakMap<string[], Map<string, number[]>>();
/** Where each year and slot sits in a run of periods. Tables ask thousands of times, so work it out once. */
function indexOf(periods: string[], freq: string): Map<string, number[]> {
  let index = indexes.get(periods);
  if (!index) {
    index = new Map();
    for (const [i, p] of periods.entries()) { const key = `${p.slice(0, 4)}/${seasonSlot(p, freq)}`; index.set(key, [...(index.get(key) ?? []), i]); }
    indexes.set(periods, index);
  }
  return index;
}

/** Values at the same point of the season in each of the years before `at`, oldest first. Two dates in one slot count as their mean. */
export function sameSeason(periods: string[], values: Values, freq: string, at: string, years = 5): { year: number; value: number; periods: string[] }[] {
  const index = indexOf(periods, freq), slot = seasonSlot(at, freq), year = Number(at.slice(0, 4));
  return Array.from({ length: years }, (_, k) => year - years + k).flatMap((y) => {
    const here = (index.get(`${y}/${slot}`) ?? []).filter((i) => values[i] !== null && values[i] !== undefined);
    return here.length ? [{ year: y, value: here.reduce((n, i) => n + values[i]!, 0) / here.length, periods: here.map((i) => periods[i]!) }] : [];
  });
}

/** Years that must be known before there is an average or a range: three of five, or six of ten. The server uses the same rule. */
const enough = (years: number) => Math.max(3, Math.ceil(0.6 * years));

/** Average and range, or null when too few years are known. */
export function normal(history: { value: number }[], years = 5): { avg: number; min: number; max: number } | null {
  if (history.length < enough(years)) return null;
  const v = history.map((h) => h.value);
  return { avg: v.reduce((a, b) => a + b, 0) / v.length, min: Math.min(...v), max: Math.max(...v) };
}

/** A seasonal chart for any run of values, such as a computed balance line that has no series of its own. */
export function seasonOf(periods: string[], values: Values, freq: string, unit: string, at = periods.at(-1) ?? ""): SeasonData {
  const n = freq === "M" ? 12 : 52, year = Number(at.slice(0, 4)), grid = new Map<number, (number[] | undefined)[]>();
  periods.forEach((p, i) => {
    const v = values[i];
    if (p > at || v === null || v === undefined) return;
    const y = Number(p.slice(0, 4)), slot = seasonSlot(p, freq) - 1, row = grid.get(y) ?? new Array<number[] | undefined>(n).fill(undefined);
    (row[slot] ??= []).push(v);
    grid.set(y, row);
  });
  const value = (y: number, slot: number) => { const v = grid.get(y)?.[slot]; return v ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  const line = (y: number): Values => Array.from({ length: n }, (_, i) => value(y, i));
  const band = (years: number, pick: (v: number[]) => number): Values => Array.from({ length: n }, (_, i) => {
    const v = Array.from({ length: years }, (_, k) => value(year - 1 - k, i)).filter((x): x is number => x !== null);
    return v.length >= enough(years) ? pick(v) : null;
  });
  // A "ten-year range" from fewer than ten years would claim too much, so leave it out.
  const first = periods.find((_, i) => values[i] !== null && values[i] !== undefined) ?? at, decade = Number(first.slice(0, 4)) <= year - 10;
  const none: Values = new Array<number | null>(n).fill(null);
  // The line of the year ends with the last report itself, where two weeks share the last slot, by the rule of `seasonal_chart` on the server.
  const current = line(year), last = periods.findLastIndex((p, i) => p <= at && values[i] !== null && values[i] !== undefined), end = periods[last];
  if (end && Number(end.slice(0, 4)) === year) current[seasonSlot(end, freq) - 1] = values[last]!;
  return {
    freq, unit, year, at: end, dates: Array.from({ length: n }, (_, i) => (freq === "M" ? monthEnd(year, i) : addDays(`${year}-01-04`, i * 7))),
    current, previous: line(year - 1), avg: band(5, (v) => v.reduce((a, b) => a + b, 0) / v.length), min: band(5, (v) => Math.min(...v)), max: band(5, (v) => Math.max(...v)),
    history_years: Array.from({ length: 5 }, (_, k) => year - 5 + k).filter((y) => grid.has(y)),
    min10: decade ? band(10, (v) => Math.min(...v)) : none, max10: decade ? band(10, (v) => Math.max(...v)) : none,
  };
}
