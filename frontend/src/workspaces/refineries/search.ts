import { get } from "@/api/client";
import type { SearchItem, SearchSource } from "@/app/search";
import { useApp } from "@/app/store";

const show = (params: Record<string, string>) => () => useApp.getState().open("refineries", { params });
/** Views that a trader looks for by what they do or hold. */
const VIEWS: SearchItem[] = [
  { id: "process", label: "Refinery process model", hint: "what a plant makes, unit by unit", words: "FCC cat cracker coker hydrocracker reformer alkylation crude vacuum unit outage utilization run cut yield flow diagram", run: show({ tab: "process" }) },
  { id: "economics", label: "Refinery margin", hint: "product worth to cash margin", words: "gross product worth GPW crack spread refining economics operating cost sensitivity break-even crude", run: show({ tab: "economics" }) },
  { id: "crudes", label: "Worth of a crude to a refinery", hint: "gravity and sulfur", words: "crude quality API sour sweet heavy light WTI Mars WCS margin by crude", run: show({ tab: "economics", more: "crudes" }) },
  { id: "types", label: "Simple, cracking and coking plants compared", hint: "margin and yields", words: "topping hydroskimming complexity complex refinery type", run: show({ tab: "economics", more: "types" }) },
  { id: "calibration", label: "Accuracy of the refinery model", hint: "misses against EIA", words: "calibration validation error test yields", run: show({ tab: "calibration" }) },
];

/** Every refinery of EIA's list, and the views that are about all of them. A plant opens in the panel at the right, on any screen. */
export default {
  group: "Refineries",
  load: async () => {
    const { refineries } = await get("/api/refineries");
    return [...refineries.map((r): SearchItem => ({ id: r.id, label: r.name, hint: `${r.site}, ${r.state}`, words: `${r.operator} ${r.parent} refinery PADD ${r.padd.slice(1)}`, run: () => useApp.getState().selectRefinery(r.id) })), ...VIEWS];
  },
} satisfies SearchSource;
