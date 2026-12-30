import { create } from "zustand";
import { useApp } from "./store";

/** Choices kept on this computer between visits. They change how things look, never what the numbers are. */
export interface Prefs {
  /** "off" removes every transition, even if the system allows motion. */
  motion: "system" | "off";
  /** Time zone for release times. EIA works in Eastern time. */
  zone: "local" | "eastern";
  /** Remembered positions of draggable dividers, by name. */
  splits: Record<string, number>;
}

const KEY = "barrel.prefs";
const INITIAL: Prefs = { motion: "system", zone: "local", splits: {} };

function load(): Prefs & { navCollapsed?: boolean } {
  try {
    return { ...INITIAL, ...(JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Prefs>) };
  } catch {
    return INITIAL;      // storage is blocked or damaged: start from the defaults
  }
}

const saved = load();

export const usePrefs = create<Prefs & { set: (patch: Partial<Prefs>) => void; split: (id: string, size: number | null) => void }>()((set) => ({
  motion: saved.motion, zone: saved.zone, splits: saved.splits,
  set: (patch) => set(patch),
  split: (id, size) => set((s) => {
    const { [id]: _, ...rest } = s.splits;
    return { splits: size === null ? rest : { ...rest, [id]: size } };
  }),
}));

/** Start remembering choices, and apply the ones that act on the whole page. */
export function connectPrefs(): void {
  if (saved.navCollapsed) useApp.setState({ navCollapsed: true });
  const write = () => {
    const { motion, zone, splits } = usePrefs.getState();
    document.documentElement.dataset.motion = motion;
    try {
      localStorage.setItem(KEY, JSON.stringify({ motion, zone, splits, navCollapsed: useApp.getState().navCollapsed }));
    } catch { /* storage is blocked: the choice lasts until the page closes */ }
  };
  write();
  usePrefs.subscribe(write);
  useApp.subscribe((s, old) => { if (s.navCollapsed !== old.navCollapsed) write(); });
}

const query = typeof matchMedia === "undefined" ? null : matchMedia("(prefers-reduced-motion: reduce)");
/** True when nothing should move. */
export const isStill = () => usePrefs.getState().motion === "off" || (query?.matches ?? false);
