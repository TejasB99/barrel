import { LabelCanvas } from "../engine/labels";
import type { LayerFactory } from "../scene";
import { Atlas } from "./atlas";
import { createBorders } from "./borders";
import { createFlatland } from "./flatland";
import { Marks } from "./marks";
import { MeasureLayer } from "./measure";
import { createNames } from "./names";
import { RegionPicker } from "./picking";

/** True-shape land, borders, regional shading and names. */
export const createFlat: LayerFactory = async ({ engine, world, inputs }) => {
  engine.write(new LabelCanvas(engine));
  const atlas = await Atlas.open(engine, world), marks = new Marks(), measure = new MeasureLayer(atlas), regions = new RegionPicker(atlas, marks);
  inputs.on("measure", (value) => measure.set(value));
  // A region counts as selected when the reader picked it on the map or chose it for the whole application.
  const mark = () => {
    const picked = inputs.get("selected"), pointed = inputs.get("pointed");
    // On a map of legal areas the area that the reader chose has the only outline in this colour.
    regions.select(inputs.get("areas")?.chosen ? null : picked?.kind === "region" ? picked.id : inputs.get("region"));
    regions.point(pointed?.kind === "region" ? pointed.id : null);
  };
  for (const key of ["selected", "region", "pointed", "areas"] as const) inputs.on(key, mark);
  // The picker comes first: it moves the marks that the lines of the other layers read.
  return [regions, createFlatland(atlas, marks), measure, createBorders(atlas, measure, marks), await createNames(atlas, measure)];
};
