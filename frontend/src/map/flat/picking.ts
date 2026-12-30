import type { XY } from "../engine/geo";
import { shared } from "../engine/shading";
import type { Frame, Hit, Layer } from "../engine/types";
import type { TilesLayer } from "../terrain";
import type { Atlas } from "./atlas";
import type { Marks } from "./marks";
import { isRegion, type RegionCode } from "./regions";
import { stateAt } from "./shapes";

/** Farther than any real thing, so a region only answers where nothing else does. Nearer than the hexagon below it. */
const LAST = 9e3;
/** Higher than any hexagon, in km as drawn. */
const SKY = 50;

/**
 * The reporting region under the pointer. The true shape of the states decides, not the hexagon, except in Fundamentals:
 * there the reader points at a plate of hexagons, so the plate answers.
 */
export class RegionPicker implements Layer {
  readonly id = "regions";
  private hovered: RegionCode | null = null;
  private pointed: RegionCode | null = null;
  private lifted: RegionCode | null = null;
  private readonly unhook: () => void;

  constructor(private readonly atlas: Atlas, private readonly marks: Marks) {
    this.unhook = atlas.engine.on("hover", (hit) => {
      this.hovered = hit?.kind === "region" && isRegion(hit.id) ? hit.id : null;
      atlas.engine.invalidate();
    });
  }

  /** Mark a region as selected. Anything that is not a region on the map clears the mark, for example "US". */
  select(code: string | null) {
    this.marks.chosen = code && isRegion(code) ? code : null;
    this.atlas.engine.invalidate();
  }

  /** Light a region that a list or a chart points at. */
  point(code: string | null) {
    this.pointed = code && isRegion(code) ? code : null;
    this.atlas.engine.invalidate();
  }

  /** Put a thin dashed warning line round regions whose stocks fall in a scenario. */
  warn(codes: readonly string[]) {
    const { marks } = this, next = codes.filter(isRegion);
    if (next.join() === marks.warned.join()) return;
    marks.warned = next;
    this.atlas.engine.invalidate();
  }

  /** The finest region at a point of the map plane, such as "P1B". Null at sea and abroad. */
  regionAt(x: number, y: number) { return stateAt(this.atlas.states, x, y)?.region || null; }

  pick(px: number, py: number, frame: Frame): Hit | null {
    if (frame.mix.fundamentals > 0.5) return null;
    const at = this.under(px, py, frame), id = at && this.regionAt(...at);
    return id ? { kind: "region", layer: this.id, id, x: at[0], y: at[1], distance: LAST } : null;
  }

  /** The point of the ground under a pixel: the first tile top along the line of sight, not the plane below it. */
  private under(px: number, py: number, { camera, detail }: Frame): XY | null {
    const relief = shared.uRelief.value;
    if (relief < 0.02) return camera.groundAt(px, py, 0);
    for (let z = SKY * relief; z > -2; z -= 0.4) {
      const at = camera.groundAt(px, py, z);
      if (!at) return null;
      const { z0, z1 } = this.atlas.world.ground(at[0], at[1]);
      if ((z0 + (z1 - z0) * detail) * relief >= z) return at;
    }
    return camera.groundAt(px, py, 0);
  }

  update(frame: Frame): boolean {
    // A layer that is switched off is not asked any more, so the scenario cannot take its own warning back.
    if (this.marks.warned.length && frame.shown("scenario") < 0.5) this.marks.warned = [];
    this.marks.lit = this.pointed ?? this.hovered;
    // The terrain owns the plates of Fundamentals, so it brightens them itself.
    const plate = frame.mix.fundamentals > 0.5 ? this.marks.lit : null;
    if (plate !== this.lifted) {
      this.lifted = plate;
      this.atlas.engine.get<TilesLayer>("tiles")?.mark(plate, null);
    }
    return this.marks.step(frame);
  }

  dispose() { this.unhook(); }
}
