import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { latestPeriod, useMeta, useVocab, type Vocab } from "@/app/meta";
import { useApp } from "@/app/store";

export type Nowcast = Schema<"NowcastResponse">;
export type NowcastRow = Schema<"NowcastRow">;
export type NowcastHistory = Schema<"NowcastHistoryResponse">;
export type Fan = Schema<"FanResponse">;
export type FanPoint = Schema<"FanPoint">;
export type Targets = Schema<"ForecastTargets">;
export type Forward = Schema<"ForwardResponse">;
export type ForwardRow = Schema<"ForwardRow">;
export type ForwardCell = Schema<"ForwardCell">;
export type Validation = Schema<"ValidationResponse">;
export type ValidationRow = Schema<"ValidationRow">;
export type Ledger = Schema<"LedgerResponse">;
export type Monitoring = Schema<"MonitoringResponse">;
export type MonitorGroup = Schema<"MonitorGroup">;

/** What the whole screen is about. A date on screen means the last weekly report on or before it, and a month ahead means the latest one. */
export interface Subject { product: string; region: string; at: string | null; asOf: string | null }
export function useSubject(): Subject {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), latest = latestPeriod(useMeta().data, "W");
  return { product, region, at: at && latest && at > latest ? null : at, asOf };
}

/** The product and region, then whatever contains them: ULSD has distillate, and New England has the East Coast. */
export function outwards(vocab: Vocab, product: string, region: string): { product: string; region: string }[] {
  const chain = <T extends { id: string; parent?: string | null }>(first: T | undefined, find: (id: string) => T | undefined): string[] => (first ? [first.id, ...chain(first.parent ? find(first.parent) : undefined, find)] : []);
  return chain(vocab.product(product), vocab.product).flatMap((p) => chain(vocab.region(region), vocab.region).map((r) => ({ product: p, region: r })));
}

/** The estimate for the next weekly report. `at` asks for the report after that week, with what EIA then published. */
export const useNowcast = (at: string | null) => useApi("/api/nowcast", { at });

/** The row for the product and region on screen, or the nearest one that has an estimate. */
export function useNearest(rows: NowcastRow[] | undefined, { product, region }: Subject, measure: string): NowcastRow | undefined {
  const vocab = useVocab();
  if (!rows?.length) return undefined;
  const choices = outwards(vocab, product, region);
  for (const m of measure === "utilization" ? ["utilization", "stocks"] : ["stocks"]) {
    for (const c of choices) {
      const row = rows.find((r) => r.measure === m && r.product === c.product && r.region === c.region);
      if (row) return row;
    }
  }
  return rows.find((r) => r.headline && r.product === "DISTILLATE") ?? rows[0];
}

/** What a weekly line is called after the name of its product. */
const LINES: Record<string, string> = { stocks_end: "stocks", product_supplied: "implied demand", refinery_production: "production", field_production: "production", imports: "imports", commercial_imports: "imports", exports: "exports" };
/** A weekly series such as `W.stocks_end.DISTILLATE.US` in few words: "Distillate stocks, US". Other lines keep the server's name. */
export function shortName(vocab: Vocab, key: string, name: string): string {
  const [freq, line = "", product = "", region = ""] = key.split("."), p = vocab.product(product)?.short, r = vocab.region(region)?.short;
  const what = freq !== "W" ? null : line === "utilization" ? "Refinery utilization" : line === "refinery_inputs" ? "Crude runs" : line === "stocks_commercial" ? "Commercial crude stocks" : p && LINES[line] ? `${p} ${LINES[line]}` : null;
  return what && r ? `${what}, ${r}` : name;
}
