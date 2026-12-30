import { useCallback, useEffect, useMemo, useRef } from "react";
import type { PostBody, Schema } from "@/api/client";
import { useApp, type Shared } from "@/app/store";

export type Catalogue = Schema<"MarginalCatalogue">;
export type Body = PostBody<"/api/marginal/run">;
export type Way = "pipeline" | "marine" | "rail" | "truck";
export const WAYS: readonly Way[] = ["pipeline", "marine", "rail", "truck"];

/** The unit in which a price was typed. The server turns it into dollars a barrel. */
export type PriceUnit = "$/bbl" | "c/gal";
/** What the reader says about the price at one origin: a number, one of their imported series, or "use the example". */
export type OwnPrice = { place: string } & ({ value: number; unit: PriceUnit } | { series: string } | { example: true });
export interface Edit { option: string; line: string; value: number }

/** The question, as the reader has changed it. Everything left out follows the server's own starting values. */
export interface Ask {
  to?: string;
  grade?: string;
  kb?: number;
  days?: number;
  order?: string;
  need?: string;
  /** Ways of transport to allow. Empty means all. */
  ways: Way[];
  rvp?: number;
  own: OwnPrice[];
  edits: Edit[];
  waits: Partial<Record<Way, number>>;
}

/**
 * The question lives in the address bar, so a link opens the same table. A list keeps `**` between its items and `*`
 * between the parts of one: `own=rotterdam*128.5**tuxpan*ex`, `cost=<option>*transport*3.1`.
 */
const NAMES = ["to", "grade", "kb", "days", "order", "need", "by", "rvp", "own", "cost", "wait"] as const;
export const items = (text = "") => text.split("**").filter(Boolean).map((item) => item.split("*"));
export const list = (rows: (string | number)[][]) => rows.map((r) => r.join("*")).join("**");
/** Undefined for anything that is not a plain number, for example in a link that somebody shortened. */
export const number = (text: string | undefined) => (text && Number.isFinite(Number(text)) ? Number(text) : undefined);
const date = (text: string | undefined) => (text && /^\d{4}-\d\d-\d\d$/.test(text) ? text : undefined);
const isWay = (text: string | undefined): text is Way => WAYS.includes(text as Way);

function readPrice([place, text]: string[]): OwnPrice[] {
  if (!place || !text) return [];
  if (text === "ex") return [{ place, example: true }];
  if (text.startsWith("=")) return [{ place, series: text.slice(1) }];
  const unit = text.endsWith("c") ? "c/gal" : "$/bbl", value = number(unit === "c/gal" ? text.slice(0, -1) : text);
  return value === undefined ? [] : [{ place, value, unit }];
}

export function readAsk(params: Readonly<Record<string, string | undefined>>): Ask {
  return {
    to: params.to, grade: params.grade, kb: number(params.kb), days: number(params.days), order: date(params.order), need: date(params.need), rvp: number(params.rvp),
    ways: (params.by ?? "").split("_").filter(isWay), own: items(params.own).flatMap(readPrice),
    edits: items(params.cost).flatMap(([option, line, text]) => { const value = number(text); return option && line && value !== undefined ? [{ option, line, value }] : []; }),
    waits: Object.fromEntries(items(params.wait).flatMap(([way, text]) => { const value = number(text); return isWay(way) && value !== undefined ? [[way, value]] : []; })),
  };
}

const priceText = (p: OwnPrice) => ("example" in p ? "ex" : "series" in p ? `=${p.series}` : `${p.value}${p.unit === "c/gal" ? "c" : ""}`);

/** The address texts of a question. What follows the starting values is left out. */
export function writeAsk({ to, grade, kb, days, order, need, ways, rvp, own, edits, waits }: Ask): Record<string, string> {
  const all: Record<(typeof NAMES)[number], string | number | undefined> = {
    to, grade, kb, days, order, need, rvp, by: ways.length && ways.length < WAYS.length ? WAYS.filter((w) => ways.includes(w)).join("_") : "",
    own: list(own.map((p) => [p.place, priceText(p)])), cost: list(edits.map((e) => [e.option, e.line, e.value])), wait: list(Object.entries(waits)),
  };
  return Object.fromEntries(Object.entries(all).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)]));
}

/** Where a barrel for a region usually lands, and the grade that stands for a product. */
const MARKETS: Record<string, string> = { US: "new_york_harbor", P1: "new_york_harbor", P1A: "boston", P1B: "new_york_harbor", P1C: "atlanta", P2: "chicago", P3: "houston", P4: "denver", P5: "los_angeles" };
const GRADES: Record<string, string> = {
  DISTILLATE: "ULSD", ULSD: "ULSD", DIST_LS: "HEATING_OIL", DIST_HS: "HEATING_OIL", JET: "JET", RBOB: "RBOB", GASOLINE_RFG: "RBOB", CBOB: "CBOB", GASOLINE: "GASOLINE_CONV", GASOLINE_FIN: "GASOLINE_CONV", GASOLINE_BC: "CBOB", GASOLINE_CONV: "GASOLINE_CONV",
};
export const marketOf = (region: string) => MARKETS[region] ?? MARKETS.P1!;
/** California takes only gasoline and diesel made to its own recipe, so an ordinary grade would fail there all year. */
const CALIFORNIA = new Set(["los_angeles", "san_francisco"]), LOCAL: Record<string, string> = { DISTILLATE: "ULSD_CARB", ULSD: "ULSD_CARB", GASOLINE: "RBOB", GASOLINE_FIN: "RBOB", GASOLINE_BC: "RBOB" };
/** The grade that stands for a product at a place. Undefined for a product that the model does not cover, such as crude oil. */
export const gradeOf = (product: string, place = ""): string | undefined => (CALIFORNIA.has(place) ? LOCAL[product] : undefined) ?? GRADES[product];
/** Every place lies in the United States, and a place on the East Coast counts for each part of it. */
export const isIn = (place: string, region: string) => region === "US" || region.startsWith(place);

/** The destination and the grade in force. A choice counts only while it fits the product and the region that every screen shares. */
export function settle(ask: Ask, product: string, region: string, catalogue?: Pick<Catalogue, "destinations" | "products">): { to: string; grade: string | undefined } {
  const place = catalogue?.destinations.find((d) => d.id === ask.to), to = ask.to && (!catalogue || (place && isIn(place.region, region))) ? ask.to : marketOf(region);
  const usual = gradeOf(product, to), kind = catalogue?.products.find((p) => p.grades.some((g) => g.id === usual));
  return { to, grade: ask.grade && usual && (!kind || kind.grades.some((g) => g.id === ask.grade)) ? ask.grade : usual };
}

/** The request for the server. The destination and the grade are the settled ones. */
export function bodyOf(ask: Ask, { to, grade }: { to: string; grade: string }): Body {
  return {
    destination: to, grade, modes: ask.ways, rvp_psi: ask.rvp ?? null, order_date: ask.order ?? null, needed_by: ask.need ?? null,
    ...(ask.kb !== undefined && { volume_kb: ask.kb }), ...(ask.days !== undefined && { window_days: ask.days }),
    prices: ask.own.map((p) => ({ place: p.place, example: "example" in p, price_id: "series" in p ? p.series : null, value: "value" in p ? p.value : null, unit: "unit" in p ? p.unit : "$/bbl" })),
    edits: ask.edits, waits: Object.entries(ask.waits).map(([mode, days]) => ({ mode: mode as Way, days })),
  } as Body;
}

/** 42 gallons in a barrel, and 100 cents in a dollar. */
export const toUnit = (value: number, from: PriceUnit, to: PriceUnit) => (from === to ? value : to === "c/gal" ? (value * 100) / 42 : (value * 42) / 100);

/** The same list with one item replaced, or without it when `next` is null. */
export function put<T>(all: readonly T[], isIt: (item: T) => boolean, next: T | null): T[] {
  const at = all.findIndex(isIt);
  if (at < 0) return next === null ? [...all] : [...all, next];
  return next === null ? all.filter((_, i) => i !== at) : all.map((item, i) => (i === at ? next : item));
}

/** What a change of the shared product, region or day leaves of a question. A typed price is for one product and one day, a changed cost for one list of trips. */
export function carry(ask: Ask, moved: { product: boolean; region: boolean; day: boolean }): Ask {
  const { product, region, day } = moved, own = product || day ? ask.own.filter((p) => !("value" in p)) : ask.own;
  return { ...ask, own, edits: product || region ? [] : ask.edits, ...(product && { grade: undefined, rvp: undefined }), ...(region && { to: undefined }), ...(day && { order: undefined, need: undefined }) };
}

/** Address texts without those of the question. */
const others = (params: Record<string, string>) => Object.fromEntries(Object.entries(params).filter(([k]) => !(NAMES as readonly string[]).includes(k)));

/** The question on screen, and one way to change it. A change of destination or grade drops what belonged to the old trips. */
export function useAsk() {
  const params = useApp((a) => a.params), key = NAMES.map((n) => params[n] ?? "").join("|"), ask = useMemo(() => readAsk(params), [key]);
  /** `shared` changes the product or the region of every screen in the same step. */
  const change = useCallback((patch: Partial<Ask>, shared?: Partial<Shared>) => {
    const { params, set } = useApp.getState(), rest = others(params), old = readAsk(params), isMoved = "to" in patch || "grade" in patch;
    if (isMoved) delete rest.pick;
    const next = { ...(isMoved ? carry(old, { product: "grade" in patch, region: true, day: false }) : old), ...patch };
    set({ ...shared, params: { ...rest, ...writeAsk(isMoved ? { ...next, to: "to" in patch ? patch.to : old.to, grade: "grade" in patch ? patch.grade : old.grade } : next) } });
  }, []);
  return { ask, change };
}

/** The top bar can change the product, the region or the day under a question. What belonged to the old one goes. */
export function useFreshAsk() {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), day = useApp((a) => a.asOf ?? a.at), { to = "", grade = "" } = useApp((a) => a.params);
  const before = useRef({ product, region, day, to, grade });
  useEffect(() => {
    const old = before.current, moved = { product: old.product !== product, region: old.region !== region, day: old.day !== day };
    before.current = { product, region, day, to, grade };
    if (!moved.product && !moved.region && !moved.day) return;
    const { params, set } = useApp.getState(), { pick, ...rest } = others(params), now = readAsk(params), next = carry(now, moved);
    // The screen itself changes both at once when the reader chooses a place in another region. That choice stays.
    if (to !== old.to) next.to = now.to;
    if (grade !== old.grade) next.grade = now.grade;
    set({ params: { ...rest, ...(pick && !moved.product && !moved.region && { pick }), ...writeAsk(next) } });
  }, [product, region, day, to, grade]);
}
