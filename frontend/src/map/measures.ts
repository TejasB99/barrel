import type { Schema } from "../api/client";
import { periodAt } from "../app/periods";
import { delta, num, period, withUnit } from "../ui/format";
import { LAYERS, type LayerId, type LayerInfo } from "./engine/layers";
import type { Evidence } from "./engine/types";
import { DEVIATION, MAGNITUDE } from "./flat/ink";
import type { RegionMeasure } from "./inputs";

/**
 * The measures that colour the reporting regions in Terminal and Fundamentals.
 *
 * Every value is the one the API sent, to the last digit. Nothing is worked out here except the change on the week
 * while the reader plays history, which is one published figure less the one before it. That is also why imports and
 * exports are two measures: EIA reports the first by week and the second by month, so their difference has no date.
 */
export type MeasureId = "normal" | "stocks" | "change" | "days" | "cover" | "production" | "runs" | "imports" | "exports" | "demand" | "surplus" | "receipts" | "tightness" | "next" | "ahead" | "scenario";

type Answer = Schema<"RegionsResponse">;
/** Answers that hold a measure of their own. Each loads when the reader asks for it. */
export interface More {
  board?: Schema<"TightnessBoard"> | null;
  /** What BARREL expects from the next weekly report. */
  nowcast?: Schema<"NowcastResponse"> | null;
  /** BARREL's forecasts of the stocks of the five PADDs. */
  fans?: readonly Schema<"FanResponse">[] | null;
  /** The scenario on the map. */
  result?: Pick<Schema<"ScenarioResult">, "overlay"> | null;
  /** Name of a scenario that the map leaves out, because it shows the past. */
  resting?: string | null;
}
type Region = Schema<"RegionSummary">;
type Seasonal = Schema<"Seasonal">;
type Playback = Schema<"Playback">;

/** Colours of a measure. They stay the same while the reader plays history, so two dates can be compared. */
export interface Scale {
  colours: readonly string[];
  /** Values at which one colour ends and the next begins: one fewer than the colours. */
  edges: readonly number[];
  unit: string;
  /** What the two ends mean. */
  ends: readonly [string, string];
}

/** The edges as text for a key. All of them get the decimals that the finest one needs: "0.2, 0.6, 1.0", never "0.2, 0.60, 1". */
export function edgeTexts({ edges }: Pick<Scale, "edges">): string[] {
  const isFine = (digits: number) => edges.every((v) => Math.abs(v * 10 ** digits - Math.round(v * 10 ** digits)) < 1e-6);
  return edges.map((v) => num(v, "", [0, 1].find(isFine) ?? 2));
}

/** One region's figure as it stands on the map. */
export interface Reading { value: number; text: string; detail?: string; color: string; period: string | null; ref: string | null }

export interface ShownMeasure {
  id: MeasureId;
  title: string;
  scale: Scale;
  /** The period that most regions share. A region with an older figure says so in its own text. */
  period: string | null;
  regions: Record<string, Reading>;
  /** The part that the map draws. */
  map: RegionMeasure;
}

interface Info {
  name: string;
  /** One sentence for the list of measures. */
  about: string;
  group: "Stocks" | "Supply and use" | "BARREL's own work";
  freq: "W" | "M";
  unit: string;
  /** Class of the figure, where nobody reports it. */
  evidence?: Evidence;
}

export const MEASURES: Record<MeasureId, Info> = {
  normal: { name: "Stocks against normal", about: "Distance from the average of the same week in the last five years.", group: "Stocks", freq: "W", unit: "%" },
  stocks: { name: "Stocks", about: "What stood in primary storage at the end of the week.", group: "Stocks", freq: "W", unit: "MMbbl" },
  change: { name: "Stock change on the week", about: "Stocks now less stocks a week before.", group: "Stocks", freq: "W", unit: "MMbbl" },
  days: { name: "Days of supply", about: "How long month-end stocks would last at local use alone, with no new supply.", group: "Stocks", freq: "M", unit: "days" },
  cover: { name: "Days of cover, all outflow", about: "How long month-end stocks would last if exports and shipments to other regions went on as well as local use, with no new supply.", group: "Stocks", freq: "M", unit: "days" },
  production: { name: "Refinery production", about: "Output of refineries and blenders, before anything moves.", group: "Supply and use", freq: "W", unit: "kb/d" },
  runs: { name: "Refinery utilization", about: "Crude runs as a share of operable capacity, for all products together.", group: "Supply and use", freq: "W", unit: "%" },
  imports: { name: "Imports", about: "Barrels from other countries, in the region where they enter.", group: "Supply and use", freq: "W", unit: "kb/d" },
  exports: { name: "Exports", about: "Barrels to other countries, in the region where they leave.", group: "Supply and use", freq: "M", unit: "kb/d" },
  demand: { name: "Implied demand", about: "Product supplied: what left the primary system. It includes changes in stocks further down.", group: "Supply and use", freq: "M", unit: "kb/d" },
  surplus: { name: "Production against demand", about: "Own production as a share of what a region needs: a deficit below 100%, a surplus above it.", group: "Supply and use", freq: "M", unit: "%" },
  receipts: { name: "Net receipts", about: "Barrels from other regions less barrels sent to them.", group: "Supply and use", freq: "M", unit: "kb/d" },
  tightness: { name: "Tightness score", about: "BARREL's score from 0 to 100, worked out from reported figures. High means tight.", group: "BARREL's own work", freq: "W", unit: "", evidence: "estimated" },
  next: { name: "Expected stock change", about: "BARREL's estimate for the next weekly report, less the stocks in the last one.", group: "BARREL's own work", freq: "W", unit: "MMbbl", evidence: "estimated" },
  ahead: { name: "Forecast stock change, 4 weeks", about: "BARREL's forecast for the report four weeks after the last one, less the stocks in the last one.", group: "BARREL's own work", freq: "W", unit: "MMbbl", evidence: "estimated" },
  scenario: { name: "Scenario: change in stocks", about: "Stocks on the last day of the active scenario, less the baseline of that day. It is the result of a model.", group: "BARREL's own work", freq: "W", unit: "MMbbl", evidence: "estimated" },
};
export const MEASURE_IDS = Object.keys(MEASURES) as MeasureId[];
export const isMeasure = (id: string | undefined): id is MeasureId => id !== undefined && id in MEASURES;

/** What a region makes itself and what it needs, in the words that fit the product. The server compares the same two for each. */
const BIOFUELS = ["ETHANOL", "BIODIESEL", "RENEWABLE_DIESEL", "OTHER_BIOFUELS"];
const sidesOf = (product: string) => (product === "CRUDE" ? { name: "Output against refinery runs", own: "field production", need: "refinery runs" }
  : BIOFUELS.includes(product) ? { name: "Production against use", own: "production", need: "blending and other use" } : { name: "Production against demand", own: "refinery production", need: "implied demand" });

/** Crude is not made in a refinery: EIA reports how much of it refineries use. */
export const nameOf = (id: MeasureId, product: string) => (id === "surplus" ? sidesOf(product).name : id === "production" && product === "CRUDE" ? "Refinery inputs" : MEASURES[id].name);
export function aboutOf(id: MeasureId, product: string): string {
  const { own, need } = sidesOf(product);
  if (id === "surplus") return `Own ${own} as a share of ${need}. Below 100% a region has a deficit and needs barrels from outside. Above 100% it has a surplus.`;
  return id === "production" && product === "CRUDE" ? "Crude that refineries process." : MEASURES[id].about;
}

/** Class of what a layer shows. The colours of the regions have the class of the measure behind them. */
export const classOf = (layer: LayerId, measure?: MeasureId | null): Evidence | undefined => (layer === "measure" && measure ? MEASURES[measure].evidence : undefined) ?? (LAYERS[layer] as LayerInfo).evidence;

// Colour

/** The same distance on both sides of the middle: 1, 3 and 5 steps away. */
const around = (step: number, middle = 0) => [-5, -3, -1, 1, 3, 5].map((k) => middle + k * step);
const upFrom = (first: number, step: number) => [0, 1, 2, 3, 4].map((k) => first + k * step);

/** A usual week and an unusual one for each product, in MMbbl: the outer step holds about one week in twenty. */
const WEEKLY: Record<string, number> = {
  CRUDE: 1, GASOLINE: 0.4, GASOLINE_BC: 0.5, CBOB: 0.4, RBOB: 0.3, GASOLINE_FIN: 0.2, GASOLINE_CONV: 0.2, DISTILLATE: 0.4, ULSD: 0.4, DIST_LS: 0.05, DIST_HS: 0.1,
  JET: 0.3, RESID: 0.2, ETHANOL: 0.1,
};

/** The smallest of 1, 2, 5, 10, 20 and so on that lets five steps reach most of the largest value. */
function stepFor(largest: number): number {
  if (!(largest > 0)) return 1;
  const goal = (largest * 0.75) / 5, zeros = 10 ** Math.floor(Math.log10(goal));
  // The small allowance keeps 0.2 * 5 from missing 1 by the last digit.
  return ([1, 2, 5, 10].find((k) => k * zeros * 1.000001 >= goal) ?? 10) * zeros;
}

/** Low stocks are red and high stocks are teal on every screen. A tight market is short of barrels, so it takes the red end. */
function scaleOf(id: MeasureId, product: string, largest: number): Scale {
  const { unit } = MEASURES[id];
  switch (id) {
    case "normal": return { colours: DEVIATION, edges: around(5), unit, ends: ["below normal", "above normal"] };
    // One scale for both, so the reader can hold what is expected against what happened.
    case "change": case "next": return { colours: DEVIATION, edges: around(WEEKLY[product] ?? 0.2), unit, ends: ["draw", "build"] };
    case "scenario": return { colours: DEVIATION, edges: around(stepFor(largest)), unit, ends: ["less", "more"] };
    case "ahead": return { colours: DEVIATION, edges: around(stepFor(largest)), unit, ends: ["draw", "build"] };
    // Close to 100% a region covers its own need, so the middle is grey there.
    case "surplus": return { colours: DEVIATION, edges: around(10, 100), unit, ends: ["deficit", "surplus"] };
    case "receipts": return { colours: DEVIATION, edges: around(stepFor(largest)), unit, ends: ["sends", "receives"] };
    case "tightness": return { colours: [DEVIATION[6], DEVIATION[5], DEVIATION[3], DEVIATION[1], DEVIATION[0]], edges: [20, 40, 60, 80], unit, ends: ["loose", "tight"] };
    case "days": return { colours: MAGNITUDE, edges: upFrom(10, 10), unit, ends: ["few", "many"] };
    case "cover": return { colours: MAGNITUDE, edges: upFrom(10, 5), unit, ends: ["few", "many"] };
    case "runs": return { colours: MAGNITUDE, edges: upFrom(75, 5), unit, ends: ["low", "high"] };
    default: { const step = stepFor(largest); return { colours: MAGNITUDE, edges: upFrom(step, step), unit, ends: ["small", "large"] }; }
  }
}

export function colourAt({ colours, edges }: Scale, value: number): string {
  const step = edges.findIndex((edge) => value < edge);
  return colours[step < 0 ? colours.length - 1 : step]!;
}

// Figures of one date

interface Figure { value: number | null | undefined; period?: string | null; ref?: string | null; detail?: string }

/** Measures that the answer about the regions holds. */
type Regional = Exclude<MeasureId, "tightness" | "next" | "ahead" | "scenario">;
const FIELD: Record<Regional, keyof Region> = {
  normal: "stocks", stocks: "stocks", change: "stocks", days: "days_supply", cover: "days_cover", runs: "utilization", production: "production",
  imports: "imports", exports: "exports", demand: "product_supplied", surplus: "production_cover", receipts: "net_receipts",
};
const isRegional = (id: MeasureId): id is Regional => id in FIELD;

const besideNormal = (pct: number | null | undefined) => (typeof pct === "number" ? `${delta(pct, "%")}% against normal` : undefined);

/** Where a region needs next to nothing, its production is many times that. In percent it would read like a mistake. */
const MANY = 1000;
const besideNeed = (value: number, product: string) => `${value < MANY ? "of " : ""}${sidesOf(product).need}`;

/** The figure itself, then a second line that says what stands behind it. */
function figureOf(id: Regional, region: Region, { product, monthly_period }: Answer): Figure {
  if (id === "surplus") return region.production_cover === null ? { value: null } : { value: region.production_cover, period: monthly_period, detail: besideNeed(region.production_cover, product) };
  const q = region[FIELD[id]] as Seasonal | null;
  if (!q) return { value: null };
  const { period: at, ref } = q, on = (word: string, v: number | null | undefined) => (typeof v === "number" ? `${delta(v, q.unit)} ${word}` : undefined);
  switch (id) {
    case "normal": return { value: q.deviation_pct, period: at, ref: ref && `${ref}~vs_avg`, detail: withUnit(q.value, q.unit) };
    case "stocks": return { value: q.value, period: at, ref, detail: besideNormal(q.deviation_pct) };
    case "change": return { value: q.change, period: at, ref: ref && `${ref}~change`, detail: `to ${withUnit(q.value, q.unit)}` };
    case "runs": case "production": case "imports": return { value: q.value, period: at, ref, detail: on("on the week", q.change) };
    case "days": case "cover": return { value: q.value, period: at, ref, detail: on("against normal", q.deviation) };
    default: return { value: q.value, period: at, ref, detail: on("on the year", q.yoy) };
  }
}

/** The forecast on the map looks so many weeks beyond the last report. The models have one for 1, 4, 8 and 12. */
const WEEKS_AHEAD = 4;

/** Figures by region that BARREL works out itself. */
function ownFigures(id: Exclude<MeasureId, Regional>, product: string, { board, nowcast, fans, result }: More): [string, Figure][] {
  switch (id) {
    case "ahead": return (fans ?? []).flatMap((f): [string, Figure][] => {
      const p = f.product === product ? f.points?.find(({ horizon }) => horizon === WEEKS_AHEAD) : undefined;
      return p ? [[f.region, { value: p.change, period: p.date, ref: p.value.ref, detail: `to ${withUnit(p.value.value, p.value.unit)}, forecast` }]] : [];
    });
    case "tightness": return (board?.cells ?? []).filter((c) => c.product === product).map((c) => [c.region, { value: c.score, period: board!.at, detail: c.band_label }]);
    case "next": return (nowcast?.rows ?? []).filter((r) => r.measure === "stocks" && r.product === product && r.estimate)
      .map(({ region, change, unit, estimate }) => [region, { value: change, period: estimate!.period, ref: estimate!.ref, detail: `to ${withUnit(estimate!.value, unit)}, estimate` }]);
    case "scenario": {
      const cells = (result?.overlay.cells ?? []).filter((c) => c.product === product), period = result?.overlay.end;
      // A region that the scenario leaves alone keeps its stocks. That is a result, and not "no data".
      const still = cells.length ? ["P1", "P2", "P3", "P4", "P5"].filter((r) => !cells.some((c) => c.region === r)) : [];
      return [...cells.map((c): [string, Figure] => [c.region, { value: c.end_change, period, detail: `to ${withUnit(c.end_level, "MMbbl")}, scenario` }]), ...still.map((r): [string, Figure] => [r, { value: 0, period, detail: "no change, scenario" }])];
    }
  }
}

const isSigned = (id: MeasureId) => id === "normal" || id === "change" || id === "receipts" || id === "next" || id === "ahead" || id === "scenario";

function textOf(id: MeasureId, value: number): string {
  const { unit } = MEASURES[id];
  if (id === "tightness") return num(value, "", 0);
  if (id === "surplus" && value >= MANY) return `${num(value / 100, "", 0)} times`;
  if (!isSigned(id)) return withUnit(value, unit);
  return unit === "%" ? `${delta(value, unit)}%` : `${delta(value, unit)} ${unit}`;
}

/** Parts of the East Coast that EIA reports on their own, but only for stocks. */
const EAST = ["P1A", "P1B", "P1C"];
/** The regions that carry a colour: the three parts of the East Coast if any of them has a figure, or else the whole. */
function areasOf(has: (region: string) => boolean): string[] {
  return [...(EAST.some(has) ? EAST : ["P1"]), "P2", "P3", "P4", "P5"];
}

/** Put figures, texts and colours together. A region without a value is left out, and the map writes "no data" there. */
function assemble(id: MeasureId, product: string, figures: Map<string, Figure>, scale?: Scale): ShownMeasure {
  const known = (region: string) => typeof figures.get(region)?.value === "number";
  const areas = areasOf(known).filter(known), values = areas.map((r) => figures.get(r)!.value!);
  const used = scale ?? scaleOf(id, product, Math.max(0, ...values.map(Math.abs)));
  const periods = areas.map((r) => figures.get(r)!.period).filter((p) => typeof p === "string").sort(), shared = periods.at(-1) ?? null, { freq, unit } = MEASURES[id];
  const regions: Record<string, Reading> = {};
  for (const region of areas) {
    const { value, period: at = null, ref = null, detail } = figures.get(region)!, isOlder = at && shared && at < shared;
    regions[region] = {
      value: value!, text: textOf(id, value!), detail: [detail, isOlder && period(at, freq)].filter(Boolean).join(", ") || undefined, color: colourAt(used, value!), period: at, ref,
    };
  }
  const title = nameOf(id, product);
  return { id, title, scale: used, period: shared, regions, map: { title, unit, regions, ...(id === "scenario" && { isScenario: true }) } };
}

/** The measure on the date on screen. Null when the API has no figure for any region. */
export function readMeasure(id: MeasureId, answer: Answer, more: More = {}): ShownMeasure | null {
  const figures = new Map(isRegional(id) ? answer.regions.map((r): [string, Figure] => [r.id, figureOf(id, r, answer)]) : ownFigures(id, answer.product, more));
  const shown = assemble(id, answer.product, figures);
  return Object.keys(shown.regions).length ? shown : null;
}

/** Why the list does not offer a measure for a product, or null when it does. An estimate that has not loaded yet counts as offered. */
export function missingWhy(id: MeasureId, answer: Answer, { nowcast, fans, result, resting }: More = {}): string | null {
  if (id === "tightness") return null;
  if (id === "scenario") return result ? null : resting ? "A scenario starts from the latest data, so the past has none." : "No scenario is active.";
  if (id === "ahead") return !fans || fans.some((f) => f.available) ? null : fans.find((f) => f.reason)?.reason ?? "BARREL has no forecast for this product.";
  if (id === "next") return !nowcast || nowcast.rows.some((r) => r.measure === "stocks" && r.product === answer.product && r.region !== "US" && r.estimate) ? null : nowcast.reason ?? "BARREL makes no weekly estimate for this product.";
  const areas = answer.regions.filter((r) => r.id !== "US"), values = areas.map((r) => figureOf(id, r, answer).value);
  if (!values.some((v) => typeof v === "number")) return id === "surplus" ? "BARREL does not compare the two for parts of gasoline or for all petroleum, because the same barrel would count twice." : `EIA does not publish this for the regions${MEASURES[id].freq === "W" ? " every week" : ""}.`;
  // Crude and ethanol are used up in refineries and blending, so EIA counts nobody as their final user.
  return id === "demand" && !values.some((v) => v) ? "EIA counts no final use of this product. It becomes part of other fuels." : null;
}

// History, for playback

/** The weekly series behind a measure, as the API names them: "W.imports.DISTILLATE.P1". */
export const seriesOf = (id: "production" | "imports", answer: Answer): string[] => answer.regions.flatMap(({ id: region, [id]: q }) => {
  const key = q?.ref?.startsWith("series:W.") && region !== "US" ? q.ref.slice("series:".length).split("@")[0] : undefined;
  return key ? [key] : [];
});

/** Ten years of one measure that the playback answer does not hold. Weekly or monthly, one line for each region. */
export interface History { freq: "W" | "M"; dates: readonly string[]; regions: Record<string, readonly (number | null)[]> }

/** Measures whose history comes with the playback answer, on a scale that never changes. The others need a `History` or the scale of the map at rest. */
export const PLAYS_ALONE: readonly MeasureId[] = ["normal", "change", "runs"];

/** Position of the last entry on or before a date, or -1. */
export function lastBefore(dates: readonly string[], date: string): number {
  let lo = 0, hi = dates.length;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (dates[mid]! <= date) lo = mid + 1; else hi = mid; }
  return lo - 1;
}

/**
 * The measure in one week of history, on the scale it had when the reader pressed play. The measures that play alone have
 * a scale that never changes, so they need none.
 */
export function playMeasure(id: MeasureId, playback: Playback, week: number, scale?: Scale, history?: History | null): ShownMeasure {
  const figures = new Map<string, Figure>(), date = playback.dates[week]!;
  if (id === "normal" || id === "change" || id === "stocks") {
    for (const s of playback.stocks) {
      if (s.kind !== "region") continue;
      const now = s.values[week] ?? null, before = s.values[week - 1] ?? null;
      const value = id === "normal" ? s.deviation_pct[week] : id === "stocks" ? now : now === null || before === null ? null : now - before;
      figures.set(s.id, { value, period: date, detail: id === "stocks" ? besideNormal(s.deviation_pct[week]) : `${id === "change" ? "to " : ""}${withUnit(now, playback.unit)}` });
    }
  } else if (id === "runs") {
    for (const s of playback.utilization) figures.set(s.id, { value: s.values[week], period: date });
  } else if (history) {
    // A month counts from the day it has ended, the same as when the map stands still.
    const at = lastBefore(history.dates, history.freq === "M" ? periodAt(date, "M") : date), found = history.dates[at];
    // A gap is a gap: a figure that is weeks older than the date on screen does not stand in for it.
    const isFresh = found !== undefined && Date.parse(date) - Date.parse(found) < (history.freq === "M" ? 62 : 13) * 86_400_000;
    for (const [region, values] of Object.entries(history.regions)) {
      const value = isFresh ? values[at] : null;
      figures.set(region, { value, period: found, detail: id === "surplus" && typeof value === "number" ? besideNeed(value, playback.product) : undefined });
    }
  }
  return assemble(id, playback.product, figures, scale);
}
