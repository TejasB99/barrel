import { SCALE_RANGE } from "../engine/camera";
import { groupKm, GROUPS_UNTIL, refineryKm, refinerySize, unitKm } from "../engine/detail";
import { project } from "../engine/geo";
import type { Frame, Layer } from "../engine/types";
import type { LayerFactory, SceneContext } from "../scene";
import { STANDS } from "../storage/stands";
import { BasinLayer } from "./basins";
import { Lights } from "./lights";
import type { Circle, Taken } from "./order";
import { biofuelGroups, platformGroups, railGroups } from "./others";
import { PipelineLayer } from "./pipelines";
import { Floors, SiteLayer, type SiteGroup } from "./points";
import { portGroups } from "./ports";
import { terminalGroups } from "./terminals";

/** The physical system apart from refineries: pipelines, oil fields, platforms, ports, terminals, rail and biofuel plants. */
export const createSites: LayerFactory = (context) => {
  const { world, engine } = context, floors = new Floors(engine, SCALE_RANGE[1], clearings(context)), lights = new Lights(context), layer = (id: string, groups: SiteGroup[]) => new SiteLayer(context, floors, id, groups, lights);
  return [
    new PipelineLayer(context), new BasinLayer(context, floors, lights), layer("platforms", platformGroups(world)), layer("ports", portGroups(world)), layer("terminals", terminalGroups(world)),
    layer("rail", railGroups(world)), layer("biofuels", biofuelGroups(world)),
    // Last, when all the others have said where their sites stand.
    lights,
  ];
};

/** Where each refinery, or centre of several, stands at a scale, and how wide it is. The first `plants` of them are single refineries. */
export interface Placed { things: readonly { name: string }[]; plants: number; at(i: number, scale: number): { x: number; y: number; size: number } }

/** Ground under refineries that have moved apart. The ground under their names is soft. */
export const underPlants = (stands: Placed): Taken => (scale) => {
  // The answer of `at` is reused, so each one is read before the next.
  const plants = stands.things.map(({ name }, i) => { const { x, y, size } = stands.at(i, scale); return { x, y, half: (size * unitKm(scale)) / 2, name: i < stands.plants ? name : "" }; }).filter((c) => c.half > 0);
  return [...plants, ...plants.flatMap((plant) => underName(plant, plants, scale))];
};

/** Pixels: half the height of a name with its second line, the width of one letter, the least width, and the gap to the plant. */
const HIGH = 13, LETTER = 5.7, WIDE = 62, GAP = 5;
/** A map that leans back shows a km towards the reader shorter than a km to the side. */
const LEAN = 0.77;
/** From farther away the names on a crowded coast find their places by themselves, and the ports need the ground. */
const NAMED = 3.2;

/** The name of a refinery matters more than most tank farms. It stands below the plant, or beside it where another plant is in the way. */
function underName({ x, y, half, name }: Circle & { name: string }, plants: readonly Circle[], scale: number): Circle[] {
  // A plant this small on the screen has no name yet.
  if (!name || scale < NAMED || half * scale < 11) return [];
  const wide = Math.max(name.length * LETTER, WIDE) / scale, high = HIGH / LEAN / scale, body = half * 0.8, gap = GAP / scale;
  for (const [cx, cy] of [[x, y - body - gap - high], [x + body + gap + wide / 2, y], [x - body - gap - wide / 2, y]] as const) {
    if (plants.some((p) => Math.abs(p.x - cx) < wide / 2 + p.half * 0.7 && Math.abs(p.y - cy) < high + p.half * 0.7)) continue;
    const count = Math.max(2, Math.round(wide / (2 * high)));
    return Array.from({ length: count }, (_, k) => ({ x: cx + ((k + 0.5) / count - 0.5) * wide, y: cy, half: high, soft: true }));
  }
  return [];
}

/** Ground where no site may stand: refineries first, then the tank groups that show the stocks of a region. */
function clearings({ engine, inputs }: SceneContext) {
  let known: unknown, stocks: unknown, ids = "", shown = "", hadPlants = true;
  return (floors: Floors, frame: Frame) => {
    // Refineries move apart where they crowd, so their own layer has the last word. Until it has worked that out, use the real places.
    const stands = engine.get<Layer & { stands?: Placed | null }>("refineries")?.stands, plants = inputs.get("refineries")?.refineries, now = stands ?? plants;
    const playback = inputs.get("playback")?.data, gauged = inputs.get("gauges");
    if (stocks !== (playback ?? gauged)) {
      stocks = playback ?? gauged;
      ids = (playback?.stocks ?? gauged?.gauges ?? []).map((g) => g.id).join();
    }
    // The flat maps have no tank groups. The miniatures keep their order meanwhile, so nothing has to be worked out twice.
    const gauges = frame.mix.hex < 1 ? shown : frame.shown("storage") > 0 ? ids : "", hasPlants = frame.shown("refineries") > 0;
    if (now === known && gauges === shown && hasPlants === hadPlants) return;
    known = now;
    shown = gauges;
    hadPlants = hasPlants;
    const real = (hasPlants ? plants ?? [] : []).map(({ lon, lat, capacity_bcd }) => { const [x, y] = project(lon, lat); return { x, y, size: refinerySize(capacity_bcd / 1000) }; });
    const refineries: Taken = stands && hasPlants ? underPlants(stands) : (scale) => real.map(({ x, y, size }) => ({ x, y, half: (size * refineryKm(scale)) / 2 }));
    const groups = shown.split(",").flatMap((id) => STANDS[id] ?? []);
    floors.solid.keep((scale) => [...refineries(scale), ...groups.filter((s) => !s.isRegion || scale < GROUPS_UNTIL).map(({ at: [x, y] }) => ({ x, y, half: groupKm(scale) * 0.4 }))]);
    floors.flat.keep((scale) => real.map(({ x, y, size }) => ({ x, y, half: (4 + 4 * size) / scale })));
  };
}
