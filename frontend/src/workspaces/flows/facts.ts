import type { Schema } from "@/api/client";
import type { Calculation } from "@/app/store";
import type { SankeyLink, SankeyNode } from "@/charts";
import type { Token } from "@/ui/colour";
import { month, num, some } from "@/ui/format";
import { stepPeriod } from "@/app/periods";

export type Answer = Pick<Schema<"FlowSankey">, "region" | "nodes" | "links">;
export type Network = Schema<"FlowNetwork">;
export type Edge = Schema<"FlowEdge">;
type Place = Schema<"FlowSankeyNode">;
type Quantity = Schema<"Quantity">;
type DataClass = Quantity["data_class"];
type Seasonal = Schema<"Seasonal">;

/** The five regions that EIA reports movements between. */
export const REGIONS = ["P1", "P2", "P3", "P4", "P5"] as const;
const NATION = "US";

/**
 * A corridor is an origin and a destination, written as the server writes it: "P3>P1" between regions,
 * "TR:Eastern Canada>P1" from a trade region, "P3>NLD" to a country.
 */
export function ends(id: string): { origin: string; destination: string } | null {
  const [origin, destination, ...rest] = id.split(">");
  return origin && destination && !rest.length ? { origin, destination } : null;
}
/** The corridor of a movement on the map. The map splits a corridor by transport, "P3>P1:pipeline", and the names of trade regions have a colon too, "P3>TR:Mexico". */
export const corridorOf = (movement: string) => movement.replace(/:(all|pipeline|marine|rail|truck|trade|other)$/, "");
export const isRegion = (place: string) => (REGIONS as readonly string[]).includes(place);
const isHome = (place: string) => place === NATION || isRegion(place);
/** The American end of a trade corridor, and the way the barrels go. Null between two regions. */
export function tradeOf(id: string): { home: string; abroad: string; direction: "imports" | "exports" } | null {
  const e = ends(id);
  if (!e || isHome(e.origin) === isHome(e.destination)) return null;
  return isHome(e.origin) ? { home: e.origin, abroad: e.destination, direction: "exports" } : { home: e.destination, abroad: e.origin, direction: "imports" };
}
/** Whether a corridor starts or ends in a region. The country has all of them. */
export const touches = (id: string, region: string) => { const e = ends(id); return !!e && (region === NATION || e.origin === region || e.destination === region); };
/** Between two regions, rather than with another country. */
export const isDomestic = (id: string) => { const e = ends(id); return !!e && isRegion(e.origin) && isRegion(e.destination); };

/**
 * The corridors of the network that a choice stands for: usually itself. A country is part of its trade region, and trade
 * of the whole country is the trade of its five regions.
 */
export function covers(id: string, net: Network | undefined): ReadonlySet<string> {
  const t = tradeOf(id);
  if (!net || !t || net.edges.some((e) => e.id === id)) return new Set([id]);
  const found = net.edges.filter((e) => {
    const x = tradeOf(e.id);
    return x?.direction === t.direction && (t.home === NATION || x.home === t.home) && (x.abroad === t.abroad || e.members.some((m) => m.id === t.abroad || m.id.startsWith(`${t.abroad}-`)));
  });
  return new Set(found.length ? found.map((e) => e.id) : [id]);
}

/** The corridor to show until the reader chooses one: the largest that starts or ends in the region. */
export function largest(edges: { id: string; volume: { value: number | null } }[], region: string): string | null {
  const here = edges.filter((e) => touches(e.id, region) && (region !== NATION || isDomestic(e.id)) && (e.volume.value ?? 0) > 0);
  return here.reduce<(typeof here)[number] | null>((best, e) => (!best || e.volume.value! > best.volume.value! ? e : best), null)?.id ?? null;
}

// ---------------------------------------------------------------------------
// The diagram
// ---------------------------------------------------------------------------
export type Family = "own" | "regions" | "trade" | "stocks" | "other";
/** One colour for each kind of counterpart, the same on both sides, so that imports and exports read as one thing. */
export const FAMILIES: { id: Family; label: string; colour: Token }[] = [
  { id: "own", label: "The region itself", colour: "--ink-2" }, { id: "regions", label: "Other US regions", colour: "--p-distillate" }, { id: "trade", label: "Other countries", colour: "--p-jet" },
  { id: "stocks", label: "Stocks", colour: "--p-ulsd" }, { id: "other", label: "Adjustments and rounding", colour: "--ink-3" },
];
const colourOf = (f: Family) => FAMILIES.find((x) => x.id === f)!.colour, orderOf = (f: Family) => FAMILIES.findIndex((x) => x.id === f);

/** A place in the diagram: a region, a country, or a line of the balance. */
interface Spot { id: string; name: string; note: string | null; family: Family; layer: number; region: boolean; /** May join a group when it is small. */ minor: boolean }
interface Part { name: string; value: number }
/** A link between two places, and what was added up to make it. `share` is the server's, in percent of supply or of use. Stock changes and corrections have none. */
interface Strand { from: string; to: string; value: number; share: number | null; basis: string; corridors: string[]; ref: string | null; note?: string; parts: Part[] }

/** Lines that carry the meaning of a balance. They stay on their own, however small. */
const MAIN = new Set(["refinery_production", "field_production", "product_supplied", "refinery_inputs", "stock_change", "kept", "sent"]);
const lineOf = (node: string) => node.replace(/^(in|out):/, "");
/** Trade that EIA counts without naming the country. It is still trade. Countries that add up to more than the total are a correction. */
const NAMELESS = new Set(["in:imports_gap", "out:exports_gap"]);

function familyOf(node: Place): Family {
  if (node.kind === "import" || node.kind === "export" || NAMELESS.has(node.id)) return "trade";
  if (node.kind === "receipts" || node.kind === "shipments") return "regions";
  if (lineOf(node.id) === "stock_change") return "stocks";
  return node.kind === "gap" || node.kind === "transit" || ["adjustments", "transfers"].includes(lineOf(node.id)) ? "other" : "own";
}
function spotOf(n: Place): Spot {
  const region = n.kind === "region", family = region ? "own" : familyOf(n);
  // The country view has a place for what each region supplied and one for what it used. The headings say which is which.
  return { id: n.id, name: region ? n.name.replace(/ (supply|use)$/, "") : n.name, note: n.note, family, layer: n.layer, region, minor: !region && family !== "regions" && !MAIN.has(lineOf(n.id)) && !NAMELESS.has(n.id) };
}

/** Move links to other places, and add up those that end up between the same two. */
function join(strands: Strand[], place: (id: string) => string): Strand[] {
  const out = new Map<string, Strand>();
  for (const x of strands) {
    const from = place(x.from), to = place(x.to), key = `${from}|${to}`, old = out.get(key);
    if (from === to) continue;                                       // both ends became one place
    out.set(key, old ? { from, to, value: old.value + x.value, share: old.share === null ? x.share : old.share + (x.share ?? 0), basis: "Derived", corridors: [...old.corridors, ...x.corridors], ref: null, parts: [...old.parts, ...x.parts] } : { ...x, from, to });
  }
  return [...out.values()];
}
const add = (strands: Strand[], test: (x: Strand) => boolean) => strands.reduce((n, x) => (test(x) ? n + x.value : n), 0);
const holds = (strands: Strand[], spot: string, keep: ReadonlySet<string>) => strands.some((x) => (x.from === spot || x.to === spot) && x.corridors.some((c) => keep.has(c)));

/** A link on screen. */
export interface Flow extends SankeyLink {
  share: number | null;
  /** What the link selects, if it is one corridor. */
  corridor: string | null;
  /** Every corridor inside it. */
  corridors: string[];
  /** Where the figure comes from, for a line of the balance. */
  ref: string | null;
  /** Small places in one link. It opens when the reader clicks it. */
  group: boolean;
}
export interface Diagram {
  nodes: SankeyNode[];
  flows: Flow[];
  /** How many small places were folded into groups. */
  folded: number;
  /** Everything that enters at the left and leaves at the right, kb/d. */
  into: number;
  out: number;
  /** The largest difference between what enters and leaves a place in the middle, kb/d. */
  gap: number;
}
/** `keep` is what the reader chose: it always has a link of its own. `all` shows every place, however small. */
interface Options { keep: ReadonlySet<string>; all: boolean }
/** Below this share of everything that enters, a place may join the group of its kind. */
const SMALL = { region: 0.015, nation: 0.01 };

/**
 * The server's links as a diagram that fits its panel. Nothing is dropped: small places are added together, and the
 * country view adds up all imports and all exports. So what enters a place still equals what leaves it.
 */
export function diagram(answer: Answer, { keep, all }: Options): Diagram {
  const nation = answer.region === NATION, last = Math.max(0, ...answer.nodes.map((n) => n.layer)), spots = new Map(answer.nodes.map((n) => [n.id, spotOf(n)]));
  const named = (id: string, name: string, family: Family, layer: number, note: string | null = null) => { if (!spots.has(id)) spots.set(id, { id, name, note, family, layer, region: false, minor: false }); return id; };
  let strands = answer.links.map((l): Strand => {
    const outer = spots.get(l.source)!.region ? l.target : l.source, value = l.volume.value ?? 0;
    return { from: l.source, to: l.target, value, share: l.share, basis: l.volume.data_class.charAt(0) + l.volume.data_class.slice(1).toLowerCase(), corridors: l.edge ? [l.edge] : [], ref: l.volume.ref ?? null, note: l.volume.note ?? undefined, parts: [{ name: spots.get(outer)!.region ? l.name : spots.get(outer)!.name, value }] };
  });

  if (nation) {
    // Crude imports by country are known for the whole country only, so they pass through one place on their way to the regions.
    const through = strands.some((x) => x.to === "hub:imports" && x.corridors.some((c) => keep.has(c)));
    // A country that the reader chose keeps its own place, and the total of the others says that it is not the whole.
    const others = (into: boolean) => [...spots.values()].some((s) => s.family === "trade" && (s.layer === last) !== into && s.id !== "hub:imports" && holds(strands, s.id, keep)), rest = [others(true) ? "Other imports" : "Imports", others(false) ? "Other exports" : "Exports"] as const;
    strands = join(strands, (id) => {
      const s = spots.get(id)!;
      if (id === "hub:imports" ? through : holds(strands, id, keep)) return id;
      if (s.family === "trade" && s.layer === last) return named("out:exports", rest[1], "trade", last);
      if (s.family !== "trade") return id;
      return through ? named("in:origins", "Other countries", "trade", 0) : named("in:imports", rest[0], "trade", 0);
    });
  }

  const total = add(strands, (x) => !strands.some((y) => y.to === x.from)), small = new Map<string, string[]>();
  if (!all) {
    for (const s of spots.values()) {
      const first = strands.some((x) => x.from === s.id), end = strands.some((x) => x.to === s.id), size = add(strands, (x) => x.from === s.id || x.to === s.id);
      if (!s.minor || first === end || size >= total * (nation ? SMALL.nation : SMALL.region) || holds(strands, s.id, keep)) continue;
      const key = `${first ? "in" : "out"}:${s.family === "trade" ? "trade" : "other"}`;
      small.set(key, [...(small.get(key) ?? []), s.id]);
    }
    for (const [key, ids] of small) if (ids.length < 2) small.delete(key);
  }
  const groupOf = new Map<string, string>();
  for (const [key, ids] of small) {
    const into = key.startsWith("in:"), trade = key.endsWith(":trade"), parts = strands.filter((x) => ids.includes(into ? x.from : x.to)).flatMap((x) => x.parts);
    const group = named(`group:${key}`, trade ? `${ids.length} smaller ${into ? "origins" : "destinations"}` : `${ids.length} small lines`, trade ? "trade" : "other", into ? 0 : last, listed(parts));
    for (const id of ids) groupOf.set(id, group);
  }
  strands = join(strands, (id) => groupOf.get(id) ?? id);

  // Places keep one order, so that months and regions can be compared: by kind, then by size. Regions run from east to west.
  const size = new Map([...spots.keys()].map((id) => [id, add(strands, (x) => x.from === id || x.to === id)])), grouped = (id: string) => id.startsWith("group:");
  const nodes = [...spots.values()].filter((s) => size.get(s.id)! > 0).sort((a, b) => a.layer - b.layer || orderOf(a.family) - orderOf(b.family) || Number(grouped(a.id)) - Number(grouped(b.id)) || (a.region ? a.id.localeCompare(b.id) : size.get(b.id)! - size.get(a.id)!));
  const flows = strands.map((x): Flow => {
    const a = spots.get(x.from)!, b = spots.get(x.to)!, several = x.parts.length > 1;
    const colour = colourOf(!a.region ? a.family : !b.region ? b.family : x.corridors.length ? "regions" : "own");
    return { id: `${x.from}|${x.to}`, from: x.from, to: x.to, value: x.value, share: x.share, basis: x.basis, colour, quiet: colour === colourOf("own"), note: several ? listed(x.parts) : x.note, corridor: several ? null : (x.corridors[0] ?? null), corridors: x.corridors, ref: x.ref, group: grouped(x.from) || grouped(x.to) };
  }).sort((a, b) => b.value - a.value);
  const inside = nodes.map((n) => [add(strands, (x) => x.to === n.id), add(strands, (x) => x.from === n.id)] as const).filter(([a, b]) => a > 0 && b > 0);
  return {
    nodes: nodes.map((n) => ({ id: n.id, name: n.name, colour: n.region ? "--ink-1" : colourOf(n.family), note: n.note ?? undefined })), flows, folded: groupOf.size,
    into: total, out: add(strands, (x) => !strands.some((y) => y.from === x.to)), gap: Math.max(0, ...inside.map(([a, b]) => Math.abs(a - b))),
  };
}

/** What to mark for a choice: its link, or the place that all its links share. */
export function chosenIn({ flows }: Diagram, keep: ReadonlySet<string>): string | null {
  const own = flows.filter((f) => f.corridors.some((c) => keep.has(c))), [first] = own;
  if (!first || own.length === 1) return first?.id ?? null;
  return [first.from, first.to].find((place) => own.every((f) => f.from === place || f.to === place)) ?? null;
}

/** What was added up, largest first. */
function listed(parts: Part[]): string {
  const by = new Map<string, number>();
  for (const p of parts) by.set(p.name, (by.get(p.name) ?? 0) + p.value);
  const all = [...by].sort((a, b) => b[1] - a[1]), shown = all.slice(0, 8).map(([name, value]) => `${name} ${some(value)}`);
  return `${shown.join(", ")}${all.length > shown.length ? ` and ${all.length - shown.length} more` : ""}.`;
}

/**
 * Movements only, for products whose supply cannot be split without counting a barrel twice. For a region, the difference
 * between what came in and what went out closes the diagram, and it has no share of either. For the country, every barrel that
 * one region ships arrives in another, and trade is one total for each region, apart from what the reader chose.
 */
export function movements(net: Network, region: string, keep: ReadonlySet<string>): Answer {
  const nodes = new Map<string, Place>(), links: Answer["links"] = [], byId = new Map(net.nodes.map((n) => [n.id, n]));
  const node = (id: string, name: string, kind: Place["kind"], layer: number, place: string | null = null, note: string | null = null) => { nodes.set(id, { id, name, kind, layer, place, note }); return id; };
  const link = (source: string, target: string, name: string, volume: Quantity, edge: string | null, keys: string[] = []) => { if ((volume.value ?? 0) > 1e-9) links.push({ source, target, name, volume, keys, edge, share: null }); };
  const plain = (value: number, note: string | null = null): Quantity => ({ value, unit: "kb/d", data_class: "DERIVED", ref: null, period: net.period, note });
  const edges = net.edges.filter((e) => (e.volume.value ?? 0) > 0);
  if (region === NATION) {
    for (const e of edges.filter((x) => x.kind === "domestic")) link(node(`sup:${e.origin}`, e.origin_name, "region", 0, e.origin), node(`use:${e.destination}`, e.destination_name, "region", 1, e.destination), `${e.origin_name} to ${e.destination_name}`, e.volume, e.id, e.keys);
    for (const n of net.nodes.filter((x) => x.kind === "region")) {
      for (const [into, total, word] of [[true, n.imports, "Imports"], [false, n.exports, "Exports"]] as const) {
        const apart = edges.filter((e) => keep.has(e.id) && e.kind === (into ? "import" : "export")), mine = apart.filter((e) => touches(e.id, n.id)), rest = (total?.value ?? 0) - mine.reduce((sum, e) => sum + e.volume.value!, 0);
        const join = (far: string, name: string, volume: Quantity, edge: string | null) => (into ? link(node(`in:${far}`, name, "import", 0), node(`use:${n.id}`, n.name, "region", 1, n.id), `${name}, ${n.name}`, volume, edge) : link(node(`sup:${n.id}`, n.name, "region", 0, n.id), node(`out:${far}`, name, "export", 1), `${name}, ${n.name}`, volume, edge));
        for (const e of mine) join(into ? e.origin : e.destination, into ? e.origin_name : e.destination_name, e.volume, e.id);
        if (rest > 1e-9) join(word.toLowerCase(), apart.length ? `Other ${word.toLowerCase()}` : word, mine.length ? plain(rest) : total!, null);
      }
    }
    return { region, nodes: [...nodes.values()], links };
  }
  const here = byId.get(region), centre = node(region, here?.name ?? region, "region", 1, region), sides = { in: 0, out: 0 }, listedTrade = { in: 0, out: 0 };
  for (const e of edges.filter((x) => touches(x.id, region))) {
    const side = e.destination === region ? "in" : "out", other = side === "in" ? e.origin : e.destination, name = side === "in" ? e.origin_name : e.destination_name;
    const place = node(`${side}:${other}`, name, e.kind === "domestic" ? (side === "in" ? "receipts" : "shipments") : e.kind, side === "in" ? 0 : 2, other, e.kind === "domestic" ? null : (byId.get(other)?.note ?? null));
    link(side === "in" ? place : centre, side === "in" ? centre : place, name, e.volume, e.id, e.keys);
    sides[side] += e.volume.value!;
    if (e.kind !== "domestic") listedTrade[side] += e.volume.value!;
  }
  for (const [side, total, word] of [["in", here?.imports, "Imports"], ["out", here?.exports, "Exports"]] as const) {
    const rest = (total?.value ?? 0) - listedTrade[side];
    if (rest < 0.05) continue;
    const whole = listedTrade[side] === 0, place = node(`${side}:${word.toLowerCase()}`, whole ? word : `${word}, country not listed`, side === "in" ? "import" : "export", side === "in" ? 0 : 2);
    link(side === "in" ? place : centre, side === "in" ? centre : place, word, whole ? total! : plain(rest), null);
    sides[side] += rest;
  }
  for (const l of links) l.share = (100 * l.volume.value!) / (l.target === centre ? sides.in : sides.out);
  const net_ = sides.in - sides.out;
  if (net_ > 0) link(centre, node("out:kept", "Net inflow, stays here", "use", 2), "Net inflow", plain(net_, "What came in minus what went out. The region used, stored or processed it."), null);
  else link(node("in:sent", "Net outflow, from here", "supply", 0), centre, "Net outflow", plain(-net_, "What went out minus what came in. It came from the region's own production, processing or stocks."), null);
  return { region, nodes: [...nodes.values()], links };
}

// ---------------------------------------------------------------------------
// The table of corridors
// ---------------------------------------------------------------------------
export type Total = "shipments" | "exports";
/** A figure in the table: a corridor to select, a published total with its reference, or a sum made here. */
export interface Cell { value: number | null; data_class: DataClass; edge?: Edge; ref?: string | null; explain?: () => Calculation; why?: string }
export interface MatrixRow {
  id: string;
  name: string;
  kind: "region" | "total" | "imports" | "net" | "origin";
  cells: Partial<Record<string, Cell>>;
}

const published = (q: Quantity | null | undefined, why?: string): Cell => ({ value: q?.value ?? null, data_class: q?.data_class ?? "UNAVAILABLE", ref: q?.ref, why: q?.note ?? why });
const moved = (e: Edge, why: string): Cell => ({ value: e.volume.value, data_class: e.volume.data_class, edge: e, why });

/**
 * Who supplies whom: a row for each origin, a column for each destination. Totals are EIA's own if every kind of transport
 * is on screen, and sums of the rows above if only one is. EIA does not say how imports and exports travelled, so one kind of
 * transport has neither. Imports come last, because the countries under them can fill the panel.
 */
export function matrix(net: Network, mode: string): MatrixRow[] {
  const regions = REGIONS.map((id) => net.nodes.find((n) => n.id === id)).filter((n) => n !== undefined), edges = new Map(net.edges.map((e) => [`${e.origin}>${e.destination}`, e])), all = mode === "all";
  const added = (title: string, list: Edge[]): Cell => {
    const known = list.filter((e) => e.volume.value !== null), value = known.length ? known.reduce((n, e) => n + e.volume.value!, 0) : null;
    return { value, data_class: "DERIVED", why: value === null ? "EIA reported none of these." : undefined, explain: value === null ? undefined : () => ({ title, value, unit: "kb/d", formula: "The sum of these movements", inputs: known.map((e) => ({ label: `${e.origin_name} to ${e.destination_name}`, value: e.volume.value, unit: "kb/d", ref: e.volume.ref })) }) };
  };
  const domestic = net.edges.filter((e) => e.kind === "domestic"), how = all ? "" : `, ${domestic[0]?.mode_name.toLowerCase() ?? "one kind of transport"}`;
  const never = `EIA has reported no movement${all ? "" : ` by ${domestic[0]?.mode_name.toLowerCase() ?? "this transport"}`} between these two regions in the last five years.`;
  const rows: MatrixRow[] = regions.map((o) => ({
    id: o.id, name: o.name, kind: "region",
    cells: {
      ...Object.fromEntries(REGIONS.filter((d) => d !== o.id).map((d): [string, Cell] => { const e = edges.get(`${o.id}>${d}`); return [d, e ? moved(e, "EIA did not report this movement for the month.") : { value: null, data_class: "UNAVAILABLE", why: never }]; })),
      shipments: all ? published(o.shipments) : added(`Shipments from ${o.name}${how}`, domestic.filter((e) => e.origin === o.id)), ...(all && { exports: published(o.exports) }),
    },
  }));
  const sums = (q: (n: (typeof regions)[number]) => Quantity | null, title: string): Cell => {
    const known = regions.filter((n) => q(n)?.value != null), value = known.length ? known.reduce((n, r) => n + q(r)!.value!, 0) : null;
    return { value, data_class: "DERIVED", explain: value === null ? undefined : () => ({ title, value, unit: "kb/d", formula: "The sum of the five regions", inputs: known.map((r) => ({ label: r.name, value: q(r)!.value, unit: "kb/d", ref: q(r)!.ref })) }) };
  };
  rows.push({
    id: "all", name: "All regions", kind: "total",
    cells: {
      ...Object.fromEntries(regions.map((d): [string, Cell] => [d.id, all ? published(d.receipts) : added(`Receipts in ${d.name}${how}`, domestic.filter((e) => e.destination === d.id))])),
      // The sum of the movements, as in the sentence over the diagram. The published totals round differently and can be 1 kb/d apart.
      shipments: added(`Movements between regions${how}`, domestic), ...(all && { exports: sums((n) => n.exports, "Exports from the five regions") }),
    },
  });
  if (!all) return rows;
  rows.push({ id: "net", name: "Net receipts", kind: "net", cells: Object.fromEntries(regions.map((d): [string, Cell] => [d.id, published(d.net_receipts)])) });
  rows.push({ id: "imports", name: "Imports", kind: "imports", cells: Object.fromEntries(regions.map((d): [string, Cell] => [d.id, published(d.imports)])) });
  return rows;
}

/** Whether the movements add up, in a few words. A check that EIA gives no figures for has not failed. */
export function verdict(checks: { passed: boolean | null }[]): string {
  const failed = checks.filter((x) => x.passed === false).length, open = checks.filter((x) => x.passed === null).length;
  return failed ? `${failed} of ${checks.length} checks failed` : open === checks.length ? "Movements not checked" : open ? `Movements add up in ${checks.length - open} of ${checks.length} checks` : "Movements add up";
}

/** The share that the corridor panel gives for a movement: of the supply of the region it reaches or, for an export, of all exports of the region it leaves. */
export function shareInNetwork(e: Edge, net: Network): { of: string; value: number } | null {
  if (e.kind !== "export") return e.destination_share === null ? null : { of: `${e.destination_name} supply`, value: e.destination_share };
  const all = net.nodes.find((n) => n.id === e.origin)?.exports?.value;
  return all && e.volume.value !== null ? { of: `${e.origin_name} exports`, value: (100 * e.volume.value) / all } : null;
}

/** The trade regions behind the import row. */
export function origins(net: Network): MatrixRow[] {
  const rows = new Map<string, MatrixRow & { size: number }>();
  for (const e of net.edges) {
    if (e.kind !== "import" || !isRegion(e.destination)) continue;
    const row = rows.get(e.origin) ?? { id: e.origin, name: e.origin_name, kind: "origin" as const, cells: {}, size: 0 };
    row.cells[e.destination] = moved(e, "EIA lists no imports from here for the month.");
    row.size += e.volume.value ?? 0;
    rows.set(e.origin, row);
  }
  return [...rows.values()].sort((a, b) => b.size - a.size || a.name.localeCompare(b.name));
}

/** Where a choice sits in the table. Trade sits in the row or column of all trade, unless the import row is open. */
export function cellOf(id: string, open: boolean, net: Network): { row: string; column: string } | null {
  const e = ends(id), t = tradeOf(id);
  if (!e) return null;
  if (!t) return isRegion(e.origin) && isRegion(e.destination) ? { row: e.origin, column: e.destination } : null;
  if (t.direction === "exports") return { row: t.home === NATION ? "all" : t.home, column: "exports" };
  if (t.home === NATION) return null;                                // the table has no column for the whole country
  const [wide] = covers(id, net);
  return { row: open && wide && net.edges.some((x) => x.id === wide) ? ends(wide)!.origin : "imports", column: t.home };
}

/** The classes to show in a header: those of the figures in the panel, never an assumption about them. */
export const classesIn = (figures: ({ value: number | null; data_class: DataClass } | null | undefined)[]): DataClass[] =>
  (["REPORTED", "DERIVED", "ESTIMATED", "SCENARIO"] as const).filter((c) => figures.some((q) => q?.data_class === c && q.value !== null));

/** A share in whole percent. A small one never reads as nothing, and a large one never as everything. */
export const percent = (share: number) => (share > 0 && share < 0.5 ? "<1%" : share >= 99.5 && share < 99.995 ? ">99%" : `${num(share, "%", 0)}%`);

/** Under this average, in kb/d, a percentage says nothing: 0.03 kb/d can be 150% above normal. */
const LEAST = 1;
/** Distance from the five-year average in percent. Null where the average is too small to divide by. */
export const awayOf = (volume: Pick<Seasonal, "avg" | "deviation_pct"> | null): number | null => (typeof volume?.avg === "number" && volume.avg < LEAST ? null : (volume?.deviation_pct ?? null));
export const TOO_SMALL = `The five-year average is under ${LEAST} kb/d, which is too small for a percentage.`;

export type Shade = "low" | "lower" | "high" | "higher";
/** How far a movement is from normal for the month, in two steps. A distance under 3 kb/d is about one pipeline batch in a month, which is not worth a colour. */
export const STEPS = { light: 10, strong: 30, least: 3 };
export function shade(volume: Pick<Schema<"Seasonal">, "deviation" | "deviation_pct">): Shade | undefined {
  const pct = volume.deviation_pct, away = volume.deviation;
  if (typeof pct !== "number" || typeof away !== "number" || Math.abs(away) < STEPS.least || Math.abs(pct) < STEPS.light) return undefined;
  const strong = Math.abs(pct) >= STEPS.strong;
  return pct < 0 ? (strong ? "lower" : "low") : strong ? "higher" : "high";
}

// ---------------------------------------------------------------------------
// Where a figure comes from
// ---------------------------------------------------------------------------
/** The same series in another month. */
const inMonth = (ref: string | null | undefined, period: string) => (ref ? ref.replace(/@.*$/, `@${period}`) : null);

/** How a comparison was worked out, with the observations behind it. Null if one of them is missing. */
export function compared(v: Seasonal, name: string, what: "change" | "yoy" | "average"): (() => Calculation) | null {
  const { value, period, unit, ref } = v, usual = v.avg;
  if (typeof value !== "number" || !period) return null;
  const now = { label: month(period), value, unit, ref };
  if (what === "average") {
    if (typeof usual !== "number" || typeof v.deviation_pct !== "number") return null;
    return () => ({
      title: `${name}, distance from normal`, value: v.deviation_pct!, unit: "%", change: true, formula: "The month minus the average, divided by the average",
      inputs: [now, { label: `Average of the same month in the ${v.years} years before`, value: usual, unit }], note: "A year counts only if EIA reported that month.",
    });
  }
  const by = v[what], before = stepPeriod(period, "M", what === "yoy" ? -12 : -1);
  if (typeof by !== "number") return null;
  return () => ({ title: `${name}, change on the ${what === "yoy" ? "year" : "month"}`, value: by, unit, change: true, formula: `${month(period)} minus ${month(before)}`, inputs: [now, { label: month(before), value: value - by, unit, ref: inMonth(ref, before) }] });
}

/** A cost, travel time or capacity from BARREL's reference file: how it was made and who published it. */
export const onRecord = (title: string, f: Schema<"FlowRouteFigure">) => (): Calculation => ({
  title, value: f.value, unit: f.unit, data_class: f.data_class, basis: `${f.basis}${f.dated ? `, ${f.dated}` : ""}.`, formula: f.how, inputs: [], sources: f.sources,
  note: f.low < f.high ? `The figures run from ${num(f.low, f.unit)} to ${num(f.high, f.unit)} ${f.unit}.` : undefined,
});

type Source = Calculation["inputs"][number]["ref"];
/** Published lines that were added up. One line leads to its own source, and several open as a sum, line by line. */
export const sumOf = (title: string, lines: { name: string; volume: Quantity }[]): Source =>
  lines.length < 2 ? lines[0]?.volume.ref : () => ({ title, value: lines.reduce((sum, l) => sum + (l.volume.value ?? 0), 0), unit: "kb/d", formula: "The sum of these lines", inputs: lines.map((l) => ({ label: l.name, value: l.volume.value, unit: "kb/d", ref: l.volume.ref })) });

/** A share and the two figures it was divided from. */
export const shareOf = (title: string, part: { label: string; value: number | null; ref?: Source }, whole: { label: string; value: number | null; ref?: Source }, unit = "kb/d") => (): Calculation =>
  ({ title, value: part.value !== null && whole.value ? (100 * part.value) / whole.value : null, unit: "%", formula: `${part.label} divided by ${whole.label.charAt(0).toLowerCase()}${whole.label.slice(1)}`, inputs: [{ ...part, unit }, { ...whole, unit }] });
