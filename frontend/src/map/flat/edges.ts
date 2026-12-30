import { Color } from "three";
import { LineSet, type LineOptions, type LineStyle } from "../engine/lines";
import type { Frame } from "../engine/types";
import { INK } from "./ink";
import type { Marks, Sides } from "./marks";
import type { FineRegion } from "./regions";
import type { Ring } from "./shapes";

export interface Look { color: string; width: number; opacity: number; casing?: number }
/** How a kind of line looks on the flat map, over hexagons, and on the plates of Fundamentals. Null: not there at all. */
export interface Looks { flat: Look | null; hex: Look | null; plates: Look | null }

export interface Course { points: Ring; sides?: Sides }

const mixed = new Color(), one = new Color();

/** A line that nobody sees until its region is marked. */
export const UNSEEN: Look = { color: INK.water, width: 1.5, opacity: 0 };

export interface EdgeOptions extends LineOptions {
  /** These lines never light up. */
  still?: boolean;
}
/** The borders themselves stay as they are. When a region is marked, an outline lights up over them. */
export const BASE = { still: true } satisfies EdgeOptions;
/** That outline is calmer than the border below it: corners of about one pixel go. */
export const OUTLINE = { coarse: 4 } satisfies EdgeOptions;
/** Faint lines far from the market, such as the coast of Hudson Bay. Half of their points are enough. */
export const FAINT = { coarse: 2, sinks: true } satisfies LineOptions;

/** Lines of one kind. Their look follows the mode, and they light up when they are part of a marked outline. */
export class Edges {
  readonly set: LineSet;
  private readonly still: boolean;
  private look = "";
  private lift = "";

  constructor(private readonly courses: readonly Course[], private readonly looks: Looks, { still = false, ...options }: EdgeOptions) {
    this.still = still;
    this.set = new LineSet(courses.map(({ points }, i) => ({ id: String(i), points, color: "#000", width: 1 })), options);
  }

  update(frame: Frame, shown: number, marks: Marks, heights: ReadonlyMap<FineRegion, number>) {
    const { mix } = frame, flat = mix.terminal + mix.flows, mode = [mix.hex, mix.fundamentals].map((v) => Math.round(v * 50)).join(), look = `${mode},${this.still ? 0 : marks.version}`;
    if (look !== this.look) {
      const isNewMode = !this.look.startsWith(`${mode},`), base = this.blend(flat, mix.hex, mix.fundamentals);
      this.look = look;
      this.courses.forEach(({ sides }, i) => {
        if (!this.still && sides && sides[0] !== sides[1]) this.set.style(String(i), this.marked(base, sides, marks));
        else if (isNewMode) this.set.style(String(i), base.look);
      });
    }
    if (mix.fundamentals > 0 && this.looks.plates) this.raise(heights);
    // Over the hexagon world a border may pass behind a step or a low hill without a break. A mountain still hides it.
    this.set.bias = 3 + 8 * mix.hex;
    this.set.update(frame, shown);
  }

  dispose() { this.set.dispose(); }

  /** Mix the looks of the modes on screen. `there` says how much of the line belongs to them at all. */
  private blend(flat: number, hex: number, plates: number): { look: Look; there: number } {
    const on = ([[this.looks.flat, flat], [this.looks.hex, hex], [this.looks.plates, plates]] as const).filter(([look, share]) => look && share > 0) as [Look, number][];
    const there = on.reduce((sum, [, share]) => sum + share, 0);
    if (!there) return { look: { color: "#000", width: 1, opacity: 0 }, there: 0 };
    const mean = (part: (look: Look) => number) => on.reduce((sum, [look, share]) => sum + (part(look) * share) / there, 0);
    mixed.setRGB(0, 0, 0);
    for (const [look, share] of on) mixed.add(one.set(look.color).multiplyScalar(share / there));
    return { look: { color: `#${mixed.getHexString()}`, width: mean((l) => l.width), opacity: mean((l) => l.opacity) * there, casing: mean((l) => l.casing ?? 0) }, there };
  }

  private marked({ look, there }: { look: Look; there: number }, sides: Sides, marks: Marks): Partial<LineStyle> {
    const light = there > 0 ? marks.on(sides) : null;
    if (!light) return { ...look, evidence: "observed" };
    const { strength } = light, color = look.opacity > 0 ? `#${mixed.set(look.color).lerp(one.set(light.color), strength).getHexString()}` : light.color;
    return { color, width: look.width + (1.7 - look.width) * strength, opacity: look.opacity + (there - look.opacity) * strength, casing: Math.max(look.casing ?? 0, 1.5 * strength), evidence: light.isEstimate ? "estimated" : "observed" };
  }

  /** Lay each line on the plate it crosses, or on the higher one of two. */
  private raise(heights: ReadonlyMap<FineRegion, number>) {
    const key = [...heights.values()].map((h) => h.toPrecision(4)).join();
    if (key === this.lift) return;
    this.lift = key;
    this.courses.forEach(({ sides }, i) => {
      if (sides) this.set.style(String(i), { plate: Math.max(...sides.map((code) => (code ? heights.get(code) ?? 0 : 0))) });
    });
  }
}
