import { useContext, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { useEscape, useShortcut } from "@/app/keys";
import { IconButton } from "./controls";
import { columnStyles, fileName, saveCsv, toCsv, type DataCell, type PanelData } from "./csv";
import { cx } from "./cx";
import { DataTable, type Column } from "./DataTable";
import { toast } from "./Dialog";
import { ClassTag, type TagClass } from "./figures";
import { num, period } from "./format";
import { PanelContext, type DataKind, type PanelRegistry } from "./panelData";
import { ScreenContext } from "./screen";
import s from "./Panel.module.css";

interface Entry { kind: DataKind; data: PanelData }

interface PanelProps {
  title: string;
  unit?: string;
  classes?: TagClass | TagClass[];
  /** A few quiet words after the title, such as "Sep 2026". */
  note?: ReactNode;
  /** Controls that belong to this panel. */
  tools?: ReactNode;
  /** Who published the data. It appears in the footer and in the CSV file. */
  source?: string;
  /** The date the data describes, already formatted. */
  date?: string;
  footer?: ReactNode;
  /** Leave the footer out where the panel beside it names the same source and date. The CSV file still names both. */
  hideFooter?: boolean;
  /** Name of the CSV file, and its first line, when the title does not say what the panel is about, such as "Time of year". */
  file?: string;
  /** True while newer data is loading: the old data stays on screen, dimmed. */
  stale?: boolean;
  /** Space around the content, for text and forms. Charts and tables go to the edge. */
  padded?: boolean;
  /** Fit the content instead of filling the grid cell. */
  hug?: boolean;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}

let hovered: symbol | null = null;

/** The building block of every screen: a 28 px header, content, and a footer that names the source. */
export function Panel({ title, unit, classes = [], note, tools, source, date, footer, hideFooter, file, stale, padded, hug, className, style, children }: PanelProps) {
  const [entries, setEntries] = useState<ReadonlyMap<symbol, Entry>>(new Map());
  const [asTable, setAsTable] = useState(false);
  const [full, setFull] = useState(false);
  const [under, setUnder] = useState(false);          // the pointer or the focus is in this panel
  const id = useRef(Symbol()).current, screen = useContext(ScreenContext);

  const registry = useMemo<PanelRegistry>(() => ({
    add: (key, kind, data) => setEntries((old) => (old.get(key)?.data === data ? old : new Map(old).set(key, { kind, data }))),
    drop: (key) => setEntries((old) => { const next = new Map(old); return next.delete(key) ? next : old; }),
  }), []);
  const all = [...entries.values()], charts = all.filter((e) => e.kind === "chart").map((e) => e.data);
  const showTable = asTable && charts.length > 0;

  const enter = () => { hovered = id; setUnder(true); };
  const leave = () => { if (hovered === id) hovered = null; setUnder(false); };
  useShortcut("f", "Show the panel under the pointer in full screen", () => setFull((f) => !f), under || full);
  useEscape(full, () => setFull(false));

  const save = () => {
    const name = fileName(file ?? [title, typeof note === "string" ? note : ""].join(" "));
    // Among several tables each one carries its name. A single one says here what it holds, if the title does not.
    const about = all.length === 1 && all[0]!.data.name !== title ? all[0]!.data.name : "";
    saveCsv(name, toCsv(all.map((e) => e.data), [file ?? title, about, source ? `Source: ${source}` : "", date ?? ""], [classes].flat()));
    toast(`Saved ${name}`);
  };
  return (
    <section className={cx(s.panel, !hug && s.fill, full && s.full, className)} style={style} aria-label={title} data-panel
      onPointerEnter={enter} onPointerLeave={leave} onFocus={enter} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) leave(); }}>
      {/* When the panel is narrow, its own controls move to a second line and the title stays whole. */}
      <header className={s.head} style={{ "--actions": `${(1 + Number(all.length > 0) + Number(charts.length > 0)) * 22}px` } as CSSProperties}>
        <div className={s.what}>
          <h2 className={s.title} data-tip-cut={title}>{title}</h2>
          {[classes].flat().map((c) => <ClassTag key={c} of={c} />)}
          {unit && <span className={s.unit}>{unit}</span>}
          <span className={s.note}>{note && <span data-tip-cut={typeof note === "string" ? note : undefined}>{note}</span>}</span>
          {/* Full screen hides the title of the screen, and a chart without its product and region could be about anything. */}
          {full && screen && <span className={s.around}>{screen.subtitle ?? screen.title}</span>}
        </div>
        {tools && <div className={s.tools}>{tools}</div>}
        <div className={s.actions}>
          {charts.length > 0 && <IconButton small icon={showTable ? "chart" : "table"} label={showTable ? "Show the chart" : "Show as a table"} aria-pressed={showTable} onClick={() => setAsTable(!asTable)} />}
          {all.length > 0 && <IconButton small icon="download" label="Export CSV" onClick={save} />}
          <IconButton small icon={full ? "shrink" : "expand"} label={full ? "Leave full screen" : "Full screen (F)"} onClick={() => setFull(!full)} />
        </div>
      </header>
      <PanelContext value={registry}>
        {/* The chart stays mounted behind its table, so switching back is instant. */}
        <div className={cx(s.body, padded && s.padded, stale && s.stale, showTable && s.hidden)}>{children}</div>
      </PanelContext>
      {showTable && <div className={cx(s.tables, charts.length > 1 && s.many)}>{charts.map((c, i) => <PlainTable key={i} data={c} unit={unit} titled={charts.length > 1} />)}</div>}
      {!hideFooter && (source || date || footer) && <footer className={s.foot}><div>{footer ?? (source && `Source: ${source}`)}</div>{date && <span>{date}</span>}</footer>}
    </section>
  );
}

/** The figures behind a chart, newest last, exactly as plotted. `unit` is the one that the header of the panel names, so the columns do not repeat it. */
function PlainTable({ data, unit, titled }: { data: PanelData; unit?: string; titled: boolean }) {
  const rows = useMemo(() => data.rows().map((cells, i) => ({ id: String(i), cells })), [data]);
  const columns = useMemo(() => {
    const styles = columnStyles(data, rows.map((r) => r.cells));
    return data.columns.map((c, i): Column<{ id: string; cells: DataCell[] }> => ({
      id: String(i), header: c.label, unit: c.unit, hideUnit: c.unit === unit, width: styles[i]!.width, grow: 1, align: i === 0 || styles[i]!.words ? "left" : undefined, value: (r) => r.cells[i],
      text: (r) => { const x = r.cells[i]; return x === undefined ? "" : typeof x !== "string" ? num(x, c.unit, styles[i]!.digits) : c.freq ? period(x, c.freq) : x; },
    }));
  }, [data, rows, unit]);
  return <>{titled && <h3>{data.name}</h3>}<DataTable label={data.name} columns={columns} rows={rows} rowKey={(r) => r.id} /></>;
}
