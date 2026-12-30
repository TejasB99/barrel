import type { Schema } from "@/api/client";
import { parseNumber } from "@/ui/fields";
import { num } from "@/ui/format";

/** A price is written in one of three units. The API uses the same three keys. */
export type UnitKey = "bbl" | "gal" | "cents";
export type PriceUnit = "$/bbl" | "$/gal" | "c/gal";
export const UNITS: Record<UnitKey, PriceUnit> = { bbl: "$/bbl", gal: "$/gal", cents: "c/gal" };
export const UNIT_KEYS: UnitKey[] = ["bbl", "gal", "cents"];
export const keyOf = (unit: string): UnitKey => UNIT_KEYS.find((k) => UNITS[k] === unit) ?? "cents";

/** A lump sum in dollars for the whole cargo is the fourth way to quote a cost. */
export type MoneyUnit = UnitKey | "usd";
export interface Amount { value: number; unit: MoneyUnit }

export const PRICES = ["origin", "destination"] as const;
export const COSTS = ["freight", "tariff", "terminal", "storage", "other", "quality"] as const;
export const NUMBERS = ["transit", "hold", "loss", "rate", "lender", "volume"] as const;
export type AmountName = (typeof PRICES)[number] | (typeof COSTS)[number];
export type NumberName = (typeof NUMBERS)[number];

/** What the reader entered. Anything absent was not entered, which is different from zero. */
export type Deal = Partial<Record<AmountName, Amount>> & Partial<Record<NumberName, number>> & {
  /** The destination price is for the day of sale, not for today. */
  forward?: boolean;
  /** Interest on a year of 360 days, as many dollar loans use. */
  year360?: boolean;
  /** A pipeline trip with a filed tariff, by its id. It fills the tariff, the days and the losses that the reader leaves out. */
  pipe?: string;
};

const AMOUNTS: readonly string[] = [...PRICES, ...COSTS];
const LETTER: Record<MoneyUnit, string> = { bbl: "b", gal: "g", cents: "c", usd: "d" };
const UNIT_OF = Object.fromEntries(Object.entries(LETTER).map(([unit, letter]) => [letter, unit])) as Record<string, MoneyUnit>;

/** Read a worksheet from the address: "freight-9.5c_transit-10". Parts that make no sense are left out. */
export function parseDeal(text: string): Deal {
  const deal: Deal = {};
  for (const part of text.split("_")) {
    const pipe = /^pipe-([A-Z0-9-]+)$/.exec(part)?.[1];
    if (pipe) deal.pipe = pipe;
    const [, name = "", digits = "", letter = ""] = /^([a-z]+[0-9]*)-(-?\d*\.?\d+)([bgcd]?)$/.exec(part) ?? [], value = Number(digits);
    if (!name || !Number.isFinite(value)) continue;
    if (AMOUNTS.includes(name) && letter) deal[name as AmountName] = { value, unit: UNIT_OF[letter]! };
    else if ((NUMBERS as readonly string[]).includes(name) && !letter) deal[name as NumberName] = value;
    else if (name === "forward" && value === 1) deal.forward = true;
    else if (name === "year360" && value === 1) deal.year360 = true;
  }
  return deal;
}

export function formatDeal(deal: Deal): string {
  const parts = [
    ...[...PRICES, ...COSTS].flatMap((n) => { const a = deal[n]; return a ? [`${n}-${a.value}${LETTER[a.unit]}`] : []; }),
    ...NUMBERS.flatMap((n) => (deal[n] === undefined ? [] : [`${n}-${deal[n]}`])),
    ...(deal.forward ? ["forward-1"] : []), ...(deal.year360 ? ["year360-1"] : []), ...(deal.pipe ? [`pipe-${deal.pipe}`] : []),
  ];
  return parts.join("_");
}

/** Costs and terms that fit any move. Typed prices belong to one route and one day, and a pipeline belongs to one route. */
export function reusable({ origin: _, destination: __, forward: ___, pipe: ____, ...costs }: Deal): Deal {
  return costs;
}

/** A place in the worksheet: a number on its own, or an amount in the column of one unit. */
export type Cell = NumberName | `${AmountName}.${MoneyUnit}`;

/** The worksheet after a cell takes a new text. Null if the text is not a number. An empty cell means "not entered". */
export function enter(deal: Deal, cell: Cell, text: string): Deal | null {
  const [name, unit] = cell.split(".") as [AmountName | NumberName, MoneyUnit | undefined], clean = text.trim().replace(/^\$/, "").replace(/%$/, "");
  if (!clean) { const { [name]: _, ...rest } = deal; return rest; }
  // A comma stands between thousands, and only a cargo has those. "9,5" is not 95: ask again.
  const value = clean.includes(",") && unit !== "usd" && name !== "volume" ? null : parseNumber(clean);
  // More digits than this would not survive the address bar, and no market quotes them.
  return value === null || Math.abs(value) > 1e12 ? null : { ...deal, [name]: unit ? { value: Number(value.toFixed(6)), unit } : Number(value.toFixed(6)) };
}

const PER_BARREL: Record<UnitKey, (v: number) => number> = { bbl: (v) => v, gal: (v) => v * 42, cents: (v) => v * 0.42 };
const FROM_BARREL: Record<UnitKey, (v: number) => number> = { bbl: (v) => v, gal: (v) => v / 42, cents: (v) => v / 0.42 };

/** One typed amount in another unit. 42 US gallons make a barrel. A lump sum needs the size of the cargo. */
export function convert({ value, unit }: Amount, to: MoneyUnit, volume?: number): number | null {
  if (unit === to) return value;
  if ((unit === "usd" || to === "usd") && !volume) return null;
  const barrel = unit === "usd" ? value / volume! : PER_BARREL[unit](value);
  return to === "usd" ? barrel * volume! : FROM_BARREL[to](barrel);
}

/** Decimals for one unit: never fewer than the unit needs, and never fewer than were typed. */
const DIGITS: Record<MoneyUnit, number> = { bbl: 2, gal: 4, cents: 2, usd: 0 };
export const unitName = (unit: MoneyUnit) => (unit === "usd" ? "$" : UNITS[unit]);
const typedPlaces = (v: number) => (String(Math.abs(v)).split(".")[1] ?? "").length;
export const money = (value: number | null | undefined, unit: MoneyUnit) => (value === null || value === undefined ? "" : num(value, "", DIGITS[unit]));

/** What a cell shows when nobody is typing in it. */
export function shown(deal: Deal, cell: Cell): string {
  const [name, unit] = cell.split(".") as [AmountName | NumberName, MoneyUnit | undefined];
  if (!unit) { const v = deal[name as NumberName]; return v === undefined ? "" : num(v, "", typedPlaces(v)); }
  const a = deal[name as AmountName];
  if (!a) return "";
  return a.unit === unit ? num(a.value, "", Math.max(DIGITS[unit], typedPlaces(a.value))) : money(convert(a, unit, deal.volume), unit);
}

/** "9.50 c/gal", or "$900,000" for a lump sum. */
export const amountText = (a: Amount) => (a.unit === "usd" ? `$${num(a.value, "", typedPlaces(a.value))}` : `${num(a.value, "", Math.max(DIGITS[a.unit], typedPlaces(a.value)))} ${UNITS[a.unit]}`);

/** The reader types both the name and the price of this side. */
export const OWN = "own";
export type Request = Schema<"ArbitrageRequest">;

/** The price that has to be typed before there is anything to work out. */
export function missing(deal: Deal, from: string, to: string): "origin" | "destination" | null {
  return from === OWN && !deal.origin ? "origin" : (to === OWN || deal.forward) && !deal.destination ? "destination" : null;
}

/** The question for the server. Dates and units travel with it, so an answer can never be shown for another question. */
export function requestOf(deal: Deal, from: string, to: string, unit: PriceUnit, date: string | null): Request | null {
  if (missing(deal, from, to)) return null;
  const amount = (name: AmountName) => { const a = deal[name]; return a ? { value: a.value, unit: a.unit === "usd" ? ("$" as const) : UNITS[a.unit] } : null; };
  const side = (series: string, name: "origin" | "destination") => {
    const a = deal[name];
    // The server takes prices for each barrel or gallon only, so there is no lump sum here.
    return { series: series === OWN ? null : series, value: a ? a.value : null, unit: a && a.unit !== "usd" ? UNITS[a.unit] : ("c/gal" as const) };
  };
  return {
    origin: side(from, "origin"), destination: side(to, "destination"), basis: deal.forward ? "forward" : "spot",
    freight: amount("freight"), tariff: amount("tariff"), terminal: amount("terminal"), storage_per_month: amount("storage"), other: amount("other"), quality: amount("quality"),
    loss_pct: deal.loss ?? null, rate_pct: deal.rate ?? null, credit_margin_pct: deal.lender ?? null, day_count: deal.year360 ? 360 : 365,
    transit_days: deal.transit ?? null, storage_days: deal.hold ?? null, volume_bbl: deal.volume || null, route: deal.pipe ?? null, date, unit,
  };
}
