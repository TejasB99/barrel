import { useMemo } from "react";
import type { DataClass, LegendItem, PanelData } from "@/ui";
import { paint, seriesColour, type Token } from "@/ui/colour";
import { delta, num, period } from "@/ui/format";
import { nameAxis, textWidth, valueAxis, yearMarks, zeroLine, type Axis, type Size } from "./axis";
import { Chart, frame, type ChartFrame } from "./Chart";
import type { ChartOption, SeriesOption } from "./echarts";
import { tip } from "./tip";

export interface BarSeries { id: string; name: string; values: (number | null)[]; colour?: Token; /** For the CSV file, as for the lines of a LineChart. */ data_class?: DataClass }

interface BarChartProps extends ChartFrame {
  /** Names, or period dates when `freq` is set. */
  categories: string[];
  freq?: string;
  unit: string;
  series: BarSeries[];
  /** Side by side, or on top of each other. Negative values stack downwards. */
  stacked?: boolean;
  /** Bars run from left to right. Use it for long names. */
  horizontal?: boolean;
  /** One series whose sign matters: teal above zero, red below. */
  diverging?: boolean;
  /** A line over the bars, such as the net of imports and exports. */
  line?: BarSeries;
  /** Figures that explain a bar and are not drawn, such as the two of which it is the difference. The tooltip, the table and the file list them. */
  behind?: BarSeries[];
  /** The category on screen, marked on the axis. */
  at?: string | null;
  /** Mark a reported zero with a thin line on the axis, so that it differs from a period without a figure. */
  zeros?: boolean;
  /** Fixed limits, such as 0 to 100 for shares. Without them the scale fits the bars. */
  scale?: [number, number];
  onPick?: (category: string, series: string | undefined) => void;
  empty?: string;
}

/** Amounts by period or by name. The scale always starts at zero. */
export function BarChart({ categories, freq, unit, series, stacked, horizontal, diverging, line, behind, at, zeros, scale, onPick, empty = "Nothing was reported for these dates.", ...rest }: BarChartProps) {
  const names = useMemo(() => categories.map((c) => (freq ? period(c, freq) : c)), [categories, freq]);
  const colours = useMemo(() => series.map((x, i) => x.colour ?? (series.length === 1 ? "--current" : seriesColour(i))), [series]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const marked = at ? categories.indexOf(at) : -1, room = Math.min(Math.max(0, ...names.map((x) => textWidth(x, 12))), size.width * 0.4);
    const list = { ...(nameAxis(names, horizontal ? { list: true, room, ink: "--ink-2" } : {}) as object), ...(freq === "M" && !horizontal ? yearMarks(categories, size.width) : undefined) } as Axis, amounts = valueAxis(horizontal ? { width: size.height, height: size.width * 0.6 } : size, { zero: true, min: scale?.[0], max: scale?.[1] });
    const point = (v: number | null | undefined, i: number, colour: string) => ({ value: v ?? null, itemStyle: { color: diverging ? paint((v ?? 0) < 0 ? "--below" : "--above") : colour, opacity: marked >= 0 && marked !== i ? 0.6 : 1 } });
    return {
      grid: frame({ right: horizontal ? 18 : 12 }), xAxis: horizontal ? amounts : list, yAxis: horizontal ? list : amounts,
      tooltip: {
        trigger: "axis", axisPointer: { type: "shadow", shadowStyle: { color: paint("--ink-1"), opacity: 0.05 } },
        formatter: (p: unknown) => {
          const i = (p as { dataIndex: number }[])[0]?.dataIndex ?? -1, known = series.map((x) => x.values[i]).filter((v): v is number => typeof v === "number");
          return tip(names[i] ?? "", [
            ...series.map((x, k) => ({ name: x.name, text: diverging ? delta(x.values[i], unit) : num(x.values[i], unit), unit, colour: diverging ? ((x.values[i] ?? 0) < 0 ? "--below" : "--above") as Token : colours[k] })),
            ...(line ? [{ name: line.name, value: line.values[i], unit, colour: line.colour ?? ("--ink-1" as Token) }] : stacked && known.length > 1 ? [{ name: "Total", value: known.reduce((a, b) => a + b, 0), unit }] : []),
            ...(behind ?? []).map((x) => ({ name: x.name, value: x.values[i], unit })),
          ]);
        },
      },
      series: [
        ...series.map((x, k): SeriesOption => ({
          id: x.id, name: x.name, type: "bar", stack: stacked ? "all" : undefined, barMaxWidth: horizontal ? 14 : 32, barMinHeight: zeros ? 2 : undefined, barCategoryGap: "28%", barGap: "8%", data: x.values.map((v, i) => point(v, i, paint(colours[k]!))) as never,
          // A hairline in the panel colour keeps stacked parts apart.
          itemStyle: stacked ? { borderColor: paint("--bg-1"), borderWidth: 0.75 } : undefined, emphasis: { disabled: true }, ...(k === 0 && !horizontal ? { markLine: zeroLine() } : {}),
        } as SeriesOption)),
        ...(line ? [{ id: line.id, name: line.name, type: "line", data: line.values, symbol: "none", z: 5, lineStyle: { color: paint(line.colour ?? "--ink-1"), width: 1.75 }, itemStyle: { color: paint(line.colour ?? "--ink-1") }, emphasis: { disabled: true } } as SeriesOption] : []),
      ],
    };
  }, [names, categories, freq, series, colours, unit, stacked, horizontal, diverging, line, behind, at, zeros, scale]);

  const data = useMemo((): PanelData => {
    const listed = [...series, ...(line ? [line] : []), ...(behind ?? [])];
    return { name: rest.label, columns: [{ label: freq === "M" ? "Month" : freq ? "Date" : "Name", freq }, ...listed.map((x) => ({ label: x.name, unit, data_class: x.data_class }))], rows: () => categories.map((c, i) => [c, ...listed.map((x) => x.values[i])]) };
  }, [rest.label, freq, series, unit, line, behind, categories]);

  const legend = series.length + (line ? 1 : 0) > 1 ? [...series.map((x, i): LegendItem => ({ id: x.id, label: x.name, colour: colours[i]!, mark: "square" })), ...(line ? [{ id: line.id, label: line.name, colour: line.colour ?? "--ink-1" } as LegendItem] : [])] : undefined;
  return <Chart {...rest} build={build} data={data} legend={legend} empty={!series.some((x) => x.values.some((v) => v !== null)) && empty} onPick={onPick && ((p) => { const c = categories[p.index]; if (c !== undefined) onPick(c, p.series); })} />;
}
