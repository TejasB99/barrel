import type { XY } from "../engine/geo";
import type { Corridor, Gate, Leg } from "./corridors";

/**
 * Lays ribbons side by side.
 *
 * At a gate, everything that passes forms one bundle, like the strands of a cable: imports to the left of exports, big
 * and small in a fixed order, none on top of another. Between two gates each ribbon glides from its place in the one
 * bundle to its place in the next. All distances across are measured in thousand barrels a day, the unit of the widths, so
 * a bundle stays tight at every zoom.
 */
export interface Strand {
  corridor: Corridor;
  /** Room it takes across, in thousand barrels a day. 0 while it is hidden. */
  room: number;
  /** Order among ribbons with the same way: lower lies nearer to the middle. */
  order: number;
  /** For each leg: km along it, and offset to the left of its centre line there, in turn. */
  knots: number[][];
}

/** Most gates on one leg. The graphics chip gets this many knots for each strip. */
export const KNOTS = 8;

export function arrange(strands: readonly Strand[]) {
  const gates = new Map<string, { strand: Strand; leg: number; gate: Gate }[]>();
  for (const strand of strands) {
    strand.knots = strand.corridor.legs.map(() => []);
    strand.corridor.legs.forEach((leg, number) => {
      for (const gate of leg.gates) {
        const list = gates.get(gate.name);
        if (list) list.push({ strand, leg: number, gate }); else gates.set(gate.name, [{ strand, leg: number, gate }]);
      }
    });
  }
  for (const list of gates.values()) {
    // The main ribbon of each direction lies in the middle of its pair, the lesser ones outside it.
    list.sort((a, b) => a.gate.place - b.gate.place || a.gate.heading - b.gate.heading || a.gate.heading * (a.strand.order - b.strand.order));
    let left = list.reduce((sum, { strand }) => sum + strand.room, 0) / 2;
    for (const { strand, leg, gate } of list) {
      strand.knots[leg]!.push(gate.km, gate.heading * (left - strand.room / 2));
      left -= strand.room;
    }
  }
  for (const { knots } of strands) for (const list of knots) sortPairs(list);
}

/** Put knots in the order of their distance along the leg. */
function sortPairs(list: number[]) {
  for (let i = 2; i < list.length; i += 2) {
    for (let k = i; k > 0 && list[k]! < list[k - 2]!; k -= 2) {
      [list[k - 2], list[k - 1], list[k], list[k + 1]] = [list[k]!, list[k + 1]!, list[k - 2]!, list[k - 1]!];
    }
  }
}

/** Offset to the left of the centre line at a distance along the leg. The vertex shader has the same steps. */
export function offsetAt(knots: readonly number[], km: number): number {
  if (!knots.length) return 0;
  if (km <= knots[0]!) return knots[1]!;
  for (let i = 2; i < knots.length; i += 2) {
    if (km > knots[i]!) continue;
    const t = (km - knots[i - 2]!) / Math.max(knots[i]! - knots[i - 2]!, 1e-6), eased = t * t * (3 - 2 * t);
    return knots[i - 1]! + (knots[i + 1]! - knots[i - 1]!) * eased;
  }
  return knots.at(-1)!;
}

export interface Place {
  x: number;
  y: number;
  /** Direction of travel in radians, anticlockwise from east. */
  angle: number;
}

/** A place on a leg, `aside` km to the left of its centre line. */
export function placeAt({ points, along, length }: Leg, km: number, aside = 0): Place {
  const at = Math.min(Math.max(km, 0), length), n = points.length;
  // The points lie at equal steps, so the piece is known at once.
  let i = Math.min(n - 2, Math.floor((at / length) * (n - 1)));
  while (i > 0 && along[i]! > at) i--;
  while (i < n - 2 && along[i + 1]! < at) i++;
  const a = points[i]!, b = points[i + 1]!, t = (at - along[i]!) / Math.max(along[i + 1]! - along[i]!, 1e-9);
  const [ax, ay] = headingAt(points, i), [bx, by] = headingAt(points, i + 1), dx = ax + (bx - ax) * t, dy = ay + (by - ay) * t, long = Math.hypot(dx, dy) || 1;
  return { x: a[0] + (b[0] - a[0]) * t - (dy / long) * aside, y: a[1] + (b[1] - a[1]) * t + (dx / long) * aside, angle: Math.atan2(dy, dx) };
}

/** Direction of travel at a point of a line, as a unit vector. */
export function headingAt(points: readonly XY[], i: number): XY {
  const a = points[Math.max(i - 1, 0)]!, b = points[Math.min(i + 1, points.length - 1)]!, dx = b[0] - a[0], dy = b[1] - a[1], long = Math.hypot(dx, dy) || 1;
  return [dx / long, dy / long];
}
