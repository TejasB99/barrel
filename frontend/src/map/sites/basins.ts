import { Color, Group, type BufferGeometry, type Mesh, type ShaderMaterial } from "three";
import type { Schema } from "../../api/client";
import { appear, FROM, refineryKm, refinerySize } from "../engine/detail";
import { project, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { LineSet } from "../engine/lines";
import type { Card, Frame, Ground, Hit, Label, Layer, Listed } from "../engine/types";
import { COVER, RELIEF, type World } from "../engine/world";
import { fill } from "../flat/fill";
import { triangles } from "../flat/shapes";
import { evidenceOf } from "../inputs";
import { Batch } from "../miniatures/batch";
import type { ModelId } from "../miniatures/models";
import { compose, type Part } from "../miniatures/plant";
import type { SceneContext } from "../scene";
import { load, polygonsOf, type Feature, type FieldFields } from "./files";
import type { Lights } from "./lights";
import { monthOf, whole } from "./names";
import type { Stand } from "./order";
import { dice, type Floors } from "./points";
import { edgeOf, piecesOf, scatter, type Outline } from "./scatter";
import { FLOOR, plate } from "./tanks";

/**
 * Oil fields. Close up, one pumpjack stands for 100,000 barrels a day of a basin's reported crude output, somewhere inside
 * the real outlines of its plays. On the map of the whole country one small group stands for the basin. The flat map draws
 * the outlines themselves, with the name and the output of the basin.
 */

/** Barrels a day, in thousands, that one pumpjack stands for. */
export const ONE_JACK = 100;
/** Basins above this output, in thousand barrels a day, show a group on the map of the whole country. */
export const LARGE_BASIN = 300;
const NOTE = "One pumpjack stands for 100,000 b/d. Positions are illustrative.";

type Basin = Schema<"Basin">;

/** Pumpjacks for an output: one for each full 100,000 b/d. */
export const jacksFor = (kbd: number | null) => (kbd === null ? 0 : Math.floor(kbd / ONE_JACK));

/**
 * EIA draws no outline for the fields of Alaska. They lie round the northern end of the Trans-Alaska Pipeline, which carries
 * their oil, so one group stands there at every scale.
 */
const ALASKA: XY = [-148.62, 70.26];
/** Middle of the platforms in deep water: the place for the name and output of the federal Gulf. Its platforms are their own layer. */
const GULF: XY = [-90.0, 27.75];
/**
 * On the map of the whole country the middle of these two basins lies under the figures of the Gulf Coast or close to the
 * refineries of Corpus Christi. Their groups stand a little to the south-west, still inside the outline.
 */
export const ASIDE: Record<string, XY> = { PERMIAN: [-103.4, 30.95], EAGLE_FORD: [-99.35, 28.45] };
const TITLES: Record<string, string> = { OTHER_LOWER_48: "Other fields, lower 48 states", GULF: "Federal waters of the Gulf", ALASKA: "Alaska" };

/**
 * Outlines of the plays that yield a basin's oil. Plays for gas alone are left out where the basin also has plays for oil,
 * and so are plays at sea. California reports no separate series, but its Monterey plays yield oil.
 */
export function outlinesOf(area: string, fields: readonly Feature<FieldFields>[]): Outline[] {
  const plays = fields.filter(({ properties: p }) => p.kind === "play" && p.output_area === area && p.id !== "mon004"), oil = plays.filter(({ properties: p }) => p.oil_series || p.id.startsWith("mon"));
  return (oil.length ? oil : plays).flatMap((f) => polygonsOf(f).map((rings) => rings.map((ring) => ring.map((p) => project(p[0]!, p[1]!)))));
}

/** Refineries to keep clear of: position, and half width at the scale where pumpjacks first stand alone. */
export interface Neighbour { x: number; y: number; km: number }

/** Ground for a pumpjack: dry land on both levels of the map, level where possible, away from refineries, and on no hexagon that is drawn as another country. */
export function isGood(world: World, neighbours: readonly Neighbour[], x: number, y: number, ease: number): boolean {
  const { coarse, fine } = world, a = coarse.at(x, y), b = fine.at(x, y);
  if (a < 0 || coarse.isWater(a) || (b >= 0 && fine.isWater(b))) return false;
  if (ease < 2 && (coarse.cover[a] === COVER.foreign || (b >= 0 && fine.cover[b] === COVER.foreign))) return false;
  if (ease < 2 && (coarse.relief[a]! >= RELIEF.mountains || (b >= 0 && fine.relief[b]! >= RELIEF.mountains))) return false;
  return ease > 0 || !neighbours.some((n) => Math.hypot(n.x - x, n.y - y) < n.km + 11);
}

/**
 * Size of a single pumpjack. A basin with many of them needs small ones as long as they stand close together on the screen.
 * They grow as the reader comes closer, until the beam and the head can be seen at work.
 */
export function jackSize(scale: number): number {
  const t = Math.min(1, Math.max(0, Math.log2(scale / 0.9) / 1.6));
  return 0.4 + 0.4 * t * t * (3 - 2 * t);
}
/** The ground that other sites leave free for one: little from far away, and more from the scale where it has grown. */
const ROOM = [0.42, 0.6] as const, GROWN = 1.5;

const jack = (x: number, y: number, size: number, turn = 0): Part => ({ model: "pumpjack", x, y, z: FLOOR, size, turn });
/** The tanks of a well are the smallest things on the map. From farther away they would only be bright dots beside the pumpjack. */
const tank = (x: number, y: number, size: number, i: number): Part => ({ model: i % 3 === 1 ? "tank" : "coneTank", x, y, z: FLOOR, size, fill: 0.3, between: [84, 1e9] });
/** Lit yards with one pumpjack and the small tanks that hold what it lifts, a few kinds of them. Places and sizes are shares of the circle. */
const WELLS: readonly (readonly Part[])[] = [[0.26, 0.5, 0.74], [0.36, 0.64], [0.12, 0.36, 0.6], [0.55]].map((tanks) => [plate(-0.88, -0.5, 0.88, 0.47, "yard"), jack(-0.05, 0.14, 0.86), ...tanks.map((x, i) => tank(x, -0.33, tanks.length > 1 ? 0.165 : 0.22, i))]);
/** For a whole basin, on the map of the whole country: one pumpjack that reads from afar, and two behind it. */
const GROUP: readonly Part[] = [plate(-0.9, -0.5, 0.9, 0.56, "yard"), jack(-0.02, -0.16, 0.88), jack(-0.46, 0.36, 0.46, 0.12), jack(0.47, 0.36, 0.46, -0.1)];
/** Bright edge of the pumpjacks of a basin that the reader points at. There can be 68 of them, so it stays soft. */
const LIT = 0.4;
/** Light of a yard and of a group on the land around them, against that of a refinery. */
const GLOW = { well: 0.42, group: 0.8 };
/** Size of the group. It follows the output between two limits. */
const groupSize = (kbd: number) => Math.min(1.4, Math.max(0.85, 0.6 * Math.sqrt(kbd / 1000)));

/** A single pumpjack on its yard, or the group of a basin. */
interface Well { basin: number; x: number; y: number; ground: Ground; size: number; turn: number; parts: readonly Part[]; from?: number; to?: number; /** Its copies in the batches, in the order of `parts`. */ slots: { batch: Batch; index: number }[] }

const copiesOf = ({ x, y, ground, size, turn, from, to, parts }: Well) => compose(parts, { x, y, ground, size, turn, from, to });

/** Where the name of a basin stands: under its group from far away, across its field from close by, or on the flat map. */
type Look = "far" | "near" | "flat";
interface Name { basin: string; label: Label; on: readonly Look[] }
/** Basins on the flat map: a soft fill, so that nobody takes the outline for a pipeline. The fields that share one figure have no name there. They are weaker, and wait until the reader is closer. */
const FIELD = { fill: 0.13, line: 0.6 }, SHARED = { fill: 0.07, line: 0.35 };
/** What is left of the fill where the regions have the colours of a measure. Those colours are figures, so nothing may change them much. */
const ON_COLOUR = 0.4;
/** Pixels that the middle of a field covers. They are few, but with them the name may also stand beside that point. */
const MIDDLE = [10, 6, 6] as const;
export const SAND = "#c2a377";
const PAINT = /* glsl */ `
uniform vec3 uSand;
void main() {
  gl_FragColor = vec4(uSand, uShown);
  #include <colorspace_fragment>
}`;
interface Fields { look: typeof FIELD; line: LineSet; area: Mesh<BufferGeometry, ShaderMaterial> }
/** Pixels from the middle of a name to its sides, and up and down. There the name answers the pointer. It lies over the pipelines, so it wins against them, but not against the mark of a site. */
const NAME = [52, 15] as const, ON_NAME = 2;

export class BasinLayer implements Layer {
  readonly id = "basins";
  readonly object = new Group();
  /** Changes whenever the pumpjacks take other places. */
  moves = 0;
  private asked = false;
  private fields: Feature<FieldFields>[] | null = null;
  private outlines = new Map<string, Outline[]>();
  private readonly batches = new Map<ModelId, Batch>();
  private wells: Well[] = [];
  /** The well of each pumpjack, by its number in the batch. */
  private owners: Well[] = [];
  private names: Name[] = [];
  private written: Record<Look, Label[]> = { far: [], near: [], flat: [] };
  private isFlat = false;
  /** Edge of each basin, worked out once. */
  private readonly edges = new Map<string, XY[][]>();
  /** The flat map: the basins with a name, and the fields that share one figure. */
  private flat: { named: Fields; shared: Fields } | null = null;
  /** The scale that the pumpjacks were last sized for. */
  private scale = 1;
  private lit = "";
  private hovered = "";
  /** Outline of the basin that the reader points at. */
  private edge: LineSet | null = null;
  private readonly stops: (() => void)[];

  constructor(private readonly context: SceneContext, private readonly floors: Floors, private readonly lights?: Lights) {
    const { engine, inputs } = context, again = () => this.build(), mark = () => this.mark();
    this.stops = [
      inputs.on("basins", again), inputs.on("refineries", again), inputs.on("pointed", mark), inputs.on("selected", mark),
      engine.on("hover", (hit) => { this.hovered = hit?.layer === this.id ? hit.id : ""; mark(); }),
    ];
  }

  private get all(): Basin[] { return this.context.inputs.get("basins")?.basins ?? []; }

  /** One group or many single pumpjacks for each basin with a reported output. */
  private build() {
    const { fields, all, batches, context: { world, inputs, engine } } = this, wells: Well[] = this.wells = [];
    for (const batch of batches.values()) batch.dispose();
    batches.clear();
    this.dropFlat();
    this.object.clear();
    this.owners = [];
    this.names = [];
    this.moves++;
    this.lights?.put(this.id, []);
    if (!fields || !all.length) return;
    const neighbours = (inputs.get("refineries")?.refineries ?? []).map((r): Neighbour => { const [x, y] = project(r.lon, r.lat); return { x, y, km: (refinerySize(r.capacity_bcd / 1000) * refineryKm(FROM.pumpjacks)) / 2 }; });
    all.forEach(({ id, output }, basin) => {
      if (output === null) return;
      const outlines = outlinesOf(id, fields), roll = dice(id), turn = () => -0.42 + 0.84 * roll();
      const add = (parts: Well["parts"], [x, y]: XY, size: number, lean: number, when: Pick<Well, "from" | "to">) => wells.push({ basin, x, y, ground: world.ground(x, y), size, turn: lean, parts, ...when, slots: [] });
      this.outlines.set(id, outlines);
      const places = outlines.length ? scatter(outlines, jacksFor(output), id, (x, y, ease) => isGood(world, neighbours, x, y, ease)) : [];
      for (const place of places) add(WELLS[Math.floor(roll() * WELLS.length)]!, place, jackSize(this.scale), turn(), { from: FROM.pumpjacks });
      if (id === "OTHER_LOWER_48") return;
      const isLarge = output >= LARGE_BASIN, size = groupSize(output), words = { text: TITLES[id] ?? this.all[basin]!.name, detail: `${whole(output)} kb/d crude`, priority: PRIORITY.asset + 20 + Math.min(70, output / 100) };
      if (id === "ALASKA") {
        const [x, y] = project(...ALASKA);
        add(GROUP, [x, y], size, turn() * 0.6, {});
        this.names.push({ basin: id, on: ["far", "near", "flat"], label: { ...words, id, kind: "asset", x, y, lift: 26, to: 5 } });
        return;
      }
      const field = id === "GULF" ? project(...GULF) : middle(places), across = ([x, y]: XY, from: number): Label => ({ ...words, id, kind: "region", x, y, from, to: 5 });
      if (field) {
        const group = ASIDE[id] ? project(...ASIDE[id]) : field;
        if (isLarge && id !== "GULF") add(GROUP, group, size, turn() * 0.6, places.length ? { to: FROM.pumpjacks } : {});
        if (isLarge) this.names.push({ basin: id, on: ["far"], label: { ...words, id: `${id} group`, kind: "asset", x: group[0], y: group[1], ...(id === "GULF" ? { lift: 0 } : { covers: [17 * size, 14 * size, 8.5 * size] }) } });
        this.names.push({ basin: id, on: ["near"], label: across(places.length ? gapNear(places, field) : field, isLarge ? 0 : FROM.pumpjacks * 1.3) });
      }
      // The flat map fills every field, so there a field without a pumpjack has a name too.
      const at = field ?? (outlines.length ? centreOf(outlines[0]![0]!) : null);
      if (!at) return;
      // On the map of the whole country the regions have the wide letters of an atlas, so the basins take those of a site.
      this.names.push({ basin: id, on: ["flat"], label: { ...words, id: `${id} group`, kind: "asset", x: at[0], y: at[1], covers: MIDDLE, to: FROM.pumpjacks, ...(!isLarge && { priority: PRIORITY.water }) } });
      this.names.push({ basin: id, on: ["flat"], label: across(at, FROM.pumpjacks) });
    });
    const counts = new Map<ModelId, number>();
    for (const { parts } of wells) for (const { model } of parts) counts.set(model, (counts.get(model) ?? 0) + 1);
    for (const [model, count] of counts) { const batch = new Batch(model, count); batches.set(model, batch); this.object.add(batch.object); }
    for (const well of wells) well.slots = copiesOf(well).map(({ model, copy }) => {
      const batch = batches.get(model)!, index = batch.count;
      batch.set(index, copy);
      if (model === "pumpjack") this.owners.push(well);
      return { batch, index };
    });
    // Pumpjacks stand first, so that their number is right at every scale. Terminals beside them wait for room.
    this.floors.solid.put(this.id, wells.flatMap(({ x, y, size, parts, from = 0.1, to }): Stand[] => {
      const own = { x, y, rank: 2000, fixed: true };
      return parts === GROUP ? [{ ...own, reach: size * 0.95, from, to }] : [{ ...own, reach: ROOM[0], from, to: GROWN }, { ...own, reach: ROOM[1], from: GROWN }];
    }));
    this.lights?.put(this.id, wells.map((thing) => ({ thing, from: thing.from ?? 0, to: thing.to ?? Infinity, strength: thing.parts === GROUP ? GLOW.group : GLOW.well })));
    this.lit = "";
    this.mark();
    engine.invalidate();
  }

  private mark() {
    const { inputs, engine, world } = this.context, of = (key: "pointed" | "selected") => { const it = inputs.get(key); return it?.kind === "basin" ? it.id : ""; };
    const lit = this.hovered || of("pointed") || of("selected");
    const write = (names: readonly Name[]) => names.map(({ basin, label }) => (basin === lit ? { ...label, strong: true, priority: PRIORITY.selected } : label));
    const on = (look: Look) => write(this.names.filter((n) => n.on.includes(look)));
    this.written = { far: on("far"), near: on("near"), flat: on("flat") };
    if (lit === this.lit || !this.wells.length) return;
    this.lit = lit;
    this.owners.forEach(({ basin }, i) => this.batches.get("pumpjack")!.set(i, { highlight: this.all[basin]!.id === lit ? LIT : 0 }));
    if (this.edge) this.object.remove(this.edge.object);
    this.edge?.dispose();
    const edge = this.edgeFor(lit);
    this.edge = edge.length ? new LineSet(edge.map((points, i) => ({ id: String(i), points, color: "#d8b98a", width: 1.3, opacity: 0.8, casing: 1.4 })), { world, order: 2 }) : null;
    if (this.edge) this.object.add(this.edge.object);
    engine.invalidate();
  }

  private edgeFor(id: string): XY[][] {
    let edge = this.edges.get(id);
    if (!edge) this.edges.set(id, (edge = edgeOf(this.outlines.get(id) ?? [])));
    return edge;
  }

  /** Work out the edge of one more basin, or draw them all when they are known. True while there is more to do, so the switch to the flat map never stops. */
  private drawFlat(): boolean {
    const { context: { world }, all } = this, ids = all.filter(({ id }) => this.outlines.get(id)?.length).map(({ id }) => id), next = ids.find((id) => !this.edges.has(id));
    if (next) { this.edgeFor(next); return true; }
    const draw = (own: readonly string[], look: typeof FIELD): Fields => {
      const line = new LineSet(own.flatMap((id) => this.edgeFor(id).map((points, i) => ({ id: `${id}#${i}`, points, color: SAND, width: 1, opacity: look.line }))), { world, order: 1 });
      const area = fill(triangles(own.map((id) => ({ polygons: piecesOf(this.edgeFor(id)), tag: 0 }))), PAINT, { uSand: { value: new Color(SAND) } });
      this.object.add(area, line.object);
      return { look, line, area };
    };
    this.flat = { named: draw(ids.filter((id) => id !== "OTHER_LOWER_48"), FIELD), shared: draw(ids.filter((id) => id === "OTHER_LOWER_48"), SHARED) };
    return false;
  }

  private showFlat({ look, line, area }: Fields, frame: Frame, shown: number) {
    const isOnColour = this.context.inputs.get("measure") !== null && frame.shown("measure") > 0;
    line.update(frame, shown);
    area.visible = shown > 0;
    area.material.uniforms.uShown!.value = shown * look.fill * (isOnColour ? ON_COLOUR : 1);
  }

  private dropFlat() {
    for (const { line, area } of Object.values(this.flat ?? {})) {
      this.object.remove(line.object, area);
      line.dispose();
      area.geometry.dispose();
      area.material.dispose();
    }
    this.flat = null;
  }

  update(frame: Frame): boolean {
    if (!this.asked) {
      this.asked = true;
      load("fields").then((fields) => { this.fields = fields; this.build(); }).catch((e) => { console.error(e); this.asked = false; });
    }
    const shown = frame.shown(this.id), solid = shown * frame.mix.hex, flat = shown * (frame.mix.terminal + frame.mix.flows), size = jackSize(frame.scale);
    this.isFlat = frame.mix.hex < 0.5;
    if (Math.abs(size - jackSize(this.scale)) > 0.004) {
      this.scale = frame.scale;
      for (const well of this.wells) if (well.parts !== GROUP) {
        well.size = size;
        copiesOf(well).forEach(({ copy }, k) => { const { batch, index } = well.slots[k]!; batch.set(index, copy); });
      }
    }
    let nods = false;
    for (const batch of this.batches.values()) if (batch.update(frame, solid)) nods = true;
    const isBusy = flat > 0 && !this.flat && this.wells.length > 0 && this.drawFlat();
    if (this.flat) {
      this.showFlat(this.flat.named, frame, flat);
      this.showFlat(this.flat.shared, frame, flat * appear(frame.scale, FROM.pumpjacks));
    }
    return this.edge?.update(frame, shown) || nods || isBusy;
  }

  /** One kind of names at a time, so that no basin is ever named twice, or not at all. */
  labels({ scale }: Pick<Frame, "scale">) { return this.isFlat ? this.written.flat : scale < FROM.pumpjacks ? this.written.far : this.written.near; }

  /** Ground under the yards at a scale, for the terrain: see `ground.ts`. */
  clears(scale: number) {
    return this.wells.flatMap(({ x, y, parts, size, from = 0, to = Infinity }) => (scale >= from && scale < to ? [{ at: [x, y] as XY, size: parts === GROUP ? size : jackSize(scale) }] : []));
  }

  pick(px: number, py: number, frame: Frame): Hit | null {
    if (this.isFlat) return this.pickFlat(px, py, frame);
    const well = this.owners[this.batches.get("pumpjack")?.pick(px, py, frame) ?? -1];
    return well ? { kind: "basin", layer: this.id, id: this.all[well.basin]!.id, x: well.x, y: well.y, distance: 0 } : null;
  }

  /** On the flat map a field answers at its outline and at its name. Between them the reader still reaches the region below. */
  private pickFlat(px: number, py: number, frame: Frame): Hit | null {
    const { flat } = this, { camera, scale } = frame, name = this.names.find(({ on, label: { x, y, from = 0, to = Infinity } }) => {
      if (!on.includes("flat") || scale < from || scale > to) return false;
      const at = camera.screenOf(x, y, 0);
      return Math.abs(at.x - px) < NAME[0] && Math.abs(at.y - py) < NAME[1];
    });
    if (name) return { kind: "basin", layer: this.id, id: name.basin, x: name.label.x, y: name.label.y, distance: ON_NAME };
    const line = flat?.named.line.pick(px, py, frame, 5) ?? flat?.shared.line.pick(px, py, frame, 5);
    return line ? { kind: "basin", layer: this.id, id: line.id.split("#")[0]!, x: line.x, y: line.y, distance: line.distance + 4 } : null;
  }

  card({ id }: Pick<Hit, "id">): Card | null {
    const report = this.context.inputs.get("basins"), basin = report?.basins.find((b) => b.id === id);
    if (!report || !basin) return null;
    const { output } = basin, count = this.isFlat ? 0 : this.wells.filter((w) => this.all[w.basin] === basin && w.parts !== GROUP).length;
    const where = id === "OTHER_LOWER_48" ? "EIA reports one figure for all these fields together"
      : id === "ALASKA" ? `EIA publishes no outline of these fields. The ${this.isFlat ? "name" : "group"} stands where the Trans-Alaska Pipeline begins`
      : id === "GULF" ? "Platforms stand at their real positions"
      : "Outlines: EIA, tight oil and shale gas plays, December 2021";
    return {
      title: TITLES[id] ?? basin.name, subtitle: "Crude oil output", evidence: evidenceOf(report.data_class),
      rows: [
        { name: "Output", value: output === null ? "no data" : `${whole(output)} kb/d` }, ...(count ? [{ name: "Pumpjacks", value: String(count), detail: "From one step closer" }] : []), { name: "Area", value: id === "GULF" ? "Offshore" : "Onshore", detail: where },
      ],
      period: `In ${monthOf(report.month)}`, source: `${report.source}, released ${new Date(report.released).toLocaleDateString("en-US", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}`, ref: basin.series,
      note: [report.note, id !== "GULF" && !this.isFlat && NOTE].filter(Boolean).join(" ") || undefined,
    };
  }

  list(frame: Frame): Listed[] {
    const [x0, y0, x1, y1] = frame.bounds, inside = (x: number, y: number) => x > x0 && x < x1 && y > y0 && y < y1;
    return this.all.flatMap((b, i) => {
      const name = this.names.find((n) => n.basin === b.id && n.on.some((look) => (look === "flat") === this.isFlat))?.label, well = this.wells.find((w) => w.basin === i && inside(w.x, w.y)), at = well ?? (name && inside(name.x, name.y) ? name : null);
      return at ? [{ hit: { kind: "basin" as const, layer: this.id, id: b.id, x: at.x, y: at.y, distance: 0 }, name: TITLES[b.id] ?? b.name, size: b.output === null ? "no data" : `${whole(b.output)} kb/d`, weight: (b.output ?? 0) * 100 }] : [];
    });
  }

  dispose() {
    this.stops.forEach((stop) => stop());
    for (const batch of this.batches.values()) batch.dispose();
    this.edge?.dispose();
    this.dropFlat();
    this.object.clear();
  }
}

/** The place closest to the middle of all: always inside the outline, unlike the middle itself. */
function middle(places: readonly XY[]): XY | null {
  if (!places.length) return null;
  const x = places.reduce((sum, p) => sum + p[0], 0) / places.length, y = places.reduce((sum, p) => sum + p[1], 0) / places.length;
  return places.reduce((best, p) => (Math.hypot(p[0] - x, p[1] - y) < Math.hypot(best[0] - x, best[1] - y) ? p : best));
}

/** The middle of the area inside a ring. */
function centreOf(ring: readonly XY[]): XY {
  let x = 0, y = 0, area = 0;
  for (let i = 1; i < ring.length; i++) {
    const [ax, ay] = ring[i - 1]!, [bx, by] = ring[i]!, part = ax * by - bx * ay;
    area += part;
    x += (ax + bx) * part;
    y += (ay + by) * part;
  }
  return [x / (3 * area), y / (3 * area)];
}

/** A gap between pumpjacks for a name, close to the middle of a field. A name is wider than it is high, so a neighbour above or below may stand closer than one beside it. */
export function gapNear(places: readonly XY[], [x, y]: XY): XY {
  let best: XY = [x, y], most = -Infinity;
  for (let i = -8; i <= 8; i++) for (let j = -8; j <= 8; j++) {
    const at: XY = [x + i * 9, y + j * 7], gap = Math.min(...places.map((p) => Math.max(Math.abs(p[0] - at[0]) / 2.5, Math.abs(p[1] - at[1])))), worth = Math.min(gap, 32) - 0.12 * Math.hypot(i * 9, j * 7);
    if (worth > most) { most = worth; best = at; }
  }
  return best;
}
