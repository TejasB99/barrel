import type { MapInputs } from "../inputs";
import { distils, type Refinery } from "./centres";
import type { Thing } from "./stands";

/**
 * EIA lists every refinery once a year. What changed since then comes from public reports, which the server cites: a few
 * plants have closed, and a few more have trouble that somebody reported. For all others nobody outside knows the state, and
 * the map says nothing.
 */
export interface PlantReport {
  state: "normal" | "partial" | "shutdown";
  /** Shut for good. Its capacity no longer counts. */
  isClosed: boolean;
  /** The month in which it closed, such as "2026-04". */
  month: string | null;
  /** What the source says, who it is, and when that was. */
  text: string | null;
  publisher: string | null;
  published: string | null;
  url: string | null;
}

/** By refinery. A plant that is missing here has no report. */
export type Reports = ReadonlyMap<string, PlantReport>;

function reportOf({ status, report, closed = null }: Refinery): PlantReport | null {
  if (status === "unknown" && !closed) return null;
  const { publisher = null, published = null, url = null } = report?.source ?? {}, isClosed = closed !== null || (status === "shutdown" && /^closed\b/i.test(report?.text ?? ""));
  return { state: isClosed || status === "unknown" ? "shutdown" : status, isClosed, month: closed, text: report?.text ?? null, publisher, published, url };
}

/** The reports that hold on the day on screen. While time plays, today's news does not count, and a plant runs until the month in which it closed is over. */
export function reportsAt(plants: readonly Refinery[], playback: MapInputs["playback"]): Reports {
  const now = playback?.data.dates[Math.round(playback.week)]?.slice(0, 7), out = new Map<string, PlantReport>();
  for (const plant of plants) {
    const report = reportOf(plant);
    if (report && (!playback || (report.month && now && now > report.month))) out.set(plant.id, report);
  }
  return out;
}

/** Members of a thing that have not closed, with their crude capacity and the number of those that distil crude oil. */
export function openOf({ members }: Pick<Thing, "members">, reports: Reports): { capacity: number; refineries: number; closed: Refinery[] } {
  const closed = members.filter((m) => reports.get(m.id)?.isClosed), open = closed.length ? members.filter((m) => !closed.includes(m)) : members;
  return { capacity: open.reduce((sum, m) => sum + m.capacity_bcd, 0), refineries: open.filter(distils).length, closed };
}

/** Share of a thing that stands still, 0 to 1, by crude capacity: idle in EIA's list, or shut by a report. */
export function stillShare({ members, capacity }: Pick<Thing, "members" | "capacity">, reports: Reports): number {
  const isOff = (m: Refinery) => reports.get(m.id)?.state === "shutdown";
  // A site without a crude unit has no capacity to count: it stands still as a whole, or not at all.
  if (capacity <= 0) return members.every(isOff) ? 1 : 0;
  return Math.min(1, members.reduce((sum, m) => sum + (isOff(m) ? m.capacity_bcd : m.idle_bcd), 0) / capacity);
}
