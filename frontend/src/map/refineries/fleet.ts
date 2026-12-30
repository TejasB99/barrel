import { Object3D } from "three";
import { FROM, unitKm } from "../engine/detail";
import { shared } from "../engine/shading";
import type { Frame, Ground } from "../engine/types";
import { Batch, gapTo, type Copy } from "../miniatures/batch";
import { MODELS, type ModelId } from "../miniatures/models";
import type { Part } from "../miniatures/plant";
import { kindOf } from "../miniatures/tables";
import type { Drawing } from "./district";

/** One part of a plan: which copy of which batch it is, and where it stands when the plant has size 1. */
interface Slot { part: Part; batch: Batch; index: number; dx: number; dy: number; dz: number }

/** Half the width and depth of a picture, and its height, against the half-width of the plant's circle. */
interface Extent { wide: number; deep: number; high: number }

interface Picture { slots: Slot[]; extent: Extent; /** Put away: it costs nothing until its scale comes. */ out: boolean }

interface Site {
  small: Picture;
  /** Null until `complete` has run. The small picture then stands at every scale. */
  full: Picture | null;
  turn: number;
  /** What is on the map now. A size of 0 means hidden. */
  x: number;
  y: number;
  z0: number;
  z1: number;
  size: number;
  bold: number;
  look: string;
}

/** Far below one pixel, so a hidden plant is skipped at once and still keeps its state. */
const HIDDEN = 1e-7;

/** Scales from which the full plan is there, and up to which the small picture is: the range of `appear`. In between both are. */
const FULL_FROM = FROM.fullPlans * 0.87, SMALL_TO = FROM.fullPlans * 1.15;

/** Units of a plant that is still small on screen are drawn larger than their plots, or its towers would only be needles. */
function boldOf(pixels: number): number {
  const t = Math.min(1, Math.max(0, (pixels - 70) / 100));
  return 1 + 0.3 * (1 - t * t * (3 - 2 * t));
}

/** Room that some parts take together. Flares are too thin to count. */
function extentOf(parts: readonly Part[]): Extent {
  const all = { wide: 0, deep: 0, high: 0 };
  for (const { model, x, y, z = 0, size, stretch = 1 } of parts) {
    if (model === "flare") continue;
    const [w, d] = MODELS[model].plot;
    all.wide = Math.max(all.wide, Math.abs(x) + w * size * stretch);
    all.deep = Math.max(all.deep, Math.abs(y) + d * size);
    all.high = Math.max(all.high, z + kindOf(model).height * size);
  }
  return all;
}

/** How many copies of each model a set of plans needs. */
function countOf(plans: readonly (readonly Part[])[]): ReadonlyMap<ModelId, number> {
  const counts = new Map<ModelId, number>();
  for (const parts of plans) for (const { model } of parts) counts.set(model, (counts.get(model) ?? 0) + 1);
  return counts;
}

/**
 * All refineries and refining centres, on one shared set of batches: many plants then cost no more draw calls than one.
 *
 * It does the work of `Works` in `miniatures/works.ts` for plants that move and grow while the map zooms: `place` is
 * cheap enough for every picture and does nothing when a plant would not change by a visible amount.
 */
export class Fleet {
  readonly object = new Object3D();
  private readonly batches: Batch[] = [];
  private readonly sites: Site[];
  private readonly change = { x: 0, y: 0, ground: { z0: 0, z1: 0 }, size: 1, shift: [0, 0, 0] as [number, number, number] };

  constructor(drawings: readonly Drawing[]) {
    const batches = new Map([...countOf(drawings.map(({ small }) => small))].map(([model, count]) => [model, this.batch(model, count)] as const));
    this.sites = drawings.map(({ turn, small }) => ({ small: this.picture(small, turn, batches), full: null, turn, x: 0, y: 0, z0: 0, z1: 0, size: 0, bold: 1, look: "" }));
  }

  /**
   * Adds the full plan of each plant, in steps of a few milliseconds. From far away nobody sees these, so the first picture
   * need not wait for them. Dress the plants again afterwards.
   */
  *complete(plans: readonly (readonly Part[])[]): Generator<void, void> {
    const batches = new Map<ModelId, Batch>(), full: Picture[] = [];
    for (const [model, count] of countOf(plans)) { batches.set(model, this.batch(model, count)); yield; }
    for (const [i, parts] of plans.entries()) { full.push(this.picture(parts, this.sites[i]!.turn, batches, { from: FROM.fullPlans })); if (i % 12 === 11) yield; }
    this.sites.forEach((site, i) => {
      for (const { batch, index } of site.small.slots) batch.set(index, { to: FROM.fullPlans });
      Object.assign(site, { full: full[i]!, look: "" });
    });
  }

  private batch(model: ModelId, count: number): Batch {
    const batch = new Batch(model, count);
    this.batches.push(batch);
    this.object.add(batch.object);
    return batch;
  }

  private picture(parts: readonly Part[], turn: number, batches: ReadonlyMap<ModelId, Batch>, when: Pick<Copy, "from" | "to"> = {}): Picture {
    const c = Math.cos(turn), s = Math.sin(turn);
    const slots = parts.map((part): Slot => {
      const batch = batches.get(part.model)!, index = batch.count, { x, y, z = 0, turn: own = 0, stretch, fill } = part;
      batch.set(index, { x: 0, y: 0, ground: { z0: 0, z1: 0 }, size: HIDDEN, turn: turn + own, ...when, ...(stretch !== undefined && { stretch }), ...(fill !== undefined && { fill }) });
      return { part, batch, index, dx: x * c - y * s, dy: x * s + y * c, dz: z };
    });
    return { slots, extent: extentOf(parts), out: true };
  }

  /** Put a plant somewhere. `size` is its width against the plant of 300,000 b/d in `unitKm`; 0 hides it. */
  place(plant: number, x: number, y: number, ground: Ground, size: number, scale: number) {
    const site = this.sites[plant]!, { small, full } = site, pixels = unitKm(scale) * scale, bold = boldOf(size * pixels);
    if (size <= 0 && site.size === 0) return;
    const isSmall = size > 0 && (scale < SMALL_TO || !full), isFull = size > 0 && scale > FULL_FROM;
    if (isSmall !== small.out && (!full || isFull !== full.out) && Math.abs(bold - site.bold) < 0.003 && Math.abs(size - site.size) * pixels < 0.06 && Math.hypot(x - site.x, y - site.y) * scale < 0.06
      && ground.z0 === site.z0 && ground.z1 === site.z1) return;
    Object.assign(site, { x, y, z0: ground.z0, z1: ground.z1, size: Math.max(size, 0), bold });
    this.put(small, site, isSmall, 1);
    if (full) this.put(full, site, isFull, bold);
  }

  private put(picture: Picture, { x, y, z0, z1, size }: Site, isUsed: boolean, bold: number) {
    if (!isUsed && picture.out) return;
    picture.out = !isUsed;
    const { change } = this, s = isUsed ? size : HIDDEN;
    change.x = x;
    change.y = y;
    change.ground.z0 = z0;
    change.ground.z1 = z1;
    for (const { part, batch, index, dx, dy, dz } of picture.slots) {
      change.size = part.size * s * (part.unit ? bold : 1);
      change.shift[0] = dx * s;
      change.shift[1] = dy * s;
      change.shift[2] = dz * s;
      batch.set(index, change);
    }
  }

  /**
   * The state that all parts of a plant share, and the lamps of each part from 0 to 1, for the small picture and for the
   * full plan. `still` is the share of the plant that does not run. Nothing is sent when the look stays the same.
   */
  dress(plant: number, look: { lamps: number; still: number; alarm: number; highlight: number }, lampsOf: readonly [small: (part: Part) => number, full: (part: Part) => number]) {
    const site = this.sites[plant]!, key = [look.lamps, look.still, look.alarm, look.highlight].map((v) => v.toFixed(3)).join();
    if (key === site.look) return;
    site.look = key;
    [site.small, site.full].forEach((picture, k) => {
      if (!picture) return;
      // A flare stands apart, on the land, and is too fine for a bright edge.
      for (const { part, batch, index } of picture.slots) batch.set(index, { lamps: look.lamps * lampsOf[k]!(part), alarm: part.beacon ? look.alarm : 0, highlight: part.model === "flare" ? 0 : look.highlight });
    });
  }

  update(frame: Frame, shown: number): boolean {
    let moves = false;
    for (const batch of this.batches) if (batch.update(frame, shown)) moves = true;
    return moves;
  }

  /** The plant under a pixel, and how deep inside it the pixel lies (below 0). */
  pick(px: number, py: number, { camera, scale, detail }: Frame): { plant: number; distance: number } | null {
    const half = unitKm(scale) / 2, relief = shared.uRelief.value;
    let best = -1, nearest = 0;
    this.sites.forEach((site, i) => {
      const { x, y, z0, z1, size } = site;
      if (size <= 0) return;
      const gap = gapTo(camera, px, py, x, y, (z0 + (z1 - z0) * detail) * relief, size * half * 0.86, size * half * this.shownOf(site, scale).high * 0.85);
      if (gap < nearest) { nearest = gap; best = i; }
    });
    return best < 0 ? null : { plant: best, distance: nearest };
  }

  /** Room of the picture that the reader sees at a scale. */
  private shownOf({ small, full }: Site, scale: number): Extent { return scale < FROM.fullPlans || !full ? small.extent : full.extent; }

  /**
   * Pixels that a plant covers around the middle of its base: to each side, up and down. It asks for the exact place: what
   * is drawn may lag by a few hundredths of a pixel, and one view would then not always give the same names.
   */
  coverOf(plant: number, { x, y, z0, z1, size }: Ground & { x: number; y: number; size: number }, { camera, scale, detail }: Frame): readonly [side: number, up: number, down: number] {
    const site = this.sites[plant]!, { turn } = site, km = (unitKm(scale) / 2) * size, z = (z0 + (z1 - z0) * detail) * shared.uRelief.value, at = camera.screenOf(x, y, z);
    const { wide, deep, high } = this.shownOf(site, scale), c = Math.cos(turn), s = Math.sin(turn);
    let side = 0, up = at.y - camera.screenOf(x, y, z + high * km).y, down = 0;
    for (const [u, v] of [[wide, deep], [wide, -deep], [-wide, deep], [-wide, -deep]] as const) {
      const corner = camera.screenOf(x + (u * c - v * s) * km, y + (u * s + v * c) * km, z);
      side = Math.max(side, Math.abs(corner.x - at.x));
      up = Math.max(up, at.y - corner.y);
      down = Math.max(down, corner.y - at.y);
    }
    return [side, up, down];
  }

  /** Top of a reported unit in the full plan, such as "coking": a place on the map and a height above the ground, all in km. */
  topOf(plant: number, unit: string, scale: number): { x: number; y: number; z: number } | null {
    const { full, x, y, size, bold } = this.sites[plant]!, km = (unitKm(scale) / 2) * size, own = full?.slots.filter(({ part }) => part.unit === unit) ?? [];
    if (!own.length || !size) return null;
    // Several trains of one unit: name the largest, or the first of equals.
    const { part, dx, dy, dz } = own.reduce((a, b) => (b.part.size > a.part.size ? b : a));
    return { x: x + dx * km, y: y + dy * km, z: (dz + kindOf(part.model).height * part.size * bold) * km };
  }

  dispose() {
    for (const batch of this.batches) batch.dispose();
    this.object.clear();
  }
}
