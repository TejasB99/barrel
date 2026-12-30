import { useMemo, type KeyboardEvent } from "react";
import { Heatmap, LineChart, type ChartEvent } from "@/charts";
import { DataTable, day, delta, IconButton, LinkButton, num, Panel, publisher, Segmented, Select, shortDay, Sparkline, useSize, type Column, type Option } from "@/ui";
import { classesOf } from "./facts";
import { blankOf, digitsOf, headLength, isSigned, laneName, leadOf, marksOf, shortDates, spanOf, unitsOf, type Entry, type Figure, type Report, type Step, type StepTable } from "./dissect";
import s from "./autopsy.module.css";

export type View = "chart" | "table" | "timeline" | "links";
/** What a step shows until the reader chooses: the comparison with normal, the alerts and the order of things are lists. */
const FIRST: Record<string, View> = { before: "table", signals: "table", order: "timeline" };
/** Room for the names of the rows under the chart. The chart gets the same, so their dates line up. */
const GUTTER = 66, RIGHT = 16, LANE = 14;
/** A mark says how many entries it holds only where the number has room before the next mark. */
const ROOM = 17;

interface Props {
  report: Report; step: Step; figures: ReadonlyMap<string, Figure>;
  /** The figure on the chart, if the reader chose one. */
  picked: string; onPick: (id: string | null) => void;
  /** The kind of evidence, or nothing while the reader has not chosen one. */
  view: View | ""; onView: (view: View) => void;
  /** The entry of the timeline that the reader opened. */
  entry: number | null; onEntry: (n: number | null) => void;
}

/** From this width on, a table leaves room for the chart of its chosen row. */
const BESIDE = 1500;

/** What the step rests on: a figure over time with the timeline under it, or its table. A wide window shows both. */
export function Evidence(props: Props) {
  const [room, { width }] = useSize<HTMLDivElement>();
  const { report, step, figures, picked, view, onView } = props, own = useMemo(() => step.lines.flatMap((id) => figures.get(id) ?? []), [step, figures]), lead = useMemo(() => leadOf(step.finding, own), [step, own]), figure = figures.get(picked) ?? lead;
  const views = [
    ...(figure ? [{ value: "chart" as const, label: "Chart" }] : []), ...(step.tables.length ? [{ value: "table" as const, label: "Table" }] : []),
    { value: "timeline" as const, label: "Timeline" }, ...(step.id === "order" && report.pairs.length ? [{ value: "links" as const, label: "Earlier years" }] : []),
  ], has = (v: View | undefined) => views.some((x) => x.value === v);
  const shown: View = view && has(view) ? view : has(FIRST[step.id]) ? FIRST[step.id]! : views[0]!.value;
  const tools = <Segmented<View> small label="Evidence" value={shown} onChange={onView} options={views} />, date = `${day(report.dates[0]!)} to ${day(report.last_week)}`;
  if (shown === "chart" && figure) {
    return (
      <Panel title={figure.name} file={`${report.title}, ${figure.name}`} unit={figure.unit} classes={figure.data_class} note={figure.status} tools={tools} source={figure.source} date={date}>
        <div data-panes className={s.evidence}><Plot {...props} figure={figure} /><Picker {...props} own={own} lead={lead} figure={figure} /></div>
      </Panel>
    );
  }
  if (shown === "table") {
    return (
      <Panel title={step.tables[0]!.title} file={`${report.title}, ${step.title}`} unit={oneUnit(step.tables[0]!)} classes={classesOf(step.tables.flatMap((t) => t.rows.flatMap((r) => r.cells)))} tools={tools} source="EIA, worked out by BARREL" date={date}>
        <div ref={room} data-panes={step.tables.length > 1 || undefined} className={s.tables}>
          {step.tables.map((t, i) => <div key={t.title}>{i > 0 && <h3>{t.title} <span>{oneUnit(t)}</span></h3>}<StepRows {...props} table={t} beside={figure && width >= BESIDE ? figure.id : null} /></div>)}
          {figure && width >= BESIDE && <div className={s.beside}><h3>{figure.name} <span>{figure.unit}. {figure.status}.</span></h3><Plot {...props} figure={figure} /></div>}
        </div>
      </Panel>
    );
  }
  if (shown === "links") {
    return (
      <Panel title="How these figures moved together in the five years before" file={`${report.title}, lead and lag`} classes="DERIVED" tools={tools} source="EIA, worked out by BARREL" date={`Up to ${day(report.base_week)}`}
        footer="Columns count the weeks from a change in the first figure to a change in the second. A minus sign means that the second one came first.">
        <Links report={report} />
      </Panel>
    );
  }
  return (
    <Panel title="Timeline" file={`${report.title}, timeline`} note={`${report.timeline.length} entries`} classes={classesOf(report.timeline)} tools={tools} source="EIA, BARREL and the sources in the list" date={date}>
      <Entries {...props} />
    </Panel>
  );
}

// The chart, with the timeline on the same dates

function Plot({ report, figure, entry, onEntry, step }: Props & { figure: Figure }) {
  const from = report.dates[0]!, to = report.dates.at(-1)!, span = useMemo(() => spanOf(figure, report), [figure, report]);
  const events = useMemo((): ChartEvent[] => [{ date: report.start, end: report.end ?? undefined, label: report.kind === "event" ? (report.title.length > 56 ? "Event" : report.title) : "The four weeks" }], [report]);
  return (
    <div className={s.plot}>
      <LineChart label={`${figure.name} around ${report.title}`} lines={figure.lines} bands={figure.bands} events={events} from={from} to={to} at={entry === null ? null : report.timeline[entry]?.date} gutter={GUTTER} />
      <Lanes report={report} step={step} span={span} entry={entry} onEntry={onEntry} />
      <Reader report={report} entry={entry} onEntry={onEntry} />
    </div>
  );
}

const time = (date: string) => Date.parse(date);

/** The timeline as marks: when each source, price, figure and signal said something. Its dates are those of the chart above. */
function Lanes({ report, step, span, entry, onEntry }: Pick<Props, "report" | "step" | "entry" | "onEntry"> & { span: [string, string] }) {
  const [box, { width }] = useSize<HTMLDivElement>(), rows = useMemo(() => marksOf(report.timeline), [report]);
  const [first, last] = [time(span[0]), time(span[1])], x = (date: string) => GUTTER + ((time(date) - first) / (last - first || 1)) * (width - GUTTER - RIGHT), clamp = (v: number) => Math.max(GUTTER, Math.min(width - RIGHT, v));
  const keys = (e: KeyboardEvent) => {
    const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!by) return;
    e.preventDefault();
    onEntry(entry === null ? (by > 0 ? 0 : report.timeline.length - 1) : Math.max(0, Math.min(report.timeline.length - 1, entry + by)));
  };
  const chosen = entry === null ? null : report.timeline[entry];
  return (
    <div ref={box} className={s.lanes} style={{ height: rows.length * LANE + 4 }} role="group" aria-label={`Timeline, ${report.timeline.length} entries`} tabIndex={0} onKeyDown={keys}>
      {width > 0 && (
        <>
          <i className={s.span} style={{ left: clamp(x(report.start)), width: Math.max(1, clamp(x(report.end ?? report.start)) - clamp(x(report.start))) }} />
          {rows.map(({ id, name, marks }, r) => (
            <div key={id} className={s.lane} style={{ top: r * LANE + 2 }}>
              <span>{name}</span>
              {marks.filter((m) => m.date >= span[0] && m.date <= span[1]).map((m, k, all) => {
                const entries = m.entries.map((n) => report.timeline[n]!), isOn = entry !== null && m.entries.includes(entry), next = all[k + 1], hasRoom = !next || x(next.date) - x(m.date) >= ROOM;
                return (
                  <button key={m.date} type="button" tabIndex={-1} data-step={entries.some((e) => e.step === step.id)} data-on={isOn} style={{ left: x(m.date) }} onClick={() => onEntry(m.entries[isOn ? (m.entries.indexOf(entry) + 1) % m.entries.length : 0]!)}
                    aria-label={`${day(m.date)}: ${entries.map((e) => e.text).join(" ")}`} data-tip={`${day(m.date)}\n${entries.map((e) => e.text).join("\n")}`}>{entries.length > 1 && hasRoom && entries.length}</button>
                );
              })}
            </div>
          ))}
          {chosen && chosen.date >= span[0] && chosen.date <= span[1] && <i className={s.at} style={{ left: x(chosen.date) }} />}
        </>
      )}
    </div>
  );
}

/** The chosen entry in words, and the way to the next one. */
function Reader({ report: { timeline }, entry, onEntry }: Pick<Props, "report" | "entry" | "onEntry">) {
  const e = entry === null ? null : timeline[entry], first = timeline[0], last = timeline.at(-1);
  return (
    <div className={s.reader}>
      <IconButton small icon="left" label="Earlier entry" disabled={entry === null || entry === 0} onClick={() => onEntry(entry! - 1)} />
      <IconButton small icon="right" label="Later entry" disabled={!first || entry === timeline.length - 1} onClick={() => onEntry(entry === null ? 0 : entry + 1)} />
      <div aria-live="polite">
        {e ? <><b>{day(e.date)}</b><p data-tip-cut={e.text}>{e.text}</p><Told of={e} /></> : first && last ? <span>{timeline.length} entries from {day(first.date)} to {day(last.date)}</span> : <span>No entries</span>}
      </div>
    </div>
  );
}

const Told = ({ of: e }: { of: Entry }) => (
  <>
    {e.public && <span>public on {shortDay(e.public)}{e.public.slice(0, 4) === e.date.slice(0, 4) ? "" : ` ${e.public.slice(0, 4)}`}</span>}
    {e.url && <LinkButton quiet small href={e.url} target="_blank" rel="noreferrer" data-tip={`Open the source: ${e.source}`}>{publisher(e.source!)}</LinkButton>}
  </>
);

/** The figures of the step beside the chart, and every other figure of the report in a list. */
function Picker({ own, lead, figure, figures, onPick }: Props & { own: Figure[]; /** What the step shows until the reader chooses. */ lead: Figure | null; figure: Figure }) {
  const options = useMemo((): Option[] => {
    const all = [...figures.values()], groups = [...new Set(all.map((f) => f.group))];
    return [{ value: "", label: "Other figures", disabled: true }, ...groups.flatMap((g) => all.filter((f) => f.group === g).map((f) => ({ value: f.id, label: f.name, group: g, hint: f.unit })))];
  }, [figures]);
  const pick = (f: Figure) => onPick(f === lead ? null : f.id);
  return (
    <div className={s.picker}>
      <div role="radiogroup" aria-label="Figure on the chart" onKeyDown={(e) => arrows(e, own, figure.id, pick)}>
        {own.map((f, i) => (
          <button key={f.id} type="button" role="radio" aria-checked={f === figure} tabIndex={f === figure || (i === 0 && !own.includes(figure)) ? 0 : -1} onClick={() => pick(f)}>
            <b>{f.name}</b><span>{f.status}</span><Sparkline values={[...f.values]} against={[...f.against]} label={`${f.name}. ${f.status}.`} width={64} height={28} />
          </button>
        ))}
      </div>
      <Select small label="Any other figure of the report" value={own.includes(figure) ? "" : figure.id} options={options} onChange={onPick} />
    </div>
  );
}

function arrows(e: KeyboardEvent<HTMLDivElement>, own: Figure[], id: string, pick: (figure: Figure) => void) {
  const by = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
  if (!by || !own.length) return;
  e.preventDefault();
  const next = (Math.max(0, own.findIndex((f) => f.id === id)) + by + own.length) % own.length;
  pick(own[next]!);
  e.currentTarget.querySelectorAll<HTMLElement>("[role=radio]")[next]?.focus();
}

// Tables

type Row = StepTable["rows"][number];
/** The unit of a whole table. It stands beside the title. */
const oneUnit = (t: StepTable) => { const units = unitsOf(t); return units.length === 1 ? units[0] : undefined; };

/** Pixels for the small line in a row. With less room than the first, the row has none. */
const LINE = { least: 130, most: 560, pad: 18 };

/** One table of a step. Room to spare shows each figure through the weeks around the event, so that no number stands far from its name. */
function StepRows({ table, step, report, figures, picked, onPick, onView, beside }: Props & { table: StepTable; /** The figure on the chart next to the table. Null when there is none. */ beside: string | null }) {
  const [box, { width }] = useSize<HTMLDivElement>();
  const columns = useMemo((): Column<Row>[] => {
    const longest = Math.max(...table.rows.map((r) => r.name.length)), open = (r: Row) => { onPick(r.line); if (!beside) onView("chart"); }, canOpen = (r: Row) => r.line !== null && figures.has(r.line), units = unitsOf(table);
    return [
      { id: "name", header: "Figure", width: Math.min(400, longest * 5.5 + 22), align: "left", value: (r) => r.name, canOpen, ...(table.rows.some(canOpen) ? { onOpen: open } : {}), tip: (r) => (canOpen(r) ? "Show it on the chart" : undefined) },
      // The file has a column for units already.
      ...(units.length > 1 ? [{ id: "unit", header: "Unit", picture: true, width: 54, align: "left", value: (r) => r.unit ?? "" } satisfies Column<Row>] : []),
      ...table.columns.map((c, i): Column<Row> => {
        const words = Math.max(0, ...table.rows.map((r) => shortDates(r.cells[i]?.text ?? "").length)), isText = words > 0, classes = classesOf(table.rows.flatMap((r) => r.cells[i] ?? [])), signed = isSigned(step.id, c.label, c.unit), unit = (r: Row) => c.unit ?? r.unit ?? "", isSaid = !c.unit || c.label.toLowerCase().includes(c.unit);
        const text = (r: Row) => { const v = r.cells[i]; return v?.text ? shortDates(v.text) : blankOf(c.label, v)?.text ?? (signed ? delta : num)(v?.value, unit(r), digitsOf(c.unit, v?.value ?? null)); };
        return {
          id: `${i}`, header: c.label, data_class: classes.length === 1 ? classes[0] : undefined, unit: c.unit ?? (isText ? undefined : units.length > 1 ? unit : units[0]), hideUnit: isSaid, width: Math.max(isText ? Math.min(240, words * 5.7 + 18) : 72, headLength(c.label, isSaid ? null : c.unit) * 5.7 + 17), align: isText ? "left" : undefined, change: signed && c.unit !== "times the band",
          value: (r) => r.cells[i]?.value ?? r.cells[i]?.text ?? null, text, tip: (r) => blankOf(c.label, r.cells[i])?.tip, lineage: (r) => r.cells[i]?.ref ?? null,
        };
      }),
    ];
  }, [table, step.id, figures, onPick, onView, beside]);
  const natural = columns.reduce((n, c) => n + c.width, 0), room = Math.min(LINE.most, Math.floor(width - natural)), lines = table.rows.map((r) => (r.line ? figures.get(r.line) : undefined)), hasLines = lines.some(Boolean);
  const all = useMemo((): Column<Row>[] => {
    if (!hasLines || room < LINE.least) return columns;
    // The first step is about the time before, and its lines end there. In the comparison of regions a row is a place, so the heading names the figure.
    const isBefore = step.id === "before", isPlace = step.id === "comparison", what = isBefore ? "Half a year before" : "Around the event";
    return [columns[0]!, {
      id: "line", header: isPlace ? `${lines.find(Boolean)!.group}: ${what.toLowerCase()}` : what, picture: true, width: room, align: "left", value: () => null,
      about: isBefore ? `Up to the week to ${day(report.base_week)}` : `${day(report.dates[0]!)} to ${day(report.last_week)}. Dashed: where it was expected, or the last price before.`,
      cell: (r) => { const f = r.line ? figures.get(r.line) : undefined; return f && <Sparkline width={room - LINE.pad} height={18} label={`${f.name}. ${f.status}`} values={isBefore ? f.values.slice(0, report.base_index + 1) : [...f.values]} against={isBefore ? undefined : [...f.against]} />; },
    }, ...columns.slice(1)];
  }, [columns, hasLines, room, step.id, table, figures, report]);
  return (
    <div ref={box} className={s.table}>
      <div style={{ maxWidth: hasLines ? natural + Math.max(room, LINE.least) : natural * 1.25 }}>
        <DataTable wrapHead label={table.title} columns={all} fileColumns={columns} rows={table.rows} rowKey={(r) => r.name} pointed={table.rows.find((r) => r.line !== null && r.line === (beside ?? picked))?.name ?? null} />
      </div>
    </div>
  );
}

type Numbered = Entry & { n: number };

function Entries({ report, step, entry, onEntry }: Props) {
  const rows = useMemo(() => report.timeline.map((e, n): Numbered => ({ ...e, n })), [report]), steps = useMemo(() => new Map(report.steps.map((x) => [x.id, x])), [report]);
  const columns = useMemo((): Column<Numbered>[] => [
    { id: "date", header: "Date", width: 92, align: "left", value: (e) => e.date, text: (e) => day(e.date) },
    { id: "lane", header: "Kind", width: 76, align: "left", value: (e) => laneName(e.lane) },
    { id: "text", header: "What happened", width: 380, grow: 1, align: "left", value: (e) => e.text },
    { id: "public", header: "Public on", width: 92, align: "left", value: (e) => e.public, text: (e) => (e.public ? day(e.public) : "") },
    { id: "source", header: "Source", width: 116, align: "left", value: (e) => e.source ?? "", tip: (e) => e.source ?? undefined, cell: (e) => (e.url ? <a className={s.link} href={e.url} target="_blank" rel="noreferrer" onClick={(x) => x.stopPropagation()}>{publisher(e.source!)}</a> : e.source ? publisher(e.source) : "") },
    { id: "step", header: "Step", width: 172, align: "left", value: (e) => steps.get(e.step)?.number, text: (e) => { const x = steps.get(e.step); return x ? `${x.number} ${x.title}` : ""; } },
  ], [steps]);
  return <DataTable label="Timeline" columns={columns} classOf={(e) => e.data_class} rows={rows} rowKey={(e) => `${e.n}`} sortable selected={entry === null ? null : `${entry}`} weight={(e) => (e.step === step.id ? undefined : "quiet")} onSelect={(e) => onEntry(e.n)} empty="Nothing on the timeline was public by the date on screen." />;
}

/** How changes in two figures went together, for each number of weeks between them. */
function Links({ report }: { report: Report }) {
  const lags = report.pairs[0]!.lags, rows = useMemo(() => report.pairs.map((p) => ({ id: `${p.first} ${p.second}`, label: `${p.first} \u2192 ${p.second}`, values: p.correlation })), [report]);
  const columns = useMemo(() => lags.map((n) => (n === 0 ? "Same week" : n > 0 ? `+${n}` : `\u2212${-n}`)), [lags]), limits = new Map(rows.map((r, i) => [r.id, report.pairs[i]!.limit])), valueOf = (row: string, column: string) => rows.find((r) => r.id === row)?.values[columns.indexOf(column)] ?? null;
  return (
    <Heatmap label="Rank correlation of weekly changes" rows={rows} columns={columns} unit="" digits={2} scale="deviation" limit={1} quiet={(row, column) => Math.abs(valueOf(row, column) ?? 0) <= (limits.get(row) ?? 0)} meaning="rank correlation of weekly changes, grey where chance alone reaches it"
      details={(row, column) => [{ name: "Rank correlation", value: valueOf(row, column), unit: "" }, { name: "Chance alone reaches", value: limits.get(row) ?? null, unit: "" }]} />
  );
}
