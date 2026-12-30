import type { Calculation } from "@/app/store";
import type { RegionMeasure, ScenarioImpact } from "@/map/inputs";
import { num, type Token } from "@/ui";
import { MAGNITUDE } from "@/ui/colour";
import type { Flow, Network } from "./data";
import { lineCalculation, scaleOf, type Scale } from "./facts";

export type Region = Network["regions"][number];

/** The region of the model that a choice in the top bar belongs to: "P1B" lies in "P1". None for the whole country. */
export const regionOf = (region: string): string | null => /^P[1-5]/.exec(region)?.[0] ?? null;

/** kb/d. Less than this prints as nothing. */
const TRACE = 0.05;
/** Barrels move this way, in the month or in the cheapest pattern. */
export const isUsed = (f: Flow) => Math.max(f.actual.value ?? 0, f.optimised.value ?? 0) >= TRACE;
export const shiftOf = (f: Flow) => Math.abs(f.change.value ?? 0);

/**
 * Movements by the region that they enter, because what the model takes from one way it gives to another into the same
 * region. The region in the top bar comes first, then the others from east to west. In each, the largest change comes first.
 */
export function ordered(flows: readonly Flow[], region: string): Flow[] {
  const first = regionOf(region), place = (f: Flow) => (f.destination.id === first ? "" : f.destination.id);
  return [...flows].sort((a, b) => place(a).localeCompare(place(b)) || Number(isUsed(b)) - Number(isUsed(a)) || shiftOf(b) - shiftOf(a) || (b.actual.value ?? 0) - (a.actual.value ?? 0));
}

const WAYS: Record<string, string> = { pipeline: "pipeline", marine: "water", rail: "rail", truck: "truck" };
/** Where a movement comes from, for a list that names its destination already: "Gulf Coast, pipeline", "Eastern Canada". */
export const fromText = ({ kind, origin, mode }: Pick<Flow, "kind" | "origin" | "mode">) => (kind === "import" ? origin.name : `${origin.name}, ${WAYS[mode] ?? mode}`);

/** One scale for the bars of all changes, with zero on it. */
export const shiftScale = (flows: readonly Flow[]): Scale | null => (flows.some((f) => shiftOf(f) >= TRACE) ? scaleOf([0, ...flows.map((f) => f.change.value ?? 0)], 4) : null);

/** The answer on the map: a ribbon for each movement that the model changes. A change that is small beside the largest would only be a hairline. */
export function patternOnMap({ flows }: Pick<Network, "flows">): ScenarioImpact {
  const least = Math.max(0.5, 0.04 * Math.max(...flows.map(shiftOf), 0));
  return {
    name: "Cheapest pattern", word: "In the cheapest pattern", alone: true, outages: {}, stocks: {}, limits: [],
    movements: Object.fromEntries(flows.filter((f) => shiftOf(f) >= least).map((f) => [f.id, { base: f.actual.value, scenario: f.optimised.value }])),
  };
}

/** Steps of the shading, from the region where one more barrel saves least to the one where it saves most. Only the dark steps of the scale count, because the changes on top of them are the subject and have to be the brightest thing on the map. */
export const STEPS = MAGNITUDE.slice(0, 3);
const stepOf = (value: number, low: number, high: number): Token => STEPS[high - low < 0.005 ? 0 : Math.min(STEPS.length - 1, Math.floor(((value - low) / (high - low)) * STEPS.length))]!;

/** What one more barrel would save, as the shading of the regions. `colour` turns a token into the colour itself. */
export function valueOnMap({ regions }: Pick<Network, "regions">, colour: (token: Token) => string): RegionMeasure {
  const known = regions.flatMap((r) => (typeof r.one_more.value.value === "number" ? [{ id: r.id, value: r.one_more.value.value }] : [])), all = known.map((r) => r.value), low = Math.min(...all), high = Math.max(...all);
  return { title: "One more barrel would save, in the model", unit: "$/bbl", regions: Object.fromEntries(known.map(({ id, value }) => [id, { value, color: colour(stepOf(value, low, high)), text: num(value, "$/bbl") }])) };
}

/** "$8.8 million", "$118 million". The sign is for a change. */
export function money(value: number | null | undefined, sign = false): string {
  if (typeof value !== "number") return num(null);
  const size = Math.abs(value), text = num(size, "", size >= 99.95 ? 0 : 1), mark = !/[1-9]/.test(text) ? "" : value < 0 ? "\u2212" : sign ? "+" : "";
  return `${mark}$${text} million`;
}

/** The one large figure of the tab, and the words below it. */
export function leadOf({ totals: t }: Pick<Network, "totals">): { value: number | null; text: string; words: string; what: "saving" | "demand" | "pattern" } {
  if (t.demand_cost) return { value: t.demand_cost.value, text: money(t.demand_cost.value, true), words: "for your change in demand", what: "demand" };
  const saving = t.saving?.value ?? null;
  if (saving === null || saving < -0.005) return { value: t.optimised.value, text: money(t.optimised.value), words: "cheapest within your limits", what: "pattern" };
  return { value: saving, text: money(saving), words: `${t.saving_pct === null ? "" : `${num(t.saving_pct, "%")}% `}less than the month`, what: "saving" };
}

// Where the figures come from

const MODEL = "BARREL's network model for five regions.";

/** The cost of a barrel on one trip, line by line, at the end of the ranges that the reader chose. */
export function costCalculation(f: Flow, sources: Network["sources"]): Calculation {
  const isOwn = f.usual.cost !== null, entry = new Set(["fuel_credits", "origin"]), lines = f.lines.filter((l) => l.value !== null && (!isOwn || entry.has(l.id)));
  return {
    title: `Cost of a trip, ${f.name}`, value: f.cost.value, unit: "$/bbl", data_class: f.cost.data_class, formula: "The sum of the lines below.", basis: MODEL,
    inputs: [...(isOwn ? [{ label: "Your cost of the trip", value: f.trip_cost, unit: "$/bbl" }] : []), ...lines.map((l) => ({ label: l.label, value: f.cost_case === "low" ? l.low : f.cost_case === "high" ? l.high : l.value, unit: l.unit, ref: () => lineCalculation(l, sources) }))],
    note: f.trip,
  };
}

const limitCalculation = (f: Flow, sources: Network["sources"]): Calculation => ({
  title: `Limit, ${f.name}`, value: f.limit.value, unit: "kb/d", data_class: f.limit.data_class, formula: f.limit_text, basis: MODEL,
  inputs: f.capacity ? [
    { label: "Highest month in five years", value: f.highest.value, unit: "kb/d", ref: f.highest.ref }, { label: "Public capacity, all products", value: f.capacity.value, unit: f.capacity.unit, ref: () => ({ title: `Public capacity, ${f.name}`, value: f.capacity!.value, unit: "kb/d", data_class: f.capacity!.data_class, formula: f.capacity!.how, inputs: [], basis: `As of ${f.capacity!.as_of}.`, sources: sources.filter((x) => f.capacity!.source_ids.includes(x.id)) }) },
    { label: "Highest month, all products", value: f.capacity.highest_together, unit: "kb/d" }, { label: "Other products in the month", value: f.capacity.others, unit: "kb/d" },
  ] : [{ label: "Highest month in five years", value: f.highest.value, unit: "kb/d", ref: f.highest.ref }],
});
/** A limit that is simply the highest month opens that month. Any other says how it was worked out. */
export const limitLineage = (f: Flow, sources: Network["sources"]) => (f.limit_basis === "highest" && f.highest.ref && f.limit.value === f.highest.value ? f.highest.ref : () => limitCalculation(f, sources));

export const patternCalculation = (f: Flow, net: Network): Calculation => ({
  title: `${f.name}, cheapest pattern`, value: f.optimised.value, unit: "kb/d", data_class: "SCENARIO", basis: MODEL,
  formula: "The model sets every movement at once, so that all trips together cost as little as possible and each region receives what it received in the month.",
  inputs: [
    { label: `Moved in ${net.month}`, value: f.actual.value, unit: "kb/d", ref: f.actual.ref }, { label: "Cost of a barrel on this trip", value: f.cost.value, unit: "$/bbl", ref: () => costCalculation(f, net.sources) },
    { label: "Limit", value: f.limit.value, unit: "kb/d", ref: limitLineage(f, net.sources) }, { label: "Minimum", value: f.minimum.value, unit: "kb/d" },
  ],
  note: f.why,
});

export const shiftCalculation = (f: Flow, net: Network): Calculation => ({
  title: `${f.name}, change`, value: f.change.value, unit: "kb/d", change: true, data_class: "SCENARIO", basis: MODEL, formula: "The cheapest pattern less what moved. A month without a report counts as nothing moved.",
  inputs: [{ label: "Cheapest pattern", value: f.optimised.value, unit: "kb/d", ref: () => patternCalculation(f, net) }, { label: `Moved in ${net.month}`, value: f.actual.value, unit: "kb/d", ref: f.actual.ref }], note: f.why,
});

const MOST = 12;
function totalCalculation(net: Network, which: "cost_actual" | "cost_optimised"): Calculation {
  const isActual = which === "cost_actual", all = [...net.flows].filter((f) => (f[which] ?? 0) >= TRACE).sort((a, b) => (b[which] ?? 0) - (a[which] ?? 0)), rest = all.length - MOST;
  return {
    title: isActual ? `Trips of ${net.month}` : "Cheapest pattern", value: (isActual ? net.totals.actual : net.totals.optimised).value, unit: "$ million", data_class: "SCENARIO", basis: MODEL,
    formula: "Barrels a day × cost of the trip × days in the month, for every movement.",
    inputs: [
      ...all.slice(0, MOST).map((f) => ({ label: f.name, value: f[which], unit: "$ million", ref: () => costCalculation(f, net.sources) })),
      ...(!isActual && net.totals.last_resort.value ? [{ label: "Changes of last resort", value: net.totals.last_resort.value, unit: "$ million" }] : []),
    ],
    note: rest > 0 ? `${rest} smaller ${rest === 1 ? "movement is" : "movements are"} not listed.` : undefined,
  };
}

export function leadCalculation(net: Network): Calculation {
  const { what, value } = leadOf(net), { totals: t } = net;
  if (what === "pattern") return totalCalculation(net, "cost_optimised");
  if (what === "demand") return { title: "Cost of your change in demand", value, unit: "$ million", change: true, data_class: "SCENARIO", basis: MODEL, formula: "The cheapest pattern with your change, less the cheapest pattern without it.", inputs: [{ label: "With your change", value: t.optimised.value, unit: "$ million", ref: () => totalCalculation(net, "cost_optimised") }, { label: "For each barrel of your change", value: t.demand_per_bbl?.value ?? null, unit: "$/bbl" }] };
  return {
    title: "What the cheapest pattern saves", value, unit: "$ million", data_class: "SCENARIO", basis: MODEL, formula: "Cost of the month's trips less cost of the cheapest pattern, both at the costs used here.",
    inputs: [{ label: `Trips of ${net.month}`, value: t.actual.value, unit: "$ million", ref: () => totalCalculation(net, "cost_actual") }, { label: "Cheapest pattern", value: t.optimised.value, unit: "$ million", ref: () => totalCalculation(net, "cost_optimised") }],
    note: net.statement,
  };
}

/** What one more barrel would save. The explanation goes with the figure wherever it is shown. */
export const oneMoreCalculation = (r: Region, net: Network): Calculation => ({
  title: `One more barrel, ${r.name}`, value: r.one_more.value.value, unit: "$/bbl", data_class: "SCENARIO", basis: MODEL, formula: r.one_more.text,
  inputs: [
    { label: "One barrel less would cost", value: r.one_more.one_less.value, unit: "$/bbl" }, { label: "Against one more barrel on the Gulf Coast", value: r.one_more.versus_gulf.value, unit: "$/bbl" },
    ...(r.one_more.market_gap ? [{ label: "Published price gap to the Gulf Coast", value: r.one_more.market_gap.value, unit: "$/bbl" }] : []),
  ],
  note: net.shadow_note,
});

/** "limit 3.25": what stops the model here, and what one more barrel of room would save. */
export const holdText = (f: Flow) => (f.binding ? `${f.binding} ${num(f.worth?.value, "$/bbl")}` : "");

/** A way to bring the next barrel, in the words of the lists: "Gulf Coast, pipeline", "Draw more from stocks". */
export function optionText(o: Region["options"][number], flows: readonly Flow[]): string {
  const flow = flows.find((f) => f.id === o.id);
  return flow ? fromText(flow) : o.name.split(":")[0]!;
}

export const theRegion = (name: string) => (name === "Rocky Mountain" ? "the Rocky Mountain region" : `the ${name}`);
/** "on the Gulf Coast", "in the Midwest". */
export const inRegion = (name: string) => `${name.endsWith("Coast") ? "on" : "in"} ${theRegion(name)}`;

/** What a barrel is worth in each region where a way into this one starts. Without it, a cost on arrival below the cost of the trip looks like a mistake. */
export function startsOf({ options }: Pick<Region, "options">, flows: readonly Flow[]): [name: string, value: number][] {
  const from = new Map(flows.filter((f) => f.kind === "domestic").map((f) => [f.id, f.origin.name]));
  return [...new Map(options.flatMap(({ id, delivered, trip }) => { const name = from.get(id); return name ? [[name, delivered - trip] as const] : []; }))];
}

/** Why a limit binds. The columns before it say already what binds and what it is worth. */
export const whyText = (text: string) => text.replace(/^(At its limit|At its minimum|Kept)\. /, "").replace(/ (One more barrel of room|One barrel less of this rule) would save \S+$/, "");

/** What the model had to change besides movements: "Draw more from stocks, 14 kb/d". */
export const lastResort = (r: Region) => r.changes.map((c) => `${c.label}, ${num(c.volume.value, "kb/d")} kb/d`).join("; ");
