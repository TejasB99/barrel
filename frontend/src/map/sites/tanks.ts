import type { ModelId } from "../miniatures/models";
import { dice, type SitePart } from "./points";

/**
 * Tank farms the way they look from the air: blocks of equal tanks, lit roads between the blocks, a pipe rack along the
 * front, and a pump house with the control room at the gate. The ground of a farm follows the reported storage capacity.
 * What stands on it is illustrative: no source gives the layout of every site.
 */

/** Half the width of a farm against the plant of 300,000 b/d. Area follows capacity between the two limits. */
export const farmSize = (bbl: number | undefined) => (bbl ? Math.min(0.95, Math.max(0.16, 0.9 * Math.sqrt(bbl / 10e6))) : 0.16);

/** Blocks, tanks, and width against depth, from a capacity in barrels. A site without a known capacity gets one tank. */
const PLANS: readonly (readonly [bbl: number, blocks: number, tanks: number, shape: number])[] = [
  [15e6, 5, 22, 1.25], [6.5e6, 4, 17, 1.15], [3e6, 3, 12, 1.3], [1.4e6, 2, 8, 1.2], [600e3, 2, 6, 1.5], [150e3, 1, 4, 1], [0, 1, 2, 2],
];
/** Tanks of one block are alike, and those of the next block are larger or smaller. */
const SIZES = [1.26, 1, 0.8];

export type Content = "crude" | "products" | "gases";
const ROOFS: Record<Content, readonly ModelId[]> = {
  // Crude stands under floating roofs. Fuels that give off little vapour stand under fixed ones.
  crude: ["tank"], products: ["tank", "coneTank", "domeTank", "coneTank"], gases: ["sphere"],
};

/** Thickness of the ground plate, in shares of the site's circle. What stands on it starts there. */
export const FLOOR = 0.014;
const PLATE_TOP = 0.012;
export const plate = (x0: number, y0: number, x1: number, y1: number, model: "yard" | "apron" = "apron"): SitePart => {
  const size = (y1 - y0) / 1.4;
  return { model, x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: FLOOR - PLATE_TOP * size, size, stretch: (x1 - x0) / (y1 - y0) };
};

/** A rectangle inside the farm's circle, which has radius 1. */
type Plot = readonly [x0: number, y0: number, x1: number, y1: number];
/** Room for a road with its lamps, half the length of one piece of road and of pipe rack, and bare ground along the edge. */
const LANE = 0.085, ROAD = 0.62, RACK = 0.3, RIM = 0.025;
/** The gate is a small paved plate in front of the farm: its depth, half its width, and its place left or right of the middle. */
const GATE = { deep: 0.2, half: 0.31, aside: 0.31 };

/** Cut a plot into blocks, each time across its longer side, with a road in the cut. */
function divide(plot: Plot, count: number, roll: () => number, roads: SitePart[]): Plot[] {
  if (count < 2) return [plot];
  const [x0, y0, x1, y1] = plot, isWide = x1 - x0 > y1 - y0, first = roll() < 0.5 ? Math.ceil(count / 2) : Math.floor(count / 2);
  const [from, to] = isWide ? [x0, x1] : [y0, y1], at = from + (to - from) * (first / count + 0.12 * (roll() - 0.5)), long = isWide ? y1 - y0 : x1 - x0;
  roads.push({ model: "road", x: isWide ? at : (x0 + x1) / 2, y: isWide ? (y0 + y1) / 2 : at, z: FLOOR, size: ROAD, stretch: long / (2 * ROAD), turn: isWide ? Math.PI / 2 : 0 });
  const low = at - LANE / 2, high = at + LANE / 2;
  return [...divide(isWide ? [x0, y0, low, y1] : [x0, y0, x1, low], first, roll, roads), ...divide(isWide ? [high, y0, x1, y1] : [x0, high, x1, y1], count - first, roll, roads)];
}

/** Tanks narrower than this many pixels, with their yards, are noise. So a farm that small on the screen has fewer and larger ones. */
const LEAST = 6.2;
/** Width in pixels from which four tanks stand for a farm instead of one, and two blocks instead of four tanks. Before that, eight tanks would look like buttons. */
const FOUR = 17, HALF = 50;
/** Share of their light that the few tanks of a small picture keep. At full light their tops turn as pale as paper. */
const DIM = 0.45;
/** From far away refineries are drawn smaller than close up. The simple forms leave room round them, so that a farm does not outgrow them. */
const SMALLER = 0.84;
const shrink = (parts: readonly SitePart[], by: number) => parts.map((p) => ({ ...p, x: p.x * by, y: p.y * by, z: (p.z ?? 0) * by, size: p.size * by }));
const show = (parts: readonly SitePart[], from: number, to: number, lamps = 1) => parts.map((p): SitePart => ({ ...p, between: [from, to], lamps }));

/** Parts of a farm. They change with its width on the screen: one tank, then four, then two blocks of a large farm, then the whole. */
export function farm(id: string, bbl: number | undefined, holds: Content, gases = false): SitePart[] {
  const roll = dice(id), roofs = ROOFS[holds], roof = () => roofs[Math.floor(roll() * roofs.length)]!, quarter = () => (Math.floor(roll() * 4) * Math.PI) / 2, fill = () => 0.08 + 0.6 * roll();
  const one: SitePart = { model: roof(), x: 0, y: 0, z: FLOOR, size: 0.72, turn: quarter(), fill: fill(), beacon: true };
  if (!bbl) return [{ ...one, lamps: 0.7 }, { ...plate(-0.62, -0.58, 0.62, 0.58), between: [14, 1e9] }];

  /** Blocks of tanks with roads between them, on one plate. The whole form of a large farm also has a pipe rack along its front, and a gate. */
  const lay = (count: number, tanks: number, shape: number, hasGate: boolean, floor: "yard" | "apron") => {
    const long = (hasGate ? 0.95 : 1) / Math.hypot(shape, 1), w = shape * long, y0 = hasGate ? 0.07 - long : -long, y1 = y0 + 2 * long, parts: SitePart[] = [plate(-w, y0, w, y1, floor)], roads: SitePart[] = [];
    const blocks = divide([RIM - w, y0 + (hasGate ? LANE : RIM), w - RIM, y1 - RIM], count, roll, roads), areaOf = ([a, b, c, e]: Plot) => (c - a) * (e - b);
    const cell = Math.sqrt(blocks.reduce((sum, b) => sum + areaOf(b), 0) / tanks), start = Math.floor(roll() * SIZES.length), least = Math.min(...blocks.map(areaOf));
    let finest = cell;
    blocks.forEach((block, i) => {
      const [bx, by, cx, cy] = block, step = cell * (count > 1 ? SIZES[(start + i) % SIZES.length]! : 1), across = Math.max(1, Math.round((cx - bx) / step)), down = Math.max(1, Math.round((cy - by) / step));
      const model = gases && count > 1 && areaOf(block) === least ? "sphere" : roof(), room = Math.min((cx - bx) / across, (cy - by) / down), size = (room * (0.445 + 0.035 * roll())) / (model === "sphere" ? 0.6 : 0.7);
      finest = Math.min(finest, room);
      // Here and there a place is empty: farms are built in steps.
      const gap = across * down > 5 && roll() < 0.6 ? Math.floor(roll() * across * down) : -1, ball = gases && count === 1 ? Math.floor(roll() * tanks) : -1;
      for (let k = 0; k < across * down; k++) {
        if (k === gap) continue;
        parts.push({ model: k === ball ? "sphere" : model, x: bx + ((cx - bx) * ((k % across) + 0.5)) / across, y: cy - ((cy - by) * (Math.floor(k / across) + 0.5)) / down, z: FLOOR, size, turn: quarter(), fill: fill() });
      }
    });
    parts[1]!.beacon = true;
    parts.push(...roads);
    if (hasGate) {
      const pieces = Math.round(w / RACK), piece = (2 * (w - RIM)) / pieces, side = roll() < 0.5 ? -1 : 1, { deep, half, aside } = GATE, yard = plate(side * aside - half, y0 - deep, side * aside + half, y0, "yard");
      for (let i = 0; i < pieces; i++) parts.push({ model: "rack", x: RIM - w + piece * (i + 0.5), y: y0 + LANE / 2, z: FLOOR, size: RACK, stretch: piece / (2 * RACK) });
      parts.push(yard, { model: "pumpStation", x: side * aside - side * 0.15, y: y0 - deep / 2, z: FLOOR, size: 0.175 }, { model: "control", x: side * aside + side * 0.16, y: y0 - deep / 2, z: FLOOR, size: 0.17 });
    }
    return { parts, from: (LEAST * 2) / finest };
  };

  const [, count, tanks, shape] = PLANS.find(([from]) => bbl >= from)!, isLarge = tanks > 7, whole = lay(count, tanks, shape, isLarge, "apron");
  if (tanks <= 4) return [...show(whole.parts, whole.from, 1e9), ...show([one], 0, whole.from, DIM)];
  const four = [plate(-0.71, -0.71, 0.71, 0.71, isLarge ? "yard" : "apron"), ...([[-0.345, 0.345], [0.345, 0.345], [-0.345, -0.345], [0.345, -0.345]] as const).map(([x, y], i): SitePart => ({ model: roof(), x, y, z: FLOOR, size: 0.49, turn: quarter(), fill: fill(), beacon: i === 0 }))];
  const half = isLarge ? lay(2, 8, 1.25, false, "yard") : null, middle = half ? Math.max(half.from / SMALLER, HALF) : whole.from;
  return [
    ...show(whole.parts, whole.from, 1e9), ...(half && middle < whole.from ? show(shrink(half.parts, SMALLER), middle, whole.from, DIM) : []),
    ...show(isLarge ? shrink(four, SMALLER) : four, FOUR, Math.min(middle, whole.from), DIM), ...show([one], 0, FOUR, DIM),
  ];
}

/** A farm stands at an angle, as the refineries do, so that the reader sees two sides of it. */
export const farmTurn = (id: string) => { const roll = dice(`${id} turn`); return (roll() < 0.5 ? -1 : 1) * (0.24 + 0.34 * roll()); };
