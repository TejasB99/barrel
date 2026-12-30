import { PAINT as P, type Paint } from "../colours";
import { MOVE, type Kit, type V3 } from "../kit";
import type { Model } from "./index";

/** Tanks and spheres. */

const TAU = Math.PI * 2;
const R = 0.6, H = 0.44;

/** Bank of earth or concrete that holds a spill. In small pictures its walls are thinner than a pixel, so a pale border stands for them. */
function bund(k: Kit, half: number, high = 0.05) {
  if (k.middle) { k.paint(P.bund, 0.92).pad(half * 2, half * 2, 0, 0, 0.012).paint(P.gravel, 0.94).sheet(0, 0, 0.015, half * 2 - 0.17, half * 2 - 0.17); return; }
  k.paint(P.gravel).pad(half * 2, half * 2, 0, 0, 0.008);
  if (k.far) return;
  const w = 0.035;
  k.paint(P.bund);
  for (const [x, y, a, b] of [[0, -half + w / 2, half * 2, w], [0, half - w / 2, half * 2, w], [-half + w / 2, 0, w, half * 2], [half - w / 2, 0, w, half * 2]] as const) {
    k.box(x, y, 0, a, b, high, { topWidth: a - 0.012, topDepth: b - 0.012 });
  }
}

/** Stair that winds up the wall. */
function spiral(k: Kit, r: number, high: number, from: number, sweep: number) {
  if (k.far) return;
  const n = k.near ? 22 : 7, wide = k.near ? 0.055 : 0.05;
  const at = (i: number, q: number): V3 => { const a = from + (sweep * i) / n; return [Math.cos(a) * q, Math.sin(a) * q, 0.02 + ((high - 0.02) * i) / n]; };
  k.paint(k.near ? P.iron : P.steel);
  for (let i = 0; i < n; i++) {
    const [a, b, c, d] = [at(i, r), at(i, r + wide), at(i + 1, r + wide), at(i + 1, r)];
    k.quad(a, b, c, d);
    k.quad([b[0], b[1], b[2] - 0.022], [c[0], c[1], c[2] - 0.022], c, b);
  }
  if (k.near) k.thin(() => {
    k.paint(P.rail).band(Array.from({ length: n + 1 }, (_, i) => { const p = at(i, r + wide); return [p[0], p[1], p[2] + 0.05] as V3; }), 0.008);
    for (let i = 0; i <= n; i += 2) { const p = at(i, r + wide); k.rod(p, [p[0], p[1], p[2] + 0.055], 0.003, 3); }
  });
}

/** Lines where the wall plates meet, and the pipes at the foot. */
function shell(k: Kit, wall: Paint, r: number, high: number) {
  k.paint(wall).post(0, 0, 0, r, high, { cap: false });
  if (k.far) return;
  if (k.near) for (let i = 1; i < 5; i++) k.paint(wall, 0.82).lathe([0, 0, (high * i) / 5], [0, 0, 1], [[0, r + 0.0015], [0.005, r + 0.0015]], k.sides(r));
  k.paint(wall, 0.7).lathe([0, 0, 0], [0, 0, 1], [[0, r + 0.004], [0.028, r + 0.004]], k.sides(r));
  if (k.near) for (const a of [-1.2, -0.95]) {
    const c = Math.cos(a), s = Math.sin(a);
    k.paint(P.pipe).pipe([[c * r, s * r, 0.05], [c * (r + 0.1), s * (r + 0.1), 0.05], [c * (r + 0.26), s * (r + 0.26), 0.03]], 0.02);
    k.paint(P.rust).box(c * (r + 0.09), s * (r + 0.09), 0.03, 0.045, 0.045, 0.06, { turn: a });
  }
}

const tank: Model = {
  name: "Tank with floating roof",
  plot: [0.7, 0.7],
  build(k) {
    k.gauge = [0.1, 0.4];
    bund(k, 0.7);
    const sides = k.far ? 9 : k.sides(R), inner = R - (k.near ? 0.012 : 0.02);
    // The roof floats on the oil, so it sits where the level is. A paler ring of floats runs round its edge.
    const roof = () => k.moving(MOVE.roof, () => k.solid(-0.1, () => {
      if (k.far) return k.paint(P.roof, 0.9).disc(0, 0, 0, inner, sides);
      const ring = inner - (k.near ? 0.09 : 0.12);
      k.paint(P.roof, 1.06).lathe([0, 0, 0], [0, 0, 1], [[0, inner - 0.012], [0, ring], [-0.01, ring - 0.008]], sides);
      k.paint(P.roof, 0.86).lathe([0, 0, 0], [0, 0, 1], [[-0.01, ring], [-0.01, 0]], sides);
      k.paint(P.seal).lathe([0, 0, 0.002], [0, 0, 1], [[0, inner], [0, inner - 0.014]], sides);
      if (!k.near) return k.paint(P.roof, 0.7).box(0, 0, -0.01, 0.1, 0.1, 0.02);
      k.paint(P.roof, 0.7);
      for (let i = 0; i < 12; i++) { const a = (i / 12) * TAU; k.box(Math.cos(a) * 0.36, Math.sin(a) * 0.36, -0.01, 0.022, 0.022, 0.02); }
      return k.box(0, 0, -0.01, 0.09, 0.09, 0.014);
    }), inner);
    if (k.far) {
      k.paint(P.tank).post(0, 0, 0, R, H, { cap: false, sides }).paint(P.tank, 0.6).lathe([0, 0, 0], [0, 0, 1], [[H, inner], [0.08, inner]], sides);
      roof();
      k.lamp(0.3, -0.62, 0.3, { size: 0.24, power: 0.7 });
      return;
    }
    shell(k, P.tank, R, H);
    // Rim, the inside of the wall, and the stiffening ring that doubles as a walkway. From afar they are one pale line.
    k.paint(P.tank, 1.08).lathe([0, 0, H], [0, 0, 1], k.near ? [[0, R], [0, inner]] : [[-0.02, R + 0.03], [0, R + 0.03], [0, inner]], sides);
    k.paint(P.tank, 0.62).lathe([0, 0, 0], [0, 0, 1], [[H, inner], [0.06, inner]], sides);
    if (k.near) k.paint(P.tank, 0.9).hoop(0, 0, H - 0.05, R, 0.035, 0.012, sides);
    roof();
    // Rolling ladder from the rim to the roof. It is drawn down to the lowest roof, and the roof hides the rest.
    k.thin(() => k.paint(P.steel).beam([inner * 0.98, 0.04, H + 0.01], [0.06, 0.04, 0.11], k.near ? 0.045 : 0.07, 0.012));
    spiral(k, R, H - 0.03, -2.35, 1.9);
    if (k.near) k.paint(P.rail).thin(() => k.lathe([0, 0, H + 0.03], [0, 0, 1], [[0, R + 0.03], [0.007, R + 0.03]], sides, -2.4, 2.4));
    k.lamp(Math.cos(-0.45) * (R + 0.04), Math.sin(-0.45) * (R + 0.04), H + 0.04, { size: 0.1, power: 0.9, reach: 0.3 }).lamp(-0.62, -0.62, 0.2, { size: 0.09, power: 0.6, reach: 0.34 });
  },
};

const coneTank: Model = {
  name: "Tank with cone roof",
  plot: [0.7, 0.7],
  build(k) {
    const r = 0.56, h = 0.5;
    bund(k, 0.7);
    if (k.far) {
      k.paint(P.tankWarm).solid(0, () => k.lathe([0, 0, 0], [0, 0, 1], [[0, r], [h, r], [h + 0.09, 0]], 8));
      k.lamp(-0.3, -0.62, 0.3, { size: 0.24, power: 0.6 });
      return;
    }
    shell(k, P.tankWarm, r, h);
    k.paint(P.tankWarm, 1.05).solid(0, () => k.lathe([0, 0, h], [0, 0, 1], [[0, r + 0.012], [0.05, r * 0.5], [0.085, 0]], k.sides(r)));
    k.paint(P.tankWarm, 0.75).hoop(0, 0, h - 0.018, r, k.near ? 0.012 : 0.03, 0.016);
    if (k.middle) k.paint(P.tankWarm, 0.6).post(0, 0, h + 0.07, 0.05, 0.05, { sides: 5 }).box(0.3, -0.12, h + 0.03, 0.1, 0.1, 0.04);
    if (k.near) {
      k.paint(P.tankWarm, 0.84);
      for (let i = 0; i < 16; i++) { const a = (i / 16) * TAU, c = Math.cos(a), s = Math.sin(a); k.rod([c * r, s * r, h + 0.004], [c * 0.06, s * 0.06, h + 0.083], 0.004, 3); }
      k.paint(P.iron).post(0, 0, h + 0.08, 0.025, 0.05).box(0.3, -0.1, h + 0.03, 0.05, 0.05, 0.05);
      k.paint(P.grate).deck(0, 0, h + 0.004, r - 0.09, r + 0.012, -1.1, 0.8);
    }
    spiral(k, r, h, -2.9, 2);
    k.lamp(Math.cos(-0.8) * (r + 0.05), Math.sin(-0.8) * (r + 0.05), h + 0.05, { size: 0.1, power: 0.9, reach: 0.3 }).lamp(0.62, -0.62, 0.2, { size: 0.09, power: 0.6, reach: 0.34 });
  },
};

const domeTank: Model = {
  name: "Tank with aluminium dome",
  plot: [0.7, 0.7],
  build(k) {
    const r = 0.57, h = 0.4, rise = 0.17;
    bund(k, 0.7);
    if (k.far) {
      k.paint(P.tankCool).post(0, 0, 0, r, h, { cap: false, sides: 8 }).paint(P.alu).dome(0, 0, h, r, rise * 1.2, 8);
      k.lamp(0.3, -0.62, 0.3, { size: 0.24, power: 0.6 });
      return;
    }
    shell(k, P.tankCool, r, h);
    if (k.middle) k.paint(P.alu).dome(0, 0, h, r, rise);
    else k.solid(0, () => {
      // Flat panels: each one catches the light a little differently.
      const rings = 5, n = 20;
      const at = (i: number, j: number): V3 => {
        const t = i / rings, a = ((j + (i % 2) / 2) / n) * TAU, q = r * Math.sin((Math.PI / 2) * (1 - t) * 0.999);
        return [Math.cos(a) * q * 1.01, Math.sin(a) * q * 1.01, h + rise * Math.sin((Math.PI / 2) * t)];
      };
      for (let i = 0; i < rings; i++) for (let j = 0; j < n; j++) {
        const odd = i % 2;
        k.paint(P.alu, 0.97 + 0.06 * ((((i * 37 + j * 101) * 57) % 13) / 13));
        if (i + 1 === rings) k.tri(at(i, j), at(i, j + 1), [0, 0, h + rise]);
        else { k.tri(at(i, j), at(i, j + 1), at(i + 1, j + odd)); k.tri(at(i, j + 1), at(i + 1, j + 1 + odd), at(i + 1, j + odd)); }
      }
    });
    k.paint(P.tankCool, 0.8).hoop(0, 0, h - 0.02, r, k.near ? 0.025 : 0.035, 0.018);
    spiral(k, r, h, -2.1, 1.7);
    k.lamp(Math.cos(-0.35) * (r + 0.05), Math.sin(-0.35) * (r + 0.05), h + 0.05, { size: 0.1, power: 0.9, reach: 0.3 }).lamp(-0.62, -0.62, 0.2, { size: 0.09, power: 0.6, reach: 0.34 });
  },
};

/** A tank whose contents can be read from outside: set `fill`, `tick` and `tint`. Windows face three ways, one of them south. */
const gauge: Model = {
  name: "Stock gauge",
  plot: [0.72, 0.72],
  build(k) {
    const r = 0.62, h = 1.05, low = 0.12, high = 0.94;
    k.gauge = [low, high];
    k.paint(P.concrete).post(0, 0, 0, 0.8, 0.045, { sides: k.far ? 8 : undefined });
    if (!k.far) k.paint(P.kerb).hoop(0, 0, 0.03, 0.8, 0.012, 0.014);
    k.paint(P.tank).post(0, 0, 0.03, r, h, { cap: false, sides: k.far ? 9 : undefined });
    k.paint(P.tank, 1.05).solid(0, () => k.lathe([0, 0, h + 0.03], [0, 0, 1], [[0, r], [0.03, r * 0.9], [0.09, 0]], k.far ? 9 : k.sides(r)));
    const turns = k.far ? [0] : [0, TAU / 3, -TAU / 3], half = k.far ? 0.3 : 0.2, q = r * (k.far ? 0.99 : 1) + 0.012;
    for (const t of turns) k.at(0, 0, 0, t, () => {
      const at = (a: number, out: number, z: number): V3 => [Math.sin(a) * out, -Math.cos(a) * out, z], n = k.near ? 4 : k.middle ? 2 : 1;
      // Frame, glass and contents.
      if (!k.far) {
        k.paint(P.dark);
        for (const s of [-1, 1]) k.beam(at(s * (half + 0.035), q + 0.004, low - 0.03), at(s * (half + 0.035), q + 0.004, high + 0.03), 0.036, 0.036);
        for (const z of [low - 0.02, high + 0.02]) for (let i = 0; i < n; i++) k.beam(at(-half - 0.04 + ((2 * half + 0.08) * i) / n, q + 0.004, z), at(-half - 0.04 + ((2 * half + 0.08) * (i + 1)) / n, q + 0.004, z), 0.036, 0.036);
      }
      k.paint(P.glass).moving(MOVE.gauge, () => {
        for (let i = 0; i < n; i++) {
          const a = -half + (2 * half * i) / n, b = -half + (2 * half * (i + 1)) / n;
          k.quad(at(a, q, low), at(b, q, low), at(b, q, high), at(a, q, high), [0, 0, 1, 1]);
        }
      });
      if (k.near) {
        k.paint(P.house);
        for (let i = 1; i < 4; i++) { const z = low + ((high - low) * i) / 4; k.quad(at(half + 0.06, q + 0.006, z - 0.004), at(half + 0.11, q + 0.002, z - 0.004), at(half + 0.11, q + 0.002, z + 0.004), at(half + 0.06, q + 0.006, z + 0.004)); }
      }
      // Average: a pale bar across the window with a pointer beside it.
      k.paint(P.house).glow(0.35, () => k.moving(MOVE.tick, () => {
        const e = k.far ? 0.03 : 0.011;
        k.quad(at(-half - 0.05, q + 0.03, -e), at(half + 0.05, q + 0.03, -e), at(half + 0.05, q + 0.03, e), at(-half - 0.05, q + 0.03, e));
        if (!k.far) k.tri(at(half + 0.05, q + 0.034, 0), at(half + 0.15, q + 0.03, -0.045), at(half + 0.15, q + 0.03, 0.045));
      }));
    });
    if (k.near) {
      for (let i = 1; i < 6; i++) k.paint(P.tank, 0.84).lathe([0, 0, 0.03 + (h * i) / 6], [0, 0, 1], [[0, r + 0.0015], [0.006, r + 0.0015]], k.sides(r));
      k.paint(P.iron).post(0, 0, h + 0.1, 0.05, 0.05).paint(P.rail).thin(() => k.lathe([0, 0, h + 0.09], [0, 0, 1], [[0, r * 0.97], [0.01, r * 0.97]], 28));
    }
    if (!k.far) k.paint(P.tank, 0.85).hoop(0, 0, h + 0.005, r, 0.02, 0.025);
    k.lamp(0.3, -0.72, 0.12, { size: 0.12, power: 0.8 }).lamp(-0.42, -0.66, 0.12, { size: 0.12, power: 0.8 }).lamp(0, 0, h + 0.18, { size: 0.08, power: 0.6, reach: 0.3 });
  },
};

const sphere: Model = {
  name: "Pressure sphere",
  plot: [0.6, 0.6],
  build(k) {
    const r = 0.44, z = 0.58;
    k.paint(P.concrete).pad(1.2, 1.2);
    k.paint(P.sphere).sphere(0, 0, z, r);
    if (k.far) {
      k.paint(P.steel).post(0, 0, 0, 0.36, 0.42, { sides: 5, cap: false });
      k.lamp(0.3, -0.45, 0.3, { size: 0.26, power: 0.7 });
      return;
    }
    const legs = k.near ? 10 : 7, q = r * 0.95;
    const at = (i: number, h: number): V3 => { const a = ((i + 0.5) / legs) * TAU; return [Math.cos(a) * q, Math.sin(a) * q, h]; };
    k.paint(P.steel);
    for (let i = 0; i < legs; i++) {
      k.rod(at(i, 0), at(i, z), 0.02, k.near ? 6 : 3);
      if (k.near) { k.rod(at(i, 0.06), at(i + 1, 0.4), 0.006, 3).rod(at(i + 1, 0.06), at(i, 0.4), 0.006, 3); }
    }
    k.paint(P.sphere, 0.84).hoop(0, 0, z - 0.012, r, 0.007, 0.024);
    k.paint(P.grate).deck(0, 0, z + r * 0.97, 0, 0.11);
    if (k.near) {
      const n = 14, step = (i: number, out: number): V3 => { const t = i / n, a = -2.4 + t * 1.9, h = 0.05 + t * 0.96, c = Math.sqrt(Math.max(0, 1 - ((h - z) / r) ** 2)); return [Math.cos(a) * (Math.max(c, 0.2) * r + out), Math.sin(a) * (Math.max(c, 0.2) * r + out), h]; };
      k.paint(P.iron);
      for (let i = 3; i < n; i++) k.quad(step(i, 0.01), step(i, 0.065), step(i + 1, 0.065), step(i + 1, 0.01));
      k.paint(P.rail).thin(() => k.band(Array.from({ length: n - 2 }, (_, i) => { const p = step(i + 3, 0.065); return [p[0], p[1], p[2] + 0.05] as V3; }), 0.008));
      k.paint(P.pipe).pipe([[0, 0, 0.16], [0, 0, 0.06], [0.5, -0.2, 0.06]], 0.024);
    }
    k.lamp(0.06, -0.06, z + r + 0.06, { size: 0.09, power: 0.7, reach: 0.4 }).lamp(0.46, -0.5, 0.22, { size: 0.12, power: 0.9 }).lamp(-0.46, -0.5, 0.22, { size: 0.12, power: 0.6 });
  },
};

export const storage = { tank, coneTank, domeTank, gauge, sphere };
