import { roundStep } from "./axis";

/** Equal bins whose edges fall on round numbers. A value on an edge belongs to the bin above it, except at the very top. */
export function histogram(values: number[], wanted = Math.min(40, Math.max(8, Math.round(1.6 * Math.sqrt(values.length))))): { from: number; to: number; count: number }[] {
  if (!values.length) return [];
  const lo = Math.min(...values), hi = Math.max(...values), step = roundStep((hi - lo) / wanted || Math.abs(hi) / 10 || 1);
  const first = Math.floor(lo / step + 1e-9), last = Math.max(first + 1, Math.ceil(hi / step - 1e-9));
  const clean = (x: number) => Number((x * step).toPrecision(12)), bins = Array.from({ length: last - first }, (_, i) => ({ from: clean(first + i), to: clean(first + i + 1), count: 0 }));
  for (const v of values) bins[Math.min(bins.length - 1, Math.max(0, Math.floor(v / step + 1e-9) - first))]!.count++;
  return bins;
}
