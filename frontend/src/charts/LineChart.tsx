import { useMemo, useState } from "react";
import type { Schema } from "@/api/client";
import type { LegendItem, PanelData } from "@/ui";
import { paint, seriesColour, type Token } from "@/ui/colour";
import { day, period } from "@/ui/format";
import { isMonthly, nearest, placeLabel, stackLabels, textWidth, timeAxis, timeOf, valueAxis, zeroLine, type Axis, type Size } from "./axis";
import { Chart, crosshair, frame, type ChartFrame } from "./Chart";
import type { ChartOption, SeriesOption } from "./echarts";
import { tip } from "./tip";

/** A line from `/api/series` fits as it is. The rest is optional. */
export interface LineSeries extends Pick<Schema<"Line">, "id" | "name" | "unit" | "dates" | "values"> {
  /** Estimated series are dashed, reported and derived ones are solid. */
  data_class?: Schema<"Line">["data_class"];
  colour?: Token;
  dash?: boolean;
  width?: number;
  /** Hold each value until the next one, for prices and capacities that change on a date. */
  step?: boolean;
  /** Draw it over the others, where they coincide. For the line that others leave and come back to, such as the baseline of a scenario. */
  over?: boolean;
  /** A dot for each value and no line, for single outcomes that are compared with a line or a range. */
  points?: boolean;
  /** Decimals in the tooltip, where the unit does not settle them, such as 0 for a score. */
  digits?: number;
  /**
   * What this line is a part of, such as "Published" for the points inside a range and for those outside it. The parts
   * share one row of the tooltip and one column of the table and the file. A gap in one of them is then no missing figure.
   */
  part?: string;
}
/** A shaded range behind the lines. */
export interface Band { id: string; name: string; dates: string[]; low: (number | null)[]; high: (number | null)[]; colour?: Token; opacity?: number }
/** Something that happened: a day, or a period when it has an `end`. */
export interface ChartEvent { date: string; end?: string | null; label: string }

interface LineChartProps extends ChartFrame {
  lines: LineSeries[];
  bands?: Band[];
  events?: ChartEvent[];
  /** The date on screen, marked with a thin line. */
  at?: string | null;
  from?: string;
  to?: string;
  /**
   * The last date that was public on the date on screen. The axis keeps room for the dates after it. A gap there reads
   * "not public yet" instead of "not reported", and the table and the CSV file end at this date.
   */
  until?: string;
  /** Start the scale at zero. */
  zero?: boolean;
  /** Limits that several charts share. See `sharedScale`. */
  scale?: [number, number];
  /** Draw this line at full strength and dim the others. */
  focus?: string | null;
  onHover?: (id: string | null) => void;
  onPickDate?: (date: string) => void;
  /** False when the words beside the chart already say what each line and band is. */
  legend?: boolean;
  /** Pixels for the labels of the scale. Charts above each other get the same, so that their dates line up. */
  gutter?: number;
  /** False hides the dates, when the chart above or below shows the same ones. */
  dates?: boolean;
  empty?: string;
}

/** Two stacked lines: an invisible one at the low end, and a filled one that adds the distance to the high end. */
export function bandSeries(id: string, x: (number | string)[], low: (number | null)[], high: (number | null)[], colour: string, opacity: number, z = 1): SeriesOption[] {
  const hidden = { type: "line" as const, silent: true, symbol: "none", stack: id, stackStrategy: "all" as const, lineStyle: { opacity: 0 }, emphasis: { disabled: true }, z };
  return [
    { ...hidden, id: `${id}:low`, data: x.map((t, i) => [t, low[i] ?? null]) },
    { ...hidden, id: `${id}:high`, data: x.map((t, i) => { const a = low[i], b = high[i]; return [t, typeof a === "number" && typeof b === "number" ? b - a : null]; }), areaStyle: { color: colour, opacity, origin: "auto" } },
  ] as SeriesOption[];
}

/** The parts of one quantity together, under its name. Every other line stands alone, under its own. */
function wholes<L extends { name: string; part?: string }>(lines: L[]): { name: string; of: L[] }[] {
  return lines.flatMap((l, i) => (!l.part ? [{ name: l.name, of: [l] }] : lines.findIndex((x) => x.part === l.part) === i ? [{ name: l.part, of: lines.filter((x) => x.part === l.part) }] : []));
}

/** Any number of series over time that share one unit. */
export function LineChart({ lines, bands = none, events = none, at, from, to, until, zero, scale, focus, onHover, onPickDate, legend: named = true, gutter, dates: dated = true, empty = "Nothing was reported for these dates.", ...rest }: LineChartProps) {
  const [off, setOff] = useState<ReadonlySet<string>>(new Set());
  const view = useMemo(() => {
    if (import.meta.env.DEV && new Set(lines.map((l) => l.unit)).size > 1) throw new Error(`One chart has one unit. Split these lines into separate charts: ${lines.map((l) => `${l.name} (${l.unit})`).join(", ")}`);
    const dates = [...new Set([...lines, ...bands].flatMap((l) => l.dates))].filter((d) => (!from || d >= from) && (!to || d <= to)).sort();
    const monthly = isMonthly(dates), freq = monthly ? "M" : "W";
    const full = lines.map((l, i) => {
      const keep = l.dates.map((d, k) => ({ d, v: l.values[k] ?? null })).filter((p) => (!from || p.d >= from) && (!to || p.d <= to));
      return { ...l, dates: keep.map((p) => p.d), times: keep.map((p) => timeOf(p.d, monthly)), values: keep.map((p) => p.v), paint: l.colour ?? (lines.length === 1 ? "--current" : seriesColour(i)), dashed: l.dash ?? l.data_class === "ESTIMATED" };
    });
    // Like the lines, a band ends with the dates on screen. What lies outside them must not stretch the scale.
    const within = bands.map((b) => { const keep = b.dates.flatMap((d, k) => ((!from || d >= from) && (!to || d <= to) ? [k] : [])); return keep.length === b.dates.length ? b : { ...b, dates: keep.map((k) => b.dates[k]!), low: keep.map((k) => b.low[k] ?? null), high: keep.map((k) => b.high[k] ?? null) }; });
    return { dates, times: dates.map((d) => timeOf(d, monthly)), monthly, freq, full, bands: within, unit: lines[0]?.unit ?? "", points: full.reduce((n, l) => n + l.values.length, 0), known: full.some((l) => l.values.some((v) => v !== null)) };
  }, [lines, bands, from, to]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const shown = view.full.filter((l) => !off.has(l.id)), ranged = view.bands.filter((b) => !off.has(b.id)), ink3 = paint("--ink-3");
    const marks = events.filter((e) => (!from || (e.end ?? e.date) >= from) && (!to || e.date <= to));
    const first = shown[0]?.id, span = (view.times.at(-1) ?? 1) - (view.times[0] ?? 0) || 1, middle = (e: ChartEvent) => ((timeOf(e.date, view.monthly) + timeOf(e.end ?? e.date, view.monthly)) / 2 - (view.times[0] ?? 0)) / span;
    // A label near an edge starts or ends at its mark. Centred, it would cover the scale or leave the panel.
    const left = gutter ?? 40, places = marks.map((e) => { const width = textWidth(e.label); return { ...placeLabel(left + middle(e) * (size.width - left - 16), width, left, size.width), width }; });
    const rows = stackLabels(places), row = (e: ChartEvent) => 3 + rows[marks.indexOf(e)]! * 14, align = (e: ChartEvent) => places[marks.indexOf(e)]!.align;
    const top = marks.length ? 6 + (Math.max(...rows) + 1) * 14 : 12, axis = timeAxis(size, { min: view.times[0], max: view.times.at(-1) });
    return {
      grid: gutter === undefined ? frame({ top, right: 16 }) : { left: gutter, right: 16, top, bottom: dated ? 22 : 8, outerBoundsMode: "none" as const },
      xAxis: dated ? axis : ({ ...(axis as object), axisLabel: { show: false }, axisTick: { show: false } } as unknown as Axis),
      yAxis: valueAxis(size, { zero, min: scale?.[0], max: scale?.[1] }),
      tooltip: {
        trigger: "axis", axisPointer: crosshair(),
        formatter: (p: unknown) => {
          const x = Number((p as { axisValue: number }[])[0]?.axisValue), i = nearest(view.times, x), date = view.dates[i];
          if (!date) return "";
          const rows = wholes(shown).map(({ name, of }) => {
            const read = of.map((l) => { const k = l.times.length ? nearest(l.times, view.times[i]!) : -1; return { l, own: l.dates[k], value: l.values[k] }; });
            const found = read.find((x) => typeof x.value === "number"), { l, own, value } = found ?? read[0]!, called = found ? l.name : name;
            const isAhead = !!until && date > until && typeof value !== "number";
            return { name: own === date || !own ? called : `${called}, ${day(own)}`, value, unit: l.unit, digits: l.digits, colour: l.paint as Token, dashed: l.dashed, ...(isAhead ? { text: "not public yet", unit: undefined } : {}) };
          });
          const ranges = ranged.map((b) => { const k = b.dates.indexOf(date); return { name: `${b.name}, high`, value: b.high[k], low: b.low[k], unit: view.unit }; });
          const e = marks.filter((m) => m.date <= date && (m.end ?? m.date) >= (view.dates[i - 1] ?? date));
          return tip(view.monthly ? period(date, "M") : day(date), [...rows, ...ranges.flatMap((r) => [{ name: r.name, value: r.value, unit: r.unit }, { name: r.name.replace(/high$/, "low"), value: r.low, unit: r.unit }])], e.map((m) => m.label).join(". "));
        },
      },
      series: [
        ...ranged.flatMap((b) => bandSeries(`band:${b.id}`, b.dates.map((d) => timeOf(d, view.monthly)), b.low, b.high, paint(b.colour ?? "--ink-2"), b.opacity ?? 0.14)),
        ...shown.map((l): SeriesOption => {
          const colour = paint(l.paint as Token), dim = focus && shown.some((x) => x.id === focus) && focus !== l.id;
          return {
            id: l.id, name: l.name, type: "line", data: l.times.map((t, k) => [t, l.values[k] ?? null]), symbol: "none", step: l.step ? "end" : false, triggerEvent: onHover ? "line" : false, connectNulls: false,
            // A single reading between two gaps has no line, so it needs a dot.
            ...(l.points || l.values.filter((v) => v !== null).length === 1 ? { symbol: "circle", symbolSize: l.points ? (size.width / l.values.length > 6 ? 5 : 3.5) : 5, showSymbol: true } : {}),
            z: focus === l.id ? 5 : l.over ? 4 : 3, itemStyle: { color: colour, opacity: dim ? 0.25 : 1 }, lineStyle: { color: colour, width: l.points ? 0 : l.width ?? (lines.length === 1 || focus === l.id ? 2 : 1.5), type: l.dashed ? [5, 3] : "solid", opacity: dim ? 0.25 : 1 }, emphasis: { disabled: true },
            ...(l.id === first ? {
              markLine: {
                silent: true, symbol: "none", animation: false,
                data: [
                  { yAxis: 0, label: { show: false }, lineStyle: zeroLine().lineStyle },
                  ...(at ? [{ xAxis: timeOf(at, view.monthly), label: { show: false }, lineStyle: { color: paint("--accent"), width: 1, type: "solid" as const, opacity: 0.8 } }] : []),
                  ...marks.filter((e) => !e.end).map((e) => ({ xAxis: timeOf(e.date, view.monthly), label: { show: true, position: "end" as const, formatter: e.label, color: ink3, fontSize: 11, distance: row(e), align: align(e) }, lineStyle: { color: ink3, width: 1, type: "dashed" as const } })),
                ],
              },
              markArea: {
                silent: true, itemStyle: { color: paint("--ink-3"), opacity: 0.12 }, label: { color: ink3, fontSize: 11, position: "top", distance: 3 },
                data: marks.filter((e) => e.end).map((e) => [{ name: e.label, xAxis: timeOf(e.date, view.monthly), label: { distance: row(e), align: align(e) } }, { xAxis: timeOf(e.end!, view.monthly) }]),
              },
            // The chart joins a line with its older self. A line that carried the marks before would keep them.
            } : { markLine: { data: [] }, markArea: { data: [] } }),
          } as SeriesOption;
        }),
      ],
    };
  }, [view, off, events, at, from, to, until, zero, scale, focus, lines.length, onHover, gutter, dated]);

  const data = useMemo((): PanelData => ({
    name: rest.label, columns: [{ label: view.monthly ? "Month" : "Date", freq: view.freq }, ...wholes(view.full).map(({ name, of }) => ({ label: name, unit: of[0]!.unit, data_class: of[0]!.data_class })), ...bands.flatMap((b) => [{ label: `${b.name}, low`, unit: view.unit }, { label: `${b.name}, high`, unit: view.unit }])],
    rows: () => {
      const values = wholes(view.full).map(({ of }) => { const all = new Map<string, number | null | undefined>(); for (const l of of) l.dates.forEach((d, i) => { if (!all.has(d) || l.values[i] !== null) all.set(d, l.values[i]); }); return all; }), ranges = bands.map((b) => new Map(b.dates.map((d, i) => [d, [b.low[i], b.high[i]] as const])));
      return view.dates.filter((d) => !until || d <= until).map((d) => [d, ...values.map((v) => v.get(d)), ...ranges.flatMap((r) => { const b = r.get(d); return [b?.[0], b?.[1]]; })]);
    },
  }), [rest.label, view, bands, until]);

  const legend = named && lines.length + bands.length > 1 ? [
    ...view.full.map((l): LegendItem => ({ id: l.id, label: l.name, colour: l.paint as Token, mark: l.points ? "dot" : l.dashed ? "dash" : "line", off: off.has(l.id) })),
    ...bands.map((b): LegendItem => ({ id: b.id, label: b.name, colour: b.colour ?? "--ink-2", mark: "band", off: off.has(b.id) })),
  ] : undefined;
  // One line always stays. A click on the last one brings the others back.
  const toggle = (id: string) => setOff((old) => {
    const next = new Set(old);
    if (next.delete(id)) return next;
    return view.full.every((l) => l.id === id || old.has(l.id)) ? new Set() : next.add(id);
  });

  return <Chart {...rest} build={build} data={data} legend={legend} onToggle={lines.length > 1 ? toggle : undefined} renderer={view.points > 6000 ? "canvas" : "svg"}
    empty={!view.known && empty} onHover={onHover && ((p) => onHover(p?.series ?? null))} onPickX={onPickDate && ((x) => { const d = view.dates[nearest(view.times, x)]; if (d) onPickDate(d); })} />;
}
const none: never[] = [];
