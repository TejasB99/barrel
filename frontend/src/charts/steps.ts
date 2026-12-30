import { delta } from "@/ui/format";
import type { TipRow } from "./tip";

export interface WaterfallStep {
  id: string;
  label: string;
  value: number | null;
  /** `total` is a level, such as opening stocks. Everything else moves the level up or down. */
  type: "total" | "step" | "residual";
  /** Extra lines for the tooltip, such as the figures behind a difference. */
  details?: TipRow[];
}
/** The step that holds the ones that did not fit. */
export const OTHERS = "others";
/** The least height of a line in pixels, so that names above each other do not touch. */
export const LINE = 14;
/** A step of at least this share of the largest one always has a line of its own. Two large steps can cancel out, and under one name nobody would see them. */
const MATTERS = 0.15;

/** The steps that a reader could see at all: levels, and moves that do not round to nothing. */
export const visibleSteps = (steps: WaterfallStep[], smallest = 0) => steps.filter((x) => x.type === "total" || Math.abs(x.value ?? 0) > smallest);

/**
 * The steps for the room there is. Where not all of them fit, the smallest stand together in one line in front of the
 * last level. So the names never touch, every step that matters is there, and the bars still add up.
 */
export function foldSteps(steps: WaterfallStep[], most: number, unit: string): WaterfallStep[] {
  const moves = steps.filter((x) => x.type !== "total"), size = (x: WaterfallStep) => Math.abs(x.value ?? 0), largest = Math.max(0, ...moves.map(size));
  const keep = Math.max(1, most - (steps.length - moves.length) - 1, moves.filter((x) => size(x) >= MATTERS * largest).length);
  if (steps.length <= most || moves.length - keep < 2) return steps;
  const small = new Set([...moves].sort((a, b) => size(b) - size(a)).slice(keep)), together = moves.filter((x) => small.has(x));
  const others: WaterfallStep = {
    id: OTHERS, label: `${together.length} smaller lines`, type: "step", value: together.reduce((n, x) => n + (x.value ?? 0), 0), details: together.map((x) => ({ name: x.label, text: delta(x.value, unit), unit })),
  };
  const kept = steps.filter((x) => !small.has(x)), last = kept.findLastIndex((x) => x.type === "total"), at = last > 0 ? last : kept.length;
  return [...kept.slice(0, at), others, ...kept.slice(at)];
}

/** The least height, in pixels, at which a waterfall still shows every step that matters. Give it to the box around the chart. */
export const leastHeight = (steps: WaterfallStep[], smallest = 0): number => foldSteps(visibleSteps(steps, smallest), 0, "").length * LINE + 8;

/** Where each bar starts and ends. */
export function levelsOf<T extends Pick<WaterfallStep, "type" | "value">>(steps: T[]): (T & { from: number; to: number })[] {
  let level = 0;
  return steps.map((x) => {
    const from = x.type === "total" ? 0 : level, to = x.type === "total" ? (x.value ?? level) : level + (x.value ?? 0);
    level = to;
    return { ...x, from, to };
  });
}
