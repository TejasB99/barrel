import { useCallback, useState } from "react";

export interface Size { width: number; height: number }

/**
 * The room inside an element, in whole pixels, never more than there is. A pane can be 1508.8 px wide, and `clientWidth`
 * then says 1509. A table drawn that wide does not fit, and gets a scroll bar.
 */
export function innerSize(element: HTMLElement): Size {
  const { clientWidth, clientHeight, offsetWidth, offsetHeight } = element, real = element.getBoundingClientRect();
  return { width: Math.max(0, clientWidth - (offsetWidth > real.width ? 1 : 0)), height: Math.max(0, clientHeight - (offsetHeight > real.height ? 1 : 0)) };
}

/** A width that comes back within this time is an echo, in milliseconds. */
const ECHO = 1000;
/**
 * Keeps two widths from taking turns for ever. A table that just fits can get a scroll bar, make room for it, need it no
 * longer, take the room back, and so on, many times a second, and nothing else on the screen has its turn. So if the wider
 * reading comes back at once while the outside of the element never moved, the answer is false and the narrower one stays.
 */
export function steady() {
  let width = 0, before = 0, outer = "", at = -Infinity;
  return (next: number, outside: string, now: number): boolean => {
    const isSame = outside === outer;
    if (isSame && next > width && next === before && now - at < ECHO) return false;
    if (next !== width || !isSame) { before = isSame ? width : 0; width = next; outer = outside; at = now; }
    return true;
  };
}

/** The inner size of an element, kept up to date. Returns zero until the element is on screen. */
export function useSize<E extends HTMLElement>(): [(element: E | null) => void | (() => void), Size] {
  const [size, setSize] = useState<Size>({ width: 0, height: 0 });
  const ref = useCallback((element: E | null) => {
    if (!element) return;
    const accepts = steady();
    const read = () => {
      const { width, height } = innerSize(element);
      if (accepts(width, `${element.offsetWidth} ${element.offsetHeight}`, performance.now())) setSize((old) => (old.width === width && old.height === height ? old : { width, height }));
    };
    read();
    const watch = new ResizeObserver(read);
    watch.observe(element);
    return () => watch.disconnect();
  }, []);
  return [ref, size];
}
