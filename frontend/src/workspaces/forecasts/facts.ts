import { addDays } from "@/app/periods";
import { roundStep, sharedScale } from "@/charts/axis";
import { NOT_REPORTED, num, shortMoment } from "@/ui/format";

type Values = (number | null)[];

/** A share between 0 and 1, in whole percent. */
export const percent = (p: number | null | undefined) => (typeof p === "number" ? `${num(100 * p, "", 0)}%` : NOT_REPORTED);

/** When a version was trained, which is what tells two versions apart. The time stands in its name: `nowcast/stocks/stocks-20261229T190529Z`. Null for a fixed method. */
export const trainedAt = (model: string): string | null => /(\d{8}T\d{6}Z)$/.exec(model)?.[1]?.replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z$/, "$1-$2-$3T$4:$5:$6Z") ?? null;
/** The same for a column, on the reader's clock like every other time on the screen, and without the name of the zone. */
export const versionOf = (model: string, zone?: string): string => { const at = trainedAt(model); return at ? shortMoment(at, zone).replace(/ \S+$/, "") : model; };

/** One scale for a column of bars. It covers every value and keeps zero in view. */
export interface Scale { min: number; max: number; ticks: number[] }
export function scaleOf(values: (number | null | undefined)[], most = 7): Scale {
  const known = [0, ...values.filter((v): v is number => typeof v === "number" && Number.isFinite(v))], low = Math.min(...known), high = Math.max(...known);
  if (low === high) return { min: -1, max: 1, ticks: [-1, 0, 1] };
  const step = roundStep((high - low) / most), ticks: number[] = [];
  for (let k = Math.ceil(low / step - 1e-9); k <= Math.floor(high / step + 1e-9); k++) ticks.push(k === 0 ? 0 : Number((k * step).toPrecision(10)));
  const pad = (high - low) * 0.02;
  return { min: low - pad, max: high + pad, ticks };
}
/** Where a value lies on a scale, in percent of its width. */
export const placeOn = ({ min, max }: Scale, value: number) => ((value - min) / (max - min)) * 100;

/**
 * Limits for a chart of a few lines with a usual range behind them. The range may widen the scale a little. Where it
 * lies far from the lines it runs off the plot instead of pressing them flat, and `beyond` says how far it goes.
 */
export function focusOn(lines: Values[], low: Values, high: Values, room = 0.15): { scale: [number, number]; beyond: { low: number | null; high: number | null } } {
  const known = (v: Values) => v.filter((x): x is number => typeof x === "number"), subject = lines.flatMap(known), from = Math.min(...subject), to = Math.max(...subject), more = (to - from) * room;
  const bottom = Math.min(...known(low)), top = Math.max(...known(high)), scale = sharedScale([Math.min(from, Math.max(bottom, from - more)), Math.max(to, Math.min(top, to + more))], false, 8);
  return { scale, beyond: { low: bottom < scale[0] ? bottom : null, high: top > scale[1] ? top : null } };
}

/** From one level to another, one cause at a time. `from` and `to` are the two ends of each bar. */
export interface Step { id: string; name: string; from: number; to: number; effect: number | null; level?: boolean }
export function stepsBetween(start: { name: string; value: number }, causes: { id: string; name: string; effect: number | null }[], end: { name: string; value: number }): Step[] {
  let level = start.value;
  const middle = causes.map((c): Step => { const from = level; level += c.effect ?? 0; return { id: c.id, name: c.name, from, to: level, effect: c.effect }; });
  return [{ id: "start", name: start.name, from: start.value, to: start.value, effect: null, level: true }, ...middle, { id: "end", name: end.name, from: end.value, to: end.value, effect: null, level: true }];
}

export interface Track { dates: string[]; actual: Values; estimate: Values; low: Values; high: Values }
/** Levels as changes from the report of the week before. A week without the report before it has no change. */
export function asChanges(t: Track): Track {
  const before = new Map(t.dates.map((d, i) => [d, t.actual[i]])), minus = (v: Values): Values => v.map((x, i) => { const b = before.get(addDays(t.dates[i]!, -7)); return typeof x === "number" && typeof b === "number" ? x - b : null; });
  return { dates: t.dates, actual: minus(t.actual), estimate: minus(t.estimate), low: minus(t.low), high: minus(t.high) };
}
/** Published figures outside the range that was given for them, and all the others. The first years have no range, so not every other figure was inside one. */
export function splitByRange(t: Track): { outside: Values; others: Values } {
  const missed = t.actual.map((a, i) => { const low = t.low[i], high = t.high[i]; return typeof a === "number" && typeof low === "number" && typeof high === "number" && (a < low || a > high); });
  return { outside: t.actual.map((a, i) => (missed[i] ? a! : null)), others: t.actual.map((a, i) => (missed[i] ? null : (a ?? null))) };
}

/** A difference this small, in percent, is none: the server's sentence calls such a forecast "about the same" as the rule. */
export const LEVEL = 0.5;

/** How many of the yes-or-no answers are yes. Unknown ones do not count. */
export const share = (answers: (boolean | null | undefined)[]) => { const known = answers.filter((a) => typeof a === "boolean"); return { yes: known.filter(Boolean).length, of: known.length }; };

/** The average of the known values, or null if there are none. */
export const mean = (values: (number | null | undefined)[]): number | null => { const known = values.filter((v): v is number => typeof v === "number"); return known.length ? known.reduce((a, b) => a + b, 0) / known.length : null; };
