import type { Schema } from "@/api/client";
import { addDays, daysBetween, isDay, periodAt, stepPeriod } from "@/app/periods";
import { day, month } from "@/ui/format";

/** Weeks of a replay, and where the reader stands in them. Everything here is plain arithmetic on dates. */

export type Frames = Schema<"ReplayFrames">;
export type EventCard = Schema<"EventCard">;
export type EventMove = Schema<"EventMove">;

export interface Period {
  /** First and last week to ask the server for. */
  start: string;
  end: string;
  /** The week on which the replay opens, and to which Reset goes back. */
  open: string;
}

/** The server plays five years at most. */
export const MOST_WEEKS = 262;
/** Weeks before a date of the reader's own, so that the first picture has a past. */
const LEAD = 13;
/** The most weeks that a reader can choose. */
export const OWN_WEEKS = MOST_WEEKS - LEAD - 1;
/** The first week that the server replays. Before it there are too few years to say what was usual. */
export const FIRST_WEEK = "2003-01-03";
/** EIA publishes a week on the Wednesday after it ends. A holiday can add a day or two. */
const RELEASE_DAYS = 5;

/** An event with weeks to play. A plant that changes its owner moves no oil, and what has not begun has no weeks. */
export const canReplay = (e: Pick<EventCard, "replay_start" | "replay_end" | "category">) => e.replay_start !== null && e.replay_end !== null && e.category !== "sale";

/** When an event began, no more exact than the source is. */
export function began({ start, start_precision: precision }: Pick<EventCard, "start" | "start_precision">): string {
  if (!start) return "";
  if (precision === "year") return start.slice(0, 4);
  if (precision === "quarter") return `Q${Math.ceil(Number(start.slice(5, 7)) / 3)} ${start.slice(0, 4)}`;
  if (precision === "month") return month(start);
  return precision === "by" ? `by ${day(start)}` : precision === "week" ? `week to ${day(start)}` : day(start);
}

/** An event opens in the last week that ended before it began, so the first step forward brings the news. */
export function periodOf({ start, replay_start, replay_end }: Pick<EventCard, "start" | "replay_start" | "replay_end">): Period | null {
  if (!replay_start || !replay_end) return null;
  const before = start ? periodAt(addDays(start, -1), "W") : replay_start;
  return { start: replay_start, end: replay_end, open: before < replay_start || before > replay_end ? replay_start : before };
}

/** Weeks that the reader chose. Some weeks before the first one come with them. */
export function ownPeriod(from: string, to: string): Period | null {
  if (!isDay(from) || !isDay(to)) return null;
  const open = periodAt(from, "W"), last = periodAt(to, "W");
  if (last <= open) return null;
  const most = stepPeriod(open, "W", OWN_WEEKS), end = last < most ? last : most, lead = stepPeriod(open, "W", -LEAD);
  return { start: open > FIRST_WEEK && lead < FIRST_WEEK ? FIRST_WEEK : lead, end, open };
}

/** The week in the name of a large move, such as `move:ULSD_NYH_USGC:2022-06-10`: the last one of its four. */
export const moveWeek = (id: string | null): string | null => { const week = /^move:[^:]+:(\d{4}-\d\d-\d\d)$/.exec(id ?? "")?.[1]; return isDay(week) ? week : null; };

/** The replay of a large move opens before its four weeks and runs for half a year after them. */
export function movePeriod(id: string): Period | null {
  const week = moveWeek(id);
  return week ? ownPeriod(stepPeriod(week, "W", -4), stepPeriod(week, "W", 26)) : null;
}

/** Weeks that EIA has published, out of those that somebody asked for. Null when there are none. */
export function within(period: Period | null, newest: string | undefined): Period | null {
  if (!period || !newest || period.end <= newest) return period;
  return period.start < newest ? { start: period.start, end: newest, open: period.open < newest ? period.open : period.start } : null;
}

/** A year from a date on, for a date that somebody chose elsewhere. Near the end of the data it is the year up to the newest week, so that there is something to play. */
export function yearFrom(date: string, newest?: string): { from: string; to: string } {
  const from = periodAt(date, "W"), to = stepPeriod(from, "W", 52);
  return newest && to > newest ? { from: stepPeriod(newest, "W", -52), to: newest } : { from, to };
}

export interface Shared { at: string | null; asOf: string | null }

/** The shared date for a week before its frames are here. It may be a day too early, and never too late. */
export const openingDate = (open: string, isBlind: boolean): Shared => (isBlind ? { asOf: addDays(open, RELEASE_DAYS), at: null } : { asOf: null, at: open });

/** The shared date that belongs to a frame. In blind mode it is the day of the report, so every other part of the screen knows the same. */
export const sharedDate = ({ dates, released }: Pick<Frames, "dates" | "released">, i: number, isBlind: boolean): Shared => (isBlind ? { asOf: released[i]!, at: null } : { asOf: null, at: dates[i]! });

/** The frame that belongs to the shared date: the newest week that was public by the "as of" date, or the week of the date itself. */
export function frameAt({ dates, released }: Pick<Frames, "dates" | "released">, { at, asOf }: Shared): number {
  const known = asOf ? released.findLastIndex((d) => d <= asOf) : dates.length - 1, seen = at ? dates.findLastIndex((d) => d <= at) : dates.length - 1;
  return Math.max(0, Math.min(known, seen));
}

/** Whether the shared date lies in these weeks. A report comes out a few days after its week, and the next one a week later. */
export function isInside({ start, end }: Period, { at, asOf }: Shared): boolean {
  const date = at ?? asOf;
  return date !== null && date >= start && daysBetween(end, date) <= (at ? 6 : RELEASE_DAYS + 8);
}

/** The documented case about a product that had begun by the shared date, and whose weeks hold it: the newest one. */
export function caseAt(events: readonly EventCard[], product: string, date: Shared): EventCard | null {
  const day = date.at ?? date.asOf ?? "", holds = (e: EventCard) => { const period = periodOf(e); return period !== null && isInside(period, date); };
  return events.filter((e) => e.case && e.products.includes(product) && e.start !== null && e.start <= day && holds(e)).sort((a, b) => b.start!.localeCompare(a.start!))[0] ?? null;
}

/** The next week in which something became public, or null. */
export function nextNews(events: Frames["events"], i: number): number | null {
  const later = events.flatMap((e) => [e.from_frame, ...e.updates.map((u) => u.frame)]).filter((n) => n > i);
  return later.length ? Math.min(...later) : null;
}
