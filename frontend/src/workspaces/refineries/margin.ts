import type { Calculation } from "@/app/store";
import { inSentence, num } from "@/ui/format";
import type { Economics } from "./data";
import type { CostId } from "./settings";

type Line = Economics["lines"][number];
type Item = Economics["products"][number];
export type Price = Economics["prices"][number];
export type Cost = Economics["costs"][number];

interface Sum { id: string; name: string; part: string; worth: number; usual: number; /** Dollars a day, in thousands. */ day: number }
/** One line of the margin sheet. From top to bottom the lines are one sum: what is sold, less what is bought, less what it costs to run. */
export type SheetRow =
  | { kind: "product" | "feed" | "crude"; id: string; name: string; part: string; kbd: number; pct: number; price: Price; worth: number; usual: number; above: number | null }
  | { kind: "input"; id: CostId; name: string; part: string; cost: Cost; worth: number | null; usual: number | null }
  | ({ kind: "cost" } & Sum) | ({ kind: "total" } & Sum);

const SELLS = "Sells", BUYS = "Buys", RUNS = "Runs", INPUTS = "Inputs";
/** Names that fit a narrow column. The tooltip has the server's own. */
export const BRIEF: Record<string, string> = {
  CRUDE: "Crude before freight", DISTILLATE: "Diesel, heating oil", RESID: "Fuel oil", LPG: "LPG", OTHER: "Sulfur and others", GASOIL_SALES: "Gasoil for sale",
  operating: "Operating cost", variable_pct: "Variable share, %", gas: "Natural gas, $/Mcf", power: "Power, c/kWh", credits: "RIN cost", turnaround: "Turnaround reserve", variable_cost: "Variable cost", other_variable: "Other variable cost", fixed_cost: "Fixed cost", crude: "Crude",
  "part.energy": "Of these: energy", "part.credits": "Of these: RINs", cash_low: "Cash margin, low end", cash_high: "Cash margin, high end",
};
const LEAST = 0.05;
/** A plant without a coker sells no coke. Such a line would say nothing, so it comes only with a volume, a usual one or a yield of the reader's own. */
const isSold = (x: Item, own: Record<string, number>) => x.kbd >= LEAST || Math.abs(x.usual_worth) >= 0.005 || x.id in own;

export function sheetOf(e: Economics, yields: Record<string, number> = {}): SheetRow[] {
  const line = (id: string) => e.lines.find((l) => l.id === id)!, price = (id: string) => e.prices.find((p) => p.id === id)!, cost = (id: CostId) => e.costs.find((c) => c.id === id)!;
  const item = (kind: "product" | "feed", part: string) => (x: Item): SheetRow => ({ kind, id: x.id, name: x.name, part, kbd: x.kbd, pct: x.pct_of_crude, price: price(x.id), worth: x.worth, usual: x.usual_worth, above: kind === "product" ? x.above_crude : null });
  const total = (id: string, part: string): SheetRow => { const l = line(id); return { kind: l.total ? "total" : "cost", id, name: l.name, part, worth: l.now, usual: l.usual, day: l.now_day }; };
  const input = (id: CostId, part: string, name?: string): SheetRow => { const c = cost(id); return { kind: "input", id, name: name ?? c.name, part, cost: c, worth: null, usual: null }; };
  const crude = line("crude"), way = line("transport"), moves = line("variable_cost");
  // Renewable fuel credits are the largest part of the costs that move, and nobody negotiates them. So they stand on a line of their own, and the next line holds the rest.
  const owed = e.lines.find((l) => l.id === "credits"), rest = owed ? { id: "other_variable", name: "Costs that move with throughput, without the credits", worth: moves.now - owed.now, usual: moves.usual - owed.usual, day: moves.now_day - owed.now_day } : { id: "variable_cost", name: moves.name, worth: moves.now, usual: moves.usual, day: moves.now_day };
  return [
    ...e.products.filter((x) => isSold(x, yields)).map(item("product", SELLS)), total("product_worth", SELLS),
    { kind: "crude", id: "CRUDE", name: crude.name, part: BUYS, kbd: e.crude_kbd, pct: 100, price: price("CRUDE"), worth: crude.now, usual: crude.usual, above: null },
    { ...(input("transport", BUYS, way.name) as SheetRow & { kind: "input" }), worth: way.now, usual: way.usual },
    ...e.feeds.filter((x) => x.kbd >= LEAST).map(item("feed", BUYS)), total("gross_margin", BUYS),
    ...(owed ? [{ ...(input("credits", RUNS) as SheetRow & { kind: "input" }), worth: owed.now, usual: owed.usual }] : []), { kind: "cost", part: RUNS, ...rest }, total("contribution_margin", RUNS), total("fixed_cost", RUNS), total("cash_margin", RUNS),
    // These figures make the two costs above. They stand below the result, so that the sum runs without a break and its end stays in view.
    input("operating", INPUTS), input("variable_pct", INPUTS), input("gas", INPUTS), input("power", INPUTS), input("turnaround", INPUTS),
  ];
}

/** BARREL has no figure for the credits of that time. The sum counts nothing for them, and the sheet must not call that a price of zero. */
export const isUnknown = (r: SheetRow) => r.kind === "input" && r.id === "credits" && !r.cost.source && !r.cost.yours;

/** The lines that are taken away. Their amounts print with a minus sign, so that the column adds up as it stands. */
export const isTaken = (r: SheetRow) => r.kind === "crude" || r.kind === "feed" || r.kind === "cost" || (r.kind === "input" && r.worth !== null);
export const signed = (r: SheetRow, value: number | null) => (value === null ? null : isTaken(r) ? -value : value);

/** How a result was worked out, with the lines above it. */
export function marginCalculation(e: Economics, id: string): Calculation {
  const line = (x: string) => e.lines.find((l) => l.id === x)!, l = line(id), unit = "$/bbl", input = (x: Line) => ({ label: x.name, value: x.now, unit });
  const parts: Record<string, [string, string[]]> = {
    gross_margin: ["Gross product worth \u2212 crude \u2212 transport of crude \u2212 other feeds", ["product_worth", "crude", "transport", "feeds"]],
    contribution_margin: ["Gross margin \u2212 costs that move with throughput", ["gross_margin", "variable_cost"]],
    cash_margin: ["Contribution margin \u2212 costs that stay", ["contribution_margin", "fixed_cost"]],
  };
  const known = parts[id];
  // The largest cost that moves with throughput is worth a line of its own in the explanation too.
  if (id === "contribution_margin" && e.lines.some((x) => x.id === "credits")) {
    const all = line("variable_cost"), owed = line("credits");
    return { title: `${l.name}, ${e.plant.name}`, value: l.now, unit, data_class: e.data_class, basis: "BARREL's server calculates this for each barrel of crude.", formula: "Gross margin \u2212 renewable fuel credits \u2212 other costs that move with throughput", inputs: [input(line("gross_margin")), { label: "Renewable fuel credits (RINs)", value: owed.now, unit }, { label: "Other costs that move", value: all.now - owed.now, unit }], note: e.proxies.text };
  }
  return {
    title: `${l.name}, ${e.plant.name}`, value: l.now, unit, data_class: e.data_class, basis: "BARREL's server calculates this for each barrel of crude.",
    formula: known?.[0] ?? "Each product's volume \u00d7 its price, added up, divided by the crude run", inputs: known ? known[1].map((x) => input(line(x))) : e.products.filter((p) => p.kbd >= LEAST).map((p) => ({ label: `${p.name}, ${num(p.pct_of_crude, "%")}% of crude at ${num(p.price, "$/bbl")}`, value: p.worth, unit })),
    note: e.proxies.text,
  };
}

/** The server writes a loss as "-$3.17" in its sentences. Figures on screen have a true minus sign. */
export const minus = (text: string) => text.replace(/-(?=\$)/g, "\u2212");

/** "Follows WTI: crude oil and gasoil." */
export const followers = (names: string[]) => (names.length ? `Moves with it: ${names.map(inSentence).join(", ")}` : "");

/** 42 gallons make a barrel, so a dollar a barrel is 2.381 cents a gallon. */
export const CENTS = 100 / 42;
export type Quote = "bbl" | "cents";
export const quoted = (bbl: number, quote: Quote) => (quote === "bbl" ? bbl : bbl * CENTS);
export const barrel = (value: number, quote: Quote) => (quote === "bbl" ? value : value / CENTS);
