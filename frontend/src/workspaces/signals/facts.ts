import type { Schema } from "@/api/client";
import { addDays } from "@/app/periods";
import { NOT_AVAILABLE, NOT_REPORTED, withUnit } from "@/ui/format";
import type { DataClass } from "@/ui/figures";
import type { Token } from "@/ui/colour";

/** The five parts of the tightness score, in the order the server lists them. */
export const PARTS = ["inventories", "cover", "momentum", "supply", "outflow"];
/** Their names where there is little room, as in a cell of the matrix. */
export const PART_NAMES: Record<string, string> = { inventories: "Inventories", cover: "Days of cover", momentum: "Stock change", supply: "Supply", outflow: "Outflow" };
export type Weights = Record<string, number>;
/** The products that every view covers. */
export const MAIN = ["GASOLINE", "DISTILLATE", "JET", "CRUDE"];

/** Narrower than this, a tab puts its panels below each other instead of side by side. */
export const isNarrow = (width: number) => width > 0 && width < 860;

/** Whether an answer used other weights than the documented ones. The server gives both in percent. */
export const differs = (used: Weights, documented: Weights) => PARTS.some((id) => Math.abs((used[id] ?? 0) - (documented[id] ?? 0)) > 0.02);

/** Weights as the server and the address bar write them: "inventories:35,cover:25,momentum:20,supply:10,outflow:10". */
export const writeWeights = (weights: Weights) => PARTS.map((id) => `${id}:${Math.round((weights[id] ?? 0) * 100) / 100}`).join(",");

/** The other way round. A part that is left out weighs nothing. Null if the text is not a set of weights. */
export function readWeights(text: string): Weights | null {
  if (!text) return null;
  const out: Weights = Object.fromEntries(PARTS.map((id) => [id, 0]));
  for (const piece of text.split(",")) {
    const [id = "", value = "", more] = piece.split(":"), n = Number(value);
    if (!PARTS.includes(id) || !value.trim() || more !== undefined || !(n >= 0 && n <= 100)) return null;
    out[id] = n;
  }
  return out;
}

/** A part of the record to look at: its name in the address, its label and its length in days. */
export type Length = [value: string, label: string, days: number];

/** The time spans a chart offers: those shorter than the record, then the whole record. A choice that would change nothing is left out. */
export function spansOf(dates: string[] | undefined, lengths: Length[], chosen: string) {
  const first = dates?.[0], last = dates?.at(-1), shorter = first && last ? lengths.filter(([, , days]) => addDays(last, -days) > first) : lengths, pick = shorter.find(([value]) => value === chosen);
  return {
    value: pick ? pick[0] : "all", from: pick && last ? addDays(last, -pick[2]) : undefined,
    options: [...shorter.map(([value, label]) => ({ value, label })), { value: "all", label: first ? `Since ${first.slice(0, 4)}` : "All" }],
  };
}

/** A date after the last report, as forecast mode has them, means the latest week, like no date at all. */
export const reported = (at: string | null, latest: string | undefined) => (at && latest && at >= latest ? null : at);

type Alert = Pick<Schema<"MarketAlert">, "kind" | "active" | "fading" | "start" | "at">;
/** Raised with the figures of the latest week, so nobody saw it before the last report. */
export const isNew = (a: Alert) => a.active && !a.fading && a.start === a.at;
/** A rank among earlier weeks as the server words it: 99.7 is "99% of earlier weeks", never 100. */
export const wholeRank = (percent: number) => (percent >= 99.95 ? 100 : Math.floor(percent));
/** A probability from a model. It is never certain, so 99.99 is not "100%" and 0.01 is not "0%". */
export const chance = (percent: number | null) => (percent !== null && percent >= 99.5 ? ">99%" : percent !== null && percent < 0.5 ? "<1%" : withUnit(percent, "%", 0));
/** Half the width of the scale on which alerts are compared: just enough for the largest distance, and 12 at most. The few beyond that sit at the edge. */
export const reachOf = (sizes: (number | null)[]) => { const most = Math.max(0, ...sizes.map((v) => Math.abs(v ?? 0))); return [4, 6, 8, 10].find((x) => x >= most) ?? 12; };
/** Where a distance lies on that scale, in percent of its width. A little room at both ends keeps the marks whole. */
export const placeOn = (reach: number, v: number) => 50 + 47 * Math.max(-1, Math.min(1, v / reach));

/** A figure that needs earlier years to compare with, such as a normal. Without enough of them there is none, and that is not a report that EIA left out. */
export const compared = (text: string) => (text === NOT_REPORTED ? NOT_AVAILABLE : text);
/** What the figures of a panel are. What BARREL works out from them, such as a score, is derived. */
export const classesOf = (used: DataClass[]): DataClass[] => (["REPORTED", "DERIVED", "ESTIMATED"] as const).filter((c) => c === "DERIVED" || used.includes(c));
/** The watched figure that stands furthest from normal. Null if none has a normal. */
export const furthest = <T extends { score: number | null }>(measures: T[]) => measures.reduce<T | null>((most, m) => (m.score !== null && (!most || Math.abs(m.score) > Math.abs(most.score!)) ? m : most), null);

/** The first week an alert covers. A lasting step begins some weeks before the test can see it, and its weeks are counted from there. */
export const firstWeek = (a: { kind: string; start: string; since: string | null }) => (a.kind === "level_shift" && a.since ? a.since : a.start);
/** The order of the server's words for confidence in an alert and stability of a regime. */
export const LEVEL: Record<string, number> = { high: 3, medium: 2, low: 1, stable: 3, "fairly stable": 2, unstable: 1 };

/** At least one part has to count. */
export const usable = (weights: Weights) => Object.values(weights).some((w) => w > 0);

type Band = Schema<"TightnessBand">;
/** Tight is red and loose is teal, as for low and high stocks. Balanced is grey, so an ordinary market never looks like a signal. */
export const BAND_COLOUR: Record<string, Token> = { very_loose: "--dev-7", loose: "--dev-5", balanced: "--dev-4", tight: "--dev-3", very_tight: "--dev-1" };
/** The lower edge of each band is where the one before it ends. */
export const bandEdges = (bands: Band[]) => bands.map((b, i) => ({ ...b, lower: bands[i - 1]?.upper ?? 0 }));
