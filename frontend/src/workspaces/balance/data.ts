import { useQueries } from "@tanstack/react-query";
import { useMemo } from "react";
import { get, type Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { stepPeriod, TEN_YEARS } from "@/app/periods";
import { useApp, type Calculation, type Freq } from "@/app/store";
import type { DataClass } from "@/ui";
import { inSentence } from "@/ui/format";
import { calculation, summarise } from "./facts";

export type Balance = Schema<"BalanceResponse">;
export type Summary = Schema<"Summary">;
/** What the columns and the charts need to know about the balance they show. */
export type Frame = Pick<Balance, "product" | "region" | "freq" | "at" | "periods">;
export type SummaryColumn = "previous" | "change" | "year_ago" | "yoy" | "avg" | "vs_avg";
export interface Subject { product: string; region: string }
/** Which balance: also the query of every endpoint about one. */
export interface Question extends Subject { freq: Freq; at: string | null }

/** A line of the workbook: one from the balance, or a part of one, such as receipts from the Gulf Coast. */
export interface Line {
  id: string;
  label: string;
  unit: string;
  data_class: DataClass;
  kind: string;
  sign: number;
  values: (number | null)[];
  status?: string[];
  summary: Summary;
  /** What the server says about the line. */
  about: string;
  /** Dates on which EIA changed what the line holds, within the periods of the answer. */
  redefined?: Schema<"DefinitionChange">[];
  /** Whether the server can open the line into parts. */
  expandable: boolean;
  parent?: Line;
  /** Reference for one period, or for one of its comparisons if the server worked it out. */
  ref: (period: string, column?: SummaryColumn) => string | (() => Calculation) | null;
}

const pair = <T,>(values: T[], empty: T): T[] => (values.length === 1 ? [empty, ...values] : values);
const pairOfPeriods = (periods: string[], freq: string) => pair(periods, periods[0] ? stepPeriod(periods[0], freq as Freq, -1) : "");
/** The first period of all has none before it. An empty one in front lets every screen compare two. */
export const paired = (b: Balance): Balance => (b.periods.length > 1 ? b : { ...b, periods: pairOfPeriods(b.periods, b.freq), rows: b.rows.map((r) => ({ ...r, values: pair(r.values, null), status: pair(r.status, "not_reported") })) });

export function linesOf(b: Balance): Line[] {
  return b.rows.map((r) => ({
    id: r.id, label: r.label, unit: r.unit, data_class: r.data_class, kind: r.kind, sign: r.sign, values: r.values, status: r.status, summary: r.summary, expandable: r.expandable, redefined: r.definition_changes,
    about: [r.formula && `${r.label} = ${inSentence(r.formula)}.`, r.note].filter(Boolean).join(" "),
    ref: (period, column) => `${r.ref}@${period}${column ? `~${column}` : ""}`,
  }));
}

export const useBalance = (question: Question, enabled: boolean) => useApi("/api/balance", { ...question, periods: TEN_YEARS[question.freq] }, { enabled });

export type Parts = { lines: Line[]; silent: string[] } | { error: string } | null;

/**
 * The parts of every open line. The server gives their values. The comparisons follow the server's rules, and
 * explain themselves when somebody opens them.
 */
export function useParts(balance: Balance | undefined, lines: Line[], open: string[]): Map<string, Parts> {
  const asOf = useApp((a) => a.asOf), wanted = useMemo(() => lines.filter((l) => l.expandable && open.includes(l.id)), [lines, open]);
  const answers = useQueries({
    queries: wanted.map((line) => {
      const query = { product: balance?.product ?? "", region: balance?.region ?? "", freq: balance?.freq as Freq, at: balance?.at, row: line.id, periods: TEN_YEARS[balance?.freq as Freq], ...(asOf ? { as_of: asOf } : {}) };
      return { queryKey: ["/api/balance/detail", null, query], queryFn: ({ signal }: { signal: AbortSignal }) => get("/api/balance/detail", query, undefined, signal) };
    }),
    combine: (all) => all.map((q) => ({ data: q.data, error: q.error?.message })),
  });
  return useMemo(() => new Map(wanted.map((line, i): [string, Parts] => {
    const { data, error } = answers[i] ?? {};
    if (error) return [line.id, { error }];
    if (!data || !balance) return [line.id, null];
    const known = data.parts.filter((p) => p.values.some((v) => v !== null));
    return [line.id, { lines: known.map((p) => part({ ...p, values: pair(p.values, null) }, line, pairOfPeriods(data.periods, balance.freq), balance.freq)), silent: data.parts.filter((p) => !known.includes(p)).map((p) => `${line.label}, ${inSentence(p.label)}`) }];
  })), [wanted, answers, balance]);
}

function part(p: Schema<"DetailRow">, parent: Line, periods: string[], freq: string): Line {
  const line: Line = {
    id: `${parent.id}/${p.id}`, label: p.label, unit: p.unit, data_class: p.data_class, kind: parent.kind, sign: parent.sign, values: p.values, summary: summarise(periods, p.values, freq), about: p.note, expandable: false, parent,
    // A part without a series of its own opens the line it belongs to, which lists it among its observations.
    ref: (period, column) => (column ? explain(line, periods, freq, column) : p.ref ? `${p.ref}@${period}` : parent.ref(period)),
  };
  return line;
}

const explain = (line: Line, periods: string[], freq: string, column: SummaryColumn) => () => calculation(line, periods, freq, column);

/** The lines of two balances in one list: the first side's order, with lines only the second side has put where it has them. */
export function merge(a: Line[], b: Line[]): Line[] {
  const out = [...a];
  b.forEach((line, i) => {
    if (out.some((l) => l.id === line.id)) return;
    const above = b.slice(0, i).reverse().map((l) => out.findIndex((x) => x.id === l.id)).find((k) => k >= 0) ?? -1;
    out.splice(above + 1, 0, line);
  });
  return out;
}
