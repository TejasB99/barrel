import { get } from "@/api/client";
import type { SearchItem, SearchSource } from "@/app/search";
import { useApp } from "@/app/store";

const show = (params: Record<string, string>, region?: string) => () => useApp.getState().open("specs", { params, ...(region && { region }) });
/** Views that a trader looks for by what they do. */
const VIEWS: SearchItem[] = [
  { id: "blend", label: "Can this gasoline blend be delivered?", hint: "RVP, ethanol, type", words: "check compatibility specification spec rvp psi vapor pressure ethanol sulfur cbob rbob carbob legal", run: show({ show: "blend" }) },
  { id: "grades", label: "Gasoline grades that each region needs", hint: "fragmentation", words: "boutique fuel pools split seasonal summer winter rfg rbob cbob", run: show({ view: "grades" }) },
  { id: "dates", label: "Dates of the gasoline season", hint: "RVP transition", words: "summer winter transition calendar waiver turn may june september terminals stations refiners pipelines", run: show({ view: "dates" }) },
];

/** Every area with limits of its own this year, and the views beside them. */
export default {
  group: "Gasoline rules",
  load: async () => {
    const { areas } = await get("/api/specs/options");
    return [...VIEWS, ...areas.map((a): SearchItem => ({ id: a.id, label: a.label, hint: "gasoline rules", words: `${a.state_name} ${a.state} rvp vapor pressure limit rfg`, run: show({ area: a.id }, a.padd) }))];
  },
} satisfies SearchSource;
