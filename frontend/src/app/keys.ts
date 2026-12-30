import { useEffect, useRef } from "react";
import { create } from "zustand";

/** One keyboard shortcut. The help sheet lists whatever is registered at the moment, so it is always true. */
export interface Shortcut {
  /** `KeyboardEvent.key`, for example "[" or "f". */
  key: string;
  label: string;
  run: () => void;
}

interface KeyState {
  shortcuts: Shortcut[];
  /** G was pressed and the next letter chooses a workspace. */
  going: boolean;
}

export const useKeys = create<KeyState>()(() => ({ shortcuts: [], going: false }));

/** Register a shortcut while a component is on screen. If two share a key, the newest one wins. */
export function useShortcut(key: string, label: string, run: () => void, enabled = true): void {
  const latest = useRef(run);
  useEffect(() => { latest.current = run; });
  useEffect(() => {
    if (!enabled) return;
    const entry: Shortcut = { key, label, run: () => latest.current() };
    useKeys.setState((s) => ({ shortcuts: [...s.shortcuts, entry] }));
    return () => useKeys.setState((s) => ({ shortcuts: s.shortcuts.filter((x) => x !== entry) }));
  }, [key, label, enabled]);
}

const escapes: { run: () => void }[] = [];
/** Close something with Esc. The most recently opened thing closes first. */
export function useEscape(active: boolean, run: () => void): void {
  const latest = useRef(run);
  useEffect(() => { latest.current = run; });
  useEffect(() => {
    if (!active) return;
    const entry = { run: () => latest.current() };
    escapes.push(entry);
    return () => { escapes.splice(escapes.indexOf(entry), 1); };
  }, [active]);
}

const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || (target.matches("input, textarea, select") && !target.matches("[type=range], [type=checkbox], [type=radio]")));

/** Space already means something on these: it presses the control that has the focus. */
const presses = (target: EventTarget | null) => target instanceof HTMLElement && target.closest("button, a, summary, [role=button], [role=option], [role=tab], [role=menuitem], [type=checkbox], [type=radio]") !== null;

/** Listen for shortcuts on the whole page. `go` receives the letter pressed after G and says whether it meant anything. */
export function connectKeys(go: (letter: string) => boolean): () => void {
  let timer = 0;
  const stopGoing = () => { clearTimeout(timer); if (useKeys.getState().going) useKeys.setState({ going: false }); };
  const down = (e: KeyboardEvent) => {
    if (e.defaultPrevented) return;
    if (e.key === "Escape") {
      stopGoing();
      const top = escapes.at(-1);
      if (top) { e.preventDefault(); top.run(); }
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey || typing(e.target) || (e.key === " " && presses(e.target))) return;
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (useKeys.getState().going) {
      stopGoing();
      if (go(key)) e.preventDefault();
      return;
    }
    if (key === "g") {
      useKeys.setState({ going: true });
      timer = window.setTimeout(stopGoing, 2000);
      return;
    }
    const hit = useKeys.getState().shortcuts.findLast((s) => s.key === key);
    if (hit) { e.preventDefault(); hit.run(); }
  };
  addEventListener("keydown", down);
  addEventListener("pointerdown", stopGoing);
  return () => { removeEventListener("keydown", down); removeEventListener("pointerdown", stopGoing); clearTimeout(timer); };
}
