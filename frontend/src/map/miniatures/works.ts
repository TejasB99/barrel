import { Object3D } from "three";
import { appear, unitKm } from "../engine/detail";
import { shared } from "../engine/shading";
import type { Frame } from "../engine/types";
import { Batch, gapTo } from "./batch";
import type { ModelId } from "./models";
import { compose, type Part, type Place } from "./plant";
import { kindOf } from "./tables";

/** What can change later. */
export type Look = Partial<Pick<Place, "x" | "y" | "ground" | "lamps" | "alarm" | "ghost" | "highlight">>;

/**
 * Many whole plants. It owns one batch for each model that occurs in them, so a layer handles a refinery as one thing.
 *
 *   const works = new Works(refineries.map((r) => { const { x, y } = at(r); return { ...plant(r), x, y, ground: world.ground(x, y) }; }));
 *   layer.object.add(works.object);
 *   works.set(3, { highlight: 1 });            // Plant number 3, in the order given above.
 *   return works.update(frame, frame.shown("refineries"));
 */
export class Works {
  /** Add this to the layer's object. */
  readonly object = new Object3D();
  private readonly batches = new Map<ModelId, Batch>();
  private readonly plants: { place: Place; slots: { part: Part; batch: Batch; index: number }[] }[];
  private shown = 0;

  constructor(plants: readonly (Place & { parts: readonly Part[] })[]) {
    const counts = new Map<ModelId, number>();
    for (const { parts } of plants) for (const { model } of parts) counts.set(model, (counts.get(model) ?? 0) + 1);
    for (const [model, count] of counts) {
      const batch = new Batch(model, count);
      this.batches.set(model, batch);
      this.object.add(batch.object);
    }
    this.plants = plants.map(({ parts, ...place }) => ({
      place,
      slots: compose(parts, place).map(({ model, copy }, i) => {
        const batch = this.batches.get(model)!, index = batch.count;
        batch.set(index, copy);
        return { part: parts[i]!, batch, index };
      }),
    }));
  }

  /** Change one plant. What is left out stays as it is. */
  set(plant: number, { alarm, ...look }: Look): this {
    const { place, slots } = this.plants[plant]!;
    Object.assign(place, look);
    for (const { part, batch, index } of slots) batch.set(index, alarm === undefined ? look : { ...look, alarm: part.beacon ? alarm : 0 });
    return this;
  }

  /** Call before each picture and pass the answer on to the engine, as with a batch. */
  update(frame: Frame, shown = 1): boolean {
    this.shown = shown;
    let moves = false;
    for (const batch of this.batches.values()) if (batch.update(frame, shown)) moves = true;
    return moves;
  }

  /** Plant under a pixel, or -1. */
  pick(px: number, py: number, { camera, scale, detail }: Frame): number {
    const unit = unitKm(scale) / 2, relief = shared.uRelief.value;
    let best = -1, nearest = 0;
    this.plants.forEach(({ place: { x, y, ground, size, from = 0, to = 1e9 } }, i) => {
      if (this.shown * (from > 0 ? appear(scale, from) : 1) * (to < 1e8 ? 1 - appear(scale, to) : 1) < 0.5) return;
      const gap = gapTo(camera, px, py, x, y, (ground.z0 + (ground.z1 - ground.z0) * detail) * relief, size * unit * 0.9, size * unit * 0.5);
      if (gap < nearest) { nearest = gap; best = i; }
    });
    return best;
  }

  /** Top of a reported unit, such as "coking", for a callout: a place on the map and a height above the ground, all in km. */
  spot(plant: number, unit: string, scale: number): { x: number; y: number; z: number } | null {
    const { place, slots } = this.plants[plant]!, km = (unitKm(scale) / 2) * place.size, turn = place.turn ?? 0, c = Math.cos(turn) * km, s = Math.sin(turn) * km;
    const part = slots.find((slot) => slot.part.unit === unit)?.part;
    if (!part) return null;
    return { x: place.x + part.x * c - part.y * s, y: place.y + part.x * s + part.y * c, z: ((part.z ?? 0) + kindOf(part.model).height * part.size) * km };
  }

  dispose() {
    for (const batch of this.batches.values()) batch.dispose();
    this.object.clear();
  }
}
