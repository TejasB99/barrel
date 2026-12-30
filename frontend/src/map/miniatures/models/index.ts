import { skyline } from "../../refineries/skyline";
import { stockGroup } from "../../storage/model";
import type { Kit } from "../kit";
import { field } from "./field";
import { marine } from "./marine";
import { process } from "./process";
import { storage } from "./storage";

/** One miniature. `build` runs once for each form and leaves out what a smaller picture cannot show. */
export interface Model {
  /** For people: the gallery and tooltips. */
  name: string;
  /** Half the width and half the depth of the ground it needs. */
  plot: readonly [number, number];
  /** Width in pixels from which the near form is worth drawing, for models whose detail is finer than most. */
  near?: number;
  /** Width in pixels from which its movement can be seen. Leave it out for a model that stands still. */
  moves?: number;
  /** Strength of the faint amber light on the ground all around it. */
  pool?: number;
  /** Half-width of the hull at the water, for ships: they leave a wake as strong as their `fill`. */
  sails?: number;
  build(kit: Kit): void;
}

const all = { ...process, ...storage, ...marine, ...field, stockGroup, ...skyline };
export type ModelId = keyof typeof all;
export const MODELS: Readonly<Record<ModelId, Model>> = all;
export const MODEL_IDS = Object.keys(all) as ModelId[];
