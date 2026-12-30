import type { Freq } from "./store";

/**
 * Reporting periods as plain ISO dates. Weekly periods end on a Friday and monthly periods on
 * the last day of the month, the same as `core/calendar.py`. Everything is UTC, so a reader's
 * time zone can never move a period by a day.
 */
const DAY = 86_400_000;
const utc = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10);

/** First periods in the dataset. */
export const FIRST: Record<Freq, string> = { M: "1981-01-31", W: "1982-08-20" };

/**
 * Enough of a balance for ten years of comparisons: ten years and the year before them for months, and ten years,
 * the most the server gives at once, for weeks. Ask for this many everywhere, so that screens share one answer.
 */
export const TEN_YEARS: Record<Freq, number> = { M: 133, W: 520 };

/** The date where the reader is. On an evening in Houston, UTC is a day ahead. */
export const today = (now = new Date()) => iso(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
/** The first day that the reader can go back to with "as of". */
export const EARLIEST = "2000-01-01";
/** A day that exists, written as 2026-12-18. The pattern alone would let 31 February through, and the server refuses it. */
export function isDay(text: string | null | undefined): text is string {
  const ms = text && /^\d{4}-\d{2}-\d{2}$/.test(text) ? utc(text) : NaN;
  return !Number.isNaN(ms) && iso(ms) === text;
}

export const addDays = (date: string, days: number) => iso(utc(date) + days * DAY);
export const daysBetween = (from: string, to: string) => Math.round((utc(to) - utc(from)) / DAY);
export const monthEnd = (year: number, month: number) => iso(Date.UTC(year, month + 1, 0));

/** The last period that had ended by `date`. */
export function periodAt(date: string, freq: Freq): string {
  const d = new Date(utc(date));
  if (freq === "W") return iso(utc(date) - ((d.getUTCDay() + 2) % 7) * DAY);
  const end = monthEnd(d.getUTCFullYear(), d.getUTCMonth());
  return end === date.slice(0, 10) ? end : monthEnd(d.getUTCFullYear(), d.getUTCMonth() - 1);
}

/** The period `steps` after (or before) the one on screen. */
export function stepPeriod(date: string, freq: Freq, steps: number): string {
  const from = periodAt(date, freq);
  if (freq === "W") return addDays(from, 7 * steps);
  const d = new Date(utc(from));
  return monthEnd(d.getUTCFullYear(), d.getUTCMonth() + steps);
}

/** The period on screen: the chosen date, or the latest one if nothing is chosen or the choice is not published yet. */
export function shownPeriod(at: string | null, latest: string, freq: Freq): string {
  const period = at ? periodAt(at, freq) : latest;
  return period < latest ? period : latest;
}
