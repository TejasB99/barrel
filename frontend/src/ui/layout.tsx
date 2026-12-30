import { useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { usePrefs } from "@/app/prefs";
import { cx } from "./cx";
import { ScreenContext } from "./screen";
import s from "./layout.module.css";

/** The frame every screen shares: a title, a line that says what is on screen, controls on the right, then panels. */
export function Workspace({ title, subtitle, tools, scroll, children }: { title: string; subtitle?: ReactNode; tools?: ReactNode; scroll?: boolean; children: ReactNode }) {
  const about = useMemo(() => ({ title, subtitle }), [title, subtitle]);
  return (
    <section className={s.workspace} aria-label={title}>
      <header className={s.header}><h1>{title}</h1><div className={s.subtitle}>{subtitle}</div>{tools && <div className={s.tools}>{tools}</div>}</header>
      <ScreenContext value={about}><div className={cx(s.body, scroll && s.scroll)}>{children}</div></ScreenContext>
    </section>
  );
}

/** Panels side by side with hairlines between them. `columns` and `rows` are CSS grid tracks, such as "2fr 1fr". */
export function PanelGrid({ columns, rows, className, style, children }: { columns?: string; rows?: string; className?: string; style?: CSSProperties; children: ReactNode }) {
  return <div className={cx(s.grid, className)} style={{ gridTemplateColumns: columns, gridTemplateRows: rows, ...style }}>{children}</div>;
}

interface SplitProps {
  /** Name under which the position is remembered. */
  id: string;
  /** "row" puts the panes side by side. "column" puts one above the other. */
  direction?: "row" | "column";
  /** Share of the space the first pane starts with, or "content" to fit what is in it. */
  initial?: number | "content";
  /** With "content": the largest share the first pane starts with, so a long table leaves room for what is below it. */
  most?: number;
  /** Smallest size of each pane in pixels. */
  min?: [first: number, second: number];
  children: [ReactNode, ReactNode];
}

/** Two panes with a divider to drag. The arrow keys move it too, and a double click puts it back. */
export function SplitPane({ id, direction = "row", initial = 0.5, most, min = [160, 160], children }: SplitProps) {
  const saved = usePrefs((p) => p.splits[id]), save = usePrefs((p) => p.split);
  const box = useRef<HTMLDivElement>(null), first = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState(false);
  const row = direction === "row", share = saved ?? (initial === "content" ? undefined : initial);

  const total = () => (box.current ? (row ? box.current.clientWidth : box.current.clientHeight) : 0);
  const size = () => (first.current ? (row ? first.current.offsetWidth : first.current.offsetHeight) : 0);
  const moveTo = (px: number) => { const all = total(); if (all) save(id, Math.min(Math.max(px, min[0]), Math.max(min[0], all - min[1])) / all); };

  const drag = (e: PointerEvent<HTMLDivElement>) => {
    if (!box.current) return;
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    e.currentTarget.focus({ preventScroll: true });
    setDragging(true);
  };
  const move = (e: PointerEvent) => {
    if (!dragging || !box.current) return;
    const edge = box.current.getBoundingClientRect();
    moveTo(row ? e.clientX - edge.left : e.clientY - edge.top);
  };
  const key = (e: KeyboardEvent) => {
    const step = { ArrowLeft: row ? -16 : 0, ArrowRight: row ? 16 : 0, ArrowUp: row ? 0 : -16, ArrowDown: row ? 0 : 16 }[e.key];
    if (step) { e.preventDefault(); moveTo(size() + step); }
    else if (e.key === "Home") { e.preventDefault(); save(id, null); }
  };
  const rest = min[1] + 1;                             // the second pane at its smallest, and the line between the two
  const basis: CSSProperties = share === undefined
    ? { flex: "0 1 auto", [row ? "maxWidth" : "maxHeight"]: most ? `min(${most * 100}%, 100% - ${rest}px)` : `calc(100% - ${rest}px)` }
    : { flex: `0 0 ${share * 100}%`, [row ? "minWidth" : "minHeight"]: min[0], [row ? "maxWidth" : "maxHeight"]: `calc(100% - ${rest}px)` };
  return (
    <div ref={box} className={cx(s.split, row ? s.row : s.column)} data-panes="">
      <div ref={first} className={s.pane} style={basis}>{children[0]}</div>
      <div className={s.divider} role="separator" tabIndex={0} aria-orientation={row ? "vertical" : "horizontal"} aria-label="Resize panels" aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={Math.round((share ?? 0.5) * 100)} data-dragging={dragging} onPointerDown={drag} onPointerMove={move} onPointerUp={() => setDragging(false)}
        onLostPointerCapture={() => setDragging(false)} onDoubleClick={() => save(id, null)} onKeyDown={key} />
      <div className={s.pane} style={{ [row ? "minWidth" : "minHeight"]: min[1] }}>{children[1]}</div>
    </div>
  );
}
