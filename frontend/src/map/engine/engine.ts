import { Scene, WebGLRenderer, type Object3D } from "three";
import { MapCamera, heightAround, type View } from "./camera";
import type { XY } from "./geo";
import { bindGestures } from "./gestures";
import { LAYERS, type LayerId } from "./layers";
import { shared } from "./shading";
import { type Listed, type Card, MAP_MODES, type EngineEvents, type Frame, type Ground, type Hit, type Layer, type MapMode, type Quality } from "./types";

/** Small hexagons appear above the first scale and go away below the second, so the map never flickers between them. */
const DETAIL_ON = 3.1, DETAIL_OFF = 2.6;
const MODE_SECONDS = 0.55, DETAIL_SECONDS = 0.35;
/** Ambient movement (flows, ships) runs at this rate when the camera rests. */
const AMBIENT_MS = 1000 / 30;
const SLOW_FRAME_MS = 30;

/** Writes labels on its own canvas above the scene. */
export interface LabelBoard {
  readonly canvas: HTMLCanvasElement;
  resize(width: number, height: number, ratio: number): void;
  draw(frame: Frame, layers: readonly Layer[]): boolean | void;
}

type Listener<K extends keyof EngineEvents> = (value: EngineEvents[K]) => void;

/**
 * Draws the map. There is one engine for the whole application: screens attach it to their own element, so moving
 * between screens keeps the camera and never loads the world twice.
 *
 * It draws on demand. A still map with nothing moving uses no processor or graphics time.
 */
export class MapEngine {
  readonly canvas = document.createElement("canvas");
  readonly scene = new Scene();
  readonly camera = new MapCamera();
  readonly renderer: WebGLRenderer;
  labels: LabelBoard | null = null;
  /** Ground height, once the terrain is loaded. The camera looks at the ground, not through it. */
  ground: ((x: number, y: number) => Ground) | null = null;
  /** True once the first complete picture is on screen. */
  isReady = false;
  /** Large hexagons stay, also close up, while the chip still works on the programs for the small ones. */
  isCoarse = false;
  reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

  private host: HTMLElement | null = null;
  private readonly stack: Layer[] = [];
  private readonly switches = new Map<string, boolean>();
  private readonly listeners = new Map<keyof EngineEvents, Set<Listener<never>>>();
  private readonly mix: Record<MapMode, number> = { hex: 1, terminal: 0, fundamentals: 0, flows: 0 };
  private mode: MapMode = "hex";
  private detail = 0;
  private wantsDetail = false;
  private playing = true;
  private frozen: number | null = null;
  private time = 0;
  private last = 0;
  private raf = 0;
  private timer = 0;
  private quality: Quality = "high";
  private slow = 0;
  private pointer: XY | null = null;
  private hovered: Hit | null = null;
  private announced = "";
  private readonly unbind: () => void;
  private readonly observer = new ResizeObserver(() => this.resize());
  /** Last frame's cost, for tests and for the performance panel. */
  readonly stats = { frames: 0, milliseconds: 0, triangles: 0, calls: 0 };

  constructor() {
    this.renderer = new WebGLRenderer({ canvas: this.canvas, antialias: true, powerPreference: "high-performance", stencil: true });
    this.renderer.setClearColor("#0a1119", 1);
    this.renderer.info.autoReset = false;
    // Direct3D and Metal take flat values from the first corner of a triangle, WebGL from the last. Our corners agree, and
    // this way the browser need not pass every triangle through an extra step.
    const corner = this.renderer.getContext().getExtension("WEBGL_provoking_vertex");
    corner?.provokingVertexWEBGL(corner.FIRST_VERTEX_CONVENTION_WEBGL);
    this.canvas.tabIndex = 0;
    this.canvas.setAttribute("role", "application");
    this.canvas.setAttribute("aria-label", "Map of the United States petroleum system. Arrow keys move, plus and minus zoom, Shift with the arrow keys turns and tilts.");
    Object.assign(this.canvas.style, { position: "absolute", inset: "0", width: "100%", height: "100%", touchAction: "none", outlineOffset: "-2px" });
    this.canvas.addEventListener("webglcontextlost", (e) => e.preventDefault());
    this.canvas.addEventListener("webglcontextrestored", () => this.invalidate());
    this.unbind = bindGestures(this);
  }

  // Layers

  add(layer: Layer) {
    this.stack.push(layer);
    if (layer.object) {
      // Layers draw in the order of `layers.ts`. three.js reads this from groups only.
      layer.object.renderOrder = Object.keys(LAYERS).indexOf(layer.id);
      this.scene.add(layer.object);
    }
    this.invalidate();
  }

  remove(id: string) {
    const i = this.stack.findIndex((l) => l.id === id);
    if (i < 0) return;
    const [layer] = this.stack.splice(i, 1);
    if (layer!.object) this.scene.remove(layer!.object);
    layer!.dispose();
    this.invalidate();
  }

  get<T extends Layer>(id: string) { return this.stack.find((l) => l.id === id) as T | undefined; }

  /**
   * Let the chip build the programs of some layers, side by side and without holding up the page. Settles when all of them are
   * there. With `onlyShown` it settles as soon as the present view can be drawn: the programs for close up take the compiler on
   * Windows a second longer.
   */
  async prepare(layers: readonly Layer[], onlyShown = false): Promise<void> {
    const { renderer, camera, scene, frame } = this;
    const build = (parts: readonly Object3D[]) => Promise.all(parts.map((part) => renderer.compileAsync(part, camera.three, scene)));
    const all = build(layers.flatMap(({ object }) => object ?? []));
    if (!onlyShown) { await all; return; }
    const shown: Object3D[] = [];
    this.aim();
    for (const layer of layers) {
      if (!layer.object || !frame.shown(layer.id)) continue;
      layer.update(frame);
      layer.object.traverseVisible((part) => { if ("material" in part) shown.push(part); });
    }
    this.stats.frames++; // Layers keep their work for one frame. The next frame must not take this look for its own.
    await build(shown);
  }

  /** Tell the layers what the camera sees now. */
  private aim() {
    const { camera } = this, { scale } = camera.view;
    Object.assign(this.frame, { scale, bounds: camera.bounds(80 + 60 / scale), detail: this.detail, mode: this.mode });
  }

  /** Turn a layer on or off, whatever the mode. Null goes back to the default in `layers.ts`. */
  toggle(id: LayerId, on: boolean | null) {
    if (on === null) this.switches.delete(id);
    else this.switches.set(id, on);
    this.invalidate();
  }

  // View and mode

  /** The mode on screen, or the one that is about to be. */
  get look(): MapMode { return this.mode; }

  setMode(mode: MapMode, instantly = false) {
    this.mode = mode;
    if (instantly) for (const m of MAP_MODES) this.mix[m] = m === mode ? 1 : 0;
    this.emit("mode", mode);
    this.invalidate();
  }

  flyTo(view: Partial<View>, seconds?: number) {
    this.camera.flyTo(view, performance.now(), this.reducedMotion ? 0 : seconds);
    this.invalidate();
  }

  /** Pause or resume all ambient movement. */
  play(on: boolean) {
    this.playing = on;
    this.invalidate();
  }

  /** Stop the clock at a fixed second, so two screenshots of one view match. Null starts it again. */
  freeze(seconds: number | null) {
    this.frozen = seconds;
    this.invalidate();
  }

  // Screen element

  /** Give the map a board for its names. It lies above the scene. */
  write(labels: LabelBoard) {
    this.labels?.canvas.remove();
    this.labels = labels;
    if (!this.host) return;
    this.host.append(labels.canvas);
    this.resize();
  }

  attach(host: HTMLElement) {
    if (this.host === host) return;
    this.detach();
    this.host = host;
    host.append(this.canvas);
    if (this.labels) host.append(this.labels.canvas);
    this.observer.observe(host);
    this.resize();
  }

  detach() {
    this.observer.disconnect();
    cancelAnimationFrame(this.raf);
    clearTimeout(this.timer);
    this.raf = this.timer = 0;
    this.canvas.remove();
    this.labels?.canvas.remove();
    this.host = null;
  }

  dispose() {
    this.detach();
    this.unbind();
    for (const { id } of [...this.stack]) this.remove(id);
    this.renderer.dispose();
  }

  // Events

  on<K extends keyof EngineEvents>(event: K, run: Listener<K>): () => void {
    const set = this.listeners.get(event) ?? new Set();
    this.listeners.set(event, set);
    set.add(run as Listener<never>);
    return () => set.delete(run as Listener<never>);
  }

  private emit<K extends keyof EngineEvents>(event: K, value: EngineEvents[K]) {
    this.listeners.get(event)?.forEach((run) => (run as Listener<K>)(value));
  }

  // Pointer

  /** The nearest thing under a pixel. Layers added later lie on top and win a tie. */
  pick([px, py]: XY): Hit | null {
    let best: Hit | null = null;
    for (let i = this.stack.length - 1; i >= 0; i--) {
      const layer = this.stack[i]!;
      const hit = layer.pick && this.frame.shown(layer.id) > 0.5 ? layer.pick(px, py, this.frame) : null;
      if (hit && (!best || hit.distance < best.distance)) best = hit;
    }
    return best;
  }

  /** Facts about a thing on the map, for the tooltip. */
  card(hit: Hit): Card | null {
    return this.get(hit.layer)?.card?.(hit) ?? null;
  }

  /** Every asset in view, largest first. */
  list(): Listed[] {
    const seen = this.stack.filter((l) => l.list && this.frame.shown(l.id) > 0.5);
    return seen.flatMap((l) => [...l.list!(this.frame)]).sort((a, b) => b.weight - a.weight);
  }

  hoverAt(at: XY | null) {
    this.pointer = at;
    this.invalidate();
  }

  clickAt(at: XY) {
    this.emit("click", this.pick(at));
  }

  private updateHover() {
    const hit = this.pointer && !this.frame.moving ? this.pick(this.pointer) : null;
    if (hit?.id === this.hovered?.id && hit?.layer === this.hovered?.layer) return;
    this.hovered = hit;
    this.canvas.style.cursor = hit && hit.kind !== "region" ? "pointer" : "";
    this.emit("hover", hit);
  }

  // Drawing

  /** Ask for one new picture. Cheap to call many times. */
  invalidate() {
    if (!this.host || this.raf) return;
    clearTimeout(this.timer);
    this.timer = 0;
    this.raf = requestAnimationFrame(this.tick);
  }

  private resize() {
    if (!this.host) return;
    const { clientWidth: width, clientHeight: height } = this.host;
    if (!width || !height) return;
    const ratio = Math.min(devicePixelRatio, 1.5) * { high: 1, medium: 0.85, low: 0.7 }[this.quality];
    this.renderer.setPixelRatio(ratio);
    this.renderer.setSize(width, height, false);
    this.renderer.getDrawingBufferSize(shared.uCanvas.value);
    this.labels?.resize(width, height, Math.min(devicePixelRatio, 2));
    this.camera.resize(width, height);
    this.invalidate();
  }

  private readonly frame: Frame = {
    time: 0, dt: 0, view: this.camera.view, camera: this.camera, scale: 1, bounds: [0, 0, 0, 0], detail: 0, mode: "hex", mix: this.mix,
    quality: "high", animate: true, moving: false,
    shown: (id) => {
      const info = LAYERS[id as LayerId];
      if (!info) return 1;
      if (!(this.switches.get(id) ?? info.on)) return 0;
      let sum = 0;
      for (const m of MAP_MODES) sum += this.mix[m] * info.modes[m];
      return sum < 0.004 ? 0 : sum;
    },
  };

  private readonly tick = (now: number) => {
    this.raf = 0;
    if (!this.host) return;
    const began = performance.now();
    const gap = now - this.last, dt = Math.min(gap / 1000, 0.1);
    this.last = now;

    const moving = this.camera.step(dt, now);
    const mixing = this.easeMode(dt), sizing = this.easeDetail(dt);
    if (moving) this.watchSpeed(gap);
    shared.uRelief.value = this.mix.hex + this.mix.fundamentals;
    const lifting = this.camera.lift(this.ground ? heightAround(this.ground, this.camera.view, this.detail) * shared.uRelief.value : 0, this.isReady ? dt : 1);

    const animate = this.playing && !this.reducedMotion && this.frozen === null;
    if (animate) this.time += dt;
    const { frame, camera } = this;
    this.aim();
    Object.assign(frame, { time: this.frozen ?? this.time, dt, quality: this.quality, animate, moving });
    shared.uTime.value = frame.time;
    shared.uScale.value = frame.scale;
    shared.uDetail.value = this.detail;
    shared.uFocus.value.set(camera.view.x, camera.view.y);
    shared.uReach.value = Math.hypot(camera.width, camera.height) / camera.view.scale;

    let ambient = false;
    for (const layer of this.stack) {
      const visible = frame.shown(layer.id) > 0;
      if (layer.object) layer.object.visible = visible;
      if ((visible || layer.isNeeded?.(frame)) && layer.update(frame)) ambient = true;
    }
    this.renderer.info.reset();
    this.renderer.render(this.scene, camera.three);
    if (this.labels?.draw(frame, this.stack)) ambient = true;
    this.updateHover();

    const { render } = this.renderer.info;
    Object.assign(this.stats, { frames: this.stats.frames + 1, milliseconds: performance.now() - began, triangles: render.triangles, calls: render.calls });
    this.announce();

    if (moving || lifting || mixing || sizing) this.invalidate();
    else if (ambient && animate) this.timer = window.setTimeout(() => { this.timer = 0; this.invalidate(); }, Math.max(AMBIENT_MS - (performance.now() - now), 4));
  };

  private easeMode(dt: number) {
    const step = dt / MODE_SECONDS;
    let busy = false;
    for (const m of MAP_MODES) {
      const goal = m === this.mode ? 1 : 0, gap = goal - this.mix[m];
      if (gap === 0) continue;
      this.mix[m] = Math.abs(gap) <= step ? goal : this.mix[m] + Math.sign(gap) * step;
      busy = true;
    }
    return busy;
  }

  private easeDetail(dt: number) {
    const { scale } = this.camera.view;
    this.wantsDetail = !this.isCoarse && (this.wantsDetail ? scale > DETAIL_OFF : scale > DETAIL_ON);
    const goal = this.wantsDetail ? 1 : 0, gap = goal - this.detail, step = dt / DETAIL_SECONDS;
    if (gap === 0) return false;
    this.detail = Math.abs(gap) <= step ? goal : this.detail + Math.sign(gap) * step;
    return true;
  }

  /** Lower the picture quality when the graphics chip cannot keep up while the map moves. */
  private watchSpeed(gap: number) {
    if (gap > 200) return;
    this.slow = Math.max(0, this.slow + (gap > SLOW_FRAME_MS ? 1 : -0.5));
    if (this.slow < 24) return;
    this.slow = 0;
    if (this.quality === "low") return this.emit("slow", undefined);
    this.quality = this.quality === "high" ? "medium" : "low";
    this.resize();
  }

  private announce() {
    const { x, y, scale, bearing, pitch } = this.camera.view;
    const key = [x.toFixed(1), y.toFixed(1), scale.toPrecision(4), bearing.toFixed(1), pitch.toFixed(1)].join();
    if (key === this.announced) return;
    this.announced = key;
    this.emit("view", { x, y, scale, bearing, pitch });
  }

  /** Call once the first full picture is ready. */
  ready() {
    this.isReady = true;
    this.emit("ready", undefined);
  }
}
