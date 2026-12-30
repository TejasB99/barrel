import { PAINT as P, type Paint } from "../colours";
import { LAMP, type Kit, type V3 } from "../kit";
import type { Model } from "./index";

/**
 * Process units of a refinery. North is +y: tall vessels stand at the back, pumps and exchangers in front, so that a
 * reader who looks from the south sees everything.
 */

const TAU = Math.PI * 2;

/** Decks up a column, each turned from the last, with a ladder between them. */
function decks(k: Kit, x: number, y: number, r: (z: number) => number, heights: readonly number[], start = -2.6) {
  k.paint(P.grate);
  heights.forEach((z, i) => {
    const a = start + i * 2.3, wide = k.near ? 0.062 : 0.075;
    k.paint(P.grate).deck(x, y, z, r(z), r(z) + wide, a, k.near ? 4.1 : TAU);
    k.paint(P.iron);
    if (k.near) k.ladder(x, y, i ? heights[i - 1]! : 0.05, z + 0.05, r(z - 0.05), a + 0.35);
  });
}

/** Box furnace: legs, firebox, sloping hood and a tall stack. Fire shows through the peep holes. */
function furnace(k: Kit, x: number, y: number, wide: number, deep: number, high: number, stack: number) {
  const lift = k.far ? 0 : 0.05;
  k.paint(P.furnace).box(x, y, lift, wide, deep, high, { bevel: 0.006 });
  k.paint(P.furnace, 0.86).box(x, y, lift + high, wide * 0.98, deep * 0.98, high * 0.28, { topWidth: wide * 0.46, topDepth: deep * 0.42 });
  k.box(x, y, lift + high * 1.28, wide * 0.46, deep * 0.42, high * 0.22);
  k.paint(P.stack).post(x, y, lift + high * 1.5, 0.036, stack - high * 1.5 - lift, { top: 0.028 });
  if (k.far) return;
  k.paint(P.dark).post(x, y, stack - 0.07, 0.034, 0.075, { top: 0.032 });
  if (k.near) {
    k.paint(P.iron);
    for (let i = 0; i <= 5; i++) k.beam([x - wide / 2 + (wide * i) / 5, y - deep / 2 - 0.006, lift], [x - wide / 2 + (wide * i) / 5, y - deep / 2 - 0.006, lift + high], 0.012);
    k.paint(P.grate).box(x, y - deep / 2 - 0.035, lift + high * 0.55, wide, 0.06, 0.01).rail([[x - wide / 2, y - deep / 2 - 0.062, lift + high * 0.55], [x, y - deep / 2 - 0.062, lift + high * 0.55], [x + wide / 2, y - deep / 2 - 0.062, lift + high * 0.55]]);
    k.paint(P.grate).deck(x, y, stack - 0.22, 0.03, 0.075);
    k.paint(P.iron).ladder(x, y, lift + high * 1.4, stack - 0.18, 0.03, -0.6);
  }
  k.windows(x, y - deep / 2 - (k.near ? 0.013 : 0.002), lift + high * 0.16, wide * 0.86, high * 0.1, k.near ? 6 : 3, 0.55);
  k.lamp(x, y - deep / 2 - 0.05, lift + high * 0.2, { size: 0.13, power: 0.7, reach: 0.3 });
}

/** Row of small pumps with their motors and risers. */
function pumps(k: Kit, x: number, y: number, count: number, step: number) {
  if (!k.near) return;
  for (let i = 0; i < count; i++) {
    const at = x + i * step;
    k.paint(P.concrete).box(at, y, 0.012, 0.05, 0.1, 0.014);
    k.paint(P.iron).rod([at, y - 0.04, 0.045], [at, y + 0.03, 0.045], 0.019, 6);
    k.paint(P.pipe).rod([at, y + 0.03, 0.03], [at, y + 0.03, 0.14], 0.008, 4).rod([at, y + 0.03, 0.135], [at, y + 0.12, 0.135], 0.008, 4);
  }
}

/** Lamp on a short pole. */
function pole(k: Kit, x: number, y: number, h = 0.26, power = 0.9) {
  if (k.near) {
    k.paint(P.dark).rod([x, y, 0], [x, y, h], 0.006, 4);
    k.paint(P.house).glow(1, () => k.box(x, y, h, 0.026, 0.026, 0.012));
  }
  k.lamp(x, y, h, { size: 0.12, power, reach: 0.34 });
}

const crude: Model = {
  name: "Crude distillation",
  plot: [0.86, 0.5],
  build(k) {
    const x = 0.05, y = 0.14, r = (z: number) => (z < 0.55 ? 0.14 : z < 1.42 ? 0.125 : 0.1);
    k.paint(P.concrete).pad(1.72, 1);
    if (k.far) {
      k.paint(P.clad).column(x, y, 0, [[0, 0.17], [1.8, 0.15]], 6);
      k.paint(P.iron).deck(x, y, 1.1, 0.12, 0.23, 2.6, 4.2);
      furnace(k, -0.56, 0.1, 0.44, 0.4, 0.36, 1.2);
      k.paint(P.steel).box(0.5, 0.1, 0, 0.44, 0.4, 0.5);
      k.lamp(x, y - 0.18, 1.1, { size: 0.3 }).lamp(-0.3, -0.35, 0.2, { size: 0.3 }).lamp(0.55, -0.3, 0.3, { size: 0.24 });
      return;
    }
    k.lamp(x - 0.12, y - 0.13, 1.44, { size: 0.13 }).lamp(x + 0.1, y - 0.14, 0.94, { size: 0.14 }).lamp(x - 0.1, y - 0.17, 0.5, { size: 0.14 });
    if (k.near) k.paint(P.dark).post(x, y, 0, 0.15, 0.13, { cap: false });
    k.paint(P.clad).column(x, y, 0.1, [[0, 0.14], [0.45, 0.14], [0.53, 0.125], [1.28, 0.125], [1.36, 0.1], [1.78, 0.1]]);
    k.paint(P.cladDim);
    for (const z of k.near ? [0.32, 0.8, 1.12, 1.6] : [0.74]) k.hoop(x, y, z, r(z), 0.008, 0.02);
    decks(k, x, y, r, k.near ? [0.42, 0.76, 1.12, 1.5, 1.84] : [0.5, 0.98, 1.5]);

    // Overhead vapour goes over the top and down to the coolers and the reflux drum.
    k.paint(P.pipePale).pipe([[x, y, 1.9], [x, y, 2.0], [x + 0.24, y + 0.02, 2.0], [x + 0.24, y + 0.02, 0.72], [x + 0.36, y + 0.02, 0.72]], 0.032);
    k.paint(P.pipe).pipe([[x - 0.1, y - 0.06, 1.18], [x - 0.2, y - 0.06, 1.18], [x - 0.2, y - 0.06, 0.2], [x - 0.2, y - 0.3, 0.2]], 0.018);
    if (k.near) k.paint(P.pipeWarm).pipe([[x + 0.06, y - 0.1, 0.8], [x + 0.06, y - 0.19, 0.8], [x + 0.06, y - 0.19, 0.16], [x + 0.06, y - 0.36, 0.16]], 0.013);
    // Side stripper.
    k.paint(P.clad, 0.94).column(x - 0.27, y + 0.1, 0, [[0, 0.045], [0.95, 0.045]]);
    if (k.near) decks(k, x - 0.27, y + 0.1, () => 0.045, [0.62], 0.4);

    // Steel building with the reflux drum, coolers on top.
    if (k.near) k.paint(P.iron).frame(0.56, 0.15, 0, 0.5, 0.36, 0.6, 3, 2);
    else k.paint(P.iron).box(0.56, 0.15, 0, 0.5, 0.36, 0.58);
    if (k.near) k.paint(P.steel).drum(0.56, 0.15, 0.4, 0.075, 0.44).paint(P.grate).sheet(0.56, 0.15, 0.302, 0.5, 0.36).stairs(0.83, 0.15, 0, 0.32, 0.6, 2);
    k.coolers(0.56, 0.15, 0.62, 0.54, 0.4, 3, P.steel, P.dark);

    furnace(k, -0.58, 0.14, 0.42, 0.34, 0.34, 1.32);
    // The hot line from the furnace to the column.
    k.paint(P.pipeWarm).pipe([[-0.4, 0.05, 0.3], [-0.28, 0.05, 0.3], [-0.28, y, 0.3], [x - 0.12, y, 0.3]], 0.03);

    k.paint(P.steel).exchangers(-0.24, -0.29, k.near ? 5 : 3, k.near ? 0.17 : 0.32, k.near ? 0.05 : 0.052, 0.27);
    pumps(k, -0.72, -0.4, 3, 0.13);
    pole(k, -0.36, -0.42);
    pole(k, 0.72, -0.38);
    pole(k, 0.28, -0.42, 0.24, 0.6);
    k.lamp(0.56, -0.06, 0.52, { size: 0.12, power: 0.7 }).lamp(-0.58, 0.14, 1.3, { size: 0.07, power: 0.5, reach: 0 });
  },
};

const vacuum: Model = {
  name: "Vacuum distillation",
  plot: [0.8, 0.52],
  build(k) {
    const x = 0.12, y = 0.12;
    k.paint(P.concrete).pad(1.6, 1.04);
    const steps: [number, number][] = [[0, 0.13], [0.26, 0.13], [0.4, 0.25], [0.98, 0.25], [1.12, 0.14], [1.34, 0.14]];
    if (k.far) {
      k.paint(P.clad).column(x, y, 0, [[0, 0.16], [0.36, 0.28], [0.98, 0.28], [1.3, 0.13]], 6);
      k.paint(P.furnace).post(-0.5, 0.1, 0, 0.2, 0.55, { sides: 6 }).paint(P.stack).post(-0.5, 0.1, 0.5, 0.045, 0.75, { sides: 3 });
      k.paint(P.steel).box(0.6, -0.1, 0, 0.3, 0.5, 0.26);
      k.lamp(x, y - 0.3, 0.7, { size: 0.3 }).lamp(-0.3, -0.36, 0.2, { size: 0.28 });
      return;
    }
    k.lamp(x - 0.2, y - 0.22, 0.72, { size: 0.14 }).lamp(x + 0.1, y - 0.16, 1.24, { size: 0.13 }).lamp(x + 0.18, y - 0.22, 0.36, { size: 0.13 });
    const r = (z: number) => (z < 0.3 ? 0.13 : z < 1.05 ? 0.25 : 0.14);
    if (k.near) k.paint(P.dark).post(x, y, 0, 0.14, 0.14, { cap: false });
    k.paint(P.clad).column(x, y, 0.08, steps);
    k.paint(P.cladDim);
    for (const z of k.near ? [0.5, 0.64, 0.78, 0.92] : [0.6]) k.hoop(x, y, z + 0.06, 0.25, 0.012, 0.022);
    decks(k, x, y, r, k.near ? [0.38, 0.72, 1.14, 1.36] : [0.72, 1.24]);
    // Steam jets and the wide line to the condenser.
    k.paint(P.pipePale).pipe([[x, y, 1.48], [x, y, 1.6], [x + 0.36, y + 0.06, 1.6], [x + 0.36, y + 0.06, 0.6]], 0.048);
    k.paint(P.steel).drum(x + 0.42, y + 0.06, 0.56, 0.075, 0.4, 0.1);
    k.paint(P.iron);
    if (k.near) k.frame(x + 0.42, y + 0.06, 0, 0.4, 0.26, 0.48, 2, 2);
    else k.box(x + 0.42, y + 0.06, 0, 0.36, 0.24, 0.48);

    // Upright round heater.
    k.paint(P.furnace).post(-0.5, 0.12, 0.05, 0.17, 0.5, { cap: false }).post(-0.5, 0.12, 0.55, 0.17, 0.13, { top: 0.07 });
    k.post(-0.5, 0.12, 0.68, 0.07, 0.12);
    k.paint(P.stack).post(-0.5, 0.12, 0.8, 0.036, 0.55, { top: 0.03 });
    if (k.near) {
      k.paint(P.grate).deck(-0.5, 0.12, 0.55, 0.16, 0.225, -2.8, 4.4).deck(-0.5, 0.12, 1.2, 0.03, 0.075);
      k.paint(P.iron).ladder(-0.5, 0.12, 0.04, 0.6, 0.17, -0.3).ladder(-0.5, 0.12, 0.6, 1.24, 0.035, 0.9);
    }
    k.glow(0.5, () => k.paint(P.furnace).lathe([-0.5, 0.12, 0.1], [0, 0, 1], [[0, 0.173], [0.022, 0.173]], k.near ? 16 : 8));
    k.lamp(-0.5, -0.08, 0.16, { size: 0.13, power: 0.65, reach: 0.3 });
    k.paint(P.pipeWarm).pipe([[-0.34, 0.12, 0.42], [-0.18, 0.12, 0.42], [-0.18, 0.12, 0.34], [x - 0.12, 0.12, 0.34]], 0.034);

    k.paint(P.steel).exchangers(-0.2, -0.3, k.near ? 6 : 3, k.near ? 0.13 : 0.25, 0.045, 0.26);
    pumps(k, -0.66, -0.36, 4, 0.1);
    pole(k, -0.32, -0.42);
    pole(k, 0.66, -0.4);
  },
};

const cracker: Model = {
  name: "Catalytic cracking",
  plot: [0.88, 0.46],
  build(k) {
    k.paint(P.concrete).pad(1.76, 0.92);
    if (k.far) {
      k.paint(P.reactor).column(-0.42, 0.08, 0, [[0, 0.26], [0.95, 0.26]], 7);
      k.paint(P.clad).column(0.06, 0.08, 0, [[0, 0.1], [0.6, 0.1], [0.72, 0.17], [1.36, 0.17]], 5);
      k.column(0.58, 0.1, 0, [[0, 0.12], [1.5, 0.12]], 5);
      k.lamp(-0.3, -0.24, 0.7, { size: 0.3 }).lamp(0.1, -0.12, 1.1, { size: 0.28 }).lamp(0.5, -0.3, 0.25, { size: 0.28 });
      return;
    }
    k.lamp(-0.28, -0.18, 0.86, { size: 0.15 }).lamp(0.12, -0.1, 1.06, { size: 0.15 }).lamp(0.56, -0.06, 1.0, { size: 0.13 });
    // Regenerator: wide, with a cyclone dome.
    const gx = -0.46, gy = 0.1;
    if (k.near) k.paint(P.dark).post(gx, gy, 0, 0.17, 0.2, { cap: false });
    k.paint(P.reactor).column(gx, gy, 0.12, [[0, 0.12], [0.14, 0.22], [0.52, 0.22], [0.62, 0.27], [0.98, 0.27]], k.near ? 16 : 8);
    if (k.near) k.paint(P.cladDim).hoop(gx, gy, 0.76, 0.27, 0.01, 0.025).hoop(gx, gy, 1.06, 0.26, 0.014, 0.025);
    k.paint(P.reactor, 1.06).post(gx, gy, 1.2, 0.09, 0.1);
    decks(k, gx, gy, (z) => (z < 0.66 ? 0.22 : 0.27), k.near ? [0.5, 1.04] : [0.9], -2.4);

    // Reactor on its stripper, and the riser beside it.
    const rx = 0.08, ry = 0.1;
    k.paint(P.dark).post(rx, ry, 0, 0.09, 0.3, { cap: false });
    k.paint(P.clad).column(rx, ry, 0.28, [[0, 0.05], [0.12, 0.085], [0.52, 0.085], [0.64, 0.155], [1.12, 0.155]], k.near ? 13 : 7);
    if (k.near) k.paint(P.cladDim).hoop(rx, ry, 1.32, 0.15, 0.01, 0.022);
    decks(k, rx, ry, (z) => (z < 0.86 ? 0.085 : 0.155), k.near ? [0.62, 1.36] : [1.1], -1.4);
    k.paint(P.pipeWarm).pipe([[rx + 0.21, ry - 0.03, 0.12], [rx + 0.21, ry - 0.03, 1.32], [rx + 0.12, ry - 0.02, 1.4]], 0.036);
    // Slanting standpipes: spent catalyst one way, fresh catalyst the other.
    k.paint(P.hot).pipe([[rx - 0.03, ry - 0.02, 0.5], [gx + 0.16, gy - 0.02, 0.36]], 0.044);
    k.pipe([[gx + 0.14, gy - 0.12, 0.42], [rx + 0.2, ry - 0.05, 0.16]], 0.038, k.near ? 7 : 3);
    if (k.near) for (const [px, py, pz] of [[-0.12, 0.08, 0.435], [-0.02, -0.02, 0.27]] as V3[]) k.paint(P.rust).box(px, py - 0.02, pz - 0.05, 0.05, 0.1, 0.1);

    // Flue gas to the stack.
    k.paint(P.pipePale).pipe([[gx, gy, 1.3], [gx, gy, 1.42], [gx - 0.32, gy + 0.12, 1.42], [gx - 0.32, gy + 0.12, 0.6]], 0.05, k.near ? 8 : 4);
    k.paint(P.stack).post(gx - 0.32, gy + 0.12, 0, 0.062, 0.62, { cap: false });
    // Main fractionator.
    const fx = 0.58, fy = 0.14;
    if (k.near) k.paint(P.dark).post(fx, fy, 0, 0.12, 0.1, { cap: false });
    k.paint(P.clad).column(fx, fy, 0.08, [[0, 0.115], [0.9, 0.115], [0.98, 0.09], [1.5, 0.09]], k.near ? 13 : 7);
    decks(k, fx, fy, (z) => (z < 1 ? 0.115 : 0.09), k.near ? [0.62, 1.36] : [], 0.4);
    k.paint(P.pipePale).pipe([[rx, ry, 1.48], [rx, ry, 1.56], [rx + 0.34, ry + 0.06, 1.56], [rx + 0.34, ry + 0.06, 0.3], [fx - 0.1, fy, 0.3]], 0.036, k.near ? 7 : 3);
    k.pipe([[fx, fy, 1.64], [fx, fy, 1.72], [fx + 0.2, fy, 1.72], [fx + 0.2, fy, 0.44]], 0.026, k.near ? 5 : 3);

    if (k.near) k.paint(P.iron).frame(rx, ry, 0, 0.4, 0.42, 0.9, 1, 2, 0.012).stairs(rx + 0.24, ry + 0.02, 0, 0.36, 0.9, 2);
    // Air blower house.
    k.paint(P.wall).box(-0.12, -0.3, 0, 0.34, 0.18, 0.16, { bevel: 0.006 }).paint(P.slate).box(-0.12, -0.3, 0.16, 0.36, 0.2, 0.05, { topDepth: 0.04 });
    k.windows(-0.12, -0.392, 0.06, 0.28, 0.05, k.near ? 3 : 2);
    k.paint(P.steel).exchangers(0.38, -0.28, k.near ? 3 : 2, k.near ? 0.17 : 0.28, k.near ? 0.05 : 0.055, 0.24);
    pumps(k, -0.74, -0.34, 2, 0.14);
    pole(k, -0.38, -0.36);
    pole(k, 0.22, -0.38);
    pole(k, 0.8, -0.3);
  },
};

/** Two coke drums. Modules stand side by side to make four, six or eight. */
const coker: Model = {
  name: "Coking, one pair of drums",
  plot: [0.5, 0.84],
  build(k) {
    const back = 0.12;
    k.paint(P.concrete).pad(1, 1.68);
    // The coke pit: a sunken black floor inside a wall.
    k.paint(P.coke).sheet(0, -0.52, k.far ? 0.02 : 0.018, 0.96, 0.54);
    if (k.far) {
      k.paint(P.concrete).box(0, back, 0, 0.94, 0.5, 0.4);
      k.paint(P.reactor).post(-0.23, back, 0.4, 0.17, 0.72, { sides: 5 }).post(0.23, back, 0.4, 0.17, 0.72, { sides: 5 });
      k.paint(P.iron).post(-0.23, back, 1.1, 0.15, 0.9, { top: 0.04, sides: 3, cap: false }).post(0.23, back, 1.1, 0.15, 0.9, { top: 0.04, sides: 3, cap: false });
      k.lamp(-0.2, -0.16, 1.1, { size: 0.28 }).lamp(0.25, -0.2, 0.4, { size: 0.28 });
      return;
    }
    k.lamp(-0.23, back - 0.26, 1.2, { size: 0.15 }).lamp(0.23, back - 0.26, 0.76, { size: 0.15 }).lamp(0.23, back, 2.04, { size: 0.09, power: 0.6, reach: 0.2 });
    k.paint(P.concrete, 0.9).box(0, -0.8, 0, 1, 0.03, 0.09).box(0, -0.24, 0, 1, 0.03, 0.09);
    if (k.near) {
      k.paint(P.coke);
      for (const [x, y, r, h] of [[-0.26, -0.5, 0.2, 0.12], [0.02, -0.58, 0.17, 0.09], [0.28, -0.46, 0.19, 0.13]] as const) k.post(x, y, 0.016, r, h, { top: 0.03, sides: 9 });
    } else k.paint(P.coke, 1.4).post(-0.2, -0.52, 0.016, 0.22, 0.11, { top: 0.03, sides: 6 });
    // Bridge crane over the pit.
    k.paint(P.yellow).beam([0.1, -0.82, 0.3], [0.1, -0.22, 0.3], 0.03, 0.04);
    k.paint(P.iron);
    if (k.near) for (const y of [-0.81, -0.23]) { k.beam([-0.5, y, 0.26], [0.5, y, 0.26], 0.022); for (const x of [-0.42, 0, 0.42]) k.beam([x, y, 0.08], [x, y, 0.26], 0.02); }

    // Drums in an open steel tower.
    for (const x of [-0.24, 0.24]) {
      k.paint(k.near ? P.hot : P.reactor).column(x, back, 0.42, [[0, 0.05], [0.16, 0.16], [0.66, 0.16]]);
      k.paint(P.cladDim).hoop(x, back, 0.8, 0.16, 0.008, 0.02);
      k.paint(P.iron);
      if (k.near) k.lattice(x, back, 1.3, 0.24, 0.09, 0.82, 5, 0.011).paint(P.rust).box(x, back, 2.12, 0.12, 0.12, 0.05).paint(P.iron).rod([x, back, 1.18], [x, back, 2.1], 0.009, 4);
      else k.paint(P.steel, 0.92).post(x, back, 1.28, 0.16, 0.86, { top: 0.055, sides: 4, cap: false }).paint(P.rust).box(x, back, 2.12, 0.12, 0.12, 0.06);
    }
    k.paint(P.rust);
    if (k.near) {
      k.frame(0, back, 0, 0.98, 0.52, 1.28, 4, 4, 0.014);
      k.paint(P.grate).sheet(0, back, 1.29, 0.98, 0.52).sheet(0, back - 0.22, 0.64, 0.98, 0.08).sheet(0, back + 0.22, 0.64, 0.98, 0.08);
      k.rail([[-0.49, back - 0.26, 1.29], [-0.16, back - 0.26, 1.29], [0.16, back - 0.26, 1.29], [0.49, back - 0.26, 1.29]]);
      k.paint(P.iron).stairs(-0.485, back - 0.1, 0, 0.3, 1.28, 6, 0.045);
    } else {
      for (const x of [-0.48, 0, 0.48]) k.beam([x, back - 0.26, 0], [x, back - 0.26, 1.28], 0.034);
      for (const z of [0.42, 0.86]) k.beam([-0.5, back - 0.26, z], [0.5, back - 0.26, z], 0.03);
      k.paint(P.concrete, 1.1).box(0, back, 0, 0.98, 0.46, 0.4).paint(P.grate).box(0, back, 1.24, 1, 0.54, 0.05);
    }
    // Heater at the back.
    k.paint(P.furnace).box(0, 0.64, 0, 0.72, 0.24, 0.36, { bevel: 0.006 }).box(0, 0.64, 0.36, 0.7, 0.22, 0.12, { topDepth: 0.08, topWidth: 0.5 });
    k.paint(P.stack).post(0.16, 0.64, 0.46, 0.034, 0.75);
    if (k.near) k.post(-0.16, 0.64, 0.46, 0.034, 0.75);
    k.paint(P.pipeWarm).pipe([[0, 0.5, 0.3], [0, 0.42, 0.3], [0, 0.42, 0.5], [0, back + 0.1, 0.5]], 0.028);
    k.lamp(-0.4, -0.84, 0.24, { size: 0.12, power: 0.8 }).lamp(0.4, -0.22, 0.34, { size: 0.13 }).lamp(-0.42, -0.2, 0.34, { size: 0.12, power: 0.8 }).lamp(0, 0.46, 0.3, { size: 0.12, power: 0.6 });
  },
};

const hydro: Model = {
  name: "Hydroprocessing",
  plot: [0.84, 0.44],
  build(k) {
    k.paint(P.concrete).pad(1.68, 0.88);
    const at = [-0.52, -0.2, 0.12];
    if (k.far) {
      for (const x of at) k.paint(P.reactor).column(x, 0.06, 0, [[0, 0.12], [0.95, 0.12]], 5);
      k.paint(P.yellow).beam([-0.72, 0.06, 1.28], [0.32, 0.06, 1.28], 0.07);
      k.paint(P.wall).box(0.58, 0.02, 0, 0.42, 0.44, 0.24);
      k.lamp(-0.36, -0.2, 0.6, { size: 0.3 }).lamp(0.36, -0.32, 0.24, { size: 0.28 });
      return;
    }
    k.lamp(-0.36, -0.1, 0.92, { size: 0.15 }).lamp(-0.04, -0.12, 0.5, { size: 0.15 }).lamp(0.44, -0.3, 0.26, { size: 0.13 });
    at.forEach((x, i) => {
      const h = 0.98 + 0.06 * i;
      if (k.near) k.paint(P.dark).post(x, 0.08, 0, 0.1, 0.16, { cap: false });
      k.paint(P.reactor).column(x, 0.08, 0.14, [[0, 0.108], [h - 0.2, 0.108]]);
      // Heavy bolted cover and the elbow above it.
      k.paint(P.iron).hoop(x, 0.08, h - 0.1, 0.1, 0.022, 0.045);
      if (k.near) k.hoop(x, 0.08, 0.2, 0.106, 0.014, 0.035);
      if (k.near) k.post(x, 0.08, h - 0.02, 0.05, 0.05);
      k.paint(P.pipeWarm).pipe([[x, 0.08, h + 0.02], [x, 0.08, h + 0.1], [x + 0.16, 0.08, h + 0.1], [x + 0.16, 0.08, 0.14]], 0.024);
      if (k.near) { k.paint(P.grate).deck(x, 0.08, h - 0.2, 0.108, 0.17, -2.9, 4.2); k.paint(P.iron).ladder(x, 0.08, 0.04, h - 0.14, 0.108, 0.9 + i); }
    });
    // Crane beam over the reactors.
    k.paint(P.yellow);
    for (const x of [-0.72, 0.36]) for (const y of [-0.12, 0.28]) k.beam([x, y, 0], [x, 0.08 + (y - 0.08) * 0.35, 1.36], 0.028);
    k.beam([-0.78, 0.08, 1.37], [0.42, 0.08, 1.37], 0.04, 0.06);
    if (k.near) k.paint(P.iron).box(-0.36, 0.08, 1.27, 0.09, 0.09, 0.07).rod([-0.36, 0.08, 1.14], [-0.36, 0.08, 1.28], 0.005, 3);

    // Compressor hall.
    k.paint(P.wall).box(0.62, 0.12, 0, 0.36, 0.4, 0.2, { bevel: 0.008 }).paint(P.slate).box(0.62, 0.12, 0.2, 0.39, 0.43, 0.07, { topWidth: 0.05, topDepth: 0.4 });
    k.windows(0.62, -0.082, 0.08, 0.3, 0.06, 3);
    // Separators, treater and a small heater.
    k.paint(P.steel).drum(0.2, -0.22, 0.13, 0.06, 0.34, 0.04);
    k.paint(P.clad).column(0.4, 0.3, 0, [[0, 0.05], [1.05, 0.05]]);
    if (k.near) { decks(k, 0.4, 0.3, () => 0.05, [0.45, 0.85], 1); for (const x of [0.1, 0.3]) k.paint(P.concrete).box(x, -0.22, 0, 0.03, 0.1, 0.1); }
    k.paint(P.steel).exchangers(-0.6, -0.28, k.near ? 5 : 3, k.near ? 0.12 : 0.2, 0.042, 0.22);
    pole(k, -0.72, -0.36);
    pole(k, 0.02, -0.38);
    pole(k, 0.78, -0.34);
  },
};

const reformer: Model = {
  name: "Catalytic reforming",
  plot: [0.86, 0.46],
  build(k) {
    k.paint(P.concrete).pad(1.72, 0.92);
    const balls = [[-0.58, 0.1], [-0.28, 0.12], [0.06, 0.14]] as const;
    if (k.far) {
      k.paint(P.furnace).box(-0.2, 0.22, 0, 1.2, 0.3, 0.42);
      k.paint(P.stack);
      for (const x of [-0.6, -0.2, 0.2]) k.post(x, 0.22, 0.42, 0.05, 0.62, { sides: 3 });
      k.paint(P.clad);
      for (const [x, r] of balls) k.dome(x, -0.2, 0, r * 1.15, r * 2.6, 5);
      k.column(0.64, 0.12, 0, [[0, 0.08], [1.35, 0.08]], 4);
      k.lamp(-0.4, -0.04, 0.3, { size: 0.3 }).lamp(0.4, -0.3, 0.24, { size: 0.28 });
      return;
    }
    // One long furnace with a cell and a stack for each reactor.
    k.paint(P.furnace).box(-0.24, 0.24, 0.04, 1.12, 0.26, 0.38, { bevel: 0.006 }).box(-0.24, 0.24, 0.42, 1.1, 0.24, 0.1, { topDepth: 0.1 });
    for (let i = 0; i < 4; i++) {
      const x = -0.66 + i * 0.28;
      if (k.near) k.paint(P.furnace, 0.9).box(x, 0.24, 0.52, 0.14, 0.1, 0.06);
      k.paint(P.stack).post(x, 0.24, 0.58, 0.03, 0.42 + (i === 3 ? 0.3 : 0), { top: 0.026, sides: k.near ? 7 : 4 });
      if (k.near) k.paint(P.iron).beam([x + 0.14, 0.106, 0.04], [x + 0.14, 0.106, 0.42], 0.014);
    }
    k.windows(-0.24, 0.104, 0.1, 1.06, 0.045, k.near ? 12 : 4, 0.55);
    k.lamp(-0.5, 0.02, 0.22, { size: 0.14 }).lamp(0.06, 0.02, 0.22, { size: 0.14 }).lamp(0.64, -0.02, 0.9, { size: 0.13 });
    // Reactors, each larger than the one before.
    for (const [x, r] of balls) {
      const z = 0.16 + r;
      k.paint(P.reactor, 1.08).sphere(x, -0.18, z, r);
      k.paint(P.iron).post(x, -0.18, 0, r * 0.55, 0.18, { cap: false, sides: k.near ? 7 : 4 });
      if (k.near) k.post(x, -0.18, z + r * 0.96, 0.035, 0.06);
      k.paint(P.pipeWarm).pipe([[x, -0.18, z + r + 0.04], [x, -0.18, z + r + 0.12], [x + 0.02, 0.12, z + r + 0.12], [x + 0.02, 0.12, 0.3]], 0.022, k.near ? 6 : 3);
      if (k.near) k.paint(P.grate).deck(x, -0.18, z, r, r + 0.055, -2.7, 4).paint(P.iron).ladder(x, -0.18, 0.02, z + 0.05, r, 0.7);
    }
    // Stabilizer column and separator.
    k.paint(P.clad).column(0.64, 0.16, 0, [[0, 0.07], [1.35, 0.07]]);
    decks(k, 0.64, 0.16, () => 0.07, k.near ? [0.4, 0.8, 1.2] : [0.8]);
    k.paint(P.pipePale).pipe([[0.64, 0.16, 1.38], [0.64, 0.16, 1.45], [0.46, 0.16, 1.45], [0.46, 0.16, 0.36]], 0.022);
    k.paint(P.steel).drum(0.56, -0.2, 0.2, 0.075, 0.42).paint(P.concrete).box(0.42, -0.2, 0, 0.03, 0.12, 0.16).box(0.7, -0.2, 0, 0.03, 0.12, 0.16);
    pumps(k, 0.38, -0.38, 4, 0.1);
    pole(k, -0.42, -0.4);
    pole(k, 0.28, -0.4);
    pole(k, 0.8, -0.38);
  },
};

const alky: Model = {
  name: "Alkylation",
  plot: [0.84, 0.48],
  build(k) {
    k.paint(P.concrete).pad(1.68, 0.96);
    const ball = (x: number, y: number, r: number) => {
      const z = 0.14 + r;
      k.paint(P.sphere).sphere(x, y, z, r);
      if (k.far) return;
      k.paint(P.steel);
      const legs = k.near ? 8 : 5;
      for (let i = 0; i < legs; i++) {
        const a = (i / legs) * TAU + 0.2, c = Math.cos(a) * r * 0.94, s = Math.sin(a) * r * 0.94;
        k.rod([x + c, y + s, 0], [x + c, y + s, z], 0.013, k.near ? 5 : 3);
      }
      k.paint(P.grate).deck(x, y, z + r * 0.97, 0, 0.06);
      if (k.near) k.paint(P.cladDim).hoop(x, y, z - 0.008, r, 0.006, 0.016);
    };
    if (k.far) {
      ball(-0.52, 0.14, 0.24);
      k.paint(P.steel).box(0.2, -0.2, 0, 0.7, 0.36, 0.26);
      k.paint(P.clad).column(0.02, 0.24, 0, [[0, 0.075], [1.5, 0.075]], 4).column(0.58, 0.2, 0, [[0, 0.09], [1, 0.09]], 4);
      k.lamp(-0.3, -0.24, 0.3, { size: 0.3 }).lamp(0.3, -0.02, 0.6, { size: 0.28 });
      return;
    }
    k.lamp(-0.32, -0.04, 0.34, { size: 0.14 }).lamp(0.1, 0.12, 0.98, { size: 0.13 }).lamp(0.24, -0.4, 0.3, { size: 0.13 });
    ball(-0.58, 0.18, 0.2);
    ball(-0.6, -0.26, 0.15);
    // Settlers: long lying vessels on saddles, side by side.
    for (let i = 0; i < 3; i++) {
      const y = -0.36 + i * 0.17;
      k.paint(P.clad, 1 - i * 0.04).drum(0.24, y, 0.2, 0.072, 0.78);
      k.paint(P.concrete);
      if (k.near) for (const x of [0, 0.48]) k.box(x, y, 0, 0.04, 0.12, 0.15);
      if (k.near) k.paint(P.pipe).pipe([[0.04 + i * 0.1, y, 0.27], [0.04 + i * 0.1, y, 0.36], [0.04 + i * 0.1, 0.1, 0.36], [0.04 + i * 0.1, 0.1, 0.1]], 0.014);
    }
    // Isostripper and depropanizer.
    k.paint(P.clad).column(0.02, 0.28, 0, [[0, 0.065], [1.6, 0.065]]).column(0.3, 0.3, 0, [[0, 0.05], [1.12, 0.05]]).column(0.68, 0.2, 0, [[0, 0.08], [0.85, 0.08]]);
    decks(k, 0.02, 0.28, () => 0.065, k.near ? [0.45, 0.85, 1.2, 1.5] : [0.9]);
    decks(k, 0.3, 0.3, () => 0.05, k.near ? [0.5, 0.95] : [0.9], 0.8);
    k.paint(P.pipePale).pipe([[0.02, 0.28, 1.62], [0.02, 0.28, 1.7], [0.17, 0.3, 1.7], [0.17, 0.3, 0.3]], 0.022);
    if (k.near) k.coolers(0.5, 0.36, 0.34, 0.24, 0.16, 2, P.steel, P.dark);
    pole(k, -0.34, -0.42);
    pole(k, 0.76, -0.4);
    k.lamp(0.68, 0.06, 0.6, { size: 0.12, power: 0.7 });
  },
};

const isom: Model = {
  name: "Isomerization",
  plot: [0.72, 0.44],
  build(k) {
    k.paint(P.concrete).pad(1.44, 0.88);
    if (k.far) {
      k.paint(P.clad).column(0.32, 0.1, 0, [[0, 0.1], [1.5, 0.1]], 5);
      k.paint(P.reactor).column(-0.36, 0.08, 0, [[0, 0.11], [0.7, 0.11]], 5).column(-0.06, 0.08, 0, [[0, 0.11], [0.7, 0.11]], 5);
      k.lamp(0, -0.2, 0.4, { size: 0.3 });
      return;
    }
    k.lamp(-0.22, -0.06, 0.62, { size: 0.14 }).lamp(0.34, -0.06, 0.94, { size: 0.14 });
    for (const x of [-0.44, -0.16]) {
      k.paint(P.dark).post(x, 0.1, 0, 0.085, 0.12, { cap: false }).paint(P.reactor).column(x, 0.1, 0.1, [[0, 0.09], [0.6, 0.09]]);
      k.paint(P.iron).hoop(x, 0.1, 0.62, 0.088, 0.014, 0.03);
      k.paint(P.pipeWarm).pipe([[x, 0.1, 0.74], [x, 0.1, 0.84], [x + 0.14, 0.1, 0.84], [x + 0.14, 0.1, 0.12]], 0.018);
    }
    k.paint(P.clad).column(0.34, 0.14, 0, [[0, 0.075], [1.55, 0.075]]);
    decks(k, 0.34, 0.14, () => 0.075, k.near ? [0.4, 0.8, 1.15, 1.46] : [0.7, 1.35]);
    k.paint(P.pipePale).pipe([[0.34, 0.14, 1.58], [0.34, 0.14, 1.66], [0.54, 0.14, 1.66], [0.54, 0.14, 0.4]], 0.022);
    k.coolers(0.5, 0.12, 0.34, 0.26, 0.3, 2, P.steel, P.dark);
    k.paint(P.steel).drum(-0.3, -0.24, 0.11, 0.055, 0.38).exchangers(0.1, -0.24, k.near ? 5 : 3, k.near ? 0.12 : 0.18, 0.04, 0.22);
    pole(k, -0.6, -0.34);
    pole(k, 0.02, -0.38);
    pole(k, 0.64, -0.36);
  },
};

const hydrogen: Model = {
  name: "Hydrogen production",
  plot: [0.78, 0.44],
  build(k) {
    k.paint(P.concrete).pad(1.56, 0.88);
    if (k.far) {
      k.paint(P.furnace).box(-0.34, 0.08, 0, 0.62, 0.42, 0.66);
      k.paint(P.stack).post(0.1, 0.18, 0, 0.05, 1.35, { sides: 4 });
      k.paint(P.house).box(0.48, 0, 0, 0.36, 0.34, 0.4);
      k.lamp(-0.3, -0.2, 0.4, { size: 0.3 }).lamp(0.44, -0.3, 0.24, { size: 0.26 });
      return;
    }
    // Tube furnace with a penthouse, and the flue duct to its stack.
    k.paint(P.furnace).box(-0.38, 0.1, 0.04, 0.56, 0.4, 0.52, { bevel: 0.006 }).paint(P.wall).box(-0.38, 0.1, 0.56, 0.58, 0.42, 0.14, { bevel: 0.008 });
    k.paint(P.stack).box(-0.02, 0.18, 0.12, 0.2, 0.14, 0.18).post(0.14, 0.18, 0, 0.042, 1.42, { top: 0.034 });
    k.paint(P.steel).drum(-0.38, 0.1, 0.78, 0.055, 0.42);
    if (k.near) {
      k.paint(P.iron);
      for (let i = 0; i <= 6; i++) k.beam([-0.65 + i * 0.09, -0.108, 0.04], [-0.65 + i * 0.09, -0.108, 0.56], 0.012);
      k.paint(P.grate).deck(0.14, 0.18, 1.2, 0.036, 0.085);
      k.paint(P.iron).ladder(0.14, 0.18, 0.05, 1.24, 0.04, -0.4).stairs(-0.72, 0.1, 0, 0.34, 0.6, 3, 0.04);
    }
    k.windows(-0.38, -0.116, 0.1, 0.5, 0.05, k.near ? 6 : 3, 0.55).windows(-0.38, -0.113, 0.6, 0.48, 0.045, k.near ? 6 : 3, 0.7);
    k.lamp(-0.38, -0.18, 0.4, { size: 0.15 }).lamp(0.46, -0.06, 0.5, { size: 0.14 });
    // Two rows of adsorber vessels, all alike.
    k.paint(P.house);
    for (let i = 0; i < 5; i++) for (const y of [-0.02, 0.18]) if (k.near || y > 0 || i % 2 === 0) k.vessel(0.3 + i * 0.095, y, 0.04, 0.036, 0.46);
    k.paint(P.pipe).pipe([[0.26, 0.08, 0.08], [0.72, 0.08, 0.08]], 0.02).pipe([[0.26, 0.08, 0.54], [0.72, 0.08, 0.54]], 0.016);
    k.paint(P.reactor).column(-0.02, -0.12, 0, [[0, 0.055], [0.5, 0.055]]).column(0.14, -0.14, 0, [[0, 0.055], [0.42, 0.055]]);
    k.paint(P.steel).exchangers(-0.6, -0.28, k.near ? 5 : 2, k.near ? 0.12 : 0.24, 0.04, 0.2);
    pole(k, -0.1, -0.36);
    pole(k, 0.66, -0.34);
  },
};

const sulfur: Model = {
  name: "Sulfur recovery",
  plot: [0.72, 0.44],
  build(k) {
    k.paint(P.concrete).pad(1.44, 0.88);
    if (k.far) {
      k.paint(P.sulfur).post(0.44, -0.14, 0, 0.24, 0.2, { top: 0.05, sides: 6 });
      k.paint(P.steel).box(-0.24, 0.04, 0, 0.62, 0.3, 0.34);
      k.paint(P.stack).post(0.28, 0.24, 0, 0.05, 1.3, { sides: 4 });
      k.lamp(-0.1, -0.24, 0.3, { size: 0.3 });
      return;
    }
    // Store: a small heap between walls.
    k.paint(P.concrete, 1.15).box(0.46, -0.36, 0, 0.44, 0.024, 0.12).box(0.68, -0.18, 0, 0.024, 0.38, 0.12).box(0.24, -0.18, 0, 0.024, 0.38, 0.12);
    k.paint(P.sulfur).post(0.46, -0.18, 0.012, 0.17, 0.13, { top: 0.03, sides: k.near ? 11 : 7 }).paint(P.sulfur, 0.9).post(0.38, -0.24, 0.012, 0.1, 0.07, { top: 0.03, sides: 7 });
    // Converters on a steel table, reaction furnace below.
    k.paint(P.iron);
    if (k.near) k.frame(-0.26, 0.12, 0, 0.66, 0.34, 0.34, 3, 1).paint(P.grate).sheet(-0.26, 0.12, 0.35, 0.68, 0.36).rail([[-0.6, -0.06, 0.35], [-0.26, -0.06, 0.35], [0.08, -0.06, 0.35]]);
    else k.box(-0.26, 0.12, 0, 0.66, 0.32, 0.34);
    k.paint(P.reactor).drum(-0.26, 0.04, 0.44, 0.075, 0.56).drum(-0.26, 0.22, 0.44, 0.075, 0.56);
    k.paint(P.furnace).drum(-0.3, -0.22, 0.12, 0.075, 0.5);
    k.paint(P.pipeWarm).pipe([[-0.04, -0.22, 0.12], [0.08, -0.22, 0.12], [0.08, -0.22, 0.44], [0.02, 0.04, 0.44]], 0.026);
    // Incinerator stack and tail-gas column.
    k.paint(P.stack).post(0.36, 0.22, 0, 0.06, 0.26).post(0.36, 0.22, 0.26, 0.04, 1.14, { top: 0.032 });
    k.paint(P.clad).column(0.16, 0.24, 0, [[0, 0.05], [0.82, 0.05]]);
    if (k.near) { k.paint(P.grate).deck(0.36, 0.22, 1.1, 0.034, 0.085); k.paint(P.iron).ladder(0.36, 0.22, 0.05, 1.14, 0.04, -0.9); decks(k, 0.16, 0.24, () => 0.05, [0.4, 0.7], 2); }
    k.lamp(-0.26, -0.1, 0.42, { size: 0.15 }).lamp(0.46, -0.02, 0.24, { size: 0.13 });
    pole(k, -0.62, -0.36);
    pole(k, 0.12, -0.38);
  },
};

const flare: Model = {
  name: "Flare",
  plot: [0.4, 0.4],
  moves: 13,
  build(k) {
    const top = 2.5;
    k.lamp(0, 0, top, { size: k.far ? 0.22 : 0.17, kind: LAMP.flame, power: 1, reach: 1.1 });
    k.paint(P.gravel).pad(0.8, 0.8);
    if (k.far) {
      k.paint(P.stack).post(0, 0, 0, 0.09, top, { top: 0.055, sides: 3 });
      return;
    }
    // From afar the mast stands for its lattice too: a flame must not float in the air.
    if (k.near) k.paint(P.steel).post(0, 0, 0, 0.03, top, { top: 0.022 }); else k.paint(P.stack).post(0, 0, 0, 0.075, top, { top: 0.036, sides: 4 });
    if (k.near) {
      k.paint(P.iron).lattice(0, 0, 0, 0.3, 0.075, 2.3, 11, 0.009);
      k.paint(P.grate).deck(0, 0, 2.3, 0.03, 0.09);
      k.paint(P.dark).post(0, 0, top - 0.1, 0.03, 0.1, { top: 0.036 });
    } else k.paint(P.iron).deck(0, 0, 2.2, 0.03, 0.1);
    k.paint(P.steel).drum(0.16, -0.24, 0.1, 0.06, 0.3).paint(P.pipe).pipe([[0.02, -0.02, 0.12], [0.02, -0.24, 0.12]], 0.026);
    k.lamp(0.24, -0.34, 0.2, { size: 0.11, power: 0.6 });
  },
};

const cooling: Model = {
  name: "Cooling tower",
  plot: [0.9, 0.34],
  moves: 60,
  build(k) {
    const cells = k.near ? 5 : k.middle ? 4 : 3, long = 1.72;
    k.paint(P.concrete).pad(1.8, 0.68);
    k.paint(P.wall, 0.86).box(0, 0, 0, long, 0.46, 0.34, { topDepth: 0.54, bevel: 0 });
    if (!k.far) {
      // Louvres where the air goes in.
      k.paint(P.dark);
      const lines = k.near ? 6 : 2;
      for (let i = 0; i < lines; i++) {
        const z = 0.04 + (0.24 * i) / lines, y = -0.23 - (0.04 * z) / 0.34 - 0.003;
        k.quad([-long / 2, y, z], [long / 2, y, z], [long / 2, y - 0.002, z + 0.13 / lines], [-long / 2, y - 0.002, z + 0.13 / lines]);
      }
    }
    k.paint(P.grate).sheet(0, 0, 0.343, long, 0.54);
    for (let i = 0; i < cells; i++) {
      const x = -long / 2 + (long * (i + 0.5)) / cells, r = k.far ? 0.2 : (long / cells) * 0.4;
      k.paint(P.wall).lathe([x, 0, 0.34], [0, 0, 1], k.far ? [[0, r], [0.14, r * 0.9]] : [[0, r], [0.07, r * 0.88], [0.15, r * 0.93]], k.near ? 18 : k.middle ? 9 : 5);
      k.paint(P.coke).disc(x, 0, k.far ? 0.47 : 0.45, r * 0.9, k.near ? 18 : k.middle ? 9 : 5);
      if (k.near) {
        k.paint(P.iron);
        for (const a of [0.3, 1.87]) k.beam([x - Math.cos(a) * r * 0.82, -Math.sin(a) * r * 0.82, 0.462], [x + Math.cos(a) * r * 0.82, Math.sin(a) * r * 0.82, 0.462], 0.03, 0.006);
      }
    }
    k.lamp(-0.5, -0.32, 0.22, { size: 0.12 }).lamp(0.5, -0.32, 0.22, { size: 0.12 });
    for (let i = 0; i < 2; i++) k.lamp(-0.42 + i * 0.86, 0, 0.5, { size: 0.36, kind: LAMP.steam, power: 1, reach: 0 });
    if (k.near) k.rail([[-long / 2, -0.26, 0.34], [-long / 4, -0.26, 0.34], [0, -0.26, 0.34], [long / 4, -0.26, 0.34], [long / 2, -0.26, 0.34]]).paint(P.iron).stairs(0.88, 0, 0, 0.4, 0.34, 1, 0.05);
  },
};

const rack: Model = {
  name: "Pipe rack",
  plot: [1, 0.1],
  near: 150,
  pool: 0,
  build(k) {
    const low = 0.13, high = 0.22;
    if (!k.near) {
      // Single pipes would be one pixel wide and flicker. A few bundles of unequal width stand for them, darker than the
      // vessels around them, with loops that let the pipes grow in the heat.
      const top = k.far ? 0.2 : high;
      k.paint(P.pipeBed);
      if (k.far) k.box(0, 0, 0, 2, 0.17, top);
      else {
        k.box(0, 0, low, 2, 0.18, top - low);
        for (const x of [-0.92, -0.31, 0.31, 0.92]) k.paint(P.iron, 0.8).box(x, 0, 0, 0.03, 0.15, low);
      }
      const bundles = [[-0.052, 0.058, P.pipe, 0.8], [0.004, 0.024, P.pipeWarm, 0.74], [0.052, 0.044, P.pipe, 0.66]] as const;
      for (const [y, wide, tone, shade] of bundles) k.paint(tone, shade).sheet(0, y, top + 0.006, 2, wide);
      if (k.middle) for (const x of [-0.6, 0.1, 0.66]) k.paint(P.pipe).beam([x, -0.07, top + 0.07], [x, 0.03, top + 0.07], 0.03).beam([x + 0.09, -0.07, top + 0.07], [x + 0.09, 0.03, top + 0.07], 0.03).beam([x, 0.03, top + 0.07], [x + 0.09, 0.03, top + 0.07], 0.03);
      k.lamp(-0.5, -0.12, 0.16, { size: k.far ? 0.2 : 0.085, power: 0.6, reach: 0.24 });
      if (k.middle) k.lamp(0.5, -0.12, 0.16, { size: 0.085, power: 0.6, reach: 0.24 });
      return;
    }
    const tones = [P.pipe, P.iron, P.pipeWarm, P.pipe, P.pipePale, P.iron, P.steel], bents = 11;
    k.paint(P.iron);
    for (let i = 0; i < bents; i++) {
      const x = -0.97 + (1.94 * i) / (bents - 1);
      for (const y of [-0.08, 0.08]) k.beam([x, y, 0], [x, y, high], 0.016);
      for (const z of [low - 0.012, high - 0.008]) k.beam([x, -0.095, z], [x, 0.095, z], 0.014);
    }
    // Pipes on two levels, thick and thin, with loops that let them grow in the heat.
    [[-0.07, 0.013], [-0.038, 0.01], [-0.008, 0.017], [0.03, 0.011], [0.062, 0.015]].forEach(([y, r], i) => k.paint(tones[i]!).rod([-1, y!, high + r!], [1, y!, high + r!], r!, 6));
    [[-0.066, 0.016], [-0.02, 0.012], [0.02, 0.014], [0.064, 0.012]].forEach(([y, r], i) => k.paint(tones[i + 2]!).rod([-1, y!, low + r!], [1, y!, low + r!], r!, 6));
    for (const x of [-0.62, 0.05, 0.7]) k.paint(P.pipePale).pipe([[x, -0.008, high + 0.03], [x, -0.008, 0.3], [x + 0.1, -0.008, 0.3], [x + 0.1, -0.008, high + 0.03]], 0.014);
    k.paint(P.grate).sheet(0, 0.1, low, 1.94, 0.03);
    for (const x of [-0.5, 0.5]) k.lamp(x, -0.1, 0.17, { size: 0.085, power: 0.6, reach: 0.22 });
  },
};

const control: Model = {
  name: "Control room",
  plot: [0.8, 0.5],
  build(k) {
    k.paint(P.road).pad(1.6, 1, 0, 0, 0.01);
    if (k.far) {
      k.paint(P.wall).box(-0.14, 0.1, 0, 1.1, 0.5, 0.26).box(0.52, 0.12, 0, 0.4, 0.42, 0.5);
      k.lamp(0, -0.3, 0.2, { size: 0.34 });
      return;
    }
    k.paint(P.wall).box(-0.2, 0.14, 0, 1, 0.44, 0.2, { bevel: 0.008 }).box(0.5, 0.14, 0, 0.34, 0.4, 0.42, { bevel: 0.008 });
    k.paint(P.slate).sheet(-0.2, 0.14, 0.203, 0.92, 0.36).sheet(0.5, 0.14, 0.423, 0.27, 0.33);
    k.windows(-0.2, -0.082, 0.08, 0.92, 0.07, k.near ? 9 : 4, 0.8).windows(0.5, -0.062, 0.08, 0.28, 0.07, 3, 0.7).windows(0.5, -0.062, 0.25, 0.28, 0.08, 3, 0.85);
    if (k.near) {
      k.paint(P.steel).box(-0.44, 0.2, 0.2, 0.12, 0.12, 0.06).box(-0.16, 0.22, 0.2, 0.1, 0.12, 0.05).box(0.14, 0.18, 0.2, 0.1, 0.1, 0.05);
      k.paint(P.iron).lattice(0.6, 0.26, 0.42, 0.06, 0.02, 0.42, 4, 0.006);
      k.paint(P.kerb).box(0, -0.13, 0, 1.4, 0.014, 0.012);
      const cars = [P.dark, P.house, P.tankCool, P.hullRed, P.dark, P.wall];
      cars.forEach((tone, i) => k.paint(tone).box(-0.62 + i * 0.13 + (i > 3 ? 0.13 : 0), -0.32, 0.012, 0.055, 0.12, 0.022).box(-0.62 + i * 0.13 + (i > 3 ? 0.13 : 0), -0.315, 0.034, 0.048, 0.06, 0.018));
    }
    k.lamp(-0.2, -0.14, 0.14, { size: 0.16, reach: 0.4 }).lamp(0.5, -0.12, 0.3, { size: 0.12 });
    pole(k, -0.7, -0.42, 0.22);
    pole(k, 0.2, -0.42, 0.22);
    pole(k, 0.7, -0.42, 0.22, 0.6);
  },
};

const asphalt: Model = {
  name: "Asphalt",
  plot: [0.72, 0.5],
  build(k) {
    k.paint(P.concrete).pad(1.44, 1);
    const tanks = [[-0.42, 0.18, 0.21, 0.36], [0.06, 0.2, 0.19, 0.42], [-0.44, -0.24, 0.17, 0.3]] as const;
    for (const [x, y, r, h] of tanks) {
      k.paint(P.asphalt, 1.25).solid(0, () => k.lathe([x, y, 0], [0, 0, 1], [[0, r], [h, r], [h + 0.05, 0]], k.far ? 5 : k.sides(r)));
      if (!k.far) k.paint(P.asphalt, 0.8).hoop(x, y, h - 0.02, r, 0.01, 0.02);
      if (k.near) {
        k.paint(P.grate).deck(x, y, h + 0.02, 0.03, 0.08).paint(P.iron).ladder(x, y, 0.02, h + 0.04, r, -1.1);
        k.paint(P.pipe).pipe([[x + r, y, 0.08], [x + r + 0.06, y, 0.08], [x + r + 0.06, -0.02, 0.08], [0.3, -0.02, 0.08]], 0.014);
      }
    }
    k.paint(P.clad).column(0.48, 0.26, 0, [[0, 0.07], [0.8, 0.07]], k.far ? 5 : undefined);
    // Truck loading bay.
    k.paint(P.slate).box(0.36, -0.28, 0.24, 0.5, 0.2, 0.03);
    if (k.far) k.box(0.36, -0.28, 0, 0.3, 0.1, 0.24);
    else {
      k.paint(P.iron);
      for (const x of [0.14, 0.58]) for (const y of [-0.36, -0.2]) k.beam([x, y, 0], [x, y, 0.24], 0.018);
      k.paint(P.car, 1.8).drum(0.36, -0.28, 0.085, 0.042, 0.28).paint(P.hullRed).box(0.55, -0.28, 0.02, 0.06, 0.07, 0.08);
      decks(k, 0.48, 0.26, () => 0.07, [0.45], 0);
    }
    k.lamp(-0.18, -0.06, 0.4, { size: 0.14 }).lamp(0.36, -0.28, 0.22, { size: 0.15 });
    pole(k, -0.14, -0.42);
  },
};

/** Warehouse, pipe stacks under a gantry crane, and containers. It stands where a plan has ground to spare. */
const stores: Model = {
  name: "Warehouse and pipe yard",
  plot: [0.9, 0.37],
  near: 110,
  pool: 0.3,
  build(k) {
    k.paint(P.gravel).pad(1.8, 0.74, 0, 0, 0.01);
    const house = { x: -0.5, y: 0.12, wide: 0.66, deep: 0.4, eaves: 0.15, ridge: 0.225 }, west = house.x - house.wide / 2, east = house.x + house.wide / 2, front = house.y - house.deep / 2, back = house.y + house.deep / 2;
    k.paint(P.wall, 0.92).box(house.x, house.y, 0, house.wide, house.deep, house.eaves);
    // Roof with a ridge along the building, a little wider than its walls.
    const e = 0.02, corner = (x: number, y: number): V3 => [x, y, house.eaves], ridge = (x: number): V3 => [x, house.y, house.ridge];
    k.paint(P.roof, 0.8).quad(corner(west - e, front - e), corner(east + e, front - e), ridge(east + e), ridge(west - e)).quad(corner(east + e, back + e), corner(west - e, back + e), ridge(west - e), ridge(east + e));
    k.paint(P.wall, 0.8).tri(corner(west, back), corner(west, front), ridge(west)).tri(corner(east, front), corner(east, back), ridge(east));
    if (k.far) {
      k.paint(P.pipe, 0.8).box(0.2, 0.08, 0, 0.42, 0.44, 0.07).paint(P.slate).box(0.7, 0.1, 0, 0.2, 0.4, 0.1);
      k.lamp(-0.5, -0.16, 0.14, { size: 0.26, power: 0.8 });
      return;
    }
    // Two of the three doors stand open.
    k.windows(house.x - 0.11, front - 0.003, 0.012, 0.44, 0.09, 2, 0.6).paint(P.wallDark).box(house.x + 0.22, front, 0.012, 0.14, 0.006, 0.09);
    k.lamp(house.x - 0.11, front - 0.06, 0.13, { size: 0.12, power: 0.8, reach: 0.34 });
    // Spare pipe in stacks, large and small.
    const stacks = [[0.02, P.pipe, 0.0155], [0.17, P.rust, 0.0205], [0.32, P.tankWarm, 0.0125]] as const;
    for (const [x, tone, r] of stacks) {
      if (k.near) {
        for (const y of [-0.06, 0.24]) k.paint(P.dark).box(x, y, 0.01, 0.13, 0.018, 0.012);
        const across = Math.floor(0.126 / (2 * r)), left = x - r * (across - 1);
        for (let level = 0; level < 2; level++) for (let i = 0; i < across - level; i++) {
          const px = left + r * (2 * i + level), z = 0.022 + r * (1 + 1.74 * level);
          k.paint(tone, 1 - 0.1 * ((i + level) % 2)).rod([px, 0.3, z], [px, -0.12, z], r, 6).paint(P.dark).lathe([px, -0.1205, z], [0, -1, 0], [[0, r * 0.7], [0.0005, 0]], 6);
        }
      } else k.paint(tone, 0.9).box(x, 0.09, 0, 0.125, 0.42, 0.075, { topWidth: 0.09 });
    }
    // Gantry crane across the stacks.
    k.paint(P.yellow);
    for (const x of [-0.07, 0.42]) for (const y of [-0.05, 0.09]) k.beam([x, y, 0.01], [x, 0.02, 0.25], 0.018);
    k.beam([-0.1, 0.02, 0.26], [0.45, 0.02, 0.26], 0.028, 0.034);
    if (k.near) k.paint(P.iron).box(0.24, 0.02, 0.215, 0.05, 0.045, 0.03).rod([0.24, 0.02, 0.13], [0.24, 0.02, 0.22], 0.003, 3);
    // Containers, some of them stacked.
    const boxes = [[0.7, 0.28, 0, P.hullBlue], [0.7, 0.2, 0, P.hullRed], [0.69, 0.24, 1, P.wallDark], [0.71, 0.08, 0, P.deckGreen], [0.7, 0, 0, P.slate], [0.72, 0.04, 1, P.hullBlue]] as const;
    for (const [x, y, level, tone] of boxes) k.paint(tone, 1.25).box(x, y, 0.01 + level * 0.065, 0.2, 0.062, 0.065, { bevel: 0.003 });
    // A lorry on its way out.
    k.paint(P.tankCool, 0.8).box(-0.02, -0.26, 0.03, 0.2, 0.056, 0.052).paint(P.house, 0.8).box(0.115, -0.26, 0.02, 0.046, 0.054, 0.056);
    if (k.near) k.paint(P.dark).box(-0.02, -0.26, 0.012, 0.19, 0.046, 0.02);
    pole(k, 0.3, -0.31, 0.24);
    pole(k, 0.8, -0.2, 0.24, 0.7);
  },
};

/** Height of a ground plate at size 1. What stands on it starts here. */
export const PLATE_TOP = 0.012;

/** Ground plate. It carries the plant and sets it apart from the land. Its foundation hides small steps in the terrain. */
const ground = (name: string, paint: Paint, haze: number): Model => ({
  name,
  plot: [0.7, 0.7],
  // The near form adds a kerb, a line of 1 part in 230.
  near: 200,
  pool: 0,
  build(k) {
    const side = 1.4, top = k.near ? side - 0.012 : side;
    k.paint(paint).thin(() => k.sheet(0, 0, PLATE_TOP, top, top));
    if (k.near) k.paint(P.kerb, 0.8).thin(() => k.sheet(0, 0, PLATE_TOP - 0.0008, side, side));
    k.paint(paint).skirt(side, side, -FOUNDATION, PLATE_TOP);
    if (haze) k.lamp(0, 0, 0.22, { size: 0.86, kind: LAMP.haze, power: haze, reach: 0 });
  },
});
export const FOUNDATION = 0.07;
const yard = ground("Paved ground", P.plate, 0.85);
const apron = ground("Gravel ground", P.gravel, 0);

/** A straight road with lamp posts. */
const road: Model = {
  name: "Road",
  plot: [1, 0.05],
  near: 110,
  pool: 0,
  build(k) {
    k.paint(P.road).sheet(0, 0, 0.004, 2, k.far ? 0.08 : 0.075);
    if (k.near) { k.paint(P.kerb); for (const y of [-0.04, 0.04]) k.sheet(0, y, 0.005, 2, 0.005); }
    for (let i = 0; i < 6; i++) {
      const x = -0.84 + i * 0.336, y = i % 2 ? 0.055 : -0.055;
      if (k.near) k.paint(P.dark).rod([x, y, 0], [x, y, 0.1], 0.003, 3);
      k.lamp(x, y, 0.1, { size: 0.05, power: 0.75, reach: 0.15 });
    }
  },
};

export const process = { crude, vacuum, cracker, coker, hydro, reformer, alky, isom, hydrogen, sulfur, asphalt, flare, cooling, rack, control, stores, yard, apron, road };
