import { day } from "../../ui/format";
import type { MapInputs } from "../inputs";
import type { Part } from "../miniatures/plant";
import type { Thing } from "./stands";

/** How busy the refineries of a region are. EIA reports this for regions only, never for one plant. */
export interface Runs {
  /** Percent of operable capacity, or null when there is no figure. */
  percent: number | null;
  /** The week of the figure during playback, in words. */
  week: string | null;
}

export function runsOf(region: string, runs: MapInputs["runs"], playback: MapInputs["playback"]): Runs {
  if (!playback) return { percent: runs?.[region] ?? null, week: null };
  const { data, week } = playback, values = data.utilization.find((u) => u.id === region)?.values, i = Math.floor(week), a = values?.[i] ?? null, b = values?.[i + 1] ?? a;
  const date = data.dates[Math.round(week)];
  return { percent: a === null || b === null ? null : a + (b - a) * (week - i), week: date ? day(date) : null };
}

/** Lamps without a figure to follow: lit, but nobody could mistake them for a busy region. */
const UNKNOWN = 0.62;
/** Utilization at which lamps are lowest and brightest. Weekly figures of the last ten years lie almost all between them. */
const SLOW = 55, FULL = 96;

/** Brightness of the lamps from 0 to 1. A region that runs at all is never dark: only idle plants are. */
export function lampsFor({ percent }: Runs): number {
  if (percent === null) return UNKNOWN;
  const t = Math.min(1, Math.max(0, (percent - SLOW) / (FULL - SLOW)));
  return percent <= 0 ? 0 : 0.26 + 0.74 * t ** 1.4;
}

/** Share of a thing's runs that a scenario takes away, by capacity. */
export function lostShare(thing: Thing, outages: Record<string, number> | undefined): number {
  if (!outages) return 0;
  const lost = offline(thing, outages);
  return thing.capacity > 0 ? Math.min(1, lost / thing.capacity) : Math.min(1, outages[thing.id] ?? 0);
}

/** Barrels a day that a scenario takes away. */
export const offline = ({ members }: Thing, outages: Record<string, number>) => members.reduce((sum, m) => sum + m.capacity_bcd * Math.min(1, outages[m.id] ?? 0), 0);

/**
 * Light of one part. `still` is the share of crude capacity that does not run, from `stillShare`. It stands dark: the crude
 * trains go out one after the other, and the rest of the plant dims with them. A plant that is all idle has no light at all.
 */
export function partLight(still: number, crudeTrains: number): (part: Part) => number {
  if (!still) return () => 1;
  if (still > 0.995) return () => 0;
  let train = 0;
  return ({ unit }) => (unit === "crude" && crudeTrains > 1 ? Math.min(1, Math.max(0, (1 - still) * crudeTrains - train++)) : 1 - still);
}
