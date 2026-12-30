import { APART, CLOSE, MARGIN, ROOM } from "../engine/labels";

/**
 * Where the texts beside the tanks stand. Nothing here knows a camera or a tank, only boxes on the screen in pixels.
 */

export interface Room { x0: number; y0: number; x1: number; y1: number }
export type Side = "left" | "right";

export interface Text {
  /** The side of its tank that was chosen by eye. */
  usual: Side;
  /** Its box on one side of the tank, so many pixels above the usual height. Null where it cannot stand. */
  boxAt(side: Side, up: number): Room | null;
}

export interface Seat {
  side: Side;
  up: number;
  /** False when no place is free. The text then stands at its usual one and gives way to all others. */
  isFree: boolean;
}

type Space = Readonly<typeof ROOM>;
/** The label board asks for these spaces, or it leaves a text out. One pixel more here, because it measures the tanks a little differently. */
const more = ({ x, y }: Space): Space => ({ x: x + 1, y: y + 1 });
export const EDGE = MARGIN;
/** Round a tank, and between two texts: the wide space first, and the close one where a text would else have no place. */
const TANK = more(ROOM), SPACES = [more(APART), more(CLOSE)];
/** Pixels by which a text may stand higher or lower, best first. It crosses to the other side before it leaves its tank by more than a row. */
const both = (...steps: number[]) => steps.flatMap((step) => [step, -step]), STEPS = [[0, ...both(3, 6, 9, 12)], both(15, 18, 21, 24, 27)];

const meets = (a: Room, b: Room, { x, y }: Space) => a.x0 < b.x1 + x && a.x1 > b.x0 - x && a.y0 < b.y1 + y && a.y1 > b.y0 - y;
const isInside = (a: Room, b: Room) => a.x0 > b.x0 && a.x1 < b.x1 && a.y0 > b.y0 && a.y1 < b.y1;

interface Place { side: Side; up: number; box: Room }
interface Open { i: number; free: Place[] }

/** Steps of one search. A full map is solved in one step for each text. */
const PATIENCE = 60;

/**
 * Places for all of these texts together, or null when there are none. The text with the fewest free places chooses first,
 * and a choice that leaves another text without any is taken back.
 */
function together(open: readonly Open[], space: Space, budget: { steps: number }): Map<number, Place> | null {
  if (!open.length) return new Map();
  const [first, ...others] = [...open].sort((a, b) => a.free.length - b.free.length) as [Open, ...Open[]];
  for (const place of first.free) {
    if (budget.steps-- <= 0) return null;
    const rest = others.map(({ i, free }) => ({ i, free: free.filter(({ box }) => !meets(box, place.box, space)) }));
    const found = rest.every(({ free }) => free.length) && together(rest, space, budget);
    if (found) return found.set(first.i, place);
  }
  return null;
}

/**
 * A place for every text where it runs neither into a tank or another text nor off the map. `tanks` holds the tank of each
 * text in the same order, and `kept` the texts of others that need their room. Where not all find one, the text with the
 * fewest free places does without.
 */
export function seatsFor(texts: readonly Text[], tanks: readonly Room[], map: Room, kept: readonly Room[] = []): Seat[] {
  const all = texts.map(({ usual, boxAt }, i): Open => {
    const sides: Side[] = [usual, usual === "left" ? "right" : "left"], places = STEPS.flatMap((steps) => sides.flatMap((side) => steps.flatMap((up): Place[] => { const box = boxAt(side, up); return box ? [{ side, up, box }] : []; })));
    return { i, free: places.filter(({ box }) => isInside(box, map) && !tanks.some((tank, k) => k !== i && meets(box, tank, TANK))) };
  });
  let best = new Map<number, Place>();
  for (const space of SPACES) {
    let open = all.map(({ i, free }) => ({ i, free: free.filter(({ box }) => !kept.some((text) => meets(box, text, space))) })).filter(({ free }) => free.length).sort((a, b) => a.free.length - b.free.length);
    let found = together(open, space, { steps: PATIENCE });
    while (!found) found = together(open = open.slice(1), space, { steps: PATIENCE });
    if (found.size > best.size) best = found;
    if (best.size === texts.length) break;
  }
  return texts.map(({ usual }, i) => { const place = best.get(i); return place ? { side: place.side, up: place.up, isFree: true } : { side: usual, up: 0, isFree: false }; });
}
