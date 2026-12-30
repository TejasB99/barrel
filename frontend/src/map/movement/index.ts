import type { LayerFactory } from "../scene";
import type { LabelCanvas } from "../engine/labels";
import { createCarpet } from "./carpet";
import { RibbonLayer, type Sea } from "./layer";
import { Movements } from "./model";
import { exitLabels, flowLabels } from "./names";
import { namesAbove } from "./sight";
import { TankerLayer } from "./tankers";

/** Product and crude on the move: between regions, over the borders and over the sea. */
export const createMovement: LayerFactory = ({ engine, world, inputs }) => {
  const carpet = createCarpet(world), movements = new Movements(engine, inputs);
  let users = 0;
  const sea: Sea = {
    movements, carpet,
    names: (frame) => namesAbove(engine.labels as LabelCanvas | null, frame, carpet), again: () => engine.invalidate(),
    release: () => {
      if (--users) return;
      movements.dispose();
      carpet.texture.dispose();
    },
  };
  const layers = [new RibbonLayer("flows", sea, flowLabels), new RibbonLayer("trade", sea, exitLabels), new TankerLayer(sea)];
  users = layers.length;
  return layers;
};

export { FEWER } from "./layer";
export type { TankerLayer } from "./tankers";
export { legend, SHIPS, WIDTH, type LegendWidth } from "./width";
