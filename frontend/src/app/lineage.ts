import type { Schema } from "@/api/client";
import { inSentence } from "@/ui/format";

type Answer = Schema<"Lineage">;

/** Names of the comparison columns in a reference, the part after `~`. */
export const COLUMN_NAMES: Record<string, string> = {
  previous: "Previous period", change: "Change on the period", year_ago: "Year ago", yoy: "Change on the year", avg: "Five-year average", vs_avg: "Against the five-year average",
};

export const STATUS_WORDS: Record<NonNullable<Answer["status"]>, string> = {
  reported: "Reported by EIA", derived: "Calculated from reported figures", partial: "Incomplete: EIA did not report every part",
  incomplete: "Incomplete: a line of this balance was not reported, so it does not close", not_reported: "Not reported by EIA",
};

/** How new a figure was at the date of the view. */
export const FRESHNESS_WORDS: Record<Answer["freshness"], string> = {
  current: "Latest published figure", ageing: "Latest figure, but a newer one is due", unpublished: "Not published yet",
  ended: "Last figure of this series. EIA has added none for more than a year.",
  historical: "Earlier period. It may have been revised since it was first published.",
};

/** A product in the middle of a line: "crude oil". Grades of crude are proper names: "Mars Blend", "West Texas Intermediate (WTI)". */
export const productInLine = (name: string): string => (/^\w+[ -][A-Z][a-z]/.test(name) ? name : inSentence(name));

/** What a reference points to: published figures, or something that BARREL worked out with a model or fixed weights. */
export type RefKind = "series" | "balance" | "forecast" | "nowcast" | "score";

/**
 * The parts of a reference such as `balance:M.GASOLINE.P1.imports@2026-09-30~avg`. After `~` stands a comparison, or for a
 * forecast how far ahead it looks (`4w`) or the weekly report that it starts from (`20261218`).
 */
export function parseRef(ref: string): { kind: RefKind; body: string; period: string; column?: string } | null {
  const m = /^(series|balance|forecast|nowcast|score):(.+)@(\d{4}-\d{2}-\d{2})(?:~(\w+))?$/.exec(ref);
  return m && { kind: m[1] as RefKind, body: m[2]!, period: m[3]!, column: m[4] };
}
/** Does the reference lead to an estimate, a forecast or a score? */
export const isModelled = (ref: string) => /^(forecast|nowcast|score):/.test(ref);
