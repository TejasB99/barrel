import { cloneElement, useEffect, useLayoutEffect, useRef, useState, type HTMLAttributes, type ReactElement } from "react";
import { createPortal } from "react-dom";
import { place } from "./place";
import s from "./float.module.css";

/**
 * A short explanation on hover or keyboard focus.
 *
 * Any element can also carry `data-tip="…"`. One listener on the page serves them all, so a
 * table with thousands of cells pays nothing for its tooltips. `data-tip-cut` shows only when the
 * element had to shorten its text.
 */
export function Tooltip({ text, children }: { text?: string; children: ReactElement<HTMLAttributes<HTMLElement>> }) {
  return text ? cloneElement(children, { "data-tip": text } as HTMLAttributes<HTMLElement>) : children;
}

export function TooltipHost() {
  const [shown, setShown] = useState<{ text: string; target: Element } | null>(null);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let timer = 0;
    let target: Element | null = null;
    const hide = () => { clearTimeout(timer); target = null; setShown(null); };
    const consider = (e: Event, wait: number) => {
      let next = (e.target as Element | null)?.closest?.("[data-tip],[data-tip-cut]") ?? null;
      // Text that fits needs no tooltip, but the element around it may have one.
      if (next && !next.hasAttribute("data-tip") && next.scrollWidth <= next.clientWidth) next = next.parentElement?.closest("[data-tip]") ?? null;
      if (next === target) return;
      hide();
      if (!next) return;
      target = next;
      timer = window.setTimeout(() => {
        const text = next.getAttribute("data-tip") ?? next.getAttribute("data-tip-cut");
        if (text && next.isConnected) setShown({ text, target: next });
      }, wait);
    };
    const over = (e: Event) => consider(e, 350);
    const focus = (e: Event) => { if ((e.target as Element).matches?.(":focus-visible")) consider(e, 0); };
    document.addEventListener("pointerover", over);
    document.addEventListener("focusin", focus);
    for (const type of ["pointerdown", "focusout", "keydown"]) document.addEventListener(type, hide);
    document.addEventListener("scroll", hide, true);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("pointerover", over);
      document.removeEventListener("focusin", focus);
      for (const type of ["pointerdown", "focusout", "keydown"]) document.removeEventListener(type, hide);
      document.removeEventListener("scroll", hide, true);
    };
  }, []);

  useLayoutEffect(() => { if (shown && box.current) place(box.current, shown.target, { side: "bottom", align: "center", gap: 6 }); }, [shown]);
  if (!shown) return null;
  // A modal dialog hides everything outside it, so the tooltip has to live inside.
  return createPortal(<div ref={box} role="tooltip" className={s.tip}>{shown.text}</div>, shown.target.closest("dialog") ?? document.body);
}
