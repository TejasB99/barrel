import type { CustomSeriesRenderItem } from "echarts/types/dist/shared";
import { useMemo, useRef } from "react";
import type { PanelData } from "@/ui";
import { paint } from "@/ui/colour";
import { delta, num } from "@/ui/format";
import { nameAxis, sharedScale, textWidth, valueAxis, type Axis, type Size } from "./axis";
import { Chart, type ChartFrame } from "./Chart";
import { FONT, type ChartOption } from "./echarts";
import { foldSteps, levelsOf, LINE, visibleSteps, type WaterfallStep } from "./steps";
import { tip } from "./tip";

export type { WaterfallStep } from "./steps";

interface WaterfallProps extends ChartFrame {
  steps: WaterfallStep[];
  unit: string;
  /** Steps that round to zero at this size are left out of the picture. They stay in the table. */
  smallest?: number;
  selected?: string | null;
  onPick?: (id: string) => void;
  empty?: string;
}

/**
 * How one level becomes the next. Steps run from top to bottom, so long names stay readable, and every
 * amount stands in a column at the right. If zero is off the scale, levels are drawn as marks and not as bars,
 * because a bar that starts anywhere else would lie about its size. In a low panel the smallest steps share one line.
 */
export function Waterfall({ steps, unit, smallest = 0, selected, onPick, empty = "Too little was reported to build this chart.", ...rest }: WaterfallProps) {
  const known = useMemo(() => visibleSteps(steps, smallest), [steps, smallest]);
  /** The lines as they were drawn last, for a click on one of them. */
  const drawn = useRef<WaterfallStep[]>([]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const short = size.height < 170, foot = short ? 4 : 20;      // the figures are in their own column, so the scale can go first
    const rows = levelsOf(foldSteps(known, Math.floor((size.height - 4 - foot) / LINE), unit));
    drawn.current = rows;
    const levels = rows.flatMap((r) => (r.type === "total" ? [r.to] : [r.from, r.to]));
    const lo = Math.min(...levels), hi = Math.max(...levels), far = (lo > 0 && lo > hi * 0.55) || (hi < 0 && hi < lo * 0.55);
    const [min, max] = sharedScale(levels, !far);
    const text = rows.map((r) => (r.type === "total" ? num(r.value, unit) : delta(r.value, unit))), column = Math.max(0, ...text.map((t) => textWidth(t, 12))) + 14;
    const names = Math.min(Math.max(0, ...rows.map((r) => textWidth(r.label, 12))), size.width * 0.46);
    const ink1 = paint("--ink-1"), ink2 = paint("--ink-2"), rule = paint("--line-2"), above = paint("--above"), below = paint("--below"), back = paint("--bg-3");
    const draw: CustomSeriesRenderItem = (_, api) => {
      const i = api.value(0) as number, r = rows[i]!, next = rows[i + 1], [, y] = api.coord([min, i]) as [number, number], band = (api.size!([0, 1]) as number[])[1]!, thick = Math.max(5, Math.min(26, Math.round(band * 0.6)));
      const px = (v: number) => (api.coord([v, i]) as [number, number])[0], a = px(r.from), b = px(r.to), total = r.type === "total", top = Math.round(y - thick / 2);
      const x = Math.min(a, b), width = Math.max(1, Math.abs(b - a)), bar = { fill: total ? ink2 : r.type === "residual" ? paint("--ink-3") : (r.value ?? 0) < 0 ? below : above };
      return {
        type: "group",
        children: [
          { type: "rect", shape: { x: 0, y: y - band / 2, width: size.width, height: band }, style: { fill: r.id === selected ? back : "transparent" }, z2: 0 },
          ...(next ? [{ type: "line" as const, shape: { x1: b, x2: b, y1: top + thick, y2: y + band - thick / 2 }, style: { stroke: rule, lineWidth: 1 }, z2: 1, silent: true }] : []),
          total && far ? { type: "rect", shape: { x: b - 1.5, y: top - 1, width: 3, height: thick + 2 }, style: { fill: ink1 }, z2: 2 } : { type: "rect", shape: { x, y: top, width, height: thick }, style: bar, z2: 2 },
          { type: "text", style: { x: size.width - 10, y, text: text[i], align: "right", verticalAlign: "middle", fill: ink1, font: `${total ? 600 : 400} 12px ${FONT}` }, z2: 3, silent: true },
        ],
      };
    };
    return {
      grid: { left: names + 18, right: column + 10, top: 4, bottom: foot },
      xAxis: { ...(valueAxis({ width: size.height, height: (size.width - names - column) * 0.55 }, { min, max }) as object), ...(short ? { axisLabel: { show: false } } : {}) } as unknown as Axis, yAxis: nameAxis(rows.map((r) => r.label), { list: true, room: names, ink: "--ink-2" }),
      tooltip: {
        trigger: "item",
        formatter: (p: unknown) => {
          const i = (p as { dataIndex: number }).dataIndex, r = rows[i];
          if (!r) return "";
          return tip(r.label, r.details ?? [{ name: r.type === "total" ? "Level" : (r.value ?? 0) < 0 ? "Lowers it by" : "Raises it by", value: r.type === "total" ? r.value : Math.abs(r.value ?? 0), unit }, ...(r.type === "total" ? [] : [{ name: "Level after this step", value: r.to, unit }])]);
        },
      },
      series: [{ type: "custom", id: "steps", renderItem: draw, data: rows.map((r, i) => [i, r.from, r.to]), encode: { y: 0, x: [1, 2] }, clip: false }],
    } as ChartOption;
  }, [known, unit, selected]);

  const data = useMemo((): PanelData => ({ name: rest.label, columns: [{ label: "Step" }, { label: "Amount", unit }], rows: () => steps.map((x) => [x.label, x.value]) }), [rest.label, unit, steps]);
  return <Chart {...rest} build={build} data={data} empty={(known.length < 2 || known.some((r) => r.type === "total" && r.value === null)) && empty} onPick={onPick && ((p) => { const r = drawn.current[p.index]; if (r) onPick(r.id); })} />;
}
