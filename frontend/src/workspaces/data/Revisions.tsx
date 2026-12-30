import { useMemo } from "react";
import type { Schema } from "@/api/client";
import { useApi, useLabel } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { BarChart } from "@/charts";
import { Button, DataTable, Empty, inSentence, Loaded, moment, month, num, Panel, period, Skeleton, SplitPane, type Column } from "@/ui";
import { dayOf, useSeriesName, useZone } from "./data";
import { gapOf, lean } from "./facts";
import { Fitted, type Fitting } from "./parts";
import s from "./revisions.module.css";

type Answer = Schema<"WeeklyAgainstMonthly">;
type Row = Schema<"WeeklyRow">;
type Revision = Schema<"Revision">;

const keyOf = (r: Row) => `${r.product}.${r.component}.${r.region}`;

/** How far a first figure can move: the weekly report against the monthly one that follows, and what EIA has changed since the last copy. */
export function Revisions() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), vocab = useVocab(), name = vocab.product(product)?.name ?? product;
  const query = useApi("/api/data/weekly-against-monthly", { product }), shown = useLabel(query, name), [id, setId] = useParam("line", "");
  const rows = query.data?.rows ?? [], row = rows.find((r) => keyOf(r) === id) ?? rows.find((r) => r.component === "product_supplied") ?? rows.find((r) => r.region === region) ?? rows[0];
  const changes = useApi("/api/data/revisions"), hasChanges = !!changes.data?.rows.length;
  const isEmpty = !!query.data && !rows.length, isAlone = isEmpty || !!query.error;      // with nothing to draw, the table has the whole width
  const since = query.data?.since && query.data.until ? `${month(query.data.since)} to ${month(query.data.until)}` : undefined;
  const table = (
    <Panel title="Weekly report against the monthly report" classes="DERIVED" note={query.data && `${inSentence(shown)}${since ? `, ${since}` : ""}`} stale={query.isPlaceholderData} source="EIA" footer={isEmpty ? undefined : query.data?.method}>
      <Loaded query={query} rows={12} empty={(d) => !d.rows.length && <Empty title={`There is nothing to compare for ${inSentence(shown)}`} action={<Button onClick={() => useApp.getState().set({ product: "DISTILLATE" })}>Show distillate fuel oil</Button>}>EIA publishes no line of this product both by week and by month.</Empty>}>
        {(d) => <Compared data={d} selected={row ? keyOf(row) : null} onSelect={(r) => setId(keyOf(r))} />}
      </Loaded>
    </Panel>
  );
  return (
    <SplitPane id="data-revisions" direction="column" initial={hasChanges ? 0.6 : 0.8} min={[300, 130]}>
      {isAlone ? table : (
        <SplitPane id="data-weekly" initial={0.59} min={[480, 340]}>
          {table}
          {row ? <Months row={row} stale={query.isPlaceholderData} /> : <Panel title="Month by month"><Skeleton rows={8} /></Panel>}
        </SplitPane>
      )}
      <Changed />
    </SplitPane>
  );
}

function Compared({ data, selected, onSelect }: { data: Answer; selected: string | null; onSelect: (r: Row) => void }) {
  const vocab = useVocab(), parts = new Set(data.rows.map((r) => r.product)).size > 1, { method } = data;
  const columns = useMemo((): Fitting<Row>[] => {
    const behind = (what: Parameters<typeof gapOf>[1]) => (r: Row) => () => gapOf(r, what, vocab.region(r.region)?.short ?? r.region, method);
    return [
      { id: "name", header: "Line", width: parts ? 244 : 192, grow: 2, value: (r) => r.component_name },
      { id: "region", header: "Region", width: 94, grow: 1, align: "left", value: (r) => vocab.region(r.region)?.short ?? r.region },
      { id: "unit", header: "Unit", width: 54, align: "left", value: (r) => r.unit },
      { id: "typical", header: "Typical gap", width: 74, grow: 1, about: "Average size of the difference, whatever its sign.", unit: (r) => r.unit, value: (r) => r.typical, lineage: behind("typical") },
      { id: "pct", header: "Share", unit: "%", width: 62, grow: 1, from: 620, about: "The typical gap as a share of the monthly figure.", value: (r) => r.typical_pct, text: (r) => (r.typical_pct === null ? "" : num(r.typical_pct, "%")), lineage: (r) => (r.typical_pct === null ? null : behind("share")(r)) },
      { id: "lean", header: "Bias", width: 56, grow: 1, from: parts ? 620 : undefined, about: "Average difference with its sign. Below zero, the weekly report was too low.", change: true, unit: (r) => r.unit, value: (r) => r.lean, lineage: behind("lean") },
      { id: "largest", header: "Largest", width: 60, grow: 1, change: true, unit: (r) => r.unit, value: (r) => r.largest, rank: (r) => Math.abs(r.largest ?? 0), lineage: behind("largest") },
      { id: "when", header: "In", width: 68, grow: 1, from: 660, align: "left", value: (r) => r.largest_period, text: (r) => month(r.largest_period) },
    ];
  }, [vocab, parts, method]);
  return (
    <Fitted label="Weekly report against the monthly report" columns={columns} rows={data.rows} rowKey={keyOf} sortable follow selected={selected} onSelect={onSelect}
      sectionOf={parts ? (r) => ({ GASOLINE: "Total", GASOLINE_FIN: "Finished", GASOLINE_BC: "Blending" })[r.product] ?? r.product : undefined} weight={(r) => (r.region === "US" ? undefined : "quiet")} />
  );
}

function Months({ row, stale }: { row: Row; stale: boolean }) {
  const vocab = useVocab(), where = vocab.region(row.region)?.short ?? row.region, title = `${row.component_name}, ${where}`;
  const series = useMemo(() => [{ id: "gap", name: "Weekly minus monthly", values: row.difference, data_class: "DERIVED" as const }], [row]);
  const behind = useMemo(() => [{ id: "week", name: "Weekly report", values: row.weekly, data_class: "DERIVED" as const }, { id: "month", name: "Monthly report", values: row.monthly, data_class: "REPORTED" as const }], [row]);
  return (
    <Panel title={title} unit={row.unit} classes="DERIVED" note="weekly minus monthly" stale={stale} source="EIA" date={`${month(row.periods[0]!)} to ${month(row.periods.at(-1)!)}`}>
      <p className={s.said}>The weekly report missed the monthly figure by {num(row.typical, row.unit)} {row.unit === "%" ? "points" : row.unit} in a typical month. {lean(row.lean, row.typical, row.unit)}</p>
      <BarChart label={`Weekly minus monthly, ${inSentence(title)}`} unit={row.unit} freq="M" categories={row.periods} series={series} behind={behind} diverging />
    </Panel>
  );
}

/** What changed between the two latest copies of the weekly data on this computer. */
function Changed() {
  const query = useApi("/api/data/revisions"), nameOf = useSeriesName(), zone = useZone(), copies = query.data?.copies ?? [], last = copies.at(-1), before = copies.at(-2);
  const columns = useMemo((): Column<Revision>[] => [
    { id: "name", header: "Figure", width: 330, grow: 2, value: (r) => nameOf(r.key) },
    { id: "period", header: "Week", width: 92, grow: 1, align: "left", value: (r) => r.period, text: (r) => period(r.period, "W") },
    { id: "unit", header: "Unit", width: 60, align: "left", value: (r) => r.unit },
    { id: "before", header: "Before", width: 90, grow: 1, data_class: "REPORTED", unit: (r) => r.unit, value: (r) => r.before },
    { id: "after", header: "Now", width: 90, grow: 1, data_class: "REPORTED", unit: (r) => r.unit, value: (r) => r.after, lineage: (r) => r.ref },
    { id: "difference", header: "Change", width: 90, grow: 1, change: true, data_class: "DERIVED", unit: (r) => r.unit, value: (r) => r.difference, rank: (r) => Math.abs(r.difference ?? 0) },
  ], [nameOf]);
  return (
    <Panel title="What EIA has changed since the last copy" classes={["REPORTED", "DERIVED"]} note={last && before && `copy of ${dayOf(last.seen_at, zone)} against ${dayOf(before.seen_at, zone)}`} source="EIA, Weekly Petroleum Status Report" date={last && `Latest copy: ${moment(last.seen_at, zone, true)}`}>
      <Loaded query={query} rows={3} empty={(d) => !d.rows.length && <Empty title={d.copies.length > 1 ? "EIA changed nothing" : "There is nothing to compare yet"}>{d.message}</Empty>}>
        {(d) => <><p className={s.said}>{d.message}</p><DataTable label="Changed figures" columns={columns} rows={d.rows} rowKey={(r) => `${r.key}@${r.period}`} sortable /></>}
      </Loaded>
    </Panel>
  );
}
