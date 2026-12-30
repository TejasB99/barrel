import { useMemo } from "react";
import type { LegendItem, PanelData } from "@/ui";
import { paint } from "@/ui/colour";
import { atStart } from "@/ui/format";
import { nearest, valueAxis, type Axis, type Size } from "./axis";
import { Chart, crosshair, frame, type ChartFrame } from "./Chart";
import type { ChartOption, SeriesOption } from "./echarts";
import { bandSeries } from "./LineChart";
import { tip } from "./tip";

/** One case, with a value at each step. */
export interface Path { id: string; name: string; values: (number | null)[] }

interface PathChartProps extends ChartFrame {
  /** Positions along the horizontal axis, such as 0, 1, 2, 4 and 8 weeks. */
  steps: number[];
  /** What a step is: "weeks after". */
  stepName: string;
  unit: string;
  paths: Path[];
  /** What one thin line is, for the legend. */
  each?: string;
  /** The middle of the cases, drawn strongest. */
  middle: Path;
  /** What the cases are measured against: a range and its middle. */
  against?: { name: string; low: (number | null)[]; high: (number | null)[]; middle: (number | null)[] };
  /** The case that is chosen or pointed at. */
  focus?: string | null;
  onHover?: (id: string | null) => void;
  onPick?: (id: string) => void;
  /** Limits that several charts share. */
  scale?: [number, number];
  /** False when the words beside the chart already say what each line is. */
  legend?: boolean;
  empty?: string;
}

/** What followed each of several cases, step by step, against what usually follows. */
export function PathChart({ steps, stepName, unit, paths, each = "One earlier week", middle, against, focus, onHover, onPick, scale, legend: named = true, empty = "There is nothing to compare yet.", ...rest }: PathChartProps) {
  const live = !!onHover || !!onPick, build = useMemo(() => (size: Size): ChartOption => {
    const chosen = paths.find((p) => p.id === focus), line = (p: Path, colour: string, width: number, more: object = {}): SeriesOption => ({
      id: p.id, name: p.name, type: "line", data: steps.map((x, i) => [x, p.values[i] ?? null]), symbol: "none", connectNulls: true, triggerEvent: live ? "line" : false, itemStyle: { color: colour }, lineStyle: { color: colour, width }, emphasis: { disabled: true }, ...more,
    });
    return {
      grid: frame({ right: 14 }),
      xAxis: { ...(valueAxis({ width: size.height, height: size.width }, { min: steps[0], max: steps.at(-1) }) as object), interval: 1, splitLine: { show: false }, axisLine: { show: true }, axisTick: { show: false }, axisLabel: { formatter: (v: number) => (steps.includes(v) ? String(v) : ""), margin: 6 } } as unknown as Axis,
      yAxis: valueAxis(size, { min: scale?.[0], max: scale?.[1] }),
      tooltip: {
        trigger: "axis", axisPointer: crosshair(),
        formatter: (p: unknown) => {
          const i = nearest(steps, Number((p as { axisValue: number }[])[0]?.axisValue));
          return tip(`${steps[i]} ${stepName}`, [
            ...(chosen ? [{ name: chosen.name, value: chosen.values[i], unit, colour: "--accent" as const }] : []), { name: middle.name, value: middle.values[i], unit, colour: "--ink-1" as const },
            ...(against ? [{ name: `${against.name}, middle`, value: against.middle[i], unit, colour: "--ink-3" as const, dashed: true }, { name: `${against.name}, high`, value: against.high[i], unit }, { name: `${against.name}, low`, value: against.low[i], unit }] : []),
          ]);
        },
      },
      series: [
        ...(against ? bandSeries("against", steps, against.low, against.high, paint("--ink-2"), 0.16) : []),
        ...paths.filter((p) => p !== chosen).map((p) => line(p, paint("--ink-3"), 1, { lineStyle: { color: paint("--ink-3"), width: 1, opacity: chosen ? 0.35 : 0.65 }, z: 2 })),
        ...(against ? [line({ id: "against:middle", name: against.name, values: against.middle }, paint("--ink-2"), 1.5, { silent: true, lineStyle: { color: paint("--ink-2"), width: 1.5, type: [5, 3] }, z: 3 })] : []),
        line(middle, paint("--ink-1"), 2, { silent: true, z: 4, markLine: { silent: true, symbol: "none", animation: false, data: [{ yAxis: 0, label: { show: false }, lineStyle: { color: paint("--line-2"), width: 1, type: "solid" } }] } }),
        ...(chosen ? [line(chosen, paint("--accent"), 2, { z: 5 })] : []),
      ],
    };
  }, [steps, stepName, unit, paths, middle, against, focus, scale, live]);

  const data = useMemo((): PanelData => ({
    name: rest.label, columns: [{ label: atStart(stepName) }, ...[...paths, middle].map((p) => ({ label: p.name, unit })), ...(against ? ["low", "middle", "high"].map((x) => ({ label: `${against.name}, ${x}`, unit })) : [])],
    rows: () => steps.map((x, i) => [x, ...[...paths, middle].map((p) => p.values[i]), ...(against ? [against.low[i], against.middle[i], against.high[i]] : [])]),
  }), [rest.label, steps, stepName, unit, paths, middle, against]);
  const legend: LegendItem[] = [{ id: "paths", label: each, colour: "--ink-3" }, { id: middle.id, label: middle.name, colour: "--ink-1" }, ...(against ? [{ id: "against", label: `${against.name}, middle`, colour: "--ink-2" as const, mark: "dash" as const }, { id: "range", label: "8 in 10", colour: "--ink-2" as const, mark: "band" as const }] : [])];
  const id = (series: string | undefined) => (paths.some((p) => p.id === series) ? series! : null);
  return <Chart {...rest} build={build} data={data} legend={named ? legend : undefined} empty={!paths.some((p) => p.values.some((v) => v !== null)) && empty} onHover={onHover && ((p) => onHover(id(p?.series)))} onPick={onPick && ((p) => { const x = id(p.series); if (x) onPick(x); })} />;
}
