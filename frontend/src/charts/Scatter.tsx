import { useMemo } from "react";
import type { LegendItem, PanelData } from "@/ui";
import { paint, type Token } from "@/ui/colour";
import { valueAxis, type Size } from "./axis";
import { Chart, frame, type ChartFrame } from "./Chart";
import type { ChartOption, SeriesOption } from "./echarts";
import { tip, type TipRow } from "./tip";

export interface Point { id: string; label: string; x: number; y: number; group?: string; /** Write the label beside the dot. Keep it for the few that matter. */ named?: boolean; details?: TipRow[] }
interface Measure { label: string; unit: string }

interface ScatterProps extends ChartFrame {
  points: Point[];
  x: Measure;
  y: Measure;
  /** One entry for each group of points, with its colour. */
  groups?: { id: string; label: string; colour: Token }[];
  /** Straight lines, such as a fitted relationship: y = slope × x + start. */
  fits?: { id: string; label: string; slope: number; start: number }[];
  selected?: string | null;
  onPick?: (id: string) => void;
  onHover?: (id: string | null) => void;
  empty?: string;
}

/** How two measures move together, one dot for each week, region or refinery. */
export function Scatter({ points, x, y, groups = none, fits = none, selected, onPick, onHover, empty = "There are no pairs of figures to compare.", ...rest }: ScatterProps) {
  const sets = useMemo(() => (groups.length ? groups : [{ id: "", label: "", colour: "--current" as Token }]).map((g) => ({ ...g, points: groups.length ? points.filter((p) => p.group === g.id) : points })), [points, groups]);
  const build = useMemo(() => (size: Size): ChartOption => {
    const xs = points.map((p) => p.x), lo = Math.min(...xs), hi = Math.max(...xs);
    return {
      grid: frame({ top: 26, right: 18, bottom: 20 }),
      xAxis: { ...(valueAxis({ width: size.height, height: size.width * 0.6 }) as object), name: `${x.label} (${x.unit})`, nameLocation: "middle", nameGap: 24, axisLine: { show: true }, splitLine: { show: false } } as never,
      yAxis: { ...(valueAxis(size) as object), name: `${y.label} (${y.unit})`, nameLocation: "end", nameGap: 9, nameTextStyle: { align: "left", padding: [0, 0, 0, -28] } } as never,
      tooltip: { trigger: "item", formatter: (p: unknown) => { const q = p as { seriesId: string; dataIndex: number }, d = sets.find((g) => `set:${g.id}` === q.seriesId)?.points[q.dataIndex]; return d ? tip(d.label, d.details ?? [{ name: x.label, value: d.x, unit: x.unit }, { name: y.label, value: d.y, unit: y.unit }]) : ""; } },
      series: [
        ...fits.map((f): SeriesOption => ({ id: `fit:${f.id}`, type: "line", silent: true, symbol: "none", data: [[lo, f.slope * lo + f.start], [hi, f.slope * hi + f.start]], lineStyle: { color: paint("--ink-3"), width: 1.25, type: [5, 3] }, z: 2 }) as SeriesOption),
        ...sets.map((g): SeriesOption => ({
          id: `set:${g.id}`, type: "scatter", symbolSize: points.length > 400 ? 5 : 7, z: 3, itemStyle: { color: paint(g.colour), opacity: points.length > 150 ? 0.6 : 0.85 }, emphasis: { scale: false, itemStyle: { opacity: 1 } },
          data: g.points.map((p) => ({ value: [p.x, p.y], ...(p.id === selected ? { symbolSize: 11, itemStyle: { opacity: 1, borderColor: paint("--accent"), borderWidth: 2 } } : {}), label: { show: !!p.named || p.id === selected, formatter: p.label, position: "right", distance: 5, color: paint("--ink-1"), fontSize: 11 } })),
          labelLayout: { hideOverlap: true },
        }) as SeriesOption),
      ],
    };
  }, [points, sets, x, y, fits, selected]);
  const data = useMemo((): PanelData => ({ name: rest.label, columns: [{ label: "Name" }, ...(groups.length ? [{ label: "Group" }] : []), { label: x.label, unit: x.unit }, { label: y.label, unit: y.unit }], rows: () => points.map((p) => [p.label, ...(groups.length ? [groups.find((g) => g.id === p.group)?.label] : []), p.x, p.y]) }), [rest.label, groups, x, y, points]);
  const legend: LegendItem[] = [...(groups.length > 1 ? groups.map((g): LegendItem => ({ ...g, mark: "dot" })) : []), ...fits.map((f): LegendItem => ({ id: f.id, label: f.label, colour: "--ink-3", mark: "dash" }))];
  const find = (series: string | undefined, index: number) => sets.find((g) => `set:${g.id}` === series)?.points[index]?.id ?? null;
  return <Chart {...rest} build={build} data={data} legend={legend} renderer={points.length > 1500 ? "canvas" : "svg"} empty={!points.length && empty}
    onPick={onPick && ((p) => { const id = find(p.series, p.index); if (id) onPick(id); })} onHover={onHover && ((p) => onHover(p && find(p.series, p.index)))} />;
}
const none: never[] = [];
