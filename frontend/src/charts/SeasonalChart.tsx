import { useMemo } from "react";
import type { LegendItem, PanelData } from "@/ui";
import { paint, type Token } from "@/ui/colour";
import { delta, num, shortDay, shortMonth } from "@/ui/format";
import { sharedScale, textWidth, tickRoom, valueAxis, zeroLine, type Size } from "./axis";
import { Chart, crosshair, frame, type ChartFrame, type EndLabel } from "./Chart";
import { FONT, type ChartOption, type SeriesOption } from "./echarts";
import { bandSeries } from "./LineChart";
import { periodIn, slotPeriod, type SeasonData } from "./season";
import { tip } from "./tip";

type Values = (number | null)[];

/** Changes from one period to the next, for a second plot under the lines. Every list has one value for each slot of the year. */
export interface Moves {
  /** What the bars are, such as "Build or draw each week". */
  name: string;
  unit: string;
  values: Values;
  usual: Values;
  average?: { name: string; values: Values };
}

/** Periods of the year that are not reported yet, with the range that holds 80% of outcomes. Every list has one value for each slot of the year. */
export interface Ahead {
  /** What the line is, such as "Forecast". */
  name: string;
  /** Starts at the last reading, so that the line does not hang in the air. */
  values: Values;
  low: Values;
  high: Values;
  /** What each value is, where some are estimates and others are forecasts. */
  kinds?: (string | null)[];
  /** Which values are estimates of months that have ended. Their part of the line is dashed. */
  estimates?: boolean[];
  /** The slot that the rest of the screen is about. Its dot is larger. */
  chosen?: number;
}

interface SeasonalChartProps extends ChartFrame {
  /** The answer from `/api/seasonal`, or `seasonOf(...)` for a line that has no series of its own. */
  data: SeasonData;
  /** A small multiple: no legend and no line labels. Say once, outside, what the lines mean. */
  compact?: boolean;
  /** What this chart is about, for the tooltip. A small chart needs it, because the tooltip can cover the name above the chart. */
  name?: string;
  /** Limits that several charts share. See `sharedScale`. */
  scale?: [number, number];
  zero?: boolean;
  /** Receives the date of the chosen month or week in the current year, reported or ahead, or in the previous year if this year has no figure for it yet. */
  onPickDate?: (date: string) => void;
  /** Bars on the same weeks, under the lines. */
  moves?: Moves;
  /** One more year to draw over the chart, such as the one chosen in a table. It is amber, the colour of what is selected, or white beside a forecast. */
  extra?: { name: string; values: Values } | null;
  /** The rest of the year as a model sees it: an amber line in its 80% range, after the last reading. */
  ahead?: Ahead | null;
  /** Mark the distance between the last reading and the average, in percent. */
  gap?: boolean;
  /** What is shaded: the range from lowest to highest, or the middle half and the middle four fifths of earlier years. The second needs `p10` to `p90` in the data. */
  shade?: "range" | "percentiles";
}

const lastKnown = (v: (number | null)[]) => v.findLastIndex((x) => x !== null);
/** Slots between the end of a line and the end of the year that are too few to see. The names of such lines still stand in one column. */
const NEAR = 0.06;
const some = (v: (number | null)[]) => v.some((x) => x !== null);
/** "2021–2025", or a list when years are missing. */
const span = (years: number[]) => (years.length < 2 ? years.join("") : years.at(-1)! - years[0]! === years.length - 1 ? `${years[0]}–${years.at(-1)}` : `${years.length} years from ${years[0]}`);

/** This year against last year, the average and the usual range for the time of year. The main chart for stocks, demand and flows. */
export function SeasonalChart({ data, compact, name, scale, zero, onPickDate, moves, extra, ahead, gap, shade = "range", ...rest }: SeasonalChartProps) {
  const { freq, unit, year, dates, current, previous, avg, min, max, min10, max10 } = data;
  const years = useMemo(() => [...(data.history_years ?? [])].sort((a, b) => a - b), [data.history_years]);
  const n = years.length || 5, average = `${n}-yr average`, range = `${n}-yr range`;
  const bands = useMemo((): Shade[] => {
    const { p10, p25, p75, p90 } = data, when = years.length ? `, ${span(years)}` : "";
    if (shade === "percentiles" && p10 && p25 && p75 && p90) return [{ id: "ten", name: "10th to 90th percentile", label: "10th to 90th percentile", low: p10, high: p90 }, { id: "five", name: "25th to 75th percentile", label: `25th to 75th percentile${when}`, low: p25, high: p75 }];
    // Ten years that add nothing to the main range would only repeat it.
    const wider = n < 10 && [min10, max10].some((v, k) => v.some((x, i) => x !== (k ? max : min)[i]));
    return [...(wider ? [{ id: "ten", name: "10-yr range", label: "10-yr range", low: min10, high: max10 }] : []), { id: "five", name: range, label: `${range}${when}`, low: min, high: max }];
  }, [data, years, shade, n, range, min, max, min10, max10]);
  const shaded = useMemo(() => bands.filter((b) => some(b.high)), [bands]);
  const words = useMemo(() => dates.map((d, i) => (freq === "M" ? shortMonth(d) : `Week ${i + 1}, ending ${shortDay(periodIn(data, i + 1))}`)), [dates, freq, data]);

  // Last year has a line already. If it is also the extra year, it is drawn once, in amber.
  const last = extra?.name === String(year - 1) ? null : previous;
  // Beside a forecast the chosen year is white, because two amber lines would look alike.
  const chosen: Token = ahead ? "--ink-1" : "--accent";
  // The months that have ended come first. Their part of the line is dashed, and the forecast goes on from its end.
  const guessed = ahead?.estimates ? ahead.estimates.lastIndexOf(true) : -1;
  const lines = useMemo(() => [
    { id: "avg", name: average, values: avg, colour: "--ink-3" as Token, width: 1.25, dash: true, z: 3 },
    ...(last ? [{ id: "previous", name: String(year - 1), values: last, colour: "--ink-2" as Token, width: 1.25, dash: false, z: 4 }] : []),
    ...(extra ? [{ id: "extra", name: extra.name, values: extra.values, colour: chosen, width: 1.75, dash: false, z: 6 }] : []),
    ...(ahead && guessed >= 0 ? [{ id: "estimate", name: "Estimate", values: ahead.values.map((v, i) => (i <= guessed ? v : null)), colour: "--forecast" as Token, width: 2, dash: true, z: 5 }] : []),
    ...(ahead && lastKnown(ahead.values) > guessed ? [{ id: "ahead", name: ahead.name, values: ahead.values.map((v, i) => (i >= guessed ? v : null)), colour: "--forecast" as Token, width: 2, dash: false, z: 5 }] : []),
    { id: "current", name: String(year), values: current, colour: "--current" as Token, width: 2, dash: false, z: 5 },
  ].filter((l) => some(l.values)), [average, avg, year, last, current, extra, ahead, guessed]);
  const under = useMemo(() => (!moves || compact ? [] : [
    { id: "usual", name: "Usual change", values: moves.usual, colour: "--ink-3" as Token, width: 1.25, dash: true, z: 4 },
    ...(moves.average ? [{ id: "rolling", name: moves.average.name, values: moves.average.values, colour: "--ink-1" as Token, width: 1.25, dash: false, z: 5 }] : []),
  ].filter((l) => some(l.values))), [moves, compact]);
  const ends = useMemo(() => {
    const n = dates.length - 1, label = (l: { name: string; colour: Token; values: Values; id: string }, grid: number): EndLabel => { const i = lastKnown(l.values); return { text: l.name, colour: l.colour, x: dates[n - i <= NEAR * n ? n : i]!, y: l.values[i]!, strong: l.id === "current" || l.id === "extra", grid }; };
    // A forecast goes on from the end of this year's line, so the name of the line moves to the key above the chart. So does an estimate where a forecast follows it.
    const followed = (id: string) => (id === "current" && !!ahead) || (id === "estimate" && lines.some((l) => l.id === "ahead"));
    return compact ? undefined : [...lines.filter((l) => !followed(l.id)).map((l) => label(l, 0)), ...under.map((l) => label(l, 1))];
  }, [compact, lines, under, dates, ahead]);

  const build = useMemo(() => (size: Size): ChartOption => {
    const now = lastKnown(current), room = compact ? 12 : Math.max(0, ...[...lines, ...under].filter((l) => lastKnown(l.values) > dates.length * 0.9).map((l) => textWidth(l.name))) + 32;
    // One label for each month, at the first week that ends in it.
    const starts = new Set(dates.map((d, i) => (freq === "M" || i === 0 || d.slice(5, 7) !== dates[i - 1]!.slice(5, 7) ? i : -1)));
    const every = Math.ceil(12 / Math.max(3, Math.floor((size.width - room - 40) / 30)));
    const months = {
      type: "category" as const, data: dates, boundaryGap: false, axisTick: { show: true, alignWithLabel: true, interval: (i: number) => starts.has(i) },
      axisLabel: { interval: (i: number) => starts.has(i) && (Number(dates[i]!.slice(5, 7)) - 1) % every === 0, formatter: (d: string) => (every > 2 && size.width < 240 ? shortMonth(d).slice(0, 1) : shortMonth(d)), margin: 6, hideOverlap: false },
    };
    const line = (l: Drawn, grid: number): SeriesOption => ({
      id: l.id, type: "line", data: dates.map((d, i) => [d, l.values[i] ?? null]), z: l.z, connectNulls: false, emphasis: { disabled: true }, itemStyle: { color: paint(l.colour) }, ...(grid ? { xAxisIndex: grid, yAxisIndex: grid } : {}),
      lineStyle: { color: paint(l.colour), width: compact ? l.width * 0.8 : l.width, type: l.dash ? [4, 3] : "solid" },
      // The latest reading gets a dot. With a single reading in the year, it is the only thing to see. So does every period ahead, because each is a figure of its own.
      symbol: "circle", symbolSize: (_: unknown, q: { dataIndex: number }) => (l.id === "current" && q.dataIndex === now ? 6 : (l.id === "ahead" || l.id === "estimate") && q.dataIndex > now ? (q.dataIndex === ahead?.chosen ? 8 : 5) : 0), showSymbol: true,
      ...(l.id === lines[0]?.id ? { markLine: zeroLine() } : {}),
    } as SeriesOption);
    return {
      ...(moves && !compact ? stacked(size, room, months, scale ?? sharedScale([...lines.map((l) => l.values), ...shaded.flatMap((b) => [b.low, b.high]), ...(ahead ? [ahead.low, ahead.high] : [])].flat(), zero), moves) : {
        grid: frame({ right: room, bottom: compact ? 5 : 6 }), xAxis: months, yAxis: valueAxis(size, { zero, min: scale?.[0], max: scale?.[1] }),
      }),
      tooltip: {
        trigger: "axis", axisPointer: crosshair(),
        formatter: (p: unknown) => {
          const i = dates.indexOf((p as { axisValue: string }[])[0]?.axisValue ?? ""), next = ahead && i > now ? ahead.values[i] : null, level = typeof next === "number" ? next : current[i], usual = avg[i];
          if (!words[i]) return "";
          const away = typeof level === "number" && typeof usual === "number" && usual !== 0 ? level - usual : null;
          // Weeks after the last reading have not come yet, so they have no line of their own. They are not missing.
          const come = i <= now;
          const both = (b: Shade) => { const low = b.low[i], high = b.high[i]; return typeof low === "number" && typeof high === "number" ? `${num(low, unit)} to ${num(high, unit)}` : null; };
          return tip([name, words[i]].filter(Boolean).join(": "), [
            ...(come ? [{ name: String(year), value: level, unit, colour: "--current" as Token }] : []),
            ...(ahead && typeof next === "number" ? [{ name: ahead.kinds?.[i] ?? ahead.name, value: next, unit, colour: "--forecast" as Token, dashed: ahead.estimates?.[i] }, ...(typeof ahead.low[i] === "number" ? [{ name: "80% range", text: `${num(ahead.low[i], unit)} to ${num(ahead.high[i], unit)}`, unit }] : [])] : []),
            ...(extra ? [{ name: extra.name, value: extra.values[i], unit, colour: chosen }] : []), ...(last ? [{ name: String(year - 1), value: last[i], unit, colour: "--ink-2" as Token }] : []), { name: average, value: usual, unit, colour: "--ink-3", dashed: true },
            ...[...bands].reverse().flatMap((b) => { const text = both(b); return text || b.id === "five" ? [{ name: b.name, text: text ?? num(null), unit }] : []; }),
            ...(away !== null ? [{ name: "Against average", text: `${delta(away, unit)}${usual && unit !== "%" && usual > 0 ? ` (${delta((away / usual) * 100, "%")}%)` : ""}`, unit }] : []),
            ...(moves && !compact ? [...(come ? [{ name: moves.name, text: delta(moves.values[i], moves.unit), unit: moves.unit, colour: ((moves.values[i] ?? 0) < 0 ? "--below" : "--above") as Token }] : []), ...under.filter((l) => come || l.id === "usual").map((l) => ({ name: l.name, text: delta(l.values[i], moves.unit), unit: moves.unit, colour: l.colour, dashed: l.dash }))] : []),
          ]);
        },
      },
      series: [
        ...shaded.flatMap((b) => bandSeries(b.id, dates, b.low, b.high, paint("--ink-2"), b.id === "ten" ? 0.07 : 0.13)),
        ...(ahead && some(ahead.high) ? bandSeries("ahead80", dates, ahead.low, ahead.high, paint("--forecast"), 0.2, 2) : []),
        ...lines.map((l) => line(l, 0)),
        ...(moves && !compact ? [
          { id: "moves", type: "bar", xAxisIndex: 1, yAxisIndex: 1, barMaxWidth: 14, barCategoryGap: "30%", z: 2, emphasis: { disabled: true }, data: dates.map((d, i) => ({ value: [d, moves.values[i] ?? null], itemStyle: { color: paint((moves.values[i] ?? 0) < 0 ? "--below" : "--above") } })), markLine: zeroLine() } as SeriesOption,
          ...under.map((l) => line(l, 1)),
        ] : []),
        ...(gap && now >= 0 && typeof avg[now] === "number" ? [distance(dates, now, current[now]!, avg[now], unit, lines.map((l) => l.values))] : []),
      ],
    } as ChartOption;
  }, [dates, freq, year, lines, under, moves, extra, ahead, gap, bands, shaded, current, last, avg, unit, compact, name, scale, zero, words, average]);

  const table = useMemo((): PanelData => ({
    name: rest.label,
    columns: [
      { label: freq === "M" ? "Month" : "Week" }, { label: String(year), unit }, ...(ahead ? [...[ahead.name, "80% range, low", "80% range, high"].map((label) => ({ label, unit, data_class: "FORECAST" as const })), ...(ahead.kinds ? [{ label: "Basis" }] : [])] : []), ...(extra ? [{ label: extra.name, unit }] : []), ...(last ? [{ label: String(year - 1), unit }] : []), { label: average, unit },
      ...[...shaded].reverse().flatMap((b) => [{ label: `${b.name}, low`, unit }, { label: `${b.name}, high`, unit }]),
      ...(moves ? [{ label: moves.name, unit: moves.unit }, ...under.map((l) => ({ label: l.name, unit: moves.unit }))] : []),
    ],
    // Months that have not come yet are blank. They are not missing.
    rows: () => {
      const come = lastKnown(current), seen = (v: Values, i: number) => (i > come ? undefined : v[i]), after = (v: Values, i: number) => (i > come ? (v[i] ?? undefined) : undefined);
      return dates.map((_, i) => [words[i], seen(current, i), ...(ahead ? [after(ahead.values, i), after(ahead.low, i), after(ahead.high, i), ...(ahead.kinds ? [ahead.kinds[i] ?? undefined] : [])] : []), ...(extra ? [extra.values[i]] : []), ...(last ? [last[i]] : []), avg[i], ...[...shaded].reverse().flatMap((b) => [b.low[i], b.high[i]]), ...(moves ? [seen(moves.values, i), ...under.map((l) => (l.id === "usual" ? l.values[i] : seen(l.values, i)))] : [])]);
    },
  }), [rest.label, freq, year, unit, dates, words, current, last, avg, shaded, extra, ahead, moves, under, average]);

  // The lines carry their own labels. Only the shaded ranges need a key.
  const legend = compact ? undefined : [...(ahead && some(current) ? [{ id: "current", label: String(year), colour: "--current" } satisfies LegendItem] : []), ...[...shaded].reverse().map((b): LegendItem => ({ id: b.id, label: b.label, colour: "--ink-2", mark: b.id === "ten" ? "faint" : "band" })), ...(ahead && guessed >= 0 ? [{ id: "estimate", label: ahead.kinds?.[guessed] ?? "Estimate", colour: "--forecast", mark: "dash" } satisfies LegendItem] : []), ...(ahead && some(ahead.high) ? [{ id: "ahead80", label: `${lines.some((l) => l.id === "ahead") ? `${ahead.name}, ` : ""}80% range`, colour: "--forecast", mark: "band" } satisfies LegendItem] : [])];
  const empty = !some(current) && !some(previous) && !some(avg) && "Nothing was reported for these years.";
  return <Chart {...rest} build={build} data={table} legend={legend} empty={empty} ends={ends}
    onPickX={onPickDate && ((x) => { const i = Math.max(0, Math.min(dates.length - 1, Math.round(x))); if (current[i] !== null || (i > lastKnown(current) && typeof ahead?.values[i] === "number")) onPickDate(periodIn(data, i + 1)); else if (previous[i] !== null) onPickDate(slotPeriod(year - 1, i + 1, freq)); })} />;
}

interface Drawn { id: string; values: Values; colour: Token; width: number; dash: boolean; z: number }
interface Shade { id: string; name: string; label: string; low: Values; high: Values }

/** Two plots above each other on the same weeks: the lines, then the changes under them. Both start and end at the same place, so a week is one vertical line. */
function stacked(size: Size, right: number, slots: object, limits: [number, number], moves: Moves): Partial<ChartOption> {
  // A bar needs half a slot on either side. The lines above it then need the same.
  const months = { ...slots, boundaryGap: true };
  const caption = 24, labels = 20, top = 12, low = Math.max(56, Math.round((size.height - top - caption - labels) * 0.27)), high = size.height - top - caption - labels - low;
  const change = sharedScale([...moves.values, ...moves.usual, ...(moves.average?.values ?? [])], true, 3);
  const upper = valueAxis({ width: size.width, height: high }, { min: limits[0], max: limits[1] }), lower = valueAxis({ width: size.width, height: low }, { min: change[0], max: change[1] });
  const left = 16 + Math.max(tickRoom(upper), tickRoom(lower)), plot = { left, right, outerBoundsMode: "none" as const };
  return {
    grid: [{ ...plot, top, height: high }, { ...plot, top: top + high + caption, height: low }],
    // The months stand once, under both plots.
    xAxis: [{ ...months, gridIndex: 0, axisLabel: { show: false } }, { ...months, gridIndex: 1, axisLine: { show: false } }] as unknown as ChartOption["xAxis"],
    yAxis: [{ ...upper, gridIndex: 0 }, { ...lower, gridIndex: 1, name: `${moves.name}, ${moves.unit}`, nameLocation: "end", nameGap: 9, nameTextStyle: { align: "left", color: paint("--ink-3") } }] as unknown as ChartOption["yAxis"],
    ...({ axisPointer: { link: [{ xAxisIndex: "all" }] } } as object),
  };
}

/** The distance from the last reading to the average, drawn between the two. Its label stands between, above or below them, inside the plot, where the fewest lines run behind it. */
function distance(dates: string[], at: number, now: number, usual: number, unit: string, lines: Values[]): SeriesOption {
  const date = dates[at]!, share = unit === "%" ? now - usual : usual > 0 ? ((now - usual) / usual) * 100 : null;
  return {
    id: "gap", type: "custom", silent: true, z: 7, data: [[date, now]], tooltip: { show: false },
    renderItem: ({ coordSys: plot }: { coordSys: { y: number; height: number } }, api: { coord: (p: [string, number]) => [number, number] }) => {
      const [x, a] = api.coord([date, now]), [, b] = api.coord([date, usual]), style = { stroke: paint("--ink-2"), lineWidth: 1 };
      // Nothing, and not an empty group: ECharts would leave the mark of the last view standing in it.
      if (Math.abs(a - b) < 6) return null;
      const text = share === null ? "" : `${delta(share, "%")}%`, left = x - textWidth(text, 13) - 10;
      const behind = lines.flatMap((v) => { const p = dates.slice(0, at + 1).flatMap((d, i) => (typeof v[i] === "number" ? [api.coord([d, v[i]])] : [])).filter((q) => q[0] > left - 20); return p.flatMap((q, i) => (i ? [0, 0.25, 0.5, 0.75, 1].map((t) => p[i - 1]![1] + (q[1] - p[i - 1]![1]) * t) : [])); });
      const y = [(a + b) / 2, Math.max(a, b) + 11, Math.min(a, b) - 11].map((y) => Math.max(plot.y + 9, Math.min(plot.y + plot.height - 9, y))).map((c) => ({ c, hits: behind.filter((h) => Math.abs(h - c) < 9).length })).sort((p, q) => p.hits - q.hits)[0]!.c;
      return { type: "group", children: [
        { type: "line", shape: { x1: x, y1: a, x2: x, y2: b }, style }, { type: "line", shape: { x1: x - 3, y1: b, x2: x + 3, y2: b }, style },
        ...(text ? [{ type: "text", style: { text, x: x - 7, y, align: "right", verticalAlign: "middle", font: `500 13px ${FONT}`, fill: paint("--ink-1"), stroke: paint("--bg-1"), lineWidth: 4 } }] : []),
      ] };
    },
  } as unknown as SeriesOption;
}
