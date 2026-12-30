import { DataTexture, DataUtils, HalfFloatType, LinearFilter, RGFormat } from "three";
import { EXTENT, SEA_Z } from "../engine/geo";
import type { Level, World } from "../engine/world";

/**
 * The height at which ribbons lie: a smooth cloth over the steps of the hexagons and over most of the hills on them. The graphics chip
 * reads it at every corner of a ribbon, so ribbons can glide sideways without new geometry.
 */
export interface Carpet {
  texture: DataTexture;
  /** The same height for the processor: labels, ships and the pointer use it. */
  heightAt(x: number, y: number, detail: number): number;
}

const STEP = 8, COLS = Math.ceil((EXTENT.x1 - EXTENT.x0) / STEP) + 1, ROWS = Math.ceil((EXTENT.y1 - EXTENT.y0) / STEP) + 1;
/** Lower-left corner and size of the texture, in km. Samples lie in the middle of the texels. */
export const CARPET = { x0: EXTENT.x0 - STEP / 2, y0: EXTENT.y0 - STEP / 2, wide: COLS * STEP, high: ROWS * STEP } as const;

export function createCarpet(world: World): Carpet {
  const large = cloth(world.coarse, null, 4, 3), small = cloth(world.fine, world.coarse, 3, 1);
  const data = new Uint16Array(COLS * ROWS * 2);
  for (let i = 0; i < COLS * ROWS; i++) {
    data[i * 2] = DataUtils.toHalfFloat(large[i]!);
    data[i * 2 + 1] = DataUtils.toHalfFloat(small[i]!);
  }
  const texture = new DataTexture(data, COLS, ROWS, RGFormat, HalfFloatType);
  texture.minFilter = texture.magFilter = LinearFilter;
  texture.needsUpdate = true;
  return {
    texture,
    heightAt(x, y, detail) {
      const u = Math.min(Math.max((x - EXTENT.x0) / STEP, 0), COLS - 1.001), v = Math.min(Math.max((y - EXTENT.y0) / STEP, 0), ROWS - 1.001);
      const c = Math.floor(u), r = Math.floor(v), s = u - c, t = v - r, at = r * COLS + c;
      const read = (from: Float32Array) => (from[at]! * (1 - s) + from[at + 1]! * s) * (1 - t) + (from[at + COLS]! * (1 - s) + from[at + COLS + 1]! * s) * t;
      return read(large) * (1 - detail) + read(small) * detail;
    },
  };
}

/** Heights of one level of hexagons on a square grid: raised to the highest tile within `reach` steps, then smoothed over `soft` steps. */
function cloth(level: Level, under: Level | null, reach: number, soft: number): Float32Array {
  const heights = new Float32Array(COLS * ROWS);
  for (let r = 0, i = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++, i++) {
      const x = EXTENT.x0 + c * STEP, y = EXTENT.y0 + r * STEP, a = level.at(x, y), b = a < 0 && under ? under.at(x, y) : -1;
      heights[i] = a >= 0 ? level.ridge(a) : b >= 0 ? under!.ridge(b) : SEA_Z;
    }
  }
  return smooth(raise(heights, reach), soft);
}

/** Each height becomes the highest one within `reach` steps, first along the rows and then along the columns. */
const raise = (heights: Float32Array, reach: number) => pass(heights, reach, (near) => { let top = near[0]!; for (const h of near) if (h > top) top = h; return top; });
const smooth = (heights: Float32Array, reach: number) => pass(heights, reach, (near) => { let sum = 0; for (const h of near) sum += h; return sum / near.length; });

function pass(heights: Float32Array, reach: number, combine: (near: Float32Array) => number): Float32Array {
  const near = new Float32Array(2 * reach + 1);
  let from = heights;
  for (const [step, count] of [[1, COLS], [COLS, ROWS]] as const) {
    const to = new Float32Array(from.length);
    for (let i = 0; i < from.length; i++) {
      const place = step === 1 ? i % COLS : (i / COLS) | 0, start = i - place * step;
      for (let k = -reach; k <= reach; k++) near[k + reach] = from[start + Math.min(Math.max(place + k, 0), count - 1) * step]!;
      to[i] = combine(near);
    }
    from = to;
  }
  return from;
}
