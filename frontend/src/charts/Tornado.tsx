import type { CustomSeriesRenderItem } from "echarts/types/dist/shared";
import { useMemo } from "react";
import type { PanelData } from "@/ui";
import { paint } from "@/ui/colour";
import { delta, num } from "@/ui/format";
import { nameAxis, sharedScale, textWidth, valueAxis, type Size } from "./axis";
import { Chart, type ChartFrame } from "./Chart";
import { FONT, type ChartOption } from "./echarts";
import { tip } from "./tip";

export interface TornadoRow {
  id: string;
  label: string;
  /** The assumption at each end, as text, and the result it gives. */
  low: { input: string; result: number };
  high: { input: string; result: number };
}

interface TornadoProps extends ChartFrame {
  rows: TornadoRow[];
  /** The result with every assumption at its central value. */
  base: number;
  unit: string;
  selected?: string | null;
  onPick?: (id: string) => void;
  empty?: string;
}

/** Which assumption matters most: each one moved to its low and high value while the others stay put. Widest first. */
export function Tornado({ rows, base, unit, selected, onPick, empty = "Run a scenario to see which assumption matters most.", ...rest }: TornadoProps) {
  const sorted = useMemo(() => { const swing = (r: TornadoRow) => Math.max(r.low.result, r.high.result, base) - Math.min(r.low.result, r.high.result, base); return [...rows].sort((a, b) => swing(b) - swing(a)); }, [rows, base]);
  const build = useMemo(() => (size: Size): ChartOption => {
    const [min, max] = sharedScale([base, ...sorted.flatMap((r) => [r.low.result, r.high.result])]), names = Math.min(size.width * 0.34, Math.max(0, ...sorted.map((r) => textWidth(r.label, 12))));
    const ends = Math.max(0, ...sorted.flatMap((r) => [textWidth(r.low.input), textWidth(r.high.input)])) + 8, low = paint("--mag-3"), high = paint("--mag-5"), ink = paint("--ink-2");
    const draw: CustomSeriesRenderItem = (_, api) => {
      const i = api.value(0) as number, r = sorted[i]!, [zero, y] = api.coord([base, i]) as [number, number], band = (api.size!([0, 1]) as number[])[1]!, thick = Math.max(6, Math.min(16, Math.round(band * 0.6))), top = Math.round(y - thick / 2);
      const at = (end: TornadoRow["low"]) => (api.coord([end.result, i]) as [number, number])[0], far = Math.abs(r.low.result - base) > Math.abs(r.high.result - base) ? r.low : r.high;
      const side = (end: TornadoRow["low"], fill: string) => {
        // If both ends fall on one side of the central case, the nearer one is named on the free side.
        const x = at(end), same = Math.sign(r.low.result - base) === Math.sign(r.high.result - base) && end !== far, left = same ? at(far) > zero : x < zero || (x === zero && at(far) > zero), from = same ? zero : x;
        return [{ type: "rect" as const, shape: { x: Math.min(x, zero), y: top, width: Math.max(1, Math.abs(x - zero)), height: thick }, style: { fill }, z2: end === far ? 2 : 3 }, { type: "text" as const, style: { x: from + (left ? -5 : 5), y, text: end.input, align: left ? "right" as const : "left" as const, verticalAlign: "middle" as const, fill: ink, font: `11px ${FONT}` }, z2: 4, silent: true }];
      };
      return { type: "group", children: [{ type: "rect", shape: { x: 0, y: y - band / 2, width: size.width, height: band }, style: { fill: r.id === selected ? paint("--bg-3") : "transparent" }, z2: 0 }, ...side(r.low, low), ...side(r.high, high)] };
    };
    return {
      grid: { left: names + 18 + ends, right: ends + 10, top: 6, bottom: 22 }, xAxis: valueAxis({ width: size.height, height: (size.width - names - ends * 2) * 0.55 }, { min, max }),
      yAxis: { ...(nameAxis(sorted.map((r) => r.label), { list: true, room: names, ink: "--ink-2" }) as object), offset: ends } as never,
      tooltip: { trigger: "item", formatter: (p: unknown) => { const r = sorted[(p as { dataIndex: number }).dataIndex]; return r ? tip(r.label, [{ name: `Low, ${r.low.input}`, value: r.low.result, unit, colour: "--mag-3" }, { name: "Central case", value: base, unit }, { name: `High, ${r.high.input}`, value: r.high.result, unit, colour: "--mag-5" }, { name: "Swing", text: num(Math.abs(r.high.result - r.low.result), unit), unit }]) : ""; } },
      series: [{ type: "custom", id: "rows", renderItem: draw, data: sorted.map((r, i) => [i, r.low.result, r.high.result]), encode: { y: 0, x: [1, 2] }, clip: false, markLine: { silent: true, symbol: "none", animation: false, label: { show: false }, lineStyle: { color: paint("--ink-1"), width: 1, type: "solid" }, data: [{ xAxis: base }] } }],
    } as ChartOption;
  }, [sorted, base, unit, selected]);
  const data = useMemo((): PanelData => ({ name: rest.label, columns: [{ label: "Assumption" }, { label: "Low value" }, { label: "Result, low", unit }, { label: "High value" }, { label: "Result, high", unit }, { label: "Low against central" }, { label: "High against central" }], rows: () => sorted.map((r) => [r.label, r.low.input, r.low.result, r.high.input, r.high.result, delta(r.low.result - base, unit), delta(r.high.result - base, unit)]) }), [rest.label, unit, sorted, base]);
  return <Chart {...rest} build={build} data={data} legend={[{ id: "low", label: "Low value", colour: "--mag-3", mark: "square" }, { id: "high", label: "High value", colour: "--mag-5", mark: "square" }]} empty={!rows.length && empty} onPick={onPick && ((p) => { const r = sorted[p.index]; if (r) onPick(r.id); })} />;
}
