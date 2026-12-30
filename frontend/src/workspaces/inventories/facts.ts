import type { ForecastState } from "@/app/forecast";
import { stepPeriod } from "@/app/periods";
import type { Calculation, Freq } from "@/app/store";
import type { Ahead } from "@/charts";
import { sharedScale } from "@/charts/axis";
import type { SeasonData } from "@/charts/season";
import { atStart, day, delta, num, period, shortPeriod, withUnit } from "@/ui/format";
import { daysKey, stockKey, type Comparison, type Reading, type SameWeekTable, type Season } from "./data";

type Values = (number | null)[];
const WORDS = ["three", "four", "five", "six", "seven", "eight", "nine", "ten"];
/** "five" or "15", for a label such as "five-year average". */
export const spell = (years: number) => WORDS[years - 3] ?? String(years);
export const noun = (freq: string) => (freq === "M" ? "month" : "week");
/** "4 weeks", "1 month", "1 year". */
export const span = (periods: number, freq: string) => (periods === (freq === "M" ? 12 : 52) ? "1 year" : `${periods} ${noun(freq)}${periods === 1 ? "" : "s"}`);
/** From this size on, a shift in the average deserves a warning. */
const LARGE_SHIFT = 10;
/** How many years the average really holds. Early in a history, or without the pandemic, they are fewer than the reader chose. */
export const yearsIn = (r: Reading, chosen: number) => (r.compared.length ? Math.min(r.compared.length, chosen) : chosen);

/** Where the level stands: against the range of the chosen years, and against every year if it goes beyond them. */
export function standing(r: Reading, years: number): string {
  const { value, min, max } = r.stocks, e = r.extreme, when = `for this ${noun(r.freq)} of the year`;
  if (typeof value !== "number" || typeof min !== "number" || typeof max !== "number") return "There are too few earlier years to say what is normal.";
  // A level that prints like the end of the range would seem to contradict "above" or "below", so the words say how close it is.
  const edge = value < min ? min : value > max ? max : null, close = edge !== null && num(value, r.stocks.unit) === num(edge, r.stocks.unit);
  const place = `${value < min ? (close ? "Just below" : "Below") : value > max ? (close ? "Just above" : "Above") : "Inside"} the ${spell(yearsIn(r, years))}-year range`;
  const beyond = e && (e.since === null || Number(r.at.slice(0, 4)) - e.since > years) && (e.side === "low" ? value < min : value > max);
  return beyond ? `${place}, and the ${e.side}est ${when} since ${e.since ?? `figures began in ${e.first}`}.` : `${place} ${when}.`;
}

/** Whether the distance from normal is growing, against a quarter ago. */
export function direction(r: Reading): string {
  const now = r.levels[0]?.deviation_pct, before = r.levels.find((l) => l.periods === (r.freq === "M" ? 3 : 13)), then = before?.deviation_pct;
  if (typeof now !== "number" || typeof then !== "number" || !before) return "";
  const size = `${num(Math.abs(then), "%")}%`;
  if (Math.abs(now) < 1 && Math.abs(then) < 1) return "";
  if (Math.sign(now) !== Math.sign(then)) return `A quarter ago stocks were ${size} ${then < 0 ? "below" : "above"} average.`;
  if (Math.abs(Math.abs(now) - Math.abs(then)) < 1) return "The gap to average is about the same as a quarter ago.";
  return `The gap to average has ${Math.abs(now) < Math.abs(then) ? "narrowed" : "widened"}. It was ${size} a quarter ago.`;
}

/** "19.1% below average", for the end of a sentence. */
const fromAverage = (pct: number, their = "their") => { const size = num(Math.abs(pct), "%"); return size === "0.0" ? `at ${their} average` : `${size}% ${pct < 0 ? "below" : "above"} average`; };

/** EIA's total includes the Strategic Petroleum Reserve, which follows policy and not the market. This says where the rest stands, and how that was worked out. */
export function withoutReserve(r: Reading, years: number): { text: string; sum: Calculation } | null {
  const x = r.without_reserve, unit = r.stocks.unit, when = period(r.at, r.freq);
  if (!x || typeof x.deviation_pct !== "number") return null;
  return {
    text: fromAverage(x.deviation_pct),
    sum: {
      title: `Stocks without the Strategic Petroleum Reserve, against average, ${when}`, value: x.deviation_pct, unit: "%", change: true,
      formula: `Stocks minus the reserve, divided by the ${spell(yearsIn(r, years))}-year average of the same difference, minus 1`, basis: "BARREL's server calculates this from the figures below.",
      inputs: [{ label: `Stocks, ${when}`, value: r.stocks.value, unit, ref: r.stocks.ref }, { label: `Strategic Petroleum Reserve, ${when}`, value: x.reserve, unit, ref: x.reserve_ref }, { label: `${atStart(spell(yearsIn(r, years)))}-year average without the reserve`, value: x.avg, unit }],
      note: "The government decides when to fill or sell the reserve, so its level says little about the market.",
    },
  };
}

/** The balance counts all crude, and this screen leaves the reserve out. Without a word on it, the strip above the screen and the screen would seem to disagree. */
export function withReserve(r: Reading, years: number): { text: string; sum: Calculation } | null {
  const x = r.with_reserve, unit = r.stocks.unit, when = period(r.at, r.freq);
  if (!x || typeof x.deviation_pct !== "number") return null;
  return {
    text: fromAverage(x.deviation_pct),
    sum: {
      title: `Crude stocks with the Strategic Petroleum Reserve, against average, ${when}`, value: x.deviation_pct, unit: "%", change: true,
      formula: `All crude stocks divided by their ${spell(yearsIn(r, years))}-year average, minus 1`, basis: "BARREL's server calculates this from the figures below.",
      inputs: [{ label: `All crude stocks, ${when}`, value: x.value, unit, ref: x.ref }, { label: `${atStart(spell(yearsIn(r, years)))}-year average for this ${noun(r.freq)}`, value: x.avg, unit }],
      note: "The balance counts these barrels. The government decides when to fill or sell the reserve, so this screen compares commercial stocks.",
    },
  };
}

/** Crude at Cushing, Oklahoma, where the US crude future delivers: the level, and the end of the sentence. */
export function cushing(r: Reading): { level: string; ref: string | null | undefined; rest: string } | null {
  const x = r.cushing;
  if (!x || typeof x.value !== "number") return null;
  return { level: withUnit(x.value, x.unit), ref: x.ref, rest: typeof x.deviation_pct === "number" ? `, ${fromAverage(x.deviation_pct, "its")}` : "" };
}

/** What the weekly report adds to a screen of monthly figures, which are about three months old. In full, and as short as the title line needs it. */
export function newer(r: Reading): { short: string; full: string } {
  const { value, unit, deviation_pct: away } = r.stocks, level = withUnit(value, unit);
  return {
    short: `Latest weekly: ${level} on ${shortPeriod(r.at, "W")}${typeof away === "number" ? `, ${delta(away, "%")}%` : ""}`,
    full: `EIA's weekly report has stocks of ${level} for the week ending ${day(r.at)}${typeof away === "number" ? `, ${fromAverage(away)}` : ""}. Monthly figures come out about two months after the month.`,
  };
}

/** The months after the last report on the slots of the chart, for forecast mode. The first point is the last reading. Null while the chart is about another market. */
export function aheadOf(f: ForecastState | null, s: Season): Ahead | null {
  const { data, month, months = [] } = f ?? {};
  if (!data || !month || !months.length) return null;
  const about = { product: data.product, region: data.region, freq: "M" as const }, inDays = s.key === daysKey(about);
  if (!inDays && s.key !== stockKey(about)) return null;
  const at = (dates: string[], values: Values): Values => { const by = new Map(dates.map((d, i) => [d, values[i] ?? null])); return s.dates.map((d) => by.get(d) ?? null); };
  const none: Values = s.dates.map(() => null), line = (id: string): Values => { const l = data.stocks.find((x) => x.id === id); return l ? at(l.dates, l.values) : none; };
  // Days of supply come month by month from the balance, and without a range. The last reported month is the one to start from.
  const last = data.months.findLastIndex((m) => m.kind === "reported"), days = data.rows.find((r) => r.id === "days_supply")?.cells.slice(last).map((c) => c.value) ?? [];
  const [values, low, high] = inDays ? [at(data.months.slice(last).map((m) => m.month), days), none, none] : [line("forecast"), line("low80"), line("high80")];
  if (!values.some((v) => v !== null)) return null;
  const kinds = new Map(months.map((m) => [m.month, m.kind === "forecast" ? "Forecast" : "Estimate from weekly reports"])), guessed = new Set(months.flatMap((m) => (m.kind === "forecast" ? [] : [m.month])));
  return { name: "Forecast", values, low, high, kinds: s.dates.map((d) => kinds.get(d) ?? null), estimates: s.dates.map((d) => guessed.has(d)), chosen: s.dates.indexOf(month.month) };
}

/** The last time EIA changed what the figure counts, if that lies inside the years that the screen compares. */
export function restatement(r: Reading, years: number): { when: string; text: string } | null {
  const from = stepPeriod(r.at, r.freq as Freq, -Math.max(10, years) * (r.freq === "M" ? 12 : 52)), last = r.restated.findLast((x) => x.date <= r.at && x.date > from), unit = r.stocks.unit;
  return last ? { when: period(last.date, r.freq), text: `The level stepped by ${delta(last.size, unit)} ${unit}, so earlier years do not compare in full.` } : null;
}

/** Why there is no change between two dates. The second is part of the stretch, the first is where it starts. */
export function noChange(restated: Reading["restated"], from: string, to: string, freq: string): string {
  const hit = restated.find((x) => x.date > from && x.date <= to);
  return hit ? `EIA restated these stocks in ${period(hit.date, freq)}, so the two levels do not compare.` : "A figure is missing in this stretch of time.";
}

/** A warning when the average itself has moved, because the same level then reads very differently. */
export function movedNormal(r: Reading): string | null {
  const m = r.normal_shift;
  if (!m || typeof m.pct !== "number" || Math.abs(m.pct) < LARGE_SHIFT) return null;
  const years = ([a, b]: [number, number]) => `${a}\u2013${b}`, side = (v: number) => (v < 0 ? "below" : "above"), size = (v: number) => `${num(Math.abs(v), "%", 0)}%`;
  const text = `The ${years(m.recent_years)} average is ${size(m.pct)} ${side(m.pct)} that of ${years(m.earlier_years)}.`;
  return typeof m.against_earlier_pct === "number" ? `${text} Against those earlier years, stocks are ${size(m.against_earlier_pct)} ${side(m.against_earlier_pct)} normal.` : text;
}

/** What stocks did next in earlier years. Without a majority both sides are named, because a year without a change is neither. */
export function followed(t: SameWeekTable): string {
  const { years_after_4: known, builds_after_4: up, draws_after_4: down } = t, monthly = t.freq === "M";
  if (!known) return "No earlier year has figures for the weeks that followed.";
  const next = monthly ? "month" : "four weeks", later = monthly ? "two months" : "eight weeks";
  const what = 2 * up > known ? `rose in ${up}` : 2 * down > known ? `fell in ${down}` : `rose in ${up} and fell in ${down}`;
  return `Over the next ${next} stocks ${what} of ${known} earlier years. The average change was ${delta(t.average_after_4, t.unit)} ${t.unit}, and ${delta(t.average_after_8, t.unit)} over ${later}.`;
}

/** The lowest and highest level. From 1,000 on the decimals say nothing, and would not fit. */
export const rangeOf = ({ min, max, unit }: Reading["stocks"]) => [min, max].map((v) => num(v, unit, Math.abs(v ?? 0) >= 1000 ? 0 : undefined)).join(" to ");

/** Values as percent above or below an average. There is no percent of nothing. */
const shareOf = (avg: Values) => (v: Values): Values => v.map((x, i) => { const a = avg[i]; return typeof x === "number" && typeof a === "number" && Math.abs(a) > 1e-9 ? 100 * (x / a - 1) : null; });
export const aheadOfAverage = (a: Ahead, avg: Values): Ahead => { const share = shareOf(avg); return { ...a, values: share(a.values), low: share(a.low), high: share(a.high) }; };

/** The same chart as percent above or below the average, which then lies at zero. Ten years against an average of five say little, and would take most of the height. */
export function ofAverage(s: Season): SeasonData & { years: Record<string, Values> } {
  const none: Values = s.avg.map(() => null), share = shareOf(s.avg);
  return {
    freq: s.freq, unit: "%", year: s.year, at: s.at, dates: s.dates, history_years: s.history_years, avg: share(s.avg), current: share(s.current), previous: share(s.previous), min: share(s.min), max: share(s.max), min10: none, max10: none,
    p10: share(s.p10), p25: share(s.p25), p75: share(s.p75), p90: share(s.p90), years: Object.fromEntries(Object.entries(s.years).map(([y, v]) => [y, share(v as Values)])),
  };
}

/** One scale for every region. It holds all lines in full. A range that goes far beyond them is cut off, so that it cannot flatten the rest. */
export function regionScale(regions: Pick<Comparison["regions"][number], "current" | "previous" | "min" | "max">[]): [number, number] {
  const known = (v: Values) => v.filter((x): x is number => typeof x === "number"), lines = regions.flatMap((r) => [...known(r.current), ...known(r.previous)]);
  const far = Math.max(40, 1.15 * Math.max(0, ...lines.map(Math.abs)));
  return sharedScale([...lines, ...regions.flatMap((r) => [...known(r.min), ...known(r.max)]).filter((x) => Math.abs(x) <= far)], true);
}

/** Stocks against their average, with the level of each year behind it. */
export function againstAverage(r: Reading): Calculation {
  const { stocks: { value, avg, unit, ref, deviation_pct }, compared } = r;
  return {
    title: `Stocks against the ${spell(compared.length)}-year average, ${period(r.at, r.freq)}`, value: deviation_pct ?? null, unit: "%", change: true,
    formula: `Stocks divided by the average for the same ${noun(r.freq)} in earlier years, minus 1`, basis: "BARREL's server calculates this from the figures below.",
    inputs: [{ label: `Stocks, ${period(r.at, r.freq)}`, value, unit, ref }, ...compared.map((y) => ({ label: y.reports.length > 1 ? `Last two weeks of ${y.year}, average` : period(y.reports[0]!.date, r.freq), value: y.value, unit, ref: y.reports.length > 1 ? () => meanOf(y, unit) : y.reports[0]!.ref }))],
    note: `The average of these ${compared.length} years is ${withUnit(avg, unit)}.`,
  };
}

/** A year with 53 Fridays has two weeks at its end that share a place, and their mean is compared with other years. */
const meanOf = (y: Reading["compared"][number], unit: string): Calculation => ({
  title: `Stocks at the end of ${y.year}`, value: y.value, unit, formula: "The average of both weeks",
  inputs: y.reports.map((x) => ({ label: period(x.date, "W"), value: x.value, unit, ref: x.ref })), note: `${y.year} had 53 weeks. BARREL's years have 52, so the last two count as one.`,
});

/** The change over a number of periods, or how far it went beyond the usual change. */
export function changeOver(r: Reading, periods: number, what: "change" | "excess"): Calculation {
  const move = r.moves.find((m) => m.periods === periods)!, before = stepPeriod(r.at, r.freq as Freq, -periods), over = span(periods, r.freq), unit = r.stocks.unit, series = r.stocks.ref!.split("@")[0]!;
  const start = typeof r.stocks.value === "number" && move.change !== null ? r.stocks.value - move.change : null;
  const levels = [{ label: `Stocks, ${period(r.at, r.freq)}`, value: r.stocks.value, unit, ref: r.stocks.ref }, { label: `Stocks, ${period(before, r.freq)}`, value: start, unit, ref: `${series}@${before}` }];
  return what === "change"
    ? { title: `Change in stocks over ${over}`, value: move.change, unit, change: true, formula: "The later level minus the earlier one", inputs: levels }
    : { title: `Change beyond the usual, over ${over}`, value: move.excess, unit, change: true, formula: `The change over ${over}, minus the usual change over the same ${noun(r.freq)}s of earlier years`, inputs: [...levels, { label: "Usual change", value: move.normal, unit }] };
}

/** Time until the low, in words. Without a range there is no low, and the panel says so instead. */
export function untilLow(r: Reading): string {
  if (r.days_to_low === null) return r.low_note.startsWith("At this pace") ? `none in ${r.freq === "M" ? "6 months" : "26 weeks"}` : "not falling";
  return r.days_to_low === 0 ? "already below" : `${r.days_to_low} days, ${shortPeriod(r.low_date!, "W")}`;
}
