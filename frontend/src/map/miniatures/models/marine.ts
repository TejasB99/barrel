import { PAINT as P, type Paint } from "../colours";
import { LAMP, type Kit, type V3 } from "../kit";
import type { Model } from "./index";

/** Ships, docks and offshore platforms. Sea level is z = 0, and ships point along +x. */

interface Ship { long: number; half: number; side: number; hull: Paint; deck: Paint; tanks: number; floors: number; cranes: number }

/** Tanker. The hull is lofted through cross-sections from the stern to the bulb at the bow. */
function tanker({ long, half, side, hull, deck, tanks, floors, cranes }: Ship): Model["build"] {
  return (k) => {
    const L = long / 2;
    // Station along the hull, half-width at the deck, half-width at the water, sheer.
    const stations: [number, number, number, number][] = k.far
      ? [[-1, 0.72, 0.5, 0], [-0.8, 1, 0.94, 0], [0.62, 1, 1, 0], [1, 0.04, 0.02, 0.3]]
      : [[-1, 0.74, 0.42, 0.04], [-0.93, 0.88, 0.66, 0.02], [-0.8, 0.98, 0.92, 0], [-0.62, 1, 1, 0], [0.55, 1, 1, 0], [0.74, 0.94, 0.86, 0.04], [0.87, 0.72, 0.5, 0.14], [0.95, 0.42, 0.2, 0.24], [1, 0.03, 0.015, 0.34]];
    const top = (s: number) => side * (1 + s * 1.2);
    const boot = side * 0.24;
    const strake = (sign: 1 | -1, low: number, high: (sheer: number) => number) => stations.map(([t, a, b, s]) => {
      const at = (h: number): V3 => [t * L, sign * half * (b + (a - b) * Math.min(1, h / side) ** 0.7), h];
      return sign > 0 ? [at(low), at(high(s))] : [at(high(s)), at(low)];
    }).reverse();
    k.solid(0, () => {
      for (const sign of [1, -1] as const) {
        if (!k.far) k.paint(P.boot).loft(strake(sign, 0, () => boot));
        k.paint(hull).loft(strake(sign, k.far ? 0 : boot, top));
      }
      // Stern.
      const [, a, b] = stations[0]!;
      k.paint(hull).quad([-L, half * b, 0], [-L, -half * b, 0], [-L, -half * a, side * 1.04], [-L, half * a, side * 1.04]);
      // Deck, a little below the rail.
      k.paint(deck);
      const edge = stations.map(([t, w, , s]) => [t * L, half * w * 0.97, top(s) - side * (k.far ? 0 : 0.05)] as V3);
      for (let i = 0; i + 1 < edge.length; i++) {
        const p = edge[i]!, q = edge[i + 1]!;
        k.quad([p[0], -p[1], p[2]], [q[0], -q[1], q[2]], q, p);
      }
    });
    const z = side * 0.95, stern = -L + long * 0.13, w = half * 1.7, storey = 0.052;
    if (k.far) {
      k.paint(P.house).box(stern, 0, z, long * 0.09, w, storey * floors);
      k.paint(P.funnel).box(stern - long * 0.075, 0, z, long * 0.05, w * 0.34, storey * floors * 0.9);
      k.paint(P.pipe).box(0.1 * L, 0, z, long * 0.56, half * 0.2, 0.02);
      k.lamp(stern, 0, z + storey * floors, { size: 0.24, power: 0.7, reach: 0.2 });
      return;
    }
    // Bulb just breaking the water.
    k.paint(P.boot).dome(L * 0.985, 0, -0.012, half * 0.2, side * 0.2, k.near ? 9 : 5);

    // Pipework along the deck and the manifold in the middle, where the shore arms connect.
    const run = [stern + long * 0.075, L * 0.72] as const;
    const lines = k.near ? [-0.13, -0.06, 0.0, 0.07, 0.14] : [-0.08, 0.06];
    lines.forEach((y, i) => k.paint([P.pipe, P.pipePale, P.pipeWarm][i % 3]!).rod([run[0], y * half, z + 0.026], [run[1] - i * 0.02, y * half, z + 0.026], k.near ? 0.0085 : 0.014, k.near ? 4 : 3));
    k.paint(P.grate).box(0.04 * L, 0, z, 0.03, half * 1.56, 0.03).box(0.1 * L, 0, z, 0.03, half * 1.56, 0.03);
    // Raised hatches and ribs between the cargo tanks.
    k.paint(deck, 0.82);
    for (let i = 0; i <= tanks; i++) {
      const x = run[0] + ((run[1] - run[0]) * i) / tanks;
      k.box(x, 0, z, 0.012, half * 1.72, 0.014);
      if (k.near && i < tanks) for (const y of [-0.52, 0.52]) k.paint(P.iron).post(x + (run[1] - run[0]) / tanks / 2, y * half, z, 0.018, 0.026, { sides: 6 }).paint(deck, 0.82);
    }
    // Hose cranes.
    k.paint(P.yellow);
    for (let i = 0; i < cranes; i++) {
      const y = cranes === 1 ? 0.34 : i ? 0.42 : -0.42, x = 0.17 * L;
      k.post(x, y * half, z, 0.012, 0.11, { sides: k.near ? 6 : 4 }).beam([x, y * half, z + 0.105], [x - 0.15, y * half * 0.8, z + 0.14], 0.012);
    }

    // Accommodation block: floors with windows, bridge wings, funnel, mast.
    const deep = long * 0.085, high = storey * floors;
    k.paint(P.house).box(stern, 0, z, deep, w * 0.9, high * 0.82, { bevel: 0.004 }).box(stern + deep * 0.08, 0, z + high * 0.82, deep * 0.72, w * 1.12, high * 0.18, { bevel: 0.004 });
    if (k.near) {
      k.glow(0.62, () => {
        for (let f = 0; f < floors - 1; f++) for (let i = 0; i < 7; i++) {
          const y = -w * 0.36 + (w * 0.72 * i) / 6, h = z + storey * (f * 0.82 + 0.34);
          if ((i * 5 + f * 3) % 7 > 1) k.quad([stern + deep / 2 + 0.001, y - 0.007, h], [stern + deep / 2 + 0.001, y + 0.007, h], [stern + deep / 2 + 0.001, y + 0.007, h + 0.014], [stern + deep / 2 + 0.001, y - 0.007, h + 0.014]);
        }
        for (const s of [-1, 1]) for (let f = 0; f < floors - 1; f++) for (const x of [-0.25, 0.1]) {
          const h = z + storey * (f * 0.82 + 0.34), y = s * w * 0.4515, a: V3 = [stern + deep * x - 0.007, y, h], b: V3 = [stern + deep * x + 0.007, y, h];
          const c: V3 = [b[0], y, h + 0.014], d: V3 = [a[0], y, h + 0.014];
          if (s < 0) k.quad(a, b, c, d); else k.quad(b, a, d, c);
        }
      });
      k.paint(P.glass).quad([stern + deep * 0.441, -w * 0.52, z + high * 0.88], [stern + deep * 0.441, w * 0.52, z + high * 0.88], [stern + deep * 0.441, w * 0.52, z + high * 0.95], [stern + deep * 0.441, -w * 0.52, z + high * 0.95]);
      k.paint(P.house).lattice(stern, 0, z + high, 0.03, 0.012, 0.11, 2, 0.004).box(stern, 0, z + high + 0.075, 0.008, 0.07, 0.008);
      k.paint(P.jacket).drum(stern - deep * 0.2, w * 0.5, z + storey * 1.9, 0.014, 0.06, 0, 6).drum(stern - deep * 0.2, -w * 0.5, z + storey * 1.9, 0.014, 0.06, 0, 6);
      k.rail([[L * 0.9, -half * 0.5, side * 1.12], [L * 0.99, 0, side * 1.34], [L * 0.9, half * 0.5, side * 1.12]], 0.03);
      k.paint(P.iron).rod([L * 0.86, 0, side * 1.1], [L * 0.86, 0, side * 1.1 + 0.13], 0.006, 4).box(L * 0.9, 0, side * 1.12, 0.03, half * 0.5, 0.02);
    } else k.glow(0.4, () => k.quad([stern + deep / 2 + 0.002, -w * 0.38, z + high * 0.3], [stern + deep / 2 + 0.002, w * 0.38, z + high * 0.3], [stern + deep / 2 + 0.002, w * 0.38, z + high * 0.42], [stern + deep / 2 + 0.002, -w * 0.38, z + high * 0.42]));
    const fx = stern - deep * 0.95;
    k.paint(P.house, 0.92).box(fx, 0, z, deep * 0.72, w * 0.5, high * 0.44).paint(P.funnel).box(fx, 0, z + high * 0.44, deep * 0.55, w * 0.3, high * 0.5, { topWidth: deep * 0.42, topDepth: w * 0.24 });
    k.paint(P.lampBand).box(fx, 0, z + high * 0.68, deep * 0.52, w * 0.292, high * 0.08);
    k.paint(P.coke).post(fx, 0, z + high * 0.94, 0.013, 0.025, { sides: 5 });

    k.lamp(stern + deep * 0.6, 0, z + high * 0.95, { size: 0.09, power: 0.9, reach: 0.3 }).lamp(0.07 * L, 0, z + 0.09, { size: 0.09, power: 0.9, reach: 0.26 }).lamp(L * 0.86, 0, side * 1.1 + 0.14, { size: 0.05, power: 0.7, reach: 0.12 });
    k.lamp(-0.36 * L, 0, z + 0.08, { size: 0.06, power: 0.6, reach: 0.2 }).lamp(0.45 * L, 0, z + 0.08, { size: 0.06, power: 0.6, reach: 0.2 }).lamp(fx - deep * 0.5, 0, z + 0.08, { size: 0.05, power: 0.5, reach: 0.14 });
  };
}

// Products sail on cyan and crude on copper, so product carriers have a red deck and crude carriers a cool grey one.
const tankerSmall: Model = { name: "Product tanker", plot: [0.95, 0.24], moves: 30, sails: 0.21, build: tanker({ long: 1.86, half: 0.2, side: 0.13, hull: P.hullBlue, deck: P.deckRed, tanks: 6, floors: 5, cranes: 1 }) };
const tankerMedium: Model = { name: "Crude tanker, medium", plot: [0.97, 0.21], moves: 30, sails: 0.18, build: tanker({ long: 1.92, half: 0.175, side: 0.115, hull: P.hull, deck: P.deckGrey, tanks: 7, floors: 5, cranes: 2 }) };
const tankerLarge: Model = { name: "Very large crude carrier", plot: [0.98, 0.2], moves: 30, sails: 0.175, build: tanker({ long: 1.96, half: 0.17, side: 0.1, hull: P.hullRed, deck: P.deckGrey, tanks: 8, floors: 4, cranes: 2 }) };

const barges: Model = {
  name: "Barge tow",
  plot: [0.96, 0.24],
  moves: 30,
  sails: 0.2,
  build(k) {
    const barge = (x: number, y: number, tone: Paint) => {
      k.paint(P.hull).box(x, y, 0, 0.5, 0.185, 0.05, { topWidth: 0.51 });
      k.paint(tone).sheet(x, y, 0.0515, 0.47, 0.16);
      if (k.far) return;
      k.paint(P.pipe).box(x, y, 0.05, 0.4, 0.014, 0.018);
      if (k.near) {
        k.paint(tone, 1.2).box(x - 0.14, y, 0.05, 0.14, 0.13, 0.012).box(x + 0.02, y, 0.05, 0.14, 0.13, 0.012).box(x + 0.18, y, 0.05, 0.12, 0.13, 0.012);
        k.paint(P.yellow).box(x + 0.06, y - 0.05, 0.05, 0.02, 0.02, 0.05).paint(P.iron).rod([x - 0.2, y + 0.05, 0.05], [x - 0.2, y + 0.05, 0.12], 0.005, 4).box(x - 0.05, y, 0.062, 0.012, 0.15, 0.014);
      }
    };
    const tones = [P.deckRed, P.deckGreen, P.hullRed, P.deckRed, P.deckGreen, P.deckRed];
    let i = 0;
    for (const y of [-0.095, 0.095]) for (const x of k.far ? [0.62, 0.1] : [0.68, 0.17]) barge(x, y, tones[i++]!);
    // The towboat pushes from behind.
    k.at(0.065, 0, 0, 0, () => {
    k.paint(P.hull).box(-0.4, 0, 0, 0.5, 0.2, 0.055).paint(P.deckRed).sheet(-0.4, 0, 0.0565, 0.47, 0.18);
    k.paint(P.house).box(-0.42, 0, 0.055, 0.34, 0.15, 0.06).box(-0.38, 0, 0.115, 0.22, 0.13, 0.055).box(-0.33, 0, 0.17, 0.1, 0.11, 0.055);
    if (k.near) {
      k.paint(P.glass).quad([-0.279, -0.05, 0.188], [-0.279, 0.05, 0.188], [-0.279, 0.05, 0.215], [-0.279, -0.05, 0.215]);
      k.paint(P.hull).box(-0.15, -0.06, 0.04, 0.03, 0.03, 0.09).box(-0.15, 0.06, 0.04, 0.03, 0.03, 0.09);
      k.windows(-0.42, -0.0765, 0.075, 0.3, 0.022, 6, 0.7).windows(-0.38, -0.0665, 0.132, 0.18, 0.02, 4, 0.7);
      k.paint(P.funnel).post(-0.5, 0.045, 0.115, 0.016, 0.1, { sides: 7 }).post(-0.5, -0.045, 0.115, 0.016, 0.1, { sides: 7 });
      k.paint(P.iron).rod([-0.33, 0, 0.225], [-0.33, 0, 0.32], 0.005, 4);
    }
    });
    if (k.near) for (const x of [0.42, 0.93]) for (const y of [-0.19, 0.19]) k.paint(P.iron).post(x, y, 0.05, 0.008, 0.016, { sides: 5 });
    k.lamp(-0.24, 0, 0.27, { size: 0.09, power: 0.9, reach: 0.24 }).lamp(0.93, 0, 0.1, { size: 0.05, power: 0.6, reach: 0.12 }).lamp(-0.54, 0, 0.12, { size: 0.05, power: 0.6, reach: 0.14 });
  },
};

/** Group of piles under a deck or a dolphin. */
function piles(k: Kit, spots: readonly (readonly [number, number])[], top: number, r = 0.014) {
  k.paint(P.iron);
  for (const [x, y] of spots) k.rod([x, y, 0], [x, y, top], r, k.near ? 5 : 3);
}

/** Jetty: the land end is at +y, the berth faces -y. */
const jetty: Model = {
  name: "Tanker jetty",
  plot: [0.96, 0.62],
  build(k) {
    const z = 0.1, front = -0.2;
    if (k.far) {
      k.paint(P.concrete).box(0, 0.36, z - 0.03, 0.1, 0.92, 0.03).box(0, front, 0, 0.62, 0.24, z);
      for (const x of [-0.78, -0.46, 0.46, 0.78]) k.box(x, front - 0.02, 0, 0.12, 0.12, z);
      k.paint(P.steel).box(0, front, z, 0.36, 0.05, 0.3);
      k.lamp(0, front - 0.1, 0.3, { size: 0.32 }).lamp(0, 0.5, 0.16, { size: 0.2, power: 0.7 });
      return;
    }
    k.lamp(-0.2, front - 0.06, 0.3, { size: 0.13 }).lamp(0.22, front - 0.06, 0.3, { size: 0.13 }).lamp(0.03, 0.42, 0.24, { size: 0.1, power: 0.8 });
    // Causeway with its pipes.
    piles(k, k.near ? [0.04, 0.2, 0.36, 0.52, 0.68, 0.8].flatMap((y) => [[-0.045, y], [0.045, y]] as const) : [[0, 0.1], [0, 0.36], [0, 0.62]], z);
    k.paint(P.concrete).box(0, 0.36, z - 0.022, 0.13, 0.94, 0.022);
    [P.pipePale, P.pipe, P.pipeWarm].forEach((tone, i) => k.paint(tone).rod([0.022 + i * 0.022, 0.82, z + 0.022], [0.022 + i * 0.022, front, z + 0.022], 0.009, k.near ? 5 : 3));
    k.paint(P.rail).rail([0.82, 0.56, 0.3, 0.04].map((y) => [-0.06, y, z] as V3), 0.045);
    // Loading platform.
    piles(k, (k.near ? [-0.28, -0.1, 0.1, 0.28] : [-0.26, 0.26]).flatMap((x) => [[x, front - 0.09], [x, front + 0.09]] as const), z, 0.018);
    k.paint(P.concrete, 1.15).box(0, front, z - 0.03, 0.64, 0.25, 0.034, { bevel: 0.005 });
    // Loading arms: a riser, an arm that leans back, and one that hangs over the water.
    const arms = k.near ? [-0.2, -0.09, 0.02, 0.13] : [-0.17, 0, 0.17];
    arms.forEach((x, i) => {
      const tip = i % 2 ? 0.05 : 0;
      k.paint(P.house).rod([x, front - 0.05, z], [x, front - 0.05, z + 0.2], 0.013, k.near ? 6 : 3);
      k.paint(P.pipePale).beam([x, front + 0.03, z + 0.17], [x, front - 0.17, z + 0.42 - tip], 0.016).beam([x, front - 0.17, z + 0.42 - tip], [x, front - 0.29, z + 0.13], 0.013);
      if (k.near) k.paint(P.rust).box(x, front + 0.05, z + 0.12, 0.034, 0.05, 0.06).paint(P.pipe).rod([x, front - 0.05, z + 0.02], [x, front + 0.1, z + 0.02], 0.01, 4);
    });
    // Gangway tower and the berth cabin.
    if (k.near) k.paint(P.iron).lattice(0.25, front - 0.04, z, 0.07, 0.07, 0.3, 4, 0.006).paint(P.grate).beam([0.25, front - 0.04, z + 0.22], [0.25, front - 0.26, z + 0.17], 0.03, 0.01);
    else k.paint(P.iron).box(0.26, front - 0.04, z, 0.05, 0.05, 0.28);
    k.paint(P.house).box(-0.27, front + 0.05, z, 0.07, 0.09, 0.075).windows(-0.27, front + 0.004, z + 0.03, 0.05, 0.025, 1);
    // Dolphins hold the ship; catwalks join them.
    for (const [x, y] of [[-0.5, front - 0.05], [0.5, front - 0.05], [-0.8, front + 0.1], [0.8, front + 0.1]] as const) {
      piles(k, k.near ? [[x - 0.035, y - 0.03], [x + 0.035, y - 0.03], [x - 0.035, y + 0.03], [x + 0.035, y + 0.03]] : [[x, y]], z, k.near ? 0.013 : 0.03);
      k.paint(P.concrete, 1.15).box(x, y, z - 0.02, 0.12, 0.1, 0.032);
      k.paint(P.iron).post(x, y, z + 0.012, 0.014, 0.026, { sides: k.near ? 6 : 3 });
      if (k.near && Math.abs(x) < 0.6) k.paint(P.coke).box(x, y - 0.057, z - 0.05, 0.08, 0.014, 0.075);
      k.lamp(x, y, z + 0.13, { size: 0.06, power: 0.7, reach: 0.14 });
      if (k.near) k.paint(P.dark).rod([x, y + 0.03, z], [x, y + 0.03, z + 0.12], 0.004, 3);
    }
    k.paint(P.grate).beam([-0.32, front, z], [-0.5, front - 0.04, z], 0.028, 0.008).beam([0.32, front, z], [0.5, front - 0.04, z], 0.028, 0.008);
    k.beam([-0.5, front - 0.04, z], [-0.8, front + 0.09, z], 0.024, 0.008).beam([0.5, front - 0.04, z], [0.8, front + 0.09, z], 0.024, 0.008);
  },
};

/** General cargo quay: the water is on the -y side. */
const quay: Model = {
  name: "Industrial quay",
  plot: [0.92, 0.38],
  build(k) {
    const z = 0.07;
    k.paint(P.concrete).box(0, 0.02, 0, 1.8, 0.62, z, { bevel: 0.006 });
    if (k.far) {
      k.paint(P.wall).box(-0.42, 0.18, z, 0.66, 0.24, 0.18).paint(P.yellow).box(0.3, -0.12, z, 0.16, 0.18, 0.42).beam([0.3, 0.06, 0.5], [0.3, -0.46, 0.62], 0.05);
      k.lamp(-0.3, -0.1, 0.24, { size: 0.3 }).lamp(0.3, -0.3, 0.4, { size: 0.26 });
      return;
    }
    k.lamp(-0.36, -0.02, 0.24, { size: 0.13 }).lamp(0.3, -0.24, 0.5, { size: 0.12 }).lamp(0.66, 0.06, 0.26, { size: 0.12 });
    k.paint(P.kerb).box(0, -0.3, z, 1.8, 0.018, 0.012);
    // Sheds.
    for (const [x, w] of [[-0.58, 0.44], [-0.1, 0.4]] as const) {
      k.paint(P.wall).box(x, 0.18, z, w, 0.24, 0.12).paint(P.slate).box(x, 0.18, z + 0.12, w + 0.02, 0.26, 0.06, { topDepth: 0.02 });
      k.windows(x, 0.058, z + 0.02, w * 0.9, 0.06, k.near ? 4 : 2, 0.45);
    }
    // Level-luffing crane on rails.
    k.paint(P.iron).box(0.32, -0.25, z, 1, 0.01, 0.006).box(0.32, -0.08, z, 1, 0.01, 0.006);
    k.paint(P.yellow);
    for (const x of [0.25, 0.39]) for (const y of [-0.25, -0.08]) k.beam([x, y, z], [0.32 + (x - 0.32) * 0.5, -0.165 + (y + 0.165) * 0.5, z + 0.2], 0.018);
    k.box(0.32, -0.165, z + 0.2, 0.12, 0.13, 0.02).box(0.32, -0.15, z + 0.22, 0.09, 0.14, 0.09);
    if (k.near) k.lattice(0.32, -0.13, z + 0.31, 0.06, 0.03, 0.14, 2, 0.006).beam([0.305, -0.2, z + 0.26], [0.316, -0.5, z + 0.5], 0.01).beam([0.335, -0.2, z + 0.26], [0.324, -0.5, z + 0.5], 0.01).paint(P.iron).rod([0.32, -0.13, z + 0.45], [0.32, -0.5, z + 0.5], 0.004, 3).rod([0.32, -0.5, z + 0.5], [0.32, -0.5, z + 0.2], 0.003, 3).glow(0.8, () => k.box(0.28, -0.225, z + 0.24, 0.03, 0.012, 0.035));
    else k.beam([0.32, -0.18, z + 0.26], [0.32, -0.5, z + 0.5], 0.022);
    // Drums and boxes waiting for a ship, bollards along the edge.
    const tones = [P.hullRed, P.tankCool, P.deckGreen, P.wall, P.hullBlue, P.wallDark];
    for (let i = 0; i < (k.near ? 12 : 4); i++) k.paint(tones[i % 6]!).box(0.5 + (i % 4) * 0.1, 0.1 + Math.floor(i / 4) * 0.055, z, 0.085, 0.036, 0.036 * (i % 3 === 0 ? 2 : 1));
    if (k.near) for (let i = 0; i < 9; i++) k.paint(P.iron).post(-0.84 + i * 0.21, -0.275, z, 0.01, 0.022, { sides: 5 }).paint(P.coke).box(-0.84 + i * 0.21, -0.297, 0.01, 0.04, 0.02, 0.05);
    k.lamp(-0.84, -0.2, 0.26, { size: 0.09, power: 0.7, reach: 0.3 }).lamp(0.02, -0.22, 0.26, { size: 0.09, power: 0.7, reach: 0.3 });
    if (k.near) for (const [x, y] of [[-0.84, -0.2], [0.02, -0.22], [0.66, 0.06]] as const) k.paint(P.dark).rod([x, y, z], [x, y, 0.26], 0.005, 4);
  },
};

/** Flare boom that leans out over the sea. */
function boom(k: Kit, a: V3, b: V3) {
  k.paint(P.iron);
  if (!k.near) { k.beam(a, b, 0.024); return; }
  const at = (t: number, dy: number, dz: number): V3 => { const s = 1 - t * 0.65; return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t + dy * s, a[2] + (b[2] - a[2]) * t + dz * s]; };
  const corners = [[-0.035, 0], [0.035, 0], [0, 0.055]] as const;
  for (const [y, z] of corners) k.rod(at(0, y, z), at(1, y, z), 0.006, 3);
  for (let i = 0; i < 8; i++) for (let c = 0; c < 3; c++) {
    const [p, q] = [corners[c]!, corners[(c + 1) % 3]!];
    k.rod(at(i / 8, p[0], p[1]), at((i + 1) / 8, q[0], q[1]), 0.0035, 3);
  }
}

/** Eight-sided landing deck for helicopters. */
function helideck(k: Kit, x: number, y: number, z: number, r: number) {
  k.paint(P.deckGreen).post(x, y, z, r, 0.016, { sides: 8 });
  if (!k.near) return;
  k.paint(P.house).lathe([x, y, z + 0.0175], [0, 0, 1], [[0, r * 0.62], [0, r * 0.55]], 18);
  for (const s of [-1, 1]) k.sheet(x + s * r * 0.2, y, z + 0.0175, r * 0.09, r * 0.6);
  k.sheet(x, y, z + 0.0176, r * 0.4, r * 0.09);
}

const platform: Model = {
  name: "Fixed platform",
  plot: [0.7, 0.6],
  moves: 16,
  build(k) {
    const deckZ = 0.62;
    const leg = (i: number, t: number): V3 => {
      const sx = i === 0 || i === 3 ? -1 : 1, sy = i < 2 ? -1 : 1, w = 0.5 - 0.17 * t;
      return [sx * w, sy * w * 0.82, deckZ * t];
    };
    k.paint(P.jacket);
    for (let i = 0; i < 4; i++) k.rod(leg(i, 0), leg(i, 1), k.far ? 0.045 : 0.03, k.near ? 8 : k.middle ? 5 : 3);
    if (k.far) {
      // Hundreds of them stand in the Gulf: paler paint would sprinkle the dark sea with white dots.
      k.paint(P.iron).box(0, 0, deckZ, 0.94, 0.78, 0.1).paint(P.steel, 0.8).box(-0.1, 0.02, deckZ + 0.1, 0.6, 0.56, 0.16).paint(P.house, 0.78).box(0.34, 0, deckZ + 0.1, 0.2, 0.5, 0.28);
      k.paint(P.iron).post(-0.2, 0.06, deckZ + 0.26, 0.11, 0.62, { top: 0.03, sides: 3, cap: false }).beam([-0.4, -0.2, deckZ + 0.2], [-0.92, -0.3, deckZ + 0.62], 0.03);
      k.lamp(0, -0.42, deckZ + 0.14, { size: 0.34 }).lamp(-0.92, -0.3, deckZ + 0.64, { size: 0.2, kind: LAMP.flame });
      return;
    }
    k.lamp(0.05, -0.42, deckZ + 0.16, { size: 0.14 }).lamp(-0.94, -0.3, deckZ + 0.72, { size: 0.16, kind: LAMP.flame, reach: 0.6 }).lamp(-0.3, -0.36, deckZ + 0.02, { size: 0.13 });
    k.lamp(0.38, -0.3, deckZ + 0.34, { size: 0.12, power: 0.8 }).lamp(-0.18, 0.06, deckZ + 1.1, { size: 0.07, power: 0.7, reach: 0.2 });
    // Braces.
    k.paint(P.jacket, 0.85);
    const levels = k.near ? [0, 0.36, 0.72] : [0.1, 0.7];
    levels.forEach((t, l) => {
      const up = levels[l + 1];
      for (let i = 0; i < 4; i++) {
        const j = (i + 1) % 4;
        if (t > 0) k.rod(leg(i, t), leg(j, t), 0.013, k.near ? 5 : 3);
        if (up) { k.rod(leg(i, t), leg(j, up), 0.013, k.near ? 5 : 3); if (k.near) k.rod(leg(j, t), leg(i, up), 0.013, 5); }
      }
    });
    if (k.near) for (let i = 0; i < 5; i++) k.paint(P.iron).rod([-0.16 + i * 0.05, 0.08, 0], [-0.16 + i * 0.05, 0.08, deckZ], 0.009, 4);
    // Two decks with modules between and above.
    k.paint(P.iron).box(0, 0, deckZ, 0.92, 0.76, 0.03, { bevel: 0.004 }).box(0, 0, deckZ + 0.17, 0.92, 0.76, 0.03, { bevel: 0.004 });
    if (k.near) { k.paint(P.steel); for (const x of [-0.43, -0.14, 0.14, 0.43]) for (const y of [-0.36, 0.36]) k.beam([x, y, deckZ + 0.03], [x, y, deckZ + 0.17], 0.018); }
    k.paint(P.steel).box(-0.24, 0.05, deckZ + 0.03, 0.34, 0.4, 0.13).paint(P.tankCool).box(0.2, 0.06, deckZ + 0.03, 0.34, 0.44, 0.13);
    k.paint(P.clad).drum(0.12, -0.28, deckZ + 0.085, 0.045, 0.34);
    k.paint(P.pipeWarm).drum(-0.26, -0.29, deckZ + 0.08, 0.035, 0.24);
    // Living quarters with the landing deck on top.
    k.paint(P.house).box(0.34, 0.08, deckZ + 0.2, 0.2, 0.42, 0.24, { bevel: 0.004 });
    k.windows(0.34, -0.132, deckZ + 0.24, 0.17, 0.028, 3, 0.8).windows(0.34, -0.132, deckZ + 0.34, 0.17, 0.028, 3, 0.8);
    helideck(k, 0.42, 0.08, deckZ + 0.47, 0.2);
    // Derrick on its floor.
    k.paint(P.wallDark).box(-0.18, 0.06, deckZ + 0.2, 0.34, 0.34, 0.1);
    k.paint(P.steel);
    if (k.near) k.lattice(-0.18, 0.06, deckZ + 0.3, 0.22, 0.07, 0.76, 6, 0.01).paint(P.yellow).box(-0.18, 0.06, deckZ + 1.05, 0.08, 0.08, 0.04).paint(P.iron).rod([-0.18, 0.06, deckZ + 0.3], [-0.18, 0.06, deckZ + 1.06], 0.007, 4);
    else k.post(-0.18, 0.06, deckZ + 0.3, 0.12, 0.76, { top: 0.04, sides: 4, cap: false }).paint(P.yellow).box(-0.18, 0.06, deckZ + 1.05, 0.08, 0.08, 0.04);
    // Crane and flare.
    k.paint(P.yellow).post(0.08, -0.32, deckZ + 0.2, 0.025, 0.14, { sides: k.near ? 7 : 4 }).beam([0.08, -0.32, deckZ + 0.33], [-0.2, -0.46, deckZ + 0.56], 0.018);
    boom(k, [-0.44, -0.24, deckZ + 0.19], [-0.94, -0.3, deckZ + 0.7]);
    if (k.near) k.paint(P.rail).rail([[-0.46, -0.38, deckZ + 0.2], [-0.15, -0.38, deckZ + 0.2], [0.15, -0.38, deckZ + 0.2], [0.46, -0.38, deckZ + 0.2]]).rail([[-0.46, -0.38, deckZ + 0.03], [-0.15, -0.38, deckZ + 0.03], [0.15, -0.38, deckZ + 0.03], [0.46, -0.38, deckZ + 0.03]]);
  },
};

const floater: Model = {
  name: "Floating production platform",
  plot: [0.72, 0.62],
  moves: 16,
  build(k) {
    const deckZ = 0.42, legs = [[-0.44, -0.38], [0.44, -0.38], [0.44, 0.38], [-0.44, 0.38]] as const;
    k.paint(P.yellow, 0.92);
    for (const [x, y] of legs) k.post(x, y, 0, 0.14, deckZ, { cap: false, sides: k.near ? 16 : k.middle ? 8 : 4 });
    if (k.far) {
      k.paint(P.iron).box(0, 0, deckZ, 1.14, 0.98, 0.12).paint(P.steel, 0.86).box(-0.24, 0.06, deckZ + 0.12, 0.44, 0.62, 0.18).paint(P.house, 0.84).box(0.38, 0.1, deckZ + 0.12, 0.26, 0.56, 0.26);
      k.paint(P.iron).post(-0.02, 0.06, deckZ + 0.12, 0.12, 0.9, { top: 0.03, sides: 3, cap: false });
      k.lamp(0, -0.52, deckZ + 0.2, { size: 0.36 }).lamp(-0.86, -0.32, deckZ + 0.66, { size: 0.2, kind: LAMP.flame });
      return;
    }
    k.lamp(0.1, -0.52, deckZ + 0.18, { size: 0.15 }).lamp(-0.9, -0.34, deckZ + 0.74, { size: 0.16, kind: LAMP.flame, reach: 0.6 }).lamp(-0.34, -0.5, deckZ + 0.18, { size: 0.14 });
    k.lamp(0.42, -0.3, deckZ + 0.4, { size: 0.12, power: 0.8 }).lamp(-0.02, 0.06, deckZ + 1.24, { size: 0.07, power: 0.7, reach: 0.2 });
    k.paint(P.house);
    if (k.near) for (const [x, y] of legs) k.lathe([x, y, 0.05], [0, 0, 1], [[0, 0.142], [0.014, 0.142]], 16).lathe([x, y, 0.09], [0, 0, 1], [[0, 0.142], [0.014, 0.142]], 16);
    // Deck box and modules in two rows.
    k.paint(P.wallDark).box(0, 0, deckZ, 1.16, 1.0, 0.1, { bevel: 0.006 }).paint(P.iron).sheet(0, 0, deckZ + 0.101, 1.14, 0.98);
    const modules = [[-0.42, -0.28, 0.24, 0.3, 0.16, P.steel], [-0.42, 0.12, 0.24, 0.36, 0.2, P.tankCool], [-0.12, -0.32, 0.26, 0.22, 0.14, P.pipePale], [0.2, -0.32, 0.28, 0.24, 0.17, P.steel], [0.12, 0.32, 0.3, 0.22, 0.16, P.tankCool]] as const;
    for (const [x, y, w, d, h, tone] of modules) {
      k.paint(tone).box(x, y, deckZ + 0.1, w, d, h, { bevel: 0.005 });
      if (k.near) k.paint(P.iron).box(x, y, deckZ + 0.1 + h, w * 0.6, d * 0.4, 0.03).paint(P.grate).box(x - w * 0.3, y + d * 0.28, deckZ + 0.1 + h, w * 0.2, d * 0.2, 0.05);
    }
    k.paint(P.clad).drum(-0.12, -0.18, deckZ + 0.16, 0.05, 0.28).drum(0.2, -0.14, deckZ + 0.16, 0.05, 0.28);
    k.paint(P.house).box(0.44, 0.16, deckZ + 0.1, 0.22, 0.5, 0.26, { bevel: 0.005 }).windows(0.44, -0.092, deckZ + 0.15, 0.19, 0.03, 3, 0.8).windows(0.44, -0.092, deckZ + 0.26, 0.19, 0.03, 3, 0.8);
    helideck(k, 0.5, 0.2, deckZ + 0.4, 0.23);
    // Derrick.
    k.paint(P.wallDark).box(-0.02, 0.06, deckZ + 0.1, 0.32, 0.3, 0.16);
    k.paint(P.steel);
    if (k.near) k.lattice(-0.02, 0.06, deckZ + 0.26, 0.24, 0.08, 0.92, 7, 0.01).paint(P.yellow).box(-0.02, 0.06, deckZ + 1.18, 0.09, 0.09, 0.04).paint(P.iron).rod([-0.02, 0.06, deckZ + 0.26], [-0.02, 0.06, deckZ + 1.2], 0.007, 4);
    else k.post(-0.02, 0.06, deckZ + 0.26, 0.13, 0.92, { top: 0.045, sides: 4, cap: false }).paint(P.yellow).box(-0.02, 0.06, deckZ + 1.18, 0.09, 0.09, 0.04);
    // Cranes and flare.
    k.paint(P.yellow).post(0.5, -0.4, deckZ + 0.1, 0.028, 0.2, { sides: k.near ? 7 : 4 }).beam([0.5, -0.4, deckZ + 0.29], [0.16, -0.5, deckZ + 0.46], 0.02);
    if (k.near) k.post(-0.5, 0.42, deckZ + 0.1, 0.028, 0.2, { sides: 7 }).beam([-0.5, 0.42, deckZ + 0.29], [-0.16, 0.5, deckZ + 0.46], 0.02);
    boom(k, [-0.56, -0.28, deckZ + 0.1], [-0.9, -0.34, deckZ + 0.72]);
    if (k.near) k.paint(P.rail).rail([-0.57, -0.28, 0, 0.28, 0.57].map((x) => [x, -0.495, deckZ + 0.1] as V3));
  },
};

export const marine = { tankerSmall, tankerMedium, tankerLarge, barges, jetty, quay, platform, floater };
