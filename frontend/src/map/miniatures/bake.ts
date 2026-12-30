import { MOVE, THIN, type Kit, type Lamp } from "./kit";

/**
 * Works out, once for each form of a model, the light that never changes: darker creases, and warm lamp light on walls.
 * It also draws a small plan of the model from above, which the ground shader uses for shadows and light pools.
 */

/** One form of a model, ready for the graphics chip. */
export interface Shape {
  position: Float32Array;
  normal: Int8Array;
  /** Red, green, blue as in the colour code, and gloss. */
  colour: Uint8Array;
  /** Crease shade, lamp strength, movement, phase. Lamp strength below half is light received; above half the point itself shines. */
  aux: Uint8Array;
  index: Uint16Array;
  triangles: number;
  lamps: readonly Lamp[];
}

/** Half the width of the plan, in model units. A little more than the model's circle, so that light can spill over. */
export const PLAN_HALF = 1.16;
export const PLAN_SIZE = 128;
const GRID = PLAN_SIZE * 2, CELL = (PLAN_HALF * 2) / GRID;
/** Lower things, such as slabs, throw no shadow and hide no sky. */
export const FLAT = 0.03;

const top = new Float32Array(GRID * GRID), low = new Float32Array(GRID * GRID);
const cellOf = (v: number) => Math.floor((v + PLAN_HALF) / CELL);
const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));

/** Fill `top` and `low`: the height range that is solid above each spot. */
function survey({ position, extra, index }: Kit) {
  top.fill(0);
  low.fill(1e9);
  const mark = (cx: number, cy: number, z: number, under: number) => {
    if (cx < 0 || cy < 0 || cx >= GRID || cy >= GRID || z < FLAT) return;
    const c = cy * GRID + cx;
    if (z > top[c]!) top[c] = z;
    if (under < low[c]!) low[c] = under;
  };
  for (let t = 0; t < index.length; t += 3) {
    const [a, b, c] = [index[t]! * 3, index[t + 1]! * 3, index[t + 2]! * 3], under = extra[index[t]! * 4 + 3]!;
    if (under >= THIN) continue;
    const ax = position[a]!, ay = position[a + 1]!, az = position[a + 2]!, bx = position[b]!, by = position[b + 1]!, bz = position[b + 2]!;
    const cx = position[c]!, cy = position[c + 1]!, cz = position[c + 2]!;
    if (Math.max(az, bz, cz) < FLAT) continue;
    // Edges first: upright walls and thin bars cover no whole cell.
    for (const [px, py, pz, qx, qy, qz] of [[ax, ay, az, bx, by, bz], [bx, by, bz, cx, cy, cz], [cx, cy, cz, ax, ay, az]] as const) {
      const steps = Math.ceil(Math.hypot(qx - px, qy - py) / CELL) || 1;
      for (let i = 0; i <= steps; i++) {
        const k = i / steps, z = pz + (qz - pz) * k;
        mark(cellOf(px + (qx - px) * k), cellOf(py + (qy - py) * k), z, Math.min(under, z));
      }
    }
    const area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    if (Math.abs(area) < CELL * CELL * 0.5) continue;
    const x0 = Math.max(0, cellOf(Math.min(ax, bx, cx))), x1 = Math.min(GRID - 1, cellOf(Math.max(ax, bx, cx)));
    const y0 = Math.max(0, cellOf(Math.min(ay, by, cy))), y1 = Math.min(GRID - 1, cellOf(Math.max(ay, by, cy)));
    for (let gy = y0; gy <= y1; gy++) for (let gx = x0; gx <= x1; gx++) {
      const x = (gx + 0.5) * CELL - PLAN_HALF, y = (gy + 0.5) * CELL - PLAN_HALF;
      const v = ((x - ax) * (cy - ay) - (y - ay) * (cx - ax)) / area, w = ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / area;
      if (v < 0 || w < 0 || v + w > 1) continue;
      const z = az + (bz - az) * v + (cz - az) * w;
      mark(gx, gy, z, Math.min(under, z));
    }
  }
}

const TURNS = Array.from({ length: 8 }, (_, i) => [Math.cos((i * Math.PI) / 4 + 0.2), Math.sin((i * Math.PI) / 4 + 0.2)] as const);

/** Share of the evening sky that a point sees, 0 to 1. */
function openness(x: number, y: number, z: number, nx: number, ny: number, nz: number): number {
  const flat = Math.hypot(nx, ny);
  let open = 0, sum = 0;
  for (const [dx, dy] of TURNS) {
    const weight = Math.max(0, nz) + (flat > 0.05 ? flat * Math.max(0, (dx * nx + dy * ny) / flat) : 0);
    if (weight < 0.05) continue;
    let horizon = 0;
    for (const d of [0.045, 0.1, 0.2, 0.4]) {
      const cx = cellOf(x + dx * d + nx * 0.014), cy = cellOf(y + dy * d + ny * 0.014);
      if (cx < 0 || cy < 0 || cx >= GRID || cy >= GRID) break;
      const c = cy * GRID + cx, rise = top[c]! - z;
      if (rise <= 0.004) continue;
      const block = rise / Math.sqrt(rise * rise + d * d);
      horizon = Math.max(horizon, low[c]! > z + 0.05 ? block * 0.45 : block); // Something overhead still lets light in from the side.
    }
    open += weight * (1 - horizon * 0.85);
    sum += weight;
  }
  const foot = 0.7 + 0.3 * clamp(z / 0.14); // Walls darken where they meet the ground.
  return clamp((sum ? open / sum : 1) * (nz > 0.7 ? 1 : foot), 0.12);
}

/** Lamp light that falls on a point with a given normal, 0 to 1. This runs many thousand times for each model, and `Math.hypot` is slow. */
function lamplight(lamps: readonly Lamp[], x: number, y: number, z: number, nx: number, ny: number, nz: number): number {
  let sum = 0;
  for (const { at, power, reach } of lamps) {
    if (reach <= 0) continue;
    const dx = at[0] - x, dy = at[1] - y, dz = at[2] - z, square = dx * dx + dy * dy + dz * dz;
    if (square > reach * reach * 5.76) continue;
    const d = Math.sqrt(square) || 1e-3, facing = Math.max(0, (dx * nx + dy * ny + dz * nz) / d), near = 1 / (1 + (square / (reach * reach)) * 7);
    sum += power * near * (0.3 + 0.7 * facing) * clamp((2.4 - d / reach) / 0.8);
  }
  return 1 - Math.exp(-sum * 1.15);
}

const byte = (v: number) => Math.round(clamp(v) * 255);

/** Finish one form of a model. With `plan`, also draw the view from above into it: `PLAN_SIZE` squared, four bytes each. */
export function bake(kit: Kit, height: number, plan?: Uint8Array): Shape {
  const { position, normal, colour, extra, index, lamps, gauge } = kit, n = position.length / 3;
  /** A floating roof is drawn at its lowest point, but gets the light of its usual height. */
  const afloat = gauge[0] + (gauge[1] - gauge[0]) * 0.7;
  if (n > 65535) throw new Error("A miniature has too many points.");
  survey(kit);
  const shape: Shape = {
    position: new Float32Array(position), normal: new Int8Array(n * 4), colour: new Uint8Array(n * 4), aux: new Uint8Array(n * 4),
    index: new Uint16Array(index), triangles: index.length / 3, lamps,
  };
  for (let i = 0; i < n; i++) {
    const [own, motion, phase] = [extra[i * 4]!, extra[i * 4 + 1]!, extra[i * 4 + 2]!];
    const x = position[i * 3]!, y = position[i * 3 + 1]!, z = position[i * 3 + 2]! + (motion === MOVE.roof ? afloat : 0);
    const nx = normal[i * 3]!, ny = normal[i * 3 + 1]!, nz = normal[i * 3 + 2]!;
    for (let j = 0; j < 4; j++) shape.colour[i * 4 + j] = byte(colour[i * 4 + j]!);
    shape.normal.set([nx * 127, ny * 127, nz * 127, 0], i * 4);
    shape.aux[i * 4] = byte(own ? 1 : openness(x, y, z, nx, ny, nz));
    shape.aux[i * 4 + 1] = byte(own ? 0.5 + own / 2 : lamplight(lamps, x, y, z, nx, ny, nz) * 0.49);
    shape.aux[i * 4 + 2] = motion;
    shape.aux[i * 4 + 3] = byte(phase);
  }
  if (plan) drawPlan(plan, lamps, height);
  return shape;
}

/** Red: top of what stands here. Green: its underside. Both times blue, the share of the spot that is covered. Alpha: lamp light on the ground. */
function drawPlan(plan: Uint8Array, lamps: readonly Lamp[], height: number) {
  const middleOf = (cell: number) => (cell / PLAN_SIZE) * 2 * PLAN_HALF - PLAN_HALF;
  for (let y = 0; y < PLAN_SIZE; y++) for (let x = 0; x < PLAN_SIZE; x++) {
    let high = 0, under = 1e9, covered = 0;
    for (let i = 0; i < 4; i++) {
      const c = (2 * y + (i >> 1)) * GRID + 2 * x + (i & 1);
      if (top[c]! <= 0) continue;
      covered += 0.25;
      high = Math.max(high, top[c]!);
      under = Math.min(under, low[c]!);
    }
    const at = (y * PLAN_SIZE + x) * 4;
    plan[at] = byte((high / height) * covered);
    plan[at + 1] = byte((covered ? Math.max(0, under) / height : 0) * covered);
    plan[at + 2] = byte(covered);
    // Light is soft, and the shader reads it at half this resolution: one value serves four cells.
    if (y % 2 || x % 2) plan[at + 3] = plan[((y - (y % 2)) * PLAN_SIZE + x - (x % 2)) * 4 + 3]!;
    else {
      const px = middleOf(x + 1), py = middleOf(y + 1);
      plan[at + 3] = byte(lamplight(lamps, px, py, 0.02, 0, 0, 1) * clamp((PLAN_HALF - Math.sqrt(px * px + py * py)) / 0.2));
    }
  }
}
