import { appear, centreSize, FROM, refineryKm, refinerySize, unitKm } from "../engine/detail";
import { project } from "../engine/geo";
import type { World } from "../engine/world";
import { centresOf, distils, shortNames, type Refinery } from "./centres";
import { type Beside, Layout } from "./layout";
import { isLand } from "./shore";

/** A refinery, or a refining centre of several, as one thing on the map. */
export interface Thing {
  /** Of the plant, or of the centre with "centre:" before it. */
  id: string;
  name: string;
  /** Crude distillation capacity and the idle part of it, in barrels a day. */
  capacity: number;
  idle: number;
  /** Plants inside, the largest first. A plant has itself. */
  members: readonly Refinery[];
  /** How many of them distil crude oil. Nobody in the market calls the others refineries. */
  refineries: number;
  region: string;
  /** True place, or the middle of the capacity, in km. */
  x: number;
  y: number;
  /** Width against the reference plant when it is fully there. */
  full: number;
  /** For a plant in a centre: which thing that is, and the scale at which the plant leaves it. */
  centre: number;
  from: number;
}

/** Where a thing stands now. */
export interface Spot {
  x: number;
  y: number;
  /** Km from the true place. */
  dx: number;
  dy: number;
  /** Ground there, at both levels of detail. */
  z0: number;
  z1: number;
  /** Width against the reference plant, as the miniatures count it. 0 while it is not on the map. */
  size: number;
  /** 0 to 1: how much of its full size it has. */
  grown: number;
}

/** Scales at which shifts are worked out: from farther than the home view of a phone to the closest view. */
const FAR = 0.1, NEAR = 42;
/** Scales between which centres open into their plants. */
const OPENING = [FROM.largeRefineries * 0.86, FROM.allRefineries * 1.16] as const;
/** Plants of this size and above, in thousand b/d, leave their centre first; plants of the second size leave last. */
const FIRST = 400, LAST = 40;

const leaves = (kbd: number) => {
  const late = Math.min(1, Math.max(0, Math.log(FIRST / Math.max(kbd, 1)) / Math.log(FIRST / LAST)));
  return FROM.largeRefineries * (FROM.allRefineries / FROM.largeRefineries) ** late;
};
/** Entries without crude distillation have no size of their own, but a centre must not vanish before they leave it. */
const weight = (plant: Refinery) => Math.max(plant.capacity_bcd, 12000);

/** All refineries and refining centres, and where each one stands at each scale. The same input always gives the same picture. */
export class Stands {
  /** The plants, in the order of the report, and after them the centres of several plants. */
  readonly things: Thing[];
  readonly plants: number;
  private readonly layout: Layout;
  private readonly spot: Spot = { x: 0, y: 0, dx: 0, dy: 0, z0: 0, z1: 0, size: 0, grown: 0 };
  /** Plants the reader selected, now or a moment ago. They stand beside their centre while it is closed. */
  private readonly chosen = new Map<number, { path: Beside; until: number; weight: number }>();

  constructor(plants: readonly Refinery[], world: World) {
    const free = (x: number, y: number) => isLand(world, x, y), names = shortNames(plants), centres = centresOf(plants, free).filter((c) => c.members.length > 1);
    const parent = new Map(centres.flatMap(({ members }, k) => members.map((m) => [m, plants.length + k] as const)));
    this.plants = plants.length;
    this.things = [
      ...plants.map((p, i): Thing => {
        const [x, y] = project(p.lon, p.lat), kbd = p.capacity_bcd / 1000, centre = parent.get(p) ?? -1;
        return { id: p.id, name: names[i]!, capacity: p.capacity_bcd, idle: p.idle_bcd, members: [p], refineries: distils(p) ? 1 : 0, region: p.region, x, y, full: refinerySize(kbd), centre, from: centre < 0 ? 0 : leaves(kbd) };
      }),
      ...centres.map(({ id, name, capacity, idle, members, x, y }): Thing => (
        { id, name, capacity, idle, members, refineries: members.filter(distils).length, region: members[0]!.region, x, y, full: centreSize(capacity / 1000), centre: -1, from: 0 })),
    ];
    this.layout = new Layout(this.things.map((t, i) => ({ x: t.x, y: t.y, sizeAt: (scale) => t.full * this.grownAt(i, scale) })), FAR, NEAR, OPENING, {
      kmAt: refineryKm,
      ground: (x, y) => world.ground(x, y),
      // Close up the map shows the coast with small hexagons.
      isFree: (x, y, scale) => (scale < 2.8 ? free(x, y) : !world.fine.isWater(Math.max(world.fine.at(x, y), 0))),
    });
  }

  /** How much of a thing is there at a scale. A centre gives its ground to the plants that leave it, the largest first. */
  grownAt(i: number, scale: number): number {
    const { from, members } = this.things[i]!;
    if (i < this.plants) return from ? appear(scale, from) : 1;
    let inside = 0, all = 0;
    for (const m of members) { const w = weight(m); all += w; inside += w * (1 - appear(scale, leaves(m.capacity_bcd / 1000))); }
    return inside < 0.002 * all ? 0 : Math.sqrt(inside / all);
  }

  /** Keep one plant on the map at every scale, or none with -1. `strength` 0 to 1 lets it grow in and out. */
  choose(i: number) {
    if (i >= this.plants || i < 0 || this.things[i]!.centre < 0 || this.chosen.has(i)) return;
    // At this scale the plant is fully there anyway, so both paths meet.
    const { full, from } = this.things[i]!, until = from * 1.15;
    this.chosen.set(i, { path: this.layout.beside(i, full, until), until, weight: 0 });
  }

  /** Let the selected plant grow in, and the one before it sink back. True while that lasts. */
  ease(selected: number, seconds: number): boolean {
    let busy = false;
    for (const [i, choice] of this.chosen) {
      const goal = i === selected ? 1 : 0, step = seconds / 0.35, before = choice.weight;
      choice.weight = Math.abs(goal - before) <= step ? goal : before + Math.sign(goal - before) * step;
      if (choice.weight !== goal) busy = true;
      if (!choice.weight && !goal) this.chosen.delete(i);
    }
    return busy;
  }

  /** The answer is reused: read it before the next call. */
  at(i: number, scale: number): Spot {
    const { spot, layout } = this, thing = this.things[i]!, choice = this.chosen.get(i);
    let grown = this.grownAt(i, scale);
    const { dx, dy, z0, z1 } = layout.read(i, scale);
    spot.dx = dx;
    spot.dy = dy;
    spot.z0 = z0;
    spot.z1 = z1;
    if (choice && scale < choice.until) {
      const to = choice.path.read(scale), w = choice.weight * choice.weight * (3 - 2 * choice.weight);
      // A plant that is hidden starts at the place it goes to.
      const t = grown > 0.02 ? w : 1;
      spot.dx += (to.dx - dx) * t;
      spot.dy += (to.dy - dy) * t;
      spot.z0 += (to.z0 - z0) * t;
      spot.z1 += (to.z1 - z1) * t;
      grown = Math.max(grown, w);
    }
    spot.x = thing.x + spot.dx;
    spot.y = thing.y + spot.dy;
    spot.grown = grown;
    spot.size = grown <= 0.02 ? 0 : (thing.full * grown * refineryKm(scale)) / unitKm(scale);
    return spot;
  }
}
