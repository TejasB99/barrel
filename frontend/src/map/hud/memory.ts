import { create } from "zustand";
import { MAP_MODES, type MapMode } from "../engine/types";

/** What this computer remembers about the map between visits. It changes how the map looks, never what it shows. */
interface Memory {
  /** The mode used last. A link that names a mode wins over it. */
  mode: MapMode;
  /** Ships, flow marks and pumpjacks move. */
  moving: boolean;
  legend: boolean;
  /** Which list stands open at the left. */
  panel: "layers" | "list" | "watch" | null;
}

const KEY = "barrel.map", FRESH: Memory = { mode: "hex", moving: true, legend: true, panel: null };

function load(): Memory {
  try {
    const { mode, moving, legend, panel } = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Memory>;
    return { mode: MAP_MODES.find((m) => m === mode) ?? FRESH.mode, moving: moving ?? FRESH.moving, legend: legend ?? FRESH.legend, panel: panel === "layers" || panel === "list" || panel === "watch" ? panel : null };
  } catch {
    return FRESH; // Storage is blocked or damaged.
  }
}

export const useMapMemory = create<Memory>()(load);

useMapMemory.subscribe(({ mode, moving, legend, panel }) => {
  try {
    localStorage.setItem(KEY, JSON.stringify({ mode, moving, legend, panel }));
  } catch { /* Storage is blocked: the choice lasts until the page closes. */ }
});
