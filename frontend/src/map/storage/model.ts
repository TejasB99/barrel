import { PAINT as P, type Paint } from "../miniatures/colours";
import { MOVE, type Kit, type V3 } from "../miniatures/kit";
import type { Model } from "../miniatures/models";

/**
 * The tank group that stands for the stocks of a whole region: a tank cut open towards the reader, on a hexagonal base
 * like that of a museum piece, with a few small tanks and their pipes. `contents.ts` draws what is in the tank.
 */

const TAU = Math.PI * 2, SOUTH = -Math.PI / 2;

/** Measures that the model and its contents share. The base fits in a circle of radius 1. */
export const TANK = {
  /** Radius outside and inside the wall. */
  outer: 0.58, inner: 0.545,
  /** Heights of the lowest and the highest week of the ten-year range. */
  empty: 0.2, full: 1.62,
  /** Top of the wall. */
  rim: 1.7,
  /** Half the width of the opening, in radians. */
  open: 0.9,
  /** Top of the base. */
  base: 0.1,
} as const;

/** Place of the lamp on the rim, to the right and away from the reader. */
const LAMP = 0.418;
const paint = (color: string, gloss: number): Paint => ({ color, gloss });
const PLINTH = paint("#2b3136", 0.3), STEP = paint("#343b41", 0.34), INLAY = paint("#6f7a81", 0.4), WALL = paint("#878883", 0.34), SCALE = paint("#d9dedf", 0.1);

const corners = (r: number) => Array.from({ length: 6 }, (_, i) => { const a = ((60 * i - 30) * Math.PI) / 180; return [Math.cos(a) * r, Math.sin(a) * r] as const; });

/** Flat hexagonal ring. */
function inlay(k: Kit, outer: number, inner: number, z: number) {
  const a = corners(outer), b = corners(inner);
  a.forEach((p, i) => { const j = (i + 1) % 6; k.quad([...p, z], [...a[j]!, z], [...b[j]!, z], [...b[i]!, z]); });
}

/** A plain small tank: wall, sloping roof, and a kerb round its foot. */
function small(k: Kit, x: number, y: number, r: number, h: number, wall: Paint) {
  const z = TANK.base;
  if (k.near) k.paint(P.bund).hoop(x, y, z, r + 0.035, 0.02, 0.02);
  k.paint(wall).solid(z, () => k.lathe([x, y, z], [0, 0, 1], [[0, r], [h, r]], k.sides(r)));
  k.paint(wall, 1.08).solid(z, () => k.lathe([x, y, z + h], [0, 0, 1], [[0, r + 0.006], [r * 0.2, 0]], k.sides(r)));
  if (k.near) k.paint(wall, 0.78).hoop(x, y, z + h - 0.02, r, 0.006, 0.014);
}

export const stockGroup: Model = {
  name: "Regional stock group",
  plot: [0.87, 1],
  pool: 0.25,
  build(k) {
    const { outer, inner, empty, rim, open, base } = TANK, sides = k.far ? 10 : k.near ? 36 : 14, from = SOUTH + open, sweep = TAU - 2 * open;
    // Base in two steps, with a fine pale line along its edge.
    if (!k.far) k.paint(PLINTH).slab(corners(1), base * 0.45, base * 0.45 + 0.02);
    k.paint(STEP).slab(corners(0.93), base, base * 0.55);
    if (!k.far) k.paint(INLAY).thin(() => inlay(k, 0.905, 0.885, base + 0.004));

    // The wall, open towards the reader. A low sill and a ring at the top run all the way round.
    k.solid(0, () => {
      k.paint(WALL).lathe([0, 0, base], [0, 0, 1], k.far ? [[0, outer], [rim - base, outer]] : [[0, outer], [(rim - base) * 0.5, outer], [rim - base, outer]], sides, from, sweep);
      k.paint(WALL, 0.92).lathe([0, 0, base], [0, 0, 1], [[0, outer], [empty - base, outer], [empty - base, inner]], sides);
      // A lid that is never drawn: with it, the shadow is that of a full tank and not of a thin ring.
      k.moving(MOVE.tick, () => k.disc(0, 0, rim, inner, k.near ? 24 : 8));
    });
    k.paint(WALL, 1.06).lathe([0, 0, rim], [0, 0, 1], k.far ? [[0, outer + 0.012], [0, inner]] : [[-0.05, outer + 0.012], [0, outer + 0.012], [0, inner], [-0.05, inner]], sides);
    if (!k.far) k.paint(P.gravel).hoop(0, 0, base, outer, 0.05, 0.016, sides);

    // Steel posts at both sides of the opening, with a mark at each quarter of the range.
    const at = (a: number, r: number, z: number): V3 => [Math.sin(a) * r, -Math.cos(a) * r, z], q = (outer + inner) / 2;
    for (const s of [-1, 1]) {
      k.paint(P.iron).beam(at(s * open, q, empty - 0.04), at(s * open, q, rim - 0.02), 0.036, 0.055);
      if (k.far) continue;
      k.paint(SCALE).glow(0.12, () => k.thin(() => {
        for (let i = 0; i <= 4; i++) {
          const z = empty + ((TANK.full - empty) * i) / 4, e = i % 4 ? 0.006 : 0.009, long = i % 4 ? 0.1 : 0.16, a = s * (open + 0.05), b = s * (open + 0.05 + long), r = outer + 0.008;
          const [l, m] = s > 0 ? [a, b] : [b, a];
          k.quad(at(l, r, z - e), at(m, r, z - e), at(m, r, z + e), at(l, r, z + e));
        }
      }));
    }

    if (!k.far) {
      // Lines where the wall plates meet, and a stair that winds up behind.
      if (k.near) for (let i = 1; i < 6; i++) k.paint(WALL, 0.8).lathe([0, 0, base + ((rim - base) * i) / 6], [0, 0, 1], [[0, outer + 0.002], [0.007, outer + 0.002]], 24, from + 0.1, sweep - 0.2);
      const n = k.near ? 20 : 5, step = (i: number, r: number): V3 => { const a = SOUTH - open - 0.16 - (1.7 * i) / n; return [Math.cos(a) * r, Math.sin(a) * r, base + 0.02 + ((rim - base - 0.06) * i) / n]; };
      k.paint(P.iron).thin(() => { for (let i = 0; i < n; i++) k.quad(step(i, outer + 0.055), step(i, outer), step(i + 1, outer), step(i + 1, outer + 0.055)); });
      if (k.near) k.paint(P.rail).thin(() => k.band(Array.from({ length: n + 1 }, (_, i) => { const p = step(i, outer + 0.055); return [p[0], p[1], p[2] + 0.045] as V3; }), 0.01));
      // A post for the lamp on the rim. Without it the light would hang in the air.
      k.paint(P.iron).beam([LAMP, LAMP, rim - 0.03], [LAMP, LAMP, rim + 0.075], 0.022, 0.022);

      // Small tanks, a pump house and the pipes between them.
      small(k, 0.71, -0.27, 0.1, 0.13, P.tankCool);
      small(k, 0.71, 0.05, 0.12, 0.17, P.tankWarm);
      small(k, 0.66, 0.38, 0.1, 0.13, P.tank);
      small(k, -0.71, -0.22, 0.115, 0.15, P.tankWarm);
      k.paint(P.wallDark).box(-0.72, 0.13, base, 0.13, 0.17, 0.09, { bevel: 0.008 }).paint(P.roof, 0.8).box(-0.72, 0.13, base + 0.09, 0.145, 0.185, 0.014);
      k.paint(P.pipe);
      if (k.near) {
        k.pipe([[0.84, -0.27, base + 0.03], [0.84, 0.38, base + 0.03]], 0.012, 5).pipe([[-0.72, 0.02, base + 0.03], [-0.72, -0.1, base + 0.03]], 0.013, 5);
        k.pipe([[0.52, -0.34, base + 0.05], [0.62, -0.44, base + 0.05], [0.66, -0.42, base + 0.03], [0.68, -0.36, base + 0.03]], 0.014, 5);
        k.pipe([[-0.54, -0.33, base + 0.05], [-0.62, -0.42, base + 0.05], [-0.7, -0.36, base + 0.03]], 0.014, 5);
      }
    }
    k.lamp(0.6, -0.52, 0.24, { size: 0.1, power: 0.8, reach: 0.36 }).lamp(-0.6, -0.52, 0.24, { size: 0.1, power: 0.8, reach: 0.36 });
    k.lamp(LAMP, LAMP, rim + 0.085, { size: 0.07, power: 0.6, reach: 0.26 }).lamp(-0.72, 0.02, base + 0.16, { size: 0.07, power: 0.6, reach: 0.24 });
  },
};
