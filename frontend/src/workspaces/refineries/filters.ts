import { useMemo } from "react";
import type { GetQuery } from "@/api/client";
import { useApi } from "@/api/hooks";
import { useVocab } from "@/app/meta";
import { useApp } from "@/app/store";
import { useEvery, useThen, type List, type Row } from "./data";

/** Everything that narrows the directory. The region is the one of the whole application. */
export const NAMES = ["q", "unit", "kind", "main", "eia", "st", "op", "status", "min", "max"] as const;
export type Filter = (typeof NAMES)[number];
export type Filters = Partial<Record<Filter, string>>;

const number = (text: string | undefined) => { const v = Number(text); return text && Number.isFinite(v) && v >= 0 ? v : undefined; };
/** The question for the server. `where` is the PADD, or the states of a part of the East Coast. */
export const queryOf = (f: Filters, where: Pick<GetQuery<"/api/refineries"> & object, "padd" | "state">): GetQuery<"/api/refineries"> => ({
  ...where, ...(f.st && { state: [f.st] }), ...(f.op && { operator: [f.op] }), ...(f.unit && { unit: f.unit.split(".") }), ...(f.kind && { kind: [f.kind] }), ...(f.main && { main_product: [f.main] }),
  ...(f.eia && { eia_class: f.eia }), ...(f.status && { status: f.status }), min_kbd: number(f.min), max_kbd: number(f.max), ...(f.q && { q: f.q.slice(0, 80) }),
});

/** The refineries that fit, with their total and their events, from the server. */
export function useDirectory() {
  const params = useApp((a) => a.params), region = useApp((a) => a.region), vocab = useVocab(), every = useEvery();
  const filters = useMemo(() => Object.fromEntries(NAMES.flatMap((n) => (params[n] ? [[n, params[n]]] : []))) as Filters, [params]);
  // The list knows PADDs. A part of the East Coast is the list of its states.
  const states = /^P\d[A-Z]$/.test(region) ? vocab.region(region)?.states.filter((x) => every.data?.options.state.some((o) => o.id === x)) : undefined, isBare = !!states && !!every.data && states.length === 0;
  const where = useMemo(() => (region === "US" ? {} : states ? { state: states } : { padd: [region] }), [region, states?.join()]);
  const isReady = !/^P\d[A-Z]$/.test(region) || (!!states && !!every.data);
  // A state that lies outside the region leaves nothing, and the server would read two lists of states as one.
  const outside = !!filters.st && !!states && !states.includes(filters.st), query = useApi("/api/refineries", queryOf(filters, where), { enabled: isReady && !isBare && !outside, ...useThen() });
  return { filters, region, query, every, isBare: isBare || outside };
}

export function setFilter(patch: Filters): void {
  const { params, set } = useApp.getState(), next = { ...params };
  for (const [name, value] of Object.entries(patch)) if (value) next[name] = value; else delete next[name];
  set({ params: next });
}
export const clearFilters = () => setFilter(Object.fromEntries(NAMES.map((n) => [n, ""])));

/** What the model makes most of, among the three products that traders ask for, and the rest, as shares of all products. */
export function slateOf(r: Pick<Row, "gasoline_pct" | "jet_pct" | "diesel_pct">): { gasoline: number; jet: number; diesel: number; rest: number } | null {
  const { gasoline_pct: gasoline, jet_pct: jet, diesel_pct: diesel } = r;
  if (gasoline === null || jet === null || diesel === null) return null;
  // Products are a little more than the crude, because the volume grows. What is missing to 100% of the crude is the rest.
  return { gasoline, jet, diesel, rest: Math.max(0, 100 - gasoline - jet - diesel) };
}

/** Where the filters leave nothing: what the reader could drop, the most telling first. */
export const active = (f: Filters): Filter[] => NAMES.filter((n) => f[n]);
export type { List, Row };
