import { SignLayer } from "../conditions/layer";
import type { LayerFactory } from "../scene";
import { hubSigns } from "./model";

/** Market hubs with their public spot prices. */
export const createHubs: LayerFactory = (context) => [new SignLayer(context, "hubs", "hub", ["hubs"], (inputs) => { const now = inputs.get("hubs"); return now ? hubSigns(now) : []; })];
