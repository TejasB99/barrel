import { create } from "zustand";
import type { DataClass } from "@/ui/figures";

export type Mode = "historical" | "forecast" | "scenario";
export type Freq = "M" | "W";

/** A number worked out in the browser, with the figures it came from. Each input opens its own lineage. */
export interface Calculation {
  title: string;
  value: number | null;
  /** The result in words, where it is not a number: "passed". */
  text?: string;
  unit: string;
  /** Show the value with its sign. */
  change?: boolean;
  /** How it was worked out, in words. Leave it out if the figure can only say where it is. */
  formula?: string;
  /** `ref` is a reference from the API, or a function that describes an input which was itself worked out. */
  inputs: { label: string; value: number | null; unit: string; ref?: string | (() => Calculation) | null }[];
  note?: string;
  /** Who worked it out, if not this screen: "BARREL's server calculates this from the figures below." */
  basis?: string;
  /** Leave out for a figure worked out from others. An assumption is SCENARIO, and a figure copied from a document is REPORTED. */
  data_class?: DataClass;
  /** Public documents behind the figure. */
  sources?: { publisher: string; title: string; url?: string | null; date?: string | null }[];
}

/** What the right-hand panel shows. */
export type Context =
  | { kind: "region" } | { kind: "refinery"; id: string } | { kind: "lineage"; ref: string } | { kind: "calculation"; calculation: Calculation } | null;

/** State shared by every screen. All of it lives in the address bar, so any view can be bookmarked. */
export interface Shared {
  workspace: string;
  product: string;
  region: string;
  freq: Freq;
  /** Observation date on screen. Null means the latest period. */
  at: string | null;
  /** Show only what was published by this date. Null means now. */
  asOf: string | null;
  mode: Mode;
  refinery: string | null;
  scenario: string | null;
  /** Settings that belong to the open workspace, such as its selected row. Read and write them with `useParam`. */
  params: Record<string, string>;
}

interface AppState extends Shared {
  context: Context;
  navCollapsed: boolean;
  layersOpen: boolean;
  /** Region under the pointer in any chart, table or map. */
  hoverRegion: string | null;
  set: (patch: Partial<Shared>) => void;
  open: (workspace: string, patch?: Partial<Shared>) => void;
  selectRegion: (region: string) => void;
  selectRefinery: (id: string | null) => void;
  /** Open the lineage panel for a reference from the API. */
  explain: (ref: string) => void;
  /** Open the lineage panel for a number worked out in the browser. */
  explainCalculation: (calculation: Calculation) => void;
  closeContext: () => void;
  hover: (region: string | null) => void;
  toggleNav: () => void;
  toggleLayers: () => void;
}

export const DEFAULTS: Shared = {
  workspace: "overview", product: "DISTILLATE", region: "P1", freq: "M", at: null, asOf: null, mode: "historical", refinery: null, scenario: null, params: {},
};

export const useApp = create<AppState>()((set) => ({
  ...DEFAULTS,
  context: null,
  navCollapsed: false,
  layersOpen: true,
  hoverRegion: null,
  set: (patch) => set(patch),
  open: (workspace, patch) => set((s) => ({ workspace, ...(workspace === s.workspace ? {} : { params: {} }), ...patch })),
  selectRegion: (region) => set({ region, context: { kind: "region" } }),
  selectRefinery: (id) => set({ refinery: id, context: id ? { kind: "refinery", id } : null }),
  explain: (ref) => set({ context: { kind: "lineage", ref } }),
  explainCalculation: (calculation) => set({ context: { kind: "calculation", calculation } }),
  closeContext: () => set({ context: null, refinery: null }),
  hover: (hoverRegion) => set({ hoverRegion }),
  toggleNav: () => set((s) => ({ navCollapsed: !s.navCollapsed })),
  toggleLayers: () => set((s) => ({ layersOpen: !s.layersOpen })),
}));
