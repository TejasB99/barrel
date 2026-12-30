import type { XY } from "./geo";
import type { MapEngine } from "./engine";

const CLICK_PIXELS = 4;

/** Mouse, touch, pen, wheel and keyboard control. Returns a function that removes it. */
export function bindGestures(engine: MapEngine): () => void {
  const { canvas, camera } = engine;
  const fingers = new Map<number, XY>();
  let start: XY = [0, 0], moved = false, turning = false, trail: { at: XY; time: number }[] = [];
  const stop = new AbortController();
  const on = <K extends keyof HTMLElementEventMap>(type: K, run: (e: HTMLElementEventMap[K]) => void, passive = true) =>
    canvas.addEventListener(type, run, { signal: stop.signal, passive });
  const at = (e: MouseEvent): XY => {
    const box = canvas.getBoundingClientRect();
    return [e.clientX - box.left, e.clientY - box.top];
  };
  const pair = () => {
    const [a, b] = [...fingers.values()] as [XY, XY];
    return { middle: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] as XY, gap: Math.hypot(b[0] - a[0], b[1] - a[1]), angle: Math.atan2(b[1] - a[1], b[0] - a[0]) };
  };

  on("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId, at(e));
    if (fingers.size > 1) return;
    start = at(e);
    moved = false;
    turning = e.button === 2 || e.ctrlKey;
    trail = [{ at: start, time: e.timeStamp }];
    camera.release(0, 0);
  });

  on("pointermove", (e) => {
    const now = at(e), before = fingers.get(e.pointerId);
    if (!before) return engine.hoverAt(now);
    if (fingers.size === 2) {
      const a = pair();
      fingers.set(e.pointerId, now);
      const b = pair();
      camera.panBy(a.middle, b.middle);
      camera.zoomBy(b.gap / Math.max(a.gap, 1), ...b.middle);
      camera.turnBy(((a.angle - b.angle) * 180) / Math.PI, 0);
      moved = true;
    } else {
      if (!moved && Math.hypot(now[0] - start[0], now[1] - start[1]) < CLICK_PIXELS) return;
      if (!moved) engine.hoverAt(null);
      moved = true;
      canvas.style.cursor = "grabbing";
      if (turning) camera.turnBy((now[0] - before[0]) * 0.3, (before[1] - now[1]) * 0.25);
      else camera.panBy(before, now);
      fingers.set(e.pointerId, now);
      trail = [...trail.slice(-4), { at: now, time: e.timeStamp }];
    }
    engine.invalidate();
  });

  const lift = (e: PointerEvent) => {
    if (!fingers.delete(e.pointerId) || fingers.size) return;
    canvas.style.cursor = "";
    if (!moved) {
      if (e.type === "pointerup" && e.button === 0) engine.clickAt(at(e));
      return;
    }
    const first = trail[0], last = trail.at(-1);
    if (turning || !first || !last || e.timeStamp - last.time > 60 || last.time <= first.time || engine.reducedMotion) return;
    const a = camera.groundAt(...first.at), b = camera.groundAt(...last.at), seconds = (last.time - first.time) / 1000;
    if (a && b) camera.release((a[0] - b[0]) / seconds, (a[1] - b[1]) / seconds);
    engine.invalidate();
  };
  on("pointerup", lift);
  on("pointercancel", lift);
  on("pointerleave", () => engine.hoverAt(null));
  on("contextmenu", (e) => e.preventDefault(), false);

  on("wheel", (e) => {
    e.preventDefault();
    const pixels = e.deltaY * (e.deltaMode === 1 ? 18 : e.deltaMode === 2 ? 400 : 1);
    camera.zoomBy(Math.exp(-Math.max(-400, Math.min(400, pixels)) * (e.ctrlKey ? 0.01 : 0.0018)), ...at(e));
    engine.invalidate();
  }, false);

  on("dblclick", (e) => {
    camera.zoomBy(e.shiftKey ? 0.5 : 2, ...at(e));
    engine.invalidate();
  });

  on("keydown", (e) => {
    if (e.altKey || e.metaKey || e.ctrlKey) return;
    const step = 90;
    const keys: Record<string, () => void> = {
      ArrowLeft: () => (e.shiftKey ? camera.turnBy(-12, 0) : camera.nudge(-step, 0)),
      ArrowRight: () => (e.shiftKey ? camera.turnBy(12, 0) : camera.nudge(step, 0)),
      ArrowUp: () => (e.shiftKey ? camera.turnBy(0, 6) : camera.nudge(0, -step)),
      ArrowDown: () => (e.shiftKey ? camera.turnBy(0, -6) : camera.nudge(0, step)),
      "+": () => camera.zoomBy(1.5), "=": () => camera.zoomBy(1.5), "-": () => camera.zoomBy(1 / 1.5),
      Home: () => engine.flyTo(camera.home()),
    };
    const run = keys[e.key];
    if (!run) return;
    e.preventDefault();
    e.stopPropagation();
    run();
    engine.invalidate();
  }, false);

  return () => stop.abort();
}
