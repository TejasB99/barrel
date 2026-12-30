import type { Frame } from "../engine/types";
import { INK } from "./ink";
import { within, type FineRegion, type RegionCode } from "./regions";

/** The regions on the two sides of a line. Null is the sea or another country. */
export type Sides = readonly [FineRegion, FineRegion | null];

const FADE = 0.14;

/** How a line looks as part of an outline. `isEstimate` draws it in long dashes, as every model result. */
export interface Light { strength: number; color: string; isEstimate: boolean }
const KINDS = ["chosen", "lit", "warned"] as const;

/** Which regions are selected, under the pointer, or short of stocks in a scenario. The borders and coasts of the map read their light here. */
export class Marks {
  chosen: RegionCode | null = null;
  lit: RegionCode | null = null;
  /** Regions whose stocks fall in the active scenario. */
  warned: readonly RegionCode[] = [];
  /** Grows with every change, so a layer knows when to style its lines again. */
  version = 0;
  private readonly lights = new Map<RegionCode, Record<(typeof KINDS)[number], number>>();

  get isOn() { return this.lights.size > 0; }

  /** Move every light towards its goal. Returns true while one still changes. */
  step(frame: Frame): boolean {
    for (const code of [this.chosen, this.lit, ...this.warned]) if (code && !this.lights.has(code)) this.lights.set(code, { chosen: 0, lit: 0, warned: 0 });
    const step = frame.animate ? frame.dt / FADE : 1;
    let busy = false;
    for (const [code, light] of this.lights) {
      for (const kind of KINDS) {
        const goal = (kind === "warned" ? this.warned.includes(code) : code === this[kind]) ? 1 : 0, now = light[kind];
        if (now === goal) continue;
        light[kind] = Math.abs(goal - now) <= step ? goal : now + Math.sign(goal - now) * step;
        this.version++;
        busy ||= light[kind] !== goal;
      }
      if (!light.chosen && !light.lit && !light.warned) this.lights.delete(code);
    }
    return busy;
  }

  /** The light of a line as part of an outline. The selection comes first, then the warning, which only grows brighter under the pointer. */
  on([one, two]: Sides): Light | null {
    let chosen = 0, lit = 0, warned = 0;
    for (const [code, light] of this.lights) if (within(one, code) !== (two !== null && within(two, code))) {
      chosen = Math.max(chosen, light.chosen);
      lit = Math.max(lit, light.lit);
      warned = Math.max(warned, light.warned);
    }
    if (chosen > 0) return { strength: chosen, color: INK.chosen, isEstimate: false };
    if (warned > 0) return { strength: warned * (0.72 + 0.28 * lit), color: INK.warned, isEstimate: true };
    return lit > 0 ? { strength: lit * 0.8, color: INK.lit, isEstimate: false } : null;
  }
}
