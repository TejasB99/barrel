import type { Schema } from "@/api/client";
import type { Offer, ProductMeta, RegionMeta, Vocab } from "@/app/meta";
import { inPlace } from "@/app/meta";
import { addDays, periodAt, stepPeriod } from "@/app/periods";
import type { Freq, Shared } from "@/app/store";
import { inSentence } from "@/ui/format";

export type Season = Schema<"SeasonalChart">;
export type Reading = Schema<"InventoryReading">;
export type Changes = Schema<"Changes">;
export type SameWeekTable = Schema<"SameWeekTable">;
export type SameWeek = Schema<"SameWeek">;
export type Comparison = Schema<"Comparison">;

/** What every panel is about. The server reads the same names. */
export interface Query {
  product: string;
  region: string;
  freq: Freq;
  at: string | null;
  /** How many earlier years define normal. */
  years: number;
  exclude_pandemic: boolean;
}

/** Put a period on screen, and with it another product or region if the click names one. */
export type Choose = (date: string, patch?: Partial<Shared>) => void;

/** What to say while one answer gives way to the next. `place` is the short name of the region, for a panel under a title that has the whole name. */
export interface Names { product: string; short: string; /** "Distillate stocks", or "Commercial crude stocks", which leave out the reserve. */ stocks: string; region: string; place: string }

export type Measure = "stocks" | "average" | "days";
export type View = "season" | "10" | "20" | "all";
export type Shade = "range" | "percentiles";
/** What the lower panel compares: regions or products over time, both on one date, or a small chart for each region. */
export type By = "region" | "product" | "market" | "charts";
export type Cell = "deviation_pct" | "percentile" | "robust_z";

export const RESERVE = "Crude is commercial stocks, without the Strategic Petroleum Reserve.";
/** Whether the figures on screen include the Strategic Petroleum Reserve. All of its sites are on the Gulf Coast, so other regions need no word on it. */
export const reserveNote = (product: string, region = "US") => (product === "CRUDE" ? RESERVE : product === "TOTAL" && (region === "US" || region === "P3") ? "Total petroleum includes the Strategic Petroleum Reserve." : "");
/** The line under a panel: the source and, after it, whole sentences. A source alone is a name and gets no full stop, as on every other screen. */
export const sourced = (source: string, ...notes: (string | false | null | undefined)[]) => { const said = notes.filter(Boolean); return `Source: ${source}${said.length ? `. ${said.join(" ")}` : ""}`; };
export const REPORT: Record<Freq, string> = { M: "EIA, Petroleum Supply Monthly", W: "EIA, Weekly Petroleum Status Report" };
/** Weeks and months that a quarter, a year and a heatmap cover. */
export const SPAN: Record<Freq, { quarter: number; year: number; heatmap: number }> = { M: { quarter: 3, year: 12, heatmap: 60 }, W: { quarter: 13, year: 52, heatmap: 104 } };

/** Earlier years in the table, each of which can be drawn on the lead chart. */
export const HISTORY = 20;

/** Where a window of recent periods ends: today (null) for as long as the date on screen is inside it. Older dates stand in the middle. */
export function windowEnd(at: string | null, latest: string, freq: Freq): string | null {
  const periods = SPAN[freq].heatmap, here = at ? periodAt(at, freq) : latest;
  return here > stepPeriod(latest, freq, -periods) ? null : stepPeriod(here, freq, Math.round(periods / 2));
}

/** The week that a month ends in. On its Friday the month is over, so a screen of that week names the month and not the one before. */
export const weekOf = (month: string) => periodAt(addDays(month, 6), "W");

/** The stock series to compare with earlier years, by the rule of `inventory_key` on the server. Crude leaves out the Strategic Petroleum Reserve. */
export const stockKey = ({ product, region, freq }: Pick<Query, "product" | "region" | "freq">) => `${freq}.${product === "CRUDE" ? "stocks_commercial" : "stocks_end"}.${product}.${region}`;
export const daysKey = ({ product, region, freq }: Pick<Query, "product" | "region" | "freq">) => `${freq}.days_supply.${product}.${region}`;

/**
 * Whether there are stocks for a choice. Balances stop at the PADDs, but EIA's monthly stocks go as far down as its weekly ones.
 * `few` is true while BARREL shows its small reference set, which has no months beyond those it names.
 */
export function published(product: ProductMeta, region: RegionMeta, freq: Freq, few = false): boolean {
  const weekly = product.stock_regions.includes(region.id);
  if (freq === "W" || (!few && !product.monthly_regions.length)) return weekly;
  return product.monthly_regions.includes(region.id) || (!few && region.level === "subpadd" && weekly);
}

const WORD: Record<Freq, string> = { M: "monthly", W: "weekly" };

/** Whether any region has stocks of a product at this frequency. Renewable diesel, for one, has none by week. */
export const hasAny = (vocab: Vocab, product: string, freq: Freq, few = false) => { const p = vocab.product(product); return !!p && vocab.regions.some((r) => published(p, r, freq, few)); };

/** The other frequency, if there are stocks for more regions in it, and what a button to it says. */
export function wider(vocab: Vocab, product: string, freq: Freq, few = false): Offer | null {
  const p = vocab.product(product), other: Freq = freq === "M" ? "W" : "M", count = (f: Freq) => (p ? vocab.regions.filter((r) => published(p, r, f, few)).length : 0);
  return count(other) > count(freq) ? { label: `Show ${WORD[other]}, ${count(other)} regions`, patch: { freq: other } } : null;
}

/** Why there are no stocks to show, and the nearest view that has them. `null` means that there are stocks. A gap in the small reference set says nothing about EIA. */
export function stockGap(vocab: Vocab, product: string, region: string, freq: Freq, few = false): { reason: string; fix?: Offer } | null {
  const p = vocab.product(product), r = vocab.region(region);
  const has = (x: RegionMeta, f: Freq) => !!p && published(p, x, f, few);
  if (!p || !r || has(r, freq)) return null;
  const name = inSentence(p.name), other: Freq = freq === "M" ? "W" : "M";
  const reason = `${few ? "BARREL's small reference set has no" : "EIA does not publish"} ${WORD[freq]} stocks of ${name}${name.includes(",") ? "," : ""} ${inPlace(r)}.`;
  const around = r.parent ? vocab.region(r.parent) : undefined, whole = vocab.region("US");
  // Closest first: the same place by the other frequency, then the region around it, then the country.
  const any = vocab.regions.find((x) => has(x, freq) || has(x, other));       // the small set has regions, but no country
  const tries: [RegionMeta | undefined, Freq][] = [[r, other], [around, freq], [around, other], [whole, freq], [whole, other], [any, freq], [any, other]];
  const hit = tries.find(([x, f]) => x && has(x, f));
  if (!hit?.[0]) return { reason };
  const [place, f] = hit, patch = { ...(place!.id !== region && { region: place!.id }), ...(f !== freq && { freq: f }) };
  const label = [place!.id === region ? "" : place!.id === "US" ? `the ${place!.name}` : place!.short, f === freq ? "" : WORD[f]].filter(Boolean).join(", ");
  return { reason, fix: { label: `Show ${label}`, patch } };
}
