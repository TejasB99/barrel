import { Group } from "three";
import { appear, FROM, unitKm } from "../engine/detail";
import { PRIORITY } from "../engine/labels";
import type { Card, Frame, Ground, Hit, Label, Layer, Listed } from "../engine/types";
import type { Part } from "../miniatures/plant";
import { ALARM } from "../palette";
import type { SceneContext } from "../scene";
import type { TilesLayer } from "../terrain";
import { callouts, NAMED_FROM } from "./callouts";
import type { Refinery } from "./centres";
import { fullPlan, smallPlan } from "./district";
import { Fleet } from "./fleet";
import { Glow } from "./glow";
import { lampsFor, lostShare, partLight, runsOf } from "./light";
import { FlatMarks, STATE_MARKS } from "./marks";
import { openOf, reportsAt, stillShare, type Reports } from "./reports";
import { Stands, type Thing } from "./stands";
import { Tethers } from "./tethers";
import { amount, capacityLine, cardOf, outageLine, troubleLine } from "./words";

/** Everything that exists once the refineries are loaded. */
interface Town {
  stands: Stands;
  things: readonly Thing[];
  grounds: readonly Ground[];
  fleet: Fleet;
  marks: FlatMarks;
  byId: ReadonlyMap<string, number>;
  names: ReadonlyMap<string, string>;
  total: number;
  source: string;
  /** Crude trains drawn in the small picture and in the full plan of each: idle capacity turns them dark one after the other. */
  trains: { small: readonly number[]; full: readonly number[] };
  /** What is left to build: the full plans. Null when all is there. */
  rest: Generator<void, void> | null;
}
const trainsOf = (plans: readonly (readonly Part[])[]) => plans.map((parts) => parts.filter((p) => p.unit === "crude").length);

/** Refineries as miniatures in Hex World and as circles on the flat maps, and as refining centres when the reader is far away. */
export class RefineryLayer implements Layer {
  readonly id = "refineries";
  readonly object = new Group();
  private town: Town | null = null;
  private readonly tethers = new Tethers(160, -1);
  private readonly glow = new Glow(200);
  private readonly stops: (() => void)[];

  private selected = -1;
  private hovered = "";
  private lit = new Set<number>();
  /** For each thing: the brightness of its lamps by the runs of the region, the share that does not run, and the share that a scenario takes offline. */
  private lamps: number[] = [];
  private still: number[] = [];
  private lost: number[] = [];
  /** Public reports that hold on the day on screen. */
  private reports: Reports = new Map();

  /** Things in view, by number, and their names. A new array means new words. */
  private inView: number[] = [];
  private names: readonly Label[] = [];
  private seen = "";
  private version = 0;

  constructor(private readonly context: SceneContext) {
    const { engine, inputs } = context, mark = () => this.mark(), light = () => this.light();
    this.object.add(this.tethers.object, this.glow.object);
    this.stops = [
      inputs.on("refineries", (all) => { this.clear(); if (all) this.build(all.refineries, all.total_bcd, all.source); }),
      inputs.on("runs", light), inputs.on("playback", light), inputs.on("scenario", light),
      inputs.on("selected", mark), inputs.on("pointed", mark),
      engine.on("hover", (hit) => {
        const id = hit?.layer === this.id ? hit.id : "";
        if (id === this.hovered) return;
        this.hovered = id;
        this.mark();
      }),
    ];
  }

  /** Where each plant and centre stands at a scale. Other layers keep their ground clear with it. */
  get stands(): Stands | null { return this.town?.stands ?? null; }

  // Building

  private build(plants: readonly Refinery[], total: number, source: string) {
    const { world } = this.context, stands = new Stands(plants, world), { things } = stands, drawings = things.map(({ id, members }) => smallPlan(id, members));
    const fleet = new Fleet(drawings), grounds = things.map(({ x, y }) => world.ground(x, y)), marks = new FlatMarks(things, grounds);
    this.object.add(fleet.object, marks.object);
    const town: Town = {
      stands, things, grounds, fleet, marks, total, source, byId: new Map(things.map((t, i) => [t.id, i])), names: new Map(things.map((t) => [t.id, t.name])),
      trains: { small: trainsOf(drawings.map((d) => d.small)), full: [] }, rest: null,
    };
    town.rest = fullPlans(town);
    this.town = town;
    this.light();
    this.mark();
    const work = () => { if (this.town === town && town.rest) { this.goOn(SLICE); setTimeout(work, PAUSE); } };
    setTimeout(work, LATER);
  }

  /** Build the full plans for so many milliseconds. They are seen close up only, so the first picture and the page do not wait for them. */
  private goOn(milliseconds: number) {
    const { town } = this, until = performance.now() + milliseconds;
    while (town?.rest && performance.now() < until) if (town.rest.next().done) {
      town.rest = null;
      this.dress();
      this.context.engine.invalidate();
    }
  }

  private clear() {
    if (!this.town) return;
    this.town.fleet.dispose();
    this.town.marks.dispose();
    this.object.remove(this.town.fleet.object, this.town.marks.object);
    this.town = null;
    this.lost = this.still = this.lamps = [];
    this.selected = -1;
    this.lit.clear();
    this.inView = [];
    this.names = [];
  }

  // State

  /** Lamps follow the runs of the region, now or in the week that plays. Closed plants are dark, and a scenario takes light away. */
  private light() {
    const { inputs, engine } = this.context, outages = inputs.get("scenario")?.outages, runs = inputs.get("runs"), playback = inputs.get("playback");
    if (!this.town) return;
    const { things, marks } = this.town, strength = new Map<string, number>(), reports = reportsAt(inputs.get("refineries")?.refineries ?? [], playback), before = [this.lost, this.still, this.lamps, [...this.reports.keys()]].flat();
    this.reports = reports;
    this.lost = things.map((thing) => lostShare(thing, outages));
    this.still = things.map((thing) => stillShare(thing, reports));
    this.lamps = things.map(({ region }) => {
      // In whole percent: while time plays, the figure moves with every picture, and nobody sees less than that.
      if (!strength.has(region)) strength.set(region, Math.round(lampsFor(runsOf(region, runs, playback)) * 100) / 100);
      return strength.get(region)!;
    });
    const now = [this.lost, this.still, this.lamps, [...reports.keys()]].flat();
    if (now.length === before.length && now.every((value, i) => value === before[i])) return;
    marks.report(reports);
    this.dress();
    engine.invalidate();
  }

  /** The selected plant, and the one the pointer or a list is on. */
  private mark() {
    const { inputs, engine } = this.context;
    if (!this.town) return;
    const { byId, stands } = this.town, of = (key: "selected" | "pointed") => { const it = inputs.get(key); return it?.kind === "refinery" ? byId.get(it.id) ?? -1 : -1; };
    this.selected = of("selected");
    this.lit = new Set([this.selected, of("pointed"), byId.get(this.hovered) ?? -1].filter((i) => i >= 0));
    stands.choose(this.selected);
    this.dress();
    engine.invalidate();
  }

  private dress() {
    const { things, fleet, marks, trains } = this.town!;
    things.forEach((_, i) => {
      const lost = this.lost[i]!, still = this.still[i]!, highlight = i === this.selected ? 1 : this.lit.has(i) ? 0.7 : 0;
      const full = partLight(still, trains.full[i] ?? 0);
      fleet.dress(i, { lamps: this.lamps[i]! * (1 - lost), still, alarm: lost > 0 ? 1 : 0, highlight }, [partLight(still, trains.small[i]!), (part) => CLOSE_UP * full(part)]);
      marks.set(i, { idle: still + lost, highlight, alarm: lost > 0 ? 1 : 0 });
    });
    this.version++;
  }

  // Drawing

  update(frame: Frame): boolean {
    if (!this.town) return false;
    const { stands, fleet, marks } = this.town, shown = frame.shown(this.id), solid = shown * frame.mix.hex;
    // Somebody flew straight down to a plant.
    if (solid > 0 && frame.scale > FROM.fullPlans * 0.8) this.goOn(Infinity);
    const growing = stands.ease(this.selected, frame.animate ? frame.dt : 1);
    if (growing) this.version++;
    fleet.object.visible = solid > 0;
    // Movements keep the map drawing thirty times a second. As long as view and facts stay the same, nothing here changes.
    const { x, y, scale, bearing, pitch } = frame.view, { width, height } = frame.camera;
    const key = [x, y, scale, bearing, pitch, width, height, solid > 0, frame.mix.hex < 0.5, frame.mix.fundamentals > 0.5, frame.detail, this.version].join();
    if (key !== this.seen) {
      this.seen = key;
      if (solid > 0) this.stand(frame);
      this.look(frame);
    }
    let moves = growing;
    if (solid > 0 && fleet.update(frame, solid)) moves = true;
    this.tethers.update(frame, solid);
    this.glow.update(frame, solid);
    const tiles = this.context.engine.get<TilesLayer>("tiles");
    if (marks.update(frame, shown - solid, tiles && ((px, py, f) => tiles.heightAt(px, py, f)))) moves = true;
    return moves;
  }

  /** Put every miniature in view in its place for this scale, and hide the others. */
  private stand({ scale, bounds: [x0, y0, x1, y1] }: Frame) {
    const { stands, things, fleet, grounds } = this.town!, half = unitKm(scale) / 2;
    // Close up a plant covers more of its own light, so the light grows a little to keep the land around it warm. Far away the
    // plants are small, and their light carries the picture: it reaches farther, and a large centre has more of it than a small one.
    const near = clamp(Math.log10(scale / 0.8)), far = clamp(Math.log2(1.6 / scale) / 2), wide = 2.9 - 0.3 * near + far;
    this.tethers.start();
    this.glow.start();
    for (let i = 0; i < things.length; i++) {
      const spot = stands.at(i, scale), { x, y, dx, dy, size, grown } = spot, reach = size * half * 1.5;
      if (!size || x < x0 - reach || x > x1 + reach || y < y0 - reach || y > y1 + reach) { fleet.place(i, 0, 0, FLAT, 0, scale); continue; }
      fleet.place(i, x, y, spot, size, scale);
      const own = size * half, strong = 1 + 0.15 * near + far * (0.1 + 0.3 * things[i]!.full * grown);
      this.glow.add(x, y, spot, own * wide, this.lamps[i]! * (1 - this.lost[i]!) * (1 - this.still[i]!) * strong * (0.6 + 0.4 * Math.min(1, (own * scale) / 20)), own * 0.9, own * PLATES);
      // A fine line shows the true place while the miniature stands clearly beside it.
      const away = Math.hypot(dx, dy), line = clamp((away / own - 1) / 0.25) * Math.max(0, grown * 2 - 1);
      if (line > 0.01 && i < stands.plants) this.tethers.add(x, y, spot, things[i]!.x, things[i]!.y, grounds[i]!, line, (0.74 * own) / away);
    }
    this.glow.finish(2.6 - 1.2 * far);
  }

  // Words

  /** What is in view, and what is written there. */
  private look(frame: Frame) {
    const { scale } = frame.view, { camera } = frame, flat = frame.mix.hex < 0.5, { width, height } = camera;
    const { stands, things, marks, fleet } = this.town!, names: Label[] = [], quiet = frame.mix.fundamentals > 0.5;
    this.inView = [];
    for (let i = 0; i < things.length; i++) {
      const thing = things[i]!, isLit = this.lit.has(i), isPlant = i < stands.plants;
      let px = thing.x, py = thing.y, wide = 0;
      const spot = stands.at(i, scale);
      if (flat) {
        const there = isPlant ? (thing.from ? appear(scale, thing.from) : 1) : 1 - appear(scale, FROM.largeRefineries * 1.12);
        if (there < 0.5 && !isLit) continue;
      } else {
        // A centre no longer stands for its whole capacity once its plants leave it.
        if (spot.grown < (isPlant ? 0.5 : 0.86)) continue;
        px = spot.x;
        py = spot.y;
        wide = spot.size * unitKm(scale);
      }
      const at = camera.screenOf(px, py, camera.groundZ);
      if (at.depth <= 0 || at.x < -40 || at.x > width + 40 || at.y < -40 || at.y > height + 60) continue;
      this.inView.push(i);
      if (quiet && !isLit && !this.lost[i]) continue;
      // Cut off by the edge, a plant would lend its name to the next one.
      if (!isLit && (at.x < 0 || at.x > width || at.y < 0 || at.y > height)) continue;
      const r = flat ? marks.radiusOf(i, frame) : 0, label = this.nameOf(i, px, py, flat ? 2 * r : wide * camera.scaleAt(at.depth), scale, flat);
      if (label) names.push({ ...label, covers: flat ? [r + 1, r + 1, r + 1] : fleet.coverOf(i, spot, frame) });
    }
    if (!flat && scale > FROM.unitNames * 0.8) names.push(...this.unitNames(frame));
    this.names = names;
  }

  /** Name and capacity, set like a caption beside the thing. */
  private nameOf(i: number, x: number, y: number, wide: number, scale: number, flat: boolean): Label | null {
    const thing = this.town!.things[i]!, lost = this.lost[i]!, outages = this.context.inputs.get("scenario")?.outages, isLit = this.lit.has(i);
    const report = thing.members.length > 1 ? undefined : this.reports.get(thing.id), trouble = lost > 0 ? outageLine(thing, outages!) : report && troubleLine(report);
    // Far away only the larger ones have room for a name, and a site without a crude unit waits until the reader is close.
    const need = flat ? 7 : (25 - 10 * clamp(Math.log2(scale / 0.4) / 1.6)) * (thing.capacity > 0 ? 1 : 2.4);
    if (!isLit && !lost && wide < need) return null;
    return {
      id: thing.id, kind: "asset", text: trouble ? `${trouble}\n${thing.name}` : thing.name, detail: capacityLine(thing, this.reports), x, y, strong: isLit,
      // On a small screen the whole line of a centre is three times as wide as its name.
      ...(thing.members.length > 1 && { short: amount(openOf(thing, this.reports).capacity) }),
      ...(trouble && { mark: lost > 0 || !report ? ALARM : STATE_MARKS[report.state].fill }),
      priority: isLit ? PRIORITY.selected : lost > 0 ? PRIORITY.value : PRIORITY.asset + Math.min(98, Math.sqrt(thing.capacity / 1000) * 1.9),
    };
  }

  /** The units of the selected plant, or of the one in the middle of the view that is large enough for them. */
  private unitNames(frame: Frame): Label[] {
    const { stands, things, fleet } = this.town!, { scale, view } = frame, isWide = (i: number) => stands.at(i, scale).size * unitKm(scale) * scale >= NAMED_FROM;
    const middle = this.inView.filter((i) => i < stands.plants && (i === this.selected || isWide(i)));
    const isNear = (i: number) => { const s = stands.at(i, scale); return Math.hypot(s.x - view.x, s.y - view.y); };
    const i = middle.includes(this.selected) ? this.selected : middle.reduce((best, k) => (best < 0 || isNear(k) < isNear(best) ? k : best), -1);
    if (i < 0) return [];
    const { z0, z1 } = stands.at(i, scale);
    return callouts(frame, things[i]!, i === this.selected, (unit) => fleet.topOf(i, unit, scale), { z0, z1 }, (x, y) => this.context.engine.get<TilesLayer>("tiles")?.heightAt(x, y, frame) ?? 0);
  }

  labels(): readonly Label[] { return this.town ? this.names : []; }

  // Reader

  /** What the plants in view say about themselves by a red or an amber mark, or by having no light. The legend explains no more than that. */
  get signs(): { isShut: boolean; isPartlyShut: boolean; isDark: boolean } {
    const plants = this.inView.map((i) => this.town!.things[i]!).filter(({ members }) => members.length === 1), states = plants.map(({ id }) => this.reports.get(id)?.state);
    return { isShut: states.includes("shutdown"), isPartlyShut: states.includes("partial"), isDark: this.inView.some((i) => this.still[i]! >= 1) };
  }

  private hit(i: number, frame: Frame, distance: number): Hit {
    const { stands, things } = this.town!, { id, x, y } = things[i]!, spot = frame.mix.hex < 0.5 ? null : stands.at(i, frame.scale);
    return { kind: "refinery", layer: this.id, id, x: spot ? spot.x : x, y: spot ? spot.y : y, real: [x, y], distance };
  }

  pick(px: number, py: number, frame: Frame): Hit | null {
    if (!this.town) return null;
    const { fleet, marks } = this.town;
    const found = frame.mix.hex < 0.5 ? marks.pick(px, py, frame) : fleet.pick(px, py, frame);
    // The answer lies below zero on a miniature: a plant is a smaller target than a movement that passes over it.
    return found && this.hit("thing" in found ? found.thing : found.plant, frame, found.distance);
  }

  card({ id }: Pick<Hit, "id">): Card | null {
    const i = this.town?.byId.get(id);
    if (i === undefined) return null;
    const { things, stands, names, total, source } = this.town!, thing = things[i]!, { inputs } = this.context, { reports } = this;
    const closed = things.reduce((sum, { id: other, capacity }, k) => sum + (k < stands.plants && reports.get(other)?.isClosed ? capacity : 0), 0);
    return cardOf({ thing, names, total: total - closed, source, runs: runsOf(thing.region, inputs.get("runs"), inputs.get("playback")), reports, scenario: inputs.get("scenario"), note: inputs.get("refineries")?.note });
  }

  list(frame: Frame): readonly Listed[] {
    return this.inView.map((i) => {
      const thing = this.town!.things[i]!, { capacity } = openOf(thing, this.reports);
      return { hit: this.hit(i, frame, 0), name: thing.name, size: capacity > 0 ? amount(capacity) : thing.capacity > 0 ? "closed" : "no crude unit", weight: capacity };
    });
  }

  dispose() {
    this.stops.forEach((stop) => stop());
    this.clear();
    this.tethers.dispose();
    this.glow.dispose();
  }
}

/** The full plan of each plant, one at a time, and then their miniatures. */
function* fullPlans(town: Town): Generator<void, void> {
  const plans: Part[][] = [];
  for (const { members } of town.things) { plans.push(fullPlan(members)); yield; }
  town.trains.full = trainsOf(plans);
  yield* town.fleet.complete(plans);
}
/** Milliseconds until the full plans begin, for one step of that work, and between two steps. */
const LATER = 600, SLICE = 6, PAUSE = 24;

const FLAT: Ground = { z0: 0, z1: 0 };
const clamp = (v: number) => Math.min(1, Math.max(0, v));
/** Height of the plates that a plant stands on, against half its footprint: the top of the slab close up and of the base from far away. */
const PLATES = 0.085;
/** The full plan has many small lamps where the small picture has a few large ones. They burn brighter, so that both look equally warm. */
const CLOSE_UP = 1.25;
