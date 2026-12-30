import { memo, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent, type ReactNode, type RefObject } from "react";
import { useApp } from "@/app/store";
import { cx } from "./cx";
import type { PanelData } from "./csv";
import { signClass, type DataClass } from "./figures";
import { delta, NOT_AVAILABLE, NOT_REPORTED, num } from "./format";
import { Icon } from "./icons";
import { usePanelData } from "./panelData";
import { flatten, HEADER, headings, layoutColumns, locate, mark, sortRows, startsOf, type Cell, type Children, type Column, type Layout, type Line, type Mark, type Sort } from "./table";
import { useSize } from "./useSize";
import s from "./DataTable.module.css";

export type { Children, Column, Lineage, Sort, Tone } from "./table";

const ROW = 24;
/** The header with `wrapHead`. */
const TALL = 38;
/** Above this many rows only the visible ones are drawn. */
const WINDOW_FROM = 150;

export interface DataTableProps<T> {
  /** Read aloud, and used as the name of the table in a CSV file. */
  label: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  childrenOf?: (row: T) => Children<T>;
  /** Give both to control which rows are open. Otherwise the table looks after it. */
  open?: ReadonlySet<string>;
  onOpenChange?: (open: Set<string>) => void;
  sortable?: boolean;
  sort?: Sort;
  selected?: string | null;
  /** One chosen cell, by the key of its row and the id of its column. For tables in which a cell is the subject, not a row. */
  selectedCell?: { row: string; column: string } | null;
  /** Scroll to the selected row when a link or another panel selects one that is out of sight. */
  follow?: boolean;
  /** Called when a row is clicked anywhere. */
  onSelect?: (row: T) => void;
  onHover?: (row: T | null) => void;
  /** Key of a row that the reader points at in another place, such as on the map. It looks like a row under the pointer. */
  pointed?: string | null;
  /** Rows that belong together, such as the prices of one product. The name stands once, in front of the first row of each run, and a rule divides the runs. */
  sectionOf?: (row: T) => string;
  /** "total" is bold with a rule above it. */
  weight?: (row: T) => "total" | "quiet" | undefined;
  /** Tooltip for the first column. */
  rowTip?: (row: T) => string | undefined;
  empty?: ReactNode;
  /** Start scrolled to the newest columns on the right. */
  startRight?: boolean;
  /** What the figures of a row are, where the rows differ. The CSV file gets a column that says it. */
  classOf?: (row: T) => DataClass | null | undefined;
  /** False when the screen offers its own export of the same table. */
  exportable?: boolean;
  /** The columns of the CSV file, for a table that shows fewer of them when it is narrow. */
  fileColumns?: Column<T>[];
  /** Long headings take two lines, so that columns can be as narrow as their figures. */
  wrapHead?: boolean;
}

/**
 * A dense table. The header and first column stay in place, any figure can open its lineage, and
 * the arrow keys move a cursor from cell to cell. Row height is fixed, which is what lets it draw
 * only the visible part of a table with thousands of rows.
 */
export function DataTable<T>(props: DataTableProps<T>) {
  const { label, columns, rows, rowKey, childrenOf, sortable, selected, selectedCell, follow, onSelect, onHover, pointed, sectionOf, weight, rowTip, empty = "Nothing to show.", startRight, classOf, exportable = true, fileColumns = columns, wrapHead } = props;
  const [ownOpen, setOwnOpen] = useState<ReadonlySet<string>>(new Set());
  const open = props.open ?? ownOpen, setOpen = props.onOpenChange ?? setOwnOpen;
  const [sort, setSort] = useState<Sort | null>(props.sort ?? null);
  const [marked, setMarked] = useState<Mark | null>(null);
  const [showCursor, setShowCursor] = useState(false);
  const [measure, size] = useSize<HTMLDivElement>();
  const scroller = useRef<HTMLDivElement>(null);
  const attach = useCallback((el: HTMLDivElement | null) => { scroller.current = el; return measure(el); }, [measure]);
  const id = useId();

  const layout = useMemo(() => layoutColumns(columns, size.width, startRight), [columns, size.width, startRight]);
  const groups = useMemo(() => (columns.some((c) => c.group) ? headings(columns) : null), [columns]);
  const lines = useMemo(() => flatten(rows, rowKey, open, childrenOf, (r) => sortRows(r, sort, columns)), [rows, rowKey, open, childrenOf, sort, columns]);
  const sections = useMemo(() => (sectionOf ? startsOf(lines, sectionOf) : null), [lines, sectionOf]);
  const cursor = useMemo(() => marked && locate(marked, { lines, columns }), [marked, lines, columns]), setCursor = (cell: Cell) => setMarked(mark(cell, { lines, columns }));
  const [from, to] = useVisible(scroller, lines.length, size.height);
  const headHeight = (wrapHead ? TALL : ROW) + (groups ? 21 : 0);

  const data = useMemo<PanelData | null>(() => { const kept = fileColumns.filter((c) => !c.picture); return exportable ? { name: label, columns: exportColumns(kept, rows, sectionOf, classOf), rows: () => exportRows(kept, lines, sectionOf, classOf) } : null; }, [exportable, label, fileColumns, rows, lines, sectionOf, classOf]);
  usePanelData(data, "table");

  // Keep the newest columns in view when the table gets its size or another one, and when columns are added. A cell that the reader chose comes first,
  // then the column of the date on screen: on a phone the averages at the right end leave no room for it.
  useLayoutEffect(() => {
    if (!startRight || !scroller.current) return;
    scroller.current.scrollLeft = scroller.current.scrollWidth;
    const now = columns.findIndex((c) => c.selected);
    if (cursor) reveal(cursor, true);
    else if (now > 0) reveal({ row: 0, col: now }, true);
  }, [startRight, layout.total, size.width, columns.length]);
  // A side panel takes room from the table. The cell that opened it stays in view.
  const before = useRef(0);
  useLayoutEffect(() => { if (cursor && size.width < before.current) reveal(cursor, true); before.current = size.width; }, [size.width]);

  const toggle = useCallback((key: string) => { const next = new Set(open); if (!next.delete(key)) next.add(key); setOpen(next); }, [open, setOpen]);
  const sortBy = (c: Column<T>) => {
    if (!sortable || c.picture) return;
    const words = c.align === "left";
    setSort((old) => (old?.column !== c.id ? { column: c.id, descending: !words } : old.descending !== words ? { column: c.id, descending: words } : null));
  };
  const act = (cell: Cell) => {
    const column = columns[cell.col], line = lines[cell.row];
    if (!column) return;
    if (cell.row === HEADER) return sortBy(column);
    if (line?.kind !== "row") return;
    if (!column.apart) onSelect?.(line.row);
    if (cell.col === 0) { if (!onSelect) { if (opensRow(column, line.row)) column.onOpen!(line.row); else if (line.expandable) toggle(line.key); } return; }
    const source = column.lineage?.(line.row);
    if (typeof source === "string") useApp.getState().explain(source);
    else if (source) useApp.getState().explainCalculation(source());
    else if (opensRow(column, line.row)) column.onOpen!(line.row);
  };

  const reveal = (cell: Cell, sideways = false) => {
    const el = scroller.current;
    if (!el) return;
    if (cell.row !== HEADER && !sideways) {
      const top = cell.row * ROW, room = el.clientHeight - headHeight;
      if (top < el.scrollTop) el.scrollTop = top;
      else if (top + ROW > el.scrollTop + room) el.scrollTop = top + ROW - room;
    }
    if (cell.col === 0 || layout.right[cell.col] !== null) return;
    const start = layout.widths.slice(0, cell.col).reduce((a, b) => a + b, 0), pinned = layout.widths.reduce((n, w, i) => n + (layout.right[i] !== null ? w : 0), 0);
    const left = start - layout.widths[0]!, right = start + layout.widths[cell.col]! - (el.clientWidth - pinned);
    if (left < el.scrollLeft) el.scrollLeft = left;
    else if (right > el.scrollLeft) el.scrollLeft = right;
  };
  const shown = useRef<[string, T[]] | null>(null);
  useLayoutEffect(() => {
    if (!follow || !selected || !size.height || (shown.current?.[0] === selected && shown.current[1] === rows)) return;
    const row = lines.findIndex((l) => l.kind === "row" && l.key === selected);
    if (row >= 0) { shown.current = [selected, rows]; reveal({ row, col: 0 }); }
  });
  const key = (e: KeyboardEvent) => {
    if (e.altKey || e.metaKey || (e.target as Element).matches("input")) return;        // a box to type in keeps its own keys
    const at = cursor ?? { row: 0, col: 0 }, last = { row: lines.length - 1, col: columns.length - 1 }, page = Math.max(1, Math.floor(size.height / ROW) - 2);
    const line = at.row === HEADER ? undefined : lines[at.row];
    let next: Cell | null = null;
    switch (e.key) {
      case "ArrowDown": next = { ...at, row: at.row + 1 }; break;
      case "ArrowUp": next = { ...at, row: at.row - 1 }; break;
      case "ArrowRight":
        if (at.col === 0 && line?.kind === "row" && line.expandable && !line.open) { toggle(line.key); e.preventDefault(); setShowCursor(true); return; }
        next = { ...at, col: at.col + 1 }; break;
      case "ArrowLeft":
        if (at.col === 0 && line?.kind === "row" && line.open) { toggle(line.key); e.preventDefault(); setShowCursor(true); return; }
        next = { ...at, col: at.col - 1 }; break;
      case "PageDown": next = { ...at, row: at.row + page }; break;
      case "PageUp": next = { ...at, row: at.row - page }; break;
      case "Home": next = e.ctrlKey ? { row: 0, col: 0 } : { ...at, col: 0 }; break;
      case "End": next = e.ctrlKey ? last : { ...at, col: last.col }; break;
      case "Enter": case " ": e.preventDefault(); act(at); return;
      default: return;
    }
    if (e.ctrlKey && !["Home", "End"].includes(e.key)) return;
    e.preventDefault();
    next = { row: Math.max(sortable ? HEADER : 0, Math.min(last.row, next.row)), col: Math.max(0, Math.min(last.col, next.col)) };
    setCursor(next);
    setShowCursor(true);
    reveal(next);
  };

  const find = (e: MouseEvent): Cell | null => {
    const cell = (e.target as Element).closest<HTMLTableCellElement>("[data-col]"), row = cell?.closest<HTMLElement>("[data-row]");
    return cell && row ? { row: Number(row.dataset.row), col: Number(cell.dataset.col) } : null;
  };
  const click = (e: MouseEvent) => {
    const cell = find(e);
    if (!cell) return;
    setCursor(cell);
    setShowCursor(false);
    const line = lines[cell.row];
    if ((e.target as Element).closest("[data-toggle]") && line?.kind === "row") return toggle(line.key);
    act(cell);
  };
  const hover = onHover && ((e: MouseEvent) => {
    const row = (e.target as Element).closest<HTMLElement>("tbody [data-row]"), line = row ? lines[Number(row.dataset.row)] : undefined;
    onHover(line?.kind === "row" ? line.row : null);
  });

  const active = showCursor ? cursor : null, cursorId = `${id}-cursor`, chosen = selectedCell ? columns.findIndex((c) => c.id === selectedCell.column) : -1;
  return (
    <div ref={attach} className={s.scroller} style={{ scrollPaddingLeft: layout.widths[0] }}>
      <table role={childrenOf ? "treegrid" : "grid"} aria-label={label} aria-rowcount={lines.length + 1} aria-colcount={columns.length} tabIndex={0} aria-activedescendant={active ? cursorId : undefined}
        className={cx(s.table, wrapHead && s.tall)} style={{ width: layout.total, ...(sections && { "--section": `${Math.max(...sections.map((x) => x?.length ?? 0)) * 6 + 8}px` }) } as CSSProperties} onClick={click} onKeyDown={key} onPointerOver={hover} onPointerLeave={hover && (() => onHover?.(null))}
        onFocus={(e) => { if (e.target === e.currentTarget && e.target.matches(":focus-visible")) { if (!cursor) setCursor({ row: 0, col: 0 }); setShowCursor(true); } }} onBlur={() => setShowCursor(false)}>
        <colgroup>{layout.widths.map((w, i) => <col key={columns[i]!.id} style={{ width: w }} />)}</colgroup>
        <thead>
          {groups && (
            <tr className={s.headings}>
              {groups.map((g) => {
                const last = g.start + g.span - 1, right = layout.right[last] ?? null, pinned = right !== null && layout.right[g.start] !== null;
                return (
                  <th key={g.start} colSpan={g.span} scope="colgroup" className={cx(g.start === 0 && s.frozen, pinned && s.pinned, g.start > 0 && s.edge)} style={pinned ? { right } : undefined}>
                    <span style={{ left: layout.widths[0]! + 8 }} data-tip-cut={g.label}>{g.label}</span>
                  </th>
                );
              })}
            </tr>
          )}
          <tr data-row={HEADER}>
            {columns.map((c, i) => {
              const right = layout.right[i] ?? null, on = sort?.column === c.id;
              return (
                <th key={c.id} scope="col" data-col={i} data-tip={c.about} aria-sort={on ? (sort.descending ? "descending" : "ascending") : undefined} id={active?.row === HEADER && active.col === i ? cursorId : undefined}
                  className={cx((i === 0 || c.align === "left") && s.left, i === 0 && s.frozen, right !== null && s.pinned, starts(columns, i) && s.divide, sortable && !c.picture && s.sortable, c.strong && s.current, c.selected && s.picked, active?.row === HEADER && active.col === i && s.cursor)}
                  style={right === null ? undefined : { right }}>
                  {c.head ?? <>{c.header}{typeof c.unit === "string" && !c.hideUnit && <span className={s.unit}>{c.unit}</span>}</>}{on && <span className={cx(s.sort, !sort.descending && s.up)} />}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {from > 0 && <tr aria-hidden="true"><td colSpan={columns.length} style={{ height: from * ROW, padding: 0 }} /></tr>}
          {lines.slice(from, to).map((line, i) => (
            <TableRow key={line.key} line={line as Line<unknown>} index={from + i} columns={columns as Column<unknown>[]} layout={layout} tree={!!childrenOf} cursorId={cursorId} cursor={active?.row === from + i ? active.col : null}
              section={sections ? (sections[from + i] ?? "") : undefined} ends={!!sections?.[from + i + 1]}
              selected={onSelect ? line.key === selected : undefined} pointed={pointed !== null && line.key === pointed} chosen={selectedCell && line.key === selectedCell.row ? chosen : -1} weight={line.kind === "row" ? weight?.(line.row) : undefined} tip={line.kind === "row" ? rowTip?.(line.row) : undefined} />
          ))}
          {to < lines.length && <tr aria-hidden="true"><td colSpan={columns.length} style={{ height: (lines.length - to) * ROW, padding: 0 }} /></tr>}
        </tbody>
      </table>
      {!lines.length && <div className={s.empty}>{empty}</div>}
    </div>
  );
}

const opensRow = <T,>(c: Column<T>, row: T) => !!c.onOpen && (c.canOpen?.(row) ?? true);
const digitsOf = <T,>(c: Column<T>, row: T) => (typeof c.digits === "function" ? c.digits(row) : c.digits);

/** A rule goes in front of the first column of each group, and in front of the pinned columns. */
const starts = (columns: Column<never>[] | Column<unknown>[], i: number) => i > 1 && (columns[i]!.group ?? "") !== (columns[i - 1]!.group ?? "") && !!columns[i]!.pin;

interface RowProps {
  line: Line<unknown>; index: number; columns: Column<unknown>[]; layout: Layout; /** Some rows open, so every name leaves room for the arrow. */ tree: boolean; cursor: number | null; cursorId: string; selected?: boolean; pointed: boolean; /** The column of the chosen cell, or -1. */ chosen: number; weight?: "total" | "quiet"; tip?: string;
  /** Name of the section that starts here, "" inside one, and undefined in a table without sections. */
  section?: string; /** The next row starts another section. */ ends: boolean;
}

const TableRow = memo(function TableRow({ line, index, columns, layout, tree, cursor, cursorId, selected, pointed, chosen, weight, tip, section, ends }: RowProps) {
  const pad = { paddingLeft: 10 + line.depth * 16 };
  if (line.kind === "note") {
    return <tr data-row={index} aria-rowindex={index + 2}><td data-col={0} colSpan={columns.length} className={cx(s.left, s.note)} style={pad}><span className={s.first}><span className={s.noToggle} />{line.text ?? "Loading…"}</span></td></tr>;
  }
  const { row } = line;
  return (
    <tr data-row={index} aria-rowindex={index + 2} aria-selected={selected} aria-level={line.depth + 1} data-pointed={pointed || undefined} aria-expanded={line.expandable ? line.open : undefined}
      className={cx(weight === "total" && s.total, line.depth > 0 && s.child, weight === "quiet" && s.quietRow, ends && s.ends)}>
      {columns.map((c, i) => {
        const right = layout.right[i] ?? null, here = cursor === i;
        const place = cx(i === 0 && s.frozen, right !== null && s.pinned, starts(columns, i) && s.divide, here && s.cursor);
        if (i === 0) {
          const isLink = selected === undefined && opensRow(c, row), first = c.value(row), name = c.text ? c.text(row) : typeof first === "number" ? num(first, typeof c.unit === "string" ? c.unit : "", digitsOf(c, row)) : (first ?? "");
          return (
            <th key={c.id} scope="row" data-col={0} data-tip={tip} id={here ? cursorId : undefined} className={cx(s.left, place, (selected !== undefined || isLink || line.expandable) && s.selectable, isLink && s.opens)} style={pad}>
              <span className={s.first}>
                {section !== undefined && <span className={s.section}>{section}</span>}
                {line.expandable ? <span data-toggle className={s.toggle} role="img" aria-label={line.open ? "Close" : "Open"} aria-expanded={line.open}><Icon name="right" size={12} /></span> : tree && <span className={s.noToggle} />}
                {c.cell ? c.cell(row) : <span className={s.name} data-tip-cut={name}>{name}</span>}
              </span>
            </th>
          );
        }
        const raw = c.value(row), unit = typeof c.unit === "function" ? c.unit(row) : (c.unit ?? ""), digits = digitsOf(c, row);
        const text = c.cell ? null : c.text ? c.text(row) : typeof raw === "string" ? raw : (c.change ? delta : num)(raw, unit, digits);
        const absent = text === NOT_REPORTED || text === NOT_AVAILABLE, opens = !!c.lineage?.(row) || opensRow(c, row), tone = c.tone?.(row);
        return (
          <td key={c.id} data-col={i} data-tip={c.tip?.(row)} data-tip-cut={c.align === "left" ? (text ?? undefined) : undefined} id={here ? cursorId : undefined} aria-selected={chosen === i || undefined} style={right === null ? undefined : { right }}
            className={cx(c.align === "left" && s.left, place, chosen === i && s.chosen, opens && s.opens, c.quiet && s.quietCol, absent && s.missing, c.strong && s.strongCol, tone && s[tone], c.flag?.(row) && s.flag, c.change && typeof raw === "number" && signClass(raw, unit, digits))}>
            {c.cell ? c.cell(row) : <span className={s.figure}>{text}</span>}
          </td>
        );
      })}
    </tr>
  );
});

/** First and last row to draw. Short tables are drawn whole. */
function useVisible(scroller: RefObject<HTMLDivElement | null>, count: number, height: number): [number, number] {
  const [first, setFirst] = useState(0), whole = count <= WINDOW_FROM;
  useEffect(() => {
    const el = scroller.current;
    if (whole || !el) return;
    const read = () => setFirst(Math.max(0, Math.floor(el.scrollTop / ROW / 10) * 10 - 10));      // move in steps of ten rows
    read();
    el.addEventListener("scroll", read, { passive: true });
    return () => el.removeEventListener("scroll", read);
  }, [scroller, whole]);
  if (whole) return [0, count];
  const start = Math.min(first, Math.max(0, count - 1));
  return [start, Math.min(count, start + Math.ceil(height / ROW) + 30)];
}

/** Units that change from row to row get a column of their own in the file, and so do sections. A table that shows the unit in a column already needs no second one. */
const unitOf = <T,>(columns: Column<T>[]) => (columns.some((c) => c.header === "Unit") ? undefined : columns.find((c) => typeof c.unit === "function")?.unit as ((row: T) => string) | undefined);
function exportColumns<T>(columns: Column<T>[], rows: T[], sectionOf?: (row: T) => string, classOf?: DataTableProps<T>["classOf"]) {
  const [first, ...rest] = columns.map((c) => ({ label: [c.group, c.header].filter(Boolean).join(" "), unit: typeof c.unit === "string" ? c.unit : undefined, data_class: c.data_class }));
  return first ? [...(sectionOf ? [{ label: "Group" }] : []), first, ...(unitOf(columns) && rows.length ? [{ label: "Unit" }] : []), ...(classOf ? [{ label: "Data class" }] : []), ...rest] : [];
}
function exportRows<T>(columns: Column<T>[], lines: Line<T>[], sectionOf?: (row: T) => string, classOf?: DataTableProps<T>["classOf"]) {
  const unit = unitOf(columns), name = columns[0];
  return lines.flatMap((l) => {
    if (l.kind !== "row" || !name) return [];
    const title = String(name.value(l.row) ?? "");
    return [[...(sectionOf ? [sectionOf(l.parent ?? l.row)] : []), l.parent ? `${String(name.value(l.parent))}: ${title}` : title, ...(unit ? [unit(l.row)] : []), ...(classOf ? [classOf(l.row)?.toLowerCase()] : []), ...columns.slice(1).map((c) => c.value(l.row))]];
  });
}
