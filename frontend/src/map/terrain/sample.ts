import { LARGE, SMALL, type XY } from "../engine/geo";
import { COVER, Level, World, type Manifest } from "../engine/world";
import type { Course } from "./rivers";

const FIELDS: Manifest["fields"] = [
  ["cell", "u32"], ["elev", "i16"], ["rough", "i16"], ["cover", "u8"], ["relief", "u8"], ["region", "u8"], ["state", "u8"], ["forest", "u8"], ["urban", "u8"], ["coast", "u8"],
];
const SIDE = 2, COUNT = SIDE * SIDE;

/**
 * A world of four hexagons, all of them grass, with one river. Its layers have the same programs for the graphics chip as those
 * of the real world. So the chip can work on them while the files of the land are still on their way.
 */
export function sampleWorld(): { world: World; river: Course } {
  const data = new ArrayBuffer(COUNT * 15);
  new Uint32Array(data, 0, COUNT).set([0, 1, 2, 3]);
  new Uint8Array(data, COUNT * 8, COUNT).fill(COVER.grass);
  const levels = [LARGE, SMALL].map(({ radius }, level) => ({ level, radius, cols: SIDE, rows: SIDE, count: COUNT, file: "", sparse: false, chunks: [] }));
  const manifest: Manifest = { version: 0, built: "", regions: [""], states: [""], cover: [], relief: [], fields: FIELDS, levels, sources: [] };
  const [coarse, fine] = levels.map((info) => new Level(info, FIELDS, data)) as [Level, Level], points: XY[] = [coarse.grid.center(0), coarse.grid.center(1)];
  return { world: new World(manifest, coarse, fine), river: { name: "", rank: 1, points } };
}
