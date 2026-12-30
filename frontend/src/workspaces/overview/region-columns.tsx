import type { CSSProperties } from "react";
import { watchColumn, type Watchlist } from "@/app/watch";
import type { Calculation } from "@/app/store";
import type { Schema } from "@/api/client";
import { day, delta, month, num, Sparkline, withUnit, type Column } from "@/ui";
import { againstAverage, barLimit, EXTRAS, keyOf, outside, WIDTH, type Extra, type Region } from "./facts";
import s from "./overview.module.css";

const NO_PARTS = "EIA publishes this for whole PADDs only.";
/** Codes as traders say them: "1A" for New England. The country and the hubs need none. */
const code = (id: string) => (/^P\d/.test(id) ? id.slice(1) : "");
/** Part of the region above it. */
const isPart = (id: string) => /^P\d[A-Z]$/.test(id) || id === "CUSHING";
export const isPlace = (id: string) => id === "US" || code(id) !== "";
/** More days than this say only that hardly anybody in the region uses the product. */
const MANY = 999;
const WIDTHS = Object.fromEntries(EXTRAS) as Record<Extra, number>;

type Line = Schema<"Line">;
export interface RegionFigures {
  rows: Region[];
  /** Product on screen, by id and by name. */
  product: string;
  name: string;
  /** Month of the monthly figures. */
  monthly: string | undefined;
  /** A year of stocks for each region, and the tightness scores with their week. Both come later than the rest. */
  lines: Line[] | undefined;
  score: ReadonlyMap<string, Schema<"TightnessCell">>;
  scoresAt: string | undefined;
  offered: Record<Extra, boolean>;
  /** Width of the stocks: more for figures in thousands. */
  stocks: number;
  /** The scenario that the reader shows everywhere, and what it does to the stocks of each region. */
  scenario: { name: string; day: string; cells: ReadonlyMap<string, Schema<"ScenarioOverlayCell">> } | null;
  list: Watchlist;
}

/** Every column that has figures for the product. The table then leaves out those that find no room. */
export function regionColumns({ rows, product: shown, name, monthly, lines, score, scoresAt, offered, stocks: stocksWide, scenario, list }: RegionFigures): Column<Region>[] {
  const isCrude = shown === "CRUDE";
  const limit = barLimit(rows.map((r) => r.stocks?.deviation_pct)), years = new Map(lines?.map((l) => [l.key ?? l.id, l])), lineOf = (r: Region) => years.get(keyOf(r.stocks?.ref) ?? ""), of = monthly ? month(monthly) : "", use = (r: Region) => (isCrude ? r.production : r.product_supplied);
  // Hubs and the reserve are stocks only. Their other cells stay empty, because nothing is missing there.
  const only = (r: Region, text: string) => (isPlace(r.id) ? text : ""), why = (r: Region, isThere: boolean) => (isThere || !isPlace(r.id) ? undefined : NO_PARTS);
  const all: (Column<Region> | false)[] = [
    { id: "region", header: "Region", width: WIDTH.name, grow: 1, value: (r) => r.name, cell: (r) => <span className={s.region} data-part={isPart(r.id) || undefined}><small>{code(r.id)}</small><span data-tip-cut={r.name}>{r.id === "US" ? r.name : r.short}</span></span> },
    { id: "stocks", header: "Stocks", about: `Stocks at the end of the week, million barrels${isCrude ? ". Commercial stocks only, except in the row of the reserve" : ""}`, unit: "MMbbl", hideUnit: true, width: stocksWide, value: (r) => r.stocks?.value, lineage: (r) => r.stocks?.ref },
    { id: "change", header: "Change", about: "Change on the week, million barrels", unit: "MMbbl", hideUnit: true, width: WIDTH.change, change: true, value: (r) => r.stocks?.change, lineage: (r) => r.stocks?.ref && `${r.stocks.ref}~change` },
    !!scenario && {
      id: "scenario", header: `Scenario, change in stocks by ${day(scenario.day)}`, head: "Scenario", about: `${scenario.name}: stocks on ${day(scenario.day)}, less the baseline of that day, million barrels. The result of a model`, data_class: "SCENARIO", unit: "MMbbl", hideUnit: true, width: WIDTH.scenario, change: true,
      value: (r) => scenario.cells.get(r.id)?.end_change, text: (r) => (scenario.cells.has(r.id) ? delta(scenario.cells.get(r.id)!.end_change, "MMbbl") : ""), tip: (r) => { const c = scenario.cells.get(r.id); return c ? `${withUnit(c.end_level, "MMbbl")} instead of ${withUnit(c.end_level - c.end_change, "MMbbl")}` : isPlace(r.id) ? "Scenarios work on whole PADDs." : undefined; },
    },
    {
      id: "normal", header: "Against five-year average", head: "vs 5-yr, %", about: `Stocks against the average of the same week in the last five years, percent. A full bar is ${limit}%`, unit: "%", hideUnit: true, width: WIDTH.normal, change: true,
      value: (r) => r.stocks?.deviation_pct, lineage: (r) => (typeof r.stocks?.deviation_pct === "number" ? () => againstAverage(r, name) : null), cell: (r) => <Apart value={r.stocks?.deviation_pct} limit={limit} />,
    },
    offered.year && { id: "year", header: "One year", head: "1 year", about: "Stocks over the last 52 weeks. Each line fills its own height", width: WIDTHS.year, align: "left", value: () => null, tip: (r) => rangeOf(lineOf(r)), cell: (r) => { const line = lineOf(r); return line && <Sparkline values={line.values} width={42} height={17} label={`${r.short}, 52 weeks to ${withUnit(r.stocks?.value, "MMbbl")}`} />; } },
    score.size > 0 && {
      id: "score", header: "Tightness", about: "BARREL's tightness score. 0 is loose and 100 is tight, against the same weeks of the last five years", width: WIDTH.score, digits: 0, value: (r) => score.get(r.id)?.score,
      tone: (r) => ({ very_tight: "lower", tight: "low", very_loose: "higher", loose: "high" } as const)[score.get(r.id)?.band ?? ""],
      text: (r) => (score.has(r.id) ? num(score.get(r.id)!.score, "", 0) : ""), tip: (r) => { const c = score.get(r.id); return c && `${c.band_label}. ${delta(c.change_1w, "", 0)} points on the week`; }, lineage: (r) => (score.has(r.id) ? `score:tightness.${shown}.${r.id}@${scoresAt}` : null),
    },
    offered.utilization && { id: "utilization", header: "Refinery utilization", head: "Util., %", about: "Refinery utilization in the week, percent of capacity", unit: "%", width: WIDTHS.utilization, value: (r) => r.utilization?.value, lineage: (r) => r.utilization?.ref, text: (r) => only(r, num(r.utilization?.value, "%")), tip: (r) => why(r, !!r.utilization) },
    offered.use && isCrude && { id: "use", header: "Refinery runs", head: "Runs", about: "Crude that refineries ran in the week, thousand barrels a day", unit: "kb/d", width: WIDTHS.use, value: (r) => use(r)?.value, lineage: (r) => use(r)?.ref, text: (r) => only(r, num(use(r)?.value, "kb/d")), tip: (r) => why(r, !!use(r)) },
    // The figures of the month step back: they are older than the rest.
    offered.days && {
      id: "days", header: `Days of supply, ${of}`, head: "Days", about: `Days of supply in ${of}: stocks over daily demand in the region. EIA gives demand by region once a month`, unit: "days", width: WIDTHS.days, quiet: true, value: (r) => r.days_supply?.value, lineage: (r) => r.days_supply?.ref,
      text: (r) => only(r, (r.days_supply?.value ?? 0) > MANY ? `>${MANY}` : num(r.days_supply?.value, "days")), tip: (r) => why(r, !!r.days_supply) ?? daysOf(r),
    },
    offered.use && !isCrude && {
      id: "use", header: `Implied demand, ${of}`, head: "Demand", about: `Implied demand in ${of}, thousand barrels a day. EIA works it out from the other lines of the balance. Nobody measures it`, unit: "kb/d", width: WIDTHS.use, quiet: true,
      value: (r) => use(r)?.value, lineage: (r) => use(r)?.ref, text: (r) => only(r, num(use(r)?.value, "kb/d")), tip: (r) => why(r, !!use(r)),
    },
    offered.outside && {
      id: "outside", header: `Supply from outside, ${of}`, head: "Outside, %", about: `Share of the region's supply in ${of} that came from other regions and from abroad`, unit: "%", width: WIDTHS.outside, digits: 0, quiet: true,
      value: outside, lineage: (r) => (outside(r) === null ? null : () => fromOutside(r, name, of)), text: (r) => only(r, num(outside(r), "%", 0)), tip: (r) => (outside(r) === null ? why(r, false) : `Other regions ${withUnit(r.receipts_share ?? 0, "%", 0)}, imports ${withUnit(r.import_share ?? 0, "%", 0)}`),
    },
    watchColumn(list, (r) => (r.id === "SPR" ? null : `stocks.${shown}.${r.id}`)),
  ];
  return all.filter((c) => c !== false);
}

/** What a figure of days leaves out: hardly any use, or the barrels that a region sends away. */
function daysOf({ days_supply: own, days_cover: all }: Region): string | undefined {
  const few = (own?.value ?? 0) > MANY ? `${num(own!.value, "days", 0)} days, because the region hardly uses any` : "", sent = typeof all?.value === "number" && typeof own?.value === "number" && Math.abs(all.value - own.value) >= 0.05 ? `${num(all.value, "days")} days when exports and shipments to other regions count as well` : "";
  return [few, sent].filter(Boolean).join(". ") || undefined;
}

/** A figure and its distance from zero. The bars of a table share one scale. */
function Apart({ value, limit }: { value: number | null | undefined; limit: number }) {
  const share = typeof value === "number" ? Math.max(-1, Math.min(1, value / limit)) : 0;
  return <span className={s.apart}><span className={s.bar} style={{ "--from": `${50 + Math.min(0, share) * 50}%`, "--long": `${Math.abs(share) * 50}%` } as CSSProperties} data-low={share < 0 || undefined} /><span className={s.figure}>{delta(value, "%")}</span></span>;
}

const fromOutside = (r: Region, product: string, period: string): Calculation => ({
  title: `${product} from outside, ${r.name}, ${period}`, value: outside(r), unit: "%", formula: "Share that other regions send + share that imports bring", basis: "BARREL's server works out both shares from EIA's monthly balance: each line over the region's whole supply.",
  inputs: [{ label: "From other regions", value: r.receipts_share, unit: "%" }, { label: "Imports", value: r.import_share, unit: "%" }], note: "What other regions send counts in full. What the region itself sends away is not taken off.",
});

/** "Lowest 23.1 on 1 May 2026, highest 31.2 MMbbl on 2 Jan 2026" */
function rangeOf(line: { dates: string[]; values: (number | null)[]; unit: string } | undefined): string | undefined {
  if (!line) return undefined;
  const known = line.values.flatMap((v, i) => (v === null ? [] : [{ v, date: line.dates[i]! }]));
  if (known.length < 2) return undefined;
  const low = known.reduce((a, b) => (b.v < a.v ? b : a)), high = known.reduce((a, b) => (b.v > a.v ? b : a));
  return `Lowest ${num(low.v, line.unit)} on ${day(low.date)}, highest ${withUnit(high.v, line.unit)} on ${day(high.date)}`;
}
