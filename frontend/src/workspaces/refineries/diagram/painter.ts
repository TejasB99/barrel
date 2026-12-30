import { isStill } from "@/app/prefs";
import { BOX, pathOf, type Drawing, type Leap } from "./layout";

/** What moves in the drawing, as lists of numbers under a name. Between two runs every number runs from its old value to its new one. */
export type Numbers = Map<string, number[]>;
/** Volumes of a pipe in pixels: in the usual run and now. */
export interface Widths { usual: number; now: number }
/** Loads of a unit as shares of its capacity: now, in the usual run, and the part that can run at all. */
export interface Load { now: number; usual: number; open: number }

/** The numbers of one drawing. The first two of a pipe are always its widths, so that a pipe that comes or goes can grow or shrink. */
export function numbersOf(d: Drawing, widths: (id: string) => Widths, load: (id: string) => Load | null): Numbers {
  const out: Numbers = new Map(), w = (id: string) => { const { usual, now } = widths(id); return [usual, now]; };
  for (const r of d.routes) out.set(`pipe/${r.id}`, [...w(r.id), ...r.leaps.flatMap((l) => [l.x0, l.x1, l.from, l.to, l.turn])]);
  for (const l of d.links) out.set(`link/${l.id}`, [...w(l.id), l.x, l.y0, l.y1]);
  for (const i of d.inlets) out.set(`inlet/${i.id}`, [...w(i.id), i.x, i.y]);
  out.set("feed/CRUDE>CDU", [...w("CRUDE>CDU"), d.feed.x0, d.feed.x1, d.feed.y]);
  for (const b of d.boxes) { const l = load(b.id); out.set(`box/${b.id}`, [b.x, b.y, b.width, b.height, l?.now ?? 0, l?.usual ?? 0, l?.open ?? 1]); }
  for (const c of d.cuts) out.set(`cut/${c.id}`, [c.x, c.y]);
  return out;
}

const isPipe = (key: string) => !key.startsWith("box/") && !key.startsWith("cut/");
/** A pipe that is not there yet starts where it will be, with no width. */
const flat = (values: number[]) => [0, 0, ...values.slice(2)];

/** One step between two drawings. */
export function between(from: Numbers, to: Numbers, share: number): Numbers {
  const out: Numbers = new Map();
  for (const key of new Set([...from.keys(), ...to.keys()])) {
    const a = from.get(key), b = to.get(key), start = a ?? (isPipe(key) ? flat(b!) : b!), end = b ?? (isPipe(key) ? flat(a!) : a!);
    // Another number of columns means another pipe, which nothing can lead over to.
    out.set(key, start.length === end.length ? start.map((v, i) => v + (end[i]! - v) * share) : end);
  }
  return out;
}

const TIME = 170, INLET = 13, n = (v: number) => v.toFixed(1);

/** Draws the numbers into the picture and moves them. React draws every element once and never touches these attributes. */
export class Painter {
  private shown: Numbers = new Map();
  private from: Numbers = new Map();
  private goal: Numbers = new Map();
  private started = 0;
  private request = 0;
  private readonly found = new Map<string, Element | null>();
  private readonly written = new WeakMap<Element, Record<string, string>>();
  private parts = new WeakMap<Element, Map<string, Element>>();

  constructor(private readonly root: SVGSVGElement) {}

  show(goal: Numbers, instantly: boolean): void {
    cancelAnimationFrame(this.request);
    this.goal = goal;
    // Another plant has other units, and their bars are new elements.
    this.parts = new WeakMap();
    if (instantly || isStill() || !this.shown.size) { this.shown = goal; this.draw(true); return; }
    // The last position is the start, so a slider that keeps moving never makes the picture jump.
    this.from = this.shown;
    this.started = performance.now();
    this.request = requestAnimationFrame(this.step);
  }

  stop(): void { cancelAnimationFrame(this.request); }

  private readonly step = (time: number) => {
    const t = Math.min(1, Math.max(0, (time - this.started) / TIME)), done = t >= 1;
    this.shown = done ? this.goal : between(this.from, this.goal, 1 - (1 - t) ** 3);
    this.draw(done);
    if (!done) this.request = requestAnimationFrame(this.step);
  };

  private find(key: string): Element | null {
    let e = this.found.get(key);
    if (e === undefined) this.found.set(key, (e = this.root.querySelector(`[data-key="${key}"]`)));
    return e;
  }

  /** Write an attribute only when it changes: most of a picture stays as it is. */
  private set(e: Element | null | undefined, name: string, value: string): void {
    if (!e) return;
    const known = this.written.get(e) ?? {};
    if (known[name] === value) return;
    known[name] = value;
    this.written.set(e, known);
    e.setAttribute(name, value);
  }

  private pipe(key: string, d: string, usual: number, now: number): void {
    const g = this.find(key);
    if (!g) return;
    const wide = Math.max(usual, now), [casing, ghost, more, body, hit] = [...g.children], least = (v: number) => (v > 0.01 ? Math.max(v, 0.75) : 0);
    this.set(g, "visibility", wide > 0.01 ? "visible" : "hidden");
    if (wide <= 0.01) return;
    for (const e of [casing, ghost, more, body, hit]) this.set(e, "d", d);
    this.set(casing, "stroke-width", n(wide + 2));
    this.set(ghost, "stroke-width", usual > now + 0.05 ? n(least(usual)) : "0");
    this.set(more, "stroke-width", now > usual + 0.05 ? n(least(now)) : "0");
    this.set(body, "stroke-width", n(least(Math.min(usual, now) || 0)));
    this.set(hit, "stroke-width", n(Math.max(8, wide + 2)));
  }

  private draw(done: boolean): void {
    const seen = done ? new Set<Element>() : null;
    for (const [key, v] of this.shown) {
      const e = this.find(key), kind = key.slice(0, key.indexOf("/"));
      if (e) seen?.add(e);
      if (kind === "pipe") {
        const leaps: Leap[] = [];
        for (let i = 2; i < v.length; i += 5) leaps.push({ x0: v[i]!, x1: v[i + 1]!, from: v[i + 2]!, to: v[i + 3]!, turn: v[i + 4]! });
        this.pipe(key, pathOf(leaps, Math.max(v[0]!, v[1]!)), v[0]!, v[1]!);
      } else if (kind === "link") this.pipe(key, `M${n(v[2]!)} ${n(v[3]!)}V${n(v[4]!)}`, v[0]!, v[1]!);
      else if (kind === "inlet") {
        this.pipe(key, `M${n(v[2]! - INLET)} ${n(v[3]!)}H${n(v[2]!)}`, v[0]!, v[1]!);
        const ring = e?.children[5];
        this.set(ring, "cx", n(v[2]! - INLET - 2.5));
        this.set(ring, "cy", n(v[3]!));
      } else if (kind === "feed") {
        this.pipe(key, `M${n(v[2]!)} ${n(v[4]!)}H${n(v[3]!)}`, v[0]!, v[1]!);
        this.set(this.find("feed-label"), "transform", `translate(0 ${n(v[4]! - Math.max(v[0]!, v[1]!) / 2 - 6)})`);
        this.set(this.find("feed-size"), "transform", `translate(0 ${n(v[4]! + Math.max(v[0]!, v[1]!) / 2 + 13)})`);
      } else if (kind === "cut") this.set(e, "transform", `translate(${n(v[0]!)} ${n(v[1]!)})`);
      else if (e) this.box(e, v);
    }
    // What is left of an earlier plant goes.
    if (seen) for (const e of this.root.querySelectorAll("[data-key^='pipe/'], [data-key^='link/'], [data-key^='inlet/']")) if (!seen.has(e)) this.set(e, "visibility", "hidden");
    if (seen) for (const e of this.root.querySelectorAll("[data-key^='cut/']")) this.set(e, "visibility", seen.has(e) ? "visible" : "hidden");
  }

  private box(e: Element, [x, y, width, height, now, usual, open]: number[]): void {
    let parts = this.parts.get(e);
    if (!parts) this.parts.set(e, (parts = new Map([...e.querySelectorAll("[data-part]")].map((x) => [x.getAttribute("data-part")!, x]))));
    const part = (name: string) => parts.get(name), room = width! - 14, tower = height! > BOX.height * 2, foot = height! - 7;
    this.set(e, "transform", `translate(${n(x!)} ${n(y!)})`);
    for (const name of ["frame", "ring"]) { this.set(part(name), "width", n(width!)); this.set(part(name), "height", n(height!)); }
    this.set(part("load"), "transform", `translate(7 ${n(tower || height! > BOX.height + 1 ? foot - 5 : 26)})`);
    this.set(part("switch"), "transform", `translate(${n(width! - 26)} ${n((tower || height! > BOX.height + 1 ? foot - 5 : 26) - 9)})`);
    this.set(part("track"), "width", n(room));
    this.set(part("shut"), "x", n(7 + room * open!));
    this.set(part("shut"), "width", n(room * Math.max(0, 1 - open!)));
    this.set(part("fill"), "width", n(room * Math.min(1, Math.max(0, now!))));
    this.set(part("mark"), "x", n(7 + room * Math.min(1, Math.max(0, usual!)) - 0.5));
    this.set(part("bar"), "transform", `translate(0 ${n(foot)})`);
    this.set(part("tank"), "y", n(height! + 13));
  }
}
