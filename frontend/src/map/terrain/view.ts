import { DynamicDrawUsage, InstancedBufferAttribute, Matrix4 } from "three";
import type { XY } from "../engine/geo";
import type { Frame } from "../engine/types";

/** The part of the world the camera sees, as four planes: the sides of the picture. */
export class Sight {
  private readonly planes = new Float32Array(16);
  private readonly matrix = new Matrix4();

  look({ camera: { three } }: Frame) {
    const e = this.matrix.multiplyMatrices(three.projectionMatrix, three.matrixWorldInverse).elements;
    for (let i = 0; i < 4; i++) {
      const axis = i >> 1, sign = i & 1 ? -1 : 1;
      for (let k = 0; k < 4; k++) this.planes[i * 4 + k] = e[k * 4 + 3]! + sign * e[k * 4 + axis]!;
    }
  }

  /** False only when the whole box lies outside one side of the picture. */
  sees({ x0, y0, x1, y1, high }: Block): boolean {
    const p = this.planes;
    for (let i = 0; i < 16; i += 4) {
      const a = p[i]!, b = p[i + 1]!, c = p[i + 2]!;
      if (a * (a > 0 ? x1 : x0) + b * (b > 0 ? y1 : y0) + c * (c > 0 ? high : -4) + p[i + 3]! < 0) return false;
    }
    return true;
  }
}

/** Things that stand close together and are drawn or skipped together. */
export interface Block { x0: number; y0: number; x1: number; y1: number; high: number; ids: Uint32Array }

/**
 * Sort things into square blocks, southern blocks first. The map usually looks north, so near things are then drawn
 * before the far things they hide, and the graphics chip skips the hidden pixels.
 */
export function blocksOf(ids: Iterable<number>, at: (id: number) => XY, size: number, margin: number, high: number): Block[] {
  const found = new Map<number, number[]>();
  for (const id of ids) {
    const [x, y] = at(id), key = Math.floor(y / size) * 4096 + Math.floor(x / size) + 2048;
    const list = found.get(key);
    if (list) list.push(id);
    else found.set(key, [id]);
  }
  return [...found].sort(([a], [b]) => a - b).map(([, list]) => {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const id of list) {
      const [x, y] = at(id);
      x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
    }
    return { x0: x0 - margin, y0: y0 - margin, x1: x1 + margin, y1: y1 + margin, high, ids: Uint32Array.from(list) };
  });
}

/** Adds one thing to the list of copies to draw: write to `out` from `n` on and return the new length. */
export type Write = (id: number, out: Uint32Array, n: number) => number;

/**
 * The numbers of all copies in view. The shaders look up everything else in textures, so moving the map only sends this
 * short list, and only when another block comes into view. One draw call then covers any view.
 */
export class InView {
  readonly ids: InstancedBufferAttribute;
  count = 0;
  private last = NaN;
  private readonly kept = new Map<Block, { rule: number; ids: Uint32Array }>();

  constructor(readonly blocks: readonly Block[], private readonly capacity: number) {
    this.ids = new InstancedBufferAttribute(new Uint32Array(Math.max(capacity, 1)), 1);
    this.ids.setUsage(DynamicDrawUsage);
  }

  /** `rule` changes whenever `write` would choose differently. */
  update(sight: Sight, rule = 0, write?: Write): number {
    let mark = rule | 0;
    this.blocks.forEach((b, i) => { if (sight.sees(b)) mark = Math.imul(mark ^ (i + 1), 0x01000193); });
    if (mark === this.last) return this.count;
    this.last = mark;
    const out = this.ids.array as Uint32Array;
    let n = 0;
    for (const block of this.blocks) {
      if (!sight.sees(block)) continue;
      const ids = write ? this.chosen(block, rule, write) : block.ids;
      if (n + ids.length > this.capacity) break;
      out.set(ids, n);
      n += ids.length;
    }
    this.count = n;
    this.ids.clearUpdateRanges();
    if (n) this.ids.addUpdateRange(0, n);
    this.ids.needsUpdate = n > 0;
    return n;
  }

  /** What `write` makes of a block. It stays until the rule changes, so moving the map is cheap. */
  private chosen(block: Block, rule: number, write: Write): Uint32Array {
    const kept = this.kept.get(block);
    if (kept?.rule === rule) return kept.ids;
    let n = 0;
    for (const id of block.ids) n = write(id, scratch, n);
    const ids = scratch.slice(0, n);
    this.kept.set(block, { rule, ids });
    return ids;
  }
}
const scratch = new Uint32Array(1 << 14);
