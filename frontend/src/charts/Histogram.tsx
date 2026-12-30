import type { CustomSeriesRenderItem } from "echarts/types/dist/shared";
import { useMemo } from "react";
import type { PanelData } from "@/ui";
import { paint, type Token } from "@/ui/colour";
import { atStart, num, tick } from "@/ui/format";
import { stackLabels, textWidth, valueAxis, type Size } from "./axis";
import { Chart, frame, type ChartFrame } from "./Chart";
import type { ChartOption } from "./echarts";
import { histogram } from "./stats";
import { tip } from "./tip";

interface HistogramProps extends ChartFrame {
  values: number[];
  unit: string;
  /** What is counted: "weeks", "simulated paths". */
  of: string;
  /** Values to point out, such as the current reading, the median or P90. */
  marks?: { label: string; value: number; colour?: Token }[];
  /** Roughly how many bars. The edges always fall on round numbers. */
  bins?: number;
  empty?: string;
}

/** How often each size of value occurs. */
export function Histogram({ values, unit, of, marks = none, bins, empty = "There are no figures to count.", ...rest }: HistogramProps) {
  const bars = useMemo(() => histogram(values, bins), [values, bins]);
  const build = useMemo(() => (size: Size): ChartOption => {
    const lo = bars[0]!.from, hi = bars.at(-1)!.to, fill = paint("--mag-4"), low = Math.min(lo, ...marks.map((m) => m.value)), high = Math.max(hi, ...marks.map((m) => m.value));
    const rows = stackLabels(marks.map((m) => ({ x: ((m.value - low) / (high - low || 1)) * (size.width - 60), width: textWidth(m.label) })));
    const draw: CustomSeriesRenderItem = (_, api) => {
      const b = bars[api.value(3) as number]!, [x0, y0] = api.coord([b.from, 0]) as [number, number], [x1, y1] = api.coord([b.to, b.count]) as [number, number];
      return { type: "rect", shape: { x: Math.round(x0), y: y1, width: Math.max(1, Math.round(x1) - Math.round(x0) - 1), height: Math.max(b.count ? 1 : 0, y0 - y1) }, style: { fill } };
    };
    return {
      grid: frame({ top: marks.length ? 6 + (Math.max(...rows) + 1) * 14 : 12, bottom: 6 }), xAxis: { ...(valueAxis({ width: size.height, height: size.width * 0.6 }, { min: low === lo ? lo : undefined, max: high === hi ? hi : undefined }) as object), splitLine: { show: false }, axisLine: { show: true } } as never, yAxis: { ...(valueAxis(size, { zero: true }) as object), minInterval: 1 } as never,
      tooltip: { trigger: "item", formatter: (p: unknown) => { const b = bars[(p as { dataIndex: number }).dataIndex]; return b ? tip(`${tick(b.from)} to ${tick(b.to)} ${unit}`, [{ name: atStart(of), text: num(b.count, "", 0) }, { name: "Share", value: (b.count / values.length) * 100, unit: "%" }]) : ""; } },
      series: [{
        type: "custom", id: "bars", renderItem: draw, data: bars.map((b, i) => [b.from, b.to, b.count, i]), encode: { x: [0, 1], y: 2 },
        markLine: { silent: true, symbol: "none", animation: false, data: marks.map((m, i) => ({ xAxis: m.value, lineStyle: { color: paint(m.colour ?? "--ink-1"), width: 1.5, type: "solid" }, label: { show: true, position: "end", distance: 3 + rows[i]! * 14, formatter: m.label, color: paint("--ink-1"), fontSize: 11 } })) },
      }],
    } as ChartOption;
  }, [bars, marks, unit, of, values.length]);
  const data = useMemo((): PanelData => ({ name: rest.label, columns: [{ label: "From", unit }, { label: "To", unit }, { label: `Number of ${of}` }], rows: () => bars.map((b) => [b.from, b.to, b.count]) }), [rest.label, unit, of, bars]);
  return <Chart {...rest} build={build} data={data} empty={!values.length && empty} />;
}
const none: never[] = [];
