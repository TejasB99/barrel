import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { FanChart, LineChart, type Fan } from "@/charts";
import { day, month, Panel, Skeleton } from "@/ui";
import { parseRef } from "./lineage";
import { latestPeriod, useMeta } from "./meta";
import { addDays, daysBetween } from "./periods";
import s from "./side.module.css";

type Answer = Schema<"Lineage">;
type Values = (number | null | undefined)[];
/** Weeks and months of the past to draw before the last report. One estimate needs few, or its range is too thin to see. */
const WEEKS = 26, MONTHS = 24, BEFORE = 13;
/** The parts of a tightness score, in the order that a reference lists their weights. */
const PARTS = ["inventories", "cover", "momentum", "supply", "outflow"];

/** The chart behind an estimate: what was reported, the estimate with its ranges, and what followed if that is known. */
export function ModelChart({ source, answer }: { source: string; answer: Answer }) {
  const ref = parseRef(source), body = ref?.body.split(".") ?? [];
  if (!ref) return null;
  if (ref.kind === "score") return <Score product={body[1]!} region={body[2]!} mix={body[3]} at={ref.period} />;
  if (ref.kind === "nowcast") return <Next of={body[1] === "utilization" ? "utilization" : "stocks"} product={body[2]!} region={body[3]!} answer={answer} />;
  return body[0] === "M" ? <Months product={body[1]!} region={body[2]!} line={body[3]!} at={ref.period} from={ref.column} answer={answer} /> : <Weeks series={ref.body} at={ref.period} ahead={parseInt(ref.column ?? "", 10) || 0} />;
}

const loading = <div className={s.chart}><Skeleton rows={7} /></div>, nothing: { dates: string[]; values: (number | null)[] } = { dates: [], values: [] };
const fan = <T extends { value: number | null | undefined; low80?: number | null; high80?: number | null; low95?: number | null; high95?: number | null }>(dates: string[], points: T[]): Fan => {
  const of = (f: (p: T) => number | null | undefined) => points.map((p) => f(p) ?? null);
  return { dates, median: of((p) => p.value), low80: of((p) => p.low80), high80: of((p) => p.high80), low95: of((p) => p.low95), high95: of((p) => p.high95) };
};
const tail = (dates: string[], values: Values, before: string, count: number) => { const end = dates.findIndex((d) => d >= before), to = end < 0 ? dates.length : end, from = Math.max(0, to - count); return { dates: dates.slice(from, to), values: values.slice(from, to).map((v) => v ?? null) }; };

/** A weekly forecast: the whole path that the figure belongs to. */
function Weeks({ series, at, ahead }: { series: string; at: string; ahead: number }) {
  const known = useApi("/api/forecast/targets"), target = known.data?.targets.find((t) => t.key === series);
  const { data, error, isPlaceholderData } = useApi("/api/forecast/fan", { product: target?.product, region: target?.region, measure: target?.measure, weeks: WEEKS, at: addDays(at, -7 * ahead) }, { enabled: !!target });
  const drawn = useMemo(() => data && { forecast: fan(data.points.map((p) => p.date), data.points.map((p) => ({ ...p, value: p.value.value }))) }, [data]);
  if (error || known.error || (known.data && !target) || (data && !data.available)) return null;
  if (!data || !drawn || isPlaceholderData) return loading;
  return <Panel hug className={s.chart} title="The forecast it belongs to" unit={data.unit ?? undefined} source="EIA, BARREL's model"><FanChart label="Reported figures and the forecast" unit={data.unit ?? ""} name="Forecast" history={data.history ?? nothing} forecast={drawn.forecast} outcome={data.outcome ?? undefined} at={at} /></Panel>;
}

/** A month of the forward balance. The chart needs the balance that the figure came from, and a newer report replaces it. */
function Months({ product, region, line, at, from, answer }: { product: string; region: string; line: string; at: string; from?: string; answer: Answer }) {
  const { data, error } = useApi("/api/forecast/forward-balance", { product, region }), past = useApi("/api/balance", { product, region, freq: "M", at: null, periods: MONTHS });
  const ours = data?.product === product && data.region === region ? data : undefined, row = ours?.rows.find((r) => r.id === line);
  const drawn = useMemo(() => {
    if (!ours || !row) return null;
    const months = ours.months.map((m) => m.month), first = ours.months.findIndex((m) => m.kind !== "reported"), before = past.data?.rows.find((r) => r.id === line);
    return { history: before && past.data ? { dates: past.data.periods, values: before.values } : { dates: months.slice(0, first), values: row.cells.slice(0, first).map((c) => c.value) }, forecast: fan(months.slice(first), row.cells.slice(first)) };
  }, [ours, row, past.data, line]);
  if (error || (ours && (!row || ours.last_week?.replaceAll("-", "") !== from))) return null;
  if (!drawn || (!past.data && !past.error)) return loading;
  return <Panel hug className={s.chart} title="The forecast it belongs to" unit={answer.unit} source="EIA, BARREL's model" date={month(at)}><FanChart label="Reported figures and the forecast" unit={answer.unit} name="Estimate and forecast" history={drawn.history} forecast={drawn.forecast} at={at} /></Panel>;
}

/** The estimate for one weekly report, after the reports before it. */
function Next({ of: measure, product, region, answer: a }: { of: "stocks" | "utilization"; product: string; region: string; answer: Answer }) {
  const latest = latestPeriod(useMeta().data, "W"), back = latest ? Math.max(0, Math.round(daysBetween(a.period, latest) / 7)) : 0;
  const { data, error, isPlaceholderData } = useApi("/api/nowcast/history", { product, region, measure, weeks: Math.min(700, BEFORE + back + 1) }, { enabled: !!latest });
  const drawn = useMemo(() => {
    if (!data?.actual) return null;
    const history = tail(data.actual.dates, data.actual.values, a.period, BEFORE), last = history.dates.at(-1), then = a.model?.actual;
    return { history, forecast: fan([a.period], [{ value: a.value, ...a.model }]), outcome: last && typeof then === "number" ? { dates: [last, a.period], values: [history.values.at(-1)!, then] } : undefined };
  }, [data, a]);
  if (error || (data && !drawn)) return null;
  if (!drawn || isPlaceholderData) return loading;
  return <Panel hug className={s.chart} title="After the last reports" unit={a.unit} source="EIA, BARREL's model" date={`week ending ${day(a.period)}`}><FanChart label="Reported figures and the estimate" unit={a.unit} name="Estimate" history={drawn.history} forecast={drawn.forecast} outcome={drawn.outcome} /></Panel>;
}

function Score({ product, region, mix, at }: { product: string; region: string; mix?: string; at: string }) {
  const weights = mix ? mix.split("-").map((w, i) => `${PARTS[i]}:${w}`).join(",") : undefined, { data, error, isPlaceholderData } = useApi("/api/signals/tightness", { product, region, at, weights });
  const lines = useMemo(() => data && [{ id: "score", name: "Score", unit: "of 100", colour: "--current" as const, ...tail(data.history.dates, data.history.score, addDays(at, 1), 156) }], [data, at]);
  if (error) return null;
  if (!lines || isPlaceholderData) return loading;
  return <Panel hug className={s.chart} title="Three years of the score" unit="of 100" source="BARREL" date={day(at)}><LineChart label="Tightness score" lines={lines} scale={[0, 100]} at={at} legend={false} /></Panel>;
}
