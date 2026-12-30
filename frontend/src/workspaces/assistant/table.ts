import { atStart, day, delta, moment, NOT_AVAILABLE, NOT_REPORTED, num, type Column } from "@/ui";
import type { Answer } from "./ask";
import { traceCell } from "./trace";

export type Table = NonNullable<Answer["table"]>;
export type Row = Table["rows"][number];
type Chart = Answer["charts"][number];
/** Average width of a letter in a table, the space around the text of a cell, and the least room for a bar beside its figure, in pixels. */
const LETTER = 5.7, SPACE = 19, BAR = 110;
/** A table with longer names than this still shares a row with a chart. Cut shorter than the second number, a name says too little. */
const NAME = 34, SHORT = 16;
/** Text longer than this is read, not scanned, so it wraps. */
const SENTENCE = 64;
const NOTHING = "\u2013";
/** A date as the server sends it, with or without a time. */
const DATE = /^\d{4}-\d{2}-\d{2}(T[\d:.]+(Z|[+-]\d{2}:?\d{2})?)?$/;

/** Whether the table holds sentences. */
export const isWordy = (t: Table) => t.rows.some((r) => r.cells.some((c) => (c.text?.length ?? 0) > SENTENCE));

/** The unit of a figure: from the heading, or from the column that names the unit of each row. */
export function unitOf(t: Table, i: number, r: Row): string {
  const own = t.columns[i]?.unit, at = t.columns.findIndex((c) => c.id === "unit");
  return own ?? (at >= 0 ? (r.cells[at]?.text ?? "") : "");
}

/** Units with a rule in `ui/format.ts`, which sets the decimals by the size of each figure. */
const RULED = new Set(["kb/d", "MMbbl", "kb", "%", "pp", "days", "$/bbl", "$/gal", "c/gal"]);
/** Other units of which the number of decimals is known. */
const DECIMALS: Record<string, number> = { percentile: 0, "bbl/d": 0, ppm: 0, points: 1, psi: 1 };

/** Decimals for a column whose unit has no rule. Every row gets the same, so that the figures line up: "9 weeks", never "9.00", and "4.0" under "11.3". */
export function digitsOf(t: Table, i: number): number | undefined {
  const unit = t.columns[i]?.unit ?? "", values = t.rows.flatMap((r) => { const v = r.cells[i]?.value; return typeof v === "number" ? [Math.abs(v)] : []; });
  if (RULED.has(unit)) return undefined;
  if (values.every(Number.isInteger)) return 0;
  if (!unit && t.columns.some((c) => c.id === "unit")) return undefined;        // each row follows the rule of its own unit
  const most = Math.max(...values);
  return DECIMALS[unit] ?? (most >= 100 ? 0 : most >= 10 ? 1 : 2);
}

/** A unit that the heading already says, as in "Points". */
const says = (label: string, unit?: string | null) => !!unit && label.toLowerCase().split(/[\s,]+/).includes(unit.toLowerCase());

/** The words of one cell. A missing figure that EIA should have published reads `n/r`, and one that cannot exist is a dash. */
export function cellText(t: Table, i: number, r: Row, zone?: string): string {
  const c = t.columns[i]!, x = r.cells[i];
  if (x?.text) return !DATE.test(x.text) ? x.text : x.text.includes("T") ? moment(x.text, zone, true) : day(x.text);
  if (typeof x?.value !== "number") return x?.ref ? NOT_REPORTED : x?.data_class === "UNAVAILABLE" ? NOT_AVAILABLE : NOTHING;
  return (c.kind === "change" ? delta : num)(x.value, unitOf(t, i, r), digitsOf(t, i));
}

/** Letters in the longer line of a heading that is broken in the best place. */
function headingRoom(label: string, unit?: string | null): number {
  const words = [...label.split(" "), ...(unit ? [unit] : [])];
  return Math.min(...words.map((_, i) => Math.max(words.slice(0, i + 1).join(" ").length, words.slice(i + 1).join(" ").length)));
}

/** Columns for the shared table, each as wide as its longest text. `open` says what a click on the name of a row does, if anything. */
export function columnsOf(answer: Answer, t: Table, open: (r: Row) => (() => void) | null, zone?: string): Column<Row>[] {
  return t.columns.map((c, i): Column<Row> => {
    const figure = c.kind === "number" || c.kind === "change", unit = says(c.label, c.unit) ? undefined : (c.unit ?? undefined), longest = Math.max(1, ...t.rows.map((r) => cellText(t, i, r, zone).length));
    return {
      id: c.id, header: c.label, unit, align: figure ? undefined : "left", change: c.kind === "change", digits: figure ? digitsOf(t, i) : undefined,
      width: Math.ceil(Math.max(longest, headingRoom(c.label, unit)) * LETTER + SPACE + (i ? 0 : 4)), grow: 1,
      value: (r) => r.cells[i]?.value ?? r.cells[i]?.text ?? null, text: (r) => cellText(t, i, r, zone),
      lineage: (r) => traceCell(answer, r.cells[i], r.source ?? t.source, [cellText(t, 0, r, zone), c.label].join(", "), unitOf(t, i, r)),
      tip: (r) => { const text = cellText(t, i, r, zone); return text === NOTHING ? "There is no figure for this row." : text === NOT_REPORTED ? "EIA did not report a value for this period." : undefined; },
      ...(i === 0 && { onOpen: (r: Row) => open(r)?.(), canOpen: (r: Row) => open(r) !== null }),
    };
  });
}

/** Bars that stand inside the table, beside the figures they draw. */
export interface Bars {
  column: number;
  /** The column that a mark on each bar shows, such as the average. */
  mark: number | null;
  /** What the bar and the mark are, in the words of the chart. */
  names: string[];
  /** What the chart had to say under it. */
  note: string | null;
  /** The scale. It always holds zero. */
  low: number;
  high: number;
  /** The sign matters: teal above zero, red below. */
  diverging: boolean;
}

const near = (a: number | null | undefined, b: number | null | undefined) => (typeof a === "number" && typeof b === "number" ? Math.abs(a - b) <= 1e-6 * Math.max(1, Math.abs(a)) : (a ?? null) === (b ?? null));

const isTotal = (r: Row) => /^(total|all)\b/i.test(r.cells[0]?.text ?? "");

/** The columns that a bar chart draws, or null if it shows more than the table does. */
function barsIn(t: Table, c: Extract<Chart, { kind: "bars" }>): Bars | null {
  if (c.stacked || c.freq || c.series.length > 2 || !c.categories.length || isWordy(t)) return null;
  const rows = c.categories.map((name) => t.rows.find((r) => r.cells[0]?.text === name));
  const at = c.series.map((s) => t.columns.findIndex((_, i) => i > 0 && s.values.some((v) => typeof v === "number") && rows.every((r, k) => r && near(r.cells[i]?.value, s.values[k]))));
  if (at.some((i) => i < 0)) return null;
  // The chart may leave out the last rows. They get bars too, but a total would make all the others look like nothing.
  const all = at.flatMap((i) => t.rows.filter((r) => rows.includes(r) || !isTotal(r)).flatMap((r) => r.cells[i]?.value ?? []));
  return { column: at[0]!, mark: at[1] ?? null, names: c.series.map((s) => s.name), note: c.note ?? null, low: Math.min(0, ...all), high: Math.max(0, ...all), diverging: c.diverging };
}

/** A bar chart that only draws columns of the table would say the same twice. Its bars go into the table, and `charts` are the others. */
export function foldBars(t: Table | null, charts: Chart[]): { bars: Bars | null; charts: Chart[] } {
  for (const c of charts) {
    const bars = t && c.kind === "bars" ? barsIn(t, c) : null;
    if (bars) return { bars, charts: charts.filter((x) => x !== c) };
  }
  return { bars: null, charts };
}

/** Where a value stands on the scale of the bars, from 0 to 1. */
export const onScale = ({ low, high }: Bars, value: number) => (value - low) / (high - low || 1);

/** The column with room for the bars. They take most of the spare width, but not so much that a figure stands far from its neighbours. */
export const withBars = (c: Column<Row>, cell: Column<Row>["cell"]): Column<Row> => ({ ...c, width: c.width + BAR, grow: 5, cell });

/** The line under a table: its own note, that of the chart it took in, and what bar and mark mean if there are both. */
export const noteOf = (t: Table, bars: Bars | null) => [t.note, bars?.note !== t.note && bars?.note, bars?.mark != null && `Bar: ${bars.names[0]}. Mark: ${bars.names[1]}.`].filter(Boolean).join(" ") || undefined;

const sum = (all: number[]) => all.reduce((a, b) => a + b, 0);
/** The width that a heading needs on one line. */
const oneLine = (c: Column<Row>) => Math.max(c.width, Math.ceil((c.header.length + (c.unit ? c.unit.length + 1 : 0)) * LETTER + SPACE));

/**
 * Columns for a panel of this width. Headings stay on one line if all of them fit. Otherwise they take two, and what is
 * still missing comes from the longest names, down to one common width, so that short names and figures stay whole.
 */
export function fit(columns: Column<Row>[], room: number): { columns: Column<Row>[]; tall: boolean } {
  const single = columns.map(oneLine), set = (widths: number[]) => columns.map((c, i) => ({ ...c, width: widths[i]! }));
  if (sum(single) <= room) return { columns: set(single), tall: false };
  const least = Math.floor(SHORT * LETTER + SPACE), gives = columns.map((c) => c.align === "left" && c.width > least), names = columns.filter((_, i) => gives[i]).map((c) => c.width).sort((a, b) => a - b);
  let left = room - sum(columns.filter((_, i) => !gives[i]).map((c) => c.width)), most = Infinity;
  for (const [i, width] of names.entries()) {
    const share = left / (names.length - i);
    if (width > share) { most = Math.max(least, Math.floor(share)); break; }
    left -= width;
  }
  return { columns: set(columns.map((c, i) => (gives[i] ? Math.min(c.width, most) : c.width))), tall: true };
}

/** A table or a chart: the least width in which it can be read, and its natural height. */
export interface Item {
  width: number;
  /** Null is a chart that uses whatever height it gets. */
  height: number | null;
  /** The height is a guess, because the text wraps. */
  wraps?: boolean;
  /** This much higher where it shares a row, because the headings then take two lines. */
  beside?: number;
  /** It may use more than its natural height, up to a point. Rows of a table never do. */
  spreads?: boolean;
}
/** Bars this much further apart than usual still read as one chart. */
export const SPREAD = 1.7;

/** Names this long do not fit side by side under upright bars, so those bars lie down. */
export const isList = (c: Extract<Chart, { kind: "bars" }>) => c.horizontal || (!c.freq && c.categories.some((x) => x.length > 16));
/** Height of a chart with a bar, or a few, for each name. Three bars on a whole screen say nothing more than three bars in a corner. */
const barHeight = (c: Extract<Chart, { kind: "bars" }>) => 28 + 46 + (c.stacked || c.series.length < 2 ? 25 : 34) * c.categories.length + (c.series.length > 1 ? 22 : 0) + (c.note ? 22 : 0);
export const chartItem = (c: Chart): Item => (c.kind === "bars" && isList(c)
  ? { width: 380 + Math.max(0, ...c.categories.map((x) => (x.length - 24) * LETTER)), height: barHeight(c), spreads: true } : { width: 380, height: null });
/** Every column at its own width and every row in sight, with the panel around it. `room` is the width of a whole row of panels. */
export function tableItem(columns: Column<Row>[], t: Table, note: string | undefined, room: number): Item {
  if (isWordy(t)) return { width: 620, height: 60 + 34 * t.rows.length, wraps: true };
  const tall = fit(columns, room).tall, wide = columns.map((c) => (c.align === "left" ? Math.min(c.width, NAME * LETTER + SPACE) : c.width));
  return { width: sum(wide) + 12, height: 28 + (tall ? 39 : 25) + 24 * t.rows.length + (note ? 22 : 0) + 6, beside: tall ? 0 : 14 };
}

/** A chart needs this height to be read, and takes more where the screen scrolls anyway. A longer table than this scrolls if that makes everything fit, unless it needs only a little more. */
const CHART = 176, ROOMY = 250, LONG = 250, LITTLE = 120;
/** What an answer rests on is worth reading from this height. */
const BESIDE = 190;
/** Fine steps for the widths, so that panels in one row can have any share. */
const STEPS = 24;

export interface Plan {
  /** Heights of the rows, as CSS grid tracks. */
  rows: string;
  /** Row and columns of each item, in the order they were given. */
  places: { gridRow: number; gridColumn: string }[];
  /** The height that all of it needs, as a CSS length. */
  height: string;
  /** Whether everything is in sight without scrolling. */
  fits: boolean;
  /** The same height in pixels, with room for every chart to be read with ease. */
  ease: number;
  /** Row that is left empty at the bottom, if no chart takes the rest. */
  rest: number | null;
  /** Width of the first item in pixels. */
  first: number;
}

/** Fill rows from left to right. An item starts a new row if the last one is full, or if `match` says that the two do not go together. */
function pack(room: number, items: Item[], match: (a: Item, b: Item) => boolean): Item[][] {
  const rows: Item[][] = [];
  for (const item of items) {
    const row = rows.at(-1);
    if (row && match(row.at(-1)!, item) && sum(row.map((x) => x.width)) + item.width <= room) row.push(item);
    else rows.push([item]);
  }
  return rows;
}
/** The natural height of one item in its row. */
const tallness = (x: Item, row: Item[]) => (x.height === null ? null : x.height + (row.length > 1 ? (x.beside ?? 0) : 0));
const lowest = (row: Item[]) => Math.max(...row.map((x) => Math.min(tallness(x, row) ?? CHART, LONG)));
const total = (rows: Item[][]) => sum(rows.map((r) => lowest(r) + 1)) - 1;

/**
 * Where the table and the charts go. Things with a natural height share a row, and a chart that can use more height gets a
 * row of its own. If that is too much for the room, everything that fits next to its neighbour goes there. If even that is
 * too much, the screen scrolls, and then each thing takes the height it wants.
 */
export function arrange(room: { width: number; height: number }, items: Item[]): Plan {
  const calm = pack(room.width, items, (a, b) => (a.height === null) === (b.height === null)), dense = pack(room.width, items, () => true), rows = total(calm) <= room.height || total(dense) >= total(calm) ? calm : dense;
  const fits = total(rows) <= room.height, flexible = rows.some((r) => r.some((x) => x.height === null));
  let spare = room.height - total(rows);
  const tracks = rows.map((r, i) => {
    const natural = r.some((x) => x.height === null) ? null : Math.max(...r.map((x) => tallness(x, r)!)), wraps = r.some((x) => x.wraps), most = wraps ? "max-content" : null;
    if (!fits) return most ?? `${natural ?? Math.max(ROOMY, ...r.map((x) => tallness(x, r) ?? 0))}px`;
    if (wraps && natural !== null && natural <= LONG) return "max-content";          // a few sentences are never cut
    // Without a chart that takes the rest, bars in the last row may stand further apart. A table ends below its last line.
    const spread = !flexible && i === rows.length - 1 && r.every((x) => x.spreads), more = natural === null ? 0 : natural - lowest(r), least = lowest(r) + (more <= Math.min(LITTLE, spare) ? more : 0);
    spare -= least - lowest(r);
    return `minmax(${least}px, ${natural === null ? "1fr" : (most ?? `${spread ? Math.round(SPREAD * natural) : natural}px`)})`;
  });
  const places = rows.flatMap((r, i) => {
    const all = sum(r.map((x) => x.width));
    let from = 1;
    return r.map((x, k) => { const span = k === r.length - 1 ? STEPS + 1 - from : Math.round((STEPS * x.width) / all), gridColumn = `${from} / span ${span}`; from += span; return { gridRow: i + 1, gridColumn }; });
  });
  const ease = sum(rows.map((r) => Math.max(lowest(r), ...r.map((x) => tallness(x, r) ?? ROOMY)) + 1)) - 1, rest = fits && flexible ? null : rows.length + 1, first = (room.width * Number(places[0]?.gridColumn.split(" ").at(-1) ?? STEPS)) / STEPS;
  return { rows: [...tracks, ...(rest ? ["minmax(0, 1fr)"] : [])].join(" "), places, height: fits ? `${Math.max(0, total(rows) + (rest ? 1 : 0))}px` : "max-content", fits, ease, rest, first };
}

/**
 * Height of the row in which the words stand beside what they rest on. It is that of the words. What they rest on may be
 * longer, and then it gets the height that the table and charts can spare, so that it does not scroll while they have too much.
 */
export function shared(room: { width: number; height: number }, words: number, basis: number, items: Item[]): number {
  const least = Math.max(words, Math.min(basis, BESIDE)), below = room.height - least - 1, plan = arrange({ width: room.width, height: below }, items);
  return Math.max(least, Math.min(basis, plan.fits ? least + Math.floor(below - plan.ease) : 1.4 * BESIDE));
}

/** A long title in two parts. The first says what it is and stays whole. The second gives way when there is no room. */
export function titleOf(title: string): [name: string, more: string | undefined] {
  const at = title.search(/, (?!and |[A-Z]{2}\b)/);
  return at < 0 ? [atStart(title), undefined] : [atStart(title.slice(0, at)), title.slice(at + 2)];
}
