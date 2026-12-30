import { Group } from "three";
import { SEA_Z } from "../engine/geo";
import { appear, FROM, unitKm } from "../engine/detail";
import { Symbols } from "../engine/symbols";
import type { Card, Frame, Ground, Hit, Layer } from "../engine/types";
import { Batch } from "../miniatures/batch";
import type { ModelId } from "../miniatures/models";
import { month, num, withUnit } from "../../ui/format";
import { Convoy, lengthOf, type Ship } from "./convoy";
import { spotOn, titleOf, UNIT, type Sea } from "./layer";
import type { Place } from "./layout";

/**
 * Ships on the sea lanes and barge tows on the rivers. Each stands for a fixed amount of the volume that EIA reports for
 * its lane. None is a real vessel, and their speed carries no meaning.
 */

/** Pixels a second on screen, at every zoom. */
const SPEED = 4.2;
/**
 * Pixels from the end of a lane between which a ship reaches its full size. In a port: none ever stands on the shore. At the
 * edge of the map: it goes before its lane does, or it would sail on over nothing.
 */
const PORT = [0, 30] as const, EDGE = [20, 90] as const;
const MOST = 90;

/**
 * Length of a middling ship in km. Real ships would be far too small to see, so these are marks like the tank groups: they
 * keep nearly the same size on screen, 23 pixels at the home view, and grow slowly as the reader comes closer.
 */
const shipKm = (scale: number) => (23 * (scale / 0.36) ** 0.3) / scale;
/** What sails: model, and length against `shipKm`. The seed of a ship picks one of three. */
const PRODUCT: readonly (readonly [ModelId, number])[] = [["tankerSmall", 0.86], ["tankerSmall", 1], ["tankerMedium", 1.18]];
const CRUDE: readonly (readonly [ModelId, number])[] = [["tankerMedium", 0.96], ["tankerMedium", 1.1], ["tankerLarge", 1.32]];
const TOW: readonly [ModelId, number] = ["barges", 0.8];
/** Seen from above in the flat modes: pale, with a little of the colour that they sail on. */
const HULLS = { product: "#c4e4e9", crude: "#efd2bd" };

/** Ships in one picture that share a model. */
class Squadron {
  readonly batch: Batch;
  readonly ships: Ship[] = [];
  constructor(readonly model: ModelId) { this.batch = new Batch(model, MOST); }
}

export class TankerLayer implements Layer {
  readonly id = "tankers";
  readonly object = new Group();
  private readonly convoy = new Convoy();
  private readonly squadrons = (["tankerSmall", "tankerMedium", "tankerLarge", "barges"] as const).map((model) => new Squadron(model));
  private readonly marks = new Symbols(MOST * 2, { casing: 1.5 });
  private marked: Ship[] = [];
  private manned = "";

  constructor(private readonly sea: Sea) {
    this.object.add(...this.squadrons.map(({ batch }) => batch.object), this.marks.object);
  }

  /** Thousand barrels a day that one ship stands for now. The legend and the card both say so. */
  get perShip() { return this.sea.movements.perShip; }

  update(frame: Frame): boolean {
    const { movements } = this.sea, { convoy } = this;
    movements.step(frame);
    const manned = `${movements.version} ${movements.perShip} ${movements.lanes.map(({ volume }) => volume)}`;
    if (manned !== this.manned) {
      this.manned = manned;
      convoy.man(movements.lanes, movements.perShip, frame.animate);
    }
    const isBusy = convoy.sail(frame.animate ? (SPEED * frame.dt) / frame.scale : 0, frame.dt), isCrude = movements.product === "CRUDE" || movements.product === "TOTAL";
    const shown = frame.shown(this.id), { hex } = frame.mix, tows = appear(frame.scale, FROM.largePorts);

    for (const { ships } of this.squadrons) ships.length = 0;
    this.marked = [];
    for (const ship of convoy.ships) {
      const { lane } = ship, isTow = lane.corridor.bed === "river", at = this.placeOf(ship, frame);
      if (!at) continue;
      // A dimmed lane keeps its ribbon but not its ships.
      const grow = at.grow * ship.size * smooth(0.4, 0.9, lane.shown) * smooth(0.3, 0.8, lane.tone) * (isTow ? tows : 1);
      if (grow < 0.02) continue;
      const [model, size] = isTow ? TOW : (isCrude ? CRUDE : PRODUCT)[Math.floor(ship.seed * 3) % 3]!;
      if (hex > 0) this.sail(this.squadrons.find((s) => s.model === model)!, ship, at, (size * grow * shipKm(frame.scale)) / unitKm(frame.scale), frame);
      if (hex < 1) this.mark(ship, at, size, grow, frame);
    }
    for (const { batch, ships } of this.squadrons) {
      batch.count = ships.length;
      batch.update(frame, shown * hex);
    }
    this.marks.count = this.marked.length;
    this.marks.update(frame, shown * (1 - hex));
    const isSailing = this.squadrons.some(({ ships }) => ships.length) || this.marked.length > 0;
    return isBusy || (isSailing && frame.animate);
  }

  pick(px: number, py: number, frame: Frame): Hit | null {
    for (const { batch, ships } of frame.mix.hex > 0.5 ? this.squadrons : []) {
      const ship = ships[batch.pick(px, py, frame)];
      if (ship) return this.hitOf(ship, frame);
    }
    const mark = frame.mix.hex > 0.5 ? null : this.marks.pick(px, py, frame);
    return mark && this.marked[mark.index] ? this.hitOf(this.marked[mark.index]!, frame) : null;
  }

  card({ id }: Pick<Hit, "id">): Card | null {
    const { movements } = this.sea, { ships } = this.convoy, own = ships.filter(({ lane, isLeaving }) => lane.edge === id && !isLeaving), lane = own[0]?.lane;
    if (!lane) return null;
    const isTow = lane.corridor.bed === "river", kind = isTow ? "barge tow" : "ship", amount = `${num(movements.perShip * 1000, "b/d")} b/d`, volume = lane.facts ? lane.facts.volume.value : lane.volume;
    return {
      title: titleOf(lane), subtitle: isTow ? "Barge tow" : "Tanker", evidence: "illustrative",
      note: `Illustrative. Not a real vessel. One ${kind} for each ${amount} on this lane.`,
      rows: [
        { name: "Volume on this lane", value: volume === null ? "no data" : withUnit(volume, UNIT), detail: "Reported by EIA" },
        { name: isTow ? "Barge tows drawn" : "Ships drawn", value: String(own.length) },
        { name: "Path drawn", value: lane.corridor.basis },
      ],
      period: movements.period ? month(movements.period) : undefined, source: movements.source || undefined, ref: lane.facts?.volume.ref ?? undefined,
    };
  }

  dispose() {
    for (const { batch } of this.squadrons) batch.dispose();
    this.marks.dispose();
    this.object.clear();
    this.sea.release?.();
  }

  /** Where a ship is in this picture, and how far it has grown on leaving port. Null while it is out of sight. */
  private placeOf(ship: Ship, frame: Frame): (Place & { grow: number }) | null {
    const { lane } = ship, { movements: { perKbd } } = this.sea, { scale, bounds: [x0, y0, x1, y1] } = frame, half = shipKm(scale) * 0.45;
    let { km } = ship, leg = 0;
    if (km <= 0 || km >= lengthOf(lane)) return null;
    while (km > lane.corridor.legs[leg]!.length) km -= lane.corridor.legs[leg++]!.length;
    const { length, open } = lane.corridor.legs[leg]!, grow = grownAt(km * scale, (length - km) * scale, open);
    if (grow <= 0) return null;
    // Bow and stern both lie on the lane, so a ship turns with every bend.
    const bow = spotOn(lane, leg, Math.min(km + half, length), frame, perKbd), stern = spotOn(lane, leg, Math.max(km - half, 0), frame, perKbd);
    const x = (bow.x + stern.x) / 2, y = (bow.y + stern.y) / 2;
    return x < x0 || x > x1 || y < y0 || y > y1 ? null : { x, y, angle: Math.atan2(bow.y - stern.y, bow.x - stern.x), grow };
  }

  private sail(squadron: Squadron, ship: Ship, at: Place, size: number, frame: Frame) {
    if (squadron.ships.length >= MOST) return;
    squadron.batch.set(squadron.ships.length, { x: at.x, y: at.y, ground: this.groundOf(ship, at, frame), size, turn: at.angle, fill: 0.85, lamps: 0.9 });
    squadron.ships.push(ship);
  }

  private mark(ship: Ship, at: Place, size: number, grow: number, frame: Frame) {
    const { camera } = frame, a = camera.screenOf(at.x, at.y, 0), b = camera.screenOf(at.x + Math.cos(at.angle), at.y + Math.sin(at.angle), 0);
    this.marks.set(this.marked.length, {
      shape: "hull", x: at.x, y: at.y, ground: this.groundOf(ship, at, frame), size: 11.5 * size, stretch: 0.32, turn: Math.atan2(a.y - b.y, b.x - a.x) - Math.PI / 2,
      fill: this.sea.movements.product === "CRUDE" ? HULLS.crude : HULLS.product, outline: "#0b1a21", width: 1, opacity: grow,
    });
    this.marked.push(ship);
  }

  /** A hull rides on top of its ribbon: a little higher than the ribbon's own height above the water. */
  private groundOf({ lane }: Ship, { x, y }: Place, { scale }: Frame): Ground {
    const { carpet } = this.sea, up = unitKm(scale) * 0.05, over = 1.2 / scale;
    if (lane.corridor.bed === "sea") return { z0: SEA_Z + up * 0.22 + over, z1: SEA_Z + up * 0.22 + over };
    return { z0: carpet.heightAt(x, y, 0) + up + over, z1: carpet.heightAt(x, y, 1) + up + over };
  }

  private hitOf(ship: Ship, frame: Frame): Hit | null {
    const at = this.placeOf(ship, frame);
    return at && { kind: "flow", layer: this.id, id: ship.lane.edge, x: at.x, y: at.y, distance: 0 };
  }
}

/** Size of a ship, 0 to 1, by its distance in pixels from both ends of a lane. An open end lies at the edge of the map. */
export function grownAt(start: number, end: number, open: readonly [boolean, boolean]): number {
  return Math.min(...[start, end].map((pixels, i) => { const [from, to] = open[i] ? EDGE : PORT; return smooth(from, to, pixels); }));
}

const smooth = (a: number, b: number, v: number) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
