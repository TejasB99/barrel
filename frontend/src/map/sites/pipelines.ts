import { Group } from "three";
import { appear, FROM } from "../engine/detail";
import { project, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { LineSet, type Line } from "../engine/lines";
import type { Card, Frame, Hit, Label, Layer, Listed } from "../engine/types";
import type { ScenarioImpact } from "../inputs";
import { ALARM } from "../palette";
import type { SceneContext } from "../scene";
import { KNOWN, SOURCES, SPOTS, type Known } from "./directions";
import { linesOf, load, type Feature, type PipelineFields } from "./files";
import { clean, company, monthOf, perDay, whole } from "./names";
import { follow, type Run } from "./network";

/**
 * Pipelines for products, crude and gas liquids, on the routes of EIA's public maps.
 *
 * The routes are generalised and date from January 2020. EIA publishes neither direction nor capacity with them, so both
 * come from `directions.ts`, where a public source states them. A line without a stated direction is still.
 */

export type Goods = PipelineFields["product"];

/** Quiet colours: related to the colours of moving oil, and always weaker than those. */
const TINT: Record<Goods, string> = { products: "#6e9aa4", crude: "#a87454", hgl: "#8c86a8" };
const LIT: Record<Goods, string> = { products: "#a8e4ee", crude: "#efad82", hgl: "#cbc4ec" };
const CARRIES: Record<Goods, string> = { products: "Refined products", crude: "Crude oil", hgl: "Hydrocarbon gas liquids" };
const SOURCE = "U.S. Energy Information Administration, pipeline maps";

/** The switch of each kind in the layer panel. Every id of a system starts with its kind: "crude-enbridge-lakehead". */
const SWITCH = { products: "productLines", crude: "crudeLines", hgl: "gasLines" } as const, KINDS = Object.keys(SWITCH) as Goods[];
const goodsOf = (id: string) => id.split("-")[0] as Goods;

/** Calm: a mark needs eight seconds from one mark to the next. */
const PACE = 14;

export interface System {
  id: string;
  /** Name on the map: "Colonial", "BP Whiting - Decatur". */
  name: string;
  operator: string;
  goods: Goods;
  miles: number;
  known: Known | null;
  /** Lines, cut where their direction changes. */
  lines: (Run & { miles: number })[];
  box: [number, number, number, number];
  /** Places for the name, best first: direction of the line there in degrees, and the scale from which there is room. */
  names: { at: XY; along: number; from: number }[];
}

// Names

/** Names that say too little without their company. */
const VAGUE = /^(Mainline|Texas|Rocky Mountain|East|North|Central West|Wisconsin|Plains|Casper|Wichita Falls|Mississippi Alabama|West Coast|North Dakota|Delta|Illinois|Osage|Valley|Southlake|Products|Diesel|Toledo|Michigan|Tulsa|Buffalo|Magnolia|Fullerton|El Dorado|Connecticut|Harbor|Tampa|Southern Louisiana|Kilgore|Front Range|Sales Oil|Nederland|Minnesota|Refugio|Richmond|LPG|Medford|San Angelo|San Joaquin|Salt Lake|Ship Shoal|Coffeyville|Cushing|Freeport|Sherwood|White Oak)\b/;
/** Known names behind a few entries. EIA writes the Seminoe line of Phillips 66 like the Seminole line in Texas. */
const KNOWN_AS: Record<string, string> = {
  "Dakota Access Pipeline (DAPL)": "Dakota Access",
  "Trans Alaska Pipeline System (TAPS)": "Trans-Alaska",
  "Midcontinent (Ozark)": "Ozark",
  "HEP Product Pipeline (Big Spring - Duncan)": "Holly Big Spring - Duncan",
  "Olathe-Carrollton-Gibbs-FtMadison": "Sinclair Olathe - Fort Madison",
  "White Oak-Chicago O'Hare": "BP White Oak - Chicago O'Hare",
  // This Anchorage lies beside Baton Rouge.
  "Longview, TX - Anchorage, LA": "Permian Express Longview - Anchorage, Louisiana",
};

const brandOf = (operator: string) => company(operator).replace(/\s*\(.*\)$/, "").replace(/( Pipe ?[Ll]ines?| Midstream| Partners| Energy| Products| All American| Company| Co| Transportation| Logistics)+$/, "");

export function titleOf(name: string, operator: string): string {
  if (KNOWN_AS[name]) return KNOWN_AS[name];
  if (name === "Seminole" && operator.startsWith("Phillips")) return "Seminoe";
  const s = clean(name), short = s.replace(/( Refined Products)? (Pipelines?|Pipe Line)( System)?$/, "").replace(/( Refined Products Pipelines?)? System$/, "") || s;
  const brand = brandOf(operator);
  if (short.toLowerCase().startsWith(brand.toLowerCase())) return short;
  if (brand.endsWith(` ${short}`)) return brand;
  // The map shows which state a town lies in.
  const plain = short.replace(/, [A-Z]{2}\b/g, "");
  return VAGUE.test(plain) || / - |^\d/.test(plain) || plain !== short ? `${brand} ${plain}` : plain;
}

// Reading

const spot = (name: string): XY => {
  const at = SPOTS[name];
  if (!at) throw new Error(`No place called "${name}" in SPOTS.`);
  return project(at[0], at[1]);
};
const legsOf = (known: Known) => (known.legs ?? []).map((leg) => {
  const [from, to] = leg.split(">").map((side) => side.trim().split(/\s+/).map(spot)) as [XY[], XY[]];
  return { from, to };
});

const knownFor = (id: string) => KNOWN.find((k) => k.systems.some((s) => (s.endsWith("-") ? id.startsWith(s) : id === s))) ?? null;

const lengthOf = (points: readonly XY[]) => points.reduce((sum, p, i) => (i ? sum + Math.hypot(p[0] - points[i - 1]![0], p[1] - points[i - 1]![1]) : 0), 0);

/** Pixels between two names of one system, and what a line needs beyond the length of its name. */
const BETWEEN = 640, MARGIN = 90;
/** Rough width of a letter on the map, in pixels. */
const LETTER = 5.6;

/**
 * Places for a name along the lines: in the middle, then in the middle of each half, quarter and so on, on the straightest
 * stretch nearby. Each has the scale from which there is room for it.
 */
function placesForNames(name: string, lines: System["lines"]): System["names"] {
  const found: (System["names"][number] & { bend: number })[] = [], wide = name.length * LETTER;
  for (const { points } of lines) {
    const along = [0];
    for (let i = 1; i < points.length; i++) along.push(along[i - 1]! + Math.hypot(points[i]![0] - points[i - 1]![0], points[i]![1] - points[i - 1]![1]));
    const km = along.at(-1)!;
    const at = (d: number): XY => {
      const i = Math.max(1, along.findIndex((a) => a >= d)), t = Math.min(1, Math.max(0, (d - along[i - 1]!) / Math.max(along[i]! - along[i - 1]!, 1e-6)));
      return [points[i - 1]![0] + (points[i]![0] - points[i - 1]![0]) * t, points[i - 1]![1] + (points[i]![1] - points[i - 1]![1]) * t];
    };
    for (let parts = 1; parts <= 32 && (km / parts > 110 || parts === 1); parts *= 2) for (let k = 0; k < parts; k++) {
      const from = Math.max((wide + MARGIN) / km, parts > 1 ? (BETWEEN * parts) / km : 0), half = wide / 2 / from;
      let best: (System["names"][number] & { bend: number }) | null = null;
      // Text on a bend reads badly, so try a few places in the middle of this stretch.
      for (let t = 0; t < 7; t++) {
        const d = Math.min(km - half, Math.max(half, ((k + 0.26 + 0.08 * t) / parts) * km)), a = at(d - half), b = at(d + half), long = Math.max(Math.hypot(b[0] - a[0], b[1] - a[1]), 1e-6);
        let bend = 0;
        for (let s = 1; s < 6; s++) { const p = at(d - half + (half * s) / 3); bend = Math.max(bend, Math.abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) / long); }
        const off = bend * from + Math.abs(t - 3) * 0.4;
        if (!best || off < best.bend) best = { at: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], from, along: (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI, bend: off };
      }
      if (best && best.bend < 9) found.push(best);
    }
  }
  // Long lines first; a place close to one already taken waits until the two are far enough apart.
  found.sort((a, b) => a.from - b.from);
  const kept: System["names"] = [];
  for (const { at, from, along } of found) {
    let start = from;
    for (const other of kept) start = Math.max(start, BETWEEN / Math.max(Math.hypot(at[0] - other.at[0], at[1] - other.at[1]), 1));
    if (start < 24) kept.push({ at, along, from: start });
  }
  return kept;
}

export function systemsFrom(features: readonly Feature<PipelineFields>[]): { systems: System[]; missed: string[] } {
  const found = new Map<string, System>(), missed: string[] = [];
  for (const feature of features) {
    const { system, name, operator, product, miles } = feature.properties, known = knownFor(system);
    const family = known?.systems.find((s) => s.endsWith("-") && system.startsWith(s))?.slice(0, -1), id = family ?? system;
    let entry = found.get(id);
    if (!entry) {
      entry = { id, name: family ? brandOf(operator) : titleOf(name, operator), operator: clean(operator), goods: product, miles: 0, known, lines: [], box: [Infinity, Infinity, -Infinity, -Infinity], names: [] };
      found.set(id, entry);
    }
    const parts = linesOf(feature);
    entry.miles += miles;
    for (const part of parts) {
      const points = part.map((p) => project(p[0]!, p[1]!));
      if (points.length > 1) entry.lines.push({ points, miles: miles / parts.length, way: 0 });
    }
  }
  const systems = [...found.values()];
  for (const s of systems) {
    for (const { points } of s.lines) for (const [x, y] of points) s.box = [Math.min(s.box[0], x), Math.min(s.box[1], y), Math.max(s.box[2], x), Math.max(s.box[3], y)];
    s.names = placesForNames(s.name, s.lines);
  }
  // One record can cover several systems that hand oil to each other, so the paths run through all of them together.
  for (const known of KNOWN) {
    const members = systems.filter((s) => s.known === known), lines = members.flatMap((s) => s.lines);
    if (!lines.length) { missed.push(known.systems.join()); continue; }
    if (!known.legs) continue;
    const { runs, missed: far } = follow(lines.map((l) => l.points), legsOf(known));
    for (const s of members) s.lines = s.lines.flatMap((line) => runs[lines.indexOf(line)]!.map((run) => ({ ...run, miles: line.miles * (lengthOf(run.points) / lengthOf(line.points)) })));
    if (far.length) missed.push(`${known.systems[0]}: ${far.length} places are not on it`);
  }
  return { systems: systems.sort((a, b) => a.miles - b.miles), missed };
}

/** Systems long enough to matter on a map of the whole country, and shorter ones that link its hubs. */
const LONG: Record<Goods, number> = { products: 740, crude: 900, hgl: 1200 };
const LINKS = new Set(["crude-shell-pipeline-company-capline", "crude-enterprise-products-seaway", "crude-transcanada-gulf-coast-project",
  "crude-energy-transfer-etco-pipeline", "crude-enbridge-southern-access", "crude-alyeska-pipeline-trans-alaska-pipeline-system-taps", "products-explorer-pipeline"]);
/** On the map of the whole country the pipelines are a quiet net under the movements. They come forward as the reader comes closer. */
const calm = (scale: number) => 0.48 + 0.52 * appear(scale, 1.2);
/** Systems that every trader knows. Only their names stand on the map of the whole country. */
const KNOWN_TO_ALL = /^(products-(colonial|explorer|plantation|magellan|kinder-morgan-sfpp-south)|crude-(shell-pipeline-company-capline|enterprise-products-seaway|transcanada-keystone|enbridge-lakehead|energy-transfer-dakota|alyeska))/;
export const isGreat = ({ id, goods, miles }: Pick<System, "id" | "goods" | "miles">) => miles >= LONG[goods] || LINKS.has(id);

// Layer

export class PipelineLayer implements Layer {
  readonly id = "pipelines";
  readonly object = new Group();
  /** The courses of the great systems, so that the land makes room for them: trees and hills would else cover them. Null until the file is here. */
  routes: readonly (readonly XY[])[] | null = null;
  private systems: System[] = [];
  private readonly byId = new Map<string, System>();
  private sets: { great: LineSet; rest: LineSet } | null = null;
  /** Drawn over the others: the system under the pointer, the selected one, and those a scenario limits. */
  private lit: LineSet | null = null;
  private limited: LineSet | null = null;
  private asked = false;
  private isFlat = false;
  /** Kinds that the reader switched off. */
  private hidden: readonly Goods[] = [];
  private hovered: Pick<Hit, "id"> & { at?: XY } | null = null;
  private limits: ScenarioImpact["limits"] = [];
  private scenario = "";
  private names: { few: Label[]; all: Label[] } = { few: [], all: [] };
  private written: { few: Label[]; all: Label[] } = { few: [], all: [] };
  private readonly stops: (() => void)[];

  constructor(private readonly context: SceneContext) {
    const { engine, inputs } = context;
    const marked = () => this.mark();
    this.stops = [
      engine.on("hover", (hit) => {
        const mine = hit?.layer === this.id ? hit : null;
        if (mine?.id === this.hovered?.id) return;
        this.hovered = mine && { id: mine.id, at: [mine.x, mine.y] };
        this.mark();
      }),
      inputs.on("pointed", marked), inputs.on("selected", marked),
      inputs.on("scenario", (scenario) => {
        this.limits = scenario?.limits.filter((l) => l.kind === "pipeline" && l.share > 0) ?? [];
        this.scenario = scenario?.name ?? "";
        this.mark();
      }),
    ];
  }

  /** By the id of a system on EIA's map, or by an id in the logistics records, which may cover several of them. */
  private find(id: string): System[] {
    const one = this.byId.get(id);
    return one ? [one] : this.systems.filter((s) => s.known?.record === id);
  }

  private async read() {
    const files = await Promise.all([load("hglLines"), load("crudeLines"), load("productLines")]);
    const { systems } = systemsFrom(files.flat());
    this.systems = systems;
    for (const s of systems) this.byId.set(s.id, s);
    const world = this.context.world, draw = (great: boolean) => new LineSet(systems.filter((s) => isGreat(s) === great).flatMap((s) => this.linesFor(s, great)), { world, order: great ? 1 : 0, bias: 1.2, round: true, thin: true });
    this.sets = { great: draw(true), rest: draw(false) };
    this.routes = systems.filter(isGreat).flatMap(({ lines }) => lines.map(({ points }) => points));
    this.object.add(this.sets.rest.object, this.sets.great.object);
    this.nameAll();
    this.mark();
  }

  private linesFor({ id, goods, lines }: System, great: boolean): Line[] {
    return lines.map(({ points, way }, i) => ({
      id: `${id}#${i}`, points, color: TINT[goods], width: great ? 1.25 : 0.95, km: great ? 0.15 : 0.11, opacity: great ? 0.82 : 0.6, casing: great ? 1.6 : 1, flow: way * PACE,
    }));
  }

  private nameAll() {
    const all = this.systems.filter(({ goods }) => !this.hidden.includes(goods)).flatMap((s) => {
      const great = isGreat(s), rank = PRIORITY.minor + Math.min(95, Math.round(s.miles / (great ? 32 : 40))), start = KNOWN_TO_ALL.test(s.id) ? FROM.pipelines : great ? 0.62 : FROM.shortPipelines * 1.5;
      return s.names.map(({ at: [x, y], along, from }, i): Label => ({
        id: `${s.id}@${i}`, kind: "note", text: s.name, x, y, along, lift: 3, priority: rank - Math.min(i, 12), from: Math.max(from, start),
      }));
    });
    this.names = { all, few: all.filter((l) => l.from! < 1.6) };
    this.written = this.names;
  }

  /** Rebuild what lies on top: the lit system, and the lines that a scenario limits. */
  private mark() {
    if (!this.sets) return;
    const { inputs, world, engine } = this.context, pick = (key: "pointed" | "selected") => { const p = inputs.get(key); return p?.kind === "pipeline" ? this.find(p.id) : []; };
    const bright = new Set([...(this.hovered ? this.find(this.hovered.id) : []), ...pick("pointed"), ...pick("selected")]);
    for (const set of [this.lit, this.limited]) set?.dispose();
    this.object.clear();
    this.object.add(this.sets.rest.object, this.sets.great.object);
    this.lit = bright.size ? new LineSet([...bright].flatMap((s) => s.lines.map(({ points, way }, i): Line => ({
      id: `${s.id}#${i}`, points, color: LIT[s.goods], width: 2.1, casing: 2.5, glow: 6, flow: way * PACE,
    }))), { world, order: 3, bias: 6 }) : null;
    // A limit is the result of a model, so its line has the long dashes of an estimate, on top of the line that is really there.
    const cut = this.limits.flatMap(({ id, share }) => this.find(id).map((s) => ({ s, share })));
    this.limited = cut.length ? new LineSet(cut.flatMap(({ s, share }) => s.lines.map(({ points }, i): Line => ({
      id: `${s.id}#${i}`, points, color: ALARM, width: 1.6 + 1.2 * share, casing: 2, evidence: "estimated",
    }))), { world, order: 2, bias: 5 }) : null;
    if (this.limited) this.object.add(this.limited.object);
    if (this.lit) this.object.add(this.lit.object);

    const extra: Label[] = cut.flatMap(({ s, share }) => s.names.slice(0, 1).map(({ at: [x, y] }): Label => ({
      id: `limit ${s.id}`, kind: "asset", text: s.name, detail: `Scenario: ${Math.round(share * 100)}% less capacity`, x, y, lift: 10, mark: ALARM, priority: PRIORITY.value,
    })));
    for (const s of bright) {
      const { x, y } = engine.camera.view, at = this.hovered?.id === s.id && this.hovered.at ? this.hovered.at : nearestTo(s, x, y);
      extra.push({ id: `lit ${s.id}`, kind: "asset", text: s.name, detail: `${s.operator}, ${whole(s.miles)} miles`, x: at[0], y: at[1], lift: 14, mark: LIT[s.goods], priority: PRIORITY.selected, strong: true });
    }
    this.written = extra.length ? { few: [...this.names.few, ...extra], all: [...this.names.all, ...extra] } : this.names;
    engine.invalidate();
  }

  update(frame: Frame): boolean {
    if (!this.asked) {
      this.asked = true;
      this.read().catch((e) => { console.error(e); this.asked = false; });
    }
    if (!this.sets) return false;
    const shown = frame.shown(this.id), { great, rest } = this.sets, flat = frame.mix.hex < 0.5;
    const hidden = KINDS.filter((goods) => !frame.shown(SWITCH[goods])), isOther = hidden.join() !== this.hidden.join();
    if (isOther) { this.hidden = hidden; this.nameAll(); this.mark(); }
    if (flat !== this.isFlat || isOther) this.restyle(flat);
    let lively = great.update(frame, shown * (flat ? 1 : calm(frame.scale)));
    lively = rest.update(frame, shown * appear(frame.scale, FROM.shortPipelines)) || lively;
    if (this.limited?.update(frame, shown)) lively = true;
    if (this.lit?.update(frame, shown)) lively = true;
    return lively;
  }

  /** On the flat map a pipeline is a hairline: the ground there is dark and calm, so it needs no edge either. */
  private restyle(flat: boolean) {
    this.isFlat = flat;
    const seen = (id: string, opacity: number) => (this.hidden.includes(goodsOf(id)) ? 0 : opacity);
    for (const id of this.sets!.great.ids) this.sets!.great.style(id, flat ? { width: 0.9, casing: 0, opacity: seen(id, 0.8) } : { width: 1.25, casing: 1.6, opacity: seen(id, 0.82) });
    for (const id of this.sets!.rest.ids) this.sets!.rest.style(id, flat ? { width: 0.7, casing: 0, opacity: seen(id, 0.55) } : { width: 0.95, casing: 1, opacity: seen(id, 0.6) });
  }

  labels(frame: Frame): readonly Label[] { return frame.scale < 1.5 ? this.written.few : this.written.all; }

  pick(px: number, py: number, frame: Frame): Hit | null {
    if (!this.sets) return null;
    const a = this.sets.great.pick(px, py, frame, 6), b = this.sets.rest.pick(px, py, frame, 5), hit = a && (!b || a.distance <= b.distance + 1) ? a : b;
    // Sites stand on the lines. The small handicap lets a site win when the pointer is on both.
    return hit && { kind: "pipeline", layer: this.id, id: hit.id.replace(/#\d+$/, ""), x: hit.x, y: hit.y, distance: hit.distance + 3 };
  }

  path(id: string) { return this.find(id).flatMap(({ lines }) => lines.map(({ points }) => points)); }

  card({ id }: Pick<Hit, "id">): Card | null {
    const s = this.find(id).at(-1);
    if (!s) return null;
    const { known } = s, rows: Card["rows"] = [{ name: "Length", value: `${whole(s.miles)} miles`, detail: "All its lines on this map" }];
    const moving = s.lines.some((l) => l.way);
    rows.push(known ? { name: "Direction", value: known.route, detail: moving ? undefined : "No single direction, so the line is still" } : { name: "Direction", value: "no data", detail: "No public source found, so the line is still" });
    if (known?.capacity?.length) for (const [part, kbd, date, source] of known.capacity) rows.push({ name: "Capacity", value: perDay(kbd), detail: `${part}, ${date.includes("-") ? monthOf(date) : date}. ${SOURCES[source]}` });
    else rows.push({ name: "Capacity", value: "no data", detail: "EIA publishes no capacity for this line" });
    if (known?.today) rows.push({ name: "Today", value: known.today });
    if (known?.status) rows.push({ name: "Status", value: known.status });
    const limit = this.limits.find((l) => this.find(l.id).includes(s));
    if (limit) rows.push({ name: "Scenario", value: `${Math.round(limit.share * 100)}% less capacity`, detail: `${this.scenario}. Model result, not an observation` });
    return { title: s.name, subtitle: `${CARRIES[s.goods]} pipeline, ${s.operator}`, evidence: "observed", rows, period: "Route as of January 2020", source: SOURCE, note: "The route is generalised. It is not for navigation or digging." };
  }

  list(frame: Frame): readonly Listed[] {
    const [x0, y0, x1, y1] = frame.bounds, near = frame.scale >= FROM.shortPipelines, { x, y } = frame.view;
    return this.systems.filter((s) => (near || isGreat(s)) && !this.hidden.includes(s.goods) && s.box[0] < x1 && s.box[2] > x0 && s.box[1] < y1 && s.box[3] > y0
      && s.lines.some(({ points }) => points.some(([px, py]) => px > x0 && px < x1 && py > y0 && py < y1))).map((s) => {
      const at = nearestTo(s, x, y);
      return { hit: { kind: "pipeline", layer: this.id, id: s.id, x: at[0], y: at[1], distance: 0 }, name: `${s.name} pipeline`, size: `${whole(s.miles)} miles`, weight: s.miles * 10 };
    });
  }

  dispose() {
    this.stops.forEach((stop) => stop());
    for (const set of [this.sets?.great, this.sets?.rest, this.lit, this.limited]) set?.dispose();
    this.object.clear();
  }
}

/** The point of a system closest to a place, for its name and for flying there. */
function nearestTo({ lines }: System, x: number, y: number): XY {
  let best: XY = lines[0]!.points[0]!, least = Infinity;
  for (const { points } of lines) for (let i = 1; i < points.length; i++) {
    const a = points[i - 1]!, b = points[i]!, dx = b[0] - a[0], dy = b[1] - a[1];
    const t = Math.min(1, Math.max(0, ((x - a[0]) * dx + (y - a[1]) * dy) / Math.max(dx * dx + dy * dy, 1e-9)));
    const px = a[0] + dx * t, py = a[1] + dy * t, d = Math.hypot(px - x, py - y);
    if (d < least) { least = d; best = [px, py]; }
  }
  return best;
}
