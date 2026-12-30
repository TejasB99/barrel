import { useMemo } from "react";
import type { LegendItem, PanelData } from "@/ui";
import { paint, type Token } from "@/ui/colour";
import { day, num, period } from "@/ui/format";
import { isMonthly, nearest, placeLabel, textWidth, timeAxis, timeOf, valueAxis, zeroLine, type Size } from "./axis";
import { Chart, crosshair, frame, type ChartFrame } from "./Chart";
import type { ChartOption, SeriesOption } from "./echarts";
import { bandSeries } from "./LineChart";
import { tip, type TipRow } from "./tip";

type Values = (number | null)[];
export interface Fan { dates: string[]; median: Values; low80: Values; high80: Values; low95: Values; high95: Values }

/** Another line over the same dates, such as the usual level or somebody else's forecast. */
export interface FanLine { id: string; name: string; dates: string[]; values: Values; colour?: Token; dash?: boolean }

interface FanChartProps extends ChartFrame {
  unit: string;
  /** What the middle line is, if it needs a name of its own: "Baseline: five-year average change". */
  name?: string;
  /** What was observed, up to the last report. */
  history: { dates: string[]; values: Values };
  forecast: Fan;
  /** The usual range for the time of year, over any of the same dates. */
  season?: { dates: string[]; low: Values; high: Values; name?: string };
  /** What happened afterwards, for a forecast made in the past. */
  outcome?: { dates: string[]; values: Values };
  /** The forecast under a scenario. */
  scenario?: { dates: string[]; values: Values; name?: string };
  compare?: FanLine[];
  /** The date that the panels beside the chart are about, marked with a thin line. */
  at?: string | null;
  scale?: [number, number];
  zero?: boolean;
  onPickDate?: (date: string) => void;
}
/** Up to this many dates, a dot shows where the forecast was made and where the line only connects. */
const FEW = 12;

/** History, then a forecast with its 80% and 95% ranges. The ranges are the point, so there is no way to leave them out. */
export function FanChart({ unit, name = "Forecast, middle", history, forecast: f, season, outcome, scenario, compare = none, at: marked, scale, zero, onPickDate, ...rest }: FanChartProps) {
  const view = useMemo(() => {
    const dates = [...new Set([...history.dates, ...f.dates, ...(outcome?.dates ?? []), ...(scenario?.dates ?? []), ...compare.flatMap((c) => c.dates)])].sort(), monthly = isMonthly(dates);
    const end = history.values.findLastIndex((v) => v !== null), last = end < 0 ? null : { date: history.dates[end]!, value: history.values[end]! };
    // The fan opens from the last observation, so nothing hangs in the air.
    const join = (v: Values) => (last ? [last.value, ...v] : v);
    return { dates, monthly, last, times: dates.map((d) => timeOf(d, monthly)), fanDates: last ? [last.date, ...f.dates] : f.dates, median: join(f.median), low80: join(f.low80), high80: join(f.high80), low95: join(f.low95), high95: join(f.high95), scenario: scenario && { dates: last ? [last.date, ...scenario.dates] : scenario.dates, values: join(scenario.values) },
      // A line that follows from others may have no range of its own. Then the chart does not name one.
      ranged: [f.low80, f.high80, f.low95, f.high95].some((v) => v.some((x) => x !== null)) };
  }, [history, f, outcome, scenario, compare]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const t = (d: string) => timeOf(d, view.monthly), x = view.fanDates.map(t), amber = paint("--forecast");
    // The label of the last report stays inside the panel when the report lies near an edge.
    const start = view.times[0] ?? 0, span = (view.times.at(-1) ?? 1) - start || 1, seen = view.last && `Last report, ${view.monthly ? period(view.last.date, "M") : day(view.last.date)}`;
    const side = view.last && seen ? placeLabel(40 + ((t(view.last.date) - start) / span) * (size.width - 56), textWidth(seen), 40, size.width - 4).align : "center";
    const line = (id: string, dates: string[], values: Values, colour: string, width: number, more: object = {}): SeriesOption => ({ id, type: "line", symbol: "none", data: dates.map((d, i) => [t(d), values[i] ?? null]), lineStyle: { color: colour, width }, itemStyle: { color: colour }, emphasis: { disabled: true }, z: 4, ...more }) as SeriesOption;
    return {
      grid: frame({ top: 20, right: 16 }), xAxis: timeAxis(size, { min: view.times[0], max: view.times.at(-1) }), yAxis: valueAxis(size, { zero, min: scale?.[0], max: scale?.[1] }),
      tooltip: {
        trigger: "axis", axisPointer: crosshair(),
        formatter: (p: unknown) => {
          const i = nearest(view.times, Number((p as { axisValue: number }[])[0]?.axisValue)), date = view.dates[i];
          if (!date) return "";
          const at = (dates: string[], values: Values) => { const k = dates.indexOf(date); return k < 0 ? undefined : values[k]; };
          const k = f.dates.indexOf(date), both = (a: Values, b: Values) => `${num(a[k], unit)} to ${num(b[k], unit)}`, rows: TipRow[] = [];
          const seen = at(history.dates, history.values), after = outcome && at(outcome.dates, outcome.values), what = scenario && at(scenario.dates, scenario.values);
          if (seen !== undefined) rows.push({ name: "Reported", value: seen, unit, colour: "--current" });
          if (after !== undefined) rows.push({ name: "What happened", value: after, unit, colour: "--current" });
          if (k >= 0) rows.push({ name, value: f.median[k], unit, colour: "--forecast" }, ...(view.ranged ? [{ name: "80% range", text: both(f.low80, f.high80), unit }, { name: "95% range", text: both(f.low95, f.high95), unit }] : []));
          if (what !== undefined) rows.push({ name: scenario?.name ?? "Scenario", value: what, unit, colour: "--scenario" });
          for (const c of compare) { const v = at(c.dates, c.values); if (typeof v === "number") rows.push({ name: c.name, value: v, unit, colour: c.colour ?? "--ink-2", dashed: c.dash }); }
          const s = season ? season.dates.indexOf(date) : -1;
          if (season && s >= 0) rows.push({ name: season.name ?? "5-yr range", text: `${num(season.low[s], unit)} to ${num(season.high[s], unit)}`, unit });
          return tip(view.monthly ? period(date, "M") : day(date), rows);
        },
      },
      series: [
        ...(season ? bandSeries("season", season.dates.map(t), season.low, season.high, paint("--ink-2"), 0.09) : []),
        ...bandSeries("fan95", x, view.low95, view.high95, amber, 0.1, 2), ...bandSeries("fan80", x, view.low80, view.high80, amber, 0.2, 2),
        line("history", history.dates, history.values, paint("--current"), 2, {
          markLine: { silent: true, symbol: "none", animation: false, data: [
            { yAxis: 0, label: { show: false }, lineStyle: zeroLine().lineStyle },
            ...(marked ? [{ xAxis: t(marked), lineStyle: { color: paint("--accent"), width: 1, type: "solid" as const, opacity: 0.8 }, label: { show: false } }] : []),
            ...(view.last ? [{ xAxis: t(view.last.date), lineStyle: { color: paint("--ink-3"), width: 1, type: "solid" as const }, label: { show: true, position: "end" as const, distance: 3, formatter: seen ?? "", align: side, color: paint("--ink-3"), fontSize: 11 } }] : []),
          ] },
        }),
        ...compare.map((c) => line(`compare:${c.id}`, c.dates, c.values, paint(c.colour ?? "--ink-2"), 1.5, { z: 3, lineStyle: { color: paint(c.colour ?? "--ink-2"), width: 1.5, type: c.dash ? [5, 3] : "solid" } })),
        line("median", view.fanDates, view.median, amber, 2, f.dates.length <= FEW ? { symbol: "circle", showSymbol: true, symbolSize: (_: unknown, p: { dataIndex: number }) => (view.last && p.dataIndex === 0 ? 0 : 5) } : {}),
        ...(outcome ? [line("outcome", outcome.dates, outcome.values, paint("--current"), 1.5)] : []),
        ...(view.scenario ? [line("scenario", view.scenario.dates, view.scenario.values, paint("--scenario"), 2)] : []),
      ],
    };
  }, [view, f, history, season, outcome, scenario, compare, marked, name, unit, scale, zero]);

  const data = useMemo((): PanelData => ({
    name: rest.label,
    columns: [{ label: view.monthly ? "Month" : "Week ending", freq: view.monthly ? "M" : "W" }, { label: "Reported", unit, data_class: "REPORTED" }, { label: name, unit, data_class: "FORECAST" }, ...(view.ranged ? ["80% range, low", "80% range, high", "95% range, low", "95% range, high"].map((label) => ({ label, unit, data_class: "FORECAST" as const })) : []), ...(outcome ? [{ label: "What happened", unit, data_class: "REPORTED" as const }] : []), ...(scenario ? [{ label: scenario.name ?? "Scenario", unit, data_class: "SCENARIO" as const }] : []), ...compare.map((c) => ({ label: c.name, unit }))],
    rows: () => view.dates.map((d) => {
      const pick = (dates: string[], values: Values) => { const k = dates.indexOf(d); return k < 0 ? undefined : values[k]; };
      return [d, pick(history.dates, history.values), ...(view.ranged ? [f.median, f.low80, f.high80, f.low95, f.high95] : [f.median]).map((v) => pick(f.dates, v)), ...(outcome ? [pick(outcome.dates, outcome.values)] : []), ...(scenario ? [pick(scenario.dates, scenario.values)] : []), ...compare.map((c) => pick(c.dates, c.values))];
    }),
  }), [rest.label, name, view, unit, history, f, outcome, scenario, compare]);

  const legend: LegendItem[] = [
    { id: "history", label: "Reported", colour: "--current" }, { id: "median", label: name, colour: "--forecast" }, ...(view.ranged ? [{ id: "80", label: "80% range", colour: "--forecast", mark: "band" }, { id: "95", label: "95% range", colour: "--forecast", mark: "faint" }] satisfies LegendItem[] : []),
    ...(scenario ? [{ id: "scenario", label: scenario.name ?? "Scenario", colour: "--scenario" } as LegendItem] : []), ...(season ? [{ id: "season", label: season.name ?? "5-yr range", colour: "--ink-2", mark: "faint" } as LegendItem] : []),
    ...compare.map((c): LegendItem => ({ id: c.id, label: c.name, colour: c.colour ?? "--ink-2", mark: c.dash ? "dash" : "line" })),
  ];
  return <Chart {...rest} build={build} data={data} legend={legend} empty={!f.dates.length && !view.last && "There is no forecast for this choice."} onPickX={onPickDate && ((x) => { const d = view.dates[nearest(view.times, x)]; if (d) onPickDate(d); })} />;
}
const none: never[] = [];
