import { STATUS_WORDS } from "@/app/lineage";
import type { Freq } from "@/app/store";
import { textWidth } from "@/charts/axis";
import { ClassTag, delta, NOT_AVAILABLE, num, period, shortPeriod, type Column, type Tone } from "@/ui";
import type { Frame, Line, SummaryColumn } from "./data";
import type { ExtraColumn, ExtraGroup } from "./extensions";
import { outside, share, usual } from "./facts";
import s from "./balance.module.css";

/** Column widths. The history takes whatever is left between the name and the comparisons. */
export const WIDTH = { name: 284, month: 54, figure: 62 };
/** What stands around a name: the arrow, the class tag and the unit. */
const AROUND = 98, INDENT = 16;
/** The room around a heading. A bold one, for the month on screen, is about a point size wider. */
const PAD = 18, BOLD = 13;
export const REPORT: Record<Freq, string> = { M: "EIA, Petroleum Supply Monthly", W: "EIA, Weekly Petroleum Status Report" };

/** One side of the workbook. There are two when the user compares regions or products. */
export interface Side { balance: Frame; name: string; find: (line: Line) => Line | undefined }
type Range = Parameters<typeof outside>[2];

const TONE = { below: "low", above: "high" } as const;
/** The two latest periods are tinted when they lie outside the five-year range. The history stays plain, so the tint means "now". */
function toneOf(line: Line, value: number | null | undefined, range: Range): Tone | undefined {
  const side = outside(line, value, range);
  return side ? TONE[side] : undefined;
}

/** What a cell says about itself: why it is empty or incomplete, and what is usual for the time of year. */
function note(line: Line, i: number, when: string, range: Range, season: string): string {
  const status = line.status?.[i], value = line.values[i];
  if (value === null || value === undefined) return `EIA did not report this for ${when}.`;
  const usually = range && range.min !== null && range.max !== null ? `Five-year range for ${season}: ${num(range.min, line.unit)} to ${num(range.max, line.unit)} ${line.unit}.` : "Fewer than three of the last five years were reported, so there is no range to compare with.";
  return [status === "partial" || status === "incomplete" ? `${STATUS_WORDS[status]}.` : "", usually].filter(Boolean).join(" ");
}

/** An average over years with two definitions carries a mark, and its tooltip says what EIA changed. */
const mixed = (find: (l: Line) => Line | undefined): Partial<Column<Line>> => ({ flag: (l) => !!find(l)?.summary.avg_note, tip: (l) => find(l)?.summary.avg_note ?? undefined });
const unit = (line: Line) => line.unit, incomplete = (line: Line | undefined, i: number) => ["partial", "incomplete"].includes(line?.status?.[i] ?? "");
const seasonOf = (p: string, freq: string) => (freq === "M" ? shortPeriod(p, freq) : "this week of the year");
/** A line that one side does not have says so. It is not the same as a figure that EIA did not report. */
const sided = (side: Side, column: Column<Line>): Column<Line> => ({
  ...column,
  text: (l) => (!side.find(l) ? NOT_AVAILABLE : column.text ? column.text(l) : (column.change ? delta : num)(column.value(l) as number | null, l.unit)),
  tip: (l) => (side.find(l) ? column.tip?.(l) : `${side.name} has no such line in its balance.`),
});

/** What the tint of a cell means. The marks carry the tints themselves, so the words need no names of colours. */
export const TintKey = () => <><span className={s.key}><i data-side="below" />Below</span> or <span className={s.key}><i data-side="above" />above</span> the five-year range for the time of year.</>;

export function nameColumn(width = WIDTH.name): Column<Line> {
  return {
    id: "line", header: "Line", head: <span className={s.line}><span className={s.name}>Line</span><span className={s.unit}>Unit</span></span>, width, value: (l) => l.label,
    cell: (l) => <span className={s.line}><span className={s.name} data-tip-cut={l.label}>{l.label}</span><ClassTag of={l.data_class} /><span className={s.unit}>{l.unit}</span></span>,
  };
}

/**
 * The periods before the ones that are being compared. `skip` is how many of the latest periods other columns show.
 * The heading above them is the year. With two sides it is the name of the side, so the first period of each year says its year itself.
 */
export function historyColumns(side: Side, count: number, skip: number, group?: string): Column<Line>[] {
  const { periods, freq } = side.balance, end = periods.length - skip, from = Math.max(0, end - count);
  return periods.slice(from, end).map((p, k): Column<Line> => {
    const i = from + k, isDated = !!group && (!k || p.slice(0, 4) !== periods[i - 1]!.slice(0, 4)), header = (isDated ? period : shortPeriod)(p, freq);
    return sided(side, {
      id: p, header, group: group ?? p.slice(0, 4), about: period(p, freq), width: isDated ? Math.max(WIDTH.month, textWidth(header, 12) + PAD) : WIDTH.month, unit, quiet: true,
      value: (l) => side.find(l)?.values[i], lineage: (l) => side.find(l)?.ref(p), flag: (l) => incomplete(side.find(l), i),
      tip: (l) => { const x = side.find(l); return x && note(x, i, period(p, freq), usual(periods, x.values, freq, p), seasonOf(p, freq)); },
    });
  });
}

/**
 * This period, the one before, last year and the five-year average. With `paired` there are two sides, so only the current figure and its comparisons fit.
 * The figures it is measured against step back: the period itself and the coloured differences are what the reader came for. `isChosen` is false when the top bar names a month ahead.
 */
export function comparisonColumns(side: Side, paired = false, isChosen = true): Column<Line>[] {
  const { periods, freq } = side.balance, at = periods.at(-1)!, before = periods.at(-2)!, word = freq === "M" ? "month" : "week", last = periods.length - 1;
  const find = side.find, place = (group: string) => ({ group: paired ? side.name : group, pin: paired ? undefined : "right" as const });
  const make = (id: SummaryColumn, header: string, group: string, about: string, more: Partial<Column<Line>> = {}): Column<Line> => sided(side, {
    id, header, ...place(group), width: WIDTH.figure, unit, about, value: (l) => find(l)?.summary[id], lineage: (l) => { const x = find(l); return x && x.summary[id] !== null ? x.ref(at, id) : null; }, ...more,
  });
  const level = (id: string, header: string, p: string, i: number, strong: boolean): Column<Line> => {
    const range = (x: Line) => (i === last ? x.summary : usual(periods, x.values, freq, p));
    return sided(side, {
      id, header, ...place(`Change on the ${word}`), width: WIDTH.figure, unit, strong, quiet: !strong, selected: strong && isChosen, about: `${strong ? `The ${word} on screen` : `The ${word} before`}: ${period(p, freq)}`, value: (l) => find(l)?.values[i], lineage: (l) => find(l)?.ref(p), flag: (l) => incomplete(find(l), i),
      tone: (l) => { const x = find(l); return x && toneOf(x, x.values[i], range(x)); }, tip: (l) => { const x = find(l); return x && note(x, i, period(p, freq), range(x), seasonOf(p, freq)); },
    });
  };
  const percent = sided(side, {
    id: "share", header: "", ...place("Five-year average"), width: 54, unit: "%", change: true, about: "Distance from the five-year average, as a share of it. Left out for lines that can be negative.",
    value: (l) => { const x = find(l); return x && share(x); }, text: (l) => { const x = find(l), v = x ? share(x) : null; return v === null ? "" : delta(v, "%"); },
    lineage: (l) => {
      const x = find(l), v = x ? share(x) : null;
      if (!x || v === null) return null;
      const ref = (c: SummaryColumn) => { const r = x.ref(at, c); return typeof r === "string" ? r : null; };
      return () => ({ title: `${x.label}, distance from the five-year average`, value: v, unit: "%", change: true, formula: "100 × (this figure − the average) ÷ the average", inputs: [{ label: "This figure minus the average", value: x.summary.vs_avg, unit: x.unit, ref: ref("vs_avg") }, { label: "Five-year average", value: x.summary.avg, unit: x.unit, ref: ref("avg") }] });
    },
  });
  const change = `This ${word} minus the ${word} before`, yoy = `This ${word} minus the same ${word} of last year`, gap = `This ${word} minus the five-year average`;
  if (paired) return [level("current", shortPeriod(at, freq), at, last, true), make("change", `On ${word}`, "", change, { change: true, width: 68 }), make("yoy", "On year", "", yoy, { change: true }), make("vs_avg", "Vs avg", "", gap, { change: true, ...mixed(find) }), percent];
  return [
    level("previous", shortPeriod(before, freq), before, last - 1, false), level("current", shortPeriod(at, freq), at, last, true), make("change", "Change", `Change on the ${word}`, change, { change: true }),
    make("year_ago", freq === "M" ? `${shortPeriod(at, freq)} ${Number(at.slice(0, 4)) - 1}` : "Year ago", "Change on the year", `The same ${word} of last year`, { width: 68, quiet: true }), make("yoy", "Change", "Change on the year", yoy, { change: true }),
    make("avg", "Average", "Five-year average", `Average of the same ${word} in the last five years. At least three of them must be reported.`, { quiet: true, ...mixed(find) }), make("vs_avg", "Deviation", "Five-year average", gap, { change: true, width: 66, ...mixed(find) }), percent,
  ];
}

/** The first side minus the second, for the period on screen. */
export function differenceColumn(a: Side, b: Side): Column<Line> {
  const at = a.balance.periods.at(-1)!, pair = (l: Line) => [a.find(l), b.find(l)] as const;
  const value = (l: Line) => { const [x, y] = pair(l), p = x?.summary.current, q = y?.summary.current; return typeof p === "number" && typeof q === "number" ? p - q : null; };
  return {
    id: "difference", header: "Difference", group: period(at, a.balance.freq), width: 76, pin: "right", unit, change: true, strong: true, value, about: `${a.name} minus ${b.name}`,
    text: (l) => { const v = value(l), [x, y] = pair(l); return x && y ? delta(v, l.unit) : NOT_AVAILABLE; },
    lineage: (l) => {
      const [x, y] = pair(l), v = value(l);
      if (!x || !y || v === null) return null;
      const input = (side: Side, z: Line) => { const r = z.ref(at); return { label: side.name, value: z.summary.current, unit: z.unit, ref: typeof r === "string" ? r : null }; };
      return () => ({ title: `${x.label}, ${a.name} minus ${b.name}`, value: v, unit: x.unit, change: true, formula: `${a.name} − ${b.name}`, inputs: [input(a, x), input(b, y)] });
    },
  };
}

/** The class tag beside a heading. */
const TAG = 18;
/** As wide as the figures need, or as the heading with its tag and its share of the heading above need. */
const widthOf = (g: ExtraGroup, c: ExtraColumn) => Math.ceil(Math.max(WIDTH.figure, textWidth(c.header, BOLD) + TAG + PAD, Math.min(150, textWidth(g.group) + PAD) / g.columns.length));
/** Columns from other workspaces, in the same style as our own. They hold no published figures, so each heading says whether it is a forecast or a scenario. */
export const addedColumns = (groups: ExtraGroup[]): Column<Line>[] => groups.flatMap((g) => g.columns.map((c): Column<Line> => ({
  // Beside the month that the top bar names, the other months ahead step back, as the past does.
  quiet: !c.strong && groups.some((x) => x.columns.some((y) => y.strong)),
  id: `added.${c.id}`, header: c.header, head: <span className={s.tagged}>{c.header}<ClassTag of={c.data_class} /></span>, data_class: c.data_class, group: g.group, width: widthOf(g, c), pin: "right", unit, change: c.change, strong: c.strong, selected: c.strong, about: c.about, value: (l) => (l.parent ? undefined : c.value(l.id)),
  text: (l) => (l.parent ? "" : c.covers && !c.covers(l.id) ? NOT_AVAILABLE : (c.change ? delta : num)(c.value(l.id), l.unit)), lineage: (l) => (l.parent ? null : c.lineage?.(l.id)),
  tip: (l) => (l.parent ? undefined : c.tip?.(l.id)), ...(c.open && { canOpen: (l) => !l.parent && !!c.open!(l.id), onOpen: (l) => c.open!(l.id)?.() }),
})));

export const SHOW: Record<Freq, { value: string; label: string }[]> = {
  M: [{ value: "fit", label: "As many as fit" }, { value: "12", label: "12 months" }, { value: "24", label: "24 months" }, { value: "60", label: "5 years" }, { value: "120", label: "10 years" }],
  W: [{ value: "fit", label: "As many as fit" }, { value: "13", label: "13 weeks" }, { value: "26", label: "26 weeks" }, { value: "52", label: "52 weeks" }, { value: "260", label: "5 years" }],
};

/** Two sides have the same columns, so each gets a letter. It is not the name of the region, or the cursor would lose its column with every new region. */
const on = (side: "a" | "b", columns: Column<Line>[]) => columns.map((c) => ({ ...c, id: `${side}.${c.id}` }));

/** Columns for the room there is: names in full, those of open parts too, then as much history as fits, then the comparisons and whatever other workspaces add for each side. */
export function layout(sides: Side[], lines: Line[], show: string, width: number, extra: ExtraGroup[], extraB: ExtraGroup[] = []): Column<Line>[] {
  const names = Math.min(350, Math.max(WIDTH.name, ...lines.map((l) => textWidth(l.label, 12) + AROUND + (l.parent ? INDENT : 0))));
  const [a, b] = sides as [Side, Side | undefined], total = (columns: Column<Line>[]) => columns.reduce((n, c) => n + c.width, 0), chosen = show === "fit" ? null : Number(show) || 12;
  const added = b ? [...on("a", addedColumns(extra)), ...on("b", addedColumns(extraB))] : addedColumns(extra), isAhead = [...extra, ...extraB].some((g) => g.columns.some((c) => c.strong));
  const all = b ? [...on("a", comparisonColumns(a, true, !isAhead)), ...on("b", comparisonColumns(b, true, !isAhead)), differenceColumn(a, b)] : comparisonColumns(a, false, !isAhead);
  // Two sides and a scenario are a little too wide for a small screen, which would hide the current month of the first side. The share of the average goes instead, because it only repeats the column before it.
  const fixed = b && added.length && names + total([...all, ...added]) > width ? all.filter((c) => !c.id.endsWith(".share")) : all;
  const past = (count: number) => (b ? [on("a", historyColumns(a, count, 1, a.name)), on("b", historyColumns(b, count, 1, b.name))] : [historyColumns(a, count, 2), []]) as [Column<Line>[], Column<Line>[]];
  const room = Math.max(0, width - names - total([...fixed, ...added])), half = (fixed.length - 1) / 2;
  let count = chosen ?? Math.floor(room / (WIDTH.month * (b ? 2 : 1))), history = past(count);
  // A heading with its year is wider, so one period fewer may fit.
  while (chosen === null && count > 0 && total(history.flat()) > room) history = past(--count);
  const rest = b ? [...history[0], ...fixed.slice(0, half), ...history[1], ...fixed.slice(half), ...added] : [...history[0], ...fixed, ...added];
  return [nameColumn(names), ...rest.map((c) => ({ ...c, grow: 1 }))];
}
