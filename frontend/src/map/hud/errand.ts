import { create } from "zustand";
import type { Place } from "./places";

/** A place that somebody chose outside the map, for example in the search box at the top. The map goes there once, as soon as it is on screen. */
export const useErrand = create<{ place: Place | null }>()(() => ({ place: null }));
