import type { Schema } from "../../api/client";
import { num, shortDay, withUnit } from "../../ui/format";
import { evidenceOf, type MapInputs } from "../inputs";
import type { Evidence } from "../engine/types";
import { impactText } from "./impact";

/**
 * What each tank says, worked out from the inputs alone. Nothing here knows how a tank is drawn, so the tests can compare
 * every level and every written figure with the answer of the API.
 */

type Seasonal = Schema<"Seasonal">;

export interface Reading {
  /** "P1B", "CUSHING" or "SPR". */
  id: string;
  /** Places of the stock and of its five-year average between the lowest (0) and the highest (1) week of ten years. */
  level: number | null;
  /** Can lie below 0 or above 1: five special years are not bound to the range of ten. */
  average: number | null;
  /** What is written. It always belongs to one reported week, also while the liquid glides from one week to the next. */
  value: number | null;
  /** Percent above or below the five-year average for the same week. */
  deviation: number | null;
  week: string;
  low: number | null;
  high: number | null;
  /** All facts about the present week. Null while history plays. */
  stock: Seasonal | null;
  /** How long the stocks would last, by the line of the weekly balance. Null while history plays, and for hubs. */
  cover: Schema<"Cover"> | null;
  evidence: Evidence;
  ref: string | null;
  scenario: { base: number; value: number; baseLevel: number | null; day?: string } | null;
  /** The regions around it show a scenario, and this one has no result. Its text then says that the stock is a reported one. */
  isBeside?: boolean;
}

export interface Readings {
  product: string;
  unit: string;
  week: string;
  years: number;
  /** True while history plays. The liquid then follows the clock and needs no easing of its own. */
  isPlaying: boolean;
  items: Reading[];
}

/** Place of a value inside a range: 0 at its low end, 1 at its high end. */
export function placeIn(value: number | null | undefined, low: number | null, high: number | null): number | null {
  if (value === null || value === undefined || low === null || high === null || !(high > low)) return null;
  return (value - low) / (high - low);
}

/** The last week that has been reported at a moment of the playback. Rounding errors of the clock must not lose a week. */
export const reportedWeek = (week: number, count: number) => Math.min(Math.max(Math.floor(week + 1e-6), 0), count - 1);

/** Between two weeks. A missing week is never filled in from its neighbours. */
function glide(list: readonly (number | null)[], week: number, i: number): number | null {
  const a = list[i] ?? null, b = list[i + 1] ?? null;
  return a === null || b === null ? a : a + (b - a) * Math.min(Math.max(week - i, 0), 1);
}

type Source = Pick<MapInputs, "gauges" | "playback" | "scenario">;

/** Everything the tanks show now, or null while there is nothing to show. */
export function read({ gauges, playback, scenario }: Source): Readings | null {
  if (playback) {
    const { data, week } = playback, i = reportedWeek(week, data.dates.length), day = data.dates[i];
    if (!day) return null;
    return {
      product: data.product, unit: data.unit, week: day, years: data.range_years, isPlaying: true,
      items: data.stocks.map((s): Reading => ({
        id: s.id, level: glide(s.fill, week, i), average: glide(s.average_fill, week, i), value: s.values[i] ?? null, deviation: s.deviation_pct[i] ?? null,
        week: day, low: s.low, high: s.high, stock: null, cover: null, evidence: "observed", ref: s.key ? `series:${s.key}@${day}` : null, scenario: null,
      })),
    };
  }
  if (!gauges) return null;
  const { product, unit, period, range_years } = gauges, isModel = !!scenario && Object.keys(scenario.stocks).length > 0;
  return {
    product, unit, week: period, years: range_years, isPlaying: false,
    items: gauges.gauges.map((g): Reading => {
      const impact = scenario?.stocks[g.id], level = g.stock ? g.fill : null;
      return {
        id: g.id, average: g.average_fill, value: g.stock?.value ?? null, deviation: g.stock?.deviation_pct ?? null, week: g.stock?.period ?? period,
        low: g.low, high: g.high, stock: g.stock, cover: g.cover, evidence: g.stock ? evidenceOf(g.stock.data_class) : "observed", ref: g.stock?.ref ?? null,
        level: impact ? placeIn(impact.scenario, g.low, g.high) ?? level : level,
        scenario: impact ? { base: impact.base, value: impact.scenario, baseLevel: placeIn(impact.base, g.low, g.high), day: scenario!.day } : null, isBeside: isModel && !impact,
      };
    }),
  };
}

/**
 * Move the levels of a reading along with the playback, without building it again. False when another week has been
 * reached or other data has arrived: then everything has to be read again, text included.
 */
export function follow({ data, week }: NonNullable<MapInputs["playback"]>, readings: Readings): boolean {
  const i = reportedWeek(week, data.dates.length);
  if (data.dates[i] !== readings.week || data.product !== readings.product || data.stocks.length !== readings.items.length) return false;
  data.stocks.forEach((s, k) => {
    const item = readings.items[k]!;
    item.level = glide(s.fill, week, i);
    item.average = glide(s.average_fill, week, i);
  });
  return true;
}

// Words

const UP = "\u2191", DOWN = "\u2193";

/** How much a text beside a tank says. A small map has room for less, and the card says the rest. */
export type Form = "whole" | "short" | "tiny";

/** "↓ 27.5% vs 5-yr avg", and less of it on a small map. A gap that rounds to nothing gets no arrow. */
export function deviationText(percent: number | null, form: Form = "whole"): string {
  if (percent === null) return form === "whole" ? "no 5-yr average" : "no average";
  const text = num(Math.abs(percent), "%");
  return `${/[1-9]/.test(text) ? `${percent < 0 ? DOWN : UP} ` : ""}${text}%${{ whole: " vs 5-yr avg", short: " vs avg", tiny: "" }[form]}`;
}

/**
 * The figure and the lines below it, as they stand beside the tank. In a scenario the reported stock stays in view under the
 * two figures of the model. `least` takes the place of both lines where a map has no room for them. A region that the scenario
 * does not cover says "Reported" (on the smallest maps "now") instead of its gap to the average, whose arrow would pass for an
 * effect of the scenario.
 */
export function textOf({ value, deviation, scenario, week, isBeside }: Reading, unit: string, form: Form = "whole"): { main: string; second?: string; third?: string; least?: string } {
  if (scenario) {
    const { main, second, brief, only: least } = impactText(scenario, unit), stock = num(value, unit), isWhole = form === "whole";
    return { main, least, second: isWhole ? second : brief, third: value === null ? (isWhole ? "No stock is reported" : "None reported") : `Reported ${stock}${isWhole ? ` on ${shortDay(week)}` : ""}` };
  }
  if (value === null) return { main: "no data" };
  return { main: withUnit(value, unit), second: isBeside ? { whole: `Reported on ${shortDay(week)}`, short: "Reported", tiny: "now" }[form] : deviationText(deviation, form) };
}

/** Every digit that EIA reported, for tooltips: it counts stocks in thousand barrels. Beside the tank they are rounded like every stock in BARREL. */
export const exact = (value: number | null | undefined, unit: string) =>
  value === null || value === undefined ? "no data" : withUnit(value, unit, unit === "MMbbl" ? 3 : undefined);
