import { Group } from "three";
import { appear, FROM } from "../engine/detail";
import { EXTENT, project, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import { LineSet, type Line } from "../engine/lines";
import type { Card, Frame, Hit, Label, Layer, Listed } from "../engine/types";
import type { LayerFactory, SceneContext } from "../scene";
import { linesOf, load, type Feature } from "../sites/files";

/**
 * Rivers, channels and coastal lanes with the petroleum that they carried in 2023, as the Army Corps counted it: crude oil
 * and all products, both ways together, for each stretch between two junctions. A barrel counts on every stretch it passes,
 * so the figures must never be added up.
 */
interface Fields { name: string; kind: string; path: "defined" | "representative"; petroleum_mst: number; petroleum_up_mst: number; petroleum_down_mst: number; all_cargo_mst: number }

export interface Stretch { id: string; name: string; isReal: boolean; oil: number; up: number; down: number; all: number; points: XY[][]; box: [number, number, number, number] }

/** Blue-grey: brighter than the rivers of the terrain, and no colour of a product or a pipeline. */
export const WATER_INK = "#5f8fbd";
const LIT = "#a9cdf0";
/** Pixels for a million short tons a year. Below about 25 of them a line keeps the least width that still shows. */
const PIXELS = 0.045, THIN = 1.1;
export const widthOf = (oil: number) => Math.max(THIN, oil * PIXELS);
/** From this much on, a stretch shows on the map of the whole country and has its name there. */
const LARGE = 15, NAMED = 30;

const tons = (mst: number) => `${mst >= 100 ? Math.round(mst) : mst.toFixed(1)} million short tons`;

/** One entry for each stretch on the map. Puerto Rico and the open ocean lie outside it. */
export function stretchesFrom(features: readonly Feature<Fields>[]): Stretch[] {
  return features.flatMap((f, i): Stretch[] => {
    const { name, path, petroleum_mst: oil, petroleum_up_mst: up, petroleum_down_mst: down, all_cargo_mst: all } = f.properties, points = linesOf(f).map((line) => line.map((p) => project(p[0]!, p[1]!))).filter((line) => line.length > 1);
    const flat = points.flat(), xs = flat.map((p) => p[0]), ys = flat.map((p) => p[1]), box: Stretch["box"] = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    return points.length && box[0] > EXTENT.x0 && box[2] < EXTENT.x1 && box[1] > EXTENT.y0 && box[3] < EXTENT.y1 ? [{ id: `w${i}`, name, isReal: path === "defined", oil, up, down, all, points, box }] : [];
  });
}

/** The busiest stretch of each named water, the largest first. It carries the name on the map, in lists and in the search. */
export function busiest(stretches: readonly Stretch[]): Stretch[] {
  const best = new Map<string, Stretch>();
  for (const s of stretches) if (s.isReal && s.oil > (best.get(s.name)?.oil ?? 0)) best.set(s.name, s);
  return [...best.values()].sort((a, b) => b.oil - a.oil);
}

export function waterCard({ name, isReal, oil, up, down, all }: Stretch): Card {
  return {
    title: name, subtitle: "Waterway, this stretch", evidence: isReal ? "observed" : "illustrative",
    rows: [{ name: "Petroleum, both ways", value: tons(oil), detail: "Crude oil and all products" }, { name: "Upstream or inbound", value: tons(up) }, { name: "Downstream or outbound", value: tons(down) }, { name: "All cargo", value: tons(all) }],
    period: "Calendar year 2023", source: "U.S. Army Corps of Engineers, tonnage by waterway link",
    note: `${isReal ? "" : "The Corps draws this line across open water to join two places. Ships need not follow it. "}Neighbouring stretches count the same cargo again.`,
  };
}

export const loadStretches = async () => stretchesFrom((await load("waterways")) as unknown as Feature<Fields>[]);

class WaterwayLayer implements Layer {
  readonly id = "waterways";
  readonly object = new Group();
  private stretches: Stretch[] = [];
  private sets: { large: LineSet; small: LineSet } | null = null;
  private lit: LineSet | null = null;
  private hovered: string | null = null;
  private written: Label[] = [];
  private asked = false;
  private readonly stops: (() => void)[];

  constructor(private readonly context: SceneContext) {
    const { engine, inputs } = context, mark = () => this.mark();
    this.stops = [
      engine.on("hover", (hit) => { const id = hit?.layer === this.id ? hit.id : null; if (id !== this.hovered) { this.hovered = id; this.mark(); } }),
      inputs.on("pointed", mark), inputs.on("selected", mark),
    ];
  }

  private async read() {
    this.stretches = await loadStretches();
    const { world } = this.context, set = (isLarge: boolean) => new LineSet(this.stretches.filter((s) => s.oil >= LARGE === isLarge).flatMap((s) => linesFor(s, { color: WATER_INK, opacity: isLarge ? 0.85 : 0.65, casing: 1.4 })), { world, bias: 1.5 });
    this.sets = { large: set(true), small: set(false) };
    this.object.add(this.sets.small.object, this.sets.large.object);
    this.written = busiest(this.stretches).filter(({ oil }) => oil >= NAMED).map(({ name, oil, points }, i): Label => {
      const line = points[0]!, [x, y] = line[line.length >> 1]!;
      return { id: `water ${name}`, kind: "note", text: name, detail: `${tons(oil).replace(" short", "")}, 2023`, x, y, lift: 9, priority: PRIORITY.minor + 90 - i, from: FROM.stateNames };
    });
    this.mark();
  }

  /** The stretch that the reader points at, and all others of the same name a little brighter than usual. */
  private mark() {
    if (!this.sets) return;
    const { inputs, world, engine } = this.context, ids = [this.hovered, ...(["pointed", "selected"] as const).map((key) => { const it = inputs.get(key); return it?.kind === "waterway" ? it.id : null; })];
    this.lit?.dispose();
    this.lit?.object.removeFromParent();
    const lit = this.stretches.filter(({ id }) => ids.includes(id));
    this.lit = lit.length ? new LineSet(lit.flatMap((s) => linesFor(s, { color: LIT, casing: 2, glow: 5 }, 1)), { world, order: 2, bias: 5 }) : null;
    if (this.lit) this.object.add(this.lit.object);
    engine.invalidate();
  }

  update(frame: Frame): boolean {
    if (!this.asked) {
      this.asked = true;
      this.read().catch((e) => { console.error(e); this.asked = false; });
    }
    if (!this.sets) return false;
    const shown = frame.shown(this.id);
    this.sets.large.update(frame, shown);
    this.sets.small.update(frame, shown * appear(frame.scale, FROM.smallRivers));
    this.lit?.update(frame, shown);
    return false;
  }

  labels() { return this.written; }

  pick(px: number, py: number, frame: Frame): Hit | null {
    const a = this.sets?.large.pick(px, py, frame, 5), b = this.sets?.small.pick(px, py, frame, 4), hit = a && (!b || a.distance <= b.distance) ? a : b;
    // Ports, docks and ships stand on the water, so they answer first.
    return hit ? { kind: "waterway", layer: this.id, id: hit.id.split("#")[0]!, x: hit.x, y: hit.y, distance: hit.distance + 3.5 } : null;
  }

  path(id: string) { return this.find(id)?.points ?? []; }

  card({ id }: Pick<Hit, "id">): Card | null { const found = this.find(id); return found ? waterCard(found) : null; }

  list({ bounds: [x0, y0, x1, y1], scale }: Frame): readonly Listed[] {
    return busiest(this.stretches.filter(({ box, oil }) => box[0] < x1 && box[2] > x0 && box[1] < y1 && box[3] > y0 && (oil >= LARGE || scale >= FROM.smallRivers))).map((s) => {
      const line = s.points[0]!, [x, y] = line[line.length >> 1]!;
      return { hit: { kind: "waterway", layer: this.id, id: s.id, x, y, distance: 0 }, name: s.name, size: tons(s.oil).replace(" short", ""), weight: s.oil };
    });
  }

  dispose() {
    this.stops.forEach((stop) => stop());
    for (const set of [this.sets?.large, this.sets?.small, this.lit]) set?.dispose();
    this.object.clear();
  }

  private find(id: string) { return this.stretches.find((s) => s.id === id); }
}

/** A line that only joins two places across open water has the dots of everything illustrative. */
const linesFor = ({ id, points, oil, isReal }: Stretch, look: Pick<Line, "color" | "opacity" | "casing" | "glow">, more = 0): Line[] =>
  points.map((line, i) => ({ id: `${id}#${i}`, points: line, width: widthOf(oil) + more, evidence: isReal ? "observed" : "illustrative", ...look }));

/** Waterways that carry petroleum. */
export const createWaterways: LayerFactory = (context) => [new WaterwayLayer(context)];
