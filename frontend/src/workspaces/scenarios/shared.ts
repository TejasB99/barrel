import type { Schema } from "@/api/client";
import { of, type ScenarioResult, type ScenarioState } from "@/app/scenario";
import { useApp, type Calculation } from "@/app/store";
import { day, month, num, shortDay, span } from "@/ui/format";

/** What the lab, the strip, the workbook, the region panel and the map's drawer all read from a result. One rule for each figure keeps them equal. */
export type Cell = Schema<"ScenarioCell">;
export type Path = Schema<"ScenarioPath">;
export type Period = Schema<"ScenarioPeriod">;
export type BalanceRow = Schema<"ScenarioBalanceRow">;
export interface Figure { baseline: number | null; scenario: number | null; change: number | null }
export interface Place { region: string; product: string }
/** What every part of the result reads. `stale`: the answer on screen is not the answer to these inputs yet. */
export interface Part { result: ScenarioResult; place: Place; stale: boolean; state: ScenarioState }

export const SOURCE = "BARREL, from EIA weekly and monthly reports";
/** Pixels. In a window with more height the balance has all its lines in a third of the room, and the charts take the rest. */
export const TALL = 1100;

/** The balance of one region and product. The first period is the time at full size of the shocks, or the whole scenario if it has none. */
export function balanceOf(result: ScenarioResult, region: string, product: string, at = 0) {
  const table = of(result.balances, region, product), period = result.periods[at];
  if (!table || !period) return null;
  const figure = (id: string): Figure | null => { const r = table.rows.find((x) => x.id === id); return r ? { baseline: r.baseline[at] ?? null, scenario: r.scenario[at] ?? null, change: r.change[at] ?? null } : null; };
  return { period, rows: table.rows, figure };
}

/** The assumption that moves a line of the balance while the shock lasts, by the server's account. */
export const driverOf = (result: ScenarioResult, region: string, product: string, line: string): string | null =>
  of(result.overlay.balance, region, product)?.lines.find((l) => l.id === line)?.assumption ?? null;

/** The last day of the month that lies so many months before a month end. */
const monthBefore = (end: string, back: number) => { const [year, month] = end.split("-").map(Number) as [number, number]; return new Date(Date.UTC(year, month - back, 0)).toISOString().slice(0, 10); };

/**
 * Where a figure of the baseline comes from. A flow leads to the three reported months that it starts from, stocks lead to
 * the last weekly report, and a total to its lines. Each of them opens in turn, down to what EIA published.
 */
export function baselineOf(result: ScenarioResult, place: Place, id: string, at = 0): (() => Calculation) | null {
  const { region, product } = place, { baseline, periods } = result, rows = of(result.balances, region, product)?.rows, span_ = periods[at], own = rows?.find((r) => r.id === id), value = own?.baseline[at];
  if (!rows || !own || !span_ || typeof value !== "number") return null;
  return () => {
    const { origin, flows_through } = baseline, days = span(span_.start, span_.end), figure = (line: string) => rows.find((r) => r.id === line)?.baseline[at] ?? null;
    const line = (r: BalanceRow, isLink = true) => ({ label: r.label, value: r.baseline[at] ?? null, unit: r.unit, ref: isLink ? baselineOf(result, place, r.id, at) ?? undefined : undefined }), lines = (ids: string[], isLink = true) => rows.filter((r) => ids.includes(r.id)).map((r) => line(r, isLink));
    const side = (which: string) => rows.filter((r) => r.side === which && !r.id.startsWith("total") && r.id !== id && !isNothing(r.baseline[at], r.unit));
    const about = { title: `${own.label}, baseline of the scenario, ${days}`, value, unit: own.unit, data_class: "FORECAST" as const, note: own.note || undefined }, sum = "BARREL's server adds this up from the figures below.", projected = "BARREL's server projects this from the reports below.";
    const uses = product === "CRUDE" ? "refinery_inputs" : "product_supplied";
    switch (id) {
      case "stocks_begin": {
        const now = of(result.paths, region, product)?.baseline[0] ?? null, series = product === "CRUDE" ? "stocks_commercial" : "stocks_end";
        return { ...about, basis: projected, formula: "weekly stocks + the change until then", note: baseline.method, inputs: [
          { label: `Reported on ${day(origin)}`, value: now, unit: own.unit, ref: `series:W.${series}.${product}.${region}@${origin}` }, { label: `Expected change by ${shortDay(span_.start)}`, value: now === null ? null : value - now, unit: own.unit },
        ] };
      }
      case "stocks_end": return { ...about, basis: sum, formula: "beginning stocks + (total supply \u2212 total disposition) \u00d7 days \u00f7 1,000", inputs: [...lines(["stocks_begin", "total_supply", "total_disposition"]), { label: "Days", value: span_.days, unit: "" }] };
      case "stock_change": return { ...about, basis: sum, formula: "total supply \u2212 total disposition", inputs: lines(["total_supply", "total_disposition"]) };
      case "days_supply": return { ...about, basis: sum, formula: `ending stocks \u00d7 1,000 \u00f7 ${product === "CRUDE" ? "refinery inputs" : "product supplied"}`, inputs: lines(["stocks_end", uses]) };
      case "total_supply": return { ...about, basis: sum, formula: "the sum of these lines", inputs: side("supply").map((r) => line(r)) };
      case "total_disposition": return { ...about, basis: sum, formula: "the sum of these lines", inputs: side("disposition").map((r) => line(r)) };
      case "balancing": return { ...about, basis: sum, formula: "net stock change + total disposition \u2212 the other supply lines", inputs: [...lines(["stock_change"], false), ...lines(["total_disposition"]), ...side("supply").map((r) => line(r))] };
      default: {
        const known = own.recent.filter((v): v is number => typeof v === "number"), average = known.length ? known.reduce((a, b) => a + b, 0) / known.length : null;
        if (average === null) return { ...about, basis: projected, inputs: [], note: figure(id) ? own.note || undefined : "EIA reported no such flow in the latest three months, so the baseline has none." };
        return { ...about, basis: projected, formula: "average of three months + the usual change of the season", inputs: [
          ...own.recent.map((v, i) => { const end = monthBefore(flows_through, own.recent.length - 1 - i); return { label: month(end), value: v ?? null, unit: own.unit, ref: `balance:M.${product}.${region}.${id}@${end}` }; }),
          { label: "Average", value: average, unit: own.unit }, { label: `Usual change by ${days}`, value: value - average, unit: own.unit },
        ], note: own.note || `The usual change is the average of the last five years, from these months to the days of the scenario.` };
      }
    }
  };
}

/** Show an assumption in the lab, ready to change. */
export const showAssumption = (id: string) => { const { params, set } = useApp.getState(); set({ params: { ...params, tab: "assumptions", pick: id } }); };

/** Less than this prints as 0.00 MMbbl. */
const TINY = 0.005;
/** Does the scenario move these stocks by anything that a figure can show, with or without responses? */
export const isTouched = (c: Cell | undefined): c is Cell => !!c?.changed && Math.max(Math.abs(c.gap), Math.abs(c.gap_no_response)) >= TINY;

/**
 * The result with the stocks of one day in the part that the map draws. The server puts the last day of the shocks there,
 * when stocks may be back already. On the day of its largest gap, a region has the figures of the headline to the last digit.
 */
export function onDay(result: ScenarioResult, date: string): ScenarioResult {
  const i = result.dates.indexOf(date), { overlay } = result;
  if (i < 0 || date === overlay.end) return result;
  const cells = overlay.cells.map((c) => {
    const put = (level: number, by: number) => ({ ...c, end_level: level, end_change: by, end_change_pct: level === by ? null : (100 * by) / (level - by) });
    if (date === c.gap_date) return put(c.gap_level, c.gap);
    const path = of(result.paths, c.region, c.product), base = path?.baseline[i], by = path?.change[i];
    return base === undefined || by === undefined ? c : put(base + by, by);
  });
  return { ...result, overlay: { ...overlay, end: date, cells } };
}

/** Does a figure round to nothing at the precision the screen shows? */
export const isNothing = (value: number | null | undefined, unit: string) => typeof value === "number" && !/[1-9]/.test(num(value, unit));
