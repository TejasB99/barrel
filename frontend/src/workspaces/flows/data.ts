import { useCallback, useMemo, useRef } from "react";
import type { ApiError, Schema } from "@/api/client";
import { useApi } from "@/api/hooks";
import { latestPeriod, useMeta, useVocab } from "@/app/meta";
import { useParam } from "@/app/params";
import { useApp } from "@/app/store";
import { inSentence } from "@/ui/format";
import { covers, ends, isDomestic, largest, touches, type Network } from "./facts";

export type Corridor = Schema<"FlowCorridor">;
export type Trade = Schema<"FlowTrade">;
export type Dependency = Schema<"FlowDependency">;
export type View = "region" | "us" | "map";
export type Tab = "regions" | "dependence" | "trade";

/** What is on screen and what is chosen. Every panel gets the same one, so a corridor chosen in one is chosen in all of them. */
export interface Flows {
  product: string;
  region: string;
  at: string | null;
  /** All movements and trade of the month, by trade region. */
  net: Network | undefined;
  /** `net` still describes the last product or month. */
  stale: boolean;
  error: ApiError | null;
  retry: () => void;
  view: View;
  show: (view: View) => void;
  /** The corridor on screen: the reader's choice, or the largest one of the region. Null while the network loads. */
  corridor: string | null;
  /** False while the largest corridor of a new product or month is not known yet. */
  settled: boolean;
  /** The corridors of the network that it stands for. */
  chosen: ReadonlySet<string>;
  /**
   * Choose a corridor, and with `home` the region to show it from. The diagram changes to the whole country if the
   * corridor is not part of the region's. With `list`, the panel below that lists the corridor comes forward.
   */
  pick: (corridor: string, how?: { home?: string; list?: boolean }) => void;
  /** Go back to the largest corridor. */
  clear: () => void;
}

const NONE: ReadonlySet<string> = new Set();

export function useFlows(): Flows {
  const product = useApp((a) => a.product), region = useApp((a) => a.region), date = useApp((a) => a.at), set = useApp((a) => a.set), last = useLatestMonth();
  // Any date after the last report asks for that report. So a step through the months ahead, in forecast mode, loads nothing again.
  const at = date && last && date >= last ? null : date;
  const query = useApi("/api/flows/network", { product, at }), net = query.data, stale = query.isPlaceholderData;
  const [own, setOwn] = useParam("corridor", ""), [view, setView] = useParam<View>("view", "region"), [, setTab] = useParam<Tab>("tab", "regions");
  const everywhere = view !== "region", asked = ends(own) && (everywhere || touches(own, region)) ? own : null;

  // Until the new network is here, the largest corridor is that of the old one, which stays on screen with it.
  const held = useRef<string | null>(null), first = useMemo(() => (net ? largest(net.edges, region) : null), [net, region]);
  if (!stale) held.current = first;
  const corridor = asked ?? held.current, chosen = useMemo(() => (corridor ? covers(corridor, net) : NONE), [corridor, net]);

  const pick = useCallback((id: string, { home = region, list }: { home?: string; list?: boolean } = {}) => {
    if (home !== region) set({ region: home });
    setOwn(id);
    if (!everywhere && !touches(id, home)) setView("us");
    if (list) setTab(isDomestic(id) ? "regions" : "trade");
  }, [everywhere, region, set, setOwn, setView, setTab]);
  const show = useCallback((next: View) => { if (next === "region" && own && !touches(own, region)) setOwn(null); setView(next); }, [own, region, setOwn, setView]);
  const clear = useCallback(() => setOwn(null), [setOwn]);
  return { product, region, at, net, stale, error: query.error, retry: () => void query.refetch(), view, show, corridor, settled: !!asked || !stale, chosen, pick, clear };
}

/** The last month that EIA has published. */
const useLatestMonth = () => latestPeriod(useMeta().data, "M");

/**
 * What a click on a month in a chart does. The latest month needs no date, so that the screen moves on with the next report. In
 * forecast mode no date means the running month, so there the latest report keeps its own.
 */
export function usePickMonth(): (month: string) => void {
  const set = useApp((a) => a.set), last = useLatestMonth(), isAhead = useApp((a) => a.mode === "forecast");
  return useCallback((month: string) => set({ at: month === last && !isAhead ? null : month }), [set, last, isAhead]);
}

/** Short names for titles and tables: "East Coast", "United States", "Distillate". */
export function useNames() {
  const vocab = useVocab();
  return useMemo(() => ({
    region: (id: string) => { const r = vocab.region(id); return !r ? id : r.id === "US" ? r.name : r.short; },
    product: (id: string) => vocab.product(id)?.short ?? id,
  }), [vocab]);
}

/** A product in the middle of a sentence. Abbreviations keep their capitals. */
export const inText = (name: string) => (/^[A-Z]{2}/.test(name) ? name : inSentence(name));

/** The name of one end of a corridor: a region, a trade region or a country. */
export const placeName = (id: string, net: Network | undefined, names: ReturnType<typeof useNames>) =>
  names.region(id) !== id ? names.region(id) : net?.nodes.find((n) => n.id === id)?.name ?? net?.edges.flatMap((e) => e.members).find((m) => m.id === id)?.name ?? id.replace(/^TR:/, "");
