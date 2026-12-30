import type { ReactNode } from "react";
import type { Calculation } from "@/app/store";
import type { DataClass } from "./figures";

/** Where a cell's number came from: a reference from the API, or a function that describes a sum done in the browser. */
export type Lineage = string | (() => Calculation) | null | undefined;
/** Background for a cell that is outside its normal range. */
export type Tone = "low" | "lower" | "high" | "higher";
export type Raw = number | string | null | undefined;

export interface Column<T> {
  id: string;
  header: string;
  /** Neighbouring columns with the same group share a heading above their own. */
  group?: string;
  /** Printed once, in the header. Use a function when the unit changes from row to row. */
  unit?: string | ((row: T) => string);
  /** Leave the unit out of the header, because the panel or the group already says it. The CSV file keeps it. */
  hideUnit?: boolean;
  /** What its figures are, where the columns of a table differ, such as a forecast beside a scenario. The CSV file says it in the heading. */
  data_class?: DataClass;
  /** What the header shows instead of the name, such as the scale of a column of bars. The CSV file keeps the name. */
  head?: ReactNode;
  /** Tooltip for the header. */
  about?: string;
  width: number;
  /** Share of any spare width. If no column asks for it, the first column takes it. */
  grow?: number;
  /** Figures sit on the right, words on the left. */
  align?: "left" | "right";
  /** Keep the column in view on the right while the rest scrolls. */
  pin?: "right";
  /** The raw value. Sorting and CSV use it, and so does the text unless `text` or `cell` is given. */
  value: (row: T) => Raw;
  /** What to sort by when the value itself gives the wrong order, such as High, Medium and Low. The CSV file keeps the value. */
  rank?: (row: T) => Raw;
  /** Decimals, where the unit alone would give the wrong ones. Use a function when they change from row to row. */
  digits?: number | ((row: T) => number | undefined);
  /** Write the sign and colour it: red below zero, teal above. */
  change?: boolean;
  text?: (row: T) => string;
  cell?: (row: T) => ReactNode;
  lineage?: (row: T) => Lineage;
  /** What happens on click when there is no lineage. */
  onOpen?: (row: T) => void;
  /** False for a cell where `onOpen` has nothing to open. It then looks like plain text. */
  canOpen?: (row: T) => boolean;
  /** The cells are controls of their own, such as a mark to follow a row. A click there does not choose the row as well. */
  apart?: boolean;
  tip?: (row: T) => string | undefined;
  tone?: (row: T) => Tone | undefined;
  /** A small corner mark, for a figure that needs a second look. Explain it in `tip`. */
  flag?: (row: T) => boolean;
  /** Draw attention to a whole column, such as the current period. */
  strong?: boolean;
  /** Let a whole column step back, such as the periods before the current one, or the average that it is measured against. */
  quiet?: boolean;
  /** The column that the reader chose somewhere else, such as the period in the top bar. An amber line above its heading says so. */
  selected?: boolean;
  /** A picture without a figure of its own, such as a small line. The CSV file leaves the column out, and nobody can sort by it. */
  picture?: boolean;
}

export interface Sort { column: string; descending: boolean }

/** What is under a row: more rows, null while they load, or a sentence. Undefined means the row does not open. */
export type Children<T> = T[] | string | null | undefined;

export type Line<T> =
  | { kind: "row"; key: string; row: T; depth: number; expandable: boolean; open: boolean; parent?: T }
  | { kind: "note"; key: string; depth: number; text: string | null };

/** Sort without changing the input. Missing values go last in both directions. */
export function sortRows<T>(rows: T[], sort: Sort | null, columns: Column<T>[]): T[] {
  const column = sort && columns.find((c) => c.id === sort.column);
  if (!column) return rows;
  const way = sort.descending ? -1 : 1, absent = (x: Raw) => x === null || x === undefined || x === "" || (typeof x === "number" && Number.isNaN(x));
  return rows.map((row, i) => ({ row, i, x: (column.rank ?? column.value)(row) })).sort((a, b) => {
    if (absent(a.x) || absent(b.x)) return absent(a.x) && absent(b.x) ? a.i - b.i : absent(a.x) ? 1 : -1;
    const order = typeof a.x === "number" && typeof b.x === "number" ? a.x - b.x : String(a.x).localeCompare(String(b.x), "en", { numeric: true });
    return order * way || a.i - b.i;
  }).map((x) => x.row);
}

/** Rows as they appear on screen, with the open ones followed by what is under them. */
export function flatten<T>(rows: T[], rowKey: (row: T) => string, open: ReadonlySet<string>, childrenOf?: (row: T) => Children<T>, arrange: (rows: T[]) => T[] = (r) => r): Line<T>[] {
  const lines: Line<T>[] = [];
  const add = (list: T[], depth: number, parent?: T) => {
    for (const row of arrange(list)) {
      const key = rowKey(row), under = childrenOf?.(row), expandable = under !== undefined, isOpen = expandable && open.has(key);
      lines.push({ kind: "row", key, row, depth, expandable, open: isOpen, parent });
      if (!isOpen) continue;
      if (Array.isArray(under)) add(under, depth + 1, row);
      else lines.push({ kind: "note", key: `${key}/note`, depth: depth + 1, text: under });
    }
  };
  add(rows, 0);
  return lines;
}

export interface Cell { row: number; col: number }
/** The row number of the column headers. */
export const HEADER = -1;

/** A cell that is remembered by name, because rows open above it and columns drop out when the table gets narrower. */
export interface Mark extends Cell { line?: string; /** Its column, and every one to the right of it. */ columns: string[] }
interface Named { lines: { key: string }[]; columns: { id: string }[] }

export const mark = (cell: Cell, { lines, columns }: Named): Mark => ({ ...cell, line: lines[cell.row]?.key, columns: columns.slice(cell.col).map((c) => c.id) });

/** Where a remembered cell is now. If its column has gone, the next one to the right that is still there takes its place. */
export function locate(m: Mark, { lines, columns }: Named): Cell {
  const row = m.row === HEADER ? HEADER : lines.findIndex((l) => l.key === m.line), at = new Map(columns.map((c, i) => [c.id, i])), col = m.columns.find((id) => at.has(id));
  return { row: row >= 0 || m.row === HEADER ? row : Math.max(0, Math.min(m.row, lines.length - 1)), col: col === undefined ? Math.max(0, Math.min(m.col, columns.length - 1)) : at.get(col)! };
}

export interface Layout {
  widths: number[];
  total: number;
  /** Distance from the right edge for pinned columns, otherwise null. */
  right: (number | null)[];
}

/** A table that is narrower than this stands in the window of a phone. */
const PHONE = 480;
/**
 * Share out the width. Pinned columns are released when they would hide more than three quarters of the table.
 * If a table that starts at its right end has to scroll, the first column takes the width that no whole column
 * fills. So none is cut in half beside it.
 */
export function layoutColumns<T>(columns: Column<T>[], width: number, fromRight = false): Layout {
  const widths = columns.map((c) => c.width);
  // On a phone the names would fill the window. Half of it leaves room for a figure beside them, and the whole name is in the tooltip.
  if (width > 0 && width < PHONE && widths.length > 1) widths[0] = Math.min(widths[0]!, Math.round(width * 0.48));
  const spare = Math.max(0, width - widths.reduce((a, b) => a + b, 0));
  if (spare) {
    const share = columns.map((c) => c.grow ?? 0), all = share.reduce((a, b) => a + b, 0);
    if (!all && widths.length) widths[0]! += spare;
    else {
      share.forEach((g, i) => { widths[i]! += Math.floor((spare * g) / all); });
      const first = share.findIndex((g) => g > 0);
      widths[first]! += width - widths.reduce((a, b) => a + b, 0);
    }
  } else if (fromRight) {
    const beside = width - (widths[0] ?? 0);
    let left = beside;
    for (let i = widths.length - 1; i > 0 && widths[i]! <= left; i--) left -= widths[i]!;
    if (left > 0 && left < beside) widths[0]! += left;
  }
  const sum = widths.reduce((a, b) => a + b, 0), pinned = columns.reduce((n, c, i) => n + (i === 0 || c.pin ? c.width : 0), 0);
  let edge = 0;
  const right: (number | null)[] = columns.map(() => null);
  if (width === 0 || pinned <= width * 0.75 || sum <= width) for (let i = columns.length - 1; i > 0 && columns[i]!.pin; i--) { right[i] = edge; edge += widths[i]!; }
  return { widths, total: Math.max(width, sum), right };
}

/** The section name on the first row of each run, and undefined on the others. After sorting, the runs are new ones. */
export function startsOf<T>(lines: Line<T>[], sectionOf: (row: T) => string): (string | undefined)[] {
  let last: string | undefined;
  return lines.map((l) => {
    if (l.kind !== "row" || l.depth > 0) return undefined;
    const name = sectionOf(l.row), first = name !== last;
    last = name;
    return first ? name : undefined;
  });
}

/** Consecutive columns under the same heading. */
export function headings<T>(columns: Column<T>[]): { label: string; start: number; span: number }[] {
  const out: { label: string; start: number; span: number }[] = [];
  columns.forEach((c, i) => {
    const last = out.at(-1), label = c.group ?? "";
    if (last && last.label === label && i > 1) last.span++;
    else out.push({ label, start: i, span: 1 });
  });
  return out;
}
