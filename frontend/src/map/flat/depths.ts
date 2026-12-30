import { DataTexture, LinearFilter, RedFormat, UnsignedByteType } from "three";
import { EXTENT } from "../engine/geo";
import type { World } from "../engine/world";

const PIXEL = 12; // km

/** Tone of a depth in metres: 0 at the shore, about a half at the edge of the continental shelf, 1 in the deep ocean. */
const tone = (metres: number) => Math.min(1, Math.log2(1 + Math.max(metres, 0) / 12) / 8.4);

/** A soft picture of the sea floor over the whole map plane, from the depths in the terrain files. */
export function depthPicture({ coarse }: World): DataTexture {
  const w = Math.ceil((EXTENT.x1 - EXTENT.x0) / PIXEL), h = Math.ceil((EXTENT.y1 - EXTENT.y0) / PIXEL);
  let tones = new Float32Array(w * h);
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
    const slot = coarse.at(EXTENT.x0 + (i + 0.5) * PIXEL, EXTENT.y0 + (j + 0.5) * PIXEL);
    tones[j * w + i] = slot < 0 ? 1 : tone(coarse.isWater(slot) ? -coarse.elev[slot]! : 0);
  }
  // Three passes of a small mean are close to a round blur, so the hexagons behind the numbers disappear.
  for (let k = 0; k < 3; k++) tones = mean(mean(tones, w, h, 1, w), h, w, w, 1);
  const texture = new DataTexture(Uint8Array.from(tones, (t) => Math.round(t * 255)), w, h, RedFormat, UnsignedByteType);
  texture.minFilter = texture.magFilter = LinearFilter;
  texture.unpackAlignment = 1;
  texture.needsUpdate = true;
  return texture;
}

/** Mean over five neighbours along one direction. `step` walks along a line of `count` pixels, `next` to the next line. */
function mean(from: Float32Array, count: number, lines: number, step: number, next: number) {
  const to = new Float32Array(from.length);
  for (let l = 0; l < lines; l++) for (let i = 0; i < count; i++) {
    let sum = 0;
    for (let k = -2; k <= 2; k++) sum += from[l * next + Math.min(count - 1, Math.max(0, i + k)) * step]!;
    to[l * next + i * step] = sum / 5;
  }
  return to;
}
