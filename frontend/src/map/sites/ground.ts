import { refineryKm, unitKm } from "../engine/detail";
import type { MapEngine } from "../engine/engine";
import type { XY } from "../engine/geo";
import type { Frame, Layer } from "../engine/types";

/**
 * The ground under sites, for the terrain: trees make room for a tank farm as they do for a refinery. Sites take other
 * places while the map zooms, and small ones appear, so the terrain asks once for each picture and hears of changes only.
 */

/** Ground that a site covers: its middle, and its size against a refinery of 300,000 barrels a day as it is drawn at this scale. */
export interface Covered { at: XY; size: number }

/** A layer that says where its miniatures stand. `moves` changes whenever some of them take another place. */
interface Standing extends Layer { moves?: number; clears?(scale: number): Covered[] }

/** Layers on land, in any order. */
const ON_LAND = ["basins", "ports", "terminals", "rail", "biofuels"];
/** The ground is worked out again when the zoom has changed by this much, as a natural logarithm: while the map moves, and once it rests. */
const MOVING = 0.3, RESTING = 0.06;
/** Milliseconds between two rounds while sites are still finding their places. */
const PAUSE = 250;

/** Call the answer once for each picture. It calls `tell` with the ground under all sites when that has changed. */
export function watchGround(engine: Pick<MapEngine, "get" | "invalidate">, tell: (ground: Covered[]) => void): (frame: Frame) => void {
  let scale = 1, seen = "", last = -Infinity;
  return (frame) => {
    if (frame.mix.hex <= 0) return;
    const layers = ON_LAND.flatMap((id) => (frame.shown(id) > 0 ? engine.get<Standing>(id) ?? [] : [])), now = layers.map((l) => `${l.id} ${l.moves}`).join();
    if (now === seen && Math.abs(Math.log(frame.scale / scale)) < (frame.moving ? MOVING : RESTING)) return;
    const time = performance.now();
    if (time - last < PAUSE) { engine.invalidate(); return; }
    last = time;
    seen = now;
    scale = frame.scale;
    // The terrain measures in refineries, which are drawn smaller than other miniatures from far away.
    const by = unitKm(scale) / refineryKm(scale);
    tell(layers.flatMap((l) => l.clears?.(scale) ?? []).map(({ at, size }) => ({ at, size: size * by })));
  };
}
