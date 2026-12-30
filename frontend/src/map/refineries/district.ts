import { MODELS, type ModelId } from "../miniatures/models";
import { plant, type Part } from "../miniatures/plant";
import type { Refinery } from "./centres";
import { BASE_TOP } from "./skyline";

/**
 * Plan of a refinery or of a refining centre for small pictures: the kinds of unit that its plants report, as a few tall
 * blocks on one base, with tanks in front. A larger centre has more blocks, not larger ones, so a block stands for about
 * the same capacity everywhere. Only reported kinds of unit are drawn. Tanks, flares and the arrangement are illustrative.
 */
interface Kind {
  units: readonly string[];
  model: ModelId;
  /** One block for so many thousand b/d. */
  each: number;
  most: number;
  size: number;
}

/** The tallest first: they stand in the back row. */
const KINDS: readonly Kind[] = [
  { units: ["crude"], model: "skyColumns", each: 430, most: 5, size: 1.06 },
  { units: ["coking"], model: "skyDrums", each: 150, most: 3, size: 0.98 },
  { units: ["catalytic_cracking"], model: "skyCracker", each: 260, most: 3, size: 1 },
  { units: ["vacuum", "visbreaking"], model: "skyWaist", each: 900, most: 1, size: 0.92 },
  { units: ["desulfurization", "hydrocracking", "reforming", "lubricants"], model: "skyReactors", each: 1100, most: 3, size: 0.84 },
  { units: ["alkylation", "isomerization", "aromatics"], model: "skySpheres", each: 160, most: 2, size: 0.8 },
];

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

/** Reported capacities of all members, added up, in thousand b/d. */
export function combined(members: readonly Refinery[]): Record<string, number> {
  const sum: Record<string, number> = { crude: 0 };
  for (const { capacity_bcd, units_bsd } of members) {
    sum.crude! += capacity_bcd / 1000;
    for (const [unit, v] of Object.entries(units_bsd)) sum[unit] = (sum[unit] ?? 0) + v / 1000;
  }
  return sum;
}

interface Block { unit: string; model: ModelId; size: number; wide: number; deep: number }
interface Row { blocks: Block[]; wide: number; deep: number }

/** Half the width and depth of the base. It fits the circle that the layout keeps free. */
const HX = 0.87, HY = 0.52, EDGE = 0.045, GAP = 0.012;

/** Rows of blocks at one scale, the first row at the back, or null when they need more ground. */
function rowsOf(blocks: readonly Block[], scale: number, wide: number, deep: number): Row[] | null {
  const rows: Row[] = [];
  for (const block of blocks) {
    const w = block.wide * scale, d = block.deep * scale, row = rows.at(-1);
    if (w > wide) return null;
    if (row && row.wide + GAP + w <= wide) { row.blocks.push(block); row.wide += GAP + w; row.deep = Math.max(row.deep, d); } else rows.push({ blocks: [block], wide: w, deep: d });
  }
  return rows.reduce((sum, r) => sum + r.deep, (rows.length - 1) * GAP) <= deep ? rows : null;
}

/** Close up the plant stands on a slab of this height. It covers the pipelines that end below it. */
const SLAB = 0.06;

/** What a refinery or centre looks like from far away. */
export interface Drawing {
  /** Radians, anticlockwise: a turn that shows it well to a reader who looks north. */
  turn: number;
  /** A few tall blocks. */
  small: Part[];
}

/** The picture for a reader who is far away. It keeps the turn of the full plan, so a plant does not swing round when the two change places. */
export function smallPlan(id: string, members: readonly Refinery[]): Drawing {
  const small = district(id, members);
  if (members.length > 1) { const roll = dice(`${id}/turn`); return { turn: (roll() < 0.5 ? 1 : -1) * (0.1 + 0.16 * roll()), small }; }
  // `plant()` rolls the same dice first. Asking it for the turn alone would cost as much as the whole plan.
  const roll = dice(id), side = roll() < 0.5 ? 1 : -1;
  return { turn: -side * (0.3 + 0.35 * roll()), small };
}

/** The picture close up: every reported unit at its true size. A centre has none, because its plants stand there by then. */
export function fullPlan(members: readonly Refinery[]): Part[] {
  if (members.length > 1) return [];
  // `plant()` brings a small picture of its own, which is not needed here.
  return plant(members[0]!).parts.filter((p) => !p.between || p.between[0] > 0).map(({ between, ...p }) => ({ ...p, z: (p.z ?? 0) + (p.model === "flare" ? 0 : SLAB) }));
}

function district(id: string, members: readonly Refinery[]): Part[] {
  const roll = dice(id), sum = combined(members), kbd = sum.crude!;
  const blocks = KINDS.flatMap(({ units, model, each, most, size }): Block[] => {
    const total = units.reduce((t, u) => t + (sum[u] ?? 0), 0), count = total > 0 ? Math.min(most, Math.max(1, Math.round(total / each))) : 0, [w, d] = MODELS[model].plot;
    return Array.from({ length: count }, () => ({ unit: units[0]!, model, size, wide: 2 * w * size, deep: 2 * d * size }));
  });
  // A small refinery shows what defines it, and the rest close up.
  const few = blocks.slice(0, Math.max(3, Math.round(3 + kbd / 130)));
  const tall = few.filter((b) => b.model !== "skyReactors" && b.model !== "skySpheres"), low = few.filter((b) => !tall.includes(b));
  // Mix the tall kinds, so no row looks like a parade of one model.
  const mix = (list: Block[]) => list.map((b) => ({ b, at: roll() })).sort((p, q) => p.at - q.at).map(({ b }) => b);

  // Tanks take one end of the base and are as large as the blocks.
  const tanks = Math.min(9, Math.max(2, Math.round(1.6 + kbd / 230))), share = tanks > 6 ? 0.34 : tanks > 3 ? 0.3 : 0.27, border = HX - 2 * HX * (1 - share);
  const wide = HX - EDGE - border, deep = 2 * (HY - EDGE);
  let scale = 0.62, rows = rowsOf([...mix(tall), ...mix(low)], scale, wide, deep);
  while (!rows) rows = rowsOf([...mix(tall), ...mix(low)], (scale *= 0.965), wide, deep);

  const base = (2 * HY) / 1.4, floor = BASE_TOP * base, parts: Part[] = [{ model: "skyBase", x: 0, y: 0, z: 0, size: base, stretch: HX / HY }];
  const spare = (deep - rows.reduce((s, r) => s + r.deep, (rows.length - 1) * GAP)) / rows.length;
  let y = HY - EDGE;
  for (const row of rows) {
    const air = (wide - row.wide) / row.blocks.length;
    let x = border + air / 2;
    for (const block of row.blocks) {
      const w = block.wide * scale;
      parts.push({ model: block.model, unit: block.unit, x: x + w / 2, y: y - row.deep / 2 - spare / 2, z: floor, size: block.size * scale });
      x += w + GAP + air;
    }
    y -= row.deep + GAP + spare;
  }

  const strip = border + HX - EDGE, cell = Math.sqrt((strip * deep) / tanks), across = Math.max(1, Math.round(strip / cell)), down = Math.ceil(tanks / across), room = Math.min(strip / across, deep / down);
  const shapes: ModelId[] = ["tank", "coneTank", "tank", "domeTank"], first = Math.floor(roll() * 4);
  for (let i = 0; i < across * down; i++) {
    const tx = EDGE - HX + (strip / across) * ((i % across) + 0.5), ty = HY - EDGE - (deep / down) * (Math.floor(i / across) + 0.5);
    parts.push({ model: shapes[(i + first) % 4]!, x: tx, y: ty, z: floor, size: (room * 0.5) / 0.7, turn: (Math.floor(roll() * 4) * Math.PI) / 2, fill: 0.4 + 0.5 * roll() });
  }

  // Flares stand behind the plants, on the land itself. The one of a small plant is no taller than its columns.
  const flares = kbd > 1500 ? 3 : kbd > 600 ? 2 : 1, high = Math.min(0.56, 1.25 * scale);
  for (let i = 0; i < flares; i++) parts.push({ model: "flare", x: border + wide * ((i + 0.3 + 0.4 * roll()) / flares), y: HY + 0.13, size: high * (1 - 0.12 * i) });

  const crown = parts.find((p) => p.model === "skyColumns") ?? parts[1]!;
  crown.beacon = true;
  const side = roll() < 0.5 ? 1 : -1;
  return parts.map((p) => ({ ...p, x: side * p.x }));
}
