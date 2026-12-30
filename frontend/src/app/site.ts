import type { SiteStatus } from "@/api/snapshot";
import { day } from "@/ui/format";

/** The public site: how fresh its figures are, and where its code is. Nothing here is used on a computer that runs BARREL itself. */
export const CODE = "https://github.com/TejasB99/barrel";
export const codeAt = (commit: string) => `${CODE}/tree/${commit}`;

const HOUR = 3_600_000, DAY = 24 * HOUR;
/** The site looks for new figures every day. After this time without an answer from EIA, something is wrong, and the reader should know. */
const PATIENCE = 3 * DAY;

/** "just now", "25 minutes ago", "3 hours ago", "4 days ago". */
export function ago(ms: number): string {
  const [n, unit] = ms < HOUR ? [Math.floor(ms / 60_000), "minute"] : ms < 2 * DAY ? [Math.floor(ms / HOUR), "hour"] : [Math.floor(ms / DAY), "day"];
  return n < 1 ? "just now" : `${n} ${unit}${n === 1 ? "" : "s"} ago`;
}

export interface Freshness {
  /** ok, due when EIA has published a report that is not here yet, or what is wrong: the last try failed, nobody looked for days, or the page cannot tell. */
  state: "ok" | "due" | "partial" | "old";
  /** For the top bar, a few words. Empty if nothing is wrong. */
  label: string;
  /** The whole story, one or two sentences. */
  words: string;
}

/** What to tell the reader about the figures. `now` is the time on the reader's own clock, and `next` holds the times of the reports that follow those on screen. */
export function freshnessOf(status: SiteStatus | null, isLost: boolean, now: number, next: string[] = []): Freshness {
  if (!status) return isLost ? { state: "partial", label: "Freshness unknown", words: "The page could not read when its figures were last checked. The figures themselves are complete." } : { state: "ok", label: "", words: "" };
  const { checked_at, refreshed_at, failed } = status, since = now - Date.parse(checked_at), kept = `The figures on screen are the last good ones, from ${day(refreshed_at)}.`;
  if (since > PATIENCE) return { state: "old", label: `Not checked since ${day(checked_at).replace(/ \d{4}$/, "")}`, words: `No check for new figures has succeeded for ${ago(since).replace(" ago", "")}.${failed ? ` The last try failed: ${failed.reason}` : ""} ${kept}` };
  if (failed) return { state: "partial", label: "Last refresh failed", words: `The last try to load new figures failed. ${kept}` };
  if (next.some((t) => Date.parse(t) <= now)) return { state: "due", label: "New report is due", words: "EIA has published a newer report. This site looks for it several times on such a day and shows it as soon as EIA's files hold it." };
  return { state: "ok", label: "", words: Date.parse(checked_at) > Date.parse(refreshed_at) + HOUR ? "EIA had nothing newer at the last check." : "These are EIA's newest figures at the last check." };
}
