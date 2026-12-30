import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { isStill, usePrefs } from "@/app/prefs";
import { Legend, usePanelData, useSize, type LegendItem, type PanelData } from "@/ui";
import { paint, type Token } from "@/ui/colour";
import { decimalsOf, spreadLabels, textWidth, type Ticks } from "./axis";
import { createChart, linkCharts, type ChartInstance, type ChartOption } from "./echarts";
import s from "./Chart.module.css";

/** What every chart in this folder accepts. */
export interface ChartFrame {
  /** What the chart shows, in a sentence. Screen readers read it, and it names the table and the CSV file. */
  label: string;
  /** Pixels. Leave it out to fill the panel. */
  height?: number;
  /** Charts with the same name share a crosshair. */
  link?: string;
}

export interface Pick { series?: string; name: string; index: number; value: unknown; /** For a flow diagram: which of the two was chosen. */ kind?: string }

/** A name at the end of a line, with a mark in the colour of the line. Text itself never takes a series colour. */
export interface EndLabel { text: string; colour: Token; x: number | string; y: number; strong?: boolean; /** Which plot the line is in, when a chart has two. The first is 0. */ grid?: number }

interface ChartProps extends ChartFrame {
  /** Builds the chart for a given size, so labels can adapt to the room there is. Memoise it. */
  build: (size: { width: number; height: number }) => ChartOption;
  data: PanelData;
  legend?: LegendItem[];
  onToggle?: (id: string) => void;
  onPick?: (pick: Pick) => void;
  /** The mark under the pointer, or null when the pointer leaves it. */
  onHover?: (pick: Pick | null) => void;
  /** A click anywhere in the plot, as a position on the horizontal axis. */
  onPickX?: (x: number) => void;
  renderer?: "svg" | "canvas";
  /** Shown instead of the chart when there is nothing to draw. */
  empty?: string | false | null;
  ends?: EndLabel[];
  /** Drawn over the plot, in its own box. It never catches the pointer. Give a function if its place depends on the size of the plot. */
  overlay?: ReactNode | ((size: { width: number; height: number }) => ReactNode);
  children?: ReactNode;
}

interface Part { coordinateSystem: { getRect(): { x: number; y: number; width: number; height: number } }; get(path: string[]): unknown; axis: { scale: { getTicks(): { value: number }[] } } }
interface Model { getComponent(name: string, index: number): Part; getSeriesByIndex(index: number): { id: string } | undefined; eachComponent(name: string, run: (part: Part) => void): void }
const modelOf = (c: ChartInstance) => (c as unknown as { getModel(): Model }).getModel();
/** The plot without its axes, in pixels. */
const plotOf = (c: ChartInstance, grid = 0) => modelOf(c).getComponent("grid", grid).coordinateSystem.getRect();

/** Gives all labels of a scale the decimals of its finest one. Only the chart knows the labels, and only after it was laid out. True if some must be written again. */
function evenTicks(c: ChartInstance): boolean {
  let isNew = false;
  for (const name of ["xAxis", "yAxis"]) modelOf(c).eachComponent(name, (part) => {
    const write = part.get(["axisLabel", "formatter"]) as Ticks | undefined, digits = typeof write === "function" && "digits" in write ? decimalsOf(part.axis.scale.getTicks().map((t) => t.value)) : 0;
    if (digits && write!.digits !== digits) { write!.digits = digits; isNew = true; }
  });
  return isNew;
}

/**
 * Puts the tooltip beside the pointer: on the right or, where the window ends, on the left. So it hides neither the
 * point that it is about nor, as long as there is room below, the heading of the panel.
 */
const beside = (host: HTMLElement) => ([x, y]: [number, number], _p: unknown, _e: unknown, _r: unknown, { contentSize: [width, height] }: { contentSize: [number, number] }) => {
  const chart = host.getBoundingClientRect(), gap = 14, edge = 6, lowest = innerHeight - height - edge, top = Math.max(Math.min(chart.top, lowest), Math.min(chart.top + y - height / 2, lowest));
  return [chart.left + x + gap + width + edge <= innerWidth ? x + gap : x - gap - width, top - chart.top];
};

/**
 * The base of every chart. It owns the ECharts instance and does the work they all share: resizing,
 * one tooltip style, linked crosshairs, reduced motion, and handing the figures to the panel for the
 * table view and CSV. Wrappers only describe what to draw.
 */
export function Chart({ build, data, label, height, link, legend, onToggle, onPick, onHover, onPickX, renderer = "svg", empty, ends, overlay, children }: ChartProps) {
  const [measure, size] = useSize<HTMLDivElement>();
  const host = useRef<HTMLDivElement>(null), chart = useRef<ChartInstance | null>(null), lines = useRef<string[]>([]);
  const [labels, setLabels] = useState<(EndLabel & { left: number; top: number })[]>([]);
  const handlers = useRef({ onPick, onHover, onPickX });
  useEffect(() => { handlers.current = { onPick, onHover, onPickX }; });
  const motion = usePrefs((p) => p.motion);
  usePanelData(data);

  const option = useMemo(() => (size.width > 0 && size.height > 0 && !empty ? build(size) : null), [build, size, empty]);
  const drawn = option !== null;

  useEffect(() => {
    if (!drawn || !host.current) return;
    const c = createChart(host.current, renderer, { width: host.current.clientWidth, height: host.current.clientHeight });
    chart.current = c;
    // An event on a mark carries the id of its series. An event on a line carries only the place of the series.
    const pick = (e: { seriesId?: string; seriesIndex?: number; name: string; dataIndex?: number; value?: unknown; dataType?: string }): Pick => ({ series: e.seriesId ?? (e.seriesIndex === undefined ? undefined : modelOf(c).getSeriesByIndex(e.seriesIndex)?.id), name: e.name, index: e.dataIndex ?? -1, value: e.value, kind: e.dataType });
    c.on("click", (e) => handlers.current.onPick?.(pick(e)));
    c.on("mouseover", (e) => handlers.current.onHover?.(pick(e)));
    c.on("mouseout", () => handlers.current.onHover?.(null));
    c.getZr().on("click", (e) => {
      const pickX = handlers.current.onPickX, point = [e.offsetX, e.offsetY], plots = [c.getOption().grid].flat();
      const grid = plots.findIndex((_, i) => c.containPixel({ gridIndex: i }, point));
      if (!pickX || grid < 0) return;
      const at = c.convertFromPixel({ gridIndex: grid }, point);
      if (Array.isArray(at) && typeof at[0] === "number") pickX(at[0]);
    });
    return () => { c.dispose(); chart.current = null; };
  }, [drawn, renderer]);

  useEffect(() => {
    if (!chart.current || !link) return;
    chart.current.group = link;
    linkCharts(link);
  }, [link, drawn, renderer]);

  useEffect(() => {
    const c = chart.current;
    if (!c || !option) return;
    const still = isStill();
    if (c.getWidth() !== size.width || c.getHeight() !== size.height) c.resize({ ...size, silent: true });
    // An open tooltip asks for its lines again after a change. Where one of them is gone, ECharts would fail and leave the old figures on screen, so the tooltip closes first.
    const ids = [option.series].flat().flatMap((x) => (x?.id === undefined ? [] : [String(x.id)]));
    if (lines.current.some((id) => !ids.includes(id))) c.dispatchAction({ type: "hideTip" });
    lines.current = ids;
    const whole = {
      animation: !still, animationDuration: 200, animationDurationUpdate: 200, animationEasing: "cubicOut", animationEasingUpdate: "cubicOut", useUTC: true, ...option,
      tooltip: {
        appendTo: () => document.body, position: beside(host.current!), transitionDuration: 0, padding: [6, 9], backgroundColor: paint("--bg-2"), borderColor: paint("--line-2"), borderWidth: 1, borderRadius: 2, extraCssText: "box-shadow:none;",
        ...option.tooltip,
      },
    } as ChartOption, draw = () => c.setOption(whole, { replaceMerge: ["series", "xAxis", "yAxis", "grid"], lazyUpdate: false });
    draw();
    if (evenTicks(c)) draw();
    if (!ends?.length) return setLabels([]);
    const at = ends.map((e) => { const [x, y] = c.convertToPixel({ gridIndex: e.grid ?? 0 }, [e.x, e.y] as number[]) as [number, number]; return { x: x + 8, y, width: textWidth(e.text) + 14 }; });
    for (const grid of new Set(ends.map((e) => e.grid ?? 0))) {
      const plot = plotOf(c, grid), here = at.filter((_, i) => (ends[i]!.grid ?? 0) === grid);
      spreadLabels(here, plot.y + 6, plot.y + plot.height - 7).forEach((y, i) => { here[i]!.y = y; });
    }
    setLabels(ends.map((e, i) => ({ ...e, left: at[i]!.x, top: at[i]!.y })));
  }, [option, size, motion, renderer, ends]);

  return (
    <div className={s.chart} style={height ? { flex: "none", height } : undefined}>
      {legend && legend.length > 0 && <div className={s.legend}><Legend items={legend} onToggle={onToggle} /></div>}
      {children}
      <div ref={measure} className={s.plot}>
        {empty ? <p className={s.none}>{empty}</p> : <div ref={host} role="img" aria-label={label} className={onPickX ? s.anywhere : undefined} />}
        {!empty && labels.map((e, i) => <span key={`${i} ${e.text}`} aria-hidden="true" className={s.end} style={{ left: e.left, top: e.top, color: `var(${e.strong ? "--ink-1" : "--ink-2"})` }}><i style={{ background: `var(${e.colour})` }} />{e.text}</span>)}
        {!empty && overlay && <div className={s.overlay}>{typeof overlay === "function" ? drawn && overlay(size) : overlay}</div>}
      </div>
    </div>
  );
}

/** The vertical line that follows the pointer. */
export const crosshair = () => ({ type: "line" as const, lineStyle: { color: paint("--ink-3"), width: 1, type: "solid" as const }, label: { show: false } });

/** Space around the plot. Axis labels are inside it, so nothing is cut off. */
export const frame = (more: { left?: number; right?: number; top?: number; bottom?: number } = {}) => ({ left: 10, right: 12, top: 12, bottom: 6, outerBoundsMode: "same" as const, outerBoundsContain: "axisLabel" as const, ...more });
