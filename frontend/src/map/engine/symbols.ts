import {
  BufferAttribute, Color, CustomBlending, DynamicDrawUsage, InstancedBufferGeometry, InstancedInterleavedBuffer, InterleavedBufferAttribute, Mesh, OneFactor,
  OneMinusSrcAlphaFactor, ShaderMaterial, Vector2,
} from "three";
import { appear } from "./detail";
import { SHADING, shared } from "./shading";
import type { Frame, Ground } from "./types";

/**
 * Small flat marks with a size in pixels, for the flat modes: circles for refineries, squares for terminals and so on.
 *
 *   const marks = new Symbols(sites.length);
 *   layer.object.add(marks.object);
 *   marks.set(0, { shape: "square", x, y, ground: world.ground(x, y), size: 9, fill: "#8d98a1" });
 *   // Then, in the layer's update. Miniatures take the other share: frame.shown("terminals") * frame.mix.hex.
 *   return marks.update(frame, frame.shown("terminals") * (1 - frame.mix.hex));
 *
 * Call `set` only when something changes: `marks.set(0, { highlight: 1 })` keeps everything else as it was. A higher
 * number is drawn on top, so give the largest marks the lowest numbers.
 */
export type SymbolShape = "disc" | "ring" | "square" | "diamond" | "triangle" | "dock" | "bar" | "hull" | "storm" | "cross";
const SHAPES: readonly SymbolShape[] = ["disc", "ring", "square", "diamond", "triangle", "dock", "bar", "hull", "storm", "cross"];

export interface MapSymbol {
  shape: SymbolShape;
  /** Real position on the map plane, in km. */
  x: number;
  y: number;
  ground: Ground;
  /**
   * Pixels: the width of a disc. A square, diamond or triangle of the same size covers the same area, so equal sizes look
   * equally heavy. For a bar and a dock it is the height, for a hull its length: a ship from above, with its bow up.
   */
  size: number;
  /** Colour inside. A ring has none; a dock mark and a cross are drawn in it. Null leaves the inside empty. */
  fill: string | null;
  /** 0 to 1, for the inside only. */
  fillOpacity: number;
  /** Line along the edge, inside the size. Null draws none. */
  outline: string | null;
  /** Width of that line in pixels, also of the strokes of a dock mark and a cross. */
  width: number;
  /** 0 to 1, for the whole mark. */
  opacity: number;
  /** Share of the outline that stays open, 0 to 1. The closed part runs clockwise from the top. */
  gap: number;
  /** Pixels away from the position: right and up. */
  shift: readonly [number, number];
  /** Radians on screen, anticlockwise. */
  turn: number;
  /** Width against height, for a bar and a hull. For a storm, its eye against its disc. */
  stretch: number;
  /** Scales in pixels per km at which the mark grows and shrinks away, as in `detail.ts`. */
  from: number;
  to: number;
  /** Height in km at which it lies in Fundamentals, where regions rise as plates. Null keeps it on the ground. */
  plate: number | null;
  /** Thin bright ring: 1 selected, about 0.6 hovered. */
  highlight: number;
  /** Red ring that spreads once every two seconds, for an outage in a scenario. */
  alarm: number;
  /** Share of the height that is filled, 0 to 1, from the bottom. The rest shows a faint fill. */
  level: number;
  /** Height of a small mark across, 0 to 1, for example an average. Null draws none. */
  tick: number | null;
}

export interface SymbolHit { index: number; /** Pixels from the edge of the mark; 0 on it. */ distance: number }

/** Numbers for each mark, in cells of four. */
const CELLS = ["aAt", "aForm", "aFill", "aLine", "aPose", "aRule", "aState"] as const, STRIDE = CELLS.length * 4;
const AT = 0, FORM = 4, FILL = 8, LINE = 12, POSE = 16, RULE = 20, STATE = 24;
const NONE = -1, NEVER = 1e9;
/** The selection ring lies this far outside the mark, in pixels, and is this wide. */
const RING_GAP = 2.5, RING_WIDTH = 1.5;
/** A mark is never harder to hit than a circle of this radius in pixels. */
const FINGER = 6;

const VERTEX = /* glsl */ `
${SHADING}
attribute vec2 corner;
attribute vec4 aAt;     // x, y, ground at both levels
attribute vec4 aForm;   // shape, size, width of the outline, gap
attribute vec4 aFill, aLine;
attribute vec4 aPose;   // shift right and up, turn, stretch
attribute vec4 aRule;   // from, to, plate, opacity
attribute vec4 aState;  // highlight, alarm, level, tick
uniform vec2 uCss;
uniform float uShown, uPlates, uGrow, uMoving, uCasing;

varying vec2 vAt, vWorld;
flat varying vec4 vForm, vFill, vLine, vState;
flat varying vec4 vMore; // radius, beat of the alarm, pixels of the canvas for one CSS pixel, stretch
flat varying float vAlpha;

/** The same rule as \`appear()\` in detail.ts. */
float appear(float from) { float t = clamp(log(uScale / (from * 0.87)) / log(1.32), 0.0, 1.0); return t * t * (3.0 - 2.0 * t); }

void main() {
  float grow = 1.0;
  if (aRule.x > 0.0) grow *= appear(aRule.x);
  if (aRule.y < 1e8) grow *= 1.0 - appear(aRule.y);
  vAlpha = aRule.w * uShown * min(grow * 1.6, 1.0);
  vAt = vWorld = vec2(0.0);
  vForm = aForm; vFill = aFill; vLine = aLine; vState = aState; vMore = vec4(0.0);
  gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
  if (vAlpha < 0.004) return;

  float ground = mix(aAt.z, aAt.w, uDetail);
  if (aRule.z >= 0.0) ground = mix(ground, aRule.z, uPlates);
  vec4 eye = viewMatrix * vec4(aAt.xy, ground * uRelief, 1.0);
  float radius = 0.5 * aForm.y * uGrow * (0.35 + 0.65 * grow), perKm = projectionMatrix[1][1] * uCss.y * 0.5 / -eye.z;
  float beat = uMoving > 0.5 ? fract(uTime * 0.5 + hash2(aAt.xy) * 0.3) : 0.32;
  vMore = vec4(radius, beat, uCanvas.x / uCss.x, aPose.w);

  // Room for the widest thing round the mark. A triangle reaches farther than a disc of the same area.
  float reach = radius * 1.56 + 1.5 + max(uCasing, max(sign(aState.x) * ${(RING_GAP + RING_WIDTH + 1).toFixed(1)}, sign(aState.y) * 19.0));
  vAt = corner * reach;
  float s = sin(aPose.z), c = cos(aPose.z);
  vec2 away = aPose.xy + mat2(c, s, -s, c) * vAt;
  vWorld = aAt.xy;
  gl_Position = projectionMatrix * eye;
  // The mark faces the reader. Its depth moves towards the reader by its own size, so the ground it stands on never cuts it.
  float near = eye.z + (radius + 4.0) / perKm;
  gl_Position.z = (projectionMatrix[2][2] * near + projectionMatrix[3][2]) / -near * gl_Position.w;
  gl_Position.xy += away / (0.5 * uCss) * gl_Position.w;
}`;

const FRAGMENT = /* glsl */ `
${SHADING}
uniform vec3 uDark, uRing, uAlarm;
uniform float uCasing;
varying vec2 vAt, vWorld;
flat varying vec4 vForm, vFill, vLine, vState, vMore;
flat varying float vAlpha;

float segment(vec2 p, vec2 a, vec2 b) { vec2 q = p - a, d = b - a; return length(q - d * clamp(dot(q, d) / dot(d, d), 0.0, 1.0)); }

/** Distance in pixels from the edge of a shape: below 0 is inside. Corners stay sharp. */
float edge(int shape, vec2 p, float r) {
  if (shape == 2) return max(abs(p.x), abs(p.y)) - 0.8862 * r;
  if (shape == 3) return (abs(p.x) + abs(p.y)) * 0.7071 - 0.8862 * r;
  if (shape == 4) return max(abs(p.x) * 0.8660 + p.y * 0.5, -p.y) - 0.7776 * r;
  if (shape == 6) return max(abs(p.x) - r * vMore.w, abs(p.y) - r);
  if (shape == 7) { // Straight sides, a flat stern, and a bow that comes to a point.
    float t = clamp((p.y / r + 0.1) / 1.1, 0.0, 1.0), slope = 1.82 * vMore.w * t;
    return max((abs(p.x) - r * vMore.w * (1.0 - t * t)) / sqrt(1.0 + slope * slope), abs(p.y) - r);
  }
  if (shape == 8) { // The mark of weather charts: a disc with an eye and two arms, turning anticlockwise as storms do north of the equator.
    vec2 q = (p.y < 0.0 ? -p : p) / r; // Both halves are alike.
    float far = length(q), t = (3.1415927 - atan(q.y, q.x)) / 2.75;
    float arm = t > 1.0 ? length(q - vec2(0.9243, 0.3817)) : max(mix(0.26, 1.0, t * t) - far, far - mix(0.56, 1.0, t));
    return max(min(far - 0.56, arm), 0.56 * vMore.w - far) * r;
  }
  return length(p) - r;
}

/** A mooring mark: ring, stem, cross piece and arms. Distance from the middle of its strokes. */
float dock(vec2 p, float r) {
  vec2 q = p / r;
  float d = abs(length(q - vec2(0.0, 0.70)) - 0.21);
  d = min(d, segment(q, vec2(0.0, 0.49), vec2(0.0, -0.84)));
  d = min(d, segment(q, vec2(-0.36, 0.24), vec2(0.36, 0.24)));
  vec2 a = q - vec2(0.0, -0.10);
  float arc = a.y < -0.10 ? abs(length(a) - 0.74) : min(length(a - vec2(0.733, -0.10)), length(a - vec2(-0.733, -0.10)));
  return min(d, arc) * r;
}

void main() {
  int shape = int(vForm.x + 0.5);
  float r = vMore.x, sharp = vMore.z, wide = vForm.z;
  vec4 ink = vec4(0.0); // Colour times cover, and cover.
  float d;
  if (shape == 5 || shape == 9) {
    d = (shape == 5 ? dock(vAt, r - 0.5 * wide) : segment(abs(vAt), vec2(0.0), vec2(0.7071 * (r - 0.5 * wide)))) - 0.5 * wide;
    float on = clamp(0.5 - d * sharp, 0.0, 1.0) * vFill.a;
    ink = vec4(vFill.rgb, 1.0) * on;
  } else {
    d = edge(shape, vAt, r);
    float inside = clamp(0.5 - d * sharp, 0.0, 1.0), up = vAt.y / r * 0.5 + 0.5, one = 0.5 / (r * sharp);
    float full = vState.z >= 1.0 ? 1.0 : mix(0.22, 1.0, smoothstep(one, -one, up - vState.z));
    ink = vec4(vFill.rgb, 1.0) * inside * vFill.a * full;
    if (vState.w >= 0.0) ink = mix(ink, vec4(vLine.rgb, 1.0), inside * clamp(1.25 - abs(up - vState.w) * 2.0 * r * sharp, 0.0, 1.0));
    float line = clamp(0.5 - (abs(d + 0.5 * wide) - 0.5 * wide) * sharp, 0.0, 1.0) * vLine.a;
    if (vForm.w > 0.002) {
      float share = fract(atan(vAt.x, vAt.y) / 6.2831853), round_ = 6.2831853 * r;
      float open = min((share - (1.0 - vForm.w)) * round_, (1.0 - share) * round_);
      line *= clamp(0.5 - open * sharp, 0.0, 1.0);
    }
    ink = ink * (1.0 - line) + vec4(vLine.rgb, 1.0) * line;
  }

  // A soft dark edge lifts the mark off busy ground.
  if (uCasing > 0.0) ink += vec4(uDark, 1.0) * (1.0 - ink.a) * 0.62 * (1.0 - smoothstep(0.0, uCasing, max(d, 0.0))) * max(vFill.a, vLine.a) * step(-1.0, d);
  if (shape == 5 || shape > 7) d = length(vAt) - r; // A ring round a dock, a storm or a cross is a circle, not a second set of strokes.
  if (vState.x > 0.0) {
    float ring = clamp(0.5 - (abs(d - ${(RING_GAP + RING_WIDTH / 2).toFixed(2)}) - ${(RING_WIDTH / 2).toFixed(2)}) * sharp, 0.0, 1.0) * vState.x;
    ink = ink * (1.0 - ring) + vec4(uRing, 1.0) * ring;
  }
  if (vState.y > 0.0) {
    float at = 2.0 + 15.0 * (1.0 - pow(1.0 - vMore.y, 2.2)), ring = clamp(1.0 - abs(d - at) / 1.6 * min(sharp, 1.5), 0.0, 1.0) * (1.0 - vMore.y) * vState.y;
    ink = ink * (1.0 - ring) + vec4(uAlarm, 1.0) * ring;
  }
  if (ink.a * vAlpha < 0.004) discard;
  vec3 color = ink.rgb / max(ink.a, 1e-4);
  color = mix(color, haze(color, vWorld), uRelief);
  gl_FragColor = linearToOutputTexel(vec4(color, 1.0));
  gl_FragColor = vec4(gl_FragColor.rgb, 1.0) * ink.a * vAlpha;
}`;

const quad = { corner: new BufferAttribute(new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), 2), index: new BufferAttribute(new Uint16Array([0, 1, 2, 0, 2, 3]), 1) };
const tint = new Color();

export class Symbols {
  /** Add this to the layer's object. */
  readonly object: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  private readonly data: Float32Array;
  private readonly buffer: InstancedInterleavedBuffer;
  private used = 0;
  private hasAlarm = false;
  private strength = 0;
  private grow = 1;
  /** First and last mark that changed since the last picture. */
  private stale: [number, number] | null = null;

  /** `casing` is the width of the soft dark edge in pixels; `order` is the place among other things in the same layer. */
  constructor(readonly capacity: number, { casing = 2, order = 0 }: { casing?: number; order?: number } = {}) {
    this.data = new Float32Array(Math.max(capacity, 1) * STRIDE);
    this.buffer = new InstancedInterleavedBuffer(this.data, STRIDE, 1);
    this.buffer.setUsage(DynamicDrawUsage);
    const geometry = new InstancedBufferGeometry();
    geometry.setAttribute("corner", quad.corner);
    geometry.setIndex(quad.index);
    CELLS.forEach((name, i) => geometry.setAttribute(name, new InterleavedBufferAttribute(this.buffer, 4, i * 4)));
    geometry.instanceCount = 0;
    const material = new ShaderMaterial({
      uniforms: {
        ...shared, uCss: { value: new Vector2(1, 1) }, uShown: { value: 1 }, uPlates: { value: 0 }, uGrow: { value: 1 }, uMoving: { value: 0 },
        uCasing: { value: casing }, uDark: { value: new Color("#05080b") }, uRing: { value: new Color("#e8eef2") }, uAlarm: { value: new Color("#e5484d") },
      },
      vertexShader: VERTEX, fragmentShader: FRAGMENT, transparent: true, depthWrite: false,
      blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor,
    });
    this.object = new Mesh(geometry, material);
    this.object.frustumCulled = false;
    this.object.renderOrder = order;
    this.object.visible = false;
  }

  /** Marks in use. Lower it to drop the last ones. */
  get count() { return this.used; }
  set count(n: number) {
    this.used = Math.min(n, this.used);
    this.stale ??= [0, 0];
  }

  set(index: number, change: Partial<MapSymbol>): this {
    if (index < 0 || index >= this.capacity) throw new Error(`Mark ${index} is outside this set of ${this.capacity}.`);
    const { data } = this, at = index * STRIDE;
    if (index >= this.used) {
      if (change.x === undefined || change.y === undefined || !change.size || !change.shape) throw new Error(`Mark ${index} needs shape, x, y and size first.`);
      data.fill(0, this.used * STRIDE, at + STRIDE);
      this.used = index + 1;
      data[at + FORM + 2] = change.shape === "dock" || change.shape === "ring" || change.shape === "cross" ? 1.6 : 1;
      data[at + FILL + 3] = data[at + RULE + 3] = data[at + STATE + 2] = 1;
      data[at + POSE + 3] = 0.34;
      data[at + RULE + 1] = NEVER;
      data[at + RULE + 2] = data[at + STATE + 3] = NONE;
    }
    const put = (offset: number, value: number | null | undefined) => { if (value !== undefined) data[at + offset] = value ?? NONE; };
    const paint = (offset: number, color: string | null | undefined) => {
      if (color === undefined) return;
      if (color === null) { data[at + offset + 3] = 0; return; }
      const { r, g, b } = tint.set(color);
      data[at + offset] = r; data[at + offset + 1] = g; data[at + offset + 2] = b;
      if (data[at + offset + 3] === 0) data[at + offset + 3] = 1;
    };
    put(AT, change.x);
    put(AT + 1, change.y);
    if (change.ground) { data[at + AT + 2] = change.ground.z0; data[at + AT + 3] = change.ground.z1; }
    if (change.shape) data[at + FORM] = SHAPES.indexOf(change.shape);
    put(FORM + 1, change.size);
    put(FORM + 2, change.width);
    put(FORM + 3, change.gap);
    paint(FILL, change.shape === "ring" ? null : change.fill);
    put(FILL + 3, change.fillOpacity);
    paint(LINE, change.outline);
    if (change.shift) data.set(change.shift, at + POSE);
    put(POSE + 2, change.turn);
    put(POSE + 3, change.stretch);
    put(RULE, change.from);
    put(RULE + 1, change.to);
    put(RULE + 2, change.plate);
    put(RULE + 3, change.opacity);
    put(STATE, change.highlight);
    put(STATE + 1, change.alarm);
    put(STATE + 2, change.level);
    put(STATE + 3, change.tick);
    this.stale = this.stale ? [Math.min(this.stale[0], index), Math.max(this.stale[1], index)] : [index, index];
    return this;
  }

  /**
   * Call before each picture. `shown` fades the whole set; `grow` multiplies every size, for marks that grow a little as
   * the reader zooms in. Returns true while a mark in the set moves.
   */
  update(frame: Frame, shown = 1, grow = 1): boolean {
    this.strength = shown;
    this.grow = grow;
    const { object } = this, { uniforms } = object.material;
    object.visible = shown > 0.004 && this.used > 0;
    if (!object.visible) return false;
    uniforms.uCss!.value.set(frame.camera.width, frame.camera.height);
    uniforms.uShown!.value = shown;
    uniforms.uGrow!.value = grow;
    uniforms.uMoving!.value = frame.animate ? 1 : 0;
    uniforms.uPlates!.value = frame.mix.fundamentals / Math.max(frame.mix.hex + frame.mix.fundamentals, 1e-6);
    if (this.stale) {
      const [from, to] = this.stale;
      this.stale = null;
      this.hasAlarm = false;
      for (let i = 0; i < this.used; i++) if (this.data[i * STRIDE + STATE + 1]! > 0) this.hasAlarm = true;
      object.geometry.instanceCount = this.used;
      this.buffer.addUpdateRange(from * STRIDE, (to - from + 1) * STRIDE);
      this.buffer.needsUpdate = true;
    }
    return this.hasAlarm && frame.animate;
  }

  /** The mark under a pixel, or the nearest one within `reach` pixels of its edge. A small mark wins from a large one behind it. */
  pick(px: number, py: number, frame: Frame, reach = 3): SymbolHit | null {
    if (this.strength < 0.3) return null;
    const { data } = this, { camera, scale, detail } = frame, relief = shared.uRelief.value;
    const plates = frame.mix.fundamentals / Math.max(frame.mix.hex + frame.mix.fundamentals, 1e-6);
    let best: SymbolHit | null = null, least = Infinity;
    for (let i = 0; i < this.used; i++) {
      const at = i * STRIDE, from = data[at + RULE]!, to = data[at + RULE + 1]!;
      if (data[at + RULE + 3]! < 0.05 || (from > 0 && appear(scale, from) < 0.4) || (to < 1e8 && appear(scale, to) > 0.6)) continue;
      const own = data[at + AT + 2]! + (data[at + AT + 3]! - data[at + AT + 2]!) * detail, plate = data[at + RULE + 2]!;
      const spot = camera.screenOf(data[at + AT]!, data[at + AT + 1]!, (plate >= 0 ? own + (plate - own) * plates : own) * relief);
      if (spot.depth <= 0) continue;
      const radius = Math.max((data[at + FORM + 1]! * this.grow) / 2, FINGER);
      const distance = Math.max(0, Math.hypot(px - spot.x - data[at + POSE]!, py - spot.y + data[at + POSE + 1]!) - radius);
      // Several marks can lie under the pointer. The smallest is the hardest to reach any other way, so it wins.
      const rank = distance * 1000 + radius;
      if (distance > reach || rank > least) continue;
      least = rank;
      best = { index: i, distance };
    }
    return best;
  }

  dispose() {
    const { geometry, material } = this.object;
    // Every set draws with the same corners. Let go of them first, or three.js deletes them for all other marks too.
    geometry.deleteAttribute("corner");
    geometry.setIndex(null);
    geometry.dispose();
    material.dispose();
  }
}
