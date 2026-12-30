import { PAINT as P, type Paint } from "../miniatures/colours";
import type { Kit } from "../miniatures/kit";
import type { Model } from "../miniatures/models";

/**
 * Process units for small pictures. A refinery between 10 and 190 pixels wide must be known by its skyline, so these
 * blocks leave out pumps and handrails and keep what stands tall: columns, drums, reactors and stacks, taller against
 * their plot than in life. `district.ts` puts them together. Close up, `miniatures/plant.ts` takes over with full detail.
 */
const paint = (color: string, gloss: number): Paint => ({ color, gloss });
const STEEL = paint("#aeb6b9", 0.62), STEEL_DIM = paint("#929b9f", 0.5), IRON = paint("#555d63", 0.34), FLOOR = paint("#5b5f61", 0.08);

/** Width in pixels from which a block shows its full detail. It is all a reader sees of a plant, so it may be finer than most models. */
const near = 30;

/** Walkways round a column: they give it scale and catch the light. */
function rings(k: Kit, x: number, y: number, r: number, heights: readonly number[], wide = 0.1) {
  k.paint(IRON);
  for (const z of heights) k.lathe([x, y, z], [0, 0, 1], [[0, r + wide], [0.05, r + wide], [0.05, r]], k.near ? 12 : k.far ? 5 : 8);
}

/** Lights along the walkways of a column. They tell from far away that somebody works there. */
function lights(k: Kit, x: number, y: number, r: number, heights: readonly number[], strength = 0.9) {
  if (k.far) return;
  for (const z of heights) k.windows(x, y - r - 0.012, z + 0.07, r * 1.7, 0.05, 2, strength);
}

/** Heater: a firebox with a sloping hood and one or two stacks. */
function heater(k: Kit, x: number, y: number, wide: number, deep: number, high: number, stack: number, stacks = 1) {
  k.paint(P.furnace).box(x, y, 0, wide, deep, high, { bevel: 0.01 });
  k.paint(P.furnace, 0.82).box(x, y, high, wide * 0.98, deep * 0.98, high * 0.36, { topWidth: wide * 0.5, topDepth: deep * 0.4 });
  k.paint(P.stack);
  for (let i = 0; i < stacks; i++) k.post(x + (stacks > 1 ? (i - 0.5) * wide * 0.5 : 0), y, high * 1.2, 0.052, stack - high * 1.2, { top: 0.044, sides: k.far ? 3 : undefined });
  if (!k.far) k.windows(x, y - deep / 2 - 0.004, high * 0.2, wide * 0.8, high * 0.16, 3, 0.7);
}

const pad = (k: Kit, wide: number, deep: number) => k.paint(FLOOR).thin(() => k.sheet(0, 0, 0.012, wide, deep));

/** Crude distillation: the tall column of the plant with its two smaller sisters, a heater and coolers. */
const columns: Model = {
  name: "Crude distillation, small picture",
  plot: [0.7, 0.58],
  pool: 0.8, near,
  build(k) {
    const x = 0.12, y = 0.16;
    k.lamp(x - 0.06, y - 0.36, 1.35, { size: 0.42, power: 1.3, reach: 0.95 }).lamp(-0.22, -0.46, 0.34, { size: 0.42, power: 1.4, reach: 0.8 }).lamp(0.44, -0.48, 0.4, { size: 0.36, power: 1.2, reach: 0.7 });
    if (!k.far) k.lamp(x, y - 0.24, 2.5, { size: 0.2, power: 0.8, reach: 0.5 }).lamp(-0.42, 0.02, 1.7, { size: 0.16, power: 0.6, reach: 0.4 });
    pad(k, 1.4, 1.16);
    k.paint(STEEL).column(x, y, 0, [[0, 0.21], [1.36, 0.21], [1.52, 0.165], [2.9, 0.165]], k.far ? 6 : undefined);
    k.paint(STEEL, 0.95).column(-0.4, 0.3, 0, [[0, 0.13], [2.05, 0.13]], k.far ? 4 : undefined);
    if (!k.far) k.paint(STEEL_DIM).column(0.54, 0.34, 0, [[0, 0.1], [1.5, 0.1]]);
    rings(k, x, y, 0.19, k.far ? [1.45] : [0.86, 1.45, 2.15, 2.72]);
    lights(k, x, y, 0.29, [0.86, 1.45]);
    lights(k, x, y, 0.25, [2.15, 2.72], 0.8);
    if (!k.far) {
      rings(k, -0.4, 0.3, 0.12, [1.1, 1.8], 0.08);
      lights(k, -0.4, 0.3, 0.2, [1.1, 1.8], 0.75);
      k.paint(P.pipePale).pipe([[x, y, 3.0], [x, y, 3.14], [x + 0.32, y - 0.06, 3.14], [x + 0.32, y - 0.06, 0.5]], 0.042);
    }
    heater(k, -0.42, -0.24, 0.46, 0.42, 0.42, 2.2);
    k.paint(P.steel).box(0.42, -0.24, 0, 0.5, 0.4, 0.42).paint(P.dark).sheet(0.42, -0.24, 0.424, 0.4, 0.28);
  },
};

/** Vacuum distillation: the column with the wide waist, and a round heater. */
const waist: Model = {
  name: "Vacuum distillation, small picture",
  plot: [0.62, 0.54],
  pool: 0.7, near,
  build(k) {
    const x = 0.14, y = 0.14;
    k.lamp(x - 0.1, y - 0.5, 1.1, { size: 0.42, power: 1.3, reach: 0.95 }).lamp(-0.3, -0.44, 0.34, { size: 0.4, power: 1.4, reach: 0.75 });
    if (!k.far) k.lamp(x + 0.08, y - 0.26, 2.05, { size: 0.18, power: 0.7, reach: 0.4 });
    pad(k, 1.24, 1.08);
    k.paint(STEEL).column(x, y, 0, [[0, 0.16], [0.5, 0.16], [0.72, 0.35], [1.58, 0.35], [1.82, 0.17], [2.24, 0.17]], k.far ? 6 : undefined);
    rings(k, x, y, 0.35, k.far ? [1.2] : [0.9, 1.44], 0.09);
    lights(k, x, y, 0.44, [0.9, 1.44]);
    if (!k.far) k.paint(P.pipePale).pipe([[x, y, 2.32], [x, y, 2.46], [x + 0.4, y, 2.46], [x + 0.4, y, 0.4]], 0.06);
    k.paint(P.furnace).post(-0.42, 0, 0, 0.19, 0.62, { cap: false }).post(-0.42, 0, 0.62, 0.19, 0.18, { top: 0.07 });
    k.paint(P.stack).post(-0.42, 0, 0.8, 0.05, 1.1, { sides: k.far ? 3 : undefined });
    if (!k.far) k.paint(P.steel).drum(0.2, -0.4, 0.16, 0.1, 0.6);
  },
};

/** Coking: two drums in a steel tower with a derrick on each, and the black pit in front. */
const drums: Model = {
  name: "Coking, small picture",
  plot: [0.56, 0.62],
  pool: 0.7, near,
  build(k) {
    const y = 0.2;
    k.lamp(-0.24, y - 0.44, 1.5, { size: 0.4, power: 1.3, reach: 0.85 }).lamp(0.26, y - 0.44, 0.7, { size: 0.42, power: 1.4, reach: 0.85 });
    if (!k.far) k.lamp(0.24, y - 0.1, 3.02, { size: 0.16, power: 0.7, reach: 0.3 }).lamp(-0.3, -0.5, 0.3, { size: 0.22, power: 0.8, reach: 0.4 });
    pad(k, 1.12, 1.24);
    k.paint(P.coke).sheet(0, -0.42, 0.016, 1, 0.38);
    k.paint(P.rust).box(0, y, 0, 0.98, 0.56, 0.66);
    for (const x of [-0.25, 0.25]) k.paint(P.hot).column(x, y, 0.66, [[0, 0.12], [0.16, 0.2], [1.02, 0.2]], k.far ? 5 : undefined);
    k.paint(IRON).box(0, y, 1.66, 1.02, 0.6, 0.07);
    for (const x of [-0.25, 0.25]) k.paint(P.iron).post(x, y, 1.72, 0.14, 1.24, { top: 0.045, sides: k.far ? 3 : 4, cap: false });
    if (k.far) return;
    k.paint(P.rust);
    for (const x of [-0.48, 0, 0.48]) k.beam([x, y - 0.28, 0.66], [x, y - 0.28, 1.66], 0.05);
    k.beam([-0.5, y - 0.29, 1.16], [0.5, y - 0.29, 1.16], 0.045);
    k.windows(0, y - 0.305, 1.74, 0.98, 0.05, 4).windows(0, y - 0.29, 0.3, 0.9, 0.12, 4, 0.6);
    for (const x of [-0.25, 0.25]) k.box(x, y, 2.94, 0.13, 0.13, 0.09);
    k.paint(P.coke, 1.5).post(-0.18, -0.42, 0.016, 0.24, 0.13, { top: 0.03, sides: 6 }).post(0.24, -0.4, 0.016, 0.18, 0.1, { top: 0.03, sides: 6 });
  },
};

/** Catalytic cracking: the wide regenerator, the reactor on its slender riser, and the main column. */
const cracker: Model = {
  name: "Catalytic cracking, small picture",
  plot: [0.74, 0.54],
  pool: 0.8, near,
  build(k) {
    k.lamp(-0.2, -0.32, 1.3, { size: 0.42, power: 1.3, reach: 0.95 }).lamp(0.32, -0.3, 1.0, { size: 0.4, power: 1.3, reach: 0.85 }).lamp(0, -0.48, 0.34, { size: 0.38, power: 1.3, reach: 0.7 });
    if (!k.far) k.lamp(0.54, -0.04, 2.3, { size: 0.18, power: 0.7, reach: 0.4 });
    pad(k, 1.48, 1.08);
    k.paint(P.reactor, 1.05).column(-0.34, 0.1, 0, [[0, 0.16], [0.42, 0.29], [1.14, 0.29], [1.3, 0.36], [1.84, 0.36]], k.far ? 7 : undefined);
    k.paint(STEEL).column(0.16, 0.18, 0, [[0, 0.09], [1.3, 0.09], [1.48, 0.2], [2.24, 0.2]], k.far ? 5 : undefined);
    k.column(0.56, 0.16, 0, [[0, 0.14], [1.4, 0.14], [1.5, 0.115], [2.64, 0.115]], k.far ? 5 : undefined);
    if (k.far) return;
    rings(k, -0.34, 0.1, 0.35, [1.28], 0.08);
    rings(k, 0.16, 0.18, 0.19, [1.5], 0.09);
    rings(k, 0.56, 0.16, 0.13, [1.42, 2.4], 0.08);
    lights(k, -0.34, 0.1, 0.43, [1.28]);
    lights(k, 0.16, 0.18, 0.28, [1.5], 0.8);
    lights(k, 0.56, 0.16, 0.21, [1.42, 2.4], 0.8);
    k.paint(P.stack).post(-0.72, 0.34, 0, 0.07, 2.5, { top: 0.06 });
    k.paint(P.pipePale).pipe([[-0.34, 0.1, 2.02], [-0.34, 0.1, 2.2], [-0.72, 0.34, 2.2]], 0.06).pipe([[0.16, 0.18, 2.34], [0.16, 0.18, 2.5], [0.38, 0.2, 2.5], [0.38, 0.2, 0.4]], 0.045);
    k.paint(P.hot).pipe([[0.14, 0.14, 0.86], [-0.16, 0.06, 0.5]], 0.07);
    k.paint(P.wall).box(0, -0.36, 0, 0.62, 0.22, 0.22, { bevel: 0.01 }).windows(0, -0.474, 0.08, 0.5, 0.07, 3);
  },
};

/** Hydrotreating, hydrocracking and reforming: a row of thick-walled reactors beside their heater. */
const reactors: Model = {
  name: "Reactors, small picture",
  plot: [0.72, 0.5],
  pool: 0.7, near,
  build(k) {
    k.lamp(0.14, -0.2, 0.85, { size: 0.42, power: 1.3, reach: 0.85 }).lamp(-0.4, -0.4, 0.3, { size: 0.4, power: 1.4, reach: 0.75 });
    if (!k.far) k.lamp(0.54, -0.3, 0.42, { size: 0.22, power: 0.8, reach: 0.45 });
    pad(k, 1.44, 1);
    const high = [1.62, 1.44, 1.62];
    high.forEach((h, i) => { if (!k.far || i !== 1) k.paint(i === 1 ? STEEL_DIM : P.reactor).vessel(-0.02 + i * 0.29, 0.18, 0, 0.125, h, k.far ? 5 : undefined); });
    if (!k.far) k.windows(0.27, -0.03, 0.91, 0.84, 0.05, 3).paint(IRON).box(0.27, 0.18, 0.86, 0.86, 0.4, 0.04).paint(P.pipePale).pipe([[-0.02, 0.18, 1.6], [-0.02, 0.18, 1.78], [0.56, 0.18, 1.78], [0.56, 0.18, 1.6]], 0.04);
    heater(k, -0.46, 0.06, 0.42, 0.5, 0.42, 1.7, k.far ? 1 : 2);
    k.paint(P.steel).drum(0.24, -0.28, 0.17, 0.11, 0.62, 0, k.far ? 4 : undefined);
    if (!k.far) k.paint(P.steel, 0.9).box(-0.34, -0.36, 0, 0.36, 0.2, 0.24);
  },
};

/** Alkylation, isomerization and aromatics: pressure spheres beside slender columns. */
const spheres: Model = {
  name: "Light ends, small picture",
  plot: [0.7, 0.5],
  pool: 0.7, near,
  build(k) {
    k.lamp(0.36, -0.12, 1.2, { size: 0.4, power: 1.2, reach: 0.8 }).lamp(-0.16, -0.3, 0.3, { size: 0.42, power: 1.4, reach: 0.8 });
    pad(k, 1.4, 1);
    k.paint(STEEL).column(0.42, 0.2, 0, [[0, 0.13], [2.3, 0.13]], k.far ? 5 : undefined);
    if (!k.far) k.paint(STEEL_DIM).column(0.14, 0.32, 0, [[0, 0.1], [1.66, 0.1]]);
    rings(k, 0.42, 0.2, 0.12, k.far ? [] : [1.2, 2.05], 0.08);
    lights(k, 0.42, 0.2, 0.2, [1.2, 2.05], 0.8);
    k.paint(P.sphere).sphere(-0.42, 0.18, 0.34, 0.24);
    if (!k.far) k.sphere(-0.16, -0.24, 0.32, 0.22);
    k.paint(P.steel).drum(0.4, -0.3, 0.14, 0.1, 0.5, 0, k.far ? 4 : undefined);
    if (!k.far) k.paint(IRON).box(-0.42, 0.18, 0, 0.3, 0.3, 0.14);
  },
};

/** Depth of the base below its floor. It hides steps in the ground under it. */
export const BASE_DEEP = 0.14;
/** Height of the floor of the base at size 1. High enough to cover the pipelines that end below it. */
export const BASE_TOP = 0.11;

/** Base like that of a museum piece: two dark steps and a fine pale line. */
const plinth: Model = {
  name: "Base of a refining centre",
  plot: [0.7, 0.7],
  pool: 0.5,
  build(k) {
    k.paint(paint("#24292d", 0.24)).thin(() => k.at(0, 0, -BASE_DEEP, 0, () => k.box(0, 0, 0, 1.4, 1.4, BASE_DEEP + BASE_TOP * 0.45)));
    k.paint(paint("#30363b", 0.2)).thin(() => k.box(0, 0, 0, 1.33, 1.33, BASE_TOP));
    k.paint(paint("#77828a", 0.4)).thin(() => { for (const s of [-1, 1]) { k.sheet(0, s * 0.64, BASE_TOP + 0.002, 1.29, 0.012); k.sheet(s * 0.64, 0, BASE_TOP + 0.002, 0.012, 1.29); } });
  },
};

export const skyline = { skyColumns: columns, skyWaist: waist, skyDrums: drums, skyCracker: cracker, skyReactors: reactors, skySpheres: spheres, skyBase: plinth };
