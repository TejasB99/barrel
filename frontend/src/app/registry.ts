import { lazy, type ComponentType, type LazyExoticComponent } from "react";
import { SNAPSHOT } from "@/api/snapshot";
import type { Mode } from "./store";

/** Each workspace folder exports one of these from `meta.ts`. */
export interface WorkspaceMeta {
  id: string;
  label: string;
  group: "Market" | "Assets" | "Analysis" | "Tools";
  order: number;
  /** Second key after G. */
  key: string;
  /** One sentence for the search box and the shortcut list. */
  about: string;
  /** Path data for a 16 by 16 outline icon, stroke only. */
  icon: string;
  /** Modes this workspace makes possible. The switch in the top bar offers a mode once a finished workspace supports it. */
  modes?: Mode[];
  /** The screen tells a visitor of the public site what the site is. On a computer that runs BARREL itself it does not appear. */
  onlyOnSite?: boolean;
}

export interface Workspace extends WorkspaceMeta {
  View: LazyExoticComponent<ComponentType>;
  preload: () => Promise<unknown>;
}

const metas = import.meta.glob<{ default: WorkspaceMeta }>("../workspaces/*/meta.ts", { eager: true });
const views = import.meta.glob<{ default: ComponentType }>("../workspaces/*/index.tsx");

const finished: Workspace[] = Object.entries(metas)
  .flatMap(([path, m]) => {
    const load = views[path.replace("meta.ts", "index.tsx")];
    return load && (SNAPSHOT || !m.default.onlyOnSite) ? [{ ...m.default, View: lazy(load), preload: load }] : [];
  })
  .sort((a, b) => a.order - b.order);
/** The headings of the navigation, in order. */
export const GROUPS = [...new Set(finished.map((w) => w.group))];
/** Finished workspaces only: a folder without a view does not appear in the application. Every list of screens has the order of the navigation. */
export const WORKSPACES: Workspace[] = GROUPS.flatMap((group) => finished.filter((w) => w.group === group));

/** What an address opens: the workspace that it names, or the first one if there is none of that name. */
export const knownWorkspace = (id: string) => WORKSPACES.find((w) => w.id === id) ?? WORKSPACES[0];

const BUILT_IN: Record<string, Mode[]> = { forecasts: ["forecast"], scenarios: ["scenario"] };
const possible = new Set<Mode>(["historical", ...WORKSPACES.flatMap((w) => w.modes ?? BUILT_IN[w.id] ?? [])]);
/** Modes that something on screen responds to, in the order of the switch. */
export const MODES: Mode[] = (["historical", "forecast", "scenario"] as const).filter((m) => possible.has(m));
