import { useLayoutEffect, useRef, type ReactNode, type RefObject } from "react";
import { groupKm, unitKm } from "../engine/detail";
import type { MapEngine } from "../engine/engine";
import type { XY } from "../engine/geo";
import { shared } from "../engine/shading";
import type { Card, Hit, HitKind } from "../engine/types";
import { Facts } from "./facts";
import s from "./hud.module.css";

interface Box { left: number; right: number; top: number; bottom: number }

/** How far a miniature reaches from its foot, as shares of the plant of 300,000 b/d: to each side, up and down. */
const REACH: Partial<Record<HitKind, readonly [number, number, number]>> = {
  refinery: [0.6, 0.8, 0.45], port: [0.35, 0.3, 0.3], terminal: [0.35, 0.3, 0.3], rail: [0.3, 0.25, 0.25], platform: [0.25, 0.4, 0.2], plant: [0.3, 0.35, 0.25], basin: [0.25, 0.3, 0.2],
  event: [0.2, 0.25, 0.2], weather: [0.2, 0.2, 0.2], hub: [0.2, 0.2, 0.2], alert: [0.7, 1.3, 0.3],
};
/** Pixels around a flat sign, and around the pointer. */
const SIGN = 12, HAND = 14;
const EDGE = 8, GAP = 10;

/** The pixels that a thing covers in the picture: a miniature (`isSolid`) or a flat sign. A line or a region has no box of its own. */
export function boxOf(engine: MapEngine, { kind, x, y }: Pick<Hit, "kind" | "x" | "y">, isSolid: boolean): Box {
  const { camera } = engine, { scale } = camera.view, land = engine.ground?.(x, y);
  const z = land ? (land.z0 + (land.z1 - land.z0) * shared.uDetail.value) * shared.uRelief.value : 0, at = camera.screenOf(x, y, z);
  let side = 0, up = 0, down = 0;
  if (kind === "storage" && isSolid) [side, up, down] = [0.45, 1.15, 0.45].map((k) => k * groupKm(scale) * scale) as [number, number, number];
  else if (REACH[kind]) [side, up, down] = isSolid ? REACH[kind].map((k) => k * unitKm(scale) * scale) as [number, number, number] : [SIGN, SIGN, SIGN];
  return { left: at.x - side, right: at.x + side, top: at.y - up, bottom: at.y + down };
}

/**
 * Place for a box of facts: right of the thing if there is room, or else left, above or below it. It also stays clear of
 * the legend, which covers `foot` pixels at the bottom, unless the box would then cover the thing itself.
 */
export function beside(thing: Box, near: number, [w, h]: XY, [width, height]: XY, foot = 0): XY {
  const inX = (x: number) => Math.max(EDGE, Math.min(x, width - w - EDGE)), middle = inX((thing.left + thing.right) / 2 - w / 2);
  for (const low of [height - foot, height]) {
    const y0 = Math.max(EDGE, Math.min(near - h * 0.3, low - h - EDGE)), tries: XY[] = [[thing.right + GAP, y0], [thing.left - GAP - w, y0], [middle, thing.top - GAP - h], [middle, thing.bottom + GAP]];
    const found = tries.find(([x, y]) => x >= EDGE && x + w <= width - EDGE && y >= EDGE && y + h <= low - EDGE);
    if (found) return found;
  }
  return [inX(thing.right + GAP), Math.max(EDGE, Math.min(near - h * 0.3, height - h - EDGE))];
}

/** Pixels between two points at which a line is looked at, and the room for its name, which stands just above the chosen point. */
const STRIDE = 12, NAME = 46;
/** The part of a line that is in the picture, as points on screen. */
export function onScreen(engine: MapEngine, path: readonly (readonly XY[])[]): XY[] {
  const { camera } = engine, out: XY[] = [], isIn = ([x, y]: XY) => x >= 0 && y >= 0 && x <= camera.width && y <= camera.height;
  for (const points of path) {
    let last: XY | null = null;
    for (const [x, y] of points) {
      const { x: px, y: py, depth } = camera.screenOf(x, y, camera.groundZ), at: XY = [px, py];
      if (depth <= 0) { last = null; continue; }
      // A long straight piece may cross the picture with both its ends outside. Far outside, it is not worth the steps.
      const steps = last ? Math.min(400, Math.ceil(Math.hypot(px - last[0], py - last[1]) / STRIDE)) : 1;
      for (let i = 1; i <= steps; i++) { const t = i / steps, p: XY = last ? [last[0] + (px - last[0]) * t, last[1] + (py - last[1]) * t] : at; if (isIn(p)) out.push(p); }
      last = at;
    }
  }
  return out;
}

/**
 * Place for the facts about a line, which runs on past the point that the reader chose. Of eight places round that point it
 * takes the one that hides least of the line. The place in use (`now`) stays until another one is clearly better. Those that
 * also leave the name of the line in view come first.
 */
export function besideLine(line: readonly XY[], [x, y]: XY, [w, h]: XY, [width, height]: XY, foot = 0, now = -1): { place: number; at: XY } {
  const inX = (v: number) => Math.max(EDGE, Math.min(v, width - w - EDGE)), inY = (v: number) => Math.max(EDGE, Math.min(v, height - foot - h - EDGE));
  const [right, left, above, below] = [x + GAP, x - GAP - w, y - NAME - h, y + GAP], beside = y - h * 0.3, middle = x - w / 2;
  const tries: XY[] = [[right, below], [left, below], [right, above], [left, above], [middle, below], [middle, above], [right, beside], [left, beside]];
  const all = tries.map(([bx, by], place) => {
    const at: XY = [inX(bx), inY(by)], isOver = at[0] < x + GAP / 2 && at[0] + w > x - GAP / 2 && at[1] < y + GAP / 2 && at[1] + h > y - GAP / 2;
    const hidden = line.filter(([px, py]) => px > at[0] && px < at[0] + w && py > at[1] && py < at[1] + h).length;
    return { place, at, cost: hidden + (isOver ? 1000 : 0) - (place === now ? 4 : 0) };
  });
  return all.reduce((a, b) => (b.cost < a.cost ? b : a));
}

/** Keeps a box beside a thing while the map or the pointer moves. It writes to the element, so React draws nothing again. */
function useBeside(engine: MapEngine, hit: Hit, isSolid: boolean, pointer: RefObject<XY | null> | null) {
  const box = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = box.current!, frame = el.parentElement!, path = pointer ? undefined : engine.get(hit.layer)?.path?.(hit.id);
    let raf = 0, until = 0, place = -1;
    const put = () => {
      const { clientWidth: width, clientHeight: height } = frame, hand = pointer?.current, thing = boxOf(engine, hit, isSolid);
      // A list has no pointer: then the middle of the thing counts, and a thing outside the picture has no facts to show.
      const isAway = !hand && (thing.right < 0 || thing.left > width || thing.bottom < 0 || thing.top > height);
      // The hand must stay clear too. A line or a region counts only where the hand is, because its own point may be far away.
      const palm = hand && { left: hand[0] - HAND, right: hand[0] + HAND, top: hand[1] - HAND, bottom: hand[1] + HAND }, hasBox = hit.kind in REACH || hit.kind === "storage";
      const clear = !palm ? thing : !hasBox ? palm : { left: Math.min(thing.left, palm.left), right: Math.max(thing.right, palm.right), top: Math.min(thing.top, palm.top), bottom: Math.max(thing.bottom, palm.bottom) };
      const size: XY = [el.offsetWidth, el.offsetHeight], room: XY = [width, height], foot = engine.camera.padding.bottom;
      const free = path?.length ? besideLine(onScreen(engine, path), [thing.left, thing.top], size, room, foot, place) : null;
      if (free) place = free.place;
      const [x, y] = free?.at ?? beside(clear, hand ? hand[1] : (thing.top + thing.bottom) / 2, size, room, foot);
      el.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
      el.classList.toggle(s.away!, isAway);
    };
    // The map reports a move in small steps, so follow it picture by picture until it rests.
    const follow = () => { put(); raf = performance.now() < until ? requestAnimationFrame(follow) : 0; };
    const wake = () => { until = performance.now() + 250; raf ||= requestAnimationFrame(follow); };
    const move = (e: PointerEvent) => { const r = frame.getBoundingClientRect(); if (pointer) pointer.current = [e.clientX - r.left, e.clientY - r.top]; put(); };
    put();
    const watch = new ResizeObserver(put), stop = engine.on("view", wake);
    watch.observe(el);
    watch.observe(frame);
    if (pointer) frame.addEventListener("pointermove", move);
    return () => { cancelAnimationFrame(raf); watch.disconnect(); stop(); frame.removeEventListener("pointermove", move); };
  }, [engine, hit, isSolid, pointer]);
  return box;
}

interface Props {
  engine: MapEngine;
  hit: Hit;
  /** True while the map shows miniatures. */
  isSolid: boolean;
  card: Card;
}

/** Facts about what the pointer or the list is on. */
export function Tip({ engine, hit, isSolid, card, hint, pointer }: Props & { hint?: string; /** Null when the list points, and not the hand. */ pointer: RefObject<XY | null> | null }) {
  const box = useBeside(engine, hit, isSolid, pointer);
  // A tooltip that follows the pointer is noise for a screen reader. The list says its facts aloud.
  return <div ref={box} className={s.tip} {...(pointer ? { "aria-hidden": true } : { role: "status" })}><Facts card={card} hint={hint} /></div>;
}

/** The same facts, kept open beside a thing that the reader clicked. */
export function Pin({ engine, hit, isSolid, card, onClose, children }: Props & { onClose: () => void; children?: ReactNode }) {
  const box = useBeside(engine, hit, isSolid, null);
  return <div ref={box} className={s.pin} role="dialog" aria-label={card.title}><Facts card={card} onClose={onClose}>{children}</Facts></div>;
}
