import { useMemo, type ReactNode } from "react";
import { DataTable, useSize, type Column } from "@/ui";
import type { DataTableProps } from "@/ui/DataTable";
import { Icon } from "@/ui/icons";
import type { Mark } from "./facts";
import s from "./parts.module.css";

const SAY: Record<Mark, string> = { ok: "", partial: "Needs a look: ", down: "Failed: ", none: "" };

/** A coloured mark in front of a status. The word next to it says the same, so the colour is never the only sign. */
export const Dot = ({ mark }: { mark: Mark }) => <span className={s.dot} data-mark={mark}>{SAY[mark] && <span className="sr">{SAY[mark]}</span>}</span>;

/** `from`: the width of the table from which on this column has room. */
export type Fitting<T> = Column<T> & { from?: number };

/** A table that leaves out its less important columns while it is narrow, such as beside the open side panel. The file keeps them all. */
export function Fitted<T>({ columns, ...rest }: Omit<DataTableProps<T>, "columns" | "fileColumns"> & { columns: Fitting<T>[] }) {
  const [box, { width }] = useSize<HTMLDivElement>(), shown = useMemo(() => columns.filter((c) => !c.from || width >= c.from), [columns, width]);
  return <div ref={box} className={s.fitted}><DataTable {...rest} columns={shown} fileColumns={columns} /></div>;
}

/** A link to a page outside BARREL. It opens in a new tab, so nothing on this screen is lost. */
export function Out({ href, children }: { href: string; children: ReactNode }) {
  return <a className={s.out} href={href} target="_blank" rel="noreferrer">{children}<Icon name="external" size={12} /></a>;
}

/** One line of a list of facts. Without a value there is no line. */
export const Fact = ({ name, children }: { name: string; children: ReactNode }) => (children ? <><dt>{name}</dt><dd>{children}</dd></> : null);

/** The address without what a reader does not need: "eia.gov/opendata/bulk/PET.zip". */
export const place = (url: string) => { try { const u = new URL(url); return `${u.hostname.replace(/^www\./, "")}${u.pathname.replace(/\/$/, "")}`; } catch { return url; } };
