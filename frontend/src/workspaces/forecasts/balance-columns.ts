import { useMemo } from "react";
import { monthOf, useForecast, type Forward, type ForwardMonth } from "@/app/forecast";
import { useApp } from "@/app/store";
import { month, num, shortMonth } from "@/ui/format";
import type { ExtraColumn, ExtraGroup, UseExtraColumns } from "@/workspaces/balance/extensions";

const NONE: ExtraGroup[] = [];
/** The workbook has room for this many months. The date in the top bar moves them on. */
const MONTHS = 6;
/** Lines of the workbook that a forecast does not have, and why. */
const ABSENT: Record<string, string> = {
  receipts: "The forecast works with net receipts and does not split them.", shipments: "The forecast works with net receipts and does not split them.", days_cover: "The forecast gives days of supply only.", residual: "The lines of a forecast add up exactly, so nothing is left over.",
};

/** In forecast mode the workbook goes on after its last reported month. */
const useForecastColumns: UseExtraColumns = ({ product, region, balance, beside }) => {
  const at = useApp((a) => a.at), { data, months } = useForecast({ product, region }) ?? {};
  // A forecast follows the last report. Beside an earlier month it would leave a hole.
  const follows = !!data && balance?.freq === "M" && balance.at === data.last_month && balance.product === product && balance.region === region;
  return useMemo(() => (follows && months?.length ? forecastColumns(data, months, monthOf(months, at) ?? monthOf(months, null)!, beside) : NONE), [follows, data, months, at, beside]);
};
export default useForecastColumns;

export function forecastColumns(data: Forward, months: ForwardMonth[], shown: ForwardMonth, beside?: string): ExtraGroup[] {
  const cell = (m: ForwardMonth, line: string) => data.rows.find((r) => r.id === line)?.cells[data.months.indexOf(m)], unit = (line: string) => data.rows.find((r) => r.id === line)?.unit ?? "";
  const covers = (line: string) => data.rows.some((r) => r.id === line), absent = (line: string) => ABSENT[line] ?? "This line is zero or not reported, so the forecast leaves it out.";
  const column = (m: ForwardMonth, header: string): ExtraColumn => ({
    id: `forecast.${m.month}`, header, about: `${month(m.month)}, ${m.kind === "forecast" ? "forecast" : "estimated from the weekly reports"}`, data_class: m.kind === "forecast" ? "FORECAST" : "ESTIMATED", strong: m === shown,
    covers, value: (line) => cell(m, line)?.value ?? null, lineage: (line) => cell(m, line)?.ref ?? null,
    tip: (line) => { const c = cell(m, line); return !c ? absent(line) : typeof c.low80 === "number" && typeof c.high80 === "number" ? `80% range: ${num(c.low80, unit(line))} to ${num(c.high80, unit(line))} ${unit(line)}` : undefined; },
  });
  if (beside) return [{ group: `${beside}, ${shown.kind === "forecast" ? "forecast" : "estimate"}`, columns: [{ ...column(shown, month(shown.month)), id: "forecast" }] }];
  const from = Math.max(0, months.indexOf(shown) - MONTHS + 1), window = months.slice(from, from + MONTHS);
  return (["estimated", "forecast"] as const).flatMap((kind) => {
    const some = window.filter((m) => m.kind === kind);
    return some.length ? [{ group: kind === "forecast" ? "Forecast" : "Estimated", columns: some.map((m) => column(m, m === window[0] || m.month.slice(5, 7) === "01" ? month(m.month) : shortMonth(m.month))) }] : [];
  });
}
