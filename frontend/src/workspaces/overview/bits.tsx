import { useMemo, type ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import type { ApiError } from "@/api/client";
import { laterDate } from "@/app/meta";
import { useApp } from "@/app/store";
import { Button, Empty, Loaded, usePanelData, type Column } from "@/ui";
import { rarity, TICKS, wayOf, xOf, type Item, type Odds } from "./facts";
import s from "./brief.module.css";

/** An answer and its states. Where the figures start after the date on screen, a button leads to a date that has them. */
export function Dated<T>({ query, title, ...rest }: { query: UseQueryResult<T, ApiError>; /** What is missing on such a date, in one sentence. */ title: string; rows?: number; className?: string; empty?: (data: T) => ReactNode; children: (data: T) => ReactNode }) {
  const at = useApp((a) => a.at), asOf = useApp((a) => a.asOf), freq = useApp((a) => a.freq), { error } = query, later = laterDate(at, asOf, freq);
  if (error?.status === 404) return <Empty title={title} action={later && <Button small onClick={() => useApp.getState().set(later.patch)}>{later.label}</Button>}>{error.message}</Empty>;
  return <Loaded query={query} {...rest} />;
}

/** The CSV file of a table. It has every figure, also those of columns that found no room on the screen. */
export function File<T>({ name, columns, rows }: { name: string; columns: readonly Pick<Column<T>, "header" | "unit" | "value">[]; rows: T[] }) {
  usePanelData(useMemo(() => ({ name, columns: columns.map(({ header, unit }) => ({ label: header, unit: typeof unit === "string" ? unit : undefined })), rows: () => rows.map((r) => columns.map((c) => c.value(r))) }), [name, columns, rows]), "table");
  return null;
}

const WIDTH = 118;
const place = (times: number) => 5 + (WIDTH - 10) * xOf(times);

/** How rare something is, on a scale that every line shares. The triangle points up for more than usual and down for less. */
export function Scale({ odds, way }: { odds: Pick<Odds, "percent">; way: 1 | -1 }) {
  const x = place(100 / odds.percent);
  return (
    <svg className={s.scale} width={WIDTH} height={14} viewBox={`0 0 ${WIDTH} 14`} aria-hidden="true">
      <path className={s.base} d={`M0 7h${WIDTH}`} />{TICKS.map((t) => <path key={t} className={s.tick} d={`M${place(t).toFixed(1)} 4v6`} />)}
      <path className={way > 0 ? s.up : s.down} d={way > 0 ? `M${x.toFixed(1)} 2.5l4.4 7.6h-8.8z` : `M${x.toFixed(1)} 11.5l4.4-7.6h-8.8z`} />
    </svg>
  );
}

/** What the marks of the scale stand for. */
export const Ruler = () => (
  <svg className={s.scale} width={WIDTH} height={14} viewBox={`0 0 ${WIDTH} 14`} aria-hidden="true">
    {TICKS.map((t, i) => <text key={t} x={i === TICKS.length - 1 ? WIDTH : place(t)} y={11} textAnchor={i === TICKS.length - 1 ? "end" : "middle"}>{t}</text>)}
  </svg>
);

/** The scale and the words beside it. */
export const HowRare = ({ item }: { item: Item }) => <div className={s.rare} data-tip={item.unusual.odds}><Scale odds={item.unusual} way={wayOf(item)} /><span>{rarity(item.unusual)}</span></div>;
