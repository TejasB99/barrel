import type { Schema } from "@/api/client";
import type { ForecastState } from "@/app/forecast";
import { stepPeriod } from "@/app/periods";
import type { Calculation, Freq } from "@/app/store";
import type { Ahead, Fan } from "@/charts";
import { normal, sameSeason } from "@/charts/season";
import { atStart, inSentence, num, period } from "@/ui/format";
import type { Frame, Line, Summary, SummaryColumn } from "./data";

type Values = (number | null)[];
const minus = (a: number | null | undefined, b: number | null | undefined) => (typeof a === "number" && typeof b === "number" ? a - b : null);

/** The usual level and range for one period, from the same point in the five years before it. */
export const usual = (periods: string[], values: Values, freq: string, at: string) => normal(sameSeason(periods, values, freq, at));

/** Comparisons for the last period of a line, by the rules the server uses for the lines of a balance. */
export function summarise(periods: string[], values: Values, freq: string): Summary {
  const at = periods.at(-1) ?? "", current = values.at(-1) ?? null, previous = values.at(-2) ?? null, history = sameSeason(periods, values, freq, at), n = normal(history);
  const year_ago = history.find((h) => h.year === Number(at.slice(0, 4)) - 1)?.value ?? null;
  return { current, previous, change: minus(current, previous), year_ago, yoy: minus(current, year_ago), avg: n?.avg ?? null, vs_avg: minus(current, n?.avg), min: n?.min ?? null, max: n?.max ?? null, history_years: history.length };
}

/** How a comparison was worked out, with the figures behind it. */
export function calculation(line: Line, periods: string[], freq: string, column: SummaryColumn): Calculation {
  const at = periods.at(-1)!, before = periods.at(-2)!, { summary: s, unit } = line, name = line.parent ? `${line.parent.label}: ${line.label}` : line.label, word = freq === "M" ? "month" : "week";
  const point = (p: string, value: number | null) => ({ label: period(p, freq), value, unit, ref: line.ref(p) as string | null });
  const history = sameSeason(periods, line.values, freq, at), now = point(at, s.current);
  const years = history.map((h) => ({ ...point(h.periods.at(-1)!, h.value), ...(h.periods.length > 1 ? { label: `${h.year}, mean of ${h.periods.length} weeks` } : {}) })), last = years.filter((_, i) => history[i]!.year === Number(at.slice(0, 4)) - 1);
  switch (column) {
    case "previous": return { title: `${name}, the ${word} before`, value: s.previous, unit, formula: `The figure for ${period(before, freq)}`, inputs: [point(before, s.previous)] };
    case "change": return { title: `${name}, change on the ${word}`, value: s.change, unit, change: true, formula: `This ${word} minus the ${word} before`, inputs: [now, point(before, s.previous)] };
    case "year_ago": return { title: `${name}, a year ago`, value: s.year_ago, unit, formula: `The same ${word} of last year`, inputs: last };
    case "yoy": return { title: `${name}, change on the year`, value: s.yoy, unit, change: true, formula: `This ${word} minus the same ${word} of last year`, inputs: [now, ...last] };
    case "avg": return { title: `${name}, five-year average`, value: s.avg, unit, formula: `Average of the same ${word} in the last five years`, inputs: years, note: s.avg === null ? "There is no average, because fewer than three of the five years were reported." : undefined };
    case "vs_avg": return { title: `${name}, against the five-year average`, value: s.vs_avg, unit, change: true, formula: `This ${word} minus the average of the same ${word} in the last five years`, inputs: [now, ...years] };
  }
}

/** What BARREL expects of a line in the months after the last report. */
export interface Expected extends Fan { last: { date: string; value: number | null }; /** What each month is: an estimate or a forecast. */ kinds: string[]; /** The month that the top bar names. */ shown: string }

/** The months ahead of a line, in forecast mode. Null beside an earlier balance, which they do not follow, and for a line that the forecast leaves out. */
export function expected(f: ForecastState | null, { product, region, freq, at }: Pick<Frame, "product" | "region" | "freq" | "at">, line: string): Expected | null {
  const { data, month } = f ?? {}, row = data?.rows.find((r) => r.id === line), here = data?.months.findIndex((m) => m.month === at) ?? -1;
  if (!data || !month || !row || here < 0 || freq !== "M" || data.product !== product || data.region !== region || data.last_month !== at) return null;
  const months = data.months.slice(here + 1), cells = row.cells.slice(here + 1), of = (key: "value" | "low80" | "high80" | "low95" | "high95"): Values => cells.map((c) => c[key] ?? null);
  if (!of("value").some((v) => v !== null)) return null;
  return {
    dates: months.map((m) => m.month), median: of("value"), low80: of("low80"), high80: of("high80"), low95: of("low95"), high95: of("high95"),
    last: { date: at, value: row.cells[here]?.value ?? null }, kinds: months.map((m) => (m.kind === "estimated" ? "Estimate from weekly reports" : "Forecast")), shown: month.month,
  };
}

/** The same months in their places in a seasonal chart, joined to the last report. Null if the chart is of a year without any. */
export function aheadIn(e: Expected, dates: string[]): Ahead | null {
  const place = new Map(e.dates.map((d, i) => [d, i])), of = <T>(list: (T | null)[], last: T | null = null) => dates.map((d) => (d === e.last.date ? last : (list[place.get(d) ?? -1] ?? null)));
  const kinds = of<string>(e.kinds), edge = e.high80.some((v) => v !== null) ? e.last.value : null;
  return kinds.some(Boolean) ? { name: "Forecast", values: of(e.median, e.last.value), low: of(e.low80, edge), high: of(e.high80, edge), kinds, chosen: dates.indexOf(e.shown) } : null;
}

/** Published inventories as a line of the workbook, for places that have no balance. A period that EIA skipped stays in the list, without a value. */
export function stockLine(series: Schema<"Line">, freq: Freq, at: string): { line: Line; frame: Pick<Frame, "freq" | "at" | "periods"> } | null {
  const known = new Map(series.dates.map((d, i) => [d, series.values[i] ?? null])), first = series.dates[0], last = series.dates.findLast((d) => d <= at);
  if (!first || !last) return null;
  // The first period of all still needs one before it, because every screen compares two.
  const periods = first === last ? [stepPeriod(first, freq, -1)] : [];
  for (let p = first; p <= last; p = stepPeriod(p, freq, 1)) periods.push(p);
  const values = periods.map((p) => known.get(p) ?? null);
  const line: Line = {
    id: "stocks_end", label: "Ending stocks", unit: series.unit, data_class: series.data_class, kind: "stock", sign: 0, values, summary: summarise(periods, values, freq), about: series.note ?? "", expandable: false,
    ref: (period, column) => (column ? () => calculation(line, periods, freq, column) : `series:${series.key ?? series.id}@${period}`),
  };
  return { line, frame: { freq, at: last, periods } };
}

/** The distance from the average as a share of it. Only for amounts that cannot go below zero, because a share of a net figure means nothing. */
export const share = (line: Pick<Line, "summary" | "kind" | "id">): number | null => {
  const { avg, vs_avg, current, min } = line.summary, isNet = line.id === "stock_change" || line.id === "residual" || line.id === "adjustments" || line.id.startsWith("net_receipts") || line.id.startsWith("implied_") || Math.min(current ?? 0, min ?? 0) < 0;
  return isNet || avg === null || vs_avg === null || avg < 0.05 ? null : (100 * vs_avg) / avg;
};

/** What the parts of a line leave open has the id "rest". It needs a line of its own only where some of it is in the columns on screen. */
export const inSight = (part: Pick<Line, "id" | "values" | "summary">, periods: string[], columns: ReadonlySet<string>): boolean => {
  const { current, previous, year_ago, avg } = part.summary;
  return !part.id.endsWith("/rest") || [current, previous, year_ago, avg].some(Boolean) || periods.some((p, i) => columns.has(p) && !!part.values[i]);
};

/** A line without a barrel in the last year, such as ethanol in a distillate balance. It keeps its place in the table and steps back. */
export const isIdle = ({ values }: Pick<Line, "values">, freq: string): boolean => values.slice(freq === "M" ? -13 : -53).every((v) => Math.abs(v ?? 0) < 0.05);

interface Range { min: number | null; max: number | null }
/**
 * Whether a value lies outside its five-year range. A difference too small to see in the printed figures does not
 * count, and neither does the residual, which is rounding error by design.
 */
export function outside(line: Pick<Line, "id" | "unit">, value: number | null | undefined, range: Range | null | undefined): "below" | "above" | null {
  if (typeof value !== "number" || !range || range.min === null || range.max === null || line.id === "residual") return null;
  const seen = num(value, line.unit);
  return value < range.min && seen !== num(range.min, line.unit) ? "below" : value > range.max && seen !== num(range.max, line.unit) ? "above" : null;
}

export interface Outlier { line: Line; side: "below" | "above"; value: number; min: number; max: number }

/** Lines that repeat another one: sums, the two sides of net receipts, and the second measure of days. */
const REPEATS = new Set(["total_supply", "total_disposition", "stocks_begin", "receipts", "shipments", "days_cover"]);

/** Lines that lie outside the range of the last five years for the time of year, furthest out first. No fact is listed twice. */
export function outliers(lines: Line[]): Outlier[] {
  return lines.flatMap((line): (Outlier & { far: number })[] => {
    const { current: value, min, max } = line.summary, side = REPEATS.has(line.id) ? null : outside(line, value, line.summary);
    if (!side || value === null || min === null || max === null) return [];
    return [{ line, side, value, min, max, far: (side === "below" ? min - value : value - max) / (max - min || Math.abs(max) || 1) }];
  }).sort((a, b) => b.far - a.far).map(({ far: _, ...o }) => o);
}

/**
 * Says which steps of the change are one figure and not a difference, because only one of the two periods
 * reported the line. The arithmetic must still count them, or it would not add up.
 */
export function oneSided(steps: Pick<Schema<"Contribution">, "label" | "now" | "reference" | "incomplete">[], now: string, reference: string): string[] {
  return ([["reference", reference, now], ["now", now, reference]] as const).flatMap(([empty, blank, other]) => {
    const names = steps.filter((c) => c.incomplete && c[empty] === null).map((c) => inSentence(c.label));
    return names.length ? [`${atStart(blank)} has no figure for ${names.join(" or ")}, so ${names.length > 1 ? "those steps show" : "that step shows"} ${other} alone.`] : [];
  });
}
