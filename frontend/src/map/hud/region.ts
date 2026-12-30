import { day, delta, period } from "@/ui/format";
import type { MapData } from "../data";
import type { Card } from "../engine/types";
import { REGIONS, isRegion, paddOf } from "../flat/regions";
import type { RegionMeasure } from "../inputs";
import { MEASURES, type MeasureId } from "../measures";
import { exact } from "../storage/levels";

const WEEKLY = "EIA, Weekly Petroleum Status Report", MONTHLY = "EIA, Petroleum Supply Monthly";
/** Where a figure of BARREL's own comes from, and what the reader must know about it. */
const OWN: Partial<Record<MeasureId, { source?: string; note: string; when?: (date: string) => string }>> = {
  tightness: { note: "The score is BARREL's own work, from reported figures." },
  next: { source: "BARREL's weekly estimate", note: "The expected change is an estimate. The figures under it are reported.", when: (d) => `week to ${day(d)}` },
  ahead: { source: "BARREL's forecast", note: "The forecast is BARREL's own work. The figures under it are reported.", when: (d) => `week to ${day(d)}` },
  scenario: { source: "BARREL's scenario model", note: "The scenario figure is the result of a model. The figures under it are reported.", when: (d) => `on ${day(d)}` },
};

/** The region around a part of the East Coast, or null. */
export const around = (code: string) => (code.length > 2 ? code.slice(0, 2) : null);

/**
 * Facts about the reporting region under the pointer. No hexagon has a figure of its own, so the card names the region
 * that the figures cover. They are the ones that the API sent. `week` is a week of the history while time runs. `given` is a
 * measure that the screen shades the regions with, in place of one of the list.
 */
export function regionCard(code: string, { regions, playback, measure }: Pick<MapData, "regions" | "playback" | "measure">, week: number | null, isMeasured: boolean, given?: RegionMeasure | null): Card | null {
  if (!isRegion(code)) return null;
  const { name } = REGIONS[code], padd = paddOf(code), wide = around(code), rows: Card["rows"] = [], sources = new Set<string>();
  const now = regions?.regions.find((r) => r.id === code)?.stocks ?? null, then = week === null ? null : playback?.stocks.find((s) => s.id === code);
  const unit = then ? playback!.unit : now?.unit ?? "MMbbl", stocks = then ? then.values[week!] ?? null : now?.value ?? null, date = then ? playback!.dates[week!]! : regions?.weekly_period;
  const change = then ? difference(stocks, then.values[week! - 1]) : now?.change ?? null, gap = then ? then.deviation_pct[week!] ?? null : now?.deviation_pct ?? null;

  const mine = isMeasured ? given?.regions[code] ?? given?.regions[wide ?? ""] : undefined;
  if (mine) rows.push({ name: given!.regions[code] ? given!.title : `${given!.title}, all of ${paddOf(wide!)}`, value: `${mine.text} ${given!.unit}`.trim(), detail: mine.detail });

  const shown = isMeasured ? measure : null, own = shown ? OWN[shown.id] : undefined;
  // Stocks as the measure would say the same as the line of stocks, only with fewer digits.
  if (shown && !(shown.id === "stocks" && shown.regions[code])) {
    // EIA reports most figures for the East Coast as a whole. The card then says that the figure covers all of it.
    const here = shown.regions[code], whole = here ? undefined : wide ? shown.regions[wide] : undefined, reading = here ?? whole, { freq } = MEASURES[shown.id];
    rows.push({
      name: whole ? `${shown.title}, all of ${paddOf(wide!)}` : shown.title, value: reading?.text ?? "no data",
      detail: [reading?.detail, reading?.period && (own?.when ? own.when(reading.period) : freq === "M" && period(reading.period, freq))].filter(Boolean).join(", ") || undefined,
    });
    if (!own) sources.add(freq === "M" ? MONTHLY : WEEKLY);
    else if (own.source) sources.add(own.source);
  }
  if (stocks !== null || shown?.id !== "stocks") rows.push({ name: "Stocks", value: exact(stocks, unit) });
  if (stocks !== null) {
    sources.add(WEEKLY);
    if (change !== null && shown?.id !== "change") rows.push({ name: "Change on the week", value: `${delta(change, unit, unit === "MMbbl" ? 3 : undefined)} ${unit}` });
    if (gap !== null && shown?.id !== "normal") rows.push({ name: "Against the five-year average", value: `${delta(gap, "%")}%` });
  }
  return {
    title: name, subtitle: `Reported for ${padd}`, evidence: own ? "estimated" : "observed", rows, note: own?.note,
    period: date ? `week to ${day(date)}` : undefined, source: [...sources].join("; ") || undefined, ref: (then ? null : now?.ref) ?? undefined,
  };
}

const difference = (a: number | null, b: number | null | undefined) => (a === null || typeof b !== "number" ? null : a - b);
