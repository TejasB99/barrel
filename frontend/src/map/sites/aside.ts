import { SCALE_RANGE } from "../engine/camera";
import { FROM, unitKm } from "../engine/detail";
import type { World } from "../engine/world";
import type { Pose } from "./points";
import { dice } from "./points";
import type { Spot } from "./order";
import type { Rivers } from "./rivers";
import { wetAt } from "./shore";

/**
 * Firm ground for sites on land. When a refinery or a larger site covers a place, the site there steps aside by a fixed
 * number of its own widths, so the closer the reader comes, the closer it stands to the real place.
 */

/** What a site on land has to know about the ground: hexagons of water, and the rivers that run over the others. */
export interface Land { world: World; rivers: Rivers }

/** For the card of a site that had to leave the water. */
export const FIRM = "This map simplifies coasts and rivers, so the site stands on the nearest dry ground.";

/** Distances to try, in half-widths of the plant of 300,000 b/d. Only hubs go farther than `NEARBY`. */
const RINGS = [0.4, 0.65, 0.9, 1.2, 1.5, 1.8, 2.1, 2.4, 2.8, 3.2], NEARBY = 2.4;
/** Directions to try at each distance: at least this many, and more on a wide ring, so that the places on it lie `APART`. */
const WAYS = 12, APART = 0.6;
/** A place where part of the site hangs over water counts as this much farther away. */
const WET = 0.9;
/** So each ring comes up twice: for ground that is dry under the whole site, and later for ground that is dry under its middle. */
const TRIES = RINGS.flatMap((far) => [{ far, isWhole: true, order: far }, { far, isWhole: false, order: far + WET }]).sort((a, b) => a.order - b.order);
/** The middle of a site and six points round it, as shares of half its width. Sites stand at any angle, so its corners can lie anywhere there. */
const FEET = [[0, 0], ...Array.from({ length: 6 }, (_, k) => [0.8 * Math.cos((k * Math.PI) / 3), 0.8 * Math.sin((k * Math.PI) / 3)])] as [number, number][], MIDDLE = FEET.slice(0, 1);
/** A river passes at least this far from the middle of a site, as a share of half its width. The corners of a tank farm end there. */
const BESIDE = 0.97;

export type Shift = readonly [number, number];
export type Step = Partial<Pose> & Pick<Spot, "isFirm"> & { shift: Shift; from: number };

/** Half the width in km of the reference plant, as the map draws it at a scale. */
const halfAt = (scale: number) => unitKm(scale) / 2;
/** The hexagons that a reader sees at a scale. */
const levelAt = ({ coarse, fine }: World, scale: number) => (scale < FROM.closeUp ? coarse : fine);

/** Distance in km between two checks of the ground: a fifth of a small hexagon. */
const EVERY = 1.5;
/** Scales at which to check the ground under a site that stands `far` aside: it moves over the hexagons while the map zooms. */
function pathOf(from: number, far: number): readonly number[] {
  const key = `${from}/${far}`, known = paths.get(key);
  if (known) return known;
  const scales: number[] = [from], end = SCALE_RANGE[1];
  for (let s = from, last = halfAt(from); s < end;) {
    const before = s;
    s = Math.min(s * 1.05, end);
    // Both sides of the change from large to small hexagons count.
    const isTurn = s >= FROM.closeUp && before < FROM.closeUp;
    if (isTurn) scales.push(before, (s = FROM.closeUp));
    else if (s === end || far * (last - halfAt(s)) >= EVERY) scales.push(s);
    else continue;
    last = halfAt(s);
  }
  paths.set(key, scales);
  return scales;
}
/** Thousands of sites share a few dozen of these. */
const paths = new Map<string, readonly number[]>();

/**
 * True when a site stands on dry ground at all these scales: its middle, and with `isWhole` its corners too. Close up it also
 * stands beside every river, because the map draws the water over everything low: it would run between the tanks.
 */
function isDry({ world, rivers }: Land, x: number, y: number, [sx, sy]: Shift, scales: readonly number[], size: number, isWhole = true): boolean {
  return scales.every((scale) => {
    const level = levelAt(world, scale), h = halfAt(scale), px = x + sx * h, py = y + sy * h;
    return (isWhole ? FEET : MIDDLE).every(([cx, cy]) => !wetAt(level, px + cx * size * h, py + cy * size * h)) && (scale < FROM.closeUp || rivers.isClear(px, py, BESIDE * size * h));
  });
}

/** Other places for a site on land, the best first. Whether the ground there is dry takes longest to find out, so `isFirm` answers that last. */
export function aside(land: Land, x: number, y: number, id: string, size: number, from: number = FROM.closeUp, most = NEARBY): () => Iterable<Step> {
  return function* () {
    // Each site begins in another direction, so a crowd does not form a pattern.
    const start = dice(id)() * 2 * Math.PI;
    for (const { far, isWhole } of TRIES) {
      if (far > most) continue;
      const scales = pathOf(from, far);
      for (const shift of ringOf(far, start)) yield { shift, from, isFirm: () => isDry(land, x, y, shift, scales, size, isWhole) };
    }
  };
}

function ringOf(far: number, start: number, least = WAYS): Shift[] {
  const ways = Math.max(least, Math.round((2 * Math.PI * far) / APART));
  return Array.from({ length: ways }, (_, k) => { const a = start + (k * 2 * Math.PI) / ways; return [Math.cos(a) * far, Math.sin(a) * far] as const; });
}

/** Small steps for a site at the water, whose corners would hang over it. */
const BACK = [0.12, 0.24, 0.36, 0.5, 0.65, 0.8, 0.9, 1, 1.2];
/** How far a site looks for the river that it has to leave, in km. */
const LOOK = 30;
/** Firm ground between a river and a lake is narrow. There the ground only has to be right from this scale on, and the site looks in more directions. */
const AT_LEAST = 5, MANY_WAYS = 36;

/** The smallest step that brings all corners of a site onto land and off every river, or null when it stands firm already or no such ground is near. */
export function inland(land: Land, x: number, y: number, size: number, from: number): Shift | null {
  if (isDry(land, x, y, [0, 0], pathOf(from, 0), size)) return null;
  // Away from the water first, and then to both sides, so that a site stays on its own bank.
  const river = land.rivers.bank(x, y, LOOK), away = river ? [-river.dx, -river.dy] as const : [1, 0] as const, ahead = ([sx, sy]: Shift) => sx * away[0] + sy * away[1];
  // A site that shows from far away stands on both kinds of hexagons. If one step does not suit both, the small ones count.
  for (const first of from < FROM.closeUp ? [from, FROM.closeUp, AT_LEAST] : [from, Math.max(from, AT_LEAST)]) for (const far of BACK) {
    const scales = pathOf(first, far), found = ringOf(far, Math.atan2(away[1], away[0]), first < AT_LEAST ? WAYS : MANY_WAYS).sort((a, b) => ahead(b) - ahead(a)).find((shift) => isDry(land, x, y, shift, scales, size));
    if (found) return found;
  }
  return null;
}
