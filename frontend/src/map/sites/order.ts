import { unitKm } from "../engine/detail";
import { EXTENT } from "../engine/geo";

/**
 * Order among sites. A miniature keeps its size on the screen while the map zooms out, so neighbours move together until
 * they would stand in each other. Then the larger one stands and the smaller one waits for the reader to come closer.
 * An important site whose own place is covered steps aside, to the nearest ground that is free.
 *
 * Each site names the scale from which it may stand at all. `arrange` raises that scale until there is room.
 *
 * Thousands of sites look for room while the reader waits. So the cheap questions come first, a search ends as soon as its
 * answer cannot be better than the one at hand, and what was found once stays found when more sites arrive.
 */

/** A place for a site. */
export interface Spot {
  /** In km. */
  x: number;
  y: number;
  /** Steps of its middle away from that place, east and north, in the measure of `reach`. They follow the zoom. */
  shift?: readonly [number, number];
  /** Scale in pixels per km from which it may stand here. */
  from?: number;
  /** A last look at the ground. It takes longer than all other questions, so it is asked only about a place that is free. */
  isFirm?: () => boolean;
}

export interface Stand extends Spot {
  /** Half its width: against half the width of the plant of 300,000 b/d, or in pixels for a flat symbol. */
  reach: number;
  from: number;
  to?: number;
  /** The higher one stands. */
  rank: number;
  /** True for something that stands here in any case. Others make room for it. */
  fixed?: boolean;
  /** Other places for it, the best first, for when its own is covered. */
  others?: () => Iterable<Spot>;
  /** How much longer it waits for its own place before it steps aside, as a multiple of the scale. */
  patience?: number;
}

export interface Place {
  /** Scale from which it stands. Infinity when it never gets room. */
  from: number;
  /** For a site without room of its own: the one in whose place it lies. */
  host?: Stand;
  /** The one of `others` that it took, when it had to step aside. */
  other?: Spot;
}

/** Ground that is taken, in km. A `soft` one is better left free, but an important site may stand there when nothing else is free. */
export interface Circle { x: number; y: number; half: number; soft?: boolean }
/** Ground that is taken at a scale. Refineries come first and move with the scale, so they are not `Stand`s. */
export type Taken = (scale: number) => readonly Circle[];

/** How sizes on the ground follow the zoom. */
export interface Measure {
  /** A reach in km. */
  km(reach: number, scale: number): number;
  /**
   * The scale at which two sites stop touching while the map zooms in: 0 if they never touch, Infinity if they always do.
   * The answer may also be 0 when they touch only where one unit of `reach` is larger than `most` km.
   */
  parting(a: Stand, b: Stand, most?: number): number;
}

/** Footprints are drawn round here but most models are square with empty corners, so they may close up a little. */
const CLOSE = 0.86;

// Half of `unitKm` at a scale of 1; it falls with the scale to the power of 0.57.
const HALF = unitKm(1) / 2, FALL = Math.log(unitKm(1) / unitKm(2)) / Math.log(2);
const scaleOf = (half: number) => (HALF / half) ** (1 / FALL);
const shiftOf = ({ shift }: Spot, k: 0 | 1) => shift?.[k] ?? 0;
const stepOf = (spot: Spot) => Math.hypot(shiftOf(spot, 0), shiftOf(spot, 1));

/** Miniatures: they grow on the screen as the map zooms in, but slower than the ground does. */
export const SOLID: Measure = {
  km: (reach, scale) => reach * HALF * scale ** -FALL,
  parting(a, b, most = Infinity) {
    const dx = a.x - b.x, dy = a.y - b.y, wx = shiftOf(a, 0) - shiftOf(b, 0), wy = shiftOf(a, 1) - shiftOf(b, 1);
    // They touch while |d + w h| < r h, where h is half the unit in km. The smallest h that satisfies it belongs to the largest scale.
    const r = CLOSE * (a.reach + b.reach), A = wx * wx + wy * wy - r * r, B = 2 * (dx * wx + dy * wy), C = dx * dx + dy * dy;
    if (C < 1e-6) return A < 0 ? Infinity : 0;
    if (Math.abs(A) < 1e-9) return B < 0 ? scaleOf(-C / B) : 0;
    // Apart at the largest h that counts, and not closer to each other before it.
    if (most < Infinity && (A * most + B) * most + C >= 0 && (A < 0 || B >= 0 || -B >= 2 * A * most)) return 0;
    const square = B * B - 4 * A * C;
    if (square < 0) return 0;
    const h = (-B - Math.sqrt(square)) / (2 * A);
    return h > 0 ? scaleOf(h) : 0;
  },
};

/** Symbols: the same number of pixels at every scale. */
export const FLAT: Measure = {
  km: (reach, scale) => reach / scale,
  parting: (a, b) => (a.reach + b.reach) / Math.max(Math.hypot(a.x - b.x, a.y - b.y), 1e-3),
};

/** Things on the ground, sorted into squares, so that neighbours are found at once. */
class Squares<T> {
  private readonly wide: number;
  private readonly high: number;
  /** The newest thing in each square, and for each thing the one before it in the same square. -1 for none. */
  private readonly newest: Int32Array;
  private readonly before: number[] = [];
  private readonly things: T[] = [];

  constructor(private readonly side: number) {
    this.wide = Math.ceil((EXTENT.x1 - EXTENT.x0) / side);
    this.high = Math.ceil((EXTENT.y1 - EXTENT.y0) / side);
    this.newest = new Int32Array(this.wide * this.high).fill(-1);
  }

  // Whatever lies outside the drawn world belongs to the squares at its edge.
  private column(x: number) { return Math.min(this.wide - 1, Math.max(0, Math.floor((x - EXTENT.x0) / this.side))); }
  private row(y: number) { return Math.min(this.high - 1, Math.max(0, Math.floor((y - EXTENT.y0) / this.side))); }

  add(x: number, y: number, thing: T) {
    const square = this.row(y) * this.wide + this.column(x);
    this.before.push(this.newest[square]!);
    this.newest[square] = this.things.push(thing) - 1;
  }

  /** True when `test` is true for something within `reach`. */
  some(x: number, y: number, reach: number, test: (thing: T) => boolean): boolean {
    const { newest, before, things, wide } = this, x0 = this.column(x - reach), x1 = this.column(x + reach), y1 = this.row(y + reach);
    for (let r = this.row(y - reach); r <= y1; r++) for (let c = x0; c <= x1; c++)
      for (let i = newest[r * wide + c]!; i >= 0; i = before[i]!) if (test(things[i]!)) return true;
    return false;
  }
}
/** Side of a square in km. */
const SIDE = 40;

/** Steps for each doubling of the scale, when looking for ground that is free. */
const STEPS = 4;
/** A site comes and goes over a range of the scale, so it needs its ground a little longer than its limits say. */
const EDGE = 1.12;

/** Knows the ground that is taken at every scale. */
interface Clear {
  /** The scale from which a site is clear of it, up to the closest scale at which it stands there. An answer of `limit` or more may come out as Infinity. */
  from(stand: Stand, isStrict: boolean, limit: number): number;
  /** True as soon as soft ground was in the way of a site. Set it back to false before a new site. */
  metSoft: boolean;
}

function* clearOf(taken: Taken, most: number, measure: Measure): Generator<void, Clear> {
  const rungs: { scale: number; near: Squares<Circle>; widest: number; unit: number }[] = [];
  for (let i = 0; i <= Math.ceil(Math.log2(most / 0.3) * STEPS); i++) {
    const scale = most / 2 ** (i / STEPS), circles = taken(scale), near = new Squares<Circle>(SIDE);
    for (const c of circles) near.add(c.x, c.y, c);
    rungs.push({ scale, near, widest: circles.reduce((w, c) => Math.max(w, c.half), 0), unit: measure.km(1, scale) });
    yield;
  }
  const isFree = (rung: number, stand: Stand, isStrict: boolean) => {
    const { near, widest, unit } = rungs[rung]!, own = stand.reach * unit, x = stand.x + shiftOf(stand, 0) * unit, y = stand.y + shiftOf(stand, 1) * unit;
    return !near.some(x, y, widest + own, (c) => {
      const dx = c.x - x, dy = c.y - y, room = (c.half + own) * CLOSE;
      if (dx * dx + dy * dy >= room * room || (c.soft && !isStrict)) return false;
      if (c.soft) clear.metSoft = true;
      return true;
    });
  };
  const clear: Clear = {
    metSoft: false,
    from(stand, isStrict, limit) {
      // The first scale beyond the limit decides most cases: where the site would have to stand already, the ground is taken.
      const first = Math.floor(Math.log2(most / limit) * STEPS) + 1;
      if (first >= 0 && first < rungs.length && rungs[first]!.scale >= stand.from && !isFree(first, stand, isStrict)) return Infinity;
      let from = Infinity;
      for (let i = 0; i < rungs.length; i++) {
        const { scale } = rungs[i]!;
        if (scale > (stand.to ?? Infinity) * EDGE) continue;
        if (!isFree(i, stand, isStrict)) break;
        from = scale;
        if (scale < stand.from) return 0;
      }
      return from;
    },
  };
  return clear;
}

/** A site that has been looked at: where it stands now, if it stands at all. */
interface Done { stand: Stand; at: Stand; place: Place }

/** Sites that have their place, sorted by how far each one reaches, so that a few large ones do not make every search wide. */
class Settled {
  private readonly sizes = new Map<number, Squares<Done>>();

  add(done: Done) {
    const { at } = done, size = Math.ceil(Math.log2(at.reach + stepOf(at)));
    let squares = this.sizes.get(size);
    if (!squares) this.sizes.set(size, (squares = new Squares(SIDE)));
    squares.add(at.x, at.y, done);
  }

  /** Asks about every site that a stand could touch while one unit of `reach` is at most `unit` km. */
  some(stand: Stand, unit: number, test: (done: Done) => boolean): boolean {
    const own = stand.reach + stepOf(stand);
    for (const [size, squares] of this.sizes) if (squares.some(stand.x, stand.y, (own + 2 ** size) * unit, test)) return true;
    return false;
  }
}

/** What was found so far, largest rank first. More sites change only what comes after the first of them. */
export interface Memory { taken?: Taken; clear?: Clear; done: Done[] }

/** Most sites wait a good while: the real place is worth more than an early one. */
const PATIENCE = 1.6;

/**
 * Give every site its scale, largest rank first. `most` is the closest the map can come. The work pauses at each `yield`,
 * so that it can be spread over several pictures. With the same `memory`, the next run keeps all that still holds.
 */
export function* arranging(groups: ReadonlyMap<string, readonly Stand[]>, most: number, measure: Measure = SOLID, taken?: Taken, memory: Memory = { done: [] }): Generator<void, Map<string, Place[]>> {
  const { done } = memory, order = [...groups.values()].flat().sort((a, b) => b.rank - a.rank), settled = new Settled();
  if (taken !== memory.taken) {
    const clear = taken && (yield* clearOf(taken, most, measure));
    Object.assign(memory, { taken, clear });
    done.length = 0;
  }
  const { clear } = memory;
  let kept = 0, looked = 0;
  while (kept < done.length && done[kept]!.stand === order[kept]) kept++;
  done.length = kept;
  for (const one of done) if (Number.isFinite(one.place.from)) settled.add(one);

  /** What was in the way of the site before. It is in the way of most other places near it too. */
  const blocks: Done[] = [];
  /** When a site could stand at a place, and what is in its way until then. A place that is free only from `limit` on is as good as none. */
  const look = (stand: Stand, isStrict = true, limit = Infinity): Place => {
    const { to = Infinity } = stand, last = Math.min(most, to * 0.98), unit = measure.km(1, stand.from);
    let from = stand.from, host: Stand | undefined;
    const isBlocked = (one: Done) => {
      const { stand: other, at, place } = one, until = Math.min(measure.parting(stand, at, unit), at.to ?? Infinity);
      if (until <= from || place.from >= until || place.from >= to) return false;
      from = until;
      host = other;
      if (from >= limit && !blocks.includes(one)) blocks.push(one);
      return from >= limit;
    };
    if (blocks.some(isBlocked)) return { from: Infinity };
    from = Math.max(from, clear?.from(stand, isStrict, limit) ?? 0);
    if (from > last || from >= limit) return { from: Infinity };
    settled.some(stand, unit, isBlocked);
    return from > last || from >= limit ? { from: Infinity, ...(host && { host }) } : { from };
  };

  for (let i = kept; i < order.length; i++) {
    if (++looked % 16 === 0) yield;
    const stand = order[i]!, { patience = PATIENCE } = stand;
    blocks.length = 0;
    if (clear) clear.metSoft = false;
    let place: Place = stand.fixed ? { from: stand.from } : look(stand), at = stand;
    // The second round takes soft ground too.
    if (!stand.fixed && stand.others) for (const isStrict of [true, false]) {
      if (place.from <= at.from * patience || (!isStrict && !clear?.metSoft)) break;
      if (!isStrict) { const own = look(stand, false, place.from / patience); if (Number.isFinite(own.from)) { place = own; at = stand; } }
      for (const other of stand.others()) {
        if (++looked % 16 === 0) yield;
        // A farther place must be free clearly sooner than a nearer one.
        const first = Math.max(stand.from, other.from ?? 0), limit = place.from / (place.other ? 1.15 : patience);
        if (first >= limit) continue;
        const tried = { ...stand, ...other, from: first }, { from } = look(tried, isStrict, limit);
        if (!Number.isFinite(from) || other.isFirm?.() === false) continue;
        place = { from, other };
        at = tried;
        if (from <= tried.from * Math.min(patience, 1.3)) break;
      }
    }
    const one = { stand, at, place };
    done.push(one);
    if (Number.isFinite(place.from)) settled.add(one);
  }
  const places = new Map(done.map(({ stand, place }) => [stand, place]));
  return new Map([...groups].map(([group, stands]) => [group, stands.map((s) => places.get(s)!)]));
}

/** The same in one go. */
export function arrange(...input: Parameters<typeof arranging>): Map<string, Place[]> {
  const work = arranging(...input);
  for (;;) {
    const step = work.next();
    if (step.done) return step.value;
  }
}

type Told = (places: readonly Place[]) => void;

/** One floor for all layers of sites. Each layer puts its sites on it and hears where they may stand. It knows a `Stand` again by the object itself. */
export class Floor {
  private readonly groups = new Map<string, readonly Stand[]>();
  /** Whom to tell, and what they heard last. */
  private readonly told = new Map<string, { tell: Told; heard: readonly Place[] }>();
  /** Groups that the reader switched off. */
  private readonly off = new Set<string>();
  private taken: Taken | undefined;
  private isStale = false;
  private work: ReturnType<typeof arranging> | null = null;
  private readonly memory: Memory = { done: [] };

  constructor(private readonly most: number, private readonly measure: Measure = SOLID) {}

  put(group: string, stands: readonly Stand[], told?: Told) {
    this.groups.set(group, stands);
    if (told) this.told.set(group, { tell: told, heard: [] });
    this.isStale = true;
  }

  /** Ground on which no site may stand. */
  keep(taken: Taken) {
    this.taken = taken;
    this.isStale = true;
  }

  /** A group that is switched off gives up its ground, so that smaller sites under it can stand. Cheap to call for each picture. */
  only(isOn: (group: string) => boolean) {
    for (const group of this.groups.keys()) {
      if (isOn(group) !== this.off.has(group)) continue;
      if (!this.off.delete(group)) this.off.add(group);
      this.isStale = true;
    }
  }

  get isBusy() { return this.isStale || this.work !== null; }

  /** Work for some milliseconds on what is new. True while there is more to do. */
  settle(milliseconds: number): boolean {
    if (this.isStale) {
      this.isStale = false;
      this.work = arranging(new Map([...this.groups].filter(([group]) => !this.off.has(group))), this.most, this.measure, this.taken, this.memory);
    }
    const until = performance.now() + milliseconds;
    while (this.work) {
      const step = this.work.next();
      if (step.done) {
        this.work = null;
        for (const [group, one] of this.told) {
          const places = step.value.get(group), { heard } = one;
          if (!places || (places.length === heard.length && places.every((p, i) => p === heard[i]))) continue;
          one.heard = places;
          one.tell(places);
        }
      } else if (performance.now() > until) return true;
    }
    return false;
  }
}
