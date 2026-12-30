import type { LayerFactory } from "../scene";
import { RefineryLayer } from "./layer";

export const createRefineries: LayerFactory = (context) => [new RefineryLayer(context)];

/** For the stage: the plants of a centre that the reader clicked, and the box to fly to. */
export { centreOf, isCentre, type CentreInfo } from "./centres";
