import type { Lane } from "./model";
import { shipsFor } from "./width";

/**
 * Where ships are on their lanes.
 *
 * A lane is a ring: a ship that reaches the end starts again at the beginning. So each lane keeps the number of ships its
 * volume calls for, at even distances. All ships sail at one speed. Near a port many lanes share the water, so a ship
 * that starts again leaves a little earlier or later, whichever keeps it clear of the others. That is the only variation.
 */
export interface Ship {
  lane: Lane;
  /** Counted from the far end of the lane. */
  number: number;
  /** 0 to 1, always the same for this ship: it decides its size. */
  seed: number;
  /** km from the start of the lane, through all of its legs. Below 0 the ship is still in port. */
  km: number;
  /** 0 to 1. A new ship grows, one that is no longer needed shrinks. */
  size: number;
  /** Length of the lane when the ship got its place, in km. */
  long: number;
  /** Even place in the line, and the small step from it, both without the distance sailed. */
  seat: number;
  shift: number;
  /** Distance still to make up after the number of ships on the lane changed. */
  lag: number;
  isLeaving: boolean;
}

/** Time to leave in, as km: a ship may start this much earlier or later. It is at most a tenth of a short lane. */
const WINDOW = 150;
/** Distance that ships keep on shared water when they can, and how far behind the last shared gate that still matters. */
const CLEAR = 110, BEHIND = 80;
const EASE = { size: 0.35, lag: 2.2 };

export const lengthOf = (lane: Lane) => lane.corridor.legs.reduce((sum, { length }) => sum + length, 0);

export class Convoy {
  ships: Ship[] = [];
  /** km sailed since the map opened. It stays 0 while the clock is frozen, so two pictures of one view match. */
  private sailed = 0;

  /** Give every lane its ships. Those that stay ease to their new place in the line. */
  man(lanes: readonly Lane[], perShip: number, isMoving: boolean) {
    const old = new Map<string, Ship[]>();
    for (const ship of this.ships) if (!ship.isLeaving) old.set(ship.lane.id, [...(old.get(ship.lane.id) ?? []), ship]);
    this.ships = this.ships.filter(({ isLeaving }) => isLeaving && isMoving);
    for (const lane of [...lanes].sort((a, b) => a.rank - b.rank)) {
      const count = lane.corridor.bed === "land" || lane.change ? 0 : shipsFor(lane.volume, perShip), had = old.get(lane.id) ?? [], length = lengthOf(lane);
      old.delete(lane.id);
      const isSame = had.length === count && had[0]?.long === length;
      for (let number = 0; number < count; number++) {
        const ship = had[number];
        if (ship && isSame) { ship.lane = lane; this.ships.push(ship); continue; }
        const next: Ship = {
          lane, number, seed: ship?.seed ?? seedOf(`${lane.id} ${number}`), km: 0, size: ship?.size ?? (isMoving ? 0 : 1),
          long: length, seat: length * (1 - (number + 0.5) / count) - this.sailed, shift: 0, lag: 0, isLeaving: false,
        };
        while (next.seat + this.sailed < -windowOf(length)) next.seat += length;
        this.settle(next, length);
        if (ship && isMoving) {
          const behind = ship.km - next.km;
          // Too far to make up on the way: it shrinks here and grows there.
          if (Math.abs(behind) < length / 2) Object.assign(next, { lag: behind, km: ship.km }); else next.size = 0;
        }
        this.ships.push(next);
      }
      if (isMoving && !isSame) for (const ship of had.slice(count)) this.ships.push(Object.assign(ship, { isLeaving: true }));
    }
    if (isMoving) for (const list of old.values()) for (const ship of list) this.ships.push(Object.assign(ship, { isLeaving: true }));
  }

  /** Sail on. Returns true while a ship still grows, shrinks or catches up. */
  sail(km: number, seconds: number): boolean {
    this.sailed += km;
    let isBusy = false;
    for (const ship of this.ships) {
      const length = lengthOf(ship.lane), goal = ship.isLeaving ? 0 : 1;
      if (ship.lag) ship.lag = Math.abs(ship.lag) < 0.5 ? 0 : ship.lag * Math.exp(-seconds / EASE.lag);
      ship.km = ship.seat + ship.shift + ship.lag + this.sailed;
      if (!ship.isLeaving) this.settle(ship, length);
      ship.size = goal > ship.size ? Math.min(ship.size + seconds / EASE.size, 1) : Math.max(ship.size - seconds / EASE.size, goal);
      if (ship.size !== goal || ship.lag) isBusy = true;
    }
    this.ships = this.ships.filter((ship) => !ship.isLeaving || ship.size > 0);
    return isBusy;
  }

  /** Start a ship again when it is through, and choose the moment. */
  private settle(ship: Ship, length: number) {
    const window = windowOf(length), at = () => ship.seat + ship.shift + ship.lag + this.sailed;
    const isNew = ship.km === 0 && ship.shift === 0;
    if (!isNew && at() <= length - window) return;
    while (at() > length - window) ship.seat -= length;
    // Ships that share water with this one, on the scale of its own lane.
    const others = this.ships.flatMap((other) => {
      if (other === ship || other.isLeaving) return [];
      if (other.lane === ship.lane) return [other.km];
      const shared = sharedBy(ship.lane, other.lane);
      return shared && other.km < shared.theirs + shared.wide + BEHIND ? [other.km - shared.theirs + shared.ours] : [];
    });
    const natural = (ship.seed - 0.5) * 0.4 * window, base = ship.seat + ship.lag + this.sailed;
    let best = natural, most = -Infinity;
    for (let i = 0; i <= 12; i++) {
      const shift = i === 0 ? natural : ((i - 0.5) / 12 - 0.5) * window;
      const free = Math.min(CLEAR, ...others.map((km) => Math.abs(km - base - shift))) - 0.12 * Math.abs(shift - natural);
      if (free > most) { most = free; best = shift; }
    }
    ship.shift = best;
    ship.km = base + best;
  }
}

const windowOf = (length: number) => Math.min(WINDOW, length * 0.1);

/** A number from 0 to 1 that depends on the name alone. */
export function seedOf(name: string): number {
  let h = 2166136261;
  for (let i = 0; i < name.length; i++) h = Math.imul(h ^ name.charCodeAt(i), 16777619);
  return ((h ^ (h >>> 15)) >>> 0) / 2 ** 32;
}

/** Water that two lanes share in the same direction: where it begins on each of them, and how long it is, in km. */
interface Shared { ours: number; theirs: number; wide: number }
const pairs = new Map<string, Shared | null>();

export function sharedBy(a: Lane, b: Lane): Shared | null {
  const id = `${a.corridor.key} ${a.destination}|${b.corridor.key} ${b.destination}`;
  let shared = pairs.get(id);
  if (shared === undefined) {
    const own = gatesOf(a), both = [...gatesOf(b)].filter(([name]) => own.has(name));
    const at = both.map(([name]) => own.get(name)!), theirs = both.map(([, km]) => km);
    shared = both.length ? { ours: Math.min(...at), theirs: Math.min(...theirs), wide: Math.max(...theirs) - Math.min(...theirs) } : null;
    pairs.set(id, shared);
  }
  return shared;
}

/** Gates of a lane with the direction in which it passes them, and their distance from its start. */
function gatesOf(lane: Lane): Map<string, number> {
  const gates = new Map<string, number>();
  let before = 0;
  for (const leg of lane.corridor.legs) {
    for (const { name, heading, km } of leg.gates) gates.set(`${name} ${heading}`, before + km);
    before += leg.length;
  }
  return gates;
}
