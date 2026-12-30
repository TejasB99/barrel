import { Color, DataTexture, NearestFilter, RGBAIntegerFormat, UnsignedIntType } from "three";
import { SEA_Z, type HexGrid } from "../engine/geo";
import { shared } from "../engine/shading";
import { COVER, RELIEF, type Level, type World } from "../engine/world";
import { LAND, ROCK, SEA } from "../palette";

/**
 * What the shaders know about each hexagon: one texel for each grid cell, so any shader can look up the ground under
 * any point. Tone, shade and edges are worked out here once, when the map loads.
 *
 * Four 32-bit words for each cell (`unpack` in `glsl.ts` reads them):
 *   0  height of the top face in km, as a float
 *   1  tone: red, green, blue as square roots, 8 bits each | cover 4 | relief 2 | water 1 | foreign 1
 *   2  how far each of the six neighbours stands above this tile, 4 bits each | edges where mountains end 6 | this level has the tile 1
 *   3  region 4 | edges to another region 6 | edges between land and water 6 | trees 5 | town 5 | shore of large tiles 6
 * Small hexagons have a second block of rows with the height and tone of the large hexagon under their middle.
 */
export class Cells {
  readonly has: Uint8Array;
  readonly top: Float32Array;
  readonly elev: Int16Array;
  readonly rough: Int16Array;
  readonly cover: Uint8Array;
  readonly relief: Uint8Array;
  readonly region: Uint8Array;
  readonly forest: Uint8Array;
  readonly urban: Uint8Array;
  /** Share of the ground under trees, 0 to 1, softened with the neighbours: dense inside a forest, thin at its edge. */
  readonly trees: Float32Array;
  /** Linear colour of the top face. */
  readonly tone: Float32Array;
  readonly texture: DataTexture;
  private readonly words: Uint32Array;
  private readonly reals: Float32Array;

  constructor(readonly grid: HexGrid, level: Level, readonly under: Cells | null = null) {
    const n = grid.size;
    this.has = new Uint8Array(n);
    this.top = new Float32Array(n).fill(SEA_Z);
    this.elev = new Int16Array(n);
    this.rough = new Int16Array(n);
    this.cover = new Uint8Array(n);
    this.relief = new Uint8Array(n);
    this.region = new Uint8Array(n);
    this.forest = new Uint8Array(n);
    this.urban = new Uint8Array(n);
    this.trees = new Float32Array(n);
    this.tone = new Float32Array(n * 3);
    for (let i = 0; i < level.count; i++) {
      const c = level.cell[i]!;
      this.has[c] = 1;
      this.top[c] = level.top(i);
      this.elev[c] = level.elev[i]!;
      this.rough[c] = level.rough[i]!;
      this.cover[c] = level.cover[i]!;
      this.relief[c] = level.relief[i]!;
      this.region[c] = level.region[i]!;
      this.forest[c] = level.forest[i]!;
      this.urban[c] = level.urban[i]!;
    }
    this.paint();
    const rows = grid.rows * (under ? 2 : 1), buffer = new ArrayBuffer(grid.cols * rows * 16);
    this.words = new Uint32Array(buffer);
    this.reals = new Float32Array(buffer);
    this.pack();
    this.texture = new DataTexture(this.words, grid.cols, rows, RGBAIntegerFormat, UnsignedIntType);
    this.texture.internalFormat = "RGBA32UI";
    this.texture.minFilter = this.texture.magFilter = NearestFilter;
    this.texture.needsUpdate = true;
  }

  isWater(c: number) { return this.cover[c]! <= COVER.lake; }

  /** Land at a cell. Where small hexagons end, the large ones decide. */
  isLand(c: number): boolean {
    if (c < 0) return false;
    if (this.has[c]) return !this.isWater(c);
    if (!this.under) return false;
    const [x, y] = this.grid.center(c), p = this.under.grid.cellAt(x, y);
    return p >= 0 && this.under.isLand(p);
  }

  /** Hills or mountains at a cell. Where small hexagons end, the large ones decide. */
  isRugged(c: number): boolean {
    if (c < 0) return false;
    if (this.has[c]) return !this.isWater(c) && this.relief[c]! > RELIEF.flat;
    if (!this.under) return false;
    const [x, y] = this.grid.center(c);
    return this.under.isRugged(this.under.grid.cellAt(x, y));
  }

  /**
   * Compare large hexagons with the small ones that replace them close up. Returns 1 for every large hexagon that small
   * ones cover, and marks the shore along land that stays large.
   */
  coveredBy(small: Cells): Uint8Array {
    const { grid, words } = this, covered = new Uint8Array(grid.size);
    for (let c = 0; c < covered.length; c++) {
      const s = small.grid.cellAt(...grid.center(c));
      covered[c] = s >= 0 && small.has[s] ? 1 : 0;
    }
    for (let c = 0; c < covered.length; c++) {
      if (!this.has[c] || !this.isWater(c)) continue;
      for (let k = 0; k < 6; k++) {
        const n = this.near(c, k);
        if (this.isLand(n) && !covered[n]) words[c * 4 + 3]! |= 1 << (26 + k);
      }
    }
    return covered;
  }

  /** Neighbour k of a cell, anticlockwise from the east, or -1. */
  near(c: number, k: number): number {
    const { cols, rows } = this.grid, row = (c / cols) | 0, col = c - row * cols, odd = row & 1;
    const x = col + (k === 0 ? 1 : k === 3 ? -1 : k === 1 || k === 5 ? odd : odd - 1), y = row + (k === 0 || k === 3 ? 0 : k < 3 ? 1 : -1);
    return x >= 0 && x < cols && y >= 0 && y < rows ? y * cols + x : -1;
  }

  /** True for a hexagon at the water's edge, on land and in the water. */
  isShore(c: number) { return (this.words[c * 4 + 3]! & (63 << 10)) !== 0; }

  private paint() {
    const { grid, has, top, cover, relief, forest, urban, elev, tone, trees } = this, raw = new Float32Array(tone.length), paint = [0, 0, 0];
    const add = (color: RGB, share: number) => { for (let i = 0; i < 3; i++) paint[i]! += (color[i]! - paint[i]!) * share; };
    for (let c = 0; c < has.length; c++) {
      if (!has[c]) continue;
      const kind = cover[c]!, wood = forest[c]! / 100, town = urban[c]! / 100;
      add(COVER_TONE[kind]!, 1);
      if (kind > COVER.lake && kind !== COVER.foreign) {
        if (kind === COVER.grass || kind === COVER.crop || kind === COVER.shrub) {
          const [x, y] = grid.center(c), dry = wide(x, y, 130, 62) * 2 - 1;
          // Tall grass in the east gives way to short dry grass towards the Rockies.
          if (kind === COVER.grass) add(STRAW, 0.75 * Math.min(Math.max((-x - 150) / 750, 0), 1));
          // Wide open country is never one tone: rain and soil differ from county to county.
          add(dry < 0 ? DAMP : PALE, 0.55 * Math.abs(dry));
        }
        // Shares blend neighbouring classes, so farmland darkens gradually towards a forest.
        if (kind === COVER.deciduous || kind === COVER.evergreen || kind === COVER.mixed) add(GRASS, Math.max(0, 0.62 - wood) * 0.5);
        else add(WOOD, wood * 0.75);
        if (kind !== COVER.urban) add(TOWN, Math.min(town * 1.5, 0.4));
        // The mountains bring their own rock. The valleys between them only turn a little greyer.
        add(SLATE, relief[c] === RELIEF.peaks ? 0.25 : relief[c] === RELIEF.mountains ? 0.1 : 0);
        add(HIGH, Math.min(Math.max((elev[c]! - 1500) / 2600, 0), 1) * 0.22);
      }
      raw.set(paint, c * 3);
    }
    const { x: sx, y: sy, z: sz } = shared.uSun.value, steep = (this.under ? 2.2 : 4) / (3 * grid.width);
    for (let c = 0; c < has.length; c++) {
      if (!has[c]) continue;
      const water = this.isWater(c), foreign = cover[c] === COVER.foreign;
      let r = 0, g = 0, b = 0, wood = 0, n = 0, east = 0, north = 0;
      for (let k = 0; k < 6; k++) {
        const o = this.near(c, k);
        if (o < 0 || !has[o] || this.isWater(o) !== water) continue;
        const rise = top[o]! - top[c]!;
        east += rise * COS[k]!; north += rise * SIN[k]!;
        if ((cover[o] === COVER.foreign) !== foreign) continue;
        r += raw[o * 3]!; g += raw[o * 3 + 1]!; b += raw[o * 3 + 2]!; wood += forest[o]!; n++;
      }
      trees[c] = (forest[c]! * 0.6 + (n ? wood / n : 0) * 0.4) / 100;
      const own = n ? 0.74 : 1, rest = n ? 0.26 / n : 0;
      let light = 1;
      if (!water) {
        // The lie of the land, seen from far away: slopes towards the sun are lighter.
        const lx = -east * steep, ly = -north * steep, l = Math.sqrt(lx * lx + ly * ly + 1);
        light = 1 + 0.75 * Math.max(-0.55, Math.min(0.7, (lx * sx + ly * sy + sz) / (l * sz) - 1));
        light *= 0.93 + 0.14 * random(c, 1);
      }
      const warm = 1 + 0.05 * (random(c, 2) - 0.5);
      tone[c * 3] = (raw[c * 3]! * own + r * rest) * light * warm;
      tone[c * 3 + 1] = (raw[c * 3 + 1]! * own + g * rest) * light;
      tone[c * 3 + 2] = (raw[c * 3 + 2]! * own + b * rest) * light / warm;
    }
  }

  private pack() {
    const { grid, has, words, reals, tone, top, cover, relief, region, urban, trees, under } = this;
    const part = (v: number) => Math.min(255, Math.round(255 * Math.sqrt(Math.max(v, 0))));
    for (let c = 0; c < grid.size; c++) {
      const o = c * 4;
      reals[o] = top[c]!;
      if (has[c]) {
        const water = this.isWater(c);
        let rises = 0, borders = 0, shore = 0, ends = 0;
        for (let k = 0; k < 6; k++) {
          const n = this.near(c, k);
          if (this.isLand(n) === water) shore |= 1 << k;
          if (!this.isRugged(n)) ends |= 1 << k;
          if (n < 0 || !has[n]) continue;
          rises |= Math.min(15, Math.round(15 * Math.sqrt(Math.max(top[n]! - top[c]!, 0) / RISE_MAX))) << (4 * k);
          if (region[n] !== region[c] && !this.isWater(n) && !water) borders |= 1 << k;
        }
        words[o + 1] = part(tone[c * 3]!) | (part(tone[c * 3 + 1]!) << 8) | (part(tone[c * 3 + 2]!) << 16)
          | (cover[c]! << 24) | (relief[c]! << 28) | (Number(water) << 30) | (Number(cover[c] === COVER.foreign) << 31);
        words[o + 2] = rises | (ends << 24) | (1 << 30);
        words[o + 3] = region[c]! | (borders << 4) | (shore << 10) | (Math.round(trees[c]! * 31) << 16) | (Math.round(Math.min(urban[c]! / 70, 1) * 31) << 21);
      }
      if (under) {
        const [x, y] = grid.center(c), p = under.grid.cellAt(x, y), second = o + grid.size * 4;
        reals[second] = p < 0 ? SEA_Z : under.top[p]!;
        words[second + 1] = p < 0 ? 0 : under.words[p * 4 + 1]!;
      }
    }
  }
}

/** Rises up to this many km are told apart. Higher neighbours throw no more shade than this. */
export const RISE_MAX = 16;

const COS = [0, 1, 2, 3, 4, 5].map((k) => Math.cos((k * Math.PI) / 3)), SIN = [0, 1, 2, 3, 4, 5].map((k) => Math.sin((k * Math.PI) / 3));

type RGB = readonly [number, number, number];
const linear = (hex: string): RGB => { const { r, g, b } = new Color(hex); return [r, g, b]; };
const COVER_TONE: readonly RGB[] = Object.keys(COVER).map((name) =>
  linear(name === "lake" ? SEA.lake : name in LAND ? LAND[name as keyof typeof LAND] : SEA.shelf));
const GRASS = linear(LAND.grass), STRAW = linear("#474640"), WOOD = linear(LAND.mixed), TOWN = linear(LAND.urban), SLATE = linear(ROCK.slate), HIGH = linear("#494c4e"), DAMP = linear("#2f3735"), PALE = linear("#4e4d48");

/** The same number from 0 to 1 every time for one cell and one use. */
export function random(c: number, use: number): number {
  let h = Math.imul(c ^ (use * 0x9e3779b1), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

/** Slow noise from 0 to 1. Its patches are about `size` km wide. */
export function wide(x: number, y: number, size: number, use: number): number {
  const at = (i: number, j: number) => random(((i & 1023) << 10) | (j & 1023), use), u = x / size, v = y / size, i = Math.floor(u), j = Math.floor(v);
  const s = ease(u - i), t = ease(v - j), low = at(i, j) * (1 - s) + at(i + 1, j) * s, high = at(i, j + 1) * (1 - s) + at(i + 1, j + 1) * s;
  return Math.min(Math.max((low * (1 - t) + high * t - 0.2) / 0.6, 0), 1);
}
/** From 0 to 1 with a soft start and a soft end. */
export const ease = (t: number) => t * t * (3 - 2 * t);

export interface Tables {
  large: Cells;
  small: Cells;
  /** 1 for each large hexagon that small ones replace close up. Abroad and out at sea there are none. */
  covered: Uint8Array;
}

/** Both grids of hexagons, ready for the shaders. */
export function readCells(world: World): Tables {
  const large = new Cells(world.coarse.grid, world.coarse), small = new Cells(world.fine.grid, world.fine, large);
  return { large, small, covered: large.coveredBy(small) };
}
