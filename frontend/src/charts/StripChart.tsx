import type { CustomSeriesRenderItem } from "echarts/types/dist/shared";
import { useMemo } from "react";
import type { LegendItem, PanelData } from "@/ui";
import { inkOn, paint, type Token } from "@/ui/colour";
import { day, period } from "@/ui/format";
import { isMonthly, nearest, textWidth, timeAxis, timeOf, valueAxis, zeroLine, type Axis, type Size } from "./axis";
import { Chart, crosshair, type ChartFrame } from "./Chart";
import { FONT, type ChartOption } from "./echarts";
import type { LineSeries } from "./LineChart";
import { tip, type TipRow } from "./tip";

/** A stretch of time in one state. `text` lists names from long to short: the first one that fits is printed. */
export interface Span { start: string; end: string; state: string; colour: Token; text?: string[] }
/** One row of states under the line. */
export interface Strip { id: string; name: string; spans: Span[] }

interface StripChartProps extends ChartFrame {
  line: LineSeries;
  strips: Strip[];
  /** The date on screen, marked with a thin line. */
  at?: string | null;
  from?: string;
  onPickDate?: (date: string) => void;
  /** More lines for the tooltip of a date. */
  details?: (date: string) => TipRow[];
  /** What the colours of the strips mean. */
  legend?: LegendItem[];
  empty?: string;
}

const ROW = 18, FOOT = 22;

/** A line over time with strips of states beneath it, all on one time axis. For regimes, outages or data coverage. */
export function StripChart({ line, strips, at, from, onPickDate, details, legend, empty = "Nothing was reported for these dates.", ...rest }: StripChartProps) {
  const view = useMemo(() => {
    const monthly = isMonthly(line.dates), keep = line.dates.map((d, i) => ({ d, v: line.values[i] ?? null })).filter((p) => !from || p.d >= from), dates = keep.map((p) => p.d);
    const first = dates[0] ?? "", spans = strips.flatMap((strip, row) => strip.spans.filter((x) => x.end >= first).map((x) => ({ ...x, row, start: x.start < first ? first : x.start })));
    return { monthly, dates, times: dates.map((d) => timeOf(d, monthly)), values: keep.map((p) => p.v), spans };
  }, [line, strips, from]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const left = Math.max(34, ...strips.map((x) => textWidth(x.name))) + 14, under = strips.length * ROW, right = 14, extent = { min: view.times[0], max: view.times.at(-1) }, rows = strips.map((x) => x.name);
    const colour = paint((line.colour ?? "--current") as Token), marker = at ? { silent: true, symbol: "none", animation: false, data: [{ xAxis: timeOf(at, view.monthly), label: { show: false }, lineStyle: { color: paint("--accent"), width: 1, type: "solid" as const, opacity: 0.8 } }] } : undefined;
    // A span runs from the end of the period before it, so neighbours touch. The first one starts at the edge.
    const begin = (x: Span) => { const i = view.dates.indexOf(x.start); return view.times[Math.max(0, i - 1)] ?? view.times[0]!; };
    const draw: CustomSeriesRenderItem = (_, api) => {
      const x = view.spans[api.value(3) as number]!, [x0, y] = api.coord([api.value(0), x.row]) as [number, number], [x1] = api.coord([api.value(1), x.row]) as [number, number];
      const width = Math.max(1.5, Math.round(x1) - Math.round(x0) - 1), text = x.text?.find((t) => textWidth(t) <= width - 9);
      return {
        type: "group", children: [
          { type: "rect", shape: { x: Math.round(x0), y: Math.round(y - ROW / 2) + 1, width, height: ROW - 2 }, style: { fill: paint(x.colour) } },
          ...(text ? [{ type: "text" as const, silent: true, style: { x: Math.round(x0) + 5, y, text, verticalAlign: "middle" as const, fill: paint(inkOn(x.colour)), font: `11px ${FONT}` } }] : []),
        ],
      };
    };
    return {
      grid: [{ left, right, top: 12, bottom: FOOT + under + 8, outerBoundsMode: "none" }, { left, right, height: under, bottom: FOOT, outerBoundsMode: "none" }],
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      xAxis: [
        { ...(timeAxis(size, extent) as object), gridIndex: 0, axisLabel: { show: false }, axisTick: { show: false }, axisLine: { show: false } } as unknown as Axis,
        { ...(timeAxis(size, extent) as object), gridIndex: 1 } as unknown as Axis,
      ],
      yAxis: [
        { ...(valueAxis({ width: size.width, height: size.height - under - 30 }) as object), gridIndex: 0 } as unknown as Axis,
        { type: "category", gridIndex: 1, data: rows, inverse: true, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { interval: 0, hideOverlap: false, color: paint("--ink-2"), margin: 8 } } as unknown as Axis,
      ],
      tooltip: {
        trigger: "axis", axisPointer: crosshair(),
        formatter: (p: unknown) => {
          const x = Number((p as { axisValue: number }[])[0]?.axisValue), i = nearest(view.times, x), date = view.dates[i];
          if (!date) return "";
          const states = strips.flatMap((strip): TipRow[] => { const x = strip.spans.find((s) => s.start <= date && s.end >= date); return x ? [{ name: strip.name, text: x.state }] : []; });
          return tip(view.monthly ? period(date, "M") : day(date), [{ name: line.name, value: view.values[i], unit: line.unit, colour: (line.colour ?? "--current") as Token }, ...states, ...(details?.(date) ?? [])]);
        },
      },
      series: [
        { id: "line", type: "line", xAxisIndex: 0, yAxisIndex: 0, data: view.times.map((t, i) => [t, view.values[i] ?? null]), symbol: "none", connectNulls: false, itemStyle: { color: colour }, lineStyle: { color: colour, width: 1.75 }, emphasis: { disabled: true }, z: 3, markLine: zeroLine() },
        // A line of its own for the date, because a mark needs an ordinary series, and one for the strips, so that the crosshair stops at every date there too.
        { id: "at", type: "line", xAxisIndex: 0, yAxisIndex: 0, data: [], silent: true, markLine: marker },
        { id: "stops", type: "line", xAxisIndex: 1, yAxisIndex: 1, data: view.times.map((t) => [t, 0]), symbol: "none", silent: true, lineStyle: { opacity: 0 }, emphasis: { disabled: true }, markLine: marker, z: 4 },
        { id: "strips", type: "custom", xAxisIndex: 1, yAxisIndex: 1, renderItem: draw, data: view.spans.map((x, i) => [begin(x), timeOf(x.end, view.monthly), x.row, i]), encode: { x: [0, 1], y: 2 }, clip: true, z: 2 },
      ],
    } as ChartOption;
  }, [view, line, strips, at, details]);

  const data = useMemo((): PanelData => ({
    name: rest.label, columns: [{ label: view.monthly ? "Month" : "Date", freq: view.monthly ? "M" : "W" }, { label: line.name, unit: line.unit }, ...strips.map((x) => ({ label: x.name }))],
    rows: () => view.dates.map((d, i) => [d, view.values[i], ...strips.map((strip) => strip.spans.find((x) => x.start <= d && x.end >= d)?.state)]),
  }), [rest.label, view, line, strips]);
  return <Chart {...rest} build={build} data={data} legend={legend} empty={!view.values.some((v) => v !== null) && empty} onPickX={onPickDate && ((x) => { const d = view.dates[nearest(view.times, x)]; if (d) onPickDate(d); })} />;
}
