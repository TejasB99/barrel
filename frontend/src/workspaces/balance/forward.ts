import type { Schema } from "@/api/client";
import type { ForecastState, Forward, ForwardMonth } from "@/app/forecast";
import { stepPeriod } from "@/app/periods";
import type { Frame, Line } from "./data";
import { outliers, usual, type Outlier } from "./facts";

/** A month after the last report that the top bar names, with the forward balance that it belongs to. */
export interface NextMonth { data: Forward; month: ForwardMonth; index: number; isForecast: boolean }
/** What a change is measured against. */
export type Versus = "previous" | "year_ago" | "average";
export type Steps = Pick<Schema<"WaterfallResponse">, "at" | "steps">;
export type Change = Pick<Schema<"AttributionResponse">, "at" | "reference" | "stock_change_now" | "stock_change_reference" | "difference_kbd" | "unexplained_kbd" | "contributions" | "caution">;

/** The month ahead, if the forecast goes on from the balance on screen. An earlier balance has none. */
export function nextMonth(f: ForecastState | null, { product, region, freq, at }: Pick<Frame, "product" | "region" | "freq" | "at">): NextMonth | null {
  const { data, month } = f ?? {};
  if (!data || !month || freq !== "M" || data.product !== product || data.region !== region || data.last_month !== at) return null;
  return { data, month, index: data.months.indexOf(month), isForecast: month.kind === "forecast" };
}

const cellOf = ({ data }: NextMonth, line: string, index: number) => data.rows.find((r) => r.id === line)?.cells[index];
/** The lines that add up to the stock change. A sum has the sign 0. */
const flowsOf = ({ data }: NextMonth) => data.rows.filter((r) => r.sign !== 0);

/** From opening to closing stocks, in the shape of the server's answer for a published month. Flows are daily, so each one counts for every day of the month. */
export function stepsAhead(next: NextMonth): Steps {
  const { index, month } = next, days = Number(month.month.slice(8, 10)), level = (id: string) => cellOf(next, id, index)?.value ?? null;
  return {
    at: month.month,
    steps: [
      { id: "stocks_begin", label: "Beginning stocks", value: level("stocks_begin"), rate_kbd: null, type: "total" as const },
      ...flowsOf(next).map((r) => { const v = r.cells[index]?.value ?? null, rate = v === null ? null : r.sign * v; return { id: r.id, label: r.label, value: rate === null ? null : (rate * days) / 1000, rate_kbd: rate, type: "step" as const }; }),
      { id: "stocks_end", label: "Ending stocks", value: level("stocks_end"), rate_kbd: null, type: "total" as const },
    ],
  };
}

/**
 * Which lines move the stock change of a month ahead, by the arithmetic that the server uses for published months. The
 * month before comes from the forward balance, last year from the published lines, and the average from both.
 */
export function changeAhead(next: NextMonth, lines: Line[], periods: string[], versus: Versus): Change {
  const { index, month } = next, at = month.month, reference = versus === "average" ? at : stepPeriod(at, "M", versus === "previous" ? -1 : -12), then = periods.indexOf(reference), published = new Map(lines.map((l) => [l.id, l]));
  const before = (id: string): number | null => (versus === "previous" ? cellOf(next, id, index - 1)?.value : versus === "average" ? cellOf(next, id, index)?.normal : published.get(id)?.values[then]) ?? null;
  const contributions = flowsOf(next).map((r) => {
    const now = r.cells[index]?.value ?? null, was = before(r.id);
    // A figure that is missing on one side counts as nothing, or the steps would not add up. The screen says so.
    return { id: r.id, label: r.label, now, reference: was, contribution_kbd: r.sign * ((now ?? 0) - (was ?? 0)), incomplete: (now === null) !== (was === null) };
  }).sort((a, b) => Math.abs(b.contribution_kbd) - Math.abs(a.contribution_kbd));
  const now = cellOf(next, "stock_change", index)?.value ?? null, was = before("stock_change"), difference = now === null || was === null ? null : now - was;
  return {
    at, reference, stock_change_now: now, stock_change_reference: was, difference_kbd: difference, unexplained_kbd: difference === null ? null : difference - contributions.reduce((n, c) => n + c.contribution_kbd, 0), contributions,
    caution: "This is arithmetic. It shows which lines move, not why they move.",
  };
}

/** Lines that are expected outside the range of the last five years for that month, furthest out first. */
export const outliersAhead = (next: NextMonth, lines: Line[], periods: string[]): Outlier[] => outliers(lines.flatMap((l) => {
  const value = cellOf(next, l.id, next.index)?.value ?? null, range = usual(periods, l.values, "M", next.month.month);
  return value === null || !range ? [] : [{ ...l, summary: { ...l.summary, current: value, min: range.min, max: range.max } }];
}));

/** The reference and the five-year average of one line in the month ahead. */
export const figureAhead = (next: NextMonth, line: string) => { const c = cellOf(next, line, next.index); return { ref: c?.ref ?? null, normal: c?.normal ?? null }; };
