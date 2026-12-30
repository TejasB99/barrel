import { useMemo, type ReactNode } from "react";
import { cx, DataTable, delta, Delta, dimmed, num, tick, type Column } from "@/ui";
import { placeOn, scaleOf, type Scale, type Step } from "./facts";
import s from "./forecasts.module.css";

/** The answer in words, above everything else. `lead` is the one large figure of the screen, and `action` the way back from a past date. */
export function Said({ lead, under, children, action, stale, label }: { lead?: ReactNode; under?: ReactNode; children: ReactNode; action?: ReactNode; stale?: boolean; label: string }) {
  return (
    <section className={cx(s.said, dimmed(!!stale))} aria-label={label}>
      {lead && <div className={s.lead}><strong>{lead}</strong><span>{under}</span></div>}
      <div className={s.words}>{children}</div>
      {action && <div className={s.back}>{action}</div>}
    </section>
  );
}

const signed = (v: number) => (v > 0 ? `+${tick(v)}` : tick(v));
/** The scale of a column of bars, in its header. */
export const RangeHead = ({ scale, name }: { scale: Scale; name: string }) => (
  <span className={s.scale} aria-label={name}>{scale.ticks.map((t) => <i key={t} style={{ left: `${placeOn(scale, t)}%` }}>{signed(t)}</i>)}</span>
);

/** An 80% range with its middle, on the scale of the column. The grey mark is the usual change, and the blue one what EIA reported. */
export function RangeBar({ scale, low, high, value, usual, actual }: { scale: Scale; low: number | null; high: number | null; value: number | null; usual?: number | null; actual?: number | null }) {
  if (low === null || high === null || value === null) return null;
  const at = (v: number) => ({ left: `${placeOn(scale, v)}%` });
  return (
    <span className={s.range} aria-hidden="true">
      {scale.ticks.map((t) => <i key={t} className={t === 0 ? s.zero : s.tick} style={at(t)} />)}
      <i className={s.band} style={{ ...at(low), width: `${placeOn(scale, high) - placeOn(scale, low)}%` }} />
      {typeof usual === "number" && <i className={s.usual} style={at(usual)} />}
      <i className={s.middle} style={at(value)} />
      {typeof actual === "number" && <i className={s.actual} style={at(actual)} />}
    </span>
  );
}

/** On a wide screen every column takes its share of the room, so the figures stay near the name of their row. */
export const spread = <T,>(columns: Column<T>[]): Column<T>[] => columns.map((c) => ({ grow: 1, ...c }));

/** The columns of the file: a range that the screen prints as "26.4 to 29.9" becomes two figures, because nobody can calculate with the text. */
export const forFile = <T,>(columns: Column<T>[], low: (row: T) => number | null, high: (row: T) => number | null, unit?: Column<T>["unit"], group?: string): Column<T>[] =>
  columns.flatMap((c) => (c.id !== "range" ? [c] : [["low", low] as const, ["high", high] as const].map(([end, value]): Column<T> => ({ id: `range.${end}`, header: `80% range, ${end}`, group: group ?? c.group, data_class: c.data_class, unit, width: 80, value }))));

/** What the driver for the calendar means. The plain average change stands beside it on the same screen, and the two differ. */
export const calendarTip = (usual: number | null | undefined, unit: string) =>
  `What the models make of the calendar alone.${typeof usual === "number" ? ` The plain five-year average change is ${delta(usual, unit)} ${unit === "%" ? "points" : unit}, and the models give it only a part of the weight.` : ""}`;

/** From the last report to the estimate, one cause at a time. `tips` explains a cause by its id. */
export function Steps({ label, steps, unit, tips }: { label: string; steps: Step[]; unit: string; tips?: Record<string, string> }) {
  const scale = scaleOf(steps.flatMap((x) => [x.from - steps[0]!.from, x.to - steps[0]!.from])), at = (v: number) => placeOn(scale, v - steps[0]!.from);
  const columns: Column<Step>[] = [
    { id: "name", header: "Cause", width: 236, grow: 2, value: (r) => r.name },
    { id: "effect", header: "Effect", about: `In ${unit === "%" ? "points" : unit}`, width: 58, value: (r) => (r.level ? r.to : r.effect), cell: (r) => (r.level ? num(r.to, unit) : <Delta value={r.effect} unit={unit} />) },
    { id: "bar", header: "", width: 62, grow: 1, picture: true, value: () => null, cell: (r) => (
      <span className={s.range} aria-hidden="true">
        <i className={s.zero} style={{ left: `${at(steps[0]!.from)}%` }} />
        {r.level ? <i className={s.level} style={{ left: `${at(r.to)}%` }} /> : <i className={cx(s.step, r.to >= r.from ? s.adds : s.takes)} style={{ left: `${at(Math.min(r.from, r.to))}%`, width: `max(1px, ${Math.abs(at(r.to) - at(r.from))}%)` }} />}
      </span>
    ) },
  ];
  return <DataTable label={label} columns={columns} rows={steps} rowKey={(r) => r.id} rowTip={(r) => tips?.[r.id]} weight={(r) => (r.id === "end" ? "total" : r.id === "start" ? "quiet" : undefined)} />;
}

/** One way to make the forecast: the one in use, a model behind it, or a simple rule to compare it with. */
export interface Method { id: string; name: string; value: number | null; miss: number | null; how: string; used?: boolean }
/** `actual` is what EIA then published, for a past report: it adds how far off each method was. */
export function Methods({ label, methods, unit, last, actual }: { label: string; methods: Method[]; unit: string; last: number | null; actual?: number | null }) {
  const known = typeof actual === "number", rows = useMemo(() => (known ? [...methods, { id: "actual", name: "What EIA published", value: actual, miss: null, how: "The figure in the report." }] : methods), [methods, known, actual]);
  const columns = useMemo(() => spread<Method>([
    { id: "name", header: "Method", width: 192, grow: 2, value: (m) => m.name }, { id: "value", header: known ? "Said" : "Says", unit, hideUnit: true, width: 54, value: (m) => m.value },
    { id: "change", header: "Change", about: "Against the last report", unit, hideUnit: true, width: 58, change: true, value: (m) => (m.value === null || last === null ? null : m.value - last) },
    ...(known ? [{ id: "error", header: "Miss", about: "The figure of the method minus the published one", unit, hideUnit: true, width: 54, value: (m) => (m.id === "actual" || m.value === null ? null : m.value - actual), text: (m) => (m.id === "actual" || m.value === null ? "" : delta(m.value - actual, unit)) } satisfies Column<Method>] : []),
    { id: "miss", header: "Typical miss", about: "Average distance from the published figure since 2022", unit, hideUnit: true, width: 78, value: (m) => m.miss, text: (m) => (m.miss === null ? "" : num(m.miss, unit)) },
  ]), [unit, last, known, actual]);
  return <DataTable label={label} columns={columns} rows={rows} rowKey={(m) => m.id} rowTip={(m) => m.how} weight={(m) => (m.used ? "total" : m.id === "actual" ? "quiet" : undefined)} />;
}

/** A sentence that is too long for its line can be read in full by pointing at it. */
export const Cut = ({ children }: { children: string }) => <span className={s.cut} data-tip-cut={children}>{children}</span>;

/** Pixels that a table with this many rows needs, with its header. */
export const tableHeight = (rows: number) => 24 * (rows + 1) + 1;
/** Header and footer of a panel. */
export const FRAME = 28 + 22;
