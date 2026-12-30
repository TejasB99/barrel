import { addDays, daysBetween, monthEnd } from "@/app/periods";

/**
 * Days of the law, as plain ISO dates. A rule counts from its first day to its last one, both included. On the axis of a
 * year 0 is the start of 1 January, and 1 is the end of 31 December.
 */
export interface Span { start: string; end: string }

const inside = (x: number) => Math.min(1, Math.max(0, x));
const first = (year: number) => `${year}-01-01`;
export const yearOf = (day: string) => Number(day.slice(0, 4));
export const daysIn = (year: number) => daysBetween(first(year), first(year + 1));

/** Where a day starts on the axis. A day of another year lies at the nearer end. */
export const placeOf = (day: string, year: number) => inside(daysBetween(first(year), day) / daysIn(year));
/** The middle of a day on the axis. The line of the day on screen stands there. */
export const middleOf = (day: string, year: number) => placeOf(day, year) + 0.5 / daysIn(year);
/** The left edge and the width of some days on the axis, in percent. */
export function blockOf({ start, end }: Span, year: number): { left: string; width: string } {
  const from = placeOf(start, year), to = placeOf(addDays(end, 1), year);
  return { left: `${(from * 100).toFixed(3)}%`, width: `${((to - from) * 100).toFixed(3)}%` };
}
/** The day at a place on the axis. */
export const dayAt = (share: number, year: number) => addDays(first(year), Math.min(daysIn(year) - 1, Math.max(0, Math.floor(share * daysIn(year)))));

/** The same day of another year. 29 February becomes the 28th. */
export const inYear = (day: string, year: number) => (day.endsWith("-02-29") && daysIn(year) === 365 ? `${year}-02-28` : `${year}${day.slice(4)}`);
/** The same day of a month before or after, or the last day of a shorter one. */
export function stepMonth(day: string, step: number): string {
  const last = monthEnd(yearOf(day), Number(day.slice(5, 7)) - 1 + step), same = `${last.slice(0, 7)}${day.slice(7)}`;
  return same < last ? same : last;
}

/**
 * The day on which the screen opens. From April to October some limit is in season, so it is today. In the months without
 * one it is the middle of the summer that comes next, because that is what a supplier prepares for.
 */
export function openingDay(today: string): string {
  const month = Number(today.slice(5, 7));
  return month >= 4 && month <= 10 ? today : `${yearOf(today) + (month > 10 ? 1 : 0)}-07-15`;
}

/** Today where the reader is. */
export const today = () => { const d = new Date(); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, "0")).join("-"); };

/** What holds on a day, from a list of periods. */
export const onDay = <T extends Span>(spans: readonly T[], day: string): T | undefined => spans.find((s) => s.start <= day && day <= s.end);

/** The nearest day before or after this one on which a limit changes. The turn of the year is one too, because the next year has rules of its own. */
export function stepTurn(turns: readonly { date: string }[], day: string, step: 1 | -1): string {
  const days = turns.map((t) => t.date), found = step > 0 ? days.find((d) => d > day) : days.findLast((d) => d < day);
  if (found) return found;
  // Back over the turn of the year goes by way of 1 January, so that no year is skipped unseen.
  return step > 0 ? first(yearOf(day) + 1) : day > first(yearOf(day)) ? first(yearOf(day)) : `${yearOf(day) - 1}-12-31`;
}
