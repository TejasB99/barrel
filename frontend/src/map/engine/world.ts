import { mapFile } from "@/api/files";
import { HexGrid, SEA_Z, heightOf } from "./geo";
import type { Ground } from "./types";

/** Ground cover, in the order of `manifest.cover`. */
export const COVER = {
  none: 0, ocean: 1, shelf: 2, lake: 3, crop: 4, grass: 5, shrub: 6, desert: 7, deciduous: 8, evergreen: 9, mixed: 10,
  wetland: 11, urban: 12, ice: 13, foreign: 14,
} as const;
export const RELIEF = { flat: 0, hills: 1, mountains: 2, peaks: 3 } as const;

interface Chunk { col: number; row: number; start: number; count: number }
interface LevelInfo { level: number; radius: number; cols: number; rows: number; count: number; file: string; sparse: boolean; chunks: Chunk[] }
export interface Manifest {
  version: number;
  built: string;
  /** Names behind the numbers in the `region` and `state` fields; position 0 means none. */
  regions: string[];
  states: string[];
  cover: string[];
  relief: string[];
  /** Name and type of every field, in file order. */
  fields: [string, "u32" | "i16" | "u8"][];
  levels: LevelInfo[];
  sources: { name: string; publisher: string; url: string; licence: string; retrieved: string }[];
}

const ARRAYS = { u32: Uint32Array, i16: Int16Array, u8: Uint8Array };
/** How far the floor of a valley lies below the mean height of its hexagon, against the spread of heights in it. */
const VALLEY = 0.85;
/** The same for the height that most of its ranges do not reach. */
const RIDGE = 1.1;

/** One grid of hexagons. Every array has one entry per stored hexagon, in chunk order. */
export class Level {
  readonly grid: HexGrid;
  readonly count: number;
  readonly chunks: Chunk[];
  /** Grid cell of each stored hexagon. */
  readonly cell: Uint32Array;
  /** Mean height above sea level in metres; negative at sea. */
  readonly elev: Int16Array;
  /** Spread of heights inside the hexagon, in metres. */
  readonly rough: Int16Array;
  readonly cover: Uint8Array;
  readonly relief: Uint8Array;
  readonly region: Uint8Array;
  readonly state: Uint8Array;
  /** Shares of the hexagon, 0 to 100. */
  readonly forest: Uint8Array;
  readonly urban: Uint8Array;
  /** Bit k is set when neighbour k is water and this hexagon is land. */
  readonly coast: Uint8Array;
  private readonly slot: Int32Array;

  constructor(info: LevelInfo, fields: Manifest["fields"], data: ArrayBuffer) {
    this.grid = new HexGrid(info.radius, info.cols, info.rows);
    this.count = info.count;
    this.chunks = info.chunks;
    const read: Record<string, Uint32Array | Int16Array | Uint8Array> = {};
    let offset = 0;
    for (const [name, type] of fields) {
      const array = new ARRAYS[type](data, offset, info.count);
      read[name] = array;
      offset += array.byteLength;
    }
    const field = <T>(name: string) => {
      if (!read[name]) throw new Error(`The terrain file ${info.file} has no field "${name}".`);
      return read[name] as T;
    };
    this.cell = field("cell");
    this.elev = field("elev");
    this.rough = field("rough");
    this.cover = field("cover");
    this.relief = field("relief");
    this.region = field("region");
    this.state = field("state");
    this.forest = field("forest");
    this.urban = field("urban");
    this.coast = field("coast");
    this.slot = new Int32Array(this.grid.size).fill(-1);
    this.cell.forEach((cell, i) => { this.slot[cell] = i; });
  }

  /** Position in the arrays of the hexagon under a point, or -1. */
  at(x: number, y: number) {
    const cell = this.grid.cellAt(x, y);
    return cell < 0 ? -1 : this.slot[cell]!;
  }

  /** Position in the arrays of a grid cell, or -1. */
  slotOf(cell: number) { return cell < 0 ? -1 : this.slot[cell]!; }

  isWater(i: number) { const c = this.cover[i]!; return c <= COVER.lake; }

  /** Height of the top face, in km. Among hills and mountains it is the floor of the valleys: the ranges stand on it (`terrain/relief.ts`). */
  top(i: number) {
    const cover = this.cover[i]!;
    if (cover === COVER.lake) return heightOf(this.elev[i]!) + SEA_Z;
    return cover < COVER.lake ? SEA_Z : heightOf(this.elev[i]! - (this.relief[i] ? VALLEY * this.rough[i]! : 0));
  }

  /** Height in km above most of the hills and mountains on a tile, for what hangs over the land. On flat ground it is the top face. */
  ridge(i: number) { return this.isWater(i) || !this.relief[i] ? this.top(i) : heightOf(this.elev[i]! + RIDGE * this.rough[i]!); }
}

/** The shape of the country: hexagons at two levels of detail, with real elevation, land cover and regions. */
export class World {
  constructor(readonly manifest: Manifest, readonly coarse: Level, readonly fine: Level) {}

  /** Ground height under a point, at both levels of detail. */
  ground(x: number, y: number): Ground {
    const a = this.coarse.at(x, y), b = this.fine.at(x, y);
    const z0 = a < 0 ? SEA_Z : this.coarse.top(a);
    return { z0, z1: b < 0 ? z0 : this.fine.top(b) };
  }

  /** Reporting region at a point, such as "P1B", or null outside the country. Uses the finest hexagon there is. */
  regionAt(x: number, y: number): string | null {
    const b = this.fine.at(x, y), a = b < 0 ? this.coarse.at(x, y) : -1;
    const code = b >= 0 ? this.fine.region[b]! : a >= 0 ? this.coarse.region[a]! : 0;
    return code ? this.manifest.regions[code]! : null;
  }
}

/** Load the terrain. The files are static, so they also work from any plain web host. */
export async function loadWorld(): Promise<World> {
  const get = async (file: string) => {
    const answer = await mapFile(`hex/${file}`);
    if (!answer.ok) throw new Error(`Could not load ${file} (${answer.status}).`);
    return answer;
  };
  const manifest = (await (await get("manifest.json")).json()) as Manifest;
  const levels = await Promise.all(manifest.levels.map(async (info) =>
    new Level(info, manifest.fields, await (await get(`${info.file}?v=${encodeURIComponent(manifest.built)}`)).arrayBuffer())));
  return new World(manifest, levels[0]!, levels[1]!);
}
