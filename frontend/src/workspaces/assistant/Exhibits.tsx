import { useMemo } from "react";
import { BarChart, FanChart, LineChart, SeasonalChart, Waterfall } from "@/charts";
import { usePrefs } from "@/app/prefs";
import { atStart, cx, DataTable, Num, Panel, PanelGrid, productColour, seriesColour, usePanelData, type Column, type PanelData, type Token } from "@/ui";
import { classesOf } from "./Answer";
import { dataNote, destination, referencesOf, type Answer } from "./ask";
import { cellText, columnsOf, fit, foldBars, isList, isWordy, noteOf, onScale, titleOf, withBars, type Bars, type Plan, type Row, type Table } from "./table";
import { traceCell } from "./trace";
import s from "./assistant.module.css";

type Chart = Answer["charts"][number];

/** For the first line of a CSV file: where the figures came from, and how new they are. */
const sourceOf = (a: Answer) => [...referencesOf(a).map((r) => r.label), dataNote(a)].join(". ");
/** A click on a row opens its screen. */
const opens = (r: Row) => (r.to ? (destination(r.to)?.open ?? null) : null);
const useZone = () => (usePrefs((p) => p.zone) === "eastern" ? "America/New_York" : undefined);

/** What stands behind an answer: the columns of its table, with bars where a chart would only repeat them, and the charts that are left. */
export interface Shown {
  columns: Column<Row>[];
  bars: Bars | null;
  charts: Chart[];
}
export function useShown(answer: Answer): Shown {
  const zone = useZone();
  return useMemo(() => {
    const t = answer.table ?? null, { bars, charts } = foldBars(t, answer.charts), columns = t ? columnsOf(answer, t, opens, zone) : [];
    if (!t || !bars) return { columns, bars, charts };
    return { bars, charts, columns: columns.map((c, i) => (i === bars.column ? withBars(c, (r) => <Barred of={bars} row={r} text={cellText(t, i, r, zone)} width={c.width - 16} opens={!!c.lineage?.(r)} />) : c)) };
  }, [answer, zone]);
}

/** A figure behind its bar. All bars of a table share one scale, and a mark shows a second column, such as the average. */
function Barred({ of: b, row, text, width, opens }: { of: Bars; row: Row; text: string; width: number; opens: boolean }) {
  // A total lies off the scale. It keeps its figure and gets no bar.
  const inside = (i: number | null) => { const v = i === null ? null : row.cells[i]?.value; return typeof v === "number" && v >= b.low && v <= b.high ? v : null; };
  const value = inside(b.column), second = inside(b.mark), at = (v: number) => `${100 * onScale(b, v)}%`;
  return (
    <span className={cx(s.barred, opens && s.opens)} style={{ gridTemplateColumns: `minmax(0, 1fr) ${width}px` }}>
      <span className={s.track} aria-hidden="true">
        <i className={s.zero} style={{ left: at(0) }} />
        {value !== null && <i className={s.bar} data-side={b.diverging ? (value < 0 ? "below" : "above") : undefined} style={{ left: at(Math.min(0, value)), width: `${100 * Math.abs(onScale(b, value) - onScale(b, 0))}%` }} />}
        {second !== null && <i className={s.tick} style={{ left: at(second) }} />}
      </span>
      <span>{text}</span>
    </span>
  );
}

/** The table and the charts behind the answer. */
export function Exhibits({ answer: a, shown, plan, stale, onAsk }: { answer: Answer; shown: Shown; plan: Plan; stale: boolean; onAsk: (question: string) => void }) {
  const source = sourceOf(a), t = a.table, places = t ? plan.places.slice(1) : plan.places, [name, more] = titleOf(t?.title ?? ""), note = t && noteOf(t, shown.bars);
  const fitted = useMemo(() => fit(shown.columns, plan.first), [shown.columns, plan.first]);
  return (
    <PanelGrid columns="repeat(24, minmax(0, 1fr))" rows={plan.rows} className={cx(s.exhibits, plan.fits && s.fits)}>
      {t && (
        <Panel title={name} note={more} classes={classesOf(t.rows.flatMap((r) => r.cells.map((c) => c.data_class)))} source={source} footer={note} hideFooter={!note} stale={stale} style={plan.places[0]}>
          {isWordy(t) ? <Sentences answer={a} table={t} onAsk={onAsk} /> : <DataTable label={atStart(t.title)} columns={fitted.columns} rows={t.rows} rowKey={(r) => r.id} sortable wrapHead={fitted.tall} />}
        </Panel>
      )}
      {shown.charts.map((c, i) => {
        const [title, more] = titleOf(c.title);
        return (
          <Panel key={i} title={title} note={more} unit={c.unit} classes={c.kind === "line" ? classesOf(c.lines.map((l) => l.data_class)) : c.kind === "fan" ? ["REPORTED", c.forecast.data_class] : c.data_class} source={source} footer={c.note} hideFooter={!c.note} stale={stale} style={places[i]}>
            <Picture of={c} />
          </Panel>
        );
      })}
      {plan.rest && <div className={s.empty} style={{ gridRow: plan.rest, gridColumn: "1 / -1" }} />}
    </PanelGrid>
  );
}

/** A column of names up to this many letters stays on one line. */
const WORDS = 26;
/** A table of sentences. They wrap, because half a sentence says nothing. */
function Sentences({ answer, table: t, onAsk }: { answer: Answer; table: Table; onAsk: (question: string) => void }) {
  const zone = useZone();
  const data = useMemo<PanelData>(() => ({ name: atStart(t.title), columns: t.columns.map((c) => ({ label: c.label, unit: c.unit ?? undefined })), rows: () => t.rows.map((r) => r.cells.map((c) => c.value ?? c.text ?? null)) }), [t]);
  usePanelData(data, "table");
  const short = useMemo(() => t.columns.map((_, i) => t.rows.every((r) => cellText(t, i, r, zone).length <= WORDS) || undefined), [t, zone]);
  return (
    <div className={cx(s.sentences, "fades")}>
      <table>
        <thead><tr>{t.columns.map((c) => <th key={c.id} scope="col" data-kind={c.kind}>{c.label}{c.unit && <small>{c.unit}</small>}</th>)}</tr></thead>
        <tbody>{t.rows.map((r) => <tr key={r.id}>{t.columns.map((c, i) => <td key={c.id} data-kind={c.kind} data-short={short[i]}><Said {...{ answer, onAsk }} table={t} row={r} at={i} zone={zone} /></td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Said({ answer, table: t, row, at, zone, onAsk }: { answer: Answer; table: Table; row: Row; at: number; zone?: string; onAsk: (question: string) => void }) {
  const text = cellText(t, at, row, zone), cell = row.cells[at], open = at === 0 ? opens(row) : null;
  if (t.columns[at]!.id === "example" && cell?.text) return <button type="button" className={s.link} onClick={() => onAsk(text)}>{text}</button>;
  if (open) return <button type="button" className={s.link} onClick={open}>{text}</button>;
  return typeof cell?.value === "number" ? <Num value={cell.value} text={text} lineage={traceCell(answer, cell, row.source ?? t.source, `${cellText(t, 0, row, zone)}, ${t.columns[at]!.label}`, "")} /> : text;
}

/** What each line or bar means has one look on every screen. */
const LOOKS: Record<string, { colour: Token; dash?: boolean }> = {
  baseline: { colour: "--current" }, start: { colour: "--current" }, history: { colour: "--current" }, actual: { colour: "--current" }, forecast: { colour: "--forecast" }, steo: { colour: "--p-ulsd" },
  scenario: { colour: "--scenario" }, no_response: { colour: "--scenario", dash: true }, result: { colour: "--scenario" }, with_responses: { colour: "--ink-2" },
  target: { colour: "--ink-3", dash: true }, expected: { colour: "--ink-2", dash: true }, normal: { colour: "--ink-2", dash: true }, optimised: { colour: "--ink-2" }, average: { colour: "--ink-3" },
  // Where supply comes from, as on the flows screen. What a trip costs, as on the screen of the marginal barrel. Whether a blend is legal.
  production_share: { colour: "--ink-2" }, ethanol_share: { colour: "--p-ethanol" }, imports_share: { colour: "--p-jet" }, receipts_share: { colour: "--p-distillate" },
  transport: { colour: "--p-distillate" }, terminal: { colour: "--p-gasoline" }, handling: { colour: "--p-ethanol" }, regulatory: { colour: "--p-jet" }, financing: { colour: "--p-crude" }, loss: { colour: "--p-resid" }, quality: { colour: "--p-ulsd" }, other: { colour: "--ink-3" },
  yes: { colour: "--above" }, no: { colour: "--below" }, unknown: { colour: "--ink-3" },
};
/** Lines and bars of different products take the colours of those products. Otherwise the order decides. */
function looks(ids: string[]): { colour: Token; dash?: boolean }[] {
  const products = ids.map((id) => id.split(".")[0]!), apart = new Set(products).size === ids.length && products.every((p) => productColour(p) !== "--ink-2");
  return ids.map((id, i) => LOOKS[id] ?? { colour: ids.length === 1 ? "--current" : apart ? productColour(products[i]!) : seriesColour(i) });
}

function Picture({ of: c }: { of: Chart }) {
  switch (c.kind) {
    case "seasonal": return <SeasonalChart label={atStart(c.title)} data={c} />;
    case "line": return <Lines of={c} />;
    case "bars": return <BarsOnly of={c} />;
    case "waterfall": return <Waterfall label={atStart(c.title)} unit={c.unit} steps={c.steps} />;
    case "fan": return <Fan of={c} />;
  }
}

/** Parts of a whole always run from 0 to 100. */
const SHARES: [number, number] = [0, 100];
function BarsOnly({ of: c }: { of: Extract<Chart, { kind: "bars" }> }) {
  const series = useMemo(() => { const look = looks(c.series.map((x) => x.id)); return c.series.map((x, i) => ({ ...x, colour: look[i]!.colour })); }, [c]);
  return <BarChart label={atStart(c.title)} unit={c.unit} categories={c.categories} freq={c.freq ?? undefined} series={series} horizontal={isList(c)} diverging={c.diverging} stacked={c.stacked} scale={c.stacked && c.unit === "%" ? SHARES : undefined} />;
}

function Lines({ of: c }: { of: Extract<Chart, { kind: "line" }> }) {
  const lines = useMemo(() => { const look = looks(c.lines.map((l) => l.id)); return c.lines.map((l, i) => ({ ...l, unit: c.unit, ...look[i] })); }, [c]);
  return <LineChart label={atStart(c.title)} lines={lines} bands={c.bands} />;
}

function Fan({ of: c }: { of: Extract<Chart, { kind: "fan" }> }) {
  const history = useMemo(() => ({ dates: c.dates, values: c.values }), [c]);
  return <FanChart label={atStart(c.title)} unit={c.unit} history={history} forecast={c.forecast} season={c.season ?? undefined} />;
}
