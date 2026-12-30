import { Group } from "three";
import type { LayerFactory } from "../scene";
import type { World } from "../engine/world";
import { LineSet, type Line, type LineStyle } from "../engine/lines";
import { PRIORITY } from "../engine/labels";
import type { XY } from "../engine/geo";
import type { Card, Frame, Hit, Label, Layer, Listed } from "../engine/types";
import type { Inputs, SourcingRoute } from "../inputs";
import { FLOW } from "../palette";
import { pathOf, type Path } from "./lanes";

/** Several options may take one path, such as a US ship and a foreign ship between the same two ports. They share a line. */
interface Lane { id: string; path: Path; routes: SourcingRoute[]; best: SourcingRoute; isLit: boolean }

/** Cheapest first, then the others with a price, those that wait for one, and those that cannot do the job. */
const ORDER: SourcingRoute["state"][] = ["next", "ranked", "open", "closed"];
const QUIET = "#93a4ae";
const LOOKS: Record<SourcingRoute["state"], Pick<LineStyle, "color" | "width" | "opacity" | "evidence" | "glow">> = {
  next: { color: FLOW.product, width: 3.4, opacity: 1, evidence: "estimated", glow: 3 },
  ranked: { color: FLOW.product, width: 2, opacity: 0.72, evidence: "estimated", glow: 0 },
  open: { color: QUIET, width: 2, opacity: 0.8, evidence: "illustrative", glow: 0 },
  closed: { color: QUIET, width: 1.5, opacity: 0.4, evidence: "illustrative", glow: 0 },
};
/** Pixels: the dot at a port or town, and the larger one at the market. */
const DOT = 7, MARKET = 11, REACH = 8;
/** A line this short is a round dot, because lines have round ends. In km. */
const POINT = 0.05;

/**
 * The trips that could bring the next barrel to one market. Long dashes: the option has a price, and the cheapest is the
 * widest. Dots: it waits for a price, or it cannot do the job. No source reports these trips, because none has sailed.
 */
class RouteLayer implements Layer {
  readonly id = "sourcing";
  readonly object = new Group();
  private lines: LineSet | null = null;
  private lanes: Lane[] = [];
  private routes: readonly SourcingRoute[] = [];

  constructor(private readonly world: World, private readonly inputs: Inputs) {
    inputs.on("routes", (routes) => this.set(routes ?? []));
    inputs.on("pointed", () => this.style());
  }

  update(frame: Frame): boolean {
    this.object.visible = this.lanes.length > 0;
    return this.lines?.update(frame, frame.shown(this.id)) ?? false;
  }

  labels(frame: Frame): readonly Label[] {
    if (!this.lanes.length || frame.shown(this.id) < 0.5) return [];
    const { to } = this.lanes[0]!.best, end = this.lanes[0]!.path.legs.at(-1)!.at(-1)!, taken = new Set<string>();
    const market: Label = { id: `market ${to.id}`, kind: "asset", text: to.name, detail: "destination", x: end[0], y: end[1], priority: PRIORITY.selected, covers: [MARKET, MARKET, MARKET], strong: true };
    return [market, ...this.lanes.flatMap((lane, i): Label[] => {
      const { from, note, state } = lane.best;
      // What cannot do the job keeps its thin line, and its name only while the reader points at it or chose it.
      if (state === "closed" && !lane.isLit) return [];
      const at = this.spotOf(lane, frame);
      // Two paths may leave one port. Its name stands there once, with the better option.
      if (!at || (taken.has(from.id) && !lane.path.isFar)) return [];
      taken.add(from.id);
      const side = lane.path.isFar ? 4 : DOT;
      return [{ id: `trip ${lane.id}`, kind: "asset", text: from.name, detail: note, x: at[0], y: at[1], covers: [side, side, side], priority: (lane.isLit ? PRIORITY.selected : PRIORITY.asset + 90) - i, strong: lane.isLit }];
    })];
  }

  pick(px: number, py: number, frame: Frame): Hit | null {
    const hit = frame.shown(this.id) > 0.3 ? this.lines?.pick(px, py, frame, REACH) : null, own = hit && this.lanes.find((lane) => hit.id.startsWith(`${lane.id}|`));
    if (!hit || !own) return null;
    // Trips share the busy straits. There the better option answers.
    const near = this.lanes.find(({ path }) => path.legs.some((leg) => leg.some(([x, y]) => Math.hypot(x - hit.x, y - hit.y) < 8))) ?? own;
    return { kind: "flow", layer: this.id, id: near.best.id, x: hit.x, y: hit.y, distance: hit.distance + 3 };
  }

  card({ id }: Pick<Hit, "id">): Card | null {
    const lane = this.lanes.find(({ routes }) => routes.some((r) => r.id === id));
    if (!lane) return null;
    const { best: { from, to }, routes, path } = lane, isPriced = routes.some(({ state }) => state === "next" || state === "ranked");
    return {
      title: `${from.name} to ${to.name}`, evidence: isPriced ? "estimated" : "illustrative", rows: routes.map(({ name, value, detail }) => ({ name, value, detail })),
      note: path.isFar ? "The path is illustrative. It starts beyond the map." : "The path is illustrative.",
    };
  }

  list(frame: Frame): readonly Listed[] {
    return this.lanes.flatMap((lane, i) => {
      const at = this.spotOf(lane, frame), { id, from, to, note } = lane.best;
      return at ? [{ hit: { kind: "flow" as const, layer: this.id, id, x: at[0], y: at[1], distance: 0 }, name: `${from.name} to ${to.name}`, size: note, weight: 1e9 - i }] : [];
    });
  }

  dispose() { this.lines?.dispose(); }

  private set(routes: readonly SourcingRoute[]) {
    this.routes = routes;
    const lanes = new Map<string, Lane>();
    for (const route of [...routes].sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state))) {
      const id = `${route.from.id}>${route.to.id} ${route.way} ${route.by ?? ""}`, lane = lanes.get(id);
      if (lane) lane.routes.push(route);
      else lanes.set(id, { id, path: pathOf(route.from, route.to, route.way, route.by), routes: [route], best: route, isLit: false });
    }
    const next = [...lanes.values()], isSame = next.length === this.lanes.length && next.every((lane, i) => lane.path === this.lanes[i]!.path);
    this.lanes = next;
    if (!isSame) {
      this.lines?.dispose();
      this.object.clear();
      this.lines = next.length ? new LineSet(this.drawn(), { world: this.world, order: 2, bias: 6 }) : null;
      if (this.lines) this.object.add(this.lines.object);
    }
    this.style();
  }

  /** The best option comes last, so it lies on top of the others. */
  private drawn(): Line[] {
    const dot = ([x, y]: XY): XY[] => [[x, y], [x + POINT, y]], look = { color: QUIET, width: 1 };
    const market = this.lanes[0]!.path.legs.at(-1)!.at(-1)!;
    return [...this.lanes].reverse().flatMap(({ id, path }): Line[] => [
      ...path.legs.map((points, i) => ({ id: `${id}|${i}`, points, ...look })),
      ...(path.isFar ? [] : [{ id: `${id}|from`, points: dot(path.legs[0]![0]!), ...look }]),
    ]).concat({ id: "market", points: dot(market), color: "#e6e9eb", width: MARKET, casing: 2 });
  }

  private style() {
    const pointed = this.inputs.get("pointed"), isLit = (route: SourcingRoute) => route.isChosen || (pointed?.kind === "flow" && pointed.id === route.id), any = this.routes.some(isLit);
    for (const lane of this.lanes) {
      lane.isLit = lane.routes.some(isLit);
      const look = LOOKS[lane.best.state], { legs, isFar } = lane.path, quiet = any && !lane.isLit ? 0.55 : 1;
      const style: Partial<LineStyle> = {
        ...look, width: look.width + (lane.isLit ? 1.4 : 0), opacity: lane.isLit ? 1 : look.opacity! * quiet, casing: 1.5, glow: lane.isLit ? 5 : look.glow,
        // Light runs towards the market, and only on the option that counts now.
        flow: lane.isLit || (!any && lane.best.state === "next") ? 16 : 0,
      };
      legs.forEach((_, i) => this.lines?.style(`${lane.id}|${i}`, { ...style, fade: [isFar && i === 0 ? 70 : i > 0 ? 40 : 0, i < legs.length - 1 ? 40 : 0] }));
      this.lines?.style(`${lane.id}|from`, { color: look.color, width: DOT, opacity: style.opacity, casing: 1.5 });
    }
  }

  /** Where the name of an origin stands: at its place, or for a port beyond the map where its lane comes into the picture. */
  private spotOf({ path }: Lane, { camera }: Frame): XY | null {
    const { left, right, top, bottom } = camera.padding, inside = ([x, y]: XY, edge: number) => {
      const at = camera.screenOf(x, y, 0);
      return at.depth > 0 && at.x > left + edge && at.x < camera.width - right - edge && at.y > top + edge && at.y < camera.height - bottom - edge;
    };
    const start = path.legs[0]![0]!;
    if (!path.isFar) return inside(start, 0) ? start : null;
    return path.legs[0]!.find((p) => inside(p, 26)) ?? null;
  }
}

/** The routes of the Marginal Barrel. Without routes in the inputs this layer draws nothing. */
export const createSourcing: LayerFactory = ({ world, inputs }) => [new RouteLayer(world, inputs)];
