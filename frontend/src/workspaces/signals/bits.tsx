import { createContext, useContext, useEffect, useMemo, type ReactNode } from "react";
import { inPlace, laterDate, useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { Button, day, Empty, ErrorNote, inSentence, num, Skeleton, usePanelData, type MethodPart, type PanelData } from "@/ui";
import type { SignalView } from "./data";
import s from "./signals.module.css";

/** How the tab on screen tells the title bar what its method and limits are. */
export const NotesContext = createContext<(parts: MethodPart[]) => void>(() => undefined);
const NONE: MethodPart[] = [];
/** Memoise the parts. Undefined while the answer that holds the words is on its way. */
export function useNotes(parts: MethodPart[] | undefined) {
  const tell = useContext(NotesContext);
  useEffect(() => { tell(parts ?? NONE); return () => tell(NONE); }, [parts, tell]);
}

/** Who worked a figure out, for the lineage panel. */
export const SERVER = "BARREL's server works this out from the figures below.";

/** Hands the figures of a hand-made table to the panel around it, for the CSV file. */
export function Register({ data }: { data: PanelData }) { usePanelData(data, "table"); return null; }

export interface SmallColumn<T> { label: string; tip?: string; unit?: string; value: (row: T) => string | number | null; show?: (row: T) => ReactNode }
/** A few lines of figures under a text, in the style of that text. The CSV file gets the exact values. */
export function SmallTable<T>({ name, caption = name, columns, rows, strong }: { name: string; caption?: ReactNode; columns: SmallColumn<T>[]; rows: T[]; strong?: (row: T) => boolean }) {
  usePanelData(useMemo((): PanelData => ({ name, columns: columns.map(({ label, unit }) => ({ label, unit })), rows: () => rows.map((r) => columns.map((c) => c.value(r))) }), [name, columns, rows]), "table");
  const show = (c: SmallColumn<T>, r: T) => { const v = c.value(r); return c.show ? c.show(r) : typeof v === "string" ? v : num(v, c.unit); };
  return (
    <table>
      <caption>{caption}</caption>
      <thead><tr>{columns.map((c) => <th key={c.label} scope="col" data-tip={c.tip}>{c.label}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i} className={strong?.(r) ? s.used : undefined}>{columns.map((c, x) => (x ? <td key={c.label}>{show(c, r)}</td> : <th key={c.label} scope="row">{show(c, r)}</th>))}</tr>)}</tbody>
    </table>
  );
}

const TITLES: Record<SignalView["id"], string> = { tightness: "There is no score for this market", anomalies: "This market is not watched", regimes: "There are no regimes for this market", analogs: "There are no similar periods for this market" };

/** A footer that names the source and then says what to keep in mind. */
export const Notes = ({ source = "EIA", children }: { source?: string; children: ReactNode }) => <div className={s.notes}><span>Source: {source}</span>{children}</div>;

/** What a panel shows until its figures are there: grey bars, or the error if the request behind it failed. */
export interface Request { error: { message: string; status?: number } | null; refetch: () => unknown }
export const Waiting = ({ rows, request }: { rows: number; request: Request }) => (request.error ? <ErrorNote error={request.error} onRetry={() => void request.refetch()} /> : <Skeleton rows={rows} />);

const THINGS: Record<SignalView["id"], string> = { tightness: "scores", anomalies: "alerts", regimes: "regimes", analogs: "similar periods" };
/** The week on screen is older than the first one with an answer. The first one is the nearest, unless the screen is rewound to a day before it. */
export function Early({ view }: { view: SignalView }) {
  const at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), later = laterDate(at, asOf, "W"), { set } = useApp.getState();
  return (
    <Empty title={`There are no ${THINGS[view.id]} for this week`} action={<>
      {!asOf && <Button small onClick={() => set({ at: view.start, freq: "W" })}>Show {day(view.start)}</Button>}
      {later && <Button small onClick={() => set(later.patch)}>{later.label}</Button>}
    </>}>They need several years of earlier weeks to compare with. The first ones are for the week ending {day(view.start)}.</Empty>
  );
}

/** Why there is nothing for the market on screen, in the server's words, and the nearest market that has it. */
export function Gap({ view }: { view: SignalView }) {
  const vocab = useVocab(), product = vocab.product(view.product), region = vocab.region(view.region);
  return (
    <Empty title={TITLES[view.id]} action={product && region && <Button small onClick={() => useApp.getState().set({ product: view.product, region: view.region })}>Show {inSentence(product.short)} {inPlace(region)}</Button>}>
      {view.reason}
    </Empty>
  );
}
