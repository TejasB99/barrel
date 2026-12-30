import { PAINT as P } from "../colours";
import { LAMP, MOVE, type V3 } from "../kit";
import type { Model } from "./index";

/** Oil field, pipeline, rail and biofuel sites. */

const pumpjack: Model = {
  name: "Pumpjack",
  plot: [0.86, 0.34],
  moves: 16,
  build(k) {
    // The beam rocks on the post; the crank turns behind it and lifts its tail.
    const beam: V3 = [0.12, 0, 0.92], crank: V3 = [-0.44, 0, 0.4], tail = -0.44, nose = 0.72, swing = 0.13;
    k.pivots = { beam, crank, throw: swing, arm: beam[0] - tail };
    k.paint(P.gravel).pad(1.72, 0.68);
    if (k.far) {
      k.paint(P.pump).beam([0.36, 0, 0], beam, 0.07).beam([-0.1, 0, 0], beam, 0.07);
      k.moving(MOVE.beam, () => { k.beam([tail, 0, 0.93], [nose, 0, 0.93], 0.075, 0.1); k.box(nose, 0, 0.68, 0.12, 0.09, 0.34); });
      k.paint(P.iron).moving(MOVE.crank, () => k.box(crank[0] + 0.02, 0, crank[2] - 0.17, 0.32, 0.16, 0.22));
      k.paint(P.iron).box(-0.5, 0, 0, 0.4, 0.22, 0.24);
      k.lamp(-0.2, -0.3, 0.2, { size: 0.26, power: 0.7 });
      return;
    }
    /** From afar the steel is drawn stouter, or it would be thinner than a pixel. */
    const stout = k.near ? 1.25 : 1.5;
    k.lamp(-0.3, -0.27, 0.42, { size: 0.12, power: 0.9 });
    k.paint(P.concrete).box(-0.12, 0, 0.012, 1.24, 0.24, 0.05);
    // Samson post: four legs that meet under the bearing.
    k.paint(P.pump);
    for (const y of [-0.12, 0.12]) k.beam([0.4, y, 0.06], [beam[0] + 0.02, y * 0.28, beam[2] - 0.03], 0.034 * stout).beam([-0.12, y, 0.06], [beam[0] - 0.02, y * 0.28, beam[2] - 0.03], 0.034 * stout);
    if (k.near) {
      for (const y of [-0.085, 0.085]) k.beam([0.29, y, 0.4], [-0.02, y, 0.4], 0.018);
      k.beam([0.29, -0.085, 0.4], [0.29, 0.085, 0.4], 0.018);
      k.paint(P.iron).box(beam[0], 0, beam[2] - 0.05, 0.09, 0.13, 0.04);
    }
    // Walking beam and horse head.
    k.moving(MOVE.beam, () => {
      k.paint(P.pump).box((tail + nose) / 2, 0, beam[2] + 0.005, nose - tail, 0.05 * stout, 0.075 * stout);
      if (k.near) k.box((tail + nose) / 2, 0, beam[2] - 0.008, nose - tail, 0.075, 0.014).box((tail + nose) / 2, 0, beam[2] + 0.078, nose - tail, 0.075, 0.014);
      // The head is a slice of a circle about the bearing, so the rope always hangs over the well.
      const n = k.near ? 7 : 3, reach = nose - beam[0] + 0.06, arc = (i: number, r: number): V3 => { const a = -0.44 + (0.8 * i) / n; return [beam[0] + Math.cos(a) * r, 0, beam[2] + 0.04 + Math.sin(a) * r]; }, y = 0.042 * stout;
      for (let i = 0; i < n; i++) {
        const [a, b] = [arc(i, reach), arc(i + 1, reach)], [c, d] = [arc(i, reach - 0.13 + 0.05 * Math.abs(i / n - 0.6)), arc(i + 1, reach - 0.13 + 0.05 * Math.abs((i + 1) / n - 0.6))];
        k.quad([a[0], -y, a[2]], [a[0], y, a[2]], [b[0], y, b[2]], [b[0], -y, b[2]]);
        k.quad([c[0], -y, c[2]], [a[0], -y, a[2]], [b[0], -y, b[2]], [d[0], -y, d[2]]);
        k.quad([d[0], y, d[2]], [b[0], y, b[2]], [a[0], y, a[2]], [c[0], y, c[2]]);
        k.quad([c[0], y, c[2]], [c[0], -y, c[2]], [d[0], -y, d[2]], [d[0], y, d[2]]);
        if (i === n - 1) k.quad([d[0], -y, d[2]], [b[0], -y, b[2]], [b[0], y, b[2]], [d[0], y, d[2]]);
      }
    });
    // Connecting rods: upper end on the beam's tail, lower end on the crank pin.
    for (const y of [-0.1, 0.1]) {
      const w = 0.014, at = (kind: number, x: number, z: number, dx: number, dy: number) => ({ kind, p: [x + dx, y + dy, z] as V3 });
      const top = [[-w, -w], [w, -w], [w, w], [-w, w]].map(([dx, dy]) => at(MOVE.beam, tail + 0.02, beam[2] + 0.03, dx!, dy!));
      const foot = [[-w, -w], [w, -w], [w, w], [-w, w]].map(([dx, dy]) => at(MOVE.pin, crank[0] + swing, crank[2], dx!, dy!));
      k.paint(P.steel);
      for (let i = 0; i < 4; i++) { const j = (i + 1) % 4; k.mixed([foot[i]!, foot[j]!, top[j]!, top[i]!]); }
    }
    // Crank arms with heavy counterweights, gearbox, motor and belt guard.
    k.moving(MOVE.crank, () => {
      for (const y of [-0.13, 0.13]) {
        k.paint(P.iron).box(crank[0] - 0.02, y, crank[2] - 0.028, 0.36, 0.03, 0.056);
        k.paint(P.rust, 1.15).box(crank[0] - 0.13, y, crank[2] - 0.115, 0.17, 0.055, 0.23, { bevel: 0 });
      }
    });
    k.paint(P.iron).box(crank[0], 0, 0.06, 0.2, 0.15, 0.26).post(crank[0], 0, 0.3, 0.075, 0.12, { sides: k.near ? 9 : 5 });
    k.paint(P.rust).box(-0.68, 0.02, 0.06, 0.13, 0.13, 0.13).paint(P.pump, 0.8).beam([-0.68, -0.09, 0.14], [crank[0], -0.075, 0.34], 0.035, 0.12);
    // Wellhead, polished rod and flow line.
    const well = nose + 0.06;
    k.paint(P.house).moving(MOVE.rod, () => k.rod([well, 0, 0.26], [well, 0, 0.8], 0.007, 3));
    k.paint(P.pipe).post(well, 0, 0, 0.03, 0.2, { sides: k.near ? 8 : 4 }).post(well, 0, 0.2, 0.02, 0.08, { sides: k.near ? 7 : 4 });
    if (k.near) k.paint(P.pipeWarm).pipe([[well, 0, 0.13], [well, -0.2, 0.13], [well, -0.2, 0.03], [-0.6, -0.2, 0.03]], 0.012).paint(P.rail).thin(() => k.band([[-0.8, -0.3, 0.1], [0.5, -0.3, 0.1]], 0.008).band([[-0.8, 0.3, 0.1], [0.5, 0.3, 0.1]], 0.008).band([[-0.8, -0.3, 0.1], [-0.8, 0.3, 0.1]], 0.008));
    if (k.near) k.paint(P.dark).rod([-0.3, -0.27, 0], [-0.3, -0.27, 0.42], 0.006, 4);
  },
};

const railRack: Model = {
  name: "Rail loading rack",
  plot: [0.98, 0.3],
  build(k) {
    const cars = k.near ? 6 : k.middle ? 5 : 4, long = 1.92, step = long / cars, y0 = -0.12, y1 = 0.13;
    k.paint(P.gravel).pad(long, 0.56, 0, 0, 0.01);
    if (k.far) {
      k.paint(P.car);
      for (let i = 0; i < cars; i++) k.rod([-long / 2 + step * i + 0.03, y0 - 0.05, 0.08], [-long / 2 + step * (i + 1) - 0.03, y0 - 0.05, 0.08], 0.062, 4);
      k.paint(P.slate).box(0.16, 0.06, 0.28, 0.86, 0.32, 0.03);
      k.lamp(-0.3, -0.1, 0.24, { size: 0.28 }).lamp(0.5, -0.1, 0.24, { size: 0.28 });
      return;
    }
    for (const y of [y0, y1]) {
      k.paint(P.rust);
      if (k.near) for (let i = 0; i < 40; i++) k.sheet(-long / 2 + (long * (i + 0.5)) / 40, y, 0.0115, 0.014, 0.1);
      k.paint(P.pipePale);
      for (const s of [-0.03, 0.03]) k.box(0, y + s, 0.01, long, 0.007, 0.01);
    }
    // A line of black tank cars on each track; the far line is shorter.
    const car = (x: number, y: number) => {
      const half = step / 2 - 0.018, z = 0.105, r = 0.06;
      k.paint(P.car).drum(x, y, z, r, half * 2, 0, k.near ? 9 : 5);
      if (!k.near) return;
      k.paint(P.iron).post(x, y, z + r - 0.004, 0.015, 0.018, { sides: 6 }).box(x, y, 0.036, half * 1.9, 0.03, 0.014);
      for (const s of [-0.68, 0.68]) k.paint(P.dark).box(x + s * half, y, 0.016, 0.055, 0.066, 0.022);
      k.paint(P.house).box(x, y - r - 0.003, z - 0.01, 0.05, 0.002, 0.016);
    };
    for (let i = 0; i < cars; i++) { const x = -long / 2 + step * (i + 0.5); car(x, y0); if (i > 0 && i < cars - (k.near ? 1 : 2)) car(x, y1); }
    // Roof over the loading bays, open at the sides.
    const rx = 0.16, w = 0.86, mid = (y0 + y1) / 2, eaves = 0.3;
    k.paint(P.iron);
    const posts = k.near ? 5 : 3;
    for (let i = 0; i < posts; i++) { const x = rx - w / 2 + 0.03 + ((w - 0.06) * i) / (posts - 1); for (const y of [y0 - 0.075, y1 + 0.075]) k.beam([x, y, 0.01], [x, y, eaves], 0.016); if (k.near) k.beam([x, y0 - 0.075, eaves - 0.01], [x, y1 + 0.075, eaves - 0.01], 0.012); }
    const half = (y1 - y0) / 2 + 0.085;
    k.paint(P.slate, 1.15).quad([rx - w / 2, mid - half, eaves], [rx + w / 2, mid - half, eaves], [rx + w / 2, mid, eaves + 0.06], [rx - w / 2, mid, eaves + 0.06]).quad([rx + w / 2, mid + half, eaves], [rx - w / 2, mid + half, eaves], [rx - w / 2, mid, eaves + 0.06], [rx + w / 2, mid, eaves + 0.06]);
    if (k.near) {
      k.paint(P.slate, 0.8);
      for (let i = 1; i < 10; i++) { const x = rx - w / 2 + (w * i) / 10; k.quad([x - 0.003, mid - half, eaves + 0.0012], [x + 0.003, mid - half, eaves + 0.0012], [x + 0.003, mid, eaves + 0.0612], [x - 0.003, mid, eaves + 0.0612]); }
      k.paint(P.grate).box(rx, mid, 0.19, w, 0.05, 0.01).paint(P.pipePale).rod([rx - w / 2, mid, 0.24], [0.96, mid, 0.24], 0.012, 5);
      k.paint(P.house);
      for (let i = 0; i < 4; i++) { const x = rx - w / 2 + 0.12 + i * 0.21; k.beam([x, mid, 0.24], [x, y0 + 0.02, 0.23], 0.009).beam([x, y0 + 0.02, 0.23], [x, y0 + 0.02, 0.17], 0.009); }
      k.stairs(rx - w / 2 - 0.03, mid, 0.01, 0.12, 0.18, 1, 0.04);
    } else k.paint(P.grate).box(rx, mid, 0.16, w, 0.05, 0.012);
    k.lamp(-0.16, y0 - 0.06, 0.26, { size: 0.12, reach: 0.36 }).lamp(0.48, y0 - 0.06, 0.26, { size: 0.12, reach: 0.36 }).lamp(0.16, y0 - 0.06, 0.26, { size: 0.1, power: 0.8, reach: 0.34 }).lamp(-0.86, y0 - 0.13, 0.26, { size: 0.09, power: 0.7 }).lamp(0.88, y0 - 0.13, 0.26, { size: 0.09, power: 0.7 });
    if (k.near) for (const x of [-0.86, 0.88]) k.paint(P.dark).rod([x, y0 - 0.13, 0], [x, y0 - 0.13, 0.26], 0.005, 4);
  },
};

const pumpStation: Model = {
  name: "Pipeline pump station",
  plot: [0.8, 0.5],
  build(k) {
    k.paint(P.gravel).pad(1.6, 1);
    if (k.far) {
      k.paint(P.wall).box(-0.3, 0.16, 0, 0.72, 0.36, 0.3).paint(P.tank).post(0.46, 0.14, 0, 0.24, 0.32, { sides: 6 }).paint(P.pipePale).box(0, -0.3, 0, 1.6, 0.08, 0.1);
      k.lamp(-0.3, -0.1, 0.24, { size: 0.32 });
      return;
    }
    k.lamp(-0.3, -0.08, 0.24, { size: 0.14 }).lamp(0.1, -0.44, 0.24, { size: 0.12 }).lamp(0.66, -0.1, 0.24, { size: 0.12, power: 0.8 });
    // The trunk line surfaces, passes the pumps and dives again.
    k.paint(P.pipePale).pipe([[-0.96, -0.24, 0.02], [-0.72, -0.24, 0.08], [0.72, -0.24, 0.08], [0.96, -0.24, 0.02]], 0.034);
    const taps = k.near ? [-0.5, -0.24, 0.02, 0.28] : [-0.42, 0.06];
    for (const x of taps) {
      k.paint(P.pipe).pipe([[x, -0.24, 0.08], [x, -0.24, 0.2], [x, -0.02, 0.2], [x, 0.0, 0.1]], 0.02);
      if (k.near) k.paint(P.rust).box(x, -0.14, 0.16, 0.05, 0.05, 0.08).paint(P.yellow).lathe([x, -0.14, 0.25], [0, 0, 1], [[0, 0.028], [0.006, 0.028], [0.006, 0]], 8);
    }
    k.paint(P.wall).box(-0.22, 0.16, 0, 0.86, 0.3, 0.17, { bevel: 0.006 }).paint(P.slate).box(-0.22, 0.16, 0.17, 0.9, 0.34, 0.08, { topDepth: 0.03 });
    k.windows(-0.22, 0.008, 0.06, 0.74, 0.06, k.near ? 6 : 3);
    k.paint(P.tank).solid(0, () => k.lathe([0.54, 0.2, 0], [0, 0, 1], [[0, 0.2], [0.24, 0.2], [0.29, 0]], k.near ? 18 : 9));
    if (k.near) {
      k.paint(P.iron).ladder(0.54, 0.2, 0.02, 0.28, 0.2, -1.2).paint(P.tank, 0.84).hoop(0.54, 0.2, 0.2, 0.2, 0.006, 0.012);
      // Launcher for the cleaning pig.
      k.paint(P.yellow).drum(-0.5, -0.4, 0.09, 0.034, 0.3).paint(P.pipe).pipe([[-0.36, -0.4, 0.09], [-0.24, -0.4, 0.09], [-0.24, -0.26, 0.09]], 0.018);
      k.paint(P.iron).lattice(0.72, -0.38, 0, 0.07, 0.03, 0.62, 5, 0.007).paint(P.house).box(0.36, -0.42, 0, 0.12, 0.08, 0.09).paint(P.steel).box(0.18, 0.36, 0, 0.16, 0.1, 0.1).box(0.0, 0.38, 0, 0.1, 0.08, 0.08);
      k.paint(P.rail).thin(() => k.band([[-0.78, -0.48, 0.06], [0.78, -0.48, 0.06], [0.78, 0.48, 0.06], [-0.78, 0.48, 0.06], [-0.78, -0.48, 0.06]], 0.006));
    }
  },
};

const ethanol: Model = {
  name: "Ethanol plant",
  plot: [0.86, 0.5],
  moves: 60,
  build(k) {
    k.paint(P.concrete).pad(1.72, 1);
    const silo = (x: number, y: number, r: number, h: number) => k.paint(P.house, 0.94).solid(0, () => k.lathe([x, y, 0], [0, 0, 1], [[0, r], [h, r], [h + r * 0.45, 0.02]], k.far ? 5 : k.sides(r)));
    if (k.far) {
      silo(-0.6, 0.2, 0.15, 0.62); silo(-0.28, 0.2, 0.15, 0.62);
      k.paint(P.clad).column(0.3, 0.24, 0, [[0, 0.075], [1.15, 0.075]], 4).paint(P.tankWarm).post(0.1, -0.24, 0, 0.18, 0.34, { sides: 5 }).post(0.52, -0.24, 0, 0.18, 0.34, { sides: 5 });
      k.lamp(-0.3, -0.1, 0.3, { size: 0.3 }).lamp(0.4, -0.04, 0.5, { size: 0.28 });
      return;
    }
    k.lamp(-0.44, -0.02, 0.4, { size: 0.14 }).lamp(0.3, 0.1, 0.66, { size: 0.14 }).lamp(0.3, -0.42, 0.24, { size: 0.12 });
    // Grain silos with the conveyor over their tops.
    const silos = k.near ? [-0.7, -0.5, -0.3] : [-0.68, -0.42];
    for (const x of silos) {
      silo(x, 0.24, k.near ? 0.092 : 0.12, 0.62);
      if (k.near) { silo(x, 0.04, 0.092, 0.62); k.paint(P.house, 0.78); for (const y of [0.04, 0.24]) for (const z of [0.2, 0.4]) k.hoop(x, y, z, 0.092, 0.004, 0.01); }
    }
    k.paint(P.steel).beam([-0.78, 0.14, 0.72], [-0.1, 0.14, 0.72], 0.05, 0.05);
    if (k.near) k.paint(P.iron).lattice(-0.1, 0.14, 0, 0.1, 0.1, 0.78, 5, 0.008).beam([-0.1, 0.14, 0.76], [0.02, -0.02, 0.36], 0.034).paint(P.wallDark).box(-0.62, -0.22, 0, 0.3, 0.2, 0.18).paint(P.slate).box(-0.62, -0.22, 0.18, 0.32, 0.22, 0.05, { topDepth: 0.03 });
    // Distillation: beer column, rectifier and side column.
    k.paint(P.clad).column(0.24, 0.28, 0, [[0, 0.065], [1.16, 0.065]]).column(0.42, 0.3, 0, [[0, 0.05], [0.98, 0.05]]).column(0.56, 0.3, 0, [[0, 0.036], [0.72, 0.036]]);
    if (k.near) { k.paint(P.grate).deck(0.24, 0.28, 0.5, 0.065, 0.12, -2, 4).deck(0.24, 0.28, 0.94, 0.065, 0.12, 0, 4).deck(0.42, 0.3, 0.7, 0.05, 0.105, -2.6, 4); k.paint(P.iron).ladder(0.24, 0.28, 0.04, 0.98, 0.065, -0.9); }
    k.paint(P.pipePale).pipe([[0.24, 0.28, 1.18], [0.24, 0.28, 1.26], [0.33, 0.28, 1.26], [0.33, 0.28, 0.3]], 0.018);
    // Fermenters.
    for (const [x, y] of k.near ? [[0.0, -0.24], [0.24, -0.24], [0.48, -0.24]] as const : [[0.06, -0.22], [0.42, -0.22]] as const) {
      k.paint(P.tankCool).post(x, y, 0, k.near ? 0.1 : 0.14, 0.3, { cap: false }).dome(x, y, 0.3, k.near ? 0.1 : 0.14, 0.05);
      if (k.near) k.paint(P.pipe).rod([x, y, 0.35], [x, y, 0.42], 0.01, 4);
    }
    if (k.near) k.paint(P.pipe).rod([0, -0.24, 0.42], [0.62, -0.24, 0.42], 0.012, 5);
    // Dryer with its stack.
    k.paint(P.furnace).box(0.72, 0.02, 0, 0.2, 0.34, 0.24, { bevel: 0.005 }).paint(P.stack).post(0.74, 0.12, 0.24, 0.034, 0.72);
    k.lamp(0.74, 0.12, 1.0, { size: 0.26, kind: LAMP.steam, reach: 0 }).lamp(-0.3, -0.42, 0.22, { size: 0.11, power: 0.8 });
    k.windows(0.72, -0.152, 0.1, 0.16, 0.05, 2);
    if (k.near) for (const [x, y] of [[0.3, -0.42], [-0.3, -0.42]] as const) k.paint(P.dark).rod([x, y, 0], [x, y, 0.23], 0.005, 4);
  },
};

const cavern: Model = {
  name: "Salt-cavern storage",
  plot: [0.84, 0.54],
  build(k) {
    k.paint(P.gravel).pad(1.68, 1.08);
    // Brine pond inside its banks.
    k.paint(P.bund).box(-0.4, 0.14, 0, 0.72, 0.58, 0.06, { topWidth: 0.64, topDepth: 0.5 });
    k.paint(P.brine).sheet(-0.4, 0.14, 0.0615, 0.58, 0.44);
    if (k.far) {
      k.paint(P.wall).box(0.42, 0.26, 0, 0.5, 0.26, 0.22).paint(P.pipePale).box(0.3, -0.26, 0, 0.9, 0.07, 0.16);
      k.lamp(0.3, -0.12, 0.26, { size: 0.32 });
      return;
    }
    k.lamp(0.4, 0.04, 0.26, { size: 0.14 }).lamp(-0.02, -0.4, 0.24, { size: 0.12 }).lamp(-0.4, -0.22, 0.22, { size: 0.1, power: 0.7 });
    // Wellheads: tall valve trees, each over one cavern far below.
    const wells = k.near ? [[-0.6, -0.34], [-0.28, -0.34], [0.04, -0.34], [0.36, -0.34], [0.68, -0.34]] : [[-0.5, -0.34], [0.04, -0.34], [0.58, -0.34]];
    for (const [x, y] of wells as [number, number][]) {
      k.paint(P.concrete).box(x, y, 0.01, 0.16, 0.16, 0.02);
      k.paint(P.yellow).post(x, y, 0.03, 0.026, 0.12, { sides: k.near ? 8 : 4 }).paint(P.steel).post(x, y, 0.15, 0.018, 0.12, { sides: k.near ? 6 : 3 });
      if (k.near) k.paint(P.rust).beam([x - 0.06, y, 0.17], [x + 0.06, y, 0.17], 0.026).beam([x, y - 0.05, 0.22], [x, y + 0.05, 0.22], 0.02).paint(P.pipe).pipe([[x + 0.06, y, 0.17], [x + 0.09, y, 0.17], [x + 0.09, y + 0.18, 0.05]], 0.012);
    }
    k.paint(P.pipePale).rod([-0.8, -0.16, 0.05], [0.8, -0.16, 0.05], 0.024, k.near ? 6 : 3).paint(P.pipeWarm).rod([-0.8, -0.11, 0.045], [0.8, -0.11, 0.045], 0.017, k.near ? 5 : 3);
    // Pump hall, brine tank and dehydration columns.
    k.paint(P.wall).box(0.42, 0.24, 0, 0.5, 0.24, 0.16, { bevel: 0.006 }).paint(P.slate).box(0.42, 0.24, 0.16, 0.53, 0.27, 0.06, { topDepth: 0.03 }).windows(0.42, 0.118, 0.05, 0.42, 0.06, k.near ? 5 : 3);
    k.paint(P.tankCool).solid(0, () => k.lathe([0.1, 0.4, 0], [0, 0, 1], [[0, 0.1], [0.2, 0.1], [0.23, 0]], k.near ? 13 : 7));
    k.paint(P.clad).column(0.74, 0.02, 0, [[0, 0.036], [0.62, 0.036]]).column(0.64, 0.02, 0, [[0, 0.036], [0.5, 0.036]]);
    if (k.near) {
      k.paint(P.rail).thin(() => k.band([[-0.72, -0.12, 0.09], [-0.08, -0.12, 0.09], [-0.08, 0.4, 0.09], [-0.72, 0.4, 0.09], [-0.72, -0.12, 0.09]], 0.007));
      for (const [x, y] of [[-0.02, -0.4], [-0.4, -0.22]] as const) k.paint(P.dark).rod([x, y, 0], [x, y, 0.23], 0.005, 4);
      k.paint(P.steel).exchangers(0.24, -0.02, 3, 0.12, 0.034, 0.16);
    }
  },
};

export const field = { pumpjack, railRack, pumpStation, ethanol, cavern };
