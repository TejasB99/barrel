import {
  BufferAttribute, Color, CustomBlending, DynamicDrawUsage, InstancedBufferAttribute, InstancedBufferGeometry, MathUtils, Mesh, OneFactor, OneMinusSrcAlphaFactor, ShaderMaterial,
  SrcAlphaFactor, Vector2, ZeroFactor, DoubleSide,
} from "three";
import { SHADING, shared } from "../engine/shading";
import type { Frame, Ground } from "../engine/types";
import { ALARM, GLOW } from "../palette";
import { TANK } from "./model";

/**
 * What is inside the cut-away tanks: the far wall, the liquid, the glass in front, and the marks on the glass. One draw
 * call covers all tanks. A tank without data is drawn as a dashed outline by the same call. From straight above the glass
 * is out of sight, and the roof on the liquid shows the same level as a dial.
 */
export interface Content {
  x: number;
  y: number;
  ground: Ground;
  /** Height of the liquid in the ten-year range, 0 to 1. Null: no data, so only a dashed outline is drawn. */
  level: number | null;
  /** The five-year average on the same scale. The mark stops at the end of the range. Null draws none. */
  average: number | null;
  /** In a scenario: the level without it. The liquid then takes the style of an estimate. Null outside scenarios. */
  baseline: number | null;
  /** 1 when the reader points at the tank or has selected it. */
  highlight: number;
  /** 0 hidden in the ground, 1 at full height. */
  grow: number;
}

const PART = { wall: 0, surface: 1, glass: 2, pointer: 3, outline: 4 } as const;
/** Radius of the glass. It lies between the inside and the outside of the wall. */
const GLASS = (TANK.inner + TANK.outer) / 2;
/** The dial on the roof: its inner and outer edge as shares of the roof, and the angle from the lowest to the highest week. It begins at the lower left. */
const DIAL = { from: 0.62, to: 0.9, sweep: 1.5 * Math.PI };
/** How far the dial on the roof has taken over from the glass, 0 to 1. It begins below a tilt of 24 degrees and is complete at 11. */
export const fromAbove = (pitch: number) => MathUtils.smoothstep(-pitch, -24, -11);

const VERTEX = /* glsl */ `
${SHADING}
attribute vec4 point;   // angle from the front, radius, height, part
attribute vec4 ahead;   // the next point of a line, and the side of the line
attribute float run;    // length along a line, in radii of the base
attribute vec4 aAt;     // x, y, ground at both levels
attribute vec4 aLevel;  // level, average, baseline; below -9 there is none
attribute vec2 aLook;   // growth, highlight
uniform float uKm, uRatio;
uniform vec2 uFacing;

varying vec3 vWorld;
varying vec4 vAt;       // angle from the front, radius, height, height in the range
varying vec2 vPlan;     // the same place on the ground plan: right, and away from the reader
varying float vRun;
flat varying vec4 vLevel;
flat varying vec3 vLook; // part, highlight, height of the surface

const float EMPTY = ${TANK.empty.toFixed(3)}, FULL = ${TANK.full.toFixed(3)};

vec3 spot(vec3 p) {
  vec2 q = mat2(uFacing.x, uFacing.y, -uFacing.y, uFacing.x) * vec2(sin(p.x), -cos(p.x)) * p.y;
  return vec3(aAt.xy + q * uKm, mix(aAt.z, aAt.w, uDetail) * uRelief + p.z * uKm * aLook.x);
}

void main() {
  int part = int(point.w + 0.5);
  bool isBlank = aLevel.x < -9.0;
  float level = clamp(aLevel.x, 0.0, 1.0), surface = mix(EMPTY, FULL, level);
  vec3 p = point.xyz;
  if (part == ${PART.surface}) p.z = surface;
  if (part == ${PART.pointer}) p.z += mix(EMPTY, FULL, clamp(aLevel.y, 0.0, 1.0));
  vWorld = spot(p);
  vAt = vec4(p, (p.z - EMPTY) / (FULL - EMPTY));
  vPlan = vec2(sin(p.x), -cos(p.x)) * p.y;
  vRun = run * uKm * uScale;
  vLevel = vec4(level, aLevel.yz, aLook.x);
  vLook = vec3(float(part), aLook.y, surface);
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
  if (part == ${PART.outline}) {
    vec4 next = projectionMatrix * viewMatrix * vec4(spot(ahead.xyz), 1.0);
    vec2 way = normalize((next.xy / next.w - gl_Position.xy / gl_Position.w) * uCanvas + 1e-5);
    gl_Position.xy += vec2(-way.y, way.x) * ahead.w * 1.15 * uRatio * 2.0 / uCanvas * gl_Position.w;
    vAt.x = ahead.w;
  }
  bool isLine = part == ${PART.outline};
  if (aLook.x <= 0.004 || isBlank != isLine || (part == ${PART.pointer} && aLevel.y < -9.0)) gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
}`;

const FRAGMENT = /* glsl */ `
${SHADING}
uniform vec3 uTint, uMark, uAlarm, uSteel, uRoof, uInk, uLamp;
uniform vec2 uFacing;
uniform float uRatio, uAbove;
varying vec3 vWorld;
varying vec4 vAt;
varying vec2 vPlan;
varying float vRun;
flat varying vec4 vLevel;
flat varying vec3 vLook;

const float INNER = ${TANK.inner.toFixed(3)}, RIM = ${TANK.rim.toFixed(3)}, OPEN = ${TANK.open.toFixed(3)}, TALL = ${(TANK.full - TANK.empty).toFixed(3)};

/** Sunlight that comes over the rim to a point inside the tank, 0 to 1. \`p\` is on the ground plan, in radii of the tank. */
float sunOver(vec2 p, float z) {
  vec2 s = normalize(uSun.xy);
  float b = dot(p, s), way = (-b + sqrt(max(b * b + 1.0 - dot(p, p), 0.0))) * INNER, high = way * uSun.z / length(uSun.xy);
  return smoothstep(-0.03, 0.07, high - (RIM - z));
}

/** A line across the glass at a height in the range, \`wide\` pixels thick. On a dense screen one of them covers several dots, \`uRatio\` each way. */
float mark(float at, float wide) { return clamp(wide * 0.5 * uRatio + 0.5 - abs(vAt.w - at) / max(fwidth(vAt.w), 1e-5), 0.0, 1.0); }

/** The level, the average and a scenario as an arc round the roof, over its own colour. \`r\` is the distance from the middle, 0 to 1, and \`px\` one dot of the screen on that scale. */
vec3 dial(vec3 roof, float r, float px) {
  float t = atan(vPlan.x, vPlan.y) / ${DIAL.sweep.toFixed(4)} + 0.5, arc = px / (max(r, 0.2) * ${DIAL.sweep.toFixed(4)});
  float ring = smoothstep(-px, px, r - ${DIAL.from.toFixed(2)}) * smoothstep(-px, px, ${DIAL.to.toFixed(2)} - r) * smoothstep(-arc, arc, t) * smoothstep(-arc, arc, 1.0 - t);
  float isScenario = step(-9.0, vLevel.z), wet = clamp((vLevel.x - t) / arc + 0.5, 0.0, 1.0), slant = fract((t * ${DIAL.sweep.toFixed(4)} + r) * 6.0);
  vec3 color = mix(roof, vec3(0.012, 0.016, 0.020), ring * 0.9);
  color = mix(color, uTint * (isScenario > 0.5 ? 0.3 + 0.4 * smoothstep(0.45, 0.55, slant) : 0.62), ring * wet);
  float at = isScenario > 0.5 ? vLevel.z : clamp(vLevel.y, 0.0, 1.0), isMarked = step(-9.0, at) * step(${(DIAL.from - 0.05).toFixed(2)}, r) * step(r, ${(DIAL.to + 0.05).toFixed(2)});
  if (isScenario > 0.5) {
    float inside = step(min(vLevel.x, at), t) * step(t, max(vLevel.x, at));
    color = mix(color, mix(uMark * 0.6, uAlarm, step(vLevel.x, at)) * 0.8, ring * inside * smoothstep(0.45, 0.55, fract((t * ${DIAL.sweep.toFixed(4)} - r) * 9.0)) * 0.6);
    isMarked *= step(0.045, abs(r - ${((DIAL.from + DIAL.to) / 2).toFixed(2)})); // The level without the scenario is a dashed line here too.
  } else if (vLevel.y < -9.0) isMarked = 0.0;
  float gap = abs(t - at) / arc;
  color = mix(color, vec3(0.004, 0.006, 0.008), isMarked * clamp(2.1 * uRatio + 0.5 - gap, 0.0, 1.0) * 0.7);
  return mix(color, uMark, isMarked * clamp(uRatio + 0.5 - gap, 0.0, 1.0));
}

void main() {
  int part = int(vLook.x + 0.5);
  vec2 plan = mat2(uFacing.x, uFacing.y, -uFacing.y, uFacing.x) * vPlan / max(length(vPlan), 1e-4); // Outward on the ground plan.
  vec3 eye = normalize(cameraPosition - vWorld), color;
  float alpha = 1.0, level = vLevel.x, isScenario = step(-9.0, vLevel.z);

  if (part == ${PART.wall}) {
    vec3 n = vec3(-plan, 0.0);
    float z = vAt.z, deep = (RIM - z) / INNER, over = max(z - vLook.z, 0.0);
    color = shade(uSteel, n, 1.0 / (1.0 + 0.55 * deep), sunOver(plan * 0.985, z));
    // The product lights the wall just above it, and a fine line marks each quarter of the range.
    color += uTint * 0.16 * exp(-over * 7.0);
    float quarter = abs(fract(vAt.w * 4.0 + 0.5) - 0.5) / max(fwidth(vAt.w * 4.0), 1e-5) / uRatio;
    color += uInk * 0.055 * clamp(1.0 - quarter, 0.0, 1.0) * step(0.02, vAt.w) * step(vAt.w, 1.01);
  } else if (part == ${PART.surface}) {
    // A steel roof floats on the liquid, as in most real tanks. So the only colour is the column of product behind the glass.
    float r = length(vPlan) / INNER, deep = (RIM - vAt.z) / INNER, px = max(length(fwidth(vPlan)) / INNER, 1e-5) * 0.7, turn = atan(vPlan.y, vPlan.x) / 6.2831853;
    // Its outer ring holds air, and ribs run from there to the drain in the middle.
    float spoke = abs(fract(turn * 12.0) - 0.5) / 12.0 * 6.2831853 * r / px, ring = r - 0.76;
    float tone = mix(0.66, 1.0, smoothstep(-px, px, ring));
    tone *= 1.0 - 0.30 * clamp(0.8 * uRatio + 0.5 - spoke, 0.0, 1.0) * step(0.14, r);
    tone *= 1.0 - 0.42 * clamp(uRatio + 0.5 - abs(ring) / px, 0.0, 1.0);
    tone *= mix(1.0, 1.5, smoothstep(0.12 + px, 0.12 - px, r));
    tone *= mix(1.0, 0.16, smoothstep(0.94 - px, 0.94 + px, r));
    color = shade(uRoof * tone, vec3(0.0, 0.0, 1.0), 1.0 / (1.0 + 0.30 * deep), sunOver(plan * r, vAt.z));
    // A pool of warm light from the lamp on the rim, behind on the right.
    vec2 lamp = vPlan - vec2(0.30);
    color += uLamp * tone * 0.11 * exp(-dot(lamp, lamp) * 9.0) / (1.0 + 0.5 * deep * deep);
    color += uTint * 0.5 * smoothstep(0.972, 0.99, r); // The product shows at the seal.
    if (uAbove > 0.0) color = mix(color, dial(color, r, px), uAbove);
  } else if (part == ${PART.glass}) {
    float t = vAt.w, side = vAt.x / OPEN, below = (level - t) * TALL;
    vec3 n = vec3(plan, 0.0);
    // Soft light of the evening sky in the glass, stronger towards the left edge.
    float shine = smoothstep(0.16, 0.0, abs(side + 0.70)) * 0.8 + smoothstep(0.07, 0.0, abs(side + 0.44)) * 0.35 + smoothstep(0.10, 0.0, abs(side - 0.80)) * 0.4;
    float rimLight = pow(1.0 - max(dot(n, eye), 0.0), 3.0);
    vec3 sky = uSkyColor * 0.7 + uSunColor * 0.12;
    vec3 body = uTint * (0.12 + 0.30 * exp(-max(below, 0.0) * 1.5)) * (1.0 - 0.38 * side * side);
    float px = max(fwidth(t), 1e-5), wet = clamp((level - t) / px + 0.5, 0.0, 1.0);
    if (isScenario > 0.5) {
      // An estimate is drawn in slanted lines, never as a plain body.
      float slant = fract((vAt.x * ${GLASS.toFixed(3)} + vAt.z) * 8.0), soft = fwidth(slant) * 1.2;
      body *= 0.62 + 0.5 * smoothstep(0.5 - soft, 0.5, slant) * smoothstep(1.0, 1.0 - soft, slant);
    }
    color = mix(sky * 0.5, body, wet);
    alpha = mix(0.05 + 0.10 * rimLight, 1.0, wet);
    color += sky * shine * mix(0.55, 0.09, wet);
    alpha = max(alpha, shine * 0.2);
    // The edge of the liquid.
    float skin = mark(level, 1.6);
    color = mix(color, uTint * 0.8 + 0.06, skin);
    alpha = max(alpha, skin);

    if (isScenario > 0.5) {
      // Between the two levels: what the scenario takes away, or adds.
      float lo = min(level, vLevel.z), hi = max(level, vLevel.z), falls = step(level, vLevel.z);
      float inside = step(lo + px * 1.5 * uRatio, t) * step(t, hi - px * uRatio);
      float slant = fract((vAt.x * ${GLASS.toFixed(3)} - vAt.z) * 11.0), line = smoothstep(0.42, 0.5, slant) * smoothstep(0.92, 0.84, slant);
      vec3 ink = mix(uMark * 0.6, uAlarm, falls);
      color = mix(color, ink * 0.8, inside * line * 0.55);
      alpha = max(alpha, inside * (0.16 + line * 0.5));
      // The level without the scenario comes from the model too, so it is a fine line of long dashes.
      float dash = step(0.3, fract(side * 2.5 + 0.15)), under = mark(vLevel.z, 3.4) * dash, base = mark(vLevel.z, 1.4) * dash;
      color = mix(color, vec3(0.004, 0.006, 0.008), under * 0.55 * (1.0 - base));
      color = mix(color, uMark, base);
      alpha = max(alpha, max(under * 0.5, base));
    } else if (vLevel.y > -9.0) {
      float at = clamp(vLevel.y, 0.0, 1.0), under = mark(at, 3.6), tick = mark(at, 1.5);
      color = mix(color, vec3(0.004, 0.006, 0.008), under * 0.55 * (1.0 - tick));
      color = mix(color, uMark, tick);
      alpha = max(alpha, max(under * 0.5, tick));
    }
  } else if (part == ${PART.pointer}) {
    color = uMark * 0.92;
  } else {
    // No data: a dashed outline, and nothing that could be read as a level.
    float on = smoothstep(0.0, 0.12, fract(vRun / 9.0)) * smoothstep(0.62, 0.5, fract(vRun / 9.0));
    color = uInk;
    alpha = on * (1.0 - smoothstep(0.35, 1.0, abs(vAt.x))) * 0.85 * vLevel.w;
  }
  color *= 1.0 + 0.22 * vLook.y;
  if (alpha < 0.004) discard;
  gl_FragColor = vec4(haze(color, vWorld.xy), alpha);
  #include <colorspace_fragment>
}`;

/** Points and triangles of one tank's contents, in the measures of `TANK`. */
function shape() {
  const point: number[] = [], ahead: number[] = [], run: number[] = [], index: number[] = [];
  const { inner, outer, open, empty, full, rim } = TANK;
  const put = (a: number, r: number, z: number, part: number, next: readonly number[] = [0, 0, 0, 0], along = 0) => {
    point.push(a, r, z, part);
    ahead.push(...next);
    run.push(along);
    return run.length - 1;
  };
  const strip = (n: number, from: number, to: number, r: number, z0: number, z1: number, part: number) => {
    let last: [number, number] | null = null;
    for (let i = 0; i <= n; i++) {
      const a = from + ((to - from) * i) / n, now: [number, number] = [put(a, r, z0, part), put(a, r, z1, part)];
      if (last) index.push(last[0], now[0], now[1], last[0], now[1], last[1]);
      last = now;
    }
  };
  strip(30, open, 2 * Math.PI - open, inner - 0.002, empty, rim - 0.04, PART.wall);

  const middle = put(0, 0, 0, PART.surface), SIDES = 48, first = run.length;
  // Rings, because the shading changes near the wall.
  for (const r of [0.5, 0.86, 1]) for (let i = 0; i < SIDES; i++) put((i / SIDES) * 2 * Math.PI, r * inner, 0, PART.surface);
  for (let i = 0; i < SIDES; i++) {
    const j = (i + 1) % SIDES;
    index.push(middle, first + i, first + j);
    for (const ring of [0, SIDES]) index.push(first + ring + i, first + ring + SIDES + i, first + ring + SIDES + j, first + ring + i, first + ring + SIDES + j, first + ring + j);
  }
  // The liquid also fills the thickness of the wall inside the opening.
  strip(16, -open, open, GLASS, empty, full + 0.035, PART.glass);

  // Two pointers beside the opening, at the height of the average. They stand upright in one plane, so both look alike.
  for (const s of [-1, 1]) {
    const y = Math.cos(open) * GLASS + 0.05, x0 = Math.sin(open) * GLASS + 0.015, polar = (x: number) => [s * Math.atan2(x, y), Math.hypot(x, y)] as const;
    index.push(put(...polar(x0), 0, PART.pointer), put(...polar(x0 + 0.11), 0.07, PART.pointer), put(...polar(x0 + 0.11), -0.07, PART.pointer));
  }

  const line = (points: readonly (readonly [number, number, number])[]) => {
    let along = 0, last: [number, number] | null = null;
    points.forEach((p, i) => {
      const before = points[i - 1], q = points[i + 1], flat = ([a, r]: readonly [number, number, number]) => [Math.sin(a) * r, -Math.cos(a) * r] as const;
      if (before) { const [x0, y0] = flat(before), [x1, y1] = flat(p); along += Math.hypot(x1 - x0, y1 - y0, p[2] - before[2]); }
      // The last point has nothing ahead, so it looks past itself.
      const to = q ?? (before ? [2 * p[0] - before[0], p[1], 2 * p[2] - before[2]] as const : p);
      const now: [number, number] = [put(...p, PART.outline, [...to, 1], along), put(...p, PART.outline, [...to, -1], along)];
      if (last) index.push(last[0], last[1], now[1], last[0], now[1], now[0]);
      last = now;
    });
  };
  const circle = (r: number, z: number, from: number, to: number, n: number) => line(Array.from({ length: n + 1 }, (_, i) => [from + ((to - from) * i) / n, r, z] as const));
  circle(outer, rim, 0, 2 * Math.PI, 48);
  circle(outer, TANK.base, -Math.PI / 2, Math.PI / 2, 26);
  for (const s of [-1, 1]) line([[(s * Math.PI) / 2, outer, TANK.base], [(s * Math.PI) / 2, outer, rim]]);
  // The base, from its two corners behind the tank round the front. The edges at the back end at the wall: seen through the empty tank they would only confuse.
  const SIDE = 0.96, corner = (i: number) => [(i * Math.PI) / 3, SIDE, 0] as const, half = (i: number) => [((i + 0.5) * Math.PI) / 3, SIDE * Math.cos(Math.PI / 6), 0] as const;
  for (const i of [-2, -1, 0, 1]) line([corner(i), half(i), corner(i + 1)]);
  const x = outer + 0.03, y = SIDE - x * Math.tan(Math.PI / 6), hidden = [Math.atan2(x, -y), Math.hypot(x, y), 0] as const;
  line([corner(2), hidden]);
  line([corner(-2), [-hidden[0], hidden[1], 0]]);
  return { point, ahead, run, index };
}

/** Far below any level, so the shader can tell "nothing" from a value under the range. */
const NONE = -99;

export class Contents {
  readonly object: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  private readonly at: InstancedBufferAttribute;
  private readonly level: InstancedBufferAttribute;
  private readonly look: InstancedBufferAttribute;

  constructor(readonly capacity: number) {
    const geometry = new InstancedBufferGeometry(), { point, ahead, run, index } = shape();
    geometry.setAttribute("point", new BufferAttribute(new Float32Array(point), 4));
    geometry.setAttribute("ahead", new BufferAttribute(new Float32Array(ahead), 4));
    geometry.setAttribute("run", new BufferAttribute(new Float32Array(run), 1));
    geometry.setIndex(index);
    const own = (name: string, size: number) => {
      const attribute = new InstancedBufferAttribute(new Float32Array(capacity * size), size);
      attribute.setUsage(DynamicDrawUsage);
      geometry.setAttribute(name, attribute);
      return attribute;
    };
    this.at = own("aAt", 4);
    this.level = own("aLevel", 4);
    this.look = own("aLook", 2);
    geometry.instanceCount = 0;
    this.object = new Mesh(geometry, new ShaderMaterial({
      uniforms: {
        ...shared, uKm: { value: 1 }, uRatio: { value: 1 }, uAbove: { value: 0 }, uFacing: { value: new Vector2(1, 0) }, uTint: { value: new Color("#1fa3b3") },
        uMark: { value: new Color("#e9edee") }, uAlarm: { value: new Color(ALARM) }, uSteel: { value: new Color("#4a535a") }, uRoof: { value: new Color("#868d8e") }, uInk: { value: new Color("#a9b2b9") }, uLamp: { value: new Color(GLOW.lamp) },
      },
      vertexShader: VERTEX, fragmentShader: FRAGMENT, side: DoubleSide, transparent: true, depthWrite: true,
      // The picture's own alpha stays as it is: the shadows of the miniatures are kept there for a moment.
      blending: CustomBlending, blendSrc: SrcAlphaFactor, blendDst: OneMinusSrcAlphaFactor, blendSrcAlpha: ZeroFactor, blendDstAlpha: OneFactor,
    }));
    this.object.frustumCulled = false;
  }

  /** Tanks in use. */
  set count(n: number) { this.object.geometry.instanceCount = n; }

  /** Colour of the product, as a colour code. */
  set tint(color: string) { this.object.material.uniforms.uTint!.value.set(color); }

  set(i: number, { x, y, ground, level, average, baseline, highlight, grow }: Content) {
    this.at.setXYZW(i, x, y, ground.z0, ground.z1);
    this.level.setXYZW(i, level ?? NONE, average ?? NONE, baseline ?? NONE, 0);
    this.look.setXY(i, grow, highlight);
    this.at.needsUpdate = this.level.needsUpdate = this.look.needsUpdate = true;
  }

  /** `km` is the radius of the base; `turn` turns the opening towards the reader. */
  update({ camera }: Frame, km: number, turn: number) {
    const { uniforms } = this.object.material;
    uniforms.uKm!.value = km;
    uniforms.uRatio!.value = shared.uCanvas.value.x / camera.width;
    uniforms.uAbove!.value = fromAbove(camera.view.pitch);
    uniforms.uFacing!.value.set(Math.cos(turn), Math.sin(turn));
  }

  dispose() {
    this.object.geometry.dispose();
    this.object.material.dispose();
  }
}
