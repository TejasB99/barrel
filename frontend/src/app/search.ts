import { useQueries } from "@tanstack/react-query";
import { useMemo } from "react";
import type { Option, Token } from "@/ui";
import { productColour } from "@/ui/colour";
import { useVocab } from "./meta";
import { WORKSPACES } from "./registry";
import { useApp } from "./store";

export interface SearchItem { id: string; label: string; hint?: string; words?: string; colour?: Token; run: () => void }
/** One kind of thing the search box can find. */
export interface SearchSource { group: string; load: () => Promise<SearchItem[]> }

/** A workspace adds its own items, such as places on the map, by exporting a `SearchSource` as the default of `src/workspaces/<name>/search.ts`. */
const found = import.meta.glob<{ default: SearchSource }>("../workspaces/*/search.ts", { eager: true });
const SOURCES = Object.values(found).map((m) => m.default);

/** Everything the search box can open: screens, products, regions, and whatever the workspaces add. */
export function useSearchItems(enabled: boolean): { options: Option[]; run: (value: string) => void } {
  const vocab = useVocab();
  const extra = useQueries({ queries: SOURCES.map((source) => ({ queryKey: ["search", source.group], queryFn: source.load, enabled, staleTime: Infinity })) });
  const loaded = extra.map((q) => q.data);
  return useMemo(() => {
    const { open, set, selectRegion } = useApp.getState();
    const groups: [string, SearchItem[]][] = [
      ["Screens", WORKSPACES.map((w) => ({ id: w.id, label: w.label, hint: `G ${w.key.toUpperCase()}`, words: w.about, run: () => open(w.id) }))],
      ["Products", vocab.products.map((p) => ({ id: p.id, label: p.name, words: p.short, colour: productColour(p.id), run: () => set({ product: p.id }) }))],
      ["Regions", vocab.regions.map((r) => ({ id: r.id, label: r.name, words: `${r.short} ${r.id} ${r.states.join(" ")}`, run: () => selectRegion(r.id) }))],
      ...SOURCES.map((s, i): [string, SearchItem[]] => [s.group, loaded[i] ?? []]),
    ];
    const actions = new Map<string, () => void>();
    const options = groups.flatMap(([group, items]) => items.map((item): Option => {
      const value = `${group}/${item.id}`;
      actions.set(value, item.run);
      return { value, label: item.label, group, hint: item.hint, colour: item.colour, words: item.words };
    }));
    return { options, run: (value: string) => actions.get(value)?.() };
  }, [vocab, ...loaded]);
}
