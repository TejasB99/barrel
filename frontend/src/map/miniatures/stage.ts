import {
  AddEquation, AlwaysStencilFunc, BufferAttribute, BufferGeometry, type Camera, CustomBlending, DstAlphaFactor, DstColorFactor, DynamicDrawUsage, EqualStencilFunc, Group, InstancedBufferAttribute,
  InstancedBufferGeometry, Matrix4, Mesh, MinEquation, type Object3D, OneFactor, OneMinusDstAlphaFactor, OneMinusSrcAlphaFactor, ReplaceStencilOp, Scene, ShaderMaterial, ZeroFactor, ZeroStencilOp,
} from "three";
import { LAYERS } from "../engine/layers";
import { shared } from "../engine/shading";
import { PLAN_HALF } from "./bake";
import { DARKEN, GLOW, GROUND } from "./shaders";
import { ledger, tables } from "./tables";

/** What a batch hands over for each picture. */
interface Player {
  readonly object: Object3D;
  readonly ground: { data: Uint32Array; count: number };
  readonly glow: { data: Uint32Array; count: number };
  /** The copies are ships, which leave a wake. */
  readonly sails: boolean;
  /** Builds the near form ahead of time. False if it was there already. */
  ready(): boolean;
}

const uniforms = { ...shared, ...tables, uHalf: { value: PLAN_HALF } };

/** Stencil bit of spots that have a noted shadow. Bit 1 belongs to `SHADOW` in shading.ts, bit 2 to marked copies. */
const NOTED = { stencilWrite: true, stencilWriteMask: 4, stencilFuncMask: 4, stencilRef: 4 };
/** Notes the darkest shadow on each spot in the alpha channel. The smaller alpha wins, so overlaps never add up. */
const note = new ShaderMaterial({
  uniforms, ...GROUND, defines: { PART: 0 }, transparent: true, depthWrite: false,
  blending: CustomBlending, blendEquation: AddEquation, blendSrc: ZeroFactor, blendDst: OneFactor,
  blendEquationAlpha: MinEquation, blendSrcAlpha: OneFactor, blendDstAlpha: OneFactor,
  ...NOTED, stencilFunc: AlwaysStencilFunc, stencilZPass: ReplaceStencilOp,
});
const darken = new ShaderMaterial({
  ...DARKEN, transparent: true, depthWrite: false, depthTest: false,
  blending: CustomBlending, blendSrc: OneMinusDstAlphaFactor, blendDst: DstAlphaFactor, blendSrcAlpha: OneFactor, blendDstAlpha: ZeroFactor,
  ...NOTED, stencilFunc: EqualStencilFunc, stencilZPass: ZeroStencilOp,
});
/** Lamp light multiplies the colour of the ground it falls on. */
const pools = new ShaderMaterial({
  uniforms, ...GROUND, defines: { PART: 1 }, transparent: true, depthWrite: false,
  blending: CustomBlending, blendSrc: DstColorFactor, blendDst: OneFactor, blendSrcAlpha: ZeroFactor, blendDstAlpha: OneFactor,
});
/** Foam covers the water. */
const wakes = new ShaderMaterial({
  uniforms, ...GROUND, defines: { PART: 2 }, transparent: true, depthWrite: false,
  blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor, blendSrcAlpha: ZeroFactor, blendDstAlpha: OneFactor,
});
/** Light adds to the picture; steam covers it. One setting does both. */
const glows = new ShaderMaterial({
  uniforms, ...GLOW, transparent: true, depthWrite: false,
  blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor, blendSrcAlpha: ZeroFactor, blendDstAlpha: OneFactor,
});

/** A square from -1 to 1. Each call makes new buffers: three.js deletes the buffers of a geometry that is disposed, so none may be shared. */
function square<T extends BufferGeometry>(geometry: T): T {
  geometry.setAttribute("position", new BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3));
  geometry.setIndex(new BufferAttribute(new Uint16Array([0, 1, 2, 0, 2, 3]), 1));
  return geometry;
}
const picture = square(new BufferGeometry());

/** Squares, one for each entry. */
class Squares {
  readonly geometry = square(new InstancedBufferGeometry());
  private entries = new InstancedBufferAttribute(new Uint32Array(256), 1);
  private filled = 0;

  constructor() { this.use(this.entries); }

  private use(entries: InstancedBufferAttribute) {
    this.entries = entries;
    entries.setUsage(DynamicDrawUsage);
    this.geometry.setAttribute("entry", entries);
  }

  start(total: number) {
    this.filled = 0;
    if (total <= this.entries.count) return;
    this.geometry.dispose(); // The buffer cannot grow in place.
    this.use(new InstancedBufferAttribute(new Uint32Array(Math.ceil(total * 1.5)), 1));
  }

  add({ data, count }: { data: Uint32Array; count: number }) {
    const to = this.entries.array as Uint32Array, from = this.filled;
    for (let i = 0; i < count; i++) to[from + i] = data[i]!;
    this.filled += count;
  }

  finish() {
    this.geometry.instanceCount = this.filled;
    if (!this.filled) return;
    this.entries.clearUpdateRanges();
    this.entries.addUpdateRange(0, this.filled);
    this.entries.needsUpdate = true;
  }
}

/**
 * Draws the shadows, light pools, wakes and glows of all batches in a scene, in five calls. The first batch that is
 * updated sets it up; nobody else needs to know about it.
 */
export class Stage {
  private static readonly all = new WeakMap<Scene, Stage>();
  /** Set when a list changed. */
  stale = true;
  shadows = true;
  private readonly players = new Set<Player>();
  private readonly showing = new Map<Player, boolean>();
  private readonly ground = new Squares();
  private readonly glow = new Squares();
  private readonly wake = new Squares();
  /** Where the camera stood in the last picture. */
  private readonly stood = new Matrix4();
  private readonly meshes: { shadow: Mesh[]; pool: Mesh; wake: Mesh; glow: Mesh };

  /** Null while the batch is not in a scene yet. */
  static join(player: Player): Stage | null {
    let root = player.object;
    while (root.parent) root = root.parent;
    if (!(root instanceof Scene)) return null;
    let stage = Stage.all.get(root);
    if (!stage) Stage.all.set(root, (stage = new Stage(root)));
    stage.players.add(player);
    stage.stale = true;
    return stage;
  }

  private constructor(scene: Scene) {
    const mesh = (geometry: BufferGeometry, material: ShaderMaterial, order: number) => {
      const m = new Mesh(geometry, material);
      m.frustumCulled = false;
      m.renderOrder = order;
      return m;
    };
    const { ground, wake, glow } = this;
    this.meshes = { shadow: [mesh(ground.geometry, note, 0), mesh(picture, darken, 1)], wake: mesh(wake.geometry, wakes, 2), pool: mesh(ground.geometry, pools, 3), glow: mesh(glow.geometry, glows, 0) };
    // Shadows and pools lie on the land and its borders, under pipelines and movements. Glows lie over everything.
    // Ships sail on the ribbons of the sea lanes, so their wakes lie over them.
    const low = new Group(), water = new Group(), high = new Group(), order = Object.keys(LAYERS);
    low.renderOrder = order.indexOf("pipelines") - 0.5;
    water.renderOrder = order.indexOf("tankers") - 0.5;
    high.renderOrder = order.length;
    low.add(...this.meshes.shadow, this.meshes.pool);
    water.add(this.meshes.wake);
    high.add(this.meshes.glow);
    scene.add(low, water, high);
    const before = scene.onBeforeRender;
    scene.onBeforeRender = (...all) => { before.apply(scene, all); this.prepare(all[2]); };
  }

  leave(player: Player) {
    this.players.delete(player);
    this.showing.delete(player);
    this.stale = true;
  }

  /** Gather the lists. Runs before every picture, after all layers have been updated. */
  private prepare(camera?: Camera) {
    ledger.send();
    const isStill = !camera || this.stood.equals(camera.matrixWorldInverse);
    if (camera) this.stood.copy(camera.matrixWorldInverse);
    for (const p of this.players) {
      let on = true;
      for (let o: Object3D | null = p.object; o; o = o.parent) if (!o.visible) on = false;
      if (this.showing.get(p) !== on) { this.showing.set(p, on); this.stale = true; }
    }
    for (const m of this.meshes.shadow) m.visible = this.shadows && this.ground.geometry.instanceCount > 0;
    if (!this.stale) {
      // While nothing moves there is time to build one near form. A flight down to a plant would else wait for twenty at once.
      if (isStill) for (const p of this.players) if (p.ready()) break;
      return;
    }
    this.stale = false;
    let ground = 0, glow = 0, wake = 0;
    for (const p of this.players) if (this.showing.get(p)) { ground += p.ground.count; glow += p.glow.count; if (p.sails) wake += p.ground.count; }
    this.ground.start(ground);
    this.glow.start(glow);
    this.wake.start(wake);
    for (const p of this.players) if (this.showing.get(p)) { this.ground.add(p.ground); this.glow.add(p.glow); if (p.sails) this.wake.add(p.ground); }
    this.ground.finish();
    this.glow.finish();
    this.wake.finish();
    for (const m of this.meshes.shadow) m.visible = this.shadows && ground > 0;
    this.meshes.pool.visible = ground > 0;
    this.meshes.glow.visible = glow > 0;
    this.meshes.wake.visible = wake > 0;
  }
}
