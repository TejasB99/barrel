import { Mesh, type Object3D, type ShaderMaterial, type Texture } from "three";
import type { MapEngine } from "../engine/engine";
import type { Frame, Layer } from "../engine/types";
import type { World } from "../engine/world";
import type { LayerFactory, SceneContext } from "../scene";
import { readCells, type Tables } from "./cells";
import { Clearings } from "./clearings";
import { createLie, type Lie } from "./lie";
import { drawPatterns } from "./patterns";
import { createPlants } from "./plants";
import { createRelief } from "./relief";
import { createRivers, loadRivers } from "./rivers";
import { keepRoom } from "./room";
import { sampleWorld } from "./sample";
import { createSea, depthPicture } from "./sea";
import { createTiles } from "./tiles";
import { Sight } from "./view";

/** What the terrain layers share. */
export interface Stage {
  engine: MapEngine;
  world: World;
  cells: Tables;
  /** Surface patterns, one layer for each kind of ground. */
  patterns: Texture;
  /** Depth of the water, and how close land is. */
  depth: Texture;
  /** The real shape of the land. */
  lie: Lie;
  /** The part of the world in view, worked out once for each frame. */
  sight: (frame: Frame) => Sight;
}

/** Hexagonal terrain: sea, tiles, mountains, plants and rivers. */
export const createTerrain: LayerFactory = (context) => openTerrain(context.engine)(context);

/**
 * Begin with everything that needs no land yet: the patterns, the light on the mountains, the file of the rivers, and the
 * programs for the graphics chip. All of that goes on while the files of the land are on their way, so the land stands soon after
 * they are here. Returns the factory of the layers.
 */
export function openTerrain(engine: MapEngine): LayerFactory {
  const { renderer } = engine, patterns = drawPatterns(renderer), clearings = new Clearings(renderer), lie = createLie(renderer, clearings), rivers = loadRivers();
  engine.isCoarse = !engine.isReady;
  const sample = sampleLayers(engine, patterns.texture, lie);
  for (const part of sample.parts) renderer.compile(part, engine.camera.three, engine.scene);
  // The factory reports a failure. Until it is called, nobody has missed one.
  void Promise.allSettled([patterns.ready, lie.ready, clearings.ready, rivers]);
  return async (context) => {
    const layers = await build(context, { patterns, clearings, lie, rivers });
    sample.dispose(); // The real layers have taken over the programs.
    return layers;
  };
}

/** Layers of a tiny world, to start the chip with. Small hexagons only show close up, so their programs can wait. */
export function sampleLayers(engine: MapEngine, picture: Texture, lie: Lie): { parts: Object3D[]; dispose: () => void } {
  const { world, river } = sampleWorld(), stage: Stage = { engine, world, cells: readCells(world), patterns: picture, depth: picture, lie, sight: () => new Sight() };
  const rivers = createRivers(world, [river]), layers: Layer[] = [createSea(stage), createTiles(stage), createRelief(stage), createPlants(stage), rivers], parts: Object3D[] = [];
  rivers.prepare(); // The compiler needs something to draw.
  for (const { object } of layers) object?.traverse((part) => { if (part instanceof Mesh && (part.material as ShaderMaterial).defines?.LEVEL !== 1) parts.push(part); });
  return { parts, dispose: () => layers.forEach((layer) => layer.dispose()) };
}

interface Begun { patterns: ReturnType<typeof drawPatterns>; clearings: Clearings; lie: Lie; rivers: ReturnType<typeof loadRivers> }

async function build(context: SceneContext, { patterns, clearings, lie, rivers: loading }: Begun): Promise<Layer[]> {
  const { engine, world } = context, cells = readCells(world), depth = depthPicture(cells), view = new Sight();
  let room: ReturnType<typeof keepRoom> | null = null, seen = -1;
  const sight = (frame: Frame) => {
    if (seen !== engine.stats.frames) { view.look(frame); lie.update(frame); room?.update(frame); seen = engine.stats.frames; }
    return view;
  };
  const stage: Stage = { engine, world, cells, patterns: patterns.texture, depth, lie, sight };
  const courses = await loading, rivers = createRivers(world, courses);
  rivers.prepare();
  const layers = [createSea(stage), createTiles(stage), createRelief(stage), createPlants(stage), rivers];
  void engine.prepare(layers).then(() => { engine.isCoarse = false; engine.invalidate(); });
  await Promise.all([patterns.ready, lie.ready, clearings.ready, engine.prepare(layers, true)]);
  clearings.draw({ rivers: courses });
  room = keepRoom(context, clearings);
  let timer = 0;
  // Close up, rivers have more bends. They are cut in quiet moments, so the first zoom towards them does not wait.
  const prepare = () => { if (rivers.prepare()) timer = window.setTimeout(prepare, 400); };
  const stops = [
    engine.on("ready", () => { timer = window.setTimeout(prepare, 3000); }),
    () => clearTimeout(timer),
    () => room!.stop(),
  ];

  const sea = layers[0]!, free = sea.dispose.bind(sea);
  sea.dispose = () => {
    free();
    for (const stop of stops) stop();
    for (const thing of [patterns, depth, lie, clearings, cells.large.texture, cells.small.texture]) thing.dispose();
  };
  return layers;
}

export type { Plate, TilesLayer } from "./tiles";
