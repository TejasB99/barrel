import { useCallback, useEffect, useMemo, useRef } from "react";
import { useApp } from "@/app/store";
import { items, list, number } from "./ask";
import type { NetworkBody } from "./data";

export type CostCase = "low" | "mid" | "high";
/** What a reader can change about one movement. */
export type ArcField = "cost" | "limit" | "minimum";
export type Lever = "stocks" | "exports" | "output" | "unmet";
export interface ArcEdit { id: string; field: ArcField; value: number }

/** What the reader changed about the network of one month. Everything left out follows the server's own starting values. */
export interface Plan {
  costs: CostCase;
  /** Percent of every movement that cannot change. */
  fixed?: number;
  /** True: the model may cancel barrels that crossed a border in both directions. */
  cancels: boolean;
  /** Fuel credits on an import, $/bbl. */
  credits?: number;
  /** kb/d more or less, by region. */
  demand: Record<string, number>;
  arcs: ArcEdit[];
  /** Price at the start in $/bbl, by region or part of the world. */
  prices: Record<string, number>;
  /** Cost of the last resorts, $/bbl. */
  levers: Partial<Record<Lever, number>>;
}

/** The names in the address bar. Pairs read `demand=P1*50**P5*-20`, and movements `arc=P3>P1:pipeline*limit*650`. */
const NAMES = ["costs", "fixed", "cancel", "credits", "demand", "arc", "start", "last"] as const;
const CASES: readonly string[] = ["low", "mid", "high"] satisfies CostCase[], FIELDS: readonly string[] = ["cost", "limit", "minimum"] satisfies ArcField[], LEVERS: readonly string[] = ["stocks", "exports", "output", "unmet"] satisfies Lever[];

const pairs = (text?: string) => Object.fromEntries(items(text).flatMap(([id, v]) => { const value = number(v); return id && value !== undefined ? [[id, value]] : []; })) as Record<string, number>;

export function readPlan(params: Readonly<Record<string, string | undefined>>): Plan {
  return {
    costs: (CASES.includes(params.costs ?? "") ? params.costs : "mid") as CostCase, fixed: number(params.fixed), cancels: params.cancel === "yes", credits: number(params.credits),
    demand: pairs(params.demand), prices: pairs(params.start), levers: Object.fromEntries(Object.entries(pairs(params.last)).filter(([k]) => LEVERS.includes(k))),
    arcs: items(params.arc).flatMap(([id, field, v]) => { const value = number(v); return id && FIELDS.includes(field ?? "") && value !== undefined ? [{ id, field: field as ArcField, value }] : []; }),
  };
}

/** The address texts of a plan. What follows the starting values is left out. */
export function writePlan({ costs, fixed, cancels, credits, demand, arcs, prices, levers }: Plan): Record<string, string> {
  const all: Record<(typeof NAMES)[number], string> = {
    costs: costs === "mid" ? "" : costs, fixed: fixed ? String(fixed) : "", cancel: cancels ? "yes" : "", credits: credits === undefined ? "" : String(credits),
    demand: list(Object.entries(demand).filter(([, v]) => v !== 0)), arc: list(arcs.map((e) => [e.id, e.field, e.value])), start: list(Object.entries(prices)), last: list(Object.entries(levers)),
  };
  return Object.fromEntries(Object.entries(all).filter(([, v]) => v !== ""));
}

/** Products of their own in the model. The others are parts of one of these. */
const PRODUCTS: Record<string, string> = {
  DISTILLATE: "DISTILLATE", ULSD: "ULSD", DIST_LS: "DISTILLATE", DIST_HS: "DISTILLATE", JET: "JET",
  GASOLINE: "GASOLINE", GASOLINE_FIN: "GASOLINE", GASOLINE_BC: "GASOLINE", GASOLINE_RFG: "GASOLINE", GASOLINE_CONV: "GASOLINE", RBOB: "GASOLINE", CBOB: "GASOLINE",
};
/** Undefined for a product that the model does not cover, such as crude oil. */
export const networkOf = (product: string): string | undefined => PRODUCTS[product];

/** The request for the server. `at` is the day on screen; the server takes its month, or the last one with figures. */
export function planBody({ costs, fixed, cancels, credits, demand, arcs, prices, levers }: Plan, product: string, at: string | null): NetworkBody {
  const edits = new Map<string, { id: string } & Partial<Record<ArcField, number>>>();
  for (const { id, field, value } of arcs) edits.set(id, { ...edits.get(id), id, [field]: value });
  return {
    product, month: at?.slice(0, 7) ?? null, cost_case: costs, committed_pct: fixed ?? 0, keep_two_way: !cancels, fuel_credits: credits ?? null,
    demand: Object.entries(demand).map(([region, change_kbd]) => ({ region, change_kbd })), edits: [...edits.values()], prices: Object.entries(prices).map(([place, value]) => ({ place, value, unit: "$/bbl" as const })),
    stocks_cost: levers.stocks ?? null, exports_cost: levers.exports ?? null, output_cost: levers.output ?? null, unmet_cost: levers.unmet ?? null,
  } as NetworkBody;
}

/** How many figures and rules the reader changed. */
export const changesOf = (p: Plan) => Number(p.costs !== "mid") + Number(!!p.fixed) + Number(p.cancels) + Number(p.credits !== undefined) + Object.values(p.demand).filter(Boolean).length + p.arcs.length + Object.keys(p.prices).length + Object.keys(p.levers).length;

/** Figures for one product and month do not fit another. The general choices stay. */
export const generalOf = (p: Plan): Plan => ({ costs: p.costs, fixed: p.fixed, cancels: p.cancels, demand: {}, arcs: [], prices: {}, levers: {} });
export const START: Plan = { costs: "mid", cancels: false, demand: {}, arcs: [], prices: {}, levers: {} };

const others = (params: Record<string, string>) => Object.fromEntries(Object.entries(params).filter(([k]) => !(NAMES as readonly string[]).includes(k)));

/** The plan on screen, and one way to change it. */
export function usePlan() {
  const params = useApp((a) => a.params), key = NAMES.map((n) => params[n] ?? "").join("|"), plan = useMemo(() => readPlan(params), [key]);
  const change = useCallback((patch: Partial<Plan>) => {
    const { params, set } = useApp.getState();
    set({ params: { ...others(params), ...writePlan({ ...readPlan(params), ...patch }) } });
  }, []);
  return { plan, change };
}

/** The top bar can change the product or the month under a plan. What belonged to the old one goes, on either tab. */
export function useFreshPlan() {
  const product = useApp((a) => a.product), when = useApp((a) => `${a.at?.slice(0, 7)}/${a.asOf}`), before = useRef({ product, when });
  useEffect(() => {
    const old = before.current;
    before.current = { product, when };
    if (old.product === product && old.when === when) return;
    const { params, set } = useApp.getState(), { on, ...rest } = others(params), isSame = networkOf(old.product) === networkOf(product);
    set({ params: { ...rest, ...(on && isSame && { on }), ...writePlan(generalOf(readPlan(params))) } });
  }, [product, when]);
}
