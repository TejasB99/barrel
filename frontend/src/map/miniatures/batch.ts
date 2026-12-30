import {
  AlwaysStencilFunc, BufferAttribute, CustomBlending, DoubleSide, DynamicDrawUsage, InstancedBufferAttribute, InstancedBufferGeometry, Mesh,
  NotEqualStencilFunc, Object3D, OneFactor, ReplaceStencilOp, ShaderMaterial, ZeroFactor,
} from "three";
import type { MapCamera } from "../engine/camera";
import { appear, unitKm } from "../engine/detail";
import { shared } from "../engine/shading";
import type { Frame, Ground } from "../engine/types";
import { FLOW } from "../palette";
import type { Shape } from "./bake";
import type { Form } from "./kit";
import { MODELS, type ModelId } from "./models";
import { CASTS, LIGHTS, packEntry, RIM, SOLID } from "./shaders";
import { Stage } from "./stage";
import { kindOf, ledger, RECORD, tables, type Kind } from "./tables";

/**
 * Many copies of one miniature.
 *
 *   const tanks = new Batch("tank", 400);
 *   layer.object.add(tanks.object);
 *   tanks.set(0, { x, y, ground: world.ground(x, y), size: 0.2, turn: 0.4 });
 *   // Then, in the layer's update:
 *   return tanks.update(frame, frame.shown("terminals"));
 *
 * Call `set` only when something changes: `tanks.set(0, { highlight: 1 })` keeps everything else as it was. The batch
 * follows the zoom, the ground and the clock by itself, leaves out what is not in view, picks a simpler form for small
 * copies, and draws shadows, lamp light and glows for all batches together.
 *
 * `update` returns true while something in view moves, so pass its answer on to the engine.
 */
export interface Copy {
  /** Real position on the map plane, in km. */
  x: number;
  y: number;
  ground: Ground;
  /** Width against the plant of 300,000 b/d: at size 1 the model's circle is `unitKm(scale)` wide. */
  size: number;
  /** Radians, anticlockwise. */
  turn?: number;
  /** Steps away from the position: east, north and up, in half-widths of the 300,000 b/d plant. They grow with the zoom like `size`. */
  shift?: readonly [number, number, number];
  /** Length along the model's own x axis, 1 as designed. For pipe racks and ground plates. */
  stretch?: number;

  /** 0 dark, 1 lit. */
  lamps?: number;
  /** Red beacon, once every two seconds. */
  alarm?: number;
  /** 1 = translucent: planned, or removed in a scenario. */
  ghost?: number;
  /** 1 = thin bright edge: hovered or selected. */
  highlight?: number;
  /** 0 to 1: level in a gauge window, height of a floating roof, or wake of a ship under way. */
  fill?: number;
  /** 0 to 1: mark for the average on a gauge. Below 0 hides it. */
  tick?: number;
  /** Colour of the contents behind a gauge window, such as `FLOW.crude`. `FLOW.product` if left out. */
  tint?: string;

  /** Scales, in pixels per km, at which the copy grows from the ground and sinks back into it. */
  from?: number;
  to?: number;
  /** Show the copy only while its whole plant is this many pixels wide. `whole` is the size of that plant. */
  between?: readonly [number, number];
  whole?: number;
}

/** Width on screen, in pixels, from which a copy gets its near or middle form, and below which it is not drawn. A model can set its own. */
const NEAR = 58, MIDDLE = 17, SPECK = 1.5;
/** One lamp for so many pixels of width: more would be noise. The rest is rounded by chance, so some small copies stay dark. */
const LAMP_EVERY = 15;

const uniforms = { ...shared, ...tables };
const solid = new ShaderMaterial({ uniforms, ...SOLID });
const solidNear = new ShaderMaterial({ uniforms, ...SOLID, side: DoubleSide });
/**
 * Ghosts and selected copies. They mark the picture, so that the bright edge can stay outside them. Alpha only decides how
 * many samples a ghost covers; the picture itself must keep alpha 1, because the shadow pass reads it.
 */
const marked = new ShaderMaterial({
  uniforms, ...SOLID, side: DoubleSide, alphaToCoverage: true,
  blending: CustomBlending, blendSrc: OneFactor, blendDst: ZeroFactor, blendSrcAlpha: ZeroFactor, blendDstAlpha: OneFactor,
  stencilWrite: true, stencilWriteMask: 2, stencilRef: 2, stencilFunc: AlwaysStencilFunc, stencilZPass: ReplaceStencilOp,
});
const rim = new ShaderMaterial({
  uniforms, ...RIM, side: DoubleSide, transparent: true, depthWrite: false,
  stencilWrite: true, stencilWriteMask: 2, stencilFuncMask: 2, stencilRef: 2, stencilFunc: NotEqualStencilFunc, stencilZPass: ReplaceStencilOp,
});

/** Entries to draw in one call. */
class List {
  data: Uint32Array;
  count = 0;
  changed = false;
  private written = 0;
  constructor(room: number) { this.data = new Uint32Array(room); }

  start() { this.written = 0; this.changed = false; }

  add(entry: number) {
    if (this.written === this.data.length) {
      const next = new Uint32Array(Math.max(16, this.data.length * 2));
      next.set(this.data);
      this.data = next;
    }
    if (this.data[this.written] !== entry) { this.data[this.written] = entry; this.changed = true; }
    this.written++;
  }

  finish() {
    if (this.written !== this.count) this.changed = true;
    this.count = this.written;
    return this.changed;
  }
}

/** A list and the shape it draws. */
class Drawn {
  readonly list: List;
  readonly meshes: Mesh[];
  private readonly entries: InstancedBufferAttribute;
  private readonly geometry = new InstancedBufferGeometry();

  constructor(shape: Shape, room: number, materials: ShaderMaterial[]) {
    this.list = new List(room);
    const { geometry: g } = this;
    g.setAttribute("position", new BufferAttribute(shape.position, 3));
    g.setAttribute("normal", new BufferAttribute(shape.normal, 4, true));
    g.setAttribute("color", new BufferAttribute(shape.colour, 4, true));
    g.setAttribute("aux", new BufferAttribute(shape.aux, 4, true));
    g.setIndex(new BufferAttribute(shape.index, 1));
    this.entries = new InstancedBufferAttribute(this.list.data, 1);
    this.entries.setUsage(DynamicDrawUsage);
    g.setAttribute("entry", this.entries);
    this.meshes = materials.map((material, i) => {
      const mesh = new Mesh(g, material);
      mesh.frustumCulled = false;
      mesh.matrixAutoUpdate = false;
      mesh.renderOrder = i;
      return mesh;
    });
  }

  show() {
    const { list, entries } = this;
    for (const mesh of this.meshes) mesh.visible = list.count > 0;
    this.geometry.instanceCount = list.count;
    if (!list.changed || !list.count) return;
    entries.clearUpdateRanges();
    entries.addUpdateRange(0, list.count);
    entries.needsUpdate = true;
  }

  dispose() { this.geometry.dispose(); }
}

/** What the lists of a batch depend on, filled in again for each batch and picture. */
const now = new Float64Array(12);
const smooth = (a: number, b: number, v: number) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
const colourNumber = (hex: string) => parseInt(hex.slice(1), 16);

/**
 * Distance in pixels from a pointer to the picture of a standing thing; below 0 is on it. The thing counts as a round
 * foot and a cone from there to its top, and is never harder to hit than a circle of five pixels.
 */
export function gapTo(camera: MapCamera, px: number, py: number, x: number, y: number, z: number, radius: number, height: number): number {
  const foot = camera.screenOf(x, y, z), head = camera.screenOf(x, y, z + height), dx = head.x - foot.x, dy = head.y - foot.y, wide = radius * camera.scaleAt(foot.depth);
  const t = Math.min(1, Math.max(0, ((px - foot.x) * dx + (py - foot.y) * dy) / (dx * dx + dy * dy || 1)));
  return Math.min(Math.hypot(px - foot.x, py - foot.y) - Math.max(wide, 5), Math.hypot(px - foot.x - dx * t, py - foot.y - dy * t) - Math.max(wide * (1 - 0.6 * t), 5));
}

export class Batch {
  /** Add this to the layer's object. */
  readonly object = new Object3D();
  /** What the shared drawing of shadows and glows reads. */
  readonly ground: List;
  readonly glow: List;
  readonly sails: boolean;

  private readonly kind: Kind;
  private readonly start: number;
  private used = 0;
  /** When to show each copy: from, to, narrowest, widest, whole. The graphics chip does not need these. */
  private readonly rules: Float32Array;
  /** 1 for ghosts and copies with a bright edge. */
  private readonly marks: Uint8Array;
  private readonly forms: (Drawn | null)[] = [null, null, null];
  private readonly special: (Drawn | null)[] = [null, null, null];
  private readonly seen = new Float64Array(now.length);
  private version = 1;
  private lively = false;
  private stage: Stage | null = null;

  constructor(readonly model: ModelId, readonly capacity: number) {
    this.kind = kindOf(model);
    this.sails = Boolean(MODELS[model].sails);
    this.start = ledger.rent(capacity);
    this.rules = new Float32Array(capacity * 5);
    this.marks = new Uint8Array(capacity);
    this.ground = new List(Math.min(capacity, 64));
    this.glow = new List(64);
    this.object.name = model;
  }

  /** Copies in use. Lower it to drop the last ones. */
  get count() { return this.used; }
  set count(n: number) {
    for (let i = n; i < this.used; i++) {
      ledger.data.fill(0, (this.start + i) * RECORD, (this.start + i + 1) * RECORD);
      ledger.touch(this.start + i);
      this.marks[i] = 0;
    }
    this.used = Math.min(n, this.used);
    this.version++;
  }

  set(index: number, change: Partial<Copy>): this {
    if (index < 0 || index >= this.capacity) throw new Error(`Copy ${index} of "${this.model}" is outside this batch of ${this.capacity}.`);
    const { data } = ledger, at = (this.start + index) * RECORD, rule = index * 5, fresh = data[at + 8] === 0;
    if (fresh) {
      if (change.x === undefined || change.y === undefined || !change.ground || !change.size) throw new Error(`Copy ${index} of "${this.model}" needs x, y, ground and size first.`);
      data[at + 9] = 1;
      data[at + 10] = this.kind.id;
      data[at + 11] = (Math.sin((change.x + (change.shift?.[0] ?? 0) * 7) * 12.9898 + (change.y + (change.shift?.[1] ?? 0) * 11) * 78.233 + index * 3.7) * 43758.5453) % 1;
      if (data[at + 11]! < 0) data[at + 11]! += 1;
      data[at + 12] = 1;
      data[at + 16] = 0.6;
      data[at + 17] = -1;
      data[at + 18] = colourNumber(FLOW.product);
      this.rules.set([0, 1e9, 0, 1e9, 0], rule);
    }
    const put = (offset: number, value: number | undefined) => { if (value !== undefined) data[at + offset] = value; };
    put(0, change.x);
    put(1, change.y);
    if (change.ground) { data[at + 2] = change.ground.z0; data[at + 3] = change.ground.z1; }
    if (change.shift) data.set(change.shift, at + 4);
    put(7, change.turn);
    put(8, change.size);
    put(9, change.stretch);
    put(12, change.lamps);
    put(13, change.alarm);
    put(14, change.ghost);
    put(15, change.highlight);
    put(16, change.fill);
    put(17, change.tick);
    if (change.tint) data[at + 18] = colourNumber(change.tint);
    if (change.from !== undefined) this.rules[rule] = change.from;
    if (change.to !== undefined) this.rules[rule + 1] = change.to;
    if (change.between) this.rules.set(change.between, rule + 2);
    if (change.whole !== undefined) this.rules[rule + 4] = change.whole;
    this.marks[index] = data[at + 14]! > 0 || data[at + 15]! > 0 ? 1 : 0;
    ledger.touch(this.start + index);
    this.used = Math.max(this.used, index + 1);
    this.version++;
    return this;
  }

  /** Call before each picture. `shown` is the layer's visibility, 0 to 1: copies sink into the ground as it falls. */
  update(frame: Frame, shown = 1): boolean {
    const { camera } = frame, { view } = camera, unit = unitKm(frame.scale) / 2, relief = shared.uRelief.value;
    tables.uUnit.value = unit;
    tables.uMoving.value = frame.animate ? 1 : 0;
    tables.uRatio.value = shared.uCanvas.value.x / camera.width;
    this.stage ??= Stage.join(this);
    if (this.stage) this.stage.shadows = frame.quality !== "low";

    // Nothing moved and nothing changed: the lists are still right.
    now[0] = view.x; now[1] = view.y; now[2] = view.scale; now[3] = view.bearing; now[4] = view.pitch;
    now[5] = camera.width; now[6] = camera.height; now[7] = camera.groundZ;
    now[8] = frame.detail; now[9] = relief; now[10] = shown; now[11] = this.version;
    const { seen } = this;
    let same = true;
    for (let i = 0; i < now.length; i++) if (seen[i] !== now[i]) { seen[i] = now[i]!; same = false; }
    if (!same) this.sort(frame, unit, relief, shown);
    return this.lively && frame.animate;
  }

  private sort(frame: Frame, unit: number, relief: number, shown: number) {
    const { data } = ledger, { rules, marks, forms, special, start, used, ground, glow, kind } = this, { camera, scale, detail } = frame, { height } = kind;
    const m = camera.three.matrixWorldInverse.elements, halfW = camera.width / 2, halfH = camera.height / 2, perDepth = camera.scaleAt(1);
    const m0 = m[0]!, m1 = m[1]!, m2 = m[2]!, m4 = m[4]!, m5 = m[5]!, m6 = m[6]!, m8 = m[8]!, m9 = m[9]!, m10 = m[10]!, m12 = m[12]!, m13 = m[13]!, m14 = m[14]!;
    const { moves = 0, near = NEAR } = MODELS[this.model];
    for (const d of forms) d?.list.start();
    for (const d of special) d?.list.start();
    ground.start();
    glow.start();
    this.lively = false;
    // Marked copies share the form of the widest one, so that they need one call and not three.
    let widest = 0;
    for (let i = 0; i < used; i++) if (marks[i]) widest = Math.max(widest, data[(start + i) * RECORD + 8]!);

    for (let i = 0; i < used; i++) {
      const at = (start + i) * RECORD, size = data[at + 8]!, rule = i * 5;
      if (!size) continue;
      const x = data[at]! + data[at + 4]! * unit, y = data[at + 1]! + data[at + 5]! * unit;
      const z = (data[at + 2]! + (data[at + 3]! - data[at + 2]!) * detail) * relief + data[at + 6]! * unit;
      const depth = -(m2 * x + m6 * y + m10 * z + m14);
      if (depth <= 0) continue;
      const pixels = perDepth / depth;

      // Most copies drop out here: their plant is too small or too large on screen to show this part.
      let grow = shown;
      const least = rules[rule + 2]!, most = rules[rule + 3]!;
      if (least > 0 || most < 1e8) {
        const plant = 2 * (rules[rule + 4]! || size) * unit * pixels;
        if (plant < least * 0.92 || plant > most * 1.1) continue;
        if (plant < least * 1.08) grow *= smooth(least * 0.92, least * 1.08, plant);
        if (plant > most * 0.94) grow *= 1 - smooth(most * 0.94, most * 1.1, plant);
      }
      const r = size * unit * Math.max(data[at + 9]!, 1), wide = 2 * r * pixels;
      if (wide < SPECK) continue;
      const margin = (r + height * size * unit) * pixels;
      const sx = (m0 * x + m4 * y + m8 * z + m12) * pixels, sy = (m1 * x + m5 * y + m9 * z + m13) * pixels;
      if (sx > halfW + margin || sx < -halfW - margin || sy > halfH + margin || sy < -halfH - margin) continue;
      const from = rules[rule]!, to = rules[rule + 1]!;
      if (from > 0) grow *= appear(scale, from);
      if (to < 1e8) grow *= 1 - appear(scale, to);
      if (grow <= 0.004) continue;

      const copy = start + i, form: Form = wide >= near ? 0 : wide >= MIDDLE ? 1 : 2, entry = packEntry(copy, grow);
      if (marks[i]) {
        const px = 2 * widest * unit * pixels, f: Form = px >= near ? 0 : px >= MIDDLE ? 1 : 2;
        (special[f] ??= this.drawn(f, true)).list.add(entry);
      } else (forms[form] ??= this.drawn(form, false)).list.add(entry);
      const isLit = data[at + 12]! > 0, onGround = (kind.casts ? CASTS : 0) | (kind.lights && isLit ? LIGHTS : 0);
      if (onGround || this.sails) ground.add(packEntry(copy, grow, onGround));
      if (isLit) {
        const lamps = Math.min(kind.shape(form).lamps.length, Math.floor(wide / LAMP_EVERY + data[at + 11]!));
        for (let l = 0; l < lamps; l++) glow.add(packEntry(copy, grow, l, form));
      }
      if (data[at + 13]! > 0) { glow.add(packEntry(copy, grow, 0, 3)); this.lively = true; }
      if (moves && wide >= moves) this.lively = true;
    }
    for (const d of forms) if (d) { d.list.finish(); d.show(); }
    for (const d of special) if (d) { d.list.finish(); d.show(); }
    const newGround = ground.finish(), newGlow = glow.finish();
    if (this.stage && (newGround || newGlow)) this.stage.stale = true;
  }

  private drawn(form: Form, isSpecial: boolean): Drawn {
    const drawn = new Drawn(this.kind.shape(form), this.capacity, isSpecial ? [marked, rim] : [form === 0 ? solidNear : solid]);
    drawn.list.start();
    this.object.add(...drawn.meshes);
    return drawn;
  }

  /** Copy under a pixel, or -1. */
  pick(px: number, py: number, { camera, scale, detail }: Frame): number {
    const { data } = ledger, unit = unitKm(scale) / 2, relief = shared.uRelief.value;
    let best = -1, nearest = 0;
    for (const drawn of [...this.forms, ...this.special]) for (let i = 0; drawn && i < drawn.list.count; i++) {
      const copy = drawn.list.data[i]! & 0xffff, at = copy * RECORD, km = data[at + 8]! * unit;
      const z = (data[at + 2]! + (data[at + 3]! - data[at + 2]!) * detail) * relief + data[at + 6]! * unit;
      const gap = gapTo(camera, px, py, data[at]! + data[at + 4]! * unit, data[at + 1]! + data[at + 5]! * unit, z, km * 0.75, this.kind.height * km * 0.8);
      if (gap < nearest) { nearest = gap; best = copy - this.start; }
    }
    return best;
  }

  /** For the shared drawing. */
  ready(): boolean { return this.kind.ready(); }

  dispose() {
    this.stage?.leave(this);
    this.stage = null;
    for (const d of [...this.forms, ...this.special]) d?.dispose();
    this.object.clear();
    ledger.giveBack(this.start, this.capacity);
    this.used = 0;
  }
}
