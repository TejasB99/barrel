export interface Placement { side?: "bottom" | "top" | "right"; align?: "start" | "center" | "end"; gap?: number }

/** Put a floating box beside its anchor. It flips to the other side, then slides, to stay inside the window. */
export function place(box: HTMLElement, anchor: Element, { side = "bottom", align = "start", gap = 4 }: Placement = {}): void {
  const a = anchor.getBoundingClientRect(), { offsetWidth: w, offsetHeight: h } = box, edge = 6;
  const fit = (x: number, size: number, room: number) => Math.max(edge, Math.min(x, room - size - edge));
  let left: number, top: number;
  if (side === "right") {
    left = a.right + gap + w + edge <= innerWidth ? a.right + gap : a.left - gap - w;
    top = align === "center" ? a.top + a.height / 2 - h / 2 : a.top;
  } else {
    const below = a.bottom + gap, above = a.top - gap - h, roomBelow = below + h + edge <= innerHeight, roomAbove = above >= edge;
    top = side === "bottom" ? (roomBelow || !roomAbove ? below : above) : (roomAbove || !roomBelow ? above : below);
    left = align === "start" ? a.left : align === "end" ? a.right - w : a.left + a.width / 2 - w / 2;
  }
  box.style.left = `${Math.round(fit(left, w, innerWidth))}px`;
  box.style.top = `${Math.round(fit(top, h, innerHeight))}px`;
}
