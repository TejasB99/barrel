import { shared } from "../engine/shading";
import type { Card, Frame, Hit, Label, Layer, Listed } from "../engine/types";
import { FLOW } from "../palette";
import { delta, month, num, shortSpan, span, withUnit } from "../../ui/format";
import type { Carpet } from "./carpet";
import { offsetAt, placeAt, type Place } from "./layout";
import type { Edge, Lane, Movements } from "./model";
import { Ribbons } from "./ribbons";
import { sightOf, type Box, type Sight } from "./sight";
import { WIDTH } from "./width";

export const UNIT = "kb/d";
export const PATH_NOTE = "Volume reported by EIA. The path is illustrative.";
const MODEL_NOTE = "Both volumes come from the scenario model. The path is illustrative.";
/** Barrels that a scenario takes away have no colour. */
const LESS = "#8b98a1";
/** The same where the map shows nothing but changes: the red of a falling figure, as in the list beside it. */
export const FEWER = "#d4605a";

export const colorOf = (product: string) => (product === "CRUDE" ? FLOW.crude : FLOW.product);

/** What the layers with ribbons and the ships share. */
export interface Sea {
  movements: Movements;
  carpet: Carpet;
  /** Where the names stand that rank above ours. */
  names?: (frame: Frame) => readonly Box[];
  /** Ask for one more picture. */
  again?: () => void;
  /** Every layer calls this when it goes. The last one takes along what they share. */
  release?: () => void;
}

/** Place of a lane on the map at a distance along one of its legs, where it lies in this picture. */
export function spotOn(lane: Lane, leg: number, km: number, frame: Frame, perKbd: number, aside = 0): Place {
  return placeAt(lane.corridor.legs[leg]!, km, ((offsetAt(lane.knots[leg]!, km) + aside * lane.width) * perKbd) / frame.scale);
}

/** Height of the ground under a ribbon. Ribbons at sea lie on the water. */
export const groundUnder = (lane: Lane, { x, y }: Place, frame: Frame, carpet: Carpet) =>
  (lane.corridor.bed === "sea" ? -1.2 : carpet.heightAt(x, y, frame.detail)) * shared.uRelief.value;

/** A map layer of ribbons: movements between regions, or imports and exports. */
export class RibbonLayer implements Layer {
  readonly object;
  private readonly ribbons: Ribbons;
  private lanes: Lane[] = [];
  private version = -1;
  private drawn = -1;
  private written: { key: string; list: Label[]; at: number } = { key: "", list: [], at: 0 };

  constructor(readonly id: "flows" | "trade", private readonly sea: Sea, private readonly write: (frame: Frame, sea: Sea, sight: Sight) => Label[]) {
    this.ribbons = new Ribbons(sea.carpet);
    this.object = this.ribbons.object;
  }

  update(frame: Frame): boolean {
    const { movements } = this.sea, isBusy = movements.step(frame);
    if (movements.version !== this.version) {
      this.version = movements.version;
      this.lanes = movements.lanes.filter(({ layer }) => layer === this.id);
      this.ribbons.set(this.lanes.flatMap(({ corridor }) => corridor.legs.map((leg) => ({ leg, isAtSea: corridor.bed === "sea" }))));
      this.drawn = -1;
    }
    if (movements.drawn !== this.drawn) {
      this.drawn = movements.drawn;
      this.style();
    }
    this.ribbons.update(frame, frame.shown(this.id), movements.perKbd, WIDTH.gap * movements.unit);
    return isBusy || this.lanes.some((lane) => lane.shown > 0 && lane.blank < 1 && isInView(lane, frame));
  }

  labels(frame: Frame): readonly Label[] {
    const { movements } = this.sea, { view, camera } = frame, { left, right, top, bottom } = camera.padding, now = performance.now(), names = this.sea.names?.(frame) ?? [];
    const key = [
      view.x, view.y, view.scale, view.bearing, view.pitch, frame.mix.hex, frame.mix.flows, camera.width, camera.height, left, right, top, bottom, movements.placed,
      ...names.flatMap(({ x0, y0, x1, y1 }) => [x0, y0, x1, y1].map(Math.round)),
    ].join();
    // Labels hold on to the ground by themselves. While the map or time moves, a new choice of places five times a second is
    // enough. The last picture of a movement comes with everything at rest, so it always gets the right places.
    const isMoving = frame.moving || movements.isMoving || Object.values(frame.mix).some((share) => share > 0 && share < 1);
    if (key !== this.written.key && !(isMoving && now - this.written.at < 200)) {
      this.written = { key, list: this.write(frame, this.sea, sightOf(key, frame, this.sea, names)), at: now };
      // The large names find their places after this. One more picture lets ours keep clear of them.
      this.sea.again?.();
    }
    return this.written.list;
  }

  pick(px: number, py: number, frame: Frame): Hit | null {
    const { movements: { perKbd }, carpet } = this.sea, { camera, scale } = frame, at = camera.groundAt(px, py);
    if (!at) return null;
    let best: Hit | null = null;
    for (const lane of this.lanes) {
      if (lane.shown < 0.3) continue;
      const wide = (lane.width * perKbd) / 2, room = (Math.abs(lane.knots.flat().reduce((m, v, i) => (i % 2 ? Math.max(m, Math.abs(v)) : m), 0)) * perKbd + wide + REACH + 60) / scale;
      lane.corridor.legs.forEach((leg, l) => {
        const [x0, y0, x1, y1] = boxOf(leg);
        if (at[0] < x0 - room || at[0] > x1 + room || at[1] < y0 - room || at[1] > y1 + room) return;
        const step = Math.max(10, 9 / scale), n = Math.max(1, Math.ceil(leg.length / step)), far = room + 1.5 * step;
        let last: { place: Place; x: number; y: number } | null = null;
        for (let i = 0; i <= n; i++) {
          // Most of a long lane is nowhere near the pointer. Its middle line tells so at once.
          const [x, y] = leg.points[Math.round((i / n) * (leg.points.length - 1))]!;
          if (Math.abs(x - at[0]) > far || Math.abs(y - at[1]) > far) { last = null; continue; }
          const place = spotOn(lane, l, (leg.length * i) / n, frame, perKbd), z = groundUnder(lane, place, frame, carpet), s = camera.screenOf(place.x, place.y, z);
          if (last) {
            const dx = s.x - last.x, dy = s.y - last.y, t = Math.min(1, Math.max(0, ((px - last.x) * dx + (py - last.y) * dy) / (dx * dx + dy * dy || 1)));
            // A ribbon never beats a plant or a ship that stands on it.
            const distance = Math.max(Math.hypot(px - last.x - dx * t, py - last.y - dy * t) - wide * camera.scaleAt(s.depth) / scale, 0) + 3;
            if (distance <= REACH + 3 && distance < (best?.distance ?? Infinity)) {
              best = { kind: "flow", layer: this.id, id: lane.edge, x: last.place.x + (place.x - last.place.x) * t, y: last.place.y + (place.y - last.place.y) * t, distance };
            }
          }
          last = { place, x: s.x, y: s.y };
        }
      });
    }
    return best;
  }

  path(id: string) { return this.lanes.filter(({ edge }) => edge === id).flatMap(({ corridor }) => corridor.legs.map(({ points }) => points)); }

  card({ id }: Pick<Hit, "id">): Card | null {
    const own = this.lanes.filter((lane) => lane.edge === id);
    const lane = own.find(({ change }) => !change) ?? own[0];
    return lane ? cardOf(lane, own, this.sea.movements) : null;
  }

  list(frame: Frame): readonly Listed[] {
    const seen = new Map<string, Listed>();
    for (const lane of this.lanes) {
      if (lane.shown < 0.5 || lane.change || seen.has(lane.edge) || !isInView(lane, frame)) continue;
      const leg = lane.corridor.legs[0]!, { x, y } = placeAt(leg, leg.length / 2), volume = lane.facts?.volume.value ?? lane.volume;
      seen.set(lane.edge, {
        hit: { kind: "flow", layer: this.id, id: lane.edge, x, y, distance: 0 }, name: titleOf(lane), size: volume === null ? "no data" : withUnit(volume, UNIT), weight: (volume ?? 0) * 1000,
      });
    }
    return [...seen.values()];
  }

  dispose() {
    this.ribbons.dispose();
    this.sea.release?.();
  }

  private style() {
    const color = colorOf(this.sea.movements.product);
    let row = 0;
    for (const lane of this.lanes) {
      const isLess = lane.change && (lane.change.scenario ?? 0) < (lane.change.base ?? 0);
      for (const knots of lane.knots) this.ribbons.style(row++, { color: isLess ? (lane.change?.isAlone ? FEWER : LESS) : color, opacity: lane.shown, width: lane.width, evidence: lane.evidence, tone: lane.tone + (2 - lane.tone) * lane.lit, blank: lane.blank, knots });
    }
  }
}

/** Pixels from the edge of a ribbon at which the pointer still finds it. */
const REACH = 6;

const boxes = new WeakMap<object, readonly [number, number, number, number]>();
function boxOf(leg: { points: readonly (readonly [number, number])[] }) {
  let box = boxes.get(leg);
  if (!box) {
    const xs = leg.points.map((p) => p[0]), ys = leg.points.map((p) => p[1]);
    boxes.set(leg, (box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]));
  }
  return box;
}

/** True when some part of the lane lies inside the view. */
export function isInView(lane: Lane, { bounds: [x0, y0, x1, y1] }: Frame): boolean {
  return lane.corridor.legs.some((leg) => {
    const box = boxOf(leg);
    if (box[0] > x1 || box[2] < x0 || box[1] > y1 || box[3] < y0) return false;
    return leg.points.some(([x, y], i) => i % 4 === 0 && x > x0 && x < x1 && y > y0 && y < y1);
  });
}

// Words

export const titleOf = ({ originName, destinationName, facts }: Lane) => `${facts?.origin_name ?? originName} to ${facts?.destination_name ?? destinationName}`;

type Way = Edge["ways"][number];
const FIGURES = [["cost", "Typical cost"], ["days", "Typical time"], ["capacity", "Published capacity"]] as const;

/** What public sources say about a trip here: cost, days and capacity, each with its class, date and source. `isOneOfMany`: the movement has several kinds of transport, so each line names its own. */
export function tripOf(way: Way, isOneOfMany: boolean): Card["rows"] {
  const by = isOneOfMany ? `, ${way.name.toLowerCase()}` : "";
  const rows: Card["rows"] = FIGURES.flatMap(([id, name]) => {
    const f = way[id];
    if (!f) return [];
    const said = [`${f.basis}${f.dated ? `, ${f.dated}` : ""}.`, f.low < f.high && `Between ${num(f.low, f.unit)} and ${num(f.high, f.unit)}.`, id === "capacity" && "For all products together.", `Source: ${f.source}.`];
    return [{ name: `${name}${by}`, value: withUnit(f.value, f.unit), detail: said.filter(Boolean).join(" ") }];
  });
  if (way.lines.length) rows.push({ name: `Pipelines on record${by}`, value: way.lines.join(", ") });
  return rows;
}

/** Facts about one movement. Every figure keeps its unit, its month and its source. */
export function cardOf(lane: Lane, all: readonly Lane[], { period, source }: Movements): Card {
  const { facts, past, corridor } = lane, change = all.find((l) => l.change)?.change, rows: Card["rows"] = [];
  const volume = facts ? facts.volume.value : lane.change ? lane.change.base : lane.volume;
  // A scenario names pairs of regions, and EIA reports each way of transport. So the ribbon of a scenario has no reported volume, only the baseline of the model.
  const isModel = !facts && !!lane.change && !lane.change.word;
  rows.push(isModel ? { name: "Baseline", value: volume === null ? "no movement" : withUnit(volume, UNIT) } : { name: "Volume", value: volume === null ? "no data" : withUnit(volume, UNIT), detail: facts?.volume.note ?? undefined });
  if (facts) {
    const { change: more, yoy, avg, years } = facts.volume;
    if (more !== null) rows.push({ name: "Change on the month", value: `${delta(more, UNIT)} ${UNIT}` });
    if (yoy !== null) rows.push({ name: "Change on the year", value: `${delta(yoy, UNIT)} ${UNIT}` });
    if (avg !== null) rows.push({ name: `${years}-year average for the month`, value: withUnit(avg, UNIT) });
    if (facts.high?.value) rows.push({ name: "Highest month in five years", value: withUnit(facts.high.value, UNIT), detail: facts.high.month ? `${month(facts.high.month)}. This is not a capacity.` : undefined });
    const top = [...facts.members].filter(({ value }) => value).sort((a, b) => (b.value ?? 0) - (a.value ?? 0)).slice(0, 4);
    if (top.length > 1) rows.push({ name: "Largest partners", value: top.map((m) => `${m.name} ${num(m.value, UNIT)}`).join(", ") });
  } else if (past) rows.push({ name: "Highest month in the history", value: withUnit(past.peak, UNIT) });
  if (change) {
    const by = (change.scenario ?? 0) - (change.base ?? 0);
    rows.push({ name: change.word ?? "With the scenario", value: change.scenario === null ? "no movement" : withUnit(change.scenario, UNIT), detail: `${delta(by, UNIT)} ${UNIT}${change.during ? ` on average, ${shortSpan(...change.during)}` : ""}. ${change.word ? "The answer of a model" : "Estimated by the scenario model"}, not observed.` });
  }
  rows.push(...(facts?.ways ?? []).flatMap((way, _, ways) => tripOf(way, ways.length > 1)));
  rows.push({ name: "Path drawn", value: corridor.basis });
  const national = lane.origin === "US" || lane.destination === "US" ? " EIA reports this trade for the whole country, not by region." : "";
  return {
    title: titleOf(lane), subtitle: lane.wayName || undefined, evidence: volume === null && change ? "estimated" : lane.evidence, note: (isModel ? MODEL_NOTE : PATH_NOTE) + national,
    rows, period: isModel ? change?.during && span(...change.during) : period ? month(period) : undefined, source: isModel ? "BARREL scenario model, from EIA data" : source || undefined, ref: facts?.volume.ref ?? undefined,
  };
}
