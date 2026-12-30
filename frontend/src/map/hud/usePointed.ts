import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import type { MapEngine } from "../engine/engine";
import type { XY } from "../engine/geo";
import type { Hit } from "../engine/types";

/** Facts about a thing open almost at once. A region is everywhere, so its facts wait until the pointer rests. */
const THING_MS = 80, REGION_MS = 520, READ_REGION_MS = 160;
/** Pixels that the hand may move before the facts of a region close again. */
const RESTLESS = 26;

export interface Pointed { hit: Hit; /** The list points at it, not the hand. */ byList: boolean }

/**
 * What the reader points at, once it is time to show facts. With `readsRegions` the regions are the picture itself, so
 * their facts open quickly and follow the pointer.
 */
export function usePointed(engine: MapEngine | null, frame: RefObject<HTMLElement | null>, readsRegions: boolean) {
  const [shown, setShown] = useState<Pointed | null>(null), pointer = useRef<XY | null>(null), timer = useRef(0);

  useEffect(() => {
    const el = frame.current;
    if (!engine || !el) return;
    let under: Hit | null = null, start: XY | null = null, isOpen = false;
    const close = () => { clearTimeout(timer.current); isOpen = false; setShown((old) => (old && !old.byList ? null : old)); };
    const wait = () => {
      clearTimeout(timer.current);
      const hit = under;
      if (!hit) return;
      const ms = hit.kind !== "region" ? THING_MS : readsRegions ? READ_REGION_MS : REGION_MS;
      timer.current = window.setTimeout(() => { isOpen = true; start = pointer.current; setShown({ hit, byList: false }); }, ms);
    };
    const stop = engine.on("hover", (hit) => {
      // The place in a hit is where the pointer first met the thing, and only a new thing sends a new hit.
      under = hit;
      if (!hit) return close();
      // From one region or legal area to the next the facts change without a gap.
      if (isOpen && (hit.kind === "area" || (hit.kind === "region" && readsRegions))) return setShown({ hit, byList: false });
      close();
      wait();
    });
    const move = (e: PointerEvent) => {
      const box = el.getBoundingClientRect(), at: XY = [e.clientX - box.left, e.clientY - box.top];
      pointer.current = at;
      if (under?.kind !== "region" || readsRegions) return;
      if (!isOpen) return wait();
      if (start && Math.hypot(at[0] - start[0], at[1] - start[1]) > RESTLESS) { close(); wait(); }
    };
    el.addEventListener("pointermove", move);
    return () => { stop(); el.removeEventListener("pointermove", move); close(); };
  }, [engine, frame, readsRegions]);

  const point = useCallback((hit: Hit | null) => { clearTimeout(timer.current); setShown(hit && { hit, byList: true }); }, []);
  return { shown, pointer, point };
}
