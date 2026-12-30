import type { Schema } from "@/api/client";
import { Select } from "@/ui";
import { MEASURE_IDS, MEASURES, aboutOf, missingWhy, nameOf, type MeasureId, type More } from "../measures";

/** What stands beside a name in the list: how often the figure comes, or why there is none. */
const hintOf = (id: MeasureId, why: string | null) => (why ? (id === "scenario" ? "none active" : id === "next" ? "no estimate" : id === "ahead" ? "no forecast" : "not published") : id === "scenario" ? "model" : id === "next" ? "estimate" : id === "ahead" ? "forecast" : MEASURES[id].freq === "M" ? "month" : "week");

/**
 * Which figure colours the regions. A measure that EIA does not publish for this product stays in the list and says so.
 * `only` leaves out the measures that a screen cannot show.
 */
export function MeasureSelect({ value, product, regions, more, only, onChange }: {
  value: MeasureId; product: string; regions: Schema<"RegionsResponse"> | null; more: More; only?: readonly MeasureId[]; onChange: (id: MeasureId) => void;
}) {
  const options = (only ?? MEASURE_IDS).map((id) => {
    const why = regions && missingWhy(id, regions, more);
    // A list of three needs no headings.
    return { value: id, label: nameOf(id, product), group: only ? undefined : MEASURES[id].group, hint: hintOf(id, why), disabled: !!why };
  });
  const why = regions && missingWhy(value, regions, more);
  return <span data-tip={why ? `No data. ${why}` : aboutOf(value, product)}><Select label="Measure on the map" value={value} options={options} onChange={onChange} width={206} /></span>;
}
