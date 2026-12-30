import { Group } from "three";
import { unitKm } from "../engine/detail";
import type { MapEngine } from "../engine/engine";
import { PRIORITY } from "../engine/labels";
import { shared } from "../engine/shading";
import { Symbols, type MapSymbol } from "../engine/symbols";
import type { XY } from "../engine/geo";
import type { Card, Frame, Ground, Hit, HitKind, Label, LabelKind, Layer, Listed } from "../engine/types";
import { Batch, gapTo } from "../miniatures/batch";
import type { ModelId } from "../miniatures/models";
import { compose, type Part } from "../miniatures/plant";
import { ALARM } from "../palette";
import { Tethers } from "../refineries/tethers";
import type { SceneContext } from "../scene";
import type { Lights } from "./lights";
import { brief } from "./names";
import { FLAT, Floor, SOLID, type Place, type Spot, type Stand } from "./order";

/** One miniature of a site. It can stand lower than the rest, in the water, and have less light. */
export interface SitePart extends Part { ground?: Ground; /** 0 dark, 1 lit. */ lamps?: number }

/** Where and how a site stands on the map plane, in km. Places and sizes of the parts are shares of the site's circle. */
export interface Pose {
  x: number;
  y: number;
  ground: Ground;
  turn?: number;
  /** Steps of the whole site away from its place: east and north, in half-widths of the 300,000 b/d plant. */
  shift?: readonly [number, number];
  parts: readonly SitePart[];
}

/** A place with a name: a terminal, a dock, a platform. */
export interface Site extends Pose {
  id: string;
  kind: HitKind;
  /** Its real position, when the miniature stands beside it. Symbols on the flat maps always use the real one. */
  real?: XY;
  /** Half its width, against the plant of 300,000 b/d. */
  size: number;
  /** Height against its size, for the pointer and for names that must not cover it. */
  tall?: number;
  /** Its `shift` leads over land, so the height of the ground under it changes with the zoom. */
  follows?: boolean;
  /** Light that it throws on the land around it, against that of a refinery. */
  glow?: number;

  // Order: scales between which it may stand, and who gives way.
  from: number;
  to?: number;
  rank: number;
  /** Other poses for when something larger covers this one, the best first, with the same models in the same order. Without a ground of its own a pose follows the land. */
  others?: () => Iterable<Partial<Pose> & Pick<Spot, "from" | "isFirm">>;
  patience?: number;

  /** Flat symbol. Null for a second pose of a site that already has one. */
  mark: (Pick<MapSymbol, "shape" | "size" | "fill"> & Partial<MapSymbol>) | null;
  /** Scale from which the symbol may show, where the miniature has to wait for the small hexagons. The flat maps draw the true coast. */
  markFrom?: number;

  // Words
  name: string;
  /** Second line of the name on the map, such as a capacity. */
  detail?: string;
  label: { kind: LabelKind; priority: number; from: number };
  /** For the list: "8.48 million bbl", and what puts it before others. */
  amount: string;
  weight: number;
  card(also: readonly Site[]): Card;
}

/** Sites that come from the same files. They are read once, when the reader first comes near the scale where they appear. */
export interface SiteGroup {
  from: number;
  read(): Promise<Site[]>;
}

/** Milliseconds of work before the browser gets its turn. */
const TURN = 10;
/** Make many sites out of a list, a few at a time, so that the map does not stand still meanwhile. */
export async function paced<T, R>(list: readonly T[], make: (item: T) => R): Promise<R[]> {
  const made: R[] = [];
  let until = performance.now() + TURN;
  for (const item of list) {
    made.push(make(item));
    if (performance.now() < until) continue;
    await new Promise((go) => setTimeout(go));
    until = performance.now() + TURN;
  }
  return made;
}

/** Milliseconds of work on the order of the sites at a time: little while the map moves, more while it rests. */
const MOVING = 3, RESTING = 8;

/** The order on the ground, one for miniatures and one for symbols, shared by all layers of sites. */
export class Floors {
  readonly solid: Floor;
  readonly flat: Floor;
  private drawn = -1;
  private timer = 0;
  private slice = RESTING;
  private isFlat = false;

  /** `look` runs before each picture: it tells the floors when other layers have moved. */
  constructor(private readonly engine: MapEngine, most: number, private readonly look: (floors: Floors, frame: Frame) => void) {
    this.solid = new Floor(most, SOLID);
    this.flat = new Floor(most, FLAT);
  }

  /** Every layer of sites calls this. It looks once for each picture whether the order still holds. */
  settle(frame: Frame) {
    const { frames } = this.engine.stats;
    if (frames === this.drawn) return;
    this.drawn = frames;
    this.slice = frame.moving ? MOVING : RESTING;
    this.isFlat = frame.mix.hex < 0.5;
    this.look(this, frame);
    // While one mode fades into another, a weight of zero does not mean "switched off".
    if (frame.mix.hex === 1) this.solid.only((id) => frame.shown(id) > 0);
    else if (frame.mix.hex === 0 && frame.mix.fundamentals === 0) this.flat.only((id) => frame.shown(id) > 0);
    if (!this.timer && this.isBusy) this.work();
  }

  /** True until every site knows its place. */
  get isBusy() { return this.solid.isBusy || this.flat.isBusy; }

  /** The work goes on between two pictures. A picture takes far longer than one slice of it, so waiting for the next one would leave the reader with an empty coast for seconds. */
  private readonly work = () => {
    // The order that the reader sees comes first.
    const [first, second] = this.isFlat ? [this.flat, this.solid] : [this.solid, this.flat], floor = first.isBusy ? first : second;
    this.timer = 0;
    if (!floor.settle(this.slice)) this.engine.invalidate();
    if (this.isBusy) this.timer = setTimeout(this.work);
  };
}

const placeOf = ({ x, y, real }: Site, flat: boolean): XY => (flat && real ? real : [x, y]);

/** A port has several poses. Its name and the scale where a pose begins tell them apart. */
const keyOf = ({ id, from }: Site) => `${id}/${from}`;

/** The floors know a `Stand` again by the object itself, so each site keeps the one it got first. */
function once(make: (site: Site) => Stand) {
  const known = new WeakMap<Site, Stand>();
  return (site: Site) => {
    let stand = known.get(site);
    if (!stand) known.set(site, (stand = make(site)));
    return stand;
  };
}
/** The room a site needs, as a miniature and as a symbol. */
export const solidStand = once(({ x, y, shift, from, to, rank, size, others, patience }) => ({ x, y, shift, from, to, rank, reach: size, others: others as Stand["others"], patience }));
export const flatStand = once((site) => {
  const [x, y] = placeOf(site, true), { from, rank, mark, markFrom = from } = site;
  return { x, y, from: markFrom, to: mark ? undefined : 0, rank, reach: (mark?.size ?? 0) / 2 };
});

/** The miniatures of a site. */
const copiesOf = ({ parts, x, y, ground, size, turn, shift: [east, north] = [0, 0] }: Pose & { size: number }) => compose(parts, { x, y, ground, size, turn }).map(({ model, copy }, i) => {
  const [sx, sy, sz] = copy.shift!;
  return { model, copy: { ...copy, shift: [sx + east, sy + north, sz] as const, ground: parts[i]!.ground ?? ground, lamps: parts[i]!.lamps ?? 1 } };
});

interface Slot { batch: Batch; index: number }

/** A scale that no reader reaches. */
const NEVER = 1e9;
/** Height of a small name in pixels, alone and with its second line, and the gap between a site and that name. */
const ONE = 12, TWO = 26, GAP = 5;
/** Models leave the corners of their circle empty: half of what one covers, as a share of its size. */
const BODY = 0.8;
/** Lines to real places in one picture. */
const LINES = 60;

/** Any layer of sites: miniatures in Hex World, symbols on the flat maps, and the same names and facts in both. */
export class SiteLayer implements Layer {
  readonly object = new Group();
  private sites: Site[] = [];
  private readonly loaded: (Site[] | null)[];
  private readonly asked: boolean[];
  private readonly batches = new Map<ModelId, Batch>();
  private slots: Slot[][] = [];
  private symbols: Symbols | null = null;
  private readonly tethers = new Tethers(LINES, -1);

  // What the floors found for each site, by position in `sites`.
  private solid: readonly Place[] = [];
  private flat: readonly Place[] = [];
  /** The sites as they stand now, and which of its other poses each one took. */
  private poses: Site[] = [];
  private others: (Spot | undefined)[] = [];
  /** Those that stand beside their place on land. They move a little with the zoom, so the ground under them changes. */
  private readonly loose = new Set<number>();
  /** Scales between which each miniature stands. */
  private start: number[] = [];
  private until: number[] = [];
  /** The pose of the same site for the next range of scales, or -1. */
  private next: number[] = [];

  /** Sites in view, and the names among them. Two lists take turns while the map moves, so a new view makes no garbage. */
  private readonly inView: number[] = [];
  private names: [Label[], Label[]] = [[], []];
  private labelOf: (Label & { covers: [side: number, up: number, down: number] })[] = [];
  private seen = { x: 0, y: 0, scale: 0, pitch: 0, bearing: 0, flat: false, width: 0, version: -1 };
  private version = 0;

  // What the reader and a scenario point at.
  private hovered = "";
  private marked: number[] = [];
  /** Share of the normal capacity that a scenario takes away. */
  private limited = new Map<number, number>();
  private readonly stops: (() => void)[];

  constructor(private readonly context: SceneContext, private readonly floors: Floors, readonly id: string, private readonly groups: readonly SiteGroup[], private readonly lights?: Lights) {
    this.loaded = groups.map(() => null);
    this.asked = groups.map(() => false);
    this.object.add(this.tethers.object);
    const { engine, inputs } = context, again = () => this.mark();
    this.stops = [
      engine.on("hover", (hit) => {
        const id = hit?.layer === this.id ? hit.id : "";
        if (id === this.hovered) return;
        this.hovered = id;
        this.mark();
      }),
      inputs.on("selected", again), inputs.on("pointed", again), inputs.on("scenario", again),
    ];
  }

  // Reading

  private async read(i: number) {
    try {
      this.loaded[i] = await this.groups[i]!.read();
      this.build();
    } catch (error) {
      console.error(error);
      this.asked[i] = false;
    }
  }

  private build() {
    // More sites of the same layer have arrived. Those that stand already keep their places until the floors know better.
    const old = new Map(this.sites.map((s, i) => [keyOf(s), { solid: this.solid[i]!, flat: this.flat[i]! }]));
    this.clear();
    // Large sites first: symbols with a higher number lie on top, and small ones must not hide under large ones.
    const sites = this.sites = this.loaded.flatMap((group) => group ?? []).sort((a, b) => b.rank - a.rank);
    const counts = new Map<ModelId, number>();
    for (const { parts } of sites) for (const { model } of parts) counts.set(model, (counts.get(model) ?? 0) + 1);
    for (const [model, count] of counts) {
      const batch = new Batch(model, count);
      this.batches.set(model, batch);
      this.object.add(batch.object);
    }
    // A new site does not stand before the floors have found a place for it.
    this.slots = sites.map((site) => copiesOf(site).map(({ model, copy }) => {
      const batch = this.batches.get(model)!, index = batch.count;
      batch.set(index, { ...copy, from: NEVER });
      return { batch, index };
    }));
    const symbols = this.symbols = new Symbols(sites.length);
    this.object.add(symbols.object);
    sites.forEach((s, i) => { const [x, y] = placeOf(s, true); symbols.set(i, { x, y, ground: s.ground, ...(s.mark ?? { shape: "disc", size: 1, fill: null, opacity: 0, to: 1e-3 }), from: NEVER }); });
    this.labelOf = sites.map((s) => ({ id: keyOf(s), kind: s.label.kind, text: brief(s.name), detail: s.detail, x: s.x, y: s.y, priority: s.label.priority, covers: [0, 0, 1] }));

    sites.forEach((s, i) => { if (s.follows) this.loose.add(i); });

    const known = sites.map((s) => old.get(keyOf(s)));
    Object.assign(this, { solid: known.map((k): Place => k?.solid ?? { from: Infinity }), poses: [...sites], others: sites.map(() => undefined), start: [], until: [] });
    const starts = new Map(sites.map((s, i) => [keyOf(s), i] as const));
    this.next = sites.map((s) => (s.to ? starts.get(keyOf({ ...s, from: s.to })) ?? -1 : -1));
    this.settleFlat(known.map((k): Place => k?.flat ?? { from: Infinity }));
    this.floors.solid.put(this.id, sites.map(solidStand), (places) => { this.solid = places; this.settle(); });
    this.floors.flat.put(this.id, sites.map(flatStand), (places) => this.settleFlat(places));
    this.mark();
    this.context.engine.invalidate();
  }

  private settleFlat(places: readonly Place[]) {
    this.flat = places;
    places.forEach(({ from }, i) => { if (this.sites[i]!.mark) this.symbols!.set(i, { from: Math.min(from, NEVER) }); });
    this.version++;
  }

  /** Give every site the pose and the scales that the floor found for it. */
  private settle() {
    const { sites, solid, next, poses, slots } = this, joined = new Set<number>();
    sites.forEach((site, i) => {
      const other = solid[i]!.other as Partial<Site> & Spot | undefined, was = this.others[i];
      if (other === was || (other && was && other.x === was.x && other.y === was.y && other.shift?.[0] === was.shift?.[0] && other.shift?.[1] === was.shift?.[1])) return;
      this.others[i] = other;
      poses[i] = other ? { ...site, ...other, from: site.from } : site;
      this.labelOf[i] = { ...this.labelOf[i]!, covers: [0, 0, 1] };
      if (other ? !other.ground : site.follows) this.loose.add(i); else this.loose.delete(i);
      copiesOf(poses[i]!).forEach(({ copy }, k) => { const { batch, index } = slots[i]![k]!; batch.set(index, copy); });
    });
    // A port has one pose for each range of scales. Two in a row in the same place become one, so nothing sinks and rises for no reason.
    const until = sites.map(({ to = NEVER }) => to);
    const isSame = (a: Site, b: Site) => Math.hypot(a.x - b.x, a.y - b.y) < 0.5 && a.shift?.[0] === b.shift?.[0] && a.shift?.[1] === b.shift?.[1];
    sites.forEach((_, i) => {
      if (joined.has(i) || !Number.isFinite(solid[i]!.from)) return;
      for (let n = next[i]!; n >= 0 && isSame(poses[i]!, poses[n]!) && solid[n]!.from <= sites[n]!.from * 1.2; n = next[n]!) { until[i] = until[n]!; joined.add(n); }
    });
    // One that the reader points at stands at every scale, in the pose that belongs to it.
    const start = sites.map(({ mark, from }, i) => (joined.has(i) ? NEVER : this.marked.includes(i) ? (mark ? 0 : from) : Math.min(solid[i]!.from, NEVER)));
    slots.forEach((all, i) => {
      if (start[i] !== this.start[i] || until[i] !== this.until[i]) for (const { batch, index } of all) batch.set(index, { from: start[i]!, to: until[i]! });
    });
    Object.assign(this, { start, until });
    this.lights?.put(this.id, poses.flatMap((thing, i) => (thing.glow && start[i]! < NEVER ? [{ thing, from: start[i]!, to: until[i]!, strength: thing.glow * (1 - (this.limited.get(i) ?? 0)) }] : [])));
    this.version++;
  }

  // State

  private find(id: string) { return this.sites.flatMap((s, i) => (s.id === id ? [i] : [])); }

  /** Light the sites that the reader points at, and give a beacon to those that a scenario limits. */
  private mark() {
    if (!this.sites.length) return;
    const { inputs, engine } = this.context, kinds = new Set(this.sites.map((s) => s.kind)), of = (key: "selected" | "pointed") => { const it = inputs.get(key); return it && kinds.has(it.kind) ? this.find(it.id) : []; };
    const selected = of("selected"), next = [...new Set([...this.find(this.hovered), ...of("pointed"), ...selected])];
    const light = (i: number, highlight: number) => {
      for (const { batch, index } of this.slots[i]!) batch.set(index, { highlight: highlight && 1 });
      this.symbols!.set(i, { highlight });
    };
    for (const i of this.marked) if (!next.includes(i)) light(i, 0);
    for (const i of next) light(i, selected.includes(i) ? 1 : 0.6);
    this.marked = next;

    const before = this.limited, limits = inputs.get("scenario")?.limits ?? [];
    this.limited = new Map(limits.filter((l) => l.share > 0 && kinds.has(l.kind)).flatMap((l) => this.find(l.id).map((i) => [i, l.share] as const)));
    for (const i of new Set([...before.keys(), ...this.limited.keys()])) {
      const alarm = this.limited.has(i) ? 1 : 0;
      // A farm has one beacon in each of its forms. Only one form shows at a time.
      this.sites[i]!.parts.forEach(({ beacon }, k) => { if (beacon) { const { batch, index } = this.slots[i]![k]!; batch.set(index, { alarm }); } });
      this.symbols!.set(i, { alarm });
    }
    this.settle();
    engine.invalidate();
  }

  // Drawing

  update(frame: Frame): boolean {
    this.groups.forEach((group, i) => {
      if (this.asked[i] || frame.scale < group.from) return;
      this.asked[i] = true;
      void this.read(i);
    });
    if (!this.sites.length) return false;
    this.floors.settle(frame);
    const shown = frame.shown(this.id), solid = shown * frame.mix.hex;
    this.look(frame);
    let lively = false;
    for (const batch of this.batches.values()) {
      batch.object.visible = solid > 0;
      if (solid > 0 && batch.update(frame, solid)) lively = true;
    }
    this.tethers.update(frame, solid);
    return this.symbols!.update(frame, shown - solid) || lively;
  }

  /** Which sites are in view, and which of them get a name. */
  private look(frame: Frame) {
    const { seen, inView, version, tethers, context: { world } } = this, { x, y, scale, pitch, bearing } = frame.view, flat = frame.mix.hex < 0.5, width = frame.bounds[2] - frame.bounds[0];
    if (seen.x === x && seen.y === y && seen.scale === scale && seen.pitch === pitch && seen.bearing === bearing && seen.flat === flat && seen.width === width && seen.version === version) return;
    // While the view rests, the board of names only sees that a list is another one. So it never gets an old list with new content.
    if (seen.version !== version) this.names = [[], []];
    Object.assign(seen, { x, y, scale, pitch, bearing, flat, width, version });
    const [x0, y0, x1, y1] = frame.bounds, names = this.names.reverse()[0]!, half = unitKm(scale) / 2;
    const a = (bearing * Math.PI) / 180, south = [-Math.sin(a), -Math.cos(a)] as const, tilt = (pitch * Math.PI) / 180, lies = Math.cos(tilt), stands = Math.sin(tilt);
    inView.length = names.length = 0;
    tethers.start();
    for (let i = 0; i < this.sites.length; i++) {
      const s = this.poses[i]!, isMarked = this.marked.includes(i);
      if (flat && !s.mark) continue;
      const from = !flat ? this.start[i]! : isMarked ? 0 : this.flat[i]!.from;
      if (scale < from || (!flat && scale > this.until[i]!)) continue;
      const at = flat && s.real ? s.real : null, px = at ? at[0] : s.x + (flat ? 0 : (s.shift?.[0] ?? 0) * half), py = at ? at[1] : s.y + (flat ? 0 : (s.shift?.[1] ?? 0) * half);
      if (px < x0 || px > x1 || py < y0 || py > y1) continue;
      inView.push(i);
      const label = this.labelOf[i]!, limit = this.limited.get(i), isMain = s.label.kind === "asset", km = flat ? 0 : s.size * half;
      // What the site covers on the screen: its body as the reader sees it from the side, and its height above that.
      const own = flat ? s.mark!.size / 2 : km * scale * BODY, deep = flat ? own : own * lies, high = flat ? own : deep + (s.tall ?? 0.5) * km * scale * stands;
      label.covers[0] = own;
      if (isMain || isMarked || limit !== undefined) {
        // The board of names finds a place for an important one: below the site, beside it or above it.
        label.x = px;
        label.y = py;
        label.lift = undefined;
        label.covers[1] = high;
        label.covers[2] = deep;
      } else {
        // A small one stands below the near edge or nowhere. That edge moves with the zoom and with the turn of the map.
        label.x = px + south[0] * km * BODY;
        label.y = py + south[1] * km * BODY;
        label.lift = -(GAP + (flat ? own : 0) + (s.detail ? TWO : ONE));
        label.covers[1] = flat ? own : deep + high;
        label.covers[2] = flat ? own : 1;
      }
      if (isMarked) names.push({ ...label, kind: "asset", strong: true, priority: PRIORITY.selected });
      else if (limit !== undefined) names.push({ ...label, kind: "asset", detail: `Scenario: ${Math.round(limit * 100)}% less capacity`, mark: ALARM, priority: PRIORITY.value });
      else if (scale >= Math.max(s.label.from, from * 1.12)) names.push(label);

      if (flat) continue;
      if (this.loose.has(i)) this.follow(i, world.ground(px, py));
      if (this.others[i] === undefined) continue;
      // It stands aside. A fine line shows the real place of an important one.
      const [rx, ry] = placeOf(this.sites[i]!, true), far = Math.hypot(rx - px, ry - py), line = isMarked || (isMain && scale >= s.label.from) ? Math.min(1, Math.max(0, (far / km - 0.9) / 0.3)) : 0;
      if (line > 0.01) tethers.add(px, py, s.ground, rx, ry, world.ground(rx, ry), line, (0.7 * km) / far);
    }
  }

  private follow(i: number, ground: Ground) {
    const pose = this.poses[i]!, { z0, z1 } = pose.ground;
    if (z0 === ground.z0 && z1 === ground.z1) return;
    pose.ground = ground;
    for (const { batch, index } of this.slots[i]!) batch.set(index, { ground });
  }

  labels() { return this.names[0]; }

  // Reader

  /** The pose of a site that stands now, or its first one. */
  private now(id: string): number | undefined {
    const all = this.find(id), { scale, flat } = this.seen;
    return flat ? all[0] : all.find((i) => scale >= this.start[i]! && scale <= this.until[i]!) ?? all[0];
  }

  private hit(i: number, distance: number): Hit {
    const { flat, scale } = this.seen, site = this.sites[i]!, [x, y] = placeOf(this.poses[i]!, flat), [east, north] = (!flat && this.poses[i]!.shift) || [0, 0], half = unitKm(scale) / 2;
    return { kind: site.kind, layer: this.id, id: site.id, x: x + east * half, y: y + north * half, real: placeOf(site, true), distance };
  }

  /** Changes whenever sites take other places. */
  get moves() { return this.version; }

  /** Ground that the miniatures cover at a scale, with sizes against the plant of 300,000 b/d. The terrain keeps trees off it: see `ground.ts`. */
  clears(scale: number): { at: XY; size: number }[] {
    const half = unitKm(scale) / 2;
    return this.poses.flatMap(({ x, y, shift = [0, 0], size }, i) => (scale >= this.start[i]! && scale < this.until[i]! ? [{ at: [x + shift[0] * half, y + shift[1] * half] as XY, size }] : []));
  }

  pick(px: number, py: number, frame: Frame): Hit | null {
    if (frame.mix.hex < 0.5) {
      const found = this.symbols?.pick(px, py, frame, 3);
      return found ? this.hit(found.index, found.distance) : null;
    }
    const half = unitKm(frame.scale) / 2, relief = shared.uRelief.value;
    let best = -1, least = 3;
    for (const i of this.inView) {
      const { x, y, ground: { z0, z1 }, size, tall = 0.5, shift } = this.poses[i]!, km = size * half;
      const gap = gapTo(frame.camera, px, py, x + (shift?.[0] ?? 0) * half, y + (shift?.[1] ?? 0) * half, (z0 + (z1 - z0) * frame.detail) * relief, km * BODY, km * tall);
      if (gap < least) { least = gap; best = i; }
    }
    return best < 0 ? null : this.hit(best, Math.max(least, 0));
  }

  card({ id }: Pick<Hit, "id">): Card | null {
    const i = this.now(id);
    if (i === undefined) return null;
    const { flat } = this.seen, places = flat ? this.flat : this.solid, mine = new Set(this.find(id).map((k) => (flat ? flatStand : solidStand)(this.sites[k]!)));
    const also = this.sites.filter((s, k) => { const { from, host } = places[k]!; return s.mark && !Number.isFinite(from) && host && mine.has(host); });
    const card = this.sites[i]!.card(also), limit = this.limited.get(i);
    if (!flat && this.others[i] !== undefined) card.note = [card.note, "It stands beside its real place, which something larger covers at this scale."].filter(Boolean).join(" ");
    if (limit !== undefined) card.rows.push({ name: "Scenario", value: `${Math.round(limit * 100)}% less capacity`, detail: `${this.context.inputs.get("scenario")?.name ?? ""}. Model result, not an observation` });
    return card;
  }

  list(): Listed[] {
    return this.inView.map((i) => ({ hit: this.hit(i, 0), name: this.sites[i]!.name, size: this.sites[i]!.amount, weight: this.sites[i]!.weight }));
  }

  private clear() {
    for (const batch of this.batches.values()) batch.dispose();
    this.symbols?.dispose();
    this.symbols = null;
    this.batches.clear();
    this.object.clear();
    this.object.add(this.tethers.object);
    this.marked = [];
    this.limited.clear();
    this.loose.clear();
  }

  dispose() {
    this.stops.forEach((stop) => stop());
    this.clear();
    this.tethers.dispose();
    this.sites = [];
  }
}

/** Names of other sites that have no room of their own, for the card of the site in whose place they lie. */
export function alsoHere(also: readonly Site[]): Card["rows"] {
  if (!also.length) return [];
  const some = also.slice(0, 4).map((s) => s.name).join(", ");
  return [{ name: "Also here", value: `${also.length} more`, detail: also.length > 4 ? `${some} and ${also.length - 4} others` : some }];
}

/** Repeatable dice: the same text always rolls the same numbers, from 0 to 1. */
export function dice(text: string): () => number {
  let s = 2166136261;
  for (let i = 0; i < text.length; i++) s = Math.imul(s ^ text.charCodeAt(i), 16777619);
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const slug = (name: string) => name.toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
