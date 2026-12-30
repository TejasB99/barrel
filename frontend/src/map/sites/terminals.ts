import { FROM } from "../engine/detail";
import { project } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import type { Card } from "../engine/types";
import type { World } from "../engine/world";
import { aside, FIRM, inland, type Land } from "./aside";
import { load, pointOf, type CrudeTerminalFields, type Feature, type ProductTerminalFields, type ReserveFields } from "./files";
import { barrels, clean, marketName, perDay, siteName } from "./names";
import { alsoHere, paced, slug, type Site, type SiteGroup } from "./points";
import { loadRivers } from "./rivers";
import { shoreAt } from "./shore";
import { farm, farmSize, farmTurn, type Content } from "./tanks";

/**
 * Tank terminals for products and crude, and the four sites of the Strategic Petroleum Reserve.
 *
 * EIA gives the position of the product terminals but no capacity. The Bureau of Transportation Statistics gives capacities
 * for part of them and for the crude terminals. Where both list the same terminal, the map shows it once.
 */

const EIA = "U.S. Energy Information Administration, product terminals", BTS = "Bureau of Transportation Statistics, petroleum terminals";
const TANKS = "The tanks show how much the site can hold, not its layout or its stocks.";

/** The first word of a company: enough to see that two lists mean the same one. Tesoro Logistics became Andeavor Logistics in 2017. */
const brand = (operator: string) => (marketName(operator) ?? clean(operator)).toLowerCase().replace(/[^a-z0-9 ]/g, "").split(" ")[0]!.replace("andeavor", "tesoro");
/** Words that tell one place from another. */
const placeWords = (name: string) => clean(name).toLowerCase().split(/[^a-z0-9]+/).filter((w) => w && !/^(terminal|terminals|station|rack|storage|tank|farm|plant|refinery|dock|the|of|and)$/.test(w));

/** Whether two names of one company mean the same place: "East Hynes" and "East Hynes Terminal" do, "Carson Terminal 3" and "Marine Terminal 2" do not. */
function isOnePlace(a: string, b: string, km: number): boolean {
  const mine = placeWords(a), other = placeWords(b), number = (words: string[]) => words.find((w) => /^\d+$/.test(w)), [i, k] = [number(mine), number(other)];
  return (!i || !k || i === k) && (km < 0.5 || mine.some((w) => w !== i && other.includes(w)));
}

interface Terminal {
  x: number;
  y: number;
  operator: string;
  town: string;
  name: string;
  bbl?: number;
  products?: string;
  modes?: string;
  crude: boolean;
  product: boolean;
  note?: string;
  /** Which lists it comes from. */
  eia: boolean;
  bts: boolean;
}

/** One entry for each real terminal. Two entries less than `KM` apart are one when their capacities are equal, or when EIA gives none and both the company and the place agree. */
const KM = 2;
export function joinTerminals(products: readonly Feature<ProductTerminalFields>[], crude: readonly Feature<CrudeTerminalFields>[]): Terminal[] {
  const found = crude.map((f): Terminal => {
    const [lon, lat] = pointOf(f), [x, y] = project(lon!, lat!), p = f.properties;
    return { x, y, operator: p.operator, town: p.town, name: p.name, bbl: p.capacity_bbl, products: p.products, modes: p.modes, crude: true, product: false, eia: false, bts: true };
  });
  const both = [...found];
  for (const f of products) {
    const [lon, lat] = pointOf(f), [x, y] = project(lon!, lat!), p = f.properties;
    const near = both.map((t) => ({ t, km: Math.hypot(t.x - x, t.y - y) })).filter(({ km }) => km < KM).sort((a, b) => a.km - b.km);
    // The same capacity to the barrel gives a terminal away, also where the lists know it under an old and a new owner.
    const twin = near.find(({ t, km }) => (p.capacity_bbl ? t.bbl === p.capacity_bbl : brand(t.operator) === brand(p.operator) && isOnePlace(p.name, t.name, km)))?.t;
    if (twin) {
      // EIA's list is the newer one, so it knows the present owner.
      Object.assign(twin, { product: true, eia: true }, marketName(twin.operator) !== marketName(p.operator) && { name: p.name, operator: p.operator });
      continue;
    }
    found.push({ x, y, operator: p.operator, town: "", name: p.name, bbl: p.capacity_bbl, products: p.products, modes: p.modes, crude: false, product: true, note: p.position_note, eia: true, bts: p.details_from === "BTS" });
  }
  return found;
}

/** Refineries with the same name as the terminal beside them. The terminal then says what it is. A test compares all names with the list of refineries. */
const REFINERIES = new Set(["Buckeye Corpus Christi", "Chevron El Segundo", "Chevron Pascagoula", "Ergon Vicksburg", "ExxonMobil Baton Rouge", "ExxonMobil Baytown", "ExxonMobil Beaumont", "Hartree Channelview",
  "Kinder Morgan Galena Park", "Magellan Corpus Christi", "PBF Paulsboro", "PBF Toledo", "Petro Star North Pole", "Phillips 66 Billings", "Targa Mont Belvieu", "Valero Benicia", "Valero Corpus Christi", "Valero Houston", "Valero Memphis"]);
export function terminalName(name: string, operator: string): string {
  const title = siteName(name, operator);
  return REFINERIES.has(title) ? `${title} Terminal` : title;
}

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function terminalSite(t: Terminal, land: Land): Site | null {
  const { world } = land, foot = footing(world, t.x, t.y);
  if (!foot) return null;
  const { bbl, crude, product } = t, name = terminalName(t.name, t.operator), id = `${slug(name)}-${Math.round(t.x * 10)}-${Math.round(t.y * 10)}`;
  const gases = /NGL|propane|butane/i.test(t.products ?? ""), holds: Content = crude && !product ? "crude" : gases && !/gasoline|distillate|refined|jet/.test(t.products ?? "") && bbl ? "gases" : crude ? "crude" : "products";
  const size = farmSize(bbl), hub = crude && (bbl ?? 0) >= HUB, { x, y, isDry } = foot;
  const markFrom = hub ? FROM.hubs : (bbl ?? 0) >= LARGE ? FROM.sites : FROM.smallTerminals, from = Math.max(markFrom, isDry ? 0 : FROM.closeUp), shift = inland(land, x, y, size, from);
  const rows: Card["rows"] = [{ name: "Storage capacity", value: bbl ? barrels(bbl) : "no data", detail: bbl ? undefined : "Neither public list gives one" }];
  if (t.products) rows.push({ name: "Handles", value: capital(t.products) });
  else rows.push({ name: "Handles", value: product ? "Refined products" : "Crude oil" });
  if (t.modes) rows.push({ name: "Reached by", value: capital(t.modes) });
  if (t.note) rows.push({ name: "Position", value: "Corrected", detail: t.note });
  const period = [t.eia && "Position: September 2021", t.bts && (t.eia ? "capacity: February 2021" : "As of February 2021")].filter(Boolean).join(", ");
  return {
    id, kind: "terminal", x, y, real: [t.x, t.y], ground: world.ground(x, y), size, tall: 0.55, glow: bbl ? 0.62 : 0.4, turn: farmTurn(id), parts: farm(id, bbl, holds, gases),
    from, markFrom, ...(shift && { shift, follows: true }),
    rank: 300 + (bbl ? Math.min(bbl / 1e5, 390) : 0) + (hub ? 300 : 0), ...((bbl ?? 0) >= STEPS_ASIDE && { others: aside(land, x, y, id, size, FROM.closeUp, (bbl ?? 0) >= HUB ? 3.2 : undefined) }),
    mark: { shape: "square", size: 5 + 11 * size, fill: crude ? "#a87454" : "#87959c", fillOpacity: 0.85, outline: crude ? "#d6a283" : "#c3ced3", width: 1 },
    name, detail: bbl ? barrels(bbl) : undefined, amount: bbl ? barrels(bbl) : "capacity: no data", weight: (bbl ?? 0) / 100,
    label: labelFor(bbl ?? 0, hub),
    card: (also) => ({
      title: name, subtitle: `${crude && product ? "Crude and product terminal" : crude ? "Crude oil terminal" : "Product terminal"}, ${clean(t.operator)}`, evidence: "observed",
      rows: [...rows, ...alsoHere(also)], period, source: [t.eia && EIA, t.bts && BTS].filter(Boolean).join("; "), note: [bbl && TANKS, (shift || x !== t.x) && FIRM].filter(Boolean).join(" ") || undefined,
    }),
  };
}
/** Crude terminals this large are hubs of the market: Cushing, Patoka, Nederland, Houston, LOOP. */
const HUB = 5e6;
/** A product terminal of that size, such as Bayonne, is named like a hub once the reader is close. The name of its city still comes first. */
function labelFor(bbl: number, isHub: boolean): Site["label"] {
  if (isHub) return { kind: "asset", priority: PRIORITY.asset - 60 + Math.min(50, bbl / 5e5), from: 1.1 };
  if (bbl >= HUB) return { kind: "asset", priority: PRIORITY.water + Math.min(90, bbl / 2.5e5), from: FROM.closeUp };
  return { kind: "note", priority: PRIORITY.minor + Math.min(90, bbl / 4e4), from: bbl >= 1e6 ? FROM.closeUp : bbl ? 6 : 10 };
}
/** Terminals with less storage, or with none reported, wait until the reader is closer. */
const LARGE = 3e5;
/** Terminals from this size on step aside when a refinery covers them. Smaller ones wait. */
const STEPS_ASIDE = 1e6;

/**
 * Dry land for a terminal. Its place can lie on a hexagon of water; then the nearest shore will do. Null where the map draws
 * no land: Guam, Puerto Rico, the Virgin Islands and a few small islands of Alaska.
 */
function footing(world: World, x: number, y: number): { x: number; y: number; isDry: boolean } | null {
  const { coarse, fine } = world, isWet = fine.at(x, y) >= 0 && fine.isWater(fine.at(x, y)), shore = isWet ? shoreAt(fine, x, y, 9) : null;
  if (coarse.at(x, y) < 0 || (isWet && !shore)) return null;
  // `isDry` is about the large hexagons: a terminal that would stand in their sea waits for the small ones.
  const [px, py] = shore ? [shore.x - shore.dx * INLAND, shore.y - shore.dy * INLAND] : [x, y], i = coarse.at(px, py);
  return { x: px, y: py, isDry: i >= 0 && !coarse.isWater(i) };
}
const INLAND = 2.5;

/** Scales between which a reserve site keeps one place. Large refineries cover three of the four from far away. There a site steps aside at once, and in each range it stands closer to its real place. */
const RANGES = [FROM.reserve, FROM.closeUp, 6, Infinity] as const;
function reserveSites(f: Feature<ReserveFields>, land: Land): Site[] {
  const { world } = land, [lon, lat] = pointOf(f), [x, y] = project(lon!, lat!), { name, place, capacity_mmbbl: full, caverns, max_drawdown_mbd: rate } = f.properties, size = 0.0395 * Math.sqrt(full);
  const base = {
    id: slug(name), kind: "terminal" as const, x, y, ground: world.ground(x, y), size, tall: 0.4, glow: 0.55, parts: [{ model: "cavern" as const, x: 0, y: 0, size: 1, beacon: true }], rank: 900 + full / 10,
    name, detail: `SPR, ${Math.round(full)} million bbl`, amount: `${full} million bbl`, weight: full * 1000,
    label: { kind: "asset" as const, priority: PRIORITY.asset + 50 + full / 10, from: FROM.reserveNames },
    card: (also: readonly Site[]): Card => ({
      title: name, subtitle: "Strategic Petroleum Reserve, U.S. Department of Energy", evidence: "observed",
      rows: [
        { name: "Authorised capacity", value: `${full} million bbl`, detail: "What the site may hold, not the oil in it now" },
        { name: "Highest drawdown rate", value: perDay(rate) },
        { name: "Caverns", value: String(caverns), detail: "In salt, thousands of feet underground" },
        { name: "Place", value: place }, ...alsoHere(also),
      ],
      period: "As of March 2026; position from January 2021", source: "U.S. Department of Energy, SPR distribution brochure 2026; U.S. Energy Information Administration",
    }),
  };
  return RANGES.slice(1).map((to, i): Site => {
    const from = RANGES[i]!, shift = inland(land, x, y, size, from);
    return {
      ...base, from, ...(Number.isFinite(to) && { to }), ...(shift && { shift, follows: true }), patience: 1.05, others: aside(land, x, y, name, size, Math.max(from, FROM.reserveNames)),
      mark: i ? null : { shape: "ring", size: 8 + 12 * size, fill: null, outline: "#d6a283", width: 2.6 },
    };
  });
}

export const terminalGroups = (world: World): SiteGroup[] => [
  // The hubs come first. The long list of product terminals waits until the reader comes near.
  { from: FROM.reserve * 0.8, read: async () => { const [sites, rivers] = await Promise.all([load("reserve"), loadRivers(world)]); return sites.flatMap((f) => reserveSites(f, { world, rivers })); } },
  { from: FROM.hubs * 0.8, read: async () => {
    const [products, crude, rivers] = await Promise.all([load("productTerminals"), load("crudeTerminals"), loadRivers(world)]), land = { world, rivers };
    return (await paced(joinTerminals(products, crude), (t) => terminalSite(t, land))).filter((s) => s !== null);
  } },
];
