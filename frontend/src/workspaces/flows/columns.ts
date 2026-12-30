import { useMemo } from "react";
import type { Schema } from "@/api/client";
import type { Column } from "@/ui";
import { delta } from "@/ui/format";
import { awayOf, compared, TOO_SMALL } from "./facts";

type Seasonal = Schema<"Seasonal">;

/** A column with its place in the order of importance. 0 always stays. */
export type Ranked<T> = Column<T> & { need: number };
/** The columns that fit in a width, in their own order. Where there is no room for all, the least important go. */
export function roomFor<T>(columns: Ranked<T>[], width: number): Column<T>[] {
  let left = width || Infinity;
  const kept = new Set<string>();
  for (const c of [...columns].sort((a, b) => a.need - b.need)) if (c.need === 0 || c.width <= left) { kept.add(c.id); left -= c.width; }
  return columns.filter((c) => kept.has(c.id));
}

/** For a table: the columns that fit in its width, and all of them for the CSV file. */
export const useRoom = <T>(all: Ranked<T>[], width: number) => ({ columns: useMemo(() => roomFor(all, width), [all, width]), fileColumns: all });

/** How far a volume is from normal for the month. The same column in every table of this screen. */
export function againstNormal<T>(volume: (row: T) => Seasonal | null, name: (row: T) => string): Column<T> {
  const tiny = (v: Seasonal | null) => v !== null && typeof v.value === "number" && typeof v.avg === "number" && awayOf(v) === null;
  return {
    id: "average", header: "vs 5-yr", unit: "%", about: "Distance from the average of the same month in the five years before", width: 72, grow: 1, change: true,
    value: (r) => awayOf(volume(r)), text: (r) => (tiny(volume(r)) ? "" : delta(awayOf(volume(r)), "%")), tip: (r) => (tiny(volume(r)) ? TOO_SMALL : undefined),
    lineage: (r) => { const v = volume(r); return v && awayOf(v) !== null ? compared(v, name(r), "average") : null; },
  };
}
