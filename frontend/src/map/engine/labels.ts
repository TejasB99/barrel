import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/latin-500.css";
import "@fontsource/ibm-plex-sans-condensed/latin-400.css";
import "@fontsource/ibm-plex-sans-condensed/latin-400-italic.css";
import "@fontsource/ibm-plex-sans-condensed/latin-500.css";
import "@fontsource/ibm-plex-sans-condensed/latin-600.css";
import type { LabelBoard, MapEngine } from "./engine";
import { shared } from "./shading";
import type { Frame, Label, LabelKind, Layer } from "./types";

/**
 * Names and figures on the map, on one canvas above the scene.
 *
 * A layer returns its labels from `labels(frame)`. Return the same array while nothing changed: the board then has
 * nothing to do. It decides which labels fit, fades them in and out, and moves them exactly with the ground.
 *
 * In `text`, a line break sets the first part as a small line above the rest: "PADD 1B\nCentral Atlantic". Two spaces
 * set what stands before them as a code: "PADD 1B  Central Atlantic".
 */

/** Rough order of importance, so labels of different layers rank sensibly against each other. Add up to 99 within a band. */
export const PRIORITY = { selected: 1000, value: 900, region: 800, asset: 600, city: 500, state: 400, water: 300, minor: 100 } as const;

// Placement

export interface Box { x0: number; y0: number; x1: number; y1: number }
export interface Candidate {
  id: string;
  priority: number;
  strong?: boolean;
  /** Places the label could take, best first. */
  spots: readonly Box[];
  /** So many of the first spots keep the label at its region. It takes the one of them that hides the least, before it goes farther. */
  near?: number;
  /** Room that the named thing takes up itself. Names keep clear of it. If no spot is clear, a name of a higher band may lie on it. */
  covers?: Box;
  /** Another label that writes the same name close by. This one waits for it, and steps back when that one is written. */
  twin?: string;
  /** Rows of one table share this word. All of them are written or none, so no heading is left without its figures. */
  table?: string;
  /** Where a leader from this label ends. Later names keep clear of the line. */
  tip?: readonly [x: number, y: number];
  /** The same for each spot, where only some of them need a line. Such a line crosses no name that is there already. */
  tips?: readonly (readonly [x: number, y: number] | null)[];
}

/** Pixels between a new label and a thing that is not its own. A layer that looks for places itself uses the same numbers. */
export const ROOM = { x: 7, y: 3 };
/** Pixels between two names: clearly more than between two words or two lines. Any closer, a figure would seem to belong to the next plant. */
export const APART = { x: 13, y: 5 };
/** The name of a thing or a movement may come this close to another, but only where it would else be missing. */
export const CLOSE = { x: 9, y: 4 };
/** Names on screen may almost touch while the map moves, so they do not flicker. Where it comes to rest they keep `CLOSE`. */
const KEPT = { x: 1, y: 0 };
/** The space that a name looks for first. "Midwest" and "IOWA" then never read as one name in two lines. */
const WIDE = { x: 16, y: 9 };
/** A label on screen gives way only to one that matters clearly more. */
const LOYALTY = 45;
/** A name may only lie on a thing that matters less by a whole band: a plant on a tank farm, never one plant on the next. */
const BAND = 100;
/** Pixels between a thing and its name where all spots around it are taken. Another name fits in between. */
const FAR = 36;
/** Half-widths in pixels from which a thing may send its name out one, two and three steps. A small thing on a long line would only be clutter. */
const SENDS = [12, 14, 18];
/** So many names may step aside one after the other to make room for one more. */
const CHAIN = 3;
/** Seats that the search for one name looks at, at most: a guard for views with hundreds of names, so the picture never waits long when the map comes to rest. */
const SEATS = 8000;
/** Two equal names closer than this, in pixels, name one place. */
const NEARBY = 120;
/** Pixels between the corner of a label and the start of its leader. */
const CORNER = 14;
/** Another thing this many pixels farther from a name than its own still leaves the reader in doubt. */
const DOUBT = 6;
/** Two names closer than this, in pixels, look like rows of one list. */
const LIST = 12;
/** Side of a square of the screen, in pixels: about the size of a label. */
const SQUARE = 80, NONE = { x: 0, y: 0 };

const meets = (a: Box, b: Box, x: number, y: number) => a.x0 - x < b.x1 && a.x1 + x > b.x0 && a.y0 - y < b.y1 && a.y1 + y > b.y0;
const inside = (a: Box, b: Box) => a.x0 >= b.x0 && a.x1 <= b.x1 && a.y0 >= b.y0 && a.y1 <= b.y1;
/** Square pixels that two boxes share. */
const shared2 = (a: Box, b: Box) => Math.max(0, Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0)) * Math.max(0, Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0));
/** How much of a box lies in the area, from 0 to 1. */
const seen = (a: Box, b: Box) => shared2(a, b) / ((a.x1 - a.x0) * (a.y1 - a.y0));
/** Pixels between two boxes, 0 where they touch. */
const gapOf = (a: Box, b: Box) => Math.hypot(Math.max(a.x0 - b.x1, b.x0 - a.x1, 0), Math.max(a.y0 - b.y1, b.y0 - a.y1, 0));
/** True when a name stands about as close to another thing as to its own, or looks like the next row of another name: the reader could then take it for the name of the other thing. */
export const isUnclear = (name: Box, own: Box, others: readonly Box[], names: readonly Box[] = []) => { const near = gapOf(name, own) + DOUBT; return others.some((box) => gapOf(name, box) < near) || names.some((box) => gapOf(name, box) < LIST); };
/** The box around two boxes. */
const around = (a: Box, b: Box): Box => ({ x0: Math.min(a.x0, b.x0), y0: Math.min(a.y0, b.y0), x1: Math.max(a.x1, b.x1), y1: Math.max(a.y1, b.y1) });

interface Thing { box: Box; id: string; weight: number }
/** Boxes sorted by the squares of the screen they lie on. A question about one place then asks only the few boxes there. */
class Squares {
  private readonly things = new Map<number, Thing[]>();

  add(thing: Thing) {
    const { x0, y0, x1, y1 } = thing.box;
    for (let c = Math.floor(x0 / SQUARE); c <= Math.floor(x1 / SQUARE); c++) for (let r = Math.floor(y0 / SQUARE); r <= Math.floor(y1 / SQUARE); r++) {
      const key = c * 4096 + r, here = this.things.get(key);
      if (here) here.push(thing); else this.things.set(key, [thing]);
    }
  }

  /** Forget one name, with its line. */
  drop(id: string) {
    for (const [key, here] of this.things) if (here.some((t) => t.id === id)) this.things.set(key, here.filter((t) => t.id !== id));
  }

  /** True when a box lies closer than `x` and `y` to this one. Only things that count are asked. */
  meet(box: Box, { x, y }: { x: number; y: number }, counts?: (thing: Thing) => boolean): boolean {
    const right = Math.floor((box.x1 + x) / SQUARE), foot = Math.floor((box.y1 + y) / SQUARE);
    for (let c = Math.floor((box.x0 - x) / SQUARE); c <= right; c++) for (let r = Math.floor((box.y0 - y) / SQUARE); r <= foot; r++) {
      const here = this.things.get(c * 4096 + r);
      if (here) for (const thing of here) if (meets(box, thing.box, x, y) && (!counts || counts(thing))) return true;
    }
    return false;
  }
}

/** Where a leader leaves its label: on the side that faces the tip, a little away from the corner. Null when the tip lies under the label. */
export function leaves({ x0, y0, x1, y1 }: Box, [x, y]: readonly [number, number]): [x: number, y: number] | null {
  if (y > y1 || y < y0) return [Math.min(x1 - CORNER, Math.max(x0 + CORNER, x)), y > y1 ? y1 : y0];
  return x > x1 ? [x1, y] : x < x0 ? [x0, y] : null;
}

/** Small boxes along a leader. */
function line(from: Box, tip: readonly [number, number]): Box[] {
  const start = leaves(from, tip);
  if (!start) return [];
  const [x, y] = start, n = Math.ceil(Math.hypot(tip[0] - x, tip[1] - y) / 8);
  return Array.from({ length: n }, (_, i) => {
    const px = x + ((tip[0] - x) * (i + 1)) / n, py = y + ((tip[1] - y) * (i + 1)) / n;
    return { x0: px - 1, y0: py - 1, x1: px + 1, y1: py + 1 };
  });
}

/** One spot of a name, and all that it takes up there. */
interface Seat { spot: number; parts: readonly Box[] }
type Moves = ReadonlyMap<string, Seat>;

/** What a name takes up at one of its spots: its box, and small boxes along its line. */
function partsOf({ spots, tips }: Candidate, spot: number): Box[] {
  const box = spots[spot]!, tip = tips?.[spot];
  return tip ? [box, ...line(box, tip)] : [box];
}
/** True when two names come too close, or one of them to the line of the other, or their lines cross. */
const collide = ([a, ...from]: readonly Box[], [b, ...to]: readonly Box[], { x, y }: typeof APART) =>
  [b!, ...to].some((part) => meets(a!, part, x, y)) || from.some((part) => meets(b!, part, x, y) || to.some((other) => meets(part, other, 0, 0)));

/**
 * Choose the labels to write, and the spot of each. `shown` holds the spot of every label now on screen: those keep
 * their spot or go, they do not jump. Only where the map rests may a few step aside for one more. The answer does not
 * depend on the order of the candidates.
 */
export function place(candidates: readonly Candidate[], shown: ReadonlyMap<string, number>, area: Box, newcomers = true, isResting = !shown.size): Map<string, number> {
  const own = new Map(candidates.map((c) => [c.id, c.priority + (c.strong ? 1e6 : 0) + (shown.has(c.id) ? LOYALTY : 0)]));
  const rank = ({ id, twin }: Candidate) => Math.min(own.get(id)!, twin === undefined ? Infinity : (own.get(twin) ?? Infinity) - 0.5);
  const ranks = new Map(candidates.map((c) => [c.id, rank(c)])), order = [...candidates].sort((a, b) => ranks.get(b.id)! - ranks.get(a.id)! || (a.id < b.id ? -1 : 1));
  const weight = ({ priority, strong }: Candidate) => priority + (strong ? 1e6 : 0), things = new Squares(), taken = new Squares();
  for (const c of candidates) if (c.covers) things.add({ id: c.id, box: c.covers, weight: weight(c) });
  const named = new Map(candidates.map((c) => [c.id, c])), chosen = new Map<string, number>(), tables = new Map<string, Candidate[]>(), tried = new Set<string>();
  for (const c of order) if (c.table !== undefined) tables.set(c.table, [...(tables.get(c.table) ?? []), c]);

  /** The spot for one label among those already written, or -1. */
  const find = (candidate: Candidate, isNew: boolean, space: typeof APART): number => {
    const { id, spots, tips, strong, near = 0 } = candidate, own = weight(candidate), spot = shown.get(id), room = spot === undefined ? ROOM : KEPT, apart = spot === undefined ? space : isResting ? CLOSE : KEPT;
    if (isNew && !newcomers && !strong) return -1;
    const matters = (t: Thing) => t.weight > own - BAND || t.id === id;
    // Where nothing else is free, a line may cross a thing, but not one that matters far more: a stock tank would look struck out.
    const crosses = (part: Box, all: boolean) => taken.meet(part, NONE) || things.meet(part, NONE, (t) => t.id !== id && (all || t.weight > own + BAND));
    const fits = (box: Box | undefined, i: number, all: boolean) => box && inside(box, area) && !taken.meet(box, apart) && !things.meet(box, room, all ? undefined : matters)
      && !(tips?.[i] && line(box, tips[i]).some((part) => crosses(part, all)));
    /** The first spot that fits, or better one with a wide space around it. That is not worth a line to the thing. */
    const first = (all: boolean) => {
      let close = -1;
      for (const [i, box] of spots.entries()) {
        if (close >= 0 && tips?.[i]) break;
        if (!fits(box, i, all)) continue;
        if (!taken.meet(box, WIDE)) return i;
        if (close < 0) close = i;
      }
      return close;
    };
    /** Among the spots at its region the one that hides the least. A step aside is worth it for a circle, but not a long way for a dot. */
    const calmest = () => {
      let at = -1, least = Infinity;
      for (const [i, box] of spots.slice(0, near).entries()) {
        if (!inside(box, area) || taken.meet(box, apart)) continue;
        const under = new Set<Thing>();
        things.meet(box, NONE, (t) => { if (t.id !== id) under.add(t); return false; });
        let cost = 3.5 * Math.hypot(box.x0 - spots[0]!.x0, box.y0 - spots[0]!.y0);
        for (const t of under) cost += shared2(box, t.box) * (matters(t) ? 10 : 1);
        if (cost < least) { least = cost; at = i; }
      }
      return at;
    };
    let at = -1;
    if (spot !== undefined && fits(spots[spot], spot, false)) at = spot;
    else if (near) at = calmest();
    if (at < 0 && (spot === undefined || strong)) for (const all of [true, false]) if (at < 0) at = first(all);
    if (at >= 0 || !strong) return at;
    // What the reader selected is written even where it leaves the area in part or lies on a thing, but not over another selected name. It takes the spot that shows the most of it.
    const shares = spots.map((box) => (taken.meet(box, NONE) ? 0 : seen(box, area))), most = Math.max(...shares);
    return most > 0 ? shares.findIndex((share) => share > most - 0.05) : -1;
  };

  /** Spots of a name in the area and clear of all things, with all it would take up there. That does not depend on the other names, so it is worked out once. */
  const seats = new Map<string, readonly Seat[]>();
  const openSeats = (c: Candidate): readonly Seat[] => {
    const known = seats.get(c.id);
    if (known) return known;
    const open = c.spots.flatMap((box, spot): Seat[] => {
      if (!inside(box, area) || things.meet(box, ROOM)) return [];
      const parts = partsOf(c, spot);
      return parts.some((part, i) => i > 0 && things.meet(part, NONE, (t) => t.id !== c.id)) ? [] : [{ spot, parts }];
    });
    seats.set(c.id, open);
    return open;
  };
  /** Seats that the search for one name may still look at. */
  let looks = 0;

  /**
   * Room for the name of a thing that found no free spot: the names in its way step aside, each to another good spot of its
   * own. Gives the new spots of all of them, or null. Nobody loses a place by it.
   */
  const makeRoom = (candidate: Candidate, moves: Moves, chain: number, space: typeof APART): Moves | null => {
    const { id } = candidate;
    for (const seat of openSeats(candidate)) {
      const { spot, parts } = seat, inWay = new Set<string>();
      if (chosen.get(id) === spot) continue;
      if (looks-- <= 0) return null;
      let isBlocked = false;
      for (const other of moves.values()) if ((isBlocked = collide(parts, other.parts, space))) break;
      const isTooMany = (t: Thing) => { if (t.id !== id && !moves.has(t.id)) inWay.add(t.id); return inWay.size > (chain > 0 ? CHAIN : 0); };
      for (let i = 0; i < parts.length && !isBlocked; i++) isBlocked = taken.meet(parts[i]!, i ? NONE : space, isTooMany);
      if (isBlocked) continue;
      let next: Moves | null = new Map(moves).set(id, seat);
      for (const other of inWay) {
        const it: Candidate = named.get(other)!;
        next = next && it.tips && !it.strong && !next.has(other) ? makeRoom(it, next, chain - 1, space) : null;
      }
      if (next) return next;
    }
    return null;
  };

  for (const c of order) {
    if (tried.has(c.id) || (c.twin !== undefined && chosen.has(c.twin))) continue;
    const rows = c.table === undefined ? [c] : tables.get(c.table)!, isNew = !rows.some(({ id }) => shown.has(id));
    let takes: number[] = [], moves: Moves | null = null;
    if (rows.length > 1) for (const { id } of rows) tried.add(id);
    for (const space of c.priority >= PRIORITY.asset ? [APART, CLOSE] : [APART]) {
      takes = rows.map((row) => find(row, isNew, space));
      if (takes.every((take) => take >= 0)) break;
      looks = SEATS;
      moves = c.tips && newcomers && isResting ? makeRoom(c, new Map(), CHAIN, space) : null;
      if (moves) break;
    }
    if (takes.some((take) => take < 0)) {
      if (moves) for (const id of moves.keys()) taken.drop(id);
      if (moves) for (const [id, { spot, parts }] of moves) {
        chosen.set(id, spot);
        for (const box of parts) taken.add({ id, box, weight: 0 });
      }
      continue;
    }
    // A leader leaves a table as a whole. From one row it would run through the others.
    const boxes = rows.map(({ spots }, i) => spots[takes[i]!]!), whole = boxes.reduce(around);
    rows.forEach(({ id, tip, tips }, i) => {
      const end = tips?.[takes[i]!] ?? tip;
      chosen.set(id, takes[i]!);
      for (const part of end ? [boxes[i]!, ...line(whole, end)] : [boxes[i]!]) taken.add({ id, box: part, weight: 0 });
    });
  }
  return chosen;
}

/**
 * True when names should move to a new arrangement: it writes a name that matters more than any it leaves out, or it needs
 * fewer lines. If not, all of them stay where they are, so a map that is dragged a little stays calm.
 */
export function isWorthIt(candidates: readonly Candidate[], fresh: ReadonlyMap<string, number>, kept: ReadonlyMap<string, number>): boolean {
  const lines = (chosen: ReadonlyMap<string, number>) => candidates.filter(({ id, tips }) => tips?.[chosen.get(id) ?? -1]).length;
  let most = 0, isGain = false;
  for (const { id, priority, strong } of candidates) {
    const rank = priority + (strong ? 1e6 : 0);
    // The name of a town or a state is not worth it.
    if (rank >= PRIORITY.asset && rank > most && fresh.has(id) !== kept.has(id)) { most = rank; isGain = fresh.has(id); }
  }
  return most ? isGain : lines(fresh) < lines(kept);
}

// Type

const SANS = '"IBM Plex Sans Condensed", "Arial Narrow", sans-serif', MONO = '"IBM Plex Mono", Consolas, monospace';
interface Face { font: string; size: number; ink: string; /** Extra space between letters, as a share of the size. */ spaced?: number }
interface Look { main: Face; /** Line below. */ second: Face; /** Line above. */ above?: Face; capitals?: boolean; opacity?: number; /** Strength of the dark halo. */ halo?: number; /** What a full `spread` adds to the size and to the space between letters, both as shares, and takes from the tone. */ grows?: readonly [size: number, spaced: number, fade: number] }

const small: Face = { font: `400 {}px ${MONO}`, size: 10, ink: "#a9b2b9" };
/** Notes, and the third line of any label. */
const QUIET: Face = { font: `400 {}px ${SANS}`, size: 11, ink: "#8d98a1" };
/** Codes such as "PADD 1B" are identifiers, so they are set in the type of figures. */
const CODE: Face = { font: `400 {}px ${MONO}`, size: 10.5, ink: "#9fabb4" };
const LOOKS: Record<LabelKind, Look> = {
  // Wider and calmer than the plants inside it, or "Gulf Coast" would read as one more refinery.
  region: { main: { font: `500 {}px ${SANS}`, size: 14.5, ink: "#b3c0c8", spaced: 0.13 }, second: small, above: { ...CODE, ink: "#82909a", spaced: 0.13 } },
  // Names of areas are set wide and in capitals, names of places are not. Readers know this from every printed map.
  state: { main: { font: `500 {}px ${SANS}`, size: 10.5, ink: "#98a4ad", spaced: 0.24 }, second: small, capitals: true, opacity: 0.86, grows: [0.26, 0.4, 0.24] },
  city: { main: { font: `400 {}px ${SANS}`, size: 12, ink: "#c3cacf" }, second: small },
  water: { main: { font: `italic 400 {}px ${SANS}`, size: 12.5, ink: "#7d9aac", spaced: 0.09 }, second: { ...small, font: `italic 400 {}px ${SANS}`, ink: "#64808f" }, grows: [0.3, 0.14, 0.1] },
  asset: { main: { font: `500 {}px ${SANS}`, size: 12, ink: "#e6e9eb" }, second: small },
  // Lighter than the names of plants and in the warm tone of their lamps, so a list of units never reads as a list of places.
  part: { main: { font: `400 {}px ${SANS}`, size: 11.5, ink: "#e8d6b4" }, second: { ...small, ink: "#b3a78f" } },
  value: { main: { font: `500 {}px ${MONO}`, size: 15, ink: "#f4f6f7" }, second: { ...small, size: 10.5, ink: "#c3cacf" }, above: { font: `500 {}px ${SANS}`, size: 11.5, ink: "#d5dbdf", spaced: 0.04 }, halo: 0.62 },
  // A figure that has a whole region to itself: large, but thin and not quite white.
  figure: { main: { font: `400 {}px ${MONO}`, size: 23, ink: "#dfe4e7" }, second: { ...small, size: 11.5, ink: "#a9b2b9" }, above: { font: `500 {}px ${SANS}`, size: 13, ink: "#c3cacf", spaced: 0.05 }, halo: 0.62 },
  flow: { main: { font: `400 {}px ${MONO}`, size: 11, ink: "#dfe4e7" }, second: small },
  note: { main: QUIET, second: { ...small, font: `400 {}px ${SANS}`, ink: "#75808a" }, above: { font: `500 {}px ${SANS}`, size: 11.5, ink: "#b4bdc4", spaced: 0.04 } },
};
const HALO = "6,9,12";
const FACES = ["400 12px " + SANS, "500 12px " + SANS, "600 12px " + SANS, "italic 400 12px " + SANS, "400 12px " + MONO, "500 12px " + MONO];

/**
 * The size of a label in CSS pixels, with the margin that holds its halo, and its picture. Most labels never find a
 * place, so the picture waits until one does.
 */
interface Sprite { width: number; height: number; /** Widths of the uppermost row and of the lowest. */ head: number; foot: number; used: number; draw: () => HTMLCanvasElement; image: HTMLCanvasElement | null }
const EDGE = 5, SPACE = 9, SPRITES = 900;
/** Room around the text of a chip, the width of the coloured bar at its left edge, and the space it keeps to its neighbours. */
const CHIP = { x: 9, y: 7, bar: 3, apart: 4 };

interface Run { text: string; face: Face; font: string; width: number }

/** What the board remembers about a label from one picture to the next. */
interface Memory { label: Label; layer: string; sprite: Sprite; /** The same in its smaller form: with the shorter second line, or in the usual look instead of the wide one. */ brief?: Sprite; /** The one of the two that is on screen. */ drawn: Sprite; spot: number; /** From the anchor to the corner of the label: where it belongs, and where it is on the way there. */ toX: number; toY: number; offX: number; offY: number; on: boolean; alpha: number; x: number; y: number; /** Turn on screen in radians, clockwise. */ turn: number; round: number; /** Pixels up the screen from the anchor to the edge of the area that it names. */ room?: number; /** Where its leader ends on screen. */ tip?: [number, number]; /** The table that this row belongs to, relative to the anchor. */ block?: Box; /** The first row also draws the ground under its table. */ isHead?: boolean; /** Another thing stands as close, so a short line joins the name to its own. */ isUnclear?: boolean }
/** Where a label stands on screen, and what it says. */
interface Told { x: number; y: number; text: string; id: string }
const edgeOf = ({ chip }: Label) => (chip ? EDGE - CHIP.apart : EDGE);
const moved = ({ x0, y0, x1, y1 }: Box, x: number, y: number): Box => ({ x0: x0 + x, y0: y0 + y, x1: x1 + x, y1: y1 + y });
/** A place for a label. Some places are for its smaller form. */
interface Spot extends Box { isShort?: boolean }
/**
 * Places for a chip, nearest first, in parts of its own size. It belongs to a whole region, so it may slide a little. In
 * small steps it finds room where one large step would push its neighbour off the map.
 */
export const SLIDES = [-3, -2, -1, 0, 1, 2, 3].flatMap((i) => [4, 3, 2, 1, 0, -1, -2, -3, -4].map((j) => [i / 4, j / 4] as const))
  .sort(([a, b], [c, d]) => Math.hypot(a * 5, b * 2) - Math.hypot(c * 5, d * 2)); // A chip is about 5 wide and 2 high.
/** So many of these places are up to a quarter of its width aside. Farther out it would lie on another region. */
export const NEAR_SLIDES = SLIDES.findIndex(([i]) => Math.abs(i) > 0.25);
/** The name of a thing that takes up room of its own, set around it. */
const isCaption = (label: Label): label is Label & { covers: NonNullable<Label["covers"]> } => label.kind === "asset" && !!label.covers && label.lift === undefined;

/** The terrain knows how high it stands now, also while regions rise as plates. */
type Terrain = Layer & { heightAt?(x: number, y: number, frame: Frame): number };

const FADE = 0.16;
/** Seconds in which a label that must take another spot goes two thirds of the way. */
const GLIDE = 0.07;
/** New names wait while the map zooms faster than this, in doublings a second. */
const RUSH = 1.4;
/** Pixels that stay free along the edge of the map. */
export const MARGIN = 8;
const GAP = 7;
/** Milliseconds between two rounds of placement. In between, the labels on screen only move with the ground. */
const ROUND = 70;
/** Milliseconds a frame may spend on drawing new labels. The rest follow in the next frames, the important ones first. */
const DRAWING = 3;

export class LabelCanvas implements LabelBoard {
  readonly canvas = document.createElement("canvas");
  private readonly ink = this.canvas.getContext("2d")!;
  private readonly ruler = document.createElement("canvas").getContext("2d")!;
  private readonly sprites = new Map<string, Sprite>();
  private readonly memory = new Map<string, Memory>();
  private width = 1;
  private height = 1;
  private ratio = 1;
  private hasFonts = false;
  private view = "";
  /** The view in which the map came to rest last, and the names that have looked for a place there, with their widths. */
  private rested = "";
  private readonly known = new Set<string>();
  private scale = 1;
  private lists: (readonly Label[])[] = [];
  private round = 0;
  private asked = 0;
  private fading = false;

  constructor(private readonly engine: MapEngine) {
    this.canvas.setAttribute("aria-hidden", "true");
    Object.assign(this.canvas.style, { position: "absolute", inset: "0", width: "100%", height: "100%", pointerEvents: "none" });
    // Text measured with the wrong font would sit in the wrong place, so nothing is written before the fonts are here.
    const late = new Promise((done) => setTimeout(done, 2000));
    void Promise.race([Promise.allSettled(FACES.map((face) => document.fonts.load(face))), late]).then(() => {
      this.hasFonts = true;
      engine.invalidate();
    });
  }

  resize(width: number, height: number, ratio: number) {
    // On another monitor every name is set again, or it would look blurred there.
    if (ratio !== this.ratio) { this.sprites.clear(); this.memory.clear(); }
    Object.assign(this, { width, height, ratio, view: "" });
    this.canvas.width = Math.round(width * ratio);
    this.canvas.height = Math.round(height * ratio);
  }

  /** The labels on screen now, with their boxes in pixels: for tests, and for a list of what is in view. */
  written() {
    return [...this.memory.values()].filter((m) => m.on).map((m) => ({ ...m.label, layer: m.layer, box: this.spots(m)[m.spot]! }));
  }

  /** Where one label stands now, in pixels, or null while it is not written. The board may have moved it aside, so only it knows. */
  boxOf(layer: string, id: string): Box | null {
    const memory = this.memory.get(`${layer}/${id}`);
    return memory?.on ? this.spots(memory)[memory.spot] ?? null : null;
  }

  draw(frame: Frame, layers: readonly Layer[]): boolean {
    if (!this.hasFonts) return false;
    const { x, y, scale, bearing, pitch } = frame.view, { padding, groundZ } = frame.camera, { hex, terminal, flows, fundamentals } = frame.mix, now = performance.now(), past = now - this.asked;
    const view = [x, y, scale, bearing, pitch, groundZ, frame.detail, shared.uRelief.value, terminal, flows, frame.moving, padding.left, padding.right, padding.top, padding.bottom].join();
    const isStill = view === this.view && !this.fading;
    if (frame.animate && past < ROUND) {
      if (!isStill) {
        this.view = view;
        this.follow(frame);
        this.fading = this.paint(frame);
      }
      return true; // The next round is still to come.
    }
    this.asked = now;
    const sources = layers.filter((l) => l.labels && frame.shown(l.id) > 0.35), lists = sources.map((l) => l.labels!(frame));
    if (isStill && sameLists(lists, this.lists)) return false;
    this.view = view;
    this.lists = lists;
    const rushing = frame.moving && Math.abs(Math.log2(scale / this.scale)) / Math.max(Math.min(past / 1000, 1), frame.dt, 1e-3) > RUSH;
    this.scale = scale;
    const isResting = !frame.moving && [hex, terminal, flows, fundamentals, frame.detail].every((share) => share === 0 || share === 1);
    if (!isResting || view !== this.rested) this.known.clear();
    if (isResting) this.rested = view;
    this.arrange(frame, sources, lists, !rushing, isResting);
    // Without motion there is no later round in which a name that lost its spot could look for another one.
    if (!frame.animate) this.arrange(frame, sources, lists, !rushing, isResting);
    this.fading = this.paint(frame);
    return this.fading;
  }

  /** Height of the ground under a label, in km as drawn. */
  private groundUnder(frame: Frame): (x: number, y: number) => number {
    const terrain = this.engine.get<Terrain>("tiles"), relief = shared.uRelief.value;
    if (relief === 0) return () => 0;
    if (terrain?.heightAt) return (x, y) => terrain.heightAt!(x, y, frame);
    return (x, y) => {
      const ground = this.engine.ground?.(x, y);
      return ground ? (ground.z0 + (ground.z1 - ground.z0) * frame.detail) * relief : 0;
    };
  }

  /** Move a label to where its anchor is on screen now. False when that is behind the reader or far outside. */
  private settle(memory: Memory, { camera, view }: Frame, heightAt: (x: number, y: number) => number): boolean {
    const { label } = memory, z = heightAt(label.x, label.y) + (label.z ?? 0) * shared.uRelief.value, at = camera.screenOf(label.x, label.y, z);
    if (at.depth <= 0 || at.x < -200 || at.x > this.width + 200 || at.y < -100 || at.y > this.height + 100) return false;
    memory.x = at.x;
    memory.y = at.y;
    memory.turn = 0;
    if (label.reach) {
      // On a tilted map the far side looks smaller. What fits above the name then also fits below it.
      const up = (view.bearing * Math.PI) / 180;
      memory.room = at.y - camera.screenOf(label.x + Math.sin(up) * label.reach, label.y + Math.cos(up) * label.reach, z).y;
    }
    if (label.leader) {
      const [lx, ly] = label.leader, tip = camera.screenOf(lx, ly, heightAt(lx, ly));
      memory.tip = [tip.x, tip.y];
    }
    if (label.along !== undefined) {
      const a = (label.along * Math.PI) / 180, ahead = camera.screenOf(label.x + Math.cos(a), label.y + Math.sin(a), z);
      // Never upside down.
      memory.turn = Math.atan((ahead.y - at.y) / (ahead.x - at.x || 1e-6));
    }
    return true;
  }

  /** Between two rounds: keep every label on screen exactly over its place. */
  private follow(frame: Frame) {
    const heightAt = this.groundUnder(frame);
    for (const memory of this.memory.values()) if ((memory.alpha > 0 || memory.on) && !this.settle(memory, frame, heightAt)) memory.alpha = 0;
  }

  private arrange(frame: Frame, sources: readonly Layer[], lists: readonly (readonly Label[])[], newcomers: boolean, isResting: boolean) {
    this.round++;
    const { scale, camera: { padding }, bounds: [x0, y0, x1, y1] } = frame, now = this.memory, heightAt = this.groundUnder(frame);
    const candidates: Candidate[] = [], memories: Memory[] = [], shown = new Map<string, number>();
    // Where the map comes to rest, and where new names come in later, all names may look for a better place once. A view is
    // then complete, however the reader got there. A name that is only there while the pointer is on its thing changes nothing.
    let isFresh = false;
    lists.forEach((labels, i) => {
      const layer = sources[i]!.id;
      for (const label of labels) {
        // Most of the names in the world are too small or too far away. Leave them before any other work.
        const { from = 0, to = Infinity } = label;
        if (scale < from * 0.96 || scale > to * 1.04 || label.x < x0 || label.x > x1 || label.y < y0 || label.y > y1) continue;
        let key = `${layer}/${label.id}`;
        while (now.get(key)?.round === this.round) key += "+"; // Two labels with one id would else be written over each other.
        const old = now.get(key);
        if (!old?.on && (scale < from || scale > to)) continue;
        const memory: Memory = old ?? { label, layer, sprite: null!, drawn: null!, spot: 0, toX: 0, toY: 0, offX: 0, offY: 0, on: false, alpha: 0, x: 0, y: 0, turn: 0, round: 0 };
        if (memory.label !== label || !memory.sprite) {
          memory.label = label;
          memory.sprite = this.sprite(label);
          memory.brief = label.spread ? this.sprite({ ...label, spread: 0 }) : label.short !== undefined && isCaption(label) ? this.sprite({ ...label, detail: label.short }) : undefined;
        }
        if (!this.settle(memory, frame, heightAt)) continue;
        memory.sprite.used = memory.round = this.round;
        if (memory.brief) memory.brief.used = this.round;
        now.set(key, memory);
        // At rest a chip takes its best spot again, so one view always gives one picture. So does the name of an area that had to be small.
        const isFree = label.chip || (label.spread && memory.drawn === memory.brief);
        if (memory.on && (frame.moving || !isFree)) shown.set(key, memory.spot);
        memories.push(memory);
        if (isResting && !label.strong && !label.chip && label.priority >= PRIORITY.asset) {
          const { size } = this.known;
          if (this.known.add(`${key} ${memory.sprite.width}`).size > size) isFresh = true;
        }
        // A chip is the figure its region is there for, so it is placed as firmly as a selected name.
        const [side, up, down] = label.covers ?? [], spots = this.spots(memory);
        candidates.push({
          id: key, priority: label.priority, strong: label.strong || label.chip, spots, near: label.chip ? NEAR_SLIDES : label.kind === "figure" ? 1 : undefined, // A large figure keeps its place on its plate, whatever small mark lies under it.
          covers: side && up && down ? { x0: memory.x - side, y0: memory.y - up, x1: memory.x + side, y1: memory.y + down } : undefined,
          // Rows of a table hang from one anchor, each a little lower than the one before.
          table: label.align && label.lift !== undefined ? `${layer} ${label.x} ${label.y}` : undefined,
          tip: label.leader && memory.tip,
          tips: isCaption(label) ? spots.map((box) => endOf(memory, box)) : undefined,
        });
      }
    });
    const [assets, figures] = [["asset"], ["value", "figure"]].map((kinds) => memories.flatMap(({ label: { kind, text }, x, y }, i) => (kinds.includes(kind) ? [{ x, y, text, id: candidates[i]!.id }] : []))) as [Told[], Told[]];
    const sizes = new Map<string, number>();
    memories.forEach(({ label, on, x, y }, i) => {
      const { kind, text } = label;
      // Two sizes of one name: the one on screen stays as long as it can, and the other waits for it.
      if (label.spread !== undefined) {
        const name = `${text} ${label.x} ${label.y}`, other = sizes.get(name) ?? i, [first, second] = on ? [i, other] : [other, i];
        sizes.set(name, first);
        if (first !== second) candidates[second]!.twin = candidates[first]!.id;
      }
      if (kind === "city") candidates[i]!.twin = assets.find((a) => Math.hypot(a.x - x, a.y - y) < NEARBY && tells(a.text, text, scale))?.id;
      // A figure that names its region makes the plain name of that region needless.
      if (kind === "region") candidates[i]!.twin = figures.find((f) => Math.hypot(f.x - x, f.y - y) < NEARBY && f.text.includes(text.split("\n").at(-1)!))?.id;
    });
    const area = { x0: padding.left + MARGIN, y0: padding.top + MARGIN, x1: this.width - padding.right - MARGIN, y1: this.height - padding.bottom - MARGIN };
    const blocks = new Map<string, { box: Box; rows: number }>(), heads = new Set<string>();
    let chosen = place(candidates, shown, area, newcomers, isFresh);
    if (isFresh && shown.size) {
      const fresh = place(candidates, new Map(), area);
      if (isWorthIt(candidates, fresh, chosen)) chosen = fresh;
    }
    for (const { id, table, spots } of candidates) {
      const box = spots[chosen.get(id) ?? -1];
      const old = table === undefined ? undefined : blocks.get(table);
      if (table !== undefined && box) blocks.set(table, { box: around(old?.box ?? box, box), rows: (old?.rows ?? 0) + 1 });
    }
    memories.forEach((memory, i) => {
      const { table = "" } = candidates[i]!, block = blocks.get(table);
      // While a table fades out, its ground and its line stay where they were.
      if (table && !block) return;
      memory.block = block && moved(block.box, -memory.x, -memory.y);
      memory.isHead = block !== undefined && block.rows > 1 && !heads.has(table);
      heads.add(table);
    });
    const things = candidates.flatMap(({ id, covers }) => (covers ? [{ id, covers }] : []));
    const captions = candidates.flatMap(({ id, spots }, i) => { const box = isCaption(memories[i]!.label) && spots[chosen.get(id) ?? -1]; return box ? [{ id, box }] : []; });
    for (const [key, memory] of now) {
      const spot = chosen.get(key);
      memory.on = spot !== undefined;
      if (spot !== undefined) {
        const box = this.spots(memory)[spot]!, { x0, y0, isShort } = box, own = isCaption(memory.label) && things.find(({ id }) => id === key);
        memory.isUnclear = own ? isUnclear(box, own.covers, things.flatMap(({ id, covers }) => (id === key ? [] : [covers])), captions.flatMap((c) => (c.id === key ? [] : [c.box]))) : false;
        memory.spot = spot;
        memory.drawn = isShort ? memory.brief! : memory.sprite;
        memory.toX = x0 - memory.x;
        memory.toY = y0 - memory.y;
        if (memory.alpha === 0) { memory.offX = memory.toX; memory.offY = memory.toY; }
      }
      if (memory.round === this.round) continue;
      // This one is too small or too large now. It fades out over its place.
      if (memory.alpha === 0 || !this.settle(memory, frame, heightAt)) now.delete(key);
    }
  }

  /** Boxes a label could take around its anchor, best first. */
  private spots(memory: Memory): Spot[] {
    const { label, sprite, x, y, turn } = memory, edge = edgeOf(label), w = sprite.width - 2 * edge, h = sprite.height - 2 * edge, { kind, align = "center", lift = 0, away = 0 } = label;
    // A thing without a name is written nowhere. Its room still counts.
    if (!label.text) return [];
    if (label.along !== undefined) {
      const wide = (w * Math.cos(turn) + h * Math.abs(Math.sin(turn))) / 2, high = (w * Math.abs(Math.sin(turn)) + h * Math.cos(turn)) / 2;
      return [1, -1].map((side) => { const [cx, cy] = beside(memory, side); return { x0: cx - wide, y0: cy - high, x1: cx + wide, y1: cy + high }; });
    }
    const box = (x0: number, y0: number): Box => ({ x0, y0, x1: x0 + w, y1: y0 + h });
    const right = box(x + GAP + away, y - lift - h / 2), left = box(x - GAP - away - w, y - lift - h / 2);
    if (align === "left") return [right];
    if (align === "right") return [left];
    if (kind === "city") return [right, left, box(x - w / 2, y - GAP - h), box(x - w / 2, y + GAP - 1)];
    // A caption stands around the thing it names, never on it: below, beside or above, then at a corner, and last at the end of a short line.
    if (isCaption(label)) {
      const whole = captionSpots(memory, label.covers, sprite), short = memory.brief && captionSpots(memory, label.covers, memory.brief);
      const mark = (boxes: readonly Box[] = []): Spot[] => boxes.map((b) => ({ ...b, isShort: true }));
      // A short caption right beside its thing reads better than a long one on a line.
      return [...whole.near, ...mark(short?.near), ...whole.far, ...mark(short?.far)];
    }
    const middle = lift ? box(x - w / 2, y - lift - h) : box(x - w / 2, y - h / 2);
    if (kind === "asset" || kind === "flow") return [middle, right, left, box(x - w / 2, y + GAP)];
    // A text at the end of a line may slide like a plate: the line still leads to its region.
    if (label.chip || label.leader) return SLIDES.map(([i, j]) => box(middle.x0 + i * w, middle.y0 + j * h));
    // The name of an area steps aside by one row or two, as long as it still stands in that area.
    const rows = (form: Sprite, isShort: boolean): Spot[] => {
      const wide = form.width - 2 * edge, high = form.height - 2 * edge, row = high + 6, most = memory.room === undefined ? 1 : (memory.room - high / 2) / row, y0 = y - lift - (lift ? high : high / 2);
      return [0, -1, 1, -2, 2].filter((n) => n === 0 || Math.abs(n) <= most).map((n) => ({ x0: x - wide / 2, y0: y0 + n * row, x1: x + wide / 2, y1: y0 + n * row + high, isShort }));
    };
    return [...rows(sprite, false), ...(memory.brief ? rows(memory.brief, true) : [])];
  }

  private paint(frame: Frame): boolean {
    const { ink, ratio } = this, step = frame.animate ? frame.dt / FADE : 1, glide = frame.animate ? 1 - Math.exp(-frame.dt / GLIDE) : 1;
    ink.setTransform(ratio, 0, 0, ratio, 0, 0);
    ink.clearRect(0, 0, this.width, this.height);
    const order = [...this.memory.values()].filter((m) => m.on || m.alpha > 0).sort((a, b) => a.label.priority - b.label.priority), start = performance.now();
    let busy = false;
    for (const m of [...order].reverse()) {
      const sprite = m.drawn;
      if (!m.on || sprite.image) continue;
      if (frame.animate && performance.now() - start > DRAWING) { busy = true; break; }
      sprite.image = sprite.draw();
    }
    // Settle how strong each label is before anything is painted. A table and its ground then come and go as one.
    for (const m of order) if (m.drawn.image) {
      const goal = m.on ? 1 : 0;
      m.alpha = Math.abs(goal - m.alpha) <= step ? goal : m.alpha + Math.sign(goal - m.alpha) * step;
      if (m.alpha !== goal) busy = true;
    }
    // The grounds come first, so none of them covers the text of another label.
    for (const m of order) if (m.isHead && m.block && m.drawn.image && m.alpha > 0) {
      ink.globalAlpha = m.alpha * Math.min(frame.shown(m.layer), 1);
      this.ground(moved(m.block, m.x, m.y), 0.17 - 0.07 * frame.mix.hex);
    }
    for (const m of order) {
      const { label, spot, drawn: sprite, drawn: { image } } = m;
      if (!image || m.alpha <= 0) continue;
      m.offX += (m.toX - m.offX) * glide;
      m.offY += (m.toY - m.offY) * glide;
      if (Math.abs(m.toX - m.offX) + Math.abs(m.toY - m.offY) > 0.4) busy = true;
      else { m.offX = m.toX; m.offY = m.toY; }
      const edge = edgeOf(label), x0 = m.x + m.offX, y0 = m.y + m.offY, box = { x0, y0, x1: x0 + sprite.width - 2 * edge, y1: y0 + sprite.height - 2 * edge };
      ink.globalAlpha = m.alpha * m.alpha * (3 - 2 * m.alpha) * (label.strong ? 1 : toneOf(m)) * Math.min(frame.shown(m.layer), 1);
      if (label.kind === "city") this.dot(m.x, m.y, label.strong);
      else if ((label.lift ?? 0) > 16 && spot === 0 && label.along === undefined) {
        // A raised name stands on its line, or hangs beside it like a flag. One that runs along a wide ribbon only keeps clear of it.
        const at = Math.round(m.x) + 0.5;
        this.hairline([at, label.align ? box.y0 + 3 : box.y1 + 1], [at, m.y]);
      }
      const tip = label.leader ? m.tip : endOf(m, box), touch = !tip && m.isUnclear && coreOf(m, box);
      if (touch) this.lead(touch, { ...box, x0: box.x0 - 3, x1: box.x1 + 3 });
      if (tip) this.lead(tip, m.block ? moved(m.block, m.x, m.y) : box);
      // Sharp on whole pixels while the map rests, and smooth between them while it moves.
      const snap = (v: number) => (frame.moving ? v : Math.round(v * ratio) / ratio);
      if (label.along === undefined) { ink.drawImage(image, snap(box.x0 - edge), snap(box.y0 - edge), sprite.width, sprite.height); continue; }
      ink.save();
      ink.translate(...beside(m, spot ? -1 : 1));
      ink.rotate(m.turn);
      ink.drawImage(image, -sprite.width / 2, -sprite.height / 2, sprite.width, sprite.height);
      ink.restore();
    }
    ink.globalAlpha = 1;
    return busy;
  }

  /** A quiet ground under a table, soft at its edge, so that no coast and no mark runs through its figures. */
  private ground({ x0, y0, x1, y1 }: Box, strength: number) {
    const { ink } = this;
    ink.fillStyle = `rgba(${HALO},${strength.toFixed(3)})`;
    for (let grow = 1; grow <= 9; grow += 2) {
      ink.beginPath();
      ink.roundRect(x0 - grow, y0 - grow, x1 - x0 + 2 * grow, y1 - y0 + 2 * grow, grow + 1);
      ink.fill();
    }
  }

  private dot(x: number, y: number, strong = false) {
    const { ink } = this;
    ink.beginPath();
    ink.arc(x, y, strong ? 3.4 : 2.7, 0, 7);
    ink.fillStyle = `rgba(${HALO},0.85)`;
    ink.fill();
    ink.beginPath();
    ink.arc(x, y, strong ? 2.3 : 1.6, 0, 7);
    ink.fillStyle = strong ? "#f1f3f4" : "#c3cacf";
    ink.fill();
  }

  /** A hairline from the edge of a label to the region it is about, as on a printed map. */
  private lead(tip: [number, number], box: Box) {
    const from = leaves(box, tip);
    if (from) this.hairline(from, tip);
  }

  /** All lines from names to things look alike: bright with a dark edge, and a dot on the thing. */
  private hairline(from: readonly [number, number], to: readonly [number, number]) {
    const { ink } = this;
    for (const [width, style] of [[3, `rgba(${HALO},0.55)`], [1, "rgba(213,219,223,0.75)"]] as const) {
      ink.lineWidth = width;
      ink.strokeStyle = ink.fillStyle = style;
      ink.beginPath();
      ink.moveTo(...from);
      ink.lineTo(...to);
      ink.stroke();
      ink.beginPath();
      ink.arc(...to, width === 3 ? 3 : 1.8, 0, 7);
      ink.fill();
    }
  }

  private measure(text: string, face: Face, weight?: string): Run {
    // The type of figures is loaded up to 500. Asked for more, the browser would smear it to look bold.
    const most = weight && face.font.includes("Mono") ? "500" : weight, font = (most ? face.font.replace(/\b[45]00\b/, most) : face.font).replace("{}", String(face.size));
    this.ruler.font = font;
    this.ruler.letterSpacing = `${((face.spaced ?? 0) * face.size).toFixed(2)}px`;
    // The browser adds the space after the last letter too. Without this, wide names would sit off centre.
    return { text, face, font, width: this.ruler.measureText(text).width - (face.spaced ?? 0) * face.size };
  }

  /** Set a label once: its size now, its picture with the halo when it is first needed. Moving it costs one copy. */
  private sprite(label: Label): Sprite {
    const { kind, text, detail = "", mark = "", strong = false, align = "center", along, chip = false, spread = 0 } = label, turned = along !== undefined;
    const key = [kind, text, detail, mark, strong, align, turned, chip, spread].join("|"), found = this.sprites.get(key);
    if (found) return found;
    const { main: usual, second, above = second, capitals, halo = 1, grows: [larger, wider] = [0, 0] } = LOOKS[kind];
    const main: Face = { ...usual, size: usual.size * (1 + larger * spread), spaced: (usual.spaced ?? 0) + wider * spread }, face = strong ? { ...main, ink: "#ffffff" } : main;
    const row = (words: string, f: Face, weight?: string): Run[] => {
      const [code, rest] = words.includes("  ") ? words.split("  ", 2) as [string, string] : ["", words];
      return [...(code ? [this.measure(code, CODE)] : []), ...(rest || !code ? [this.measure(rest, f, weight)] : [])];
    };
    const widthOf = (runs: Run[]) => runs.reduce((sum, r) => sum + r.width, 0) + SPACE * Math.max(runs.length - 1, 0);
    const [top, name] = text.includes("\n") ? text.split("\n", 2) as [string, string] : ["", text];
    // A large figure is read first and its unit second, so the unit is small.
    const [figure, unit] = kind === "figure" ? name.split("\u00a0") as [string, string?] : [name];
    const first = [...row(capitals ? figure.toUpperCase() : figure, face, strong ? "600" : undefined), ...(unit ? [this.measure(unit, second)] : [])], over = top ? row(top, above) : [], under = detail ? detail.split("\n").map((line, i) => [this.measure(line, i ? QUIET : second)]) : [];
    const lead = mark && !chip ? 11 : 0, wide = widthOf(first) + lead, padding = chip ? CHIP : { x: 0, y: 0, bar: 0 }, side = EDGE + padding.x, bar = mark ? padding.bar : 0;
    const head = top ? Math.ceil(above.size * 1.36) : 0, high = Math.ceil(main.size * 0.95), low = under.reduce((sum, [run]) => sum + Math.ceil(run!.face.size * 1.32), 0);
    const width = Math.ceil(Math.max(wide, widthOf(over), ...under.map(widthOf))) + 2 * side + bar, height = head + high + low + 2 * (EDGE + padding.y);

    const draw = () => {
      const image = document.createElement("canvas"), ratio = this.ratio * (turned ? 2 : 1); // Turned text is resampled, so it needs more to work with.
      image.width = Math.ceil(width * ratio);
      image.height = Math.ceil(height * ratio);
      // Drawn by the processor: the graphics chip's store of letters breaks when many small canvases ask for text at once.
      const ink = image.getContext("2d", { willReadFrequently: true })!;
      ink.scale(ratio, ratio);
      ink.lineJoin = "round";
      if (chip) {
        ink.beginPath();
        ink.roundRect(EDGE, EDGE, width - 2 * EDGE, height - 2 * EDGE, 2.5);
        ink.clip();
        ink.fillStyle = `rgba(${HALO},${strong ? 0.86 : 0.72})`;
        ink.fillRect(0, 0, width, height);
        if (mark) { ink.fillStyle = mark; ink.fillRect(EDGE, EDGE, bar, height); }
      }
      const start = (w: number) => (chip || align === "left" ? side + bar : align === "right" ? width - side - w : (width - w) / 2);
      const passes = chip ? ["ink"] as const : ["halo", "rim", "ink"] as const;
      const write = (runs: Run[], from: number, base: number) => {
        for (const pass of passes) {
          let x = from;
          for (const { text: words, face: f, font, width: w } of runs) {
            ink.font = font;
            ink.letterSpacing = `${((f.spaced ?? 0) * f.size).toFixed(2)}px`;
            if (pass === "ink") { ink.fillStyle = f.ink; ink.fillText(words, x, base); }
            else {
              ink.lineWidth = pass === "halo" ? 6 : 3;
              ink.strokeStyle = `rgba(${HALO},${(pass === "halo" ? 0.3 : strong ? 0.95 : 0.78) * halo})`;
              ink.strokeText(words, x, base);
            }
            x += w + SPACE;
          }
        }
      };
      const x = start(wide), roof = EDGE + padding.y, base = roof + head + high - Math.round(main.size * 0.14);
      if (over.length) write(over, start(widthOf(over)), roof + Math.round(above.size * 0.84));
      under.reduce((y, line) => { const next = y + Math.round(line[0]!.face.size * 1.28); write(line, start(widthOf(line)), next); return next; }, base);
      write(first, x + lead, base);
      if (mark && !chip) {
        ink.beginPath();
        ink.arc(x + 3.5, base - main.size * 0.34, 3.4, 0, 7);
        ink.fillStyle = mark;
        ink.strokeStyle = `rgba(${HALO},0.9)`;
        ink.lineWidth = 2.5;
        ink.stroke();
        ink.fill();
      }
      return image;
    };
    const sprite: Sprite = { width, height, head: over.length ? widthOf(over) : wide, foot: under.length ? widthOf(under.at(-1)!) : wide, used: this.round, draw, image: null };
    this.sprites.set(key, sprite);
    if (this.sprites.size > SPRITES) for (const [k, s] of this.sprites) if (this.round - s.used > 30) this.sprites.delete(k);
    return sprite;
  }
}

/**
 * True when the name of an asset tells the city too, so one of the two is enough. Far away that also holds for a refining
 * centre such as "Houston and Texas City" or "San Francisco Bay". Close up a plant and its city are two different things.
 */
export const tells = (asset: string, city: string, scale: number) =>
  asset === city || (scale < 1 && asset.split(" and ").some((part) => part === city || part.startsWith(`${city} `)));

/**
 * Where the hairline of a caption that stands apart ends: on the thing itself, so there is no doubt which one it names.
 * Null where the two stand side by side, and for all other labels.
 */
function endOf({ label, x, y }: Memory, box: Box): [x: number, y: number] | null {
  if (!isCaption(label)) return null;
  const [, up, down] = label.covers, at = Math.round(Math.min(box.x1 - CORNER, Math.max(box.x0 + CORNER, x))) + 0.5;
  return box.y0 > y + down + FAR / 2 ? [at, y + down * 0.4] : box.y1 < y - up - FAR / 2 ? [at, y - up * 0.55] : null;
}

/** A point well inside the thing, on the side of the name, for the short line of a name right beside it. The corners of its box may be empty: many a plant stands turned. */
function coreOf({ label, x, y }: Memory, { x0, y0, x1, y1 }: Box): [x: number, y: number] | null {
  if (!isCaption(label)) return null;
  const [side, up, down] = label.covers, dx = (x0 + x1) / 2 - x, dy = (y0 + y1) / 2 - y, inside = Math.min(1, 0.45 / Math.hypot(dx / side, dy / (dy < 0 ? up : down)));
  return [x + dx * inside, y + dy * inside];
}

/** Boxes around a thing for its caption in one form: right beside it, and farther out at the end of a line. */
function captionSpots({ x, y }: Memory, [side, up, down]: NonNullable<Label["covers"]>, { width, height, head, foot: base }: Sprite): { near: Box[]; far: Box[] } {
  const w = width - 2 * EDGE, h = height - 2 * EDGE, box = (x0: number, y0: number): Box => ({ x0, y0, x1: x0 + w, y1: y0 + h });
  const right = x + side + ROOM.x + 1, left = x - side - ROOM.x - 1 - w, top = y - up, foot = y + down, level = (top + foot) / 2, mid = level - h / 2;
  const low = foot + ROOM.y + 1, high = top - ROOM.y - 1 - h, [middle, start, end] = [x - w / 2, x - side, x + side - w] as const;
  // At the end of a line a name may slide, but the line always meets the text of the row next to it.
  const sent = (y0: number, row: number) => [0, 1, -1].map((way) => box(middle + way * Math.max(0, row / 2 - CORNER), y0));
  return {
    near: [
      box(middle, low), box(right, mid), box(left, mid), box(middle, high),
      box(start, low), box(end, low), box(right, foot - h), box(left, foot - h), box(right, top), box(left, top), box(start, high), box(end, high),
      box(right, level), box(left, level), box(right, level - h), box(left, level - h),
      box(right, low), box(left, low), box(right, high), box(left, high),
    ],
    far: SENDS.flatMap((from, k) => (side < from ? [] : [...sent(low + FAR * (k + 1), head), ...sent(high - FAR * (k + 1), base)])),
  };
}

/** Middle of a turned label: on one side of its anchor, or on the other. */
function beside({ label: { lift = 0 }, sprite, x, y, turn }: Memory, side: number): [number, number] {
  const away = side * (lift + sprite.height / 2 - EDGE);
  return [x + Math.sin(turn) * away, y - Math.cos(turn) * away];
}

/** Large letters need less tone to be read. The name of a state then stays behind the plants in it. */
function toneOf({ label: { kind, spread = 0 }, drawn, brief }: Memory): number {
  const { opacity = 1, grows } = LOOKS[kind];
  return opacity * (1 - (grows?.[2] ?? 0) * (drawn === brief ? 0 : spread));
}

/** True when two rounds of labels say the same thing. A layer that returns the same array costs one comparison. */
function sameLists(a: readonly (readonly Label[])[], b: readonly (readonly Label[])[]) {
  return a.length === b.length && a.every((list, i) => list === b[i] || (list.length === b[i]!.length && list.every((label, k) => {
    const other = b[i]![k]!;
    return label === other || (label.id === other.id && label.text === other.text && label.detail === other.detail && label.short === other.short && label.x === other.x && label.y === other.y
      && label.z === other.z && label.lift === other.lift && label.away === other.away && label.priority === other.priority && label.mark === other.mark && label.strong === other.strong && label.chip === other.chip && label.leader?.join() === other.leader?.join());
  })));
}
