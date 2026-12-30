import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { post, type ApiError, type Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { inPlace, type Vocab } from "@/app/meta";
import { useApp, type Calculation } from "@/app/store";
import type { LineSeries } from "@/charts";
import { day, inSentence, ordinal, type Option, type Token } from "@/ui";
import { convert, keyOf, OWN, UNITS, type PriceUnit, type Request, type UnitKey } from "./deal";

export type Row = Schema<"PriceBoardRow">;
export type Detail = Schema<"PriceDetailResponse">;
export type Answer = Schema<"ArbitrageResponse">;
export type AnswerLine = Schema<"ArbitrageLine">;

/** The unit switch. "" keeps each price in the unit it is quoted in. */
export type UnitChoice = "" | UnitKey;
export const unitQuery = (choice: UnitChoice): PriceUnit | undefined => (choice ? UNITS[choice] : undefined);

/** The day to ask prices for. Forecast mode goes on past today and prices do not, so a day that has not come yet means the newest prices. */
export const priceDay = (at: string | null, asOf: string | null, today = new Date().toISOString().slice(0, 10)) => (at !== null && at > (asOf ?? today) ? null : at);
export const usePriceDay = () => useApp((a) => priceDay(a.at, a.asOf));

/** The board and the spreads for one day. Both tables, the lists of prices and the search box share these answers. */
export function useBoards(choice: UnitChoice) {
  const at = usePriceDay(), unit = unitQuery(choice);
  const board = useApi("/api/prices/board", { unit, at }), spreads = useApi("/api/prices/spreads", { unit, at });
  return { board, spreads };
}

/** Where a product's price is quoted nearest to each region. EIA publishes spot prices for a few places only. */
const QUOTED: Record<string, Record<string, string>> = {
  DISTILLATE: { P1: "ULSD_NYH", P3: "ULSD_USGC", P5: "DIESEL_LA" },
  GASOLINE: { P1: "GASOLINE_NYH", P3: "GASOLINE_USGC", P5: "GASOLINE_LA" },
  JET: { P3: "JET_USGC" },
  CRUDE: { P2: "WTI" },
};
/** The price to show when the region has none: the largest market for that product. */
const NEAREST: Record<string, [id: string, words: string]> = {
  DISTILLATE: ["ULSD_USGC", "the Gulf Coast price"], GASOLINE: ["GASOLINE_USGC", "the Gulf Coast price"], JET: ["JET_USGC", "the Gulf Coast price"], CRUDE: ["WTI", "WTI at Cushing"],
};
const upward = <T extends { parent?: string | null }>(find: (id: string) => T | undefined, id: string): string => { const up = find(id)?.parent; return up && up !== "US" ? upward(find, up) : id; };

/** What a trader calls each product, and its group on the board. */
const FAMILY: Record<string, [words: string, group: string]> = { DISTILLATE: ["diesel", "diesel"], GASOLINE: ["gasoline", "gasoline"], JET: ["jet fuel", "jet"], CRUDE: ["crude", "crude"] };

type Home = { id: string; note?: string };
/**
 * The row to open for the product and region in the top bar, and one line if there is no public price for them.
 * On an old date some prices had not started, so pass the board of that day: heating oil stood for diesel before 2006.
 */
export function homeRow(vocab: Vocab, product: string, region: string, board?: Pick<Schema<"PriceBoardResponse">, "groups">): Home {
  const p = vocab.product(product), r = vocab.region(region), family = upward(vocab.product, product), near = NEAREST[family], [words, group] = FAMILY[family] ?? [];
  const first = ((): Home => {
    const id = QUOTED[family]?.[upward(vocab.region, region)];
    if (id) return { id };
    // Only the note needs the names, and they may still be on their way.
    if (!p || !r) return { id: near?.[0] ?? "WTI" };
    if (!near) return { id: "WTI", note: `BARREL has no public price for ${inSentence(p.name)}, so WTI is selected.` };
    return { id: near[0], note: region === "US" ? undefined : `No public ${words} price ${inPlace(r)}, so ${near[1]} is selected.` };
  })();
  if (!board || board.groups.some((g) => g.rows.some((x) => x.id === first.id))) return first;
  const other = (board.groups.find((g) => g.id === group) ?? board.groups[0])?.rows[0];
  return other ? { id: other.id, note: r && words ? `No public ${words} price ${region === "US" ? "" : `${inPlace(r)} `}on this date, so ${other.short} is selected.`.replace("  ", " ") : undefined } : first;
}

/** Crude is quoted by the barrel, and products by the gallon. Known without waiting for the board. */
export const byBarrel = (id: string, row: Row | undefined) => (row ? row.native_unit === "$/bbl" : id === "WTI" || id === "BRENT");

/** The usual move for the product and region: where the barrel is bought and where it is sold. */
export function homeRoute(vocab: Vocab, product: string, region: string): { from: string; to: string } {
  const west = upward(vocab.region, region) === "P5";
  switch (upward(vocab.product, product)) {
    case "GASOLINE": return { from: "GASOLINE_USGC", to: west ? "GASOLINE_LA" : "GASOLINE_NYH" };
    case "JET": return { from: "JET_USGC", to: OWN };
    case "CRUDE": return { from: "WTI", to: "BRENT" };
    case "DISTILLATE": case "TOTAL": return { from: "ULSD_USGC", to: west ? "DIESEL_LA" : "ULSD_NYH" };
    default: return { from: OWN, to: OWN };
  }
}

/** Both sides are typed by the reader: the public edition has no price at any place. */
export const OPEN_ROUTE = { from: OWN, to: OWN };
/** The average of the public edition that belongs to the product in the top bar. */
export const homeAverage = (vocab: Vocab, product: string): Home => ({ id: ({ DISTILLATE: "ULSD", GASOLINE: "GASOLINE", JET: "JET", RESID: "RESID" } as Record<string, string>)[upward(vocab.product, product)] ?? "CRUDE" });

/** A line is dashed from the first month that EIA estimated. The two parts meet in the last month that it asked for. */
export function partsOf(l: LineSeries, estimatedFrom: string | undefined): LineSeries[] {
  const i = estimatedFrom ? l.dates.findIndex((d) => d >= estimatedFrom) : -1, part = (from: number, to: number | undefined, more: Partial<LineSeries>): LineSeries => ({ ...l, dates: l.dates.slice(from, to), values: l.values.slice(from, to), ...more });
  return i < 0 ? [{ ...l, data_class: undefined }] : [...(i > 0 ? [part(0, i, { data_class: "REPORTED" })] : []), part(Math.max(0, i - 1), undefined, { id: `${l.id}-estimated`, name: `${l.name}, estimated`, data_class: "ESTIMATED" })];
}

const COLOURS: Record<string, Token> = { crude: "--p-crude", gasoline: "--p-gasoline", diesel: "--p-ulsd", jet: "--p-jet" };
/** Every price that can stand at either end of a move, and the way to type one. */
export function sides(board: Schema<"PriceBoardResponse"> | undefined): Option[] {
  return [
    ...(board?.groups ?? []).flatMap((g) => g.rows.map((r): Option => ({ value: r.id, label: r.short, group: g.name, hint: r.place ?? undefined, colour: COLOURS[g.id] ?? "--ink-3" }))),
    ...(board?.imports ?? []).map((r): Option => ({ value: r.id, label: r.name, brief: r.short, group: "Imported by you", hint: r.unit })),
    { value: OWN, label: "Another price", brief: "Your price", group: "Not on the board", hint: "you type it" },
  ];
}

/** Ask the server to work out the deal. The last answer stays on screen while the next one is on its way. */
export function useArbitrage(body: Request | null) {
  const asOf = useApp((a) => a.asOf);
  return useQuery<Answer, ApiError>({
    queryKey: ["/api/prices/arbitrage", asOf, body],
    queryFn: ({ signal }) => post("/api/prices/arbitrage", body!, signal, asOf ? { as_of: asOf } : undefined),
    enabled: body !== null, placeholderData: keepPreviousData, gcTime: 60_000,
  });
}

/** "86th", or in words at the very ends, where a rounded rank would claim too much. */
export function rank(percentile: number | null): string {
  if (percentile === null) return "n/r";
  if (percentile <= 0) return "lowest";
  if (percentile >= 100) return "highest";
  return percentile < 1 ? "under 1st" : percentile > 99 ? "over 99th" : ordinal(percentile);
}

/** Background for a rank near either end of its past. */
export const toneOf = (percentile: number | null) => (percentile === null ? undefined : percentile <= 5 ? "lower" : percentile <= 10 ? "low" : percentile >= 95 ? "higher" : percentile >= 90 ? "high" : undefined);

const SHARES: [number, string][] = [[2 / 3, "2/3"], [1 / 3, "1/3"], [3 / 5, "3/5"], [2 / 5, "2/5"], [1, "1"]];
const share = (weight: number) => SHARES.find(([v]) => Math.abs(v - Math.abs(weight)) < 1e-6)?.[1] ?? String(Math.round(Math.abs(weight) * 1000) / 1000);

export interface Leg { id: string; name: string; sign: "+" | "\u2212"; /** "2/3", or empty for a whole barrel. */ part: string; value: number | null; ref?: string | null; flagged: boolean }
/** The prices inside a spread, in the unit of the spread, so that they add up on screen. */
export const legsOf = (d: Detail): Leg[] => d.legs.map((l) => ({
  id: l.id, name: l.name, sign: l.weight < 0 ? "\u2212" : "+", part: share(l.weight) === "1" ? "" : share(l.weight), ref: l.price.ref, flagged: l.flags.length > 0,
  value: l.price.value === null ? null : convert({ value: l.price.value, unit: keyOf(l.price.unit) }, keyOf(d.row.unit)),
}));

/** How a spread was worked out, for the lineage panel. Each price in it opens its own source. */
export const spreadSum = (d: Detail) => (): Calculation => ({
  title: `${d.row.name}, ${day(d.row.date)}`, value: d.row.value, unit: d.row.unit, change: false, formula: d.row.formula ?? "The first price minus the second.", note: d.row.note || undefined,
  inputs: legsOf(d).map((l) => ({ label: `${l.sign === "+" ? "Plus" : "Minus"} ${l.part && `${l.part} of `}${l.name}`, value: l.value, unit: d.row.unit, ref: l.ref })),
});

/** The first value that is not empty, by name of a row. Rows of both tables are found the same way. */
export function useRowNames(board: Schema<"PriceBoardResponse"> | undefined, spreads: Schema<"PriceSpreadsResponse"> | undefined): Map<string, Row> {
  return useMemo(() => new Map([...(board ? [...board.groups.flatMap((g) => g.rows), ...board.imports] : []), ...(spreads?.groups.flatMap((g) => g.rows) ?? [])].map((r) => [r.id, r])), [board, spreads]);
}
