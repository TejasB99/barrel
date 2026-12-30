import type { LayerFactory } from "../scene";
import { ScenarioLayer } from "./scenario";
import { StorageLayer } from "./storage";
import { StormLayer } from "./storms";

/** What the market does on the map: stocks as tank levels, the marks of a scenario, and storm tracks. */
export const createStorage: LayerFactory = (context) => [new StorageLayer(context), new ScenarioLayer(context), new StormLayer(context)];
