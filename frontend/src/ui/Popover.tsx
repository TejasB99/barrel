import { useEffect, useLayoutEffect, useRef, type CSSProperties, type FocusEvent, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { useEscape } from "@/app/keys";
import { place, type Placement } from "./place";
import { cx } from "./cx";
import s from "./float.module.css";

interface PopoverProps extends Placement {
  anchor: RefObject<HTMLElement | null>;
  onClose: () => void;
  /** Give a label when the content is more than a list of options: it becomes a small dialog and takes the focus. */
  label?: string;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}

/** A box anchored to a control. Render it only while it is open. It closes on Esc, on a click outside, when the keyboard leaves it and when its anchor scrolls away. */
export function Popover({ anchor, onClose, label, className, style, children, side, align, gap }: PopoverProps) {
  const box = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });

  useLayoutEffect(() => {
    const el = box.current, target = anchor.current;
    if (!el || !target) return;
    const put = () => place(el, target, { side, align, gap });
    put();
    const watch = new ResizeObserver(put);
    watch.observe(el);
    addEventListener("resize", put);
    return () => { watch.disconnect(); removeEventListener("resize", put); };
  }, [anchor, side, align, gap]);

  useEffect(() => {
    const down = (e: PointerEvent) => {
      const target = e.target as Node;
      if (!box.current?.contains(target) && !anchor.current?.contains(target)) close.current();
    };
    const scroll = (e: Event) => { if (anchor.current && (e.target as Node).contains?.(anchor.current)) close.current(); };
    document.addEventListener("pointerdown", down, true);
    document.addEventListener("scroll", scroll, true);
    // A calendar inside has chosen its own place already: the date in force, from which the arrow keys go on.
    if (label && !box.current?.contains(document.activeElement)) box.current?.focus();
    return () => { document.removeEventListener("pointerdown", down, true); document.removeEventListener("scroll", scroll, true); };
  }, [anchor, label]);

  const leave = () => { onClose(); anchor.current?.focus(); };
  // The Tab key can walk out of the box. It would then stay open over a page that the reader is already using. A box that opens from inside this one does not count.
  const out = (e: FocusEvent) => { const to = e.relatedTarget; if (to && !to.closest("[data-pop]") && !anchor.current?.contains(to)) onClose(); };
  useEscape(true, leave);
  return createPortal(
    <div ref={box} data-pop className={cx(s.pop, className)} style={style} {...(label ? { role: "dialog", "aria-label": label, tabIndex: -1, onBlur: out } : {})}>{children}</div>,
    anchor.current?.closest("dialog") ?? document.body,
  );
}
