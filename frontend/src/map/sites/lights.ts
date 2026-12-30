import { Group } from "three";
import { appear, unitKm } from "../engine/detail";
import { LAYERS } from "../engine/layers";
import type { Frame, Ground, Layer } from "../engine/types";
import { Glow } from "../refineries/glow";
import type { SceneContext } from "../scene";

/**
 * Warm light that sites throw on the land around them, as the refineries do. All layers of sites share one set of lights, so
 * the whole of it takes two draw calls. Where lights meet, each gives way to what the others already give: a crowded
 * waterfront glows, and does not blaze.
 */

/** A site that gives light. `thing` is read again for each view, because some sites move a little with the zoom. */
export interface Lamp {
  thing: { x: number; y: number; ground: Ground; shift?: readonly [number, number]; size: number };
  /** Scales between which it stands. */
  from: number;
  to: number;
  /** Against the light of a refinery. */
  strength: number;
}

/** Where each refinery stands at a scale. The answer of `at` is reused, so each one is read before the next. */
interface Plants { things: readonly unknown[]; at(i: number, scale: number): { x: number; y: number; size: number } }

/** Most lights in one picture. */
const MOST = 420;
/** Radius of a light against half the width of its site, and the same for a refinery. */
const WIDE = 2.7, PLANT_WIDE = 2.8;
/** A site narrower than this many pixels gives less light: a bright spot would look like a site of its own. */
const FULL = 30;
/** Numbers for one light: place, both heights of the ground, radius, strength, and half the width of the site. */
const STRIDE = 7;
/** What the lights depend on, filled in again for each picture, and the ground of one light. */
const now = new Float64Array(7), ground: Ground = { z0: 0, z1: 0 };
/** Lights lie on the land and on the pipelines, and under everything that stands. */
const ORDER = Object.keys(LAYERS).indexOf("pipelines") + 0.5;

/** The same fall as in `Glow`: from 1 in the middle to 0 at the edge. `square` is the distance squared, as a share of the radius squared. */
const fall = (square: number) => (square >= 1 ? 0 : (0.62 * Math.exp(-square * 9) + 0.38 * Math.exp(-square * 2.6)) * (1 - square) ** 2);

export class Lights implements Layer {
  readonly id = "site lights";
  readonly object = new Group();
  private readonly glow = new Glow(MOST);
  private readonly lamps = new Map<string, readonly Lamp[]>();
  private readonly found = new Float64Array(MOST * STRIDE);
  /** What the lights were last worked out for. */
  private readonly seen = new Float64Array(now.length).fill(NaN);
  private version = 0;

  constructor(private readonly context: Pick<SceneContext, "engine">) { this.object.add(this.glow.object); }

  /** The lamps of one layer, in place of those it had. They go out when the reader switches the layer off. */
  put(layer: string, lamps: readonly Lamp[]) {
    this.lamps.set(layer, lamps);
    this.version++;
  }

  update(frame: Frame): boolean {
    // The engine puts a layer that is not in its table below all others.
    this.object.renderOrder = ORDER;
    if (frame.mix.hex > 0 && this.isNew(frame)) this.gather(frame);
    this.glow.update(frame, frame.mix.hex);
    return false;
  }

  private isNew(frame: Frame): boolean {
    const { seen } = this, { view, bounds } = frame;
    let on = 0, bit = 1, isNew = false;
    for (const id of this.lamps.keys()) { if (frame.shown(id) > 0) on += bit; bit *= 2; }
    now[0] = view.x; now[1] = view.y; now[2] = view.scale; now[3] = bounds[2] - bounds[0]; now[4] = on; now[5] = this.stands(frame)?.things.length ?? 0; now[6] = this.version;
    for (let i = 0; i < now.length; i++) if (seen[i] !== now[i]) { seen[i] = now[i]!; isNew = true; }
    return isNew;
  }

  private stands(frame: Frame): Plants | null | undefined {
    return frame.shown("refineries") > 0 ? this.context.engine.get<Layer & { stands?: Plants | null }>("refineries")?.stands : null;
  }

  private gather(frame: Frame) {
    const { found, glow, lamps } = this, { scale, bounds: [x0, y0, x1, y1] } = frame, half = unitKm(scale) / 2;
    let count = 0;
    for (const [id, all] of lamps) {
      if (frame.shown(id) <= 0) continue;
      for (const { thing, from, to, strength } of all) {
        if (count === MOST) break;
        if (scale < from * 0.88 || scale > to * 1.14) continue;
        const { shift } = thing, own = thing.size * half, radius = own * WIDE, x = thing.x + (shift?.[0] ?? 0) * half, y = thing.y + (shift?.[1] ?? 0) * half;
        if (x < x0 - radius || x > x1 + radius || y < y0 - radius || y > y1 + radius) continue;
        const at = count++ * STRIDE;
        found[at] = x; found[at + 1] = y; found[at + 2] = thing.ground.z0; found[at + 3] = thing.ground.z1; found[at + 4] = radius; found[at + 6] = own;
        found[at + 5] = strength * appear(scale, from) * (1 - appear(scale, to)) * (0.6 + 0.4 * Math.min(1, (2 * own * scale) / FULL));
      }
    }
    const plants = this.plants(frame);
    glow.start();
    for (let i = 0; i < count; i++) {
      const at = i * STRIDE, x = found[at]!, y = found[at + 1]!;
      let given = 0;
      for (let p = 0; p < plants.length; p += 3) {
        const dx = plants[p]! - x, dy = plants[p + 1]! - y, reach = plants[p + 2]!, square = dx * dx + dy * dy;
        if (square < reach * reach) given += fall(square / (reach * reach));
      }
      for (let k = 0; k < count; k++) {
        const b = k * STRIDE, dx = found[b]! - x, dy = found[b + 1]! - y, reach = found[b + 4]!, square = dx * dx + dy * dy;
        if (k !== i && square < reach * reach) given += found[b + 5]! * fall(square / (reach * reach));
      }
      ground.z0 = found[at + 2]!;
      ground.z1 = found[at + 3]!;
      glow.add(x, y, ground, found[at + 4]!, found[at + 5]! / (1 + 2.6 * given), found[at + 6]! * 0.9);
    }
  }

  /** Place and radius of the light of each refinery at this scale. */
  private plants(frame: Frame): number[] {
    const { scale } = frame, half = unitKm(scale) / 2, out = this.placed, stands = this.stands(frame);
    out.length = 0;
    if (stands) for (let i = 0; i < stands.things.length; i++) {
      const { x, y, size } = stands.at(i, scale);
      if (size > 0) out.push(x, y, size * half * PLANT_WIDE);
    }
    return out;
  }
  private readonly placed: number[] = [];

  dispose() { this.glow.dispose(); }
}
