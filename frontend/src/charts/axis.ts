import { paint, type Token } from "@/ui/colour";
import { num, tick } from "@/ui/format";
import { FONT, type ChartOption } from "./echarts";

export interface Size { width: number; height: number }
/** The helpers below return an axis that may lie in either direction, which ECharts types cannot express. */
export type Axis = NonNullable<ChartOption["xAxis"]> & NonNullable<ChartOption["yAxis"]>;

let pen: CanvasRenderingContext2D | null = null;
/** Width of a label in pixels, so room can be kept for it. */
export function textWidth(text: string, size = 11): number {
  pen ??= document.createElement("canvas").getContext("2d");
  if (!pen) return text.length * size * 0.5;
  pen.font = `${size}px ${FONT}`;
  return Math.ceil(pen.measureText(text).width);
}

/** Shorten a label to the room there is. */
export function fit(text: string, room: number, size = 11): string {
  if (textWidth(text, size) <= room) return text;
  let n = text.length;
  while (n > 1 && textWidth(`${text.slice(0, n).trimEnd()}…`, size) > room) n--;
  return `${text.slice(0, n).trimEnd()}…`;
}

/** A name on two lines, broken at the space nearest its middle. A single word stays as it is. */
export function onTwoLines(name: string): string {
  const spaces = [...name].flatMap((c, i) => (c === " " ? [i] : [])), middle = (name.length - 1) / 2;
  if (!spaces.length) return name;
  const at = spaces.reduce((a, b) => (Math.abs(b - middle) < Math.abs(a - middle) ? b : a));
  return `${name.slice(0, at)}\n${name.slice(at + 1)}`;
}

/** Labels above a plot, given by the middle and width of each: the row to put each one in so that none touch. */
export function stackLabels(labels: { x: number; width: number }[]): number[] {
  const ends: number[] = [], rows = new Array<number>(labels.length).fill(0);
  for (const i of labels.map((_, k) => k).sort((a, b) => labels[a]!.x - labels[b]!.x)) {
    const { x, width } = labels[i]!;
    let row = 0;
    while ((ends[row] ?? -Infinity) > x - width / 2) row++;
    ends[row] = x + width / 2 + 8;
    rows[i] = row;
  }
  return rows;
}

/** Where a label above a plot goes: over its mark or, near an edge, on the side that has room. `x` in the answer is the middle of the label. */
export function placeLabel(x: number, width: number, left: number, right: number): { x: number; align: "left" | "center" | "right" } {
  if (x - width / 2 < left) return { x: x + width / 2, align: "left" };
  if (x + width / 2 > right) return { x: x - width / 2, align: "right" };
  return { x, align: "center" };
}

/**
 * Position of a period on a time axis. A month is drawn at its first day, so its point stands over its own
 * name on the axis. A week is drawn at the Friday it ends on.
 */
export const timeOf = (iso: string, monthly: boolean) => Date.parse(`${monthly ? iso.slice(0, 7) + "-01" : iso.slice(0, 10)}T00:00:00Z`);
export const isMonthly = (dates: string[]) => dates.length > 1 ? dates.every((d) => new Date(Date.parse(d) + 86_400_000).getUTCDate() === 1) : false;

export function timeAxis({ width }: Size, extent: { min?: number; max?: number } = {}): Axis {
  const years = extent.min !== undefined && extent.max !== undefined ? roundYears(extent.min, extent.max, width) : undefined;
  return {
    type: "time", ...extent, splitNumber: Math.max(2, Math.round(width / 90)), axisTick: { show: true, customValues: years },
    axisLabel: { formatter: years ? (t: number) => String(new Date(t).getUTCFullYear()) : { year: "{yyyy}", month: "{MMM}", day: "{d} {MMM}", hour: "", minute: "", second: "", millisecond: "", none: "" }, margin: 6, customValues: years },
  } as unknown as Axis;
}

/** The first days of 1980, 1990 and so on, for a span of more than thirty years. ECharts would count from the first date, in steps such as eight years. */
export function roundYears(from: number, to: number, width: number): number[] | undefined {
  const [first, last] = [from, to].map((t) => new Date(t).getUTCFullYear()) as [number, number], years = last - first;
  if (years <= 30) return undefined;
  const every = [5, 10, 20].find((n) => (years / n) * 52 <= width) ?? 50, start = Math.ceil(first / every) * every;
  return Array.from({ length: Math.floor((last - start) / every) + 1 }, (_, i) => Date.UTC(start + i * every, 0, 1)).filter((t) => t >= from && t <= to);
}

/** The next step of 1, 2 or 5 times a power of ten. */
export function roundStep(raw: number): number {
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((m) => m * power).find((x) => x >= raw * 0.999)!;
}

/** Writes the labels of one scale. The chart sets `digits` as soon as it knows which labels there are. */
export interface Ticks { (value: number): string; digits: number }
/** Decimals of the finest label. The others get as many, so a scale reads 0.8, 0.9, 1.0 and never 0.8, 0.9, 1. */
export const decimalsOf = (values: number[]): number => Math.max(0, ...values.map((v) => tick(Number(v.toPrecision(12))).split(".")[1]?.length ?? 0));
function ticks(): Ticks { const write: Ticks = Object.assign((value: number) => (write.digits ? num(value, "", write.digits) : tick(value)), { digits: 0 }); return write; }

/** Horizontal grid lines about 50 px apart. The scale leaves out zero unless `zero` is set; bars always need zero. */
export function valueAxis({ height }: Size, { zero = false, min, max }: { zero?: boolean; min?: number; max?: number } = {}): Axis {
  const splits = Math.max(2, Math.min(7, Math.round(height / 58)));
  let interval: number | undefined;
  if (min !== undefined && max !== undefined) {
    // Lines are counted from the lower limit, so both limits have to be multiples of the step.
    const raw = (max - min) / splits, power = 10 ** Math.floor(Math.log10(raw)), whole = (v: number, s: number) => Math.abs(v / s - Math.round(v / s)) < 1e-6;
    const steps = [0.1, 1, 10].flatMap((k) => [1, 2, 5].map((m) => m * k * power)).filter((s) => whole(min, s) && whole(max, s));
    // From 50 to 100, steps of 50 would leave a high plot with a line at each end only. One of 25 fits there.
    const quarter = [2.5, 25].map((m) => m * power).find((s) => s >= raw * 0.999 && whole(min, s) && whole(max, s)), next = steps.find((s) => s >= raw * 0.999);
    // Without a step of 1, 2 or 5 that is large enough, one of 3 or 6 will do before the plot fills with lines.
    interval = (next !== undefined && quarter !== undefined && next > raw * 2.2 ? quarter : next) ?? [3, 6, 30, 60].map((m) => m * power).find((s) => s >= raw * 0.999 && whole(min, s) && whole(max, s)) ?? steps.at(-1);
  }
  return { type: "value", scale: !zero, min, max, splitNumber: splits, interval, axisLabel: { formatter: ticks(), margin: 6 } } as unknown as Axis;
}

/** Room for the tick labels of a value axis with fixed limits, so that plots above each other can start at the same place. */
export function tickRoom(axis: Axis): number {
  const { min, max, interval } = axis as unknown as { min: number; max: number; interval: number };
  const labels = Array.from({ length: Math.round((max - min) / interval) + 1 }, (_, i) => Number((min + i * interval).toPrecision(12))), digits = decimalsOf(labels);
  return Math.max(...labels.map((v) => textWidth(digits ? num(v, "", digits) : tick(v))));
}

/** Names along an axis. In a vertical list the first name is at the top, and long ones end in an ellipsis. */
export const nameAxis = (names: string[], { list = false, room = 0, ink = "--ink-3" as Token } = {}) => ({
  type: "category", data: names, inverse: list, axisTick: { show: false }, axisLine: { show: !list },
  axisLabel: { interval: list ? 0 : undefined, hideOverlap: !list, margin: 7, color: paint(ink), ...(list ? { width: room + 4, overflow: "truncate", fontSize: 12 } : {}) },
  ...(list ? { z: 6 } : {}),
}) as unknown as Axis;

/** Years under a long run of months: a tick and a label at each January, or at fewer if they would touch. A short run names its months. */
export function yearMarks(dates: string[], width: number) {
  const starts = dates.flatMap((d, i) => (d.slice(5, 7) === "01" ? [i] : []));
  if (dates.length <= 24 || starts.length < 2) return undefined;
  const every = [1, 2, 5, 10].find((n) => (starts.length / n) * 44 <= width) ?? 20, shown = new Set(starts.filter((i) => Number(dates[i]!.slice(0, 4)) % every === 0)), interval = (i: number) => shown.has(i);
  return { axisTick: { show: true, alignWithLabel: true, interval }, axisLabel: { interval, hideOverlap: true, margin: 6, formatter: (_: string, i: number) => dates[i]!.slice(0, 4) } };
}

/** A hairline at zero, for scales that go below it. */
export const zeroLine = () => ({ silent: true, symbol: "none", animation: false, label: { show: false }, lineStyle: { color: paint("--line-2"), width: 1, type: "solid" as const }, data: [{ yAxis: 0 }] });

/** The value whose date is closest to `x`. `times` runs from old to new. */
export function nearest(times: number[], x: number): number {
  let lo = 0, hi = times.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (times[mid]! < x) lo = mid; else hi = mid; }
  return Math.abs(times[lo]! - x) <= Math.abs(times[hi]! - x) ? lo : hi;
}

/** Limits that hold every value, with a little space, on round numbers. Use one result for charts that must share a scale. A low plot needs fewer `steps`. */
export function sharedScale(values: (number | null | undefined)[], zero = false, steps = 6): [number, number] {
  const known = values.filter((v): v is number => typeof v === "number" && Number.isFinite(v));
  if (!known.length) return [0, 1];
  let lo = Math.min(...known, zero ? 0 : Infinity), hi = Math.max(...known, zero ? 0 : -Infinity);
  if (lo === hi) { lo -= Math.abs(lo) * 0.1 || 1; hi += Math.abs(hi) * 0.1 || 1; }
  const step = roundStep((hi - lo) / steps);
  return [Math.floor(lo / step + 1e-9) * step, Math.ceil(hi / step - 1e-9) * step].map((v) => Number(v.toPrecision(12))) as [number, number];
}

/** Heights for line labels: each as near to its own line as it can be, inside the plot, and none touching another. */
export function spreadLabels(labels: { x: number; y: number; width: number }[], top: number, bottom: number, gap = 13): number[] {
  const out = labels.map((l) => Math.max(top, Math.min(bottom, l.y))), left = new Set(labels.keys());
  while (left.size) {
    // Only labels that share some width can touch.
    const near = [left.values().next().value!];
    for (const i of near) { left.delete(i); for (const k of left) if (labels[i]!.x < labels[k]!.x + labels[k]!.width && labels[k]!.x < labels[i]!.x + labels[i]!.width) { near.push(k); left.delete(k); } }
    near.sort((a, b) => out[a]! - out[b]!);
    near.forEach((i, n) => { if (n) out[i] = Math.max(out[i]!, out[near[n - 1]!]! + gap); });
    for (let n = near.length - 1; n >= 0; n--) out[near[n]!] = Math.min(out[near[n]!]!, n === near.length - 1 ? bottom : out[near[n + 1]!]! - gap);
  }
  return out;
}
