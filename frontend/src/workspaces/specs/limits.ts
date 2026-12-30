import type { Schema } from "@/api/client";
import { num, type Token } from "@/ui";

type Limit = Pick<Schema<"SpecClass">, "id" | "base" | "e10">;
export type Verdict = "yes" | "no" | "unknown";
/** How a limit moves from one date to another. */
export type Move = Schema<"SpecChange">["direction"];

/** A pressure as the trade writes it: 9.0 and 7.4, and 5.99 where the second decimal counts. */
export const psi = (value: number | null | undefined) => num(value, "psi");

/** "7.4", or "7.8 / 8.8" where 10% ethanol gets extra room. Empty where there is no number. */
export const shortLimit = ({ base, e10 }: Pick<Limit, "base" | "e10">) => (base === null || e10 === null ? "" : base === e10 ? psi(base) : `${psi(base)} / ${psi(e10)}`);

/** The common summer limit. It is the quiet colour of the map, and its areas carry no figure. */
export const isOrdinary = ({ base, e10 }: Pick<Limit, "base" | "e10">) => base === 9 && e10 === 10;

/** The colour of a limit: the tighter, the brighter. It follows gasoline with 10% ethanol, which is nearly all that is sold. A winter cap is grey. */
const STEPS: [top: number, colour: Token][] = [[7.2, "--mag-6"], [7.4, "--mag-5"], [8, "--mag-4"], [9, "--mag-3"], [10, "--mag-2"]];
export const pressureColour = (e10: number): Token => STEPS.find(([top]) => e10 <= top + 1e-6)?.[1] ?? "--line-2";

/** `null` means that the limit is not known: the place gets the hatch. An area without a limit has the colour of plain land. */
export const limitColour = ({ id, e10 }: Pick<Limit, "id" | "e10">): Token | null => (e10 !== null ? pressureColour(e10) : id === "unknown" ? null : LAND);
export const LAND: Token = "--bg-2";

/** May this blend go there? Never red against green: these two differ for every reader. The places that take it stand out, and the rest steps back. */
export const VERDICT: Record<Verdict, { name: string; colour: Token | null }> = {
  yes: { name: "Yes", colour: "--mag-4" }, no: { name: "No", colour: "--dev-3" }, unknown: { name: "Not known", colour: null },
};
export const MOVE: Record<Move, { name: string; colour: Token | null }> = {
  tighter: { name: "Tighter", colour: "--dev-2" }, looser: { name: "Looser", colour: "--dev-6" }, mixed: { name: "Tighter for one blend, looser for another", colour: null }, unclear: { name: "Not known on one of the dates", colour: null },
  same: { name: "Unchanged", colour: "--dev-4" },
};

/** What a rule does on the day on screen. */
export const ACTION: Record<Schema<"SpecRuleLine">["now"], string> = { applies: "In force", lifted: "Set aside", kept: "Kept by the state", unknown: "Not known", out_of_season: "Out of season" };
export const LEVELS = [
  { value: "refinery", label: "Refineries", tip: "What refiners and importers have to supply" }, { value: "terminal", label: "Terminals", tip: "What terminals may hold and load" }, { value: "retail", label: "Stations", tip: "What filling stations may sell" },
] as const;
export type Level = (typeof LEVELS)[number]["value"];
export const levelName = (level: Level) => ({ refinery: "refineries and importers", terminal: "terminals", retail: "filling stations" })[level];
