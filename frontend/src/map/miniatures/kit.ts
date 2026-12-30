import { PAINT, type Paint } from "./colours";

/**
 * A box of parts for building miniatures in code: vessels, drums, pipes, beams, decks, lattices and buildings.
 *
 * A model stands on z = 0, z points up, and everything fits in a circle of radius 1. Each model is built three times,
 * once for each form, and the parts choose their own number of sides, so a model file only says what to leave out.
 *
 *   k.paint(PAINT.clad).vessel(0, 0, 0, 0.16, 1.9);
 *   if (k.near) k.ladder(0, 0, 0.1, 1.8, 0.16, -1.2);
 *   k.lamp(0.2, 0, 0.5);
 *
 * Faces that look down are never seen, so no part has a bottom.
 */

export type V3 = readonly [number, number, number];

/** 0 near, 1 middle, 2 far. */
export type Form = 0 | 1 | 2;

/** What the shader does with a point. `phase` places the point inside the movement. */
export const MOVE = {
  still: 0,
  /** Walking beam: rocks about the model's first pivot. */
  beam: 1,
  /** Counterweight: turns about the second pivot. */
  crank: 2,
  /** Lower end of the connecting rod: carried round by the crank pin without turning. */
  pin: 3,
  /** Polished rod below the horse head: goes up and down with it. */
  rod: 4,
  /** Floating roof: stands at the copy's fill. `phase` is the inner radius of the wall, whose rim shades the roof. */
  roof: 5,
  /** Window that shows the fill; `phase` is the height inside the window. */
  gauge: 6,
  /** Mark for the average: stands at the copy's tick. */
  tick: 7,
  /** Side of a low plate; `phase` is its height. It stands still, but looks like the top where it would be thinner than a pixel. */
  edge: 8,
} as const;

/** Marks a part that throws no shadow. */
export const THIN = 1e6;

/** `haze` is the glow in the air over a whole plant. It is for small pictures and fades as they grow. */
export const LAMP = { lamp: 0, flame: 1, beacon: 2, steam: 3, haze: 4 } as const;

export interface Lamp {
  at: V3;
  /** Radius of the glow, against the model's own radius. */
  size: number;
  power: number;
  kind: number;
  /** How far its light reaches over the ground and up the walls. 0 lights nothing. */
  reach: number;
}

interface Post { top?: number; cap?: boolean; sides?: number }
export interface Box { turn?: number; topWidth?: number; topDepth?: number; bevel?: number }

const TAU = Math.PI * 2;
const add = (a: V3, b: V3, s = 1): V3 => [a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s];
const sub = (a: V3, b: V3): V3 => add(a, b, -1);
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const length = (a: V3) => Math.sqrt(dot(a, a));
const unit = (a: V3): V3 => { const l = length(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

/** Sides of a round part, from its radius. Small things need few. */
const SIDES: Record<Form, (r: number) => number> = {
  0: (r) => (r > 0.45 ? 30 : r > 0.3 ? 20 : r > 0.2 ? 16 : r > 0.1 ? 13 : r > 0.05 ? 9 : r > 0.025 ? 7 : 5),
  1: (r) => (r > 0.45 ? 16 : r > 0.3 ? 12 : r > 0.2 ? 10 : r > 0.1 ? 8 : r > 0.05 ? 6 : r > 0.022 ? 4 : 3),
  2: (r) => (r > 0.45 ? 9 : r > 0.12 ? 6 : r > 0.05 ? 4 : 3),
};
/** Tall walls are cut into bands, so that lamp light can fade along them. */
const BAND: Record<Form, number> = { 0: 0.24, 1: 0.7, 2: 9 };

export class Kit {
  readonly near: boolean;
  readonly middle: boolean;
  readonly far: boolean;
  /** Three numbers a point. */
  readonly position: number[] = [];
  readonly normal: number[] = [];
  /** Red, green, blue as in the colour code, then gloss. Four numbers a point, 0 to 1. */
  readonly colour: number[] = [];
  /** Own light, movement, phase, and the height down to which the part is solid. Four numbers a point. */
  readonly extra: number[] = [];
  readonly index: number[] = [];
  readonly lamps: Lamp[] = [];
  /** Turning points of the moving parts, and their throw. */
  pivots: { beam: V3; crank: V3; throw: number; arm: number } | null = null;
  /** Lower end and height of a gauge window or of the roof's travel. */
  gauge: readonly [number, number] = [0, 0];

  private ox = 0;
  private oy = 0;
  private oz = 0;
  private cos = 1;
  private sin = 0;
  private k = 1;
  private tone: number[] = [0.5, 0.5, 0.5, 0.2];
  private light = 0;
  private motion = 0;
  private phase = 0;
  /** Height of the underside of the part being drawn. Null for thin shells and pipes, which are only as deep as they look. */
  private under: number | null = null;
  private count = 0;

  constructor(readonly form: Form) {
    this.near = form === 0;
    this.middle = form === 1;
    this.far = form === 2;
  }

  get triangles() { return this.index.length / 3; }

  // State

  paint({ color, gloss }: Paint, shade = 1): this {
    const n = parseInt(color.slice(1), 16);
    this.tone = [((n >> 16) & 255) / 255 * shade, ((n >> 8) & 255) / 255 * shade, (n & 255) / 255 * shade, gloss];
    return this;
  }

  /** Draw with the origin moved, turned and scaled. */
  at(x: number, y: number, z: number, turn: number, draw: () => void, scale = 1): this {
    const { ox, oy, oz, cos, sin, k } = this;
    this.ox = ox + (x * cos - y * sin) * k;
    this.oy = oy + (x * sin + y * cos) * k;
    this.oz = oz + z * k;
    const c = Math.cos(turn), s = Math.sin(turn);
    this.cos = cos * c - sin * s;
    this.sin = sin * c + cos * s;
    this.k = k * scale;
    draw();
    Object.assign(this, { ox, oy, oz, cos, sin, k });
    return this;
  }

  /** Draw parts that shine by themselves, such as windows. 1 is a lamp. */
  glow(strength: number, draw: () => void): this {
    this.light = strength;
    draw();
    this.light = 0;
    return this;
  }

  moving(kind: number, draw: () => void, phase = 0): this {
    this.motion = kind;
    this.phase = phase;
    draw();
    this.motion = this.phase = 0;
    return this;
  }

  /** Draw parts too thin to throw a shadow, such as handrails. */
  thin(draw: () => void): this { return this.standing(THIN, draw); }

  /** Draw parts that are solid from their top down to z, so that their shadow is full. */
  solid(z: number, draw: () => void): this { return this.standing(this.oz + z * this.k, draw); }

  private standing(under: number, draw: () => void): this {
    const before = this.under;
    this.under = under === THIN ? THIN : before ?? under;
    draw();
    this.under = before;
    return this;
  }

  /** A lamp: a small bright body, a soft glow, and warm light on what stands near it. Put the most important ones first. */
  lamp(x: number, y: number, z: number, { size = 0.1, power = 1, kind = LAMP.lamp, reach = 0.42 }: Partial<Omit<Lamp, "at">> = {}): this {
    const { ox, oy, oz, cos, sin, k } = this;
    this.lamps.push({ at: [ox + (x * cos - y * sin) * k, oy + (x * sin + y * cos) * k, oz + z * k], size: size * k, power, kind, reach: reach * k });
    return this;
  }

  // Raw faces

  private vertex(p: V3, n: V3, phase = this.phase): number {
    const { k, cos, sin } = this;
    this.position.push(this.ox + (p[0] * cos - p[1] * sin) * k, this.oy + (p[0] * sin + p[1] * cos) * k, this.oz + p[2] * k);
    this.normal.push(n[0] * cos - n[1] * sin, n[0] * sin + n[1] * cos, n[2]);
    this.colour.push(...this.tone);
    this.extra.push(this.light, this.motion, phase, this.under ?? this.oz + p[2] * k);
    return this.count++;
  }

  tri(a: V3, b: V3, c: V3): this {
    const n = unit(cross(sub(b, a), sub(c, a)));
    this.index.push(this.vertex(a, n), this.vertex(b, n), this.vertex(c, n));
    return this;
  }

  /** Four corners, anticlockwise as seen from outside. `phases` sets the phase at each corner. */
  quad(a: V3, b: V3, c: V3, d: V3, phases?: readonly [number, number, number, number]): this {
    const n = unit(cross(sub(c, a), sub(d, b)));
    const i = [a, b, c, d].map((p, j) => this.vertex(p, n, phases?.[j])) as [number, number, number, number];
    this.index.push(i[0], i[1], i[2], i[0], i[2], i[3]);
    return this;
  }

  /** Four corners that belong to different moving parts, such as the ends of a connecting rod. */
  mixed(corners: readonly { p: V3; kind: number }[]): this {
    const [a, b, c, d] = corners.map((q) => q.p) as [V3, V3, V3, V3], n = unit(cross(sub(c, a), sub(d, b)));
    const i = corners.map(({ p, kind }) => { this.motion = kind; return this.vertex(p, n); }) as [number, number, number, number];
    this.motion = 0;
    this.index.push(i[0], i[1], i[2], i[0], i[2], i[3]);
    return this;
  }

  // Round things

  /**
   * Turn a profile round an axis. The profile runs from the lower outside to the top: pairs of height and radius.
   * Edges sharper than about 45 degrees stay crisp.
   */
  lathe(base: V3, axis: V3, profile: readonly (readonly [number, number])[], sides: number, from = 0, sweep = TAU): this {
    const w = unit(axis), u = Math.abs(w[2]) > 0.95 ? unit(cross([0, 1, 0], w)) : unit(cross([0, 0, 1], w)), v = cross(w, u);
    const whole = sweep > TAU - 1e-6, steps = whole ? sides : sides + 1, start = whole ? from + Math.PI / sides : from;
    const slope: (readonly [number, number])[] = []; // Outward normal of each piece: along the axis, away from it.
    for (let j = 0; j + 1 < profile.length; j++) {
      const dt = profile[j + 1]![0] - profile[j]![0], dr = profile[j + 1]![1] - profile[j]![1], l = Math.hypot(dt, dr) || 1;
      slope.push([-dr / l, dt / l]);
    }
    const ring = ([t, r]: readonly [number, number], [na, nr]: readonly [number, number]) => {
      const first = this.count, l = Math.hypot(na, nr) || 1;
      for (let s = 0; s < steps; s++) {
        const a = start + (sweep * s) / sides, c = Math.cos(a), d = Math.sin(a);
        const out: V3 = [u[0] * c + v[0] * d, u[1] * c + v[1] * d, u[2] * c + v[2] * d];
        const p = add(add(base, w, t), out, r);
        this.vertex(p, [w[0] * na / l + out[0] * nr / l, w[1] * na / l + out[1] * nr / l, w[2] * na / l + out[2] * nr / l]);
      }
      return first;
    };
    let low = -1;
    for (let j = 0; j < slope.length; j++) {
      const here = slope[j]!, next = slope[j + 1], a = profile[j]!, b = profile[j + 1]!;
      if (low < 0) low = ring(a, here);
      const smooth = next && here[0] * next[0] + here[1] * next[1] > 0.7;
      const high = ring(b, smooth ? [here[0] + next[0], here[1] + next[1]] : here);
      for (let s = 0; s < sides; s++) {
        const e = (s + 1) % steps;
        if (a[1] > 1e-6) this.index.push(low + s, low + e, high + e);
        if (b[1] > 1e-6) this.index.push(low + s, high + e, high + s);
      }
      low = smooth ? high : -1;
    }
    return this;
  }

  sides(r: number) { return SIDES[this.form](r * this.k); }

  /** Upright cylinder or cone. */
  post(x: number, y: number, z: number, r: number, h: number, { top = r, cap = true, sides = this.sides(Math.max(r, top)) }: Post = {}): this {
    const cuts = Math.max(1, Math.min(14, Math.round((h * this.k) / BAND[this.form])));
    const profile: [number, number][] = [];
    for (let i = 0; i <= cuts; i++) profile.push([(h * i) / cuts, r + ((top - r) * i) / cuts]);
    if (cap && top > 0) profile.push([h, 0]);
    return this.solid(z, () => this.lathe([x, y, z], [0, 0, 1], profile, sides));
  }

  /** Points of a rounded vessel end, from the rim to the tip. */
  private head(t: number, r: number, depth: number): [number, number][] {
    const n = this.near ? (r * this.k > 0.1 ? 3 : r * this.k > 0.05 ? 2 : 1) : this.middle && r * this.k > 0.1 ? 2 : 1, out: [number, number][] = [];
    for (let i = 1; i <= n; i++) {
      const a = (Math.PI / 2) * (i / n);
      out.push([t + depth * Math.sin(a), i === n ? 0 : r * Math.cos(a)]);
    }
    return out;
  }

  /** Upright pressure vessel: a cylinder with a rounded top. `h` includes the top. */
  vessel(x: number, y: number, z: number, r: number, h: number, sides = this.sides(r)): this {
    const depth = r * 0.55, wall = h - depth, cuts = Math.max(1, Math.min(14, Math.round((wall * this.k) / BAND[this.form])));
    const profile: [number, number][] = [];
    for (let i = 0; i <= cuts; i++) profile.push([(wall * i) / cuts, r]);
    return this.solid(z, () => this.lathe([x, y, z], [0, 0, 1], [...profile, ...this.head(wall, r, depth)], sides));
  }

  /** Tall vessel whose width changes: pairs of height and radius from the foot up, then a rounded top. */
  column(x: number, y: number, z: number, steps: readonly (readonly [number, number])[], sides = this.sides(Math.max(...steps.map((s) => s[1])))): this {
    const profile: [number, number][] = [[...steps[0]!]];
    for (let i = 1; i < steps.length; i++) {
      const [z0, r0] = steps[i - 1]!, [z1, r1] = steps[i]!, cuts = Math.max(1, Math.round(((z1 - z0) * this.k) / BAND[this.form]));
      for (let c = 1; c <= cuts; c++) profile.push([z0 + ((z1 - z0) * c) / cuts, r0 + ((r1 - r0) * c) / cuts]);
    }
    const [tip, r] = steps.at(-1)!;
    return this.solid(z, () => this.lathe([x, y, z], [0, 0, 1], [...profile, ...this.head(tip, r, r * 0.55)], sides));
  }

  dome(x: number, y: number, z: number, r: number, h: number, sides = this.sides(r)): this {
    return this.solid(z, () => this.lathe([x, y, z], [0, 0, 1], [[0, r], ...this.head(0, r, h)], sides));
  }

  sphere(x: number, y: number, z: number, r: number): this {
    const n = this.near ? 8 : this.middle ? 5 : 3, profile: [number, number][] = [];
    for (let i = 0; i <= n; i++) {
      const a = Math.PI * (0.12 + (0.88 * i) / n);
      profile.push([-Math.cos(a) * r, i === n ? 0 : Math.sin(a) * r]);
    }
    return this.lathe([x, y, z], [0, 0, 1], profile, Math.max(6, this.sides(r)));
  }

  /** Lying vessel with rounded ends. x, y, z is the middle of its axis. */
  drum(x: number, y: number, z: number, r: number, long: number, turn = 0, sides = Math.max(5, this.sides(r))): this {
    const depth = r * 0.55, body = long - depth * 2, c = Math.cos(turn), s = Math.sin(turn);
    const tail = this.head(0, r, depth).map(([t, q]) => [-t, q] as [number, number]).reverse();
    return this.lathe([x - (c * body) / 2, y - (s * body) / 2, z], [c, s, 0], [...tail, [0, r], [body, r], ...this.head(body, r, depth)], sides);
  }

  /** Round bar between two points. */
  rod(a: V3, b: V3, r: number, sides = this.sides(r)): this {
    return this.lathe(a, sub(b, a), [[0, r], [length(sub(b, a)), r]], sides);
  }

  /** Pipe through a row of points. Near forms get rounded bends. */
  pipe(points: readonly V3[], r: number, sides = this.sides(r)): this {
    const way: V3[] = [];
    points.forEach((p, i) => {
      const before = points[i - 1], after = points[i + 1];
      if (!before || !after || !this.near) return way.push(p);
      const a = sub(before, p), b = sub(after, p), cut = Math.min(r * 2.2, length(a) / 2, length(b) / 2);
      way.push(add(p, unit(a), cut), add(p, unit(b), cut));
      return 0;
    });
    let side: V3 | null = null, last = -1;
    way.forEach((p, i) => {
      const back = i > 0 ? unit(sub(p, way[i - 1]!)) : null, on = i + 1 < way.length ? unit(sub(way[i + 1]!, p)) : null;
      const w = unit(add(back ?? on!, on ?? back!));
      const guess: V3 = side ?? (Math.abs(w[2]) > 0.9 ? [1, 0, 0] : [0, 0, 1]);
      const u = unit(sub(guess, [w[0] * dot(guess, w), w[1] * dot(guess, w), w[2] * dot(guess, w)])), v = cross(w, u);
      side = u;
      const first = this.count;
      for (let s = 0; s < sides; s++) {
        const a = (TAU * s) / sides, c = Math.cos(a), d = Math.sin(a);
        const out: V3 = [u[0] * c + v[0] * d, u[1] * c + v[1] * d, u[2] * c + v[2] * d];
        this.vertex(add(p, out, r), out);
      }
      if (last >= 0) for (let s = 0; s < sides; s++) {
        const e = (s + 1) % sides;
        this.index.push(last + s, last + e, first + e, last + s, first + e, first + s);
      }
      last = first;
    });
    return this;
  }

  /** Raised ring, such as a flange, a stiffener or a wind girder. A wide one gets a flat top. */
  hoop(x: number, y: number, z: number, r: number, wide: number, high: number, sides = this.sides(r)): this {
    const profile: [number, number][] = wide > 0.018 ? [[0, r + wide], [high, r + wide], [high, r]] : [[0, r + wide], [high, r + wide * 0.7]];
    return this.solid(z, () => this.lathe([x, y, z], [0, 0, 1], profile, sides));
  }

  // Flat things

  /** Block on z. It can taper to a smaller top, and a bevel gives its top edge a line of light. */
  box(x: number, y: number, z: number, wide: number, deep: number, high: number, { turn = 0, topWidth = wide, topDepth = deep, bevel = 0 }: Box = {}): this {
    return this.at(x, y, z, turn, () => this.solid(0, () => {
      const at = (w: number, d: number, h: number): [V3, V3, V3, V3] => [[-w / 2, -d / 2, h], [w / 2, -d / 2, h], [w / 2, d / 2, h], [-w / 2, d / 2, h]];
      const b = this.near ? bevel : 0, low = at(wide, deep, 0), edge = at(topWidth, topDepth, high - b), top = b ? at(topWidth - 2 * b, topDepth - 2 * b, high) : edge;
      for (let i = 0; i < 4; i++) {
        const j = (i + 1) % 4;
        this.quad(low[i]!, low[j]!, edge[j]!, edge[i]!);
        if (b) this.quad(edge[i]!, edge[j]!, top[j]!, top[i]!);
      }
      this.quad(...top);
    }));
  }

  /** Flat plate on z. */
  sheet(x: number, y: number, z: number, wide: number, deep: number, turn = 0): this {
    return this.at(x, y, z, turn, () => this.quad([-wide / 2, -deep / 2, 0], [wide / 2, -deep / 2, 0], [wide / 2, deep / 2, 0], [-wide / 2, deep / 2, 0]));
  }

  /**
   * Upright sides of a plate that lies round the origin. `low` is at the ground or under it.
   * A dark line thinner than a pixel would break into dashes, so the shader shows the sides only where they are higher.
   */
  skirt(wide: number, deep: number, low: number, high: number): this {
    const w = wide / 2, d = deep / 2, corners = [[-w, -d], [w, -d], [w, d], [-w, d]] as const;
    return this.thin(() => this.moving(MOVE.edge, () => corners.forEach(([x, y], i) => {
      const [p, q] = corners[(i + 1) % 4]!;
      this.quad([x, y, low], [p, q, low], [p, q, high], [x, y, high]);
    }), high - low));
  }

  disc(x: number, y: number, z: number, r: number, sides = this.sides(r)): this {
    return this.lathe([x, y, z], [0, 0, 1], [[0, r], [0, 0]], sides);
  }

  /** Straight beam with flat faces between two points. */
  beam(a: V3, b: V3, wide: number, high = wide): this {
    const w = unit(sub(b, a)), u = Math.abs(w[2]) > 0.95 ? ([1, 0, 0] as V3) : unit(cross(w, [0, 0, 1])), v = unit(cross(u, w));
    const at = (p: V3, i: number, j: number): V3 => add(add(p, u, (i * wide) / 2), v, (j * high) / 2);
    const ring = [[-1, -1], [1, -1], [1, 1], [-1, 1]] as const;
    for (let i = 0; i < 4; i++) {
      const [ci, cj] = ring[i]!, [di, dj] = ring[(i + 1) % 4]!;
      this.quad(at(a, ci, cj), at(a, di, dj), at(b, di, dj), at(b, ci, cj));
    }
    this.quad(at(b, -1, -1), at(b, 1, -1), at(b, 1, 1), at(b, -1, 1));
    return this.quad(at(a, 1, -1), at(a, -1, -1), at(a, -1, 1), at(a, 1, 1));
  }

  /** Thin upright band along a line, seen from both sides: handrails, stair sides, mesh. */
  band(points: readonly V3[], high: number): this {
    for (let i = 0; i + 1 < points.length; i++) {
      const a = points[i]!, b = points[i + 1]!, c = add(b, [0, 0, high]), d = add(a, [0, 0, high]);
      this.quad(a, b, c, d);
      if (!this.near) this.quad(b, a, d, c); // The near form is drawn from both sides anyway.
    }
    return this;
  }

  /** Surface through rows of points; every row has the same number. Smooth, for hulls. */
  loft(rows: readonly (readonly V3[])[]): this {
    const n = rows[0]!.length, soft = rows.map((row) => row.map((): [number, number, number] => [0, 0, 0]));
    for (let i = 0; i + 1 < rows.length; i++) for (let j = 0; j + 1 < n; j++) {
      const f = cross(sub(rows[i + 1]![j + 1]!, rows[i]![j]!), sub(rows[i]![j + 1]!, rows[i + 1]![j]!));
      for (const s of [soft[i]![j]!, soft[i + 1]![j]!, soft[i]![j + 1]!, soft[i + 1]![j + 1]!]) { s[0] += f[0]; s[1] += f[1]; s[2] += f[2]; }
    }
    const first = this.count;
    rows.forEach((row, i) => row.forEach((p, j) => this.vertex(p, unit(soft[i]![j]!))));
    for (let i = 0; i + 1 < rows.length; i++) for (let j = 0; j + 1 < n; j++) {
      const a = first + i * n + j, b = a + n;
      this.index.push(a, b, b + 1, a, b + 1, a + 1);
    }
    return this;
  }

  /** Flat shape from corners, anticlockwise, with upright sides down to `z - high`. */
  slab(points: readonly (readonly [number, number])[], z: number, high = 0): this {
    const up: V3 = [0, 0, 1], n = points.length;
    return this.solid(z - high, () => {
      const first = this.count;
      points.forEach(([x, y]) => this.vertex([x, y, z], up));
      for (let i = 1; i + 1 < n; i++) this.index.push(first, first + i, first + i + 1);
      if (high > 0) points.forEach(([x, y], i) => {
        const [p, q] = points[(i + 1) % n]!;
        this.quad([x, y, z - high], [p, q, z - high], [p, q, z], [x, y, z]);
      });
    });
  }

  // Assemblies

  /** Base of concrete or gravel. Only the near form is large enough to show its sides. */
  pad(wide: number, deep: number, x = 0, y = 0, high = 0.014): this {
    this.sheet(x, y, high, wide, deep);
    return this.near ? this.at(x, y, 0, 0, () => this.skirt(wide, deep, 0, high)) : this;
  }

  /** Post of a handrail: a flat strip, because it is thinner than a pixel. */
  private stanchion([x, y, z]: V3, high: number) {
    this.quad([x - 0.0035, y, z], [x + 0.0035, y, z], [x + 0.0035, y, z + high], [x - 0.0035, y, z + high]);
  }

  /** Walkway round a vessel, with a handrail. Angles in radians. */
  deck(x: number, y: number, z: number, inner: number, outer: number, from = 0, sweep = TAU, rail = true): this {
    const whole = sweep > TAU - 1e-6, turn = this.near ? (outer > 0.24 ? 18 : 13) : this.middle ? 7 : 6, n = Math.max(2, Math.round((turn * sweep) / TAU));
    this.lathe([x, y, z], [0, 0, 1], [[0, outer], [0.014, outer], [0.014, inner]], n, from, sweep);
    if (!this.near || !rail) return this;
    const p = (a: number, h: number): V3 => [x + Math.cos(a) * outer * 0.985, y + Math.sin(a) * outer * 0.985, z + h], tone = this.tone;
    return this.thin(() => {
      this.paint(PAINT.rail).band(Array.from({ length: n + 1 }, (_, i) => p(from + (sweep * i) / n, 0.062)), 0.009);
      for (let i = 0; i <= n - (whole ? 1 : 0); i += 2) this.stanchion(p(from + (sweep * i) / n, 0.01), 0.056);
      this.tone = tone;
    });
  }

  /** Handrail along a line of points at floor level. */
  rail(points: readonly V3[], high = 0.05): this {
    if (!this.near) return this;
    return this.thin(() => {
      this.band(points.map((p) => add(p, [0, 0, high - 0.008])), 0.008);
      points.forEach((p) => this.stanchion(p, high));
    });
  }

  /** Ladder with a safety cage on the side of an upright vessel. */
  ladder(x: number, y: number, from: number, to: number, r: number, angle: number): this {
    return this.at(x, y, 0, angle, () => this.thin(() => {
      const strip = (side: number, wide: number, z0: number, z1: number) =>
        this.quad([r + 0.015, side - wide, z0], [r + 0.015, side + wide, z0], [r + 0.015, side + wide, z1], [r + 0.015, side - wide, z1]);
      strip(-0.016, 0.003, from, to);
      strip(0.016, 0.003, from, to);
      for (let z = from + 0.04; z < to; z += 0.052) strip(0, 0.014, z, z + 0.007);
      for (let z = from + 0.14; z < to; z += 0.13) this.band([[r + 0.01, -0.024, z], [r + 0.048, 0, z], [r + 0.01, 0.024, z]], 0.008);
    }));
  }

  /** Four-legged lattice mast with crossed bracing. Only the legs throw a shadow: that of each rung would look like a bead. */
  lattice(x: number, y: number, z: number, low: number, top: number, high: number, bays: number, r = 0.012): this {
    const at = (i: number, t: number): V3 => {
      const w = (low + (top - low) * t) / 2;
      return [x + (i === 0 || i === 3 ? -w : w), y + (i < 2 ? -w : w), z + high * t];
    };
    for (let i = 0; i < 4; i++) this.rod(at(i, 0), at(i, 1), r, this.near ? 4 : 3);
    return this.thin(() => {
      for (let b = 0; b < bays; b++) for (let i = 0; i < 4; i++) {
        const t0 = b / bays, t1 = (b + 1) / bays, j = (i + 1) % 4;
        this.rod(at(i, t1), at(j, t1), r * 0.7, 3);
        this.rod(at(i, t0), at(j, t1), r * 0.6, 3);
        if (this.near) this.rod(at(j, t0), at(i, t1), r * 0.6, 3);
      }
    });
  }

  /** Open steel building: columns, floor beams and crossed bracing on the short sides. */
  frame(x: number, y: number, z: number, wide: number, deep: number, high: number, cols: number, floors: number, r = 0.014): this {
    const px = (i: number) => x - wide / 2 + (wide * i) / cols, pz = (f: number) => z + (high * f) / floors;
    for (const side of [y - deep / 2, y + deep / 2]) {
      for (let i = 0; i <= cols; i++) this.beam([px(i), side, z], [px(i), side, z + high], r * 2);
      for (let f = 1; f <= floors; f++) this.beam([x - wide / 2, side, pz(f)], [x + wide / 2, side, pz(f)], r * 1.6);
    }
    for (let i = 0; i <= cols; i += this.near ? 1 : cols) for (let f = 1; f <= floors; f++) {
      this.beam([px(i), y - deep / 2, pz(f)], [px(i), y + deep / 2, pz(f)], r * 1.6);
      if (this.near && (i === 0 || i === cols)) this.rod([px(i), y - deep / 2, pz(f - 1)], [px(i), y + deep / 2, pz(f)], r * 0.6, 3);
    }
    return this;
  }

  /** Stair in flights beside a structure, going up along y. */
  stairs(x: number, y: number, z: number, deep: number, high: number, flights: number, wide = 0.05): this {
    for (let i = 0; i < flights; i++) {
      const up = i % 2 === 0, y0 = up ? y - deep / 2 : y + deep / 2, y1 = -y0 + 2 * y, z0 = z + (high * i) / flights, z1 = z + (high * (i + 1)) / flights;
      const lane = x + (up ? 0 : wide * 1.05);
      const a: V3 = [lane, y0, z0], b: V3 = [lane, y1, z1], c: V3 = [lane + wide, y1, z1], d: V3 = [lane + wide, y0, z0];
      if (up) this.quad(d, c, b, a); else this.quad(a, b, c, d);
      this.thin(() => { this.band([a, b], 0.045); this.band([d, c], 0.045); });
    }
    return this;
  }

  /** Row of heat exchangers: short drums on saddles, lying along y. */
  exchangers(x: number, y: number, count: number, step: number, r: number, long: number, z = r * 1.7): this {
    for (let i = 0; i < count; i++) {
      this.drum(x + i * step, y, z, r, long, Math.PI / 2);
      if (this.near) {
        this.lathe([x + i * step, y - long * 0.32, z], [0, 1, 0], [[0, r * 1.24], [0.018, r * 1.2]], this.sides(r));
        this.box(x + i * step, y + 0.2 * long, 0, r * 1.1, 0.02, z);
      }
    }
    return this;
  }

  /** Bank of air coolers: a table of fans on legs, fans in a row along x. */
  coolers(x: number, y: number, z: number, wide: number, deep: number, fans: number, body: Paint, fan: Paint): this {
    this.paint(body).box(x, y, z, wide, deep, 0.05, { bevel: 0.006 });
    if (this.far) return this;
    for (const sx of [-1, 1]) for (const sy of [-1, 1]) this.rod([x + sx * wide * 0.46, y + sy * deep * 0.42, 0], [x + sx * wide * 0.46, y + sy * deep * 0.42, z], 0.01, 4);
    this.paint(fan);
    const r = Math.min(deep, wide / fans) * 0.4;
    for (let i = 0; i < fans; i++) this.disc(x - wide / 2 + (wide * (i + 0.5)) / fans, y, z + 0.052, r, this.near ? 12 : 6);
    return this.paint(body);
  }

  /** Windows in a wall that faces -y, lit from inside. */
  windows(x: number, y: number, z: number, wide: number, high: number, count: number, strength = 0.8): this {
    if (this.far) return this;
    const step = wide / count;
    return this.glow(strength, () => {
      for (let i = 0; i < count; i++) {
        const c = x - wide / 2 + step * (i + 0.5), w = step * 0.32;
        this.quad([c - w, y, z], [c + w, y, z], [c + w, y, z + high], [c - w, y, z + high]);
      }
    });
  }
}
