import type { MapEngine } from "./engine/engine";
import type { Layer } from "./engine/types";
import { loadWorld, type World } from "./engine/world";
import { createAreas } from "./areas";
import { createConditions } from "./conditions";
import { createFlat } from "./flat";
import { createHubs } from "./hubs";
import { Inputs } from "./inputs";
import { createMovement } from "./movement";
import { createRefineries } from "./refineries";
import { createSites } from "./sites";
import { createSourcing } from "./sourcing";
import { createStorage } from "./storage";
import { createTerrain, openTerrain } from "./terrain";
import { createWaterways } from "./waterways";

/** What every group of layers gets to build itself. */
export interface SceneContext { engine: MapEngine; world: World; inputs: Inputs }
export type LayerFactory = (context: SceneContext) => Layer[] | Promise<Layer[]>;

/** Fill the engine: land first, so the reader sees the country at once, then industry and the market. */
export async function buildScene(engine: MapEngine, inputs = new Inputs(() => engine.invalidate())): Promise<World> {
  // The land of the mode on screen comes first. The other land has files and work of its own, and the first picture must not wait for them.
  const isHex = engine.look === "hex", terrain = isHex ? openTerrain(engine) : createTerrain;
  const world = await loadWorld();
  engine.ground = (x, y) => world.ground(x, y);
  const context = { engine, world, inputs };
  const land = isHex ? [[terrain], [createFlat]] : [[createFlat], [terrain]];
  for (const group of [...land, [createWaterways, createSites, createRefineries, createStorage, createMovement, createSourcing, createAreas, createConditions, createHubs]] satisfies LayerFactory[][]) {
    const layers = (await Promise.all(group.map((create) => create(context)))).flat();
    // The graphics chip builds all programs side by side. Left to the first picture, each would hold up the page in turn.
    await engine.prepare(layers, isHex && !engine.isReady);
    layers.forEach((layer) => engine.add(layer));
    if (!engine.isReady) engine.ready();
    // Let the browser show these layers before the next ones need the processor.
    await new Promise((done) => setTimeout(done, 40));
  }
  return world;
}
