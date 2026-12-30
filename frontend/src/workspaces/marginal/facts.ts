import type { Calculation } from "@/app/store";
import type { SourcingRoute } from "@/map/inputs";
import { day, delta, num, shortDay, type DataClass, type Token } from "@/ui";
import type { CostLine, Option, Result } from "./data";

/** Costs of one trip in five groups, so that a bar stays readable. The parts are those of the server. */
export const GROUPS: { id: string; label: string; colour: Token; parts: string[] }[] = [
  { id: "transport", label: "Transport", colour: "--p-distillate", parts: ["transport"] },
  { id: "terminal", label: "Terminals and handling", colour: "--p-gasoline", parts: ["terminal", "handling"] },
  { id: "taxes", label: "Duties and fuel credits", colour: "--p-jet", parts: ["regulatory"] },
  { id: "money", label: "Interest and losses", colour: "--p-crude", parts: ["financing", "loss"] },
  { id: "rest", label: "Quality and other", colour: "--ink-3", parts: ["quality", "other"] },
];

export interface Segment { id: string; label: string; colour: Token; value: number; from: number; to: number }

/** The bar of one option: it starts at the price at the origin and ends at the landed cost. A negative group runs back. */
export function segments({ parts }: Pick<Option, "parts">, start: number): Segment[] {
  let at = start;
  return GROUPS.flatMap(({ id, label, colour, parts: ids }) => {
    const value = parts.reduce((sum, p) => (ids.includes(p.part) ? sum + p.value : sum), 0);
    if (Math.abs(value) < 0.005) return [];
    const from = at;
    at += value;
    return [{ id, label, colour, value, from, to: at }];
  });
}

export interface Scale { min: number; max: number; ticks: number[]; /** Share of the width, 0 to 1. */ at: (value: number) => number }

export const isRanked = (o: Option) => o.rank !== null;

/** One scale for all bars, with round marks. `values` are the prices and costs that must fit on it. */
export function scaleOf(values: readonly number[], most = 5): Scale | null {
  if (!values.length) return null;
  const low = Math.min(...values), high = Math.max(...values), span = Math.max(high - low, 1);
  const step = [0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10_000, 20_000].find((s) => span / s <= most) ?? 50_000, min = low - span * 0.04, max = high + span * 0.06, ticks: number[] = [];
  for (let t = Math.ceil(min / step) * step; t <= max; t += step) ticks.push(Number(t.toFixed(2)));
  return { min, max, ticks, at: (value) => (value - min) / (max - min) };
}

/** The scale of the bars: the ranked options, and the published price at the destination. An option without a rank has no bar, so it does not stretch the scale. */
export function scaleFor({ options, local }: Pick<Result, "options" | "local">, most?: number): Scale | null {
  return scaleOf([...options.filter(isRanked).flatMap((o) => [o.origin_price.value, o.landed_low, o.landed_high, o.landed.value]), local?.price.value].filter((v): v is number => typeof v === "number"), most);
}

export const allOf = ({ options, needs_price }: Pick<Result, "options" | "needs_price">) => [...options, ...needs_price];

/** The option in the panel at the right: the one that the reader chose, or else the best. */
export const pickedOf = (r: Pick<Result, "options" | "needs_price">, id: string): Option | undefined => allOf(r).find((o) => o.id === id) ?? r.options[0] ?? r.needs_price[0];

const LANDS = { in_time: "in time", at_risk: "may be late", late: "too late", unknown: "no date" } as const;
/** "9 days spare", "3 days late". */
export function spareText({ status, spare_days }: Option["timing"]): string {
  if (spare_days === null || status === "unknown") return LANDS[status];
  const n = Math.abs(spare_days), days = `${n} ${n === 1 ? "day" : "days"}`;
  return spare_days < 0 ? `${days} late` : status === "at_risk" ? `${days} spare, may slip` : `${days} spare`;
}

export const SPEC = { passed: "passed", failed: "failed", not_checked: "not checked" } as const;
export const CONFIDENCE = { high: "High", medium: "Medium", low: "Low" } as const;

/** A route in a table: without the destination, which the title names already, and with the flag in the words of the trade. A pipeline that ends in another town keeps its end. */
export const shortRoute = (route: string, destination: string) => route.replace(` to ${destination}`, "").replace(" on a foreign ship under the waiver", ", foreign flag with waiver").replace(" on a US ship", ", US flag");

const lands = (o: Option) => (o.timing.arrive ? `lands ${shortDay(o.timing.arrive)}` : "no arrival date");

/** The trips for the map. The path is the map's business; what it says about each trip comes from here. */
export function routesOf(r: Pick<Result, "options" | "needs_price">, chosen: string | undefined): SourcingRoute[] {
  return allOf(r).map((o): SourcingRoute => {
    const priced = o.landed.value !== null, first = o.path[0]!, last = o.path.at(-1)!, blocked = o.problems.length > 0, by = /-(SUEZ|CAPE)$/.exec(o.id)?.[1]?.toLowerCase();
    const cost = priced ? num(o.landed.value, "$/bbl") : "", made = isExample(o) ? " at an example price" : isOwn(o) ? " at your price" : "";
    return {
      id: o.id, from: first, to: last, way: o.mode as SourcingRoute["way"], by, isChosen: o.id === chosen,
      state: o.rank === 1 ? "next" : o.rank !== null ? "ranked" : priced || blocked ? "closed" : "open",
      note: priced ? (blocked || !made ? `${cost}, ${blocked ? "not usable" : lands(o)}` : `${cost}${made}`) : blocked ? "cannot do the job" : "needs your price",
      name: o.route, value: priced ? `${cost} $/bbl${made}` : o.buy_below?.value ? `wins below ${num(o.buy_below.value, "$/bbl")}` : "no public price", detail: blocked ? o.problems.join(" ") : `${lands(o)}, ${spareText(o.timing)}`,
    };
  });
}

/** The part of the map that the trips are about: the market, and the origins in North America. Ports beyond it come into the picture along their lanes. */
export function placesOf(r: Pick<Result, "options" | "needs_price">): { lon: number; lat: number }[] {
  const all = allOf(r), doable = all.filter((o) => !o.problems.length), ends = (doable.length ? doable : all).flatMap((o) => [o.path[0]!, o.path.at(-1)!]);
  return ends.filter(({ lon, lat }) => lat > 24 && lat < 50 && lon > -128 && lon < -60).map(({ lon, lat }) => ({ lon, lat }));
}

/** What was hypothetical in an option: the price at its origin, or nothing. */
export const priceBasis = (o: Option) => o.lines[0]?.basis;
export const isExample = (o: Option) => priceBasis(o) === "Hypothetical example";
export const isOwn = (o: Option) => priceBasis(o) === "Your figure" || priceBasis(o) === "Your price";

/** The rule behind a grade check, with the documents that it stands in. */
export const ruleCalculation = ({ specification: x, timing }: Option, grade: string, place: string): Calculation => ({
  title: `${x.rule ?? "Gasoline rules"}, ${place}`, value: null, text: SPEC[x.status], unit: "", inputs: [], data_class: "REPORTED", basis: `${grade}${timing.arrive ? `, landing on ${day(timing.arrive)}` : ""}.`, note: x.text, sources: x.sources,
});

type Source = Result["sources"][number];
/** Where a cost line comes from, for the panel at the right. */
export const lineCalculation = (line: CostLine, sources: readonly Source[], title = line.label): Calculation => ({
  title, value: line.value, unit: line.unit, formula: line.how, inputs: [], data_class: line.data_class as DataClass, basis: `${line.basis}${line.as_of ? `, ${line.as_of}` : ""}.`,
  note: line.low !== null && line.high !== null && line.low !== line.high ? `The range is ${num(line.low, line.unit)} to ${num(line.high, line.unit)} ${line.unit}.` : undefined,
  sources: sources.filter((x) => line.source_ids.includes(x.id)),
});

/** The landed cost as a sum of its lines. */
export const landedCalculation = (o: Option, sources: readonly Source[]): Calculation => ({
  title: `Landed cost from ${o.source}`, value: o.landed.value, unit: o.landed.unit, data_class: "SCENARIO",
  formula: `${o.route}: the price at the origin and every cost until the barrel is at the destination.`, basis: "BARREL's server adds these lines.",
  inputs: o.lines.filter((l) => l.value !== null).map((l) => ({ label: l.label, value: l.value, unit: l.unit, ref: l.id === "origin" && o.origin_price.ref ? o.origin_price.ref : () => lineCalculation(l, sources) })),
  note: o.landed_low !== null && o.landed_high !== null ? `With every cost at the low or high end of its range: ${num(o.landed_low, "$/bbl")} to ${num(o.landed_high, "$/bbl")} $/bbl.` : undefined,
});

/** "+1.45", or "same" for a difference that rounds to nothing. */
export const gapText = (value: number | null | undefined) => (typeof value === "number" && Math.abs(value) < 0.005 ? "same" : delta(value, "$/bbl"));
