import type { CustomSeriesRenderItem } from "echarts/types/dist/shared";
import { useMemo } from "react";
import type { PanelData } from "@/ui";
import { DEVIATION, deviationColour, inkOn, MAGNITUDE, magnitudeColour, paint } from "@/ui/colour";
import { atStart, delta, month, num, period, shortPeriod, withUnit } from "@/ui/format";
import { nameAxis, onTwoLines, textWidth, type Axis, type Size } from "./axis";
import { Chart, type ChartFrame } from "./Chart";
import s from "./Chart.module.css";
import { FONT, type ChartOption } from "./echarts";
import { tip, type TipRow } from "./tip";

export interface HeatRow { id: string; label: string; values: (number | null)[] }

interface HeatmapProps extends ChartFrame {
  rows: HeatRow[];
  /** Names, or period dates when `freq` is set. */
  columns: string[];
  freq?: string;
  unit: string;
  /** `deviation` has a grey middle at zero and needs a `limit`. `magnitude` runs from small to large. */
  scale: "deviation" | "magnitude";
  /** The value that gets the strongest colour. For magnitude it is the largest value unless you set it. */
  limit?: number;
  /** Where the grey middle of a deviation lies if not at zero, such as 50 for a percentile. The limit counts from there, and figures have no sign. */
  middle?: number;
  digits?: number;
  /** What the figures mean, for the key: "against the five-year average". */
  meaning: string;
  selected?: { row?: string | null; column?: string | null };
  onPick?: (row: string, column: string) => void;
  onHoverRow?: (row: string | null) => void;
  /** A row to outline, such as the region under the pointer in another panel. */
  highlight?: string | null;
  /** A column whose figures stand at the end of the rows, such as the week on screen. It is for cells too small to hold figures of their own. */
  beside?: string | null;
  /** Cells that stay grey whatever their figure, because it must not look like a signal, such as a correlation that chance alone can reach. */
  quiet?: (row: string, column: string) => boolean;
  /** What an empty cell says. The rule is `n/r`, for a figure that was not reported. */
  none?: string;
  /** Tooltip lines for a cell, instead of its value. */
  details?: (row: string, column: string) => TipRow[];
  empty?: string;
}

/** A grid of coloured cells. Figures appear inside the cells as soon as there is room for them. */
export function Heatmap({ rows, columns, freq, unit, scale, limit, middle, digits, meaning, selected, onPick, onHoverRow, highlight, beside, quiet, none, details, empty = "Nothing was reported for this choice.", ...rest }: HeatmapProps) {
  const top = useMemo(() => limit ?? Math.max(0, ...rows.flatMap((r) => r.values.map((v) => Math.abs(v ?? 0)))), [rows, limit]);
  const cells = useMemo(() => rows.flatMap((r, y) => columns.map((_, x) => [x, y, r.values[x] ?? null] as const)), [rows, columns]);

  const words = useMemo(() => (v: number | null) => (v === null && none ? none : (scale === "deviation" && middle === undefined ? delta : num)(v, unit, digits)), [scale, middle, unit, digits, none]);

  const read = beside ? columns.indexOf(beside) : -1, readName = read < 0 ? "" : freq ? shortPeriod(columns[read]!, freq) : columns[read]!;
  // Where the cells lie. Column names that do not fit side by side go on two lines. A cell shows its figure where all of them fit.
  const place = useMemo(() => {
    const longest = Math.max(0, ...rows.map((r) => textWidth(r.label, 12))), widest = freq ? 0 : Math.max(0, ...columns.map((c) => textWidth(c)));
    const sample = Math.max(0, ...cells.map((c) => (c[2] === null ? 0 : textWidth(words(c[2]))))), wanted = read < 0 ? 0 : 12 + Math.max(textWidth(readName), ...rows.map((r) => textWidth(words(r.values[read] ?? null), 12)));
    return ({ width, height }: Size) => {
      const names = Math.min(width * 0.35, longest), full = (width - names - 28) / columns.length, head = widest > full - 4 ? 36 : 24, h = (height - head - 6) / rows.length, figures = full >= sample + 6 && h >= 15, room = figures ? 0 : wanted;
      return { names, head, figures, room, cell: { w: full - room / columns.length, h } };
    };
  }, [rows, columns, freq, cells, words, read, readName]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const { names, head, figures, room: aside, cell } = place(size), across = cell.w > 5 ? 1 : 0, down = cell.h > 6 ? 1 : 0;
    const draw: CustomSeriesRenderItem = (_, api) => {
      const x = api.value(0) as number, y = api.value(1) as number, v = cells[y * columns.length + x]?.[2] ?? null, [cx, cy] = api.coord([x, y]) as [number, number], [w, h] = api.size!([1, 1]) as [number, number];
      const isQuiet = v !== null && !!quiet?.(rows[y]!.id, columns[x]!), colour = isQuiet ? DEVIATION[3]! : scale === "deviation" ? deviationColour(v === null ? v : v - (middle ?? 0), top) : magnitudeColour(v, top), left = Math.round(cx - w / 2), up = Math.round(cy - h / 2), box = { x: left, y: up, width: Math.max(1, Math.round(cx + w / 2) - left - across), height: Math.max(1, Math.round(cy + h / 2) - up - down) };
      const chosen = selected && (selected.row == null || selected.row === rows[y]?.id) && (selected.column == null || selected.column === columns[x]) && (selected.row != null || selected.column != null);
      return {
        type: "group",
        children: [
          // A missing value is an empty cell with an outline, never a colour from the scale.
          { type: "rect", shape: box, style: colour ? { fill: paint(colour) } : { fill: "transparent", stroke: paint("--line-1"), lineWidth: 1 }, z2: 1 },
          ...(chosen ? [{ type: "rect" as const, shape: box, style: { fill: "transparent", stroke: paint("--accent"), lineWidth: 1.5 }, z2: 3, silent: true }] : []),
          ...(figures ? [{ type: "text" as const, style: { x: cx, y: cy, text: words(v), align: "center" as const, verticalAlign: "middle" as const, fill: paint(colour && !isQuiet ? inkOn(colour) : "--ink-3"), font: `11px ${FONT}` }, z2: 2, silent: true }] : []),
        ],
      };
    };
    // With dates, name a month where it begins: every month if there is room, or every second, third, sixth or twelfth.
    const months = columns.map((c) => Number(c.slice(0, 4)) * 12 + Number(c.slice(5, 7)) - 1), starts = freq ? columns.flatMap((_, i) => (i && months[i] !== months[i - 1] ? [i] : [])) : [], room = textWidth("Sep 2026") + 10;
    const named = (every: number) => starts.filter((i) => months[i]! % every === 0), roomy = (list: number[]) => list.every((i, n) => !n || (i - list[n - 1]!) * cell.w >= room);
    // A month at the right edge would run into the name of the figures beside the rows.
    const free = (i: number) => !aside || (columns.length - i - 0.5) * cell.w + aside - textWidth(readName) - 6 >= room / 2;
    const marks = new Set(([1, 2, 3, 6, 12, 24].map(named).find((list) => list.length && roomy(list)) ?? named(120)).filter(free)), show = columns.map((_, i) => !freq || marks.has(i));
    return {
      grid: { left: names + 16, right: 12 + aside, top: head, bottom: 6 },
      xAxis: { ...(nameAxis(columns) as object), position: "top", axisLine: { show: false }, axisLabel: { interval: (i: number) => show[i] ?? false, hideOverlap: false, margin: 6, color: paint("--ink-3"), formatter: (c: string) => (freq ? month(c) : head > 24 ? onTwoLines(c) : c), ...(freq ? {} : { width: cell.w - 4, overflow: "truncate", lineHeight: 13 }) } } as unknown as Axis,
      yAxis: nameAxis(rows.map((r) => r.label), { list: true, room: names, ink: "--ink-2" }),
      tooltip: {
        trigger: "item",
        formatter: (p: unknown) => {
          const c = cells[(p as { dataIndex: number }).dataIndex], r = c && rows[c[1]], column = c && columns[c[0]];
          if (!c || !r || column === undefined) return "";
          return tip(`${r.label}, ${freq ? period(column, freq) : column}`, details?.(r.id, column) ?? [{ name: atStart(meaning), text: words(c[2]), unit }]);
        },
      },
      series: [{ type: "custom", id: "cells", renderItem: draw, data: cells.map((c) => [c[0], c[1]]), encode: { x: 0, y: 1 }, clip: false, progressive: 0 }],
    } as ChartOption;
  }, [rows, columns, freq, unit, scale, middle, words, place, meaning, selected, quiet, details, cells, top, readName]);

  const data = useMemo((): PanelData => ({ name: rest.label, columns: [{ label: "Name" }, ...columns.map((c) => ({ label: freq ? period(c, freq) : c, unit }))], rows: () => rows.map((r) => [r.label, ...columns.map((_, i) => r.values[i] ?? null)]) }), [rest.label, columns, freq, unit, rows]);
  const end = (v: number) => withUnit(v, unit, Number.isInteger(v) ? 0 : undefined), low = (middle ?? 0) - top, high = (middle ?? 0) + top, outlined = highlight ? rows.findIndex((r) => r.id === highlight) : -1;
  const at = (i: number) => { const c = cells[i]; return c && { row: rows[c[1]]!.id, column: columns[c[0]]! }; };
  return (
    <Chart {...rest} build={build} data={data} renderer={cells.length > 1500 ? "canvas" : "svg"} empty={!cells.some((c) => c[2] !== null) && empty}
      overlay={(outlined >= 0 || read >= 0) && ((size) => {
        const { names, head, room, cell } = place(size);
        return <>
          {outlined >= 0 && <i className={s.row} style={{ left: names + 15, right: 12 + room, top: head + cell.h * outlined - 1, height: cell.h + 1 }} />}
          {room > 0 && <div className={s.beside}><span style={{ top: head - 11 }}>{readName}</span>{rows.map((r, i) => <b key={r.id} style={{ top: head + cell.h * (i + 0.5) }}>{words(r.values[read] ?? null)}</b>)}</div>}
        </>;
      })}
      onPick={onPick && ((p) => { const c = at(p.index); if (c) onPick(c.row, c.column); })} onHover={onHoverRow && ((p) => onHoverRow(p ? (at(p.index)?.row ?? null) : null))}>
      <div className={s.scale}>
        <span>{scale === "deviation" ? end(low) : "0"}</span>
        <span className={s.steps}>{(scale === "deviation" ? DEVIATION : MAGNITUDE).map((c) => <i key={c} style={{ background: `var(${c})` }} />)}</span>
        <span>{scale === "deviation" ? `${middle === undefined ? "+" : ""}${end(high)}` : end(top)}</span><span>{meaning}</span>
      </div>
    </Chart>
  );
}
