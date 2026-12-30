import type { Schema } from "@/api/client";
import { addDays } from "@/app/periods";
import type { Calculation } from "@/app/store";
import { atStart, delta, inSentence, num, scoreDigits } from "@/ui/format";

export type Brief = Schema<"MorningBrief">;
export type Item = Schema<"BriefItem">;
export type Odds = Schema<"BriefOdds">;
/** What the table of regions shows of each one. */
export type Region = Pick<Schema<"RegionSummary">, "id" | "name" | "short" | "stocks" | "production" | "utilization" | "product_supplied" | "days_supply" | "days_cover" | "receipts_share" | "import_share">;

/**
 * How often a move this large comes: "1 in 74". Above four weeks in ten it is an ordinary week, and what no earlier week
 * matched has a true zero, "0 in 520".
 */
export function rarity({ percent, odds, compared }: Pick<Odds, "percent" | "odds" | "compared">): string {
  if (odds.startsWith("Not matched")) return `0 in ${compared}`;
  return percent > 40 ? "ordinary" : `1 in ${Math.round(100 / percent)}`;
}

/** Names short enough to stand in front of a line. The server's own name is used for a theme that is new here. */
const THEMES: Record<string, string> = { trade: "Trade", inventories: "Stocks", prices: "Prices", refining: "Refining", demand: "Demand", tightness: "Tightness", flows: "Flows" };
export const themeName = ({ theme, theme_label }: Pick<Item, "theme" | "theme_label">) => THEMES[theme] ?? theme_label;

/** The lines that count, theme by theme, in the server's order. */
export function linesOf({ items, themes }: Pick<Brief, "items" | "themes">, counts: (item: Item) => boolean): Item[] {
  const known = new Map(items.map((i) => [i.id, i]));
  return themes.flatMap((t) => t.items.flatMap((id) => known.get(id) ?? [])).filter(counts);
}

/** A product together with the one it belongs to and all of its parts: heating oil and ULSD are distillate, and RBOB is gasoline. */
export function familyOf(product: string, parentOf: (id: string) => string | null | undefined): string {
  const parent = parentOf(product);
  return parent ? familyOf(parent, parentOf) : product;
}

/**
 * A sentence for a list that has a column for what is usual: what happened, and the date only where it is another one. The
 * tooltip and the file keep the server's whole sentence.
 */
export const shortly = (sentence: string) => sentence.replace(/\.$/, "").replace(/ for the time of year$/, "").replace(/ (above|below) the usual \S+( \S+)?$/, " $1 usual")
  .replace(/, (when (it|they) usually|(more|less) than the usual) .*$/, "").replace(/ in the week to (\d+) ([A-Z][a-z]{2})[a-z]*$/, " ($1 $2)");

/**
 * The context of a line for a column beside it: since when a change was this large, and where the level stands. The first
 * sentence of the server only repeats how rare the change is. The tooltip has every word.
 */
export const backgroundOf = ({ context: [rare, ...more] }: Pick<Item, "context">) => (more.length ? more : rare ? [rare] : []).map((x) => atStart(x.replace(/^(It is|They are) /, "").replace(" for this week", ""))).join(" ");

/** What is usual beside a line: the middle change of these weeks of the year or, where the line is about a level, the middle level. */
export function usualOf({ id, kind, usual, normal }: Pick<Item, "id" | "kind" | "usual" | "normal">): { value: number; text: string; unit: string } | null {
  const q = kind === "level" ? normal : usual, isChange = kind === "change" || id.startsWith("alert.change");
  if (typeof q?.value !== "number") return null;
  return { value: q.value, text: (isChange ? delta : num)(q.value, q.unit, scoreDigits(q.unit)), unit: q.unit === "points" || (q.unit === "%" && isChange) ? "pts" : q.unit };
}

/** The measure of a line that BARREL can follow. An alert stands for the figure that raised it. */
export const watchId = (item: Pick<Item, "id" | "parts">, can: (id: string) => boolean): string | null => [item.id, item.id.replace(/^alert\./, ""), ...item.parts.map((p) => p.id)].find(can) ?? null;

/** The key of the series behind a figure: "series:W.stocks_end.DISTILLATE.P1@2026-12-18" stands for "W.stocks_end.DISTILLATE.P1". */
export const keyOf = (ref: string | null | undefined): string | null => /^series:(.+)@\d{4}-\d{2}-\d{2}$/.exec(ref ?? "")?.[1] ?? null;

/** The first week of the year that ends with `week`: 53 points, so that the first and the last are the same week of two years. */
export const yearBefore = (week: string) => addDays(week, -364);

/** Limit of a row of bars around zero: the next ten above the longest one, and never less than 20%. */
export const barLimit = (values: (number | null | undefined)[]) => Math.max(20, Math.ceil(Math.max(0, ...values.map((v) => Math.abs(v ?? 0))) / 10) * 10);

/** Stocks as a share above or below their average, with the two figures it comes from. */
export function againstAverage(r: Pick<Region, "stocks" | "name">, product: string): Calculation {
  const x = r.stocks!, years = x.years === 5 || !x.years ? "Five" : String(x.years);
  return {
    title: `${product} stocks against the ${inSentence(years)}-year average, ${r.name}`, value: x.deviation_pct ?? null, unit: "%", change: true, formula: `Stocks ÷ ${inSentence(years)}-year average − 1`,
    inputs: [{ label: "Stocks", value: x.value, unit: x.unit, ref: x.ref }, { label: `${years}-year average for the same week`, value: x.avg ?? null, unit: x.unit, ref: x.ref && `${x.ref}~avg` }],
  };
}

/** Share of a region's supply that comes from other regions and from abroad, in percent. Null where EIA balances no such region. */
export const outside = ({ receipts_share: receipts, import_share: imports }: Pick<Region, "receipts_share" | "import_share">) => (receipts === null && imports === null ? null : (receipts ?? 0) + (imports ?? 0));

/** A hub inside a region, or a stock beside the commercial ones, as a row of the same table. Only its stocks are known. */
export const hubRow = ({ id, name, stock }: Pick<Schema<"Gauge">, "id" | "name" | "stock">): Region => ({ id, name, short: id === "SPR" ? "Strategic reserve" : name.split(",")[0]!, stocks: stock, production: null, utilization: null, product_supplied: null, days_supply: null, days_cover: null, receipts_share: null, import_share: null });

/** Regions from east to west. Cushing stands under the Midwest, and the reserve at the end, because no total above includes it. */
export function withHubs(regions: Region[], gauges: Pick<Schema<"Gauges">, "gauges"> | undefined): Region[] {
  const hubs = gauges?.gauges.filter((g) => g.kind === "hub" && typeof g.stock?.value === "number").map(hubRow) ?? [], cushing = hubs.filter((h) => h.id === "CUSHING"), at = regions.findIndex((r) => r.id === "P2") + 1;
  return at ? [...regions.slice(0, at), ...cushing, ...regions.slice(at), ...hubs.filter((h) => h.id !== "CUSHING")] : regions;
}

/** Columns of the table of regions that are always there, with their widths: as wide as their headings or their figures. */
export const WIDTH = { name: 122, change: 53, normal: 74, score: 65, star: 26, scenario: 62 } as const;
/** What they leave free. Only the main products have a score, stocks in thousands of MMbbl are wider, and a scenario has a column while one is on. */
export const roomBeside = (width: number, stocks: number, hasScore: boolean, hasScenario = false) => width - stocks - WIDTH.name - WIDTH.change - WIDTH.normal - WIDTH.star - (hasScore ? WIDTH.score : 0) - (hasScenario ? WIDTH.scenario : 0);

/**
 * Columns that the table of regions leaves out where it is narrow, with their widths: the first to come back is the first
 * here. The name, the stocks and the score are always there. Where the product is used, and who depends on barrels from
 * outside, are questions that this screen has to answer, so the line of a year is the one that waits for more room.
 */
export const EXTRAS = [["days", 44], ["use", 57], ["outside", 70], ["utilization", 52], ["year", 58]] as const;
export type Extra = (typeof EXTRAS)[number][0];
export const isExtra = (id: string): id is Extra => EXTRAS.some(([extra]) => extra === id);
/** The columns that fit into the room beside the others. One that finds no room keeps the less important ones out as well. */
export function extrasFor(room: number, offered: (extra: Extra) => boolean): ReadonlySet<Extra> {
  const kept = new Set<Extra>();
  for (const [id, width] of EXTRAS) {
    if (!offered(id)) continue;
    if (width > room) break;
    kept.add(id);
    room -= width;
  }
  return kept;
}

/** From this width the changes and the watchlist stand side by side. */
export const WIDE = 1560;
/** What the lists need so that hardly a sentence is cut, and the least and the most that the table of regions can use. */
const LISTS = { one: 640, both: 1050, changes: 660 }, REGIONS = { least: 398, most: 685 };
/** Shares of the band under the map: the regions first, then the changes beside the watchlist. */
export function sharesFor(width: number): { regions: number; changes: number } {
  const regions = Math.min(REGIONS.most, Math.max(REGIONS.least, width - 1 - (width < WIDE ? LISTS.one : LISTS.both)));
  return { regions: regions / width, changes: LISTS.changes / LISTS.both };
}

/** The map says what is out of the ordinary, and offers its controls, from this height. */
const MAP = 384;
/**
 * Lines of a table that fit under the map, by the height of both. Nine show every region of a product with parts of the East
 * Coast, and twelve show every line that leads the brief. The map gets the rest, more than half of the window at each size.
 * In a low window, such as on a small laptop, the lists give up a few lines before the map loses its foot.
 */
export const linesFor = (height: number) => (height >= 940 ? 12 : Math.max(5, Math.min(9, Math.floor((height - 1 - MAP - 28 - 24) / 24))));
/** Height of the band under the map: the header of its panels, the heading of the table, and its lines. */
export const bandFor = (height: number) => 28 + 24 + 24 * linesFor(height);

// The scale of rarity

/** One week in how many. The scale is logarithmic, because one in 100 is as far from one in 10 as that is from every week. */
export const TICKS = [4, 10, 25, 100, 500];
const MOST = 521;
export const xOf = (times: number) => Math.log(Math.min(Math.max(times, 1), MOST)) / Math.log(MOST);
/** Above or below what is usual. */
export function wayOf({ kind, value, normal, change, usual }: Pick<Item, "kind" | "value" | "normal" | "change" | "usual">): 1 | -1 {
  const [now, then] = kind === "level" ? [value.value, normal?.value] : [change?.value, usual?.value];
  return (now ?? 0) >= (then ?? 0) ? 1 : -1;
}

/** Ground behind the odds: red for less than usual, teal for more, and only where one week in ten or fewer brought as much. */
export const toneOf = ({ percent }: Pick<Odds, "percent">, way: 1 | -1) => (percent >= 10 ? undefined : way > 0 ? (percent < 2 ? "higher" : "high") : percent < 2 ? "lower" : "low");

/** What says the same elsewhere: the whole country first, then every place where it was rare as well, then what moved with it. */
export const othersOf = ({ parts, also }: Pick<Item, "parts" | "also">, most = 3) =>
  [...parts.filter((p) => p.region === "US"), ...parts.filter((p) => p.region !== "US" && p.unusual.percent <= 25)].map((p) => p.sentence).concat(also).slice(0, most);

/** The lines of the balance explain a level of stocks. Around any other level, such as imports, they show what else moved. */
export const isAround = ({ kind, measure }: Pick<Item, "kind" | "measure">) => kind === "level" && measure !== "stocks";

/** Lines that explain a change, largest effect first in the server's order. One that rounds to nothing explains nothing. */
export const causes = ({ lines, effect_unit }: Pick<Item, "lines" | "effect_unit">, most = 4) =>
  lines.filter((l) => l.effect !== null && Math.abs(l.effect) >= (effect_unit === "kb/d" ? 0.5 : 0.005)).slice(0, most);

/** Distance from the five-year average: in points for a rate, in percent for everything else. Null if there is none. */
export function gapOf(seasonal: Schema<"Seasonal"> | null): { value: number; unit: "%" | "pts" } | null {
  if (!seasonal) return null;
  const { unit, deviation, deviation_pct: share } = seasonal;
  if (unit === "%" || unit === "points") return typeof deviation === "number" ? { value: deviation, unit: "pts" } : null;
  return typeof share === "number" ? { value: share, unit: "%" } : null;
}
