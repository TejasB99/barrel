import { get } from "@/api/client";
import type { SearchItem, SearchSource } from "@/app/search";
import { useApp } from "@/app/store";

/** Groups of the map's own search in the order of the list, each with a word for what it holds. A pipeline has that word in its name. The refineries screen finds the plants. */
const GROUPS: Record<string, string> = { States: "state", "Cities and markets": "city", Pipelines: "", Waterways: "waterway", Ports: "port", Terminals: "terminal" };

/** Places on the map. A choice opens the map and flies there. */
export default {
  group: "On the map",
  load: async () => {
    // These modules bring the code of the map along, so they wait until somebody searches.
    const [{ knownPlaces, loadPlaces }, { useErrand }, { regions }] = await Promise.all([import("@/map/hud/places"), import("@/map/hud/errand"), get("/api/meta")]);
    const all = [...knownPlaces(regions, null), ...(await loadPlaces())];
    return Object.entries(GROUPS).flatMap(([group, word]) => all.filter((p) => p.group === group).map((place): SearchItem => ({
      id: place.value, label: place.label, words: place.words, hint: group === "States" ? word : place.kind === "hub" ? place.hint : [word, place.hint].filter(Boolean).join(", "),
      run: () => { useErrand.setState({ place }); useApp.getState().open("map"); },
    })));
  },
} satisfies SearchSource;
