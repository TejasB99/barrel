import { refinerySize } from "../engine/detail";
import type { Copy } from "./batch";
import { MODELS, type ModelId } from "./models";
import { PLATE_TOP } from "./models/process";

/**
 * Plot plans. `plant()` turns the capacities a refinery reports into miniatures and their places: process units in
 * blocks along pipe racks, tanks to one side, buildings at the gate, the flare at a distance.
 *
 *   const plan = plant(refinery);              // The record from /api/map/refineries fits as it is.
 *   for (const { model, copy } of compose(plan.parts, { x, y, ground, size: plan.size, turn: plan.turn })) ...
 *
 * `works.ts` does the second step for many plants at once.
 *
 * Only units that are reported are drawn, and larger units take more ground. Everything else (order, tanks, racks,
 * buildings, flare) is illustrative. The same refinery always gets the same plan.
 */
export interface Units {
  id: string;
  /** Crude distillation, in barrels a day. */
  capacity_bcd: number;
  /** Barrels a day by unit: vacuum, catalytic_cracking, coking, hydrocracking, desulfurization, reforming, ... */
  units_bsd: Readonly<Record<string, number>>;
  /** Million cubic feet a day. */
  hydrogen_mmcfd?: number | null;
  /** Short tons a day. */
  sulfur_std?: number | null;
}

/** One miniature of a plan. Positions and sizes are shares of the plan's circle, which has radius 1. */
export interface Part {
  model: ModelId;
  x: number;
  y: number;
  z?: number;
  size: number;
  turn?: number;
  stretch?: number;
  fill?: number;
  /** Name of the reported unit this part stands for, for example "coking". Parts without one are illustrative. */
  unit?: string;
  /** Carries the red beacon in a scenario. One part in each picture does. */
  beacon?: boolean;
  /** Show only while the whole plan is this many pixels wide. */
  between?: readonly [number, number];
}

export interface Plan {
  /** Size of the whole plant for `Copy.size`. Its area follows crude capacity. */
  size: number;
  /** A turn that shows the plant well to a reader who looks north. */
  turn: number;
  parts: Part[];
}

/** Below this width, in pixels, a plant is drawn as a few large parts: fine detail would only be noise. */
const FEW = 72;
const FULL: readonly [number, number] = [FEW, 1e9], SIMPLE: readonly [number, number] = [0, FEW];

interface Kind {
  unit: string;
  model: ModelId;
  /** Capacity of one train at size 1. */
  usual: number;
  /** A larger capacity is split over several trains side by side. */
  most: number;
  trains?: number;
}

/** What each reported unit looks like. Capacities in thousand b/d, hydrogen in million cubic feet, sulfur in short tons. */
const KINDS: readonly Kind[] = [
  { unit: "crude", model: "crude", usual: 200, most: 330, trains: 2 },
  { unit: "vacuum", model: "vacuum", usual: 130, most: 1e9 },
  { unit: "coking", model: "coker", usual: 42, most: 50, trains: 4 },
  { unit: "catalytic_cracking", model: "cracker", usual: 85, most: 1e9 },
  { unit: "hydrocracking", model: "hydro", usual: 75, most: 1e9 },
  { unit: "desulfurization", model: "hydro", usual: 170, most: 260, trains: 2 },
  { unit: "reforming", model: "reformer", usual: 70, most: 1e9 },
  { unit: "alkylation", model: "alky", usual: 32, most: 1e9 },
  { unit: "isomerization", model: "isom", usual: 32, most: 1e9 },
  { unit: "aromatics", model: "isom", usual: 40, most: 1e9 },
  { unit: "lubricants", model: "hydro", usual: 45, most: 1e9 },
  { unit: "visbreaking", model: "vacuum", usual: 45, most: 1e9 },
  { unit: "asphalt", model: "asphalt", usual: 32, most: 1e9 },
  { unit: "hydrogen", model: "hydrogen", usual: 130, most: 1e9 },
  { unit: "sulfur", model: "sulfur", usual: 900, most: 1e9 },
];

/** Reported capacities in the units of `KINDS`. */
function reported({ capacity_bcd, units_bsd, hydrogen_mmcfd, sulfur_std }: Units): Record<string, number> {
  const out: Record<string, number> = { crude: capacity_bcd / 1000, hydrogen: hydrogen_mmcfd ?? 0, sulfur: sulfur_std ?? 0 };
  for (const [unit, v] of Object.entries(units_bsd)) out[unit] = v / 1000;
  return out;
}

/** Repeatable dice: the same text always rolls the same numbers, from 0 to 1. */
function dice(text: string) {
  let s = 2166136261;
  for (let i = 0; i < text.length; i++) s = Math.imul(s ^ text.charCodeAt(i), 16777619);
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A process unit on its plot, `wide` by `deep`, still without a place. The yard for stores has no unit. */
interface Block { unit?: string; model: ModelId; size: number; wide: number; deep: number }
interface Column { wide: number; deep: number; blocks: Block[] }
interface Row { wide: number; deep: number; columns: Column[] }

/** Ground between neighbours, and between two rows: a pipe rack or a road runs there. */
const GAP = 0.012, ALLEY = 0.058;

function blocks(capacity: Record<string, number>): Block[] {
  const out: Block[] = [];
  for (const { unit, model, usual, most, trains = 1 } of KINDS) {
    const total = capacity[unit] ?? 0;
    if (!(total > 0)) continue;
    const count = Math.min(trains, Math.ceil(total / most));
    // Area follows capacity. Very small units stay large enough to be seen.
    const size = Math.min(1.35, Math.max(0.56, Math.sqrt(total / count / usual))), [w, d] = MODELS[model].plot;
    for (let i = 0; i < count; i++) out.push({ unit, model, size, wide: 2 * w * size, deep: 2 * d * size });
  }
  return out;
}

/** Rows of blocks at one scale, or null when they need more ground. Small blocks share a column. */
function shelve(all: readonly Block[], scale: number, wide: number, deep: number): Row[] | null {
  const rows: Row[] = [];
  for (const block of all) {
    const w = block.wide * scale, d = block.deep * scale;
    if (w > wide) return null;
    const put = rows.some((row) => {
      const column = row.columns.find((c) => c.deep + GAP + d <= row.deep && row.wide + Math.max(0, w - c.wide) <= wide);
      if (column) {
        row.wide += Math.max(0, w - column.wide);
        column.wide = Math.max(w, column.wide);
        column.deep += GAP + d;
        column.blocks.push(block);
      } else if (row.wide + GAP + w <= wide) {
        row.wide += GAP + w;
        row.deep = Math.max(row.deep, d);
        row.columns.push({ wide: w, deep: d, blocks: [block] });
      } else return false;
      return true;
    });
    if (!put) rows.push({ wide: w, deep: d, columns: [{ wide: w, deep: d, blocks: [block] }] });
    if (rows.reduce((sum, row) => sum + row.deep, (rows.length - 1) * ALLEY) > deep) return null;
  }
  return rows;
}

/** Straight run of pipe rack or road, from end to end in pieces that keep their proportions. */
function run(model: "rack" | "road", x0: number, x1: number, y: number, size: number, upright = false): Part[] {
  const n = Math.max(1, Math.round((x1 - x0) / (2 * size))), step = (x1 - x0) / n;
  return Array.from({ length: n }, (_, i) => {
    const at = x0 + step * (i + 0.5);
    return { model, x: upright ? y : at, y: upright ? at : y, size, stretch: step / (2 * size), ...(upright && { turn: Math.PI / 2 }) };
  });
}

/** Rectangular ground plate, paved or of gravel. All plates of a plan are sunk so that their tops lie level. */
const plate = (x0: number, y0: number, x1: number, y1: number, model: "yard" | "apron" = "yard"): Part => {
  const size = (y1 - y0) / 1.4;
  return { model, x: (x0 + x1) / 2, y: (y0 + y1) / 2, z: FLOOR - PLATE_TOP * size, size, stretch: (x1 - x0) / (y1 - y0) };
};
/** Height of the ground plates. Everything on them starts here. */
const FLOOR = 0.012;
const onPlate = (parts: Part[]) => parts.map((p) => ({ ...p, z: p.z ?? FLOOR }));

/** The few large parts that still read when the whole plant is as small as a fingernail. */
function simple(capacity: Record<string, number>, roll: () => number, side: number): Part[] {
  const has = (unit: string) => (capacity[unit] ?? 0) > 0;
  const first: ModelId = has("crude") ? "crude" : has("hydrocracking") || has("desulfurization") ? "hydro" : "alky";
  const second: ModelId | null = has("coking") ? "coker" : has("catalytic_cracking") ? "cracker" : has("vacuum") ? "vacuum" : has("reforming") ? "reformer" : null;
  const third: ModelId | null = has("coking") && has("catalytic_cracking") ? "cracker" : has("alkylation") && first !== "alky" ? "alky" : null;
  const parts: Part[] = [plate(-0.8, -0.56, 0.8, 0.56), { model: first, x: side * 0.27, y: 0.24, size: 0.58 }];
  // The second unit stands in front.
  if (second === "coker") parts.push({ model: second, x: side * 0.4, y: -0.305, size: 0.3 });
  else if (second) parts.push({ model: second, x: side * 0.4, y: -0.29, size: 0.44 });
  if (second === "coker" && third) parts.push({ model: third, x: side * -0.06, y: -0.33, size: 0.32 });
  const tanks: ModelId[] = ["tank", "coneTank", "tank", "domeTank"], start = Math.floor(roll() * 4);
  const spots: (readonly [number, number, number])[] = [[-0.52, 0.27, 0.36], [-0.57, -0.24, 0.3], ...(third && second === "coker" ? [] : [[-0.16, -0.32, 0.22]] as const), ...(second ? [] : [[0.3, -0.32, 0.26]] as const)];
  spots.forEach(([x, y, size], i) => parts.push({ model: tanks[(i + start) % 4]!, x: side * x, y, size, fill: 0.5 + 0.4 * roll() }));
  return [...onPlate(parts), { model: "flare", x: side * -0.4, y: 0.68, size: 0.3 }];
}

interface Site { hx: number; hy: number; border: number; order: readonly Block[]; rows: Row[]; scale: number }

/** Margin inside the plates, room for the road along the front, and for the pipe rack beside the tanks. */
const EDGE = 0.02, FRONT = 0.05, SPINE = 0.052;

/** Half widths of the plates to try. A plant with few units lies on a flat strip, or most of its ground would be empty. */
const WIDE = [0.74, 0.765, 0.79, 0.815, 0.84], FLAT = [0.92, 0.9, 0.88, 0.86, 0.83, 0.79, 0.74];
/** Sizes to try for the yard for stores, on ground that the units leave over. */
const YARD = [0.25, 0.22, 0.19, 0.16];

/**
 * Proportions of the plates, and the arrangement on them, that let the units be largest. A few orders are tried for each
 * of a few proportions. `share` is the part of the width that belongs to the process units.
 */
function lay(all: readonly Block[], roll: () => number, share: number): Site {
  const pack = (order: readonly Block[], scale: number, hx: number, hy: number, border: number) => shelve(order, scale, hx - EDGE - border - SPINE, 2 * hy - 2 * EDGE - FRONT);
  let best: Site | null = null;
  for (const hx of all.length > 3 ? WIDE : FLAT) {
    const hy = Math.sqrt(0.968 - hx * hx), border = hx - 2 * hx * share;
    for (let attempt = 0; attempt < 5; attempt++) {
      // Deep blocks go first in all orders: that wastes least.
      const order = all.map((b) => ({ b, key: b.deep * (attempt ? 1 + 0.7 * roll() : 1) })).sort((p, q) => q.key - p.key).map(({ b }) => b);
      // Go up from the best so far: most orders fail at once.
      for (let scale: number = best ? best.scale * 1.015 : 0.05; scale < 0.5; scale *= 1.015) {
        const rows = pack(order, scale, hx, hy, border);
        if (!rows) break;
        best = { hx, hy, border, order, rows, scale };
      }
    }
  }
  if (!best) throw new Error("A plan needs at least one process unit.");
  // The yard for stores comes last, so it never takes ground from a unit.
  const { order, scale, hx, hy, border } = best, [w, d] = MODELS.stores.plot;
  for (const own of YARD) {
    const size = own / scale, rows = pack([...order, { model: "stores", size, wide: 2 * w * size, deep: 2 * d * size }], scale, hx, hy, border);
    if (rows) { best.rows = rows; break; }
  }
  const height = (row: Row) => Math.max(...row.columns.flatMap((c) => c.blocks.map((b) => (TALL[b.model] ?? 1) * b.size)));
  best.rows.sort((p, q) => height(q) - height(p)); // Tall rows at the back, so they hide nothing.
  return best;
}

/** Process units, racks and roads, in the rectangle from x0 to x1 and y0 to y1. */
function process({ rows, scale }: Site, roll: () => number, [x0, y0, x1, y1]: readonly [number, number, number, number]): Part[] {
  const wide = x1 - x0, slack = y1 - y0 - rows.reduce((sum, row) => sum + row.deep, (rows.length - 1) * ALLEY), parts: Part[] = [];
  const more = Math.min(slack / rows.length, 0.04), alley = ALLEY + more;
  let y = y1 - (slack - more * (rows.length - 1)) / 2;
  rows.forEach((row, r) => {
    // Neighbours change places from plant to plant.
    const columns = row.columns.map((c) => ({ c, at: roll() })).sort((a, b) => a.at - b.at).map(({ c }) => c);
    const air = Math.min((wide - row.wide) / Math.max(1, columns.length), 0.06);
    let x = x0 + (wide - row.wide - air * (columns.length - 1)) * (r % 2 ? 0.75 : 0.25);
    for (const column of columns) {
      let top = y;
      for (const block of column.blocks) {
        const d = block.deep * scale;
        parts.push({ model: block.model, x: x + column.wide / 2, y: top - d / 2, size: block.size * scale, ...(block.unit && { unit: block.unit }) });
        top -= d + GAP;
      }
      x += column.wide + GAP + air;
    }
    y -= row.deep;
    if (r + 1 < rows.length) parts.push(...run(r % 2 ? "road" : "rack", x0, x1, y - alley / 2, r % 2 ? 0.3 : 0.27));
    y -= alley;
  });
  return parts;
}

/** Tanks in their bunds, in a grid of cells. Some cells hold four small ones, some a pressure sphere. */
function farm(kbd: number, gases: boolean, roll: () => number, [x0, y0, x1, y1]: readonly [number, number, number, number]): Part[] {
  const wide = x1 - x0, deep = y1 - y0, wanted = Math.min(15, Math.max(4, Math.round(4 + kbd / 42)));
  const cell = Math.sqrt((wide * deep) / wanted), across = Math.max(1, Math.round(wide / cell)), down = Math.max(1, Math.round(deep / cell));
  const w = wide / across, d = deep / down, room = Math.min(w, d), parts: Part[] = [];
  const shapes: ModelId[] = ["tank", "tank", "tank", "coneTank", "coneTank", "domeTank"];
  const pick = () => shapes[Math.floor(roll() * shapes.length)]!, quarter = () => (Math.floor(roll() * 4) * Math.PI) / 2;
  const spheres = new Set<number>(gases ? [Math.floor(roll() * down) * across] : []);
  for (let i = 0; i < across * down; i++) {
    const x = x0 + w * ((i % across) + 0.5), y = y1 - d * (Math.floor(i / across) + 0.5), luck = roll();
    if (spheres.has(i)) {
      const s = (room * 0.44) / 0.6 / 1.5, step = room * 0.24;
      for (const [sx, sy] of [[-step, step * 0.9], [step, step * 0.9], [0, -step]] as const) parts.push({ model: "sphere", x: x + sx, y: y + sy, size: s * 0.72 });
    } else if (luck < 0.2 && room > 0.2) {
      const s = (room * 0.235) / 0.7, step = room * 0.245, model = pick();
      for (const sx of [-step, step]) for (const sy of [-step, step]) parts.push({ model, x: x + sx, y: y + sy, size: s, turn: quarter(), fill: 0.3 + 0.65 * roll() });
    } else parts.push({ model: pick(), x, y, size: (room * (0.4 + 0.09 * roll())) / 0.7, turn: quarter(), fill: 0.3 + 0.65 * roll() });
  }
  return parts;
}

/** Approximate height of a model at size 1, to find the tallest part of a plan. */
const TALL: Partial<Record<ModelId, number>> = { crude: 2.05, coker: 2.2, cracker: 1.85, vacuum: 1.65, alky: 1.75, isom: 1.7, hydro: 1.4, reformer: 1.5, hydrogen: 1.45, sulfur: 1.45, asphalt: 0.9, stores: 0.26 };
const crown = (parts: Part[]) => {
  const height = (p: Part) => (TALL[p.model] ?? 0) * p.size, top = parts.reduce((a, b) => (height(b) > height(a) ? b : a));
  top.beacon = true;
  return parts;
};

/** Plot plan of a refinery from the capacities it reports. */
export function plant(units: Units): Plan {
  const capacity = reported(units), roll = dice(units.id), kbd = capacity.crude!, all = blocks(capacity);
  const side = roll() < 0.5 ? 1 : -1, size = refinerySize(kbd), turn = -side * (0.3 + 0.35 * roll());
  const flip = (list: Part[]) => list.map((p) => ({ ...p, x: side * p.x }));

  // Process on paved ground to one side, tanks on gravel to the other, a pipe rack between them and a road along the front.
  if (!all.length) throw new Error(`Refinery "${units.id}" reports no capacity.`);
  const share = all.length <= 1 ? 0.42 : all.length <= 3 ? 0.54 : all.length <= 6 ? 0.64 : all.length <= 9 ? 0.71 : 0.75, site = lay(all, roll, share), { hx, hy, border } = site;
  const low = -hy + FRONT + EDGE, high = hy - EDGE, plates = [plate(border, -hy, hx, hy), plate(-hx, -hy, border, hy, "apron")];
  const standing = [
    ...process(site, roll, [border + SPINE, low, hx - EDGE, high]),
    ...run("rack", low, high, border + SPINE / 2, 0.24, true),
    ...farm(kbd, (capacity.alkylation ?? 0) + (capacity.isomerization ?? 0) > 0, roll, [-hx + EDGE, low, border - EDGE / 2, high]),
    ...run("road", -hx + EDGE, hx - EDGE, -hy + EDGE + 0.012, 0.42),
  ];

  // Gate with the control room and the cooling towers.
  const deep = kbd > 60 ? 0.115 : 0.1, wide = Math.min(Math.sqrt(0.985 ** 2 - (hy + 2 * deep) ** 2), 0.56), room = (deep * 0.86) / 0.5;
  const towers = kbd > 260 ? 2 : 1, tower = Math.min((deep * 0.84) / 0.34, 0.24, (2 * wide - 1.6 * room - 0.09) / (1.86 * towers));
  plates.push(plate(-wide, -hy - 2 * deep, wide, -hy, "apron")); // Not paved: paved plates carry the haze that hangs over a whole plant.
  standing.push({ model: "control", x: 0.025 - wide + 0.8 * room, y: -hy - deep, size: room });
  for (let i = 0; i < towers; i++) standing.push({ model: "cooling", x: wide - 0.025 - (0.9 + 1.86 * i) * tower, y: -hy - deep, size: tower });

  // Flares stand apart, behind the plant, on the land itself.
  const flare = 0.17 + Math.min(0.06, kbd / 6000), back = hy + 0.04 + 0.4 * flare, off = Math.min(0.42, Math.sqrt(0.975 ** 2 - (back + 0.4 * flare) ** 2) - 0.4 * flare);
  const flares: Part[] = [{ model: "flare", x: -off, y: back, size: flare }];
  if (kbd > 330) flares.push({ model: "flare", x: -off + 0.86 * flare, y: back, size: flare * 0.86 });

  const parts = flip([...plates, ...onPlate(standing), ...flares]);
  for (const p of crown(parts)) p.between = FULL;
  const few = crown(simple(capacity, dice(units.id + "/simple"), side));
  for (const p of few) p.between = SIMPLE;
  return { size, turn, parts: [...parts, ...few] };
}

/** Where a whole plan goes, and the state all its parts share. */
export type Place = Pick<Copy, "x" | "y" | "ground" | "size"> & Partial<Pick<Copy, "turn" | "lamps" | "alarm" | "ghost" | "highlight" | "from" | "to">>;

/** Place the parts of a plan relative to its centre and turn. Each answer goes to the batch of its model. */
export function compose(parts: readonly Part[], { size, turn = 0, alarm, ...shared }: Place): { model: ModelId; copy: Copy }[] {
  const c = Math.cos(turn) * size, s = Math.sin(turn) * size;
  return parts.map(({ model, x, y, z = 0, size: own, turn: extra = 0, stretch, fill, beacon, between }) => ({
    model,
    copy: {
      ...shared, size: own * size, turn: turn + extra, shift: [x * c - y * s, x * s + y * c, z * size] as const, whole: size,
      ...(stretch !== undefined && { stretch }), ...(fill !== undefined && { fill }), ...(between && { between }),
      ...(alarm !== undefined && { alarm: beacon ? alarm : 0 }),
    },
  }));
}
