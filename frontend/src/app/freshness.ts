import { shortDay } from "@/ui/format";
import type { Meta } from "./meta";

export type Problem = Meta["problems"][number];
/** ok, due (a release time has passed), old (more than a week late), partial (a source or a model is older than the last refresh) or the small reference set. */
export type State = "ok" | "due" | "old" | "partial" | "reference";

const WEEK = 7 * 24 * 3_600_000;

/** What brings a report that is out. It depends on this computer: BARREL may work offline, and without a key EIA's figures come a day later. */
export const helpFor = ({ offline, has_key }: Pick<Meta, "offline" | "has_key">) => (offline ? "BARREL works offline. It cannot ask for new data until you switch that off."
  : has_key ? "Refresh the data to get it." : "A refresh finds it the morning after it comes out, in EIA's daily file. To have it on the day, write a free EIA key in the file .env.");

/** Where the Data screen shows a problem: the source itself, or the checks for a group of sources and a model. */
export const placeOf = (problem: Problem | undefined): Record<string, string> => (!problem ? {} : problem.source ? { tab: "sources", source: problem.source } : { tab: "checks" });

/** Which source is old, and since when. */
function named(problems: Problem[]): string {
  const known = problems.filter((p) => p.name), one = known[0];
  if (!one) return "Refresh incomplete";
  if (known.length > 1) return `${known.length} sources not up to date`;
  return one.since ? `Not checked since ${shortDay(one.since)}: ${one.name}` : `Not updated: ${one.name}`;
}

/** The state of the data, a few words for the bar, and what to do about it. */
export function freshness(meta: Meta, now: number): { state: State; label: string; words: string } {
  const weekly = meta.releases.find((r) => r.freq === "W"), late = weekly ? now - Date.parse(weekly.next_release_at) : 0;
  if (meta.reference_set) return { state: "reference", label: "Reference figures", words: "BARREL could not download any data. It shows a small set of EIA figures that are not current. Refresh the data to download all of it." };
  if (late > WEEK) return { state: "old", label: "Data is old", words: `The data is more than a week behind EIA. ${meta.offline ? helpFor(meta) : "Refresh it to get the new reports."}` };
  if (meta.problems.length) return { state: "partial", label: named(meta.problems), words: "Part of the data is older than the rest. Refresh the data to try again." };
  if (meta.releases.some((r) => Date.parse(r.next_release_at) <= now)) return { state: "due", label: "New report is due", words: `A new report is out. ${helpFor(meta)}` };
  return { state: "ok", label: "", words: "Data is current." };
}
