import { get } from "@/api/client";
import type { SearchItem, SearchSource } from "@/app/search";
import { useApp } from "@/app/store";

const open = (params: Record<string, string>, scenario?: string) => () => useApp.getState().open("scenarios", { params, ...(scenario && { scenario }) });
/** Views that a trader looks for by what they do. */
const VIEWS: SearchItem[] = [
  { id: "reverse", label: "Reverse stress test", hint: "how much could a region lose", words: "solve breaking point days of supply cover loss absorb import rate replacement", run: open({ view: "reverse" }) },
  { id: "compare", label: "Compare scenarios", hint: "side by side", words: "difference two outages", run: open({ view: "compare" }) },
];

/** Every ready-made and saved scenario, so that the search box can open it from any screen. */
export default {
  group: "Scenarios",
  load: async () => {
    const [{ templates }, { items }] = await Promise.all([get("/api/scenario/templates"), get("/api/scenario/saved")]);
    return [
      ...templates.flatMap((t) => (t.available ? (t.compare ? t.scenarios : t.scenarios.slice(0, 1)).map((x, i): SearchItem => ({ id: i ? `${t.id}:${i + 1}` : t.id, label: t.compare ? x.name : t.name, words: `${t.name} ${t.about} what if`, run: open({}, i ? `${t.id}:${i + 1}` : t.id) })) : [])),
      ...items.map((x): SearchItem => ({ id: x.id, label: x.name, hint: "saved", words: x.shocks.join(" "), run: open({}, x.id) })),
      ...VIEWS,
    ];
  },
} satisfies SearchSource;
