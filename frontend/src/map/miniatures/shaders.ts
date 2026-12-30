import { Color } from "three";
import { SHADING } from "../engine/shading";
import { PLAN_HALF, PLAN_SIZE } from "./bake";
import { LIGHT } from "./colours";
import { MOVE } from "./kit";

/** Shader code for miniatures: solids, their thin rim, shadows and light pools on the ground, and lamp glows. */

/** Numbers kept for each copy, in cells of four. `Batch.set` writes them, `COPY` reads them. */
export const COPY_CELLS = 5;
export const COPIES_PER_ROW = 128;
export const LAMPS_PER_FORM = 32;
/** Cells before the lamps in a model's row of the table. */
export const KIND_CELLS = 4;

/**
 * One entry of a drawing list, packed in 32 bits: copy (16), growth (8), lamp (6), form (2). Form 3 stands for the red
 * beacon. In the list for the ground, the lamp's place holds `CASTS` and `LIGHTS`.
 */
export const packEntry = (copy: number, grow: number, lamp = 0, form = 0) =>
  (copy | (Math.round(grow * 255) << 16) | (lamp << 24) | (form << 30)) >>> 0;

/** The copy throws a shadow; the copy lights the ground. Squares without either are skipped, because they cost time. */
export const CASTS = 1, LIGHTS = 2;

const COPY = /* glsl */ `
uniform highp sampler2D uCopies, uKinds;
uniform float uUnit;
attribute uint entry;

struct Copy { vec2 at; float ground; vec3 shift; float turn, size, stretch, seed, grow; int kind; vec4 state, more; };

vec4 copyCell(int i, int c) { return texelFetch(uCopies, ivec2((i % ${COPIES_PER_ROW}) * ${COPY_CELLS} + c, i / ${COPIES_PER_ROW}), 0); }
vec4 kindCell(int kind, int c) { return texelFetch(uKinds, ivec2(c, kind), 0); }

Copy readCopy() {
  int i = int(entry & 0xffffu);
  vec4 a = copyCell(i, 0), b = copyCell(i, 1), c = copyCell(i, 2);
  Copy copy;
  copy.at = a.xy; copy.ground = mix(a.z, a.w, uDetail) * uRelief;
  copy.shift = b.xyz; copy.turn = b.w;
  copy.size = c.x; copy.stretch = c.y; copy.kind = int(c.z); copy.seed = c.w;
  copy.state = copyCell(i, 3); copy.more = copyCell(i, 4);
  copy.grow = float((entry >> 16) & 0xffu) / 255.0;
  return copy;
}

mat2 turned(float a) { float s = sin(a), c = cos(a); return mat2(c, s, -s, c); }

/** From the model's own space to the map plane, in km. */
vec3 place(Copy c, vec3 p) {
  float km = c.size * uUnit;
  vec2 q = turned(c.turn) * vec2(p.x * c.stretch, p.y) * km;
  return vec3(c.at + c.shift.xy * uUnit + q, c.ground + c.shift.z * uUnit + p.z * km * c.grow);
}
`;

/** Light that is added to the finished picture keeps the colour as written. */
const shown = (hex: string) => { const n = parseInt(hex.slice(1), 16); return `vec3(${[16, 8, 0].map((s) => (((n >> s) & 255) / 255).toFixed(4)).join(", ")})`; };
const linear = (hex: string) => { const { r, g, b } = new Color(hex); return `vec3(${r.toFixed(4)}, ${g.toFixed(4)}, ${b.toFixed(4)})`; };

/** Moves the working parts of a model. Everything is slow and small, and stands still when the clock stops. */
const MOTION = /* glsl */ `
vec3 swing(vec3 p, vec3 pivot, float a) {
  vec2 d = p.xz - pivot.xz; float s = sin(a), c = cos(a);
  return vec3(pivot.x + d.x * c - d.y * s, p.y, pivot.z + d.x * s + d.y * c);
}

void move(Copy copy, int kind, inout vec3 p, inout vec3 n) {
  if (kind == 0) return;
  vec4 span = kindCell(copy.kind, 0);
  if (kind == ${MOVE.roof}) { p.z += mix(span.y, span.z, copy.more.x); return; }
  if (kind == ${MOVE.tick}) { p.z += mix(span.y, span.z, max(copy.more.y, 0.0)); if (copy.more.y < 0.0) p = vec3(0.0); return; }
  if (kind > ${MOVE.rod}) return;
  vec4 beam = kindCell(copy.kind, 1), crank = kindCell(copy.kind, 2);
  float turn = uTime * 0.95 + copy.seed * 6.283, lift = beam.w * sin(turn), tilt = -lift / crank.w;
  if (kind == ${MOVE.beam}) { p = swing(p, beam.xyz, tilt); n = swing(n, vec3(0.0), tilt); }
  else if (kind == ${MOVE.crank}) { p = swing(p, crank.xyz, turn); n = swing(n, vec3(0.0), turn); }
  else if (kind == ${MOVE.pin}) p.xz += beam.w * (vec2(cos(turn), sin(turn)) - vec2(1.0, 0.0));
  else p.z += tilt * (p.x - beam.x);
}
`;

export const SOLID = {
  vertexShader: /* glsl */ `${SHADING}${COPY}${MOTION}
attribute vec4 color, aux;
varying vec3 vNormal, vWorld;
varying vec4 vColor, vAux;
varying vec3 vRim;
flat varying vec4 vState, vMore;
flat varying float vSeed;

void main() {
  Copy copy = readCopy();
  vec3 p = position, n = normal;
  int kind = int(aux.z * 255.0 + 0.5);
  move(copy, kind, p, n);
  n.xy = turned(copy.turn) * n.xy;
  vec3 world = place(copy, p);
  vNormal = n; vWorld = world; vSeed = copy.seed;
  vColor = vec4(color.rgb * color.rgb * (color.rgb * 0.3053 + 0.6822) + color.rgb * 0.0125, color.a);
  vAux = vec4(aux.x, max(aux.y - 0.5, 0.0) * 2.0, aux.y < 0.5 ? aux.y * 2.0 : 0.0, aux.w);
  vState = copy.state; vMore = vec4(copy.more.xyz, float(kind));
  // From a floating roof, follow the sunlight up to the height of the rim. Outside the wall there, the point lies in its shadow.
  vRim = vec3(0.0, 0.0, 1.0);
  if (kind == ${MOVE.roof}) vRim = vec3(turned(copy.turn) * p.xy + uSun.xy / uSun.z * (kindCell(copy.kind, 0).x - p.z), aux.w);
  gl_Position = projectionMatrix * viewMatrix * vec4(world, 1.0);
  if (kind == ${MOVE.edge}) {
    // How much of it stands above the ground, in pixels. Its lower corners are at the ground or under it.
    float top = p.z > 0.0 ? p.z : p.z + aux.w, high = min(aux.w * copy.size, top * copy.size + copy.shift.z) * uUnit;
    float seen = smoothstep(0.8, 2.0, high * projectionMatrix[1][1] * uCanvas.y * 0.5 / gl_Position.w);
    vNormal = normalize(mix(vec3(0.0, 0.0, 1.0), n, seen));
    vAux.x = mix(1.0, aux.x, seen);
  }
}`,
  fragmentShader: /* glsl */ `${SHADING}
varying vec3 vNormal, vWorld, vRim;
varying vec4 vColor, vAux;
flat varying vec4 vState, vMore;
flat varying float vSeed;

/** What polished steel mirrors at dusk: pale sky, a warm band low in the west, dark land below. */
vec3 evening(vec3 r) {
  float west = max(dot(normalize(r.xy + 1e-4), normalize(uSun.xy)), 0.0), up = max(r.z, 0.0);
  vec3 sky = mix(uSkyColor * 0.9 + uSunColor * west * west * 0.55, uSkyColor * 0.42, smoothstep(0.0, 0.75, up));
  return mix(uBounceColor * 0.55, sky, smoothstep(-0.12, 0.1, r.z));
}

vec3 unpackTint(float v) {
  vec3 c = vec3(floor(v / 65536.0), mod(floor(v / 256.0), 256.0), mod(v, 256.0)) / 255.0;
  return c * c * (c * 0.3053 + 0.6822) + c * 0.0125;
}

void main() {
  vec3 n = normalize(vNormal), eye = normalize(cameraPosition - vWorld);
  if (!gl_FrontFacing) n = -n;
  float lamps = vState.x, ghost = vState.z, open = vAux.x, gloss = vColor.a;
  vec3 base = vColor.rgb * (0.93 + 0.14 * vSeed);
  float edge = pow(1.0 - max(dot(n, eye), 0.0), 3.0);
  float across = length(vRim.xy), soft = max(fwidth(across) * 0.7, 0.012), lit = 1.0 - smoothstep(vRim.z - soft, vRim.z + soft, across);

  vec3 light = shade(base, n, open, lit);
  light += evening(reflect(-eye, n)) * (gloss * 0.2 + edge * (0.12 + gloss * 0.5)) * mix(0.35, 1.0, open);
  light += uSunColor * pow(max(dot(n, normalize(uSun + eye)), 0.0), mix(10.0, 90.0, gloss)) * gloss * 0.22 * open * lit;

  vec3 warm = ${linear(LIGHT.lamp)}, core = ${linear(LIGHT.core)};
  light += (base * 2.1 + 0.035) * warm * vAux.z * lamps;
  light = mix(light, mix(warm, core, vAux.y) * (0.35 + 1.1 * vAux.y), min(vAux.y * 1.6, 1.0) * lamps);

  if (int(vMore.w + 0.5) == ${MOVE.gauge}) {
    vec3 tint = unpackTint(vMore.z);
    float under = smoothstep(0.006, -0.006, vAux.w - vMore.x), skin = smoothstep(0.035, 0.0, abs(vAux.w - vMore.x + 0.012));
    light = mix(light * 0.6, tint * (0.30 + 0.24 * vAux.w) + tint * skin * 0.6, under);
  }

  light *= 1.0 + vState.w * 0.35;
  float alpha = 1.0;
  if (ghost > 0.0) {
    vec3 plan = ${linear(LIGHT.ghost)} * (0.16 + 0.5 * max(n.z, 0.0) * open + 1.1 * edge);
    light = mix(light, plan, ghost * 0.85);
    alpha = mix(1.0, 0.36 + 0.4 * edge, ghost);
  }
  gl_FragColor = vec4(haze(light, vWorld.xy), alpha);
  #include <colorspace_fragment>
}`,
};

/** The edge of a hovered or selected model: the same shape, a little larger, drawn only outside the model itself. */
export const RIM = {
  vertexShader: /* glsl */ `${SHADING}${COPY}${MOTION}
attribute vec4 aux;
uniform float uRatio;
varying float vStrength;

void main() {
  Copy copy = readCopy();
  vec3 p = position, n = normal;
  move(copy, int(aux.z * 255.0 + 0.5), p, n);
  n.xy = turned(copy.turn) * n.xy;
  vec4 clip = projectionMatrix * viewMatrix * vec4(place(copy, p), 1.0);
  vec2 out2 = (projectionMatrix * viewMatrix * vec4(n, 0.0)).xy * uCanvas;
  clip.xy += normalize(out2 + 1e-6) * 2.0 * 1.35 * uRatio / uCanvas * clip.w;
  vStrength = copy.state.w;
  gl_Position = vStrength > 0.0 ? clip : vec4(2.0, 2.0, 2.0, 1.0);
}`,
  fragmentShader: /* glsl */ `
varying float vStrength;
void main() {
  gl_FragColor = vec4(${linear(LIGHT.edge)}, 0.85 * vStrength);
  #include <colorspace_fragment>
}`,
};

/** Cells of the plan in one unit of the model. */
const CELLS = (PLAN_SIZE / (2 * PLAN_HALF)).toFixed(1);

/**
 * Ground under and beside each copy. The model's plan holds the height of everything in it, so the shader walks from
 * the ground towards the sun and asks what stands in the way. That gives a soft shadow of the true shape at any turn.
 *
 *   PART 0 notes the darkest shadow in the alpha channel, where overlapping shadows cannot add up. `DARKEN` uses it.
 *   PART 1 adds warm lamp light.
 *   PART 2 draws the wake of a ship.
 */
export const GROUND = {
  vertexShader: /* glsl */ `${SHADING}${COPY}
varying vec2 vPlan;
flat varying vec2 vSun;
flat varying vec4 vInfo, vState;
varying vec2 vWorld;
uniform float uHalf;

void main() {
  Copy copy = readCopy();
  vec4 span = kindCell(copy.kind, 0);
  float slope = uSun.z / length(uSun.xy), height = span.x * copy.grow;
  vec2 away = -normalize(uSun.xy);
  vec2 local;
  #if PART == 1
    vec2 flat2 = position.xy * uHalf * max(copy.stretch, 1.0);
    local = turned(-copy.turn) * flat2;
  #elif PART == 2
    // Along the ship: three lengths behind it, and a little ahead.
    local = vec2(mix(-4.2, 1.1, position.x * 0.5 + 0.5), position.y * 1.5);
    vec2 flat2 = turned(copy.turn) * local;
  #else
    // A box along the sun's direction: the model's circle, and the length of its shadow.
    float r = max(copy.stretch, 1.0) * 1.08;
    vec2 flat2 = away * mix(-r, r + height / slope, position.x * 0.5 + 0.5) + vec2(-away.y, away.x) * position.y * r;
    local = turned(-copy.turn) * flat2;
  #endif
  local.x /= copy.stretch;
  vPlan = local;
  vec2 s = turned(-copy.turn) * normalize(uSun.xy);
  vSun = vec2(s.x / copy.stretch, s.y) / slope;
  vInfo = vec4(float(copy.kind), height, span.x, span.w);
  vState = copy.state;
  #if PART == 2
    vInfo = vec4(kindCell(copy.kind, 3).w, copy.more.x * copy.grow, copy.seed, 0.0); // Beam, strength, chance.
  #endif
  float km = copy.size * uUnit;
  vec3 world = vec3(copy.at + copy.shift.xy * uUnit + flat2 * km, copy.ground + copy.shift.z * uUnit);
  vWorld = world.xy;
  vec4 view = viewMatrix * vec4(world, 1.0);
  view.z += 0.02 * km + 0.006 * uUnit; // Lie just above slabs and kerbs.
  gl_Position = projectionMatrix * view;
  uint needs = PART == 0 ? ${CASTS}u : PART == 1 ? ${LIGHTS}u : 0u;
  if (copy.grow <= 0.0 || ((entry >> 24) & needs) != needs) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}`,
  fragmentShader: /* glsl */ `${SHADING}
uniform highp sampler2DArray uPlans;
uniform float uHalf;
varying vec2 vPlan;
flat varying vec2 vSun;
flat varying vec4 vInfo, vState;
varying vec2 vWorld;

vec4 plan(vec2 p, float blur) {
  vec2 uv = p / (2.0 * uHalf) + 0.5;
  if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) return vec4(0.0);
  return textureLod(uPlans, vec3(uv, vInfo.x), blur);
}

float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash2(i), hash2(i + vec2(1, 0)), f.x), mix(hash2(i + vec2(0, 1)), hash2(i + vec2(1, 1)), f.x), f.y);
}

void main() {
  #if PART == 2
    // Foam behind the stern and along the hull, and two faint lines that open from the bow.
    float beam = vInfo.x, behind = -0.9 - vPlan.x, side2 = abs(vPlan.y), t = uTime * 0.5;
    float grain = 0.45 + 0.75 * noise(vec2(vPlan.x * 9.0 + t * 2.2 + vInfo.z * 40.0, vPlan.y * 26.0)) * (0.6 + 0.4 * noise(vec2(vPlan.x * 3.0 + t, vPlan.y * 9.0)));
    float wide = beam * (0.82 + 0.16 * max(behind, 0.0));
    float trail = smoothstep(-0.06, 0.1, behind) * smoothstep(wide, wide * 0.45, side2) * exp(-max(behind, 0.0) * 1.25);
    float hull = smoothstep(beam * 1.32, beam * 0.96, side2) * smoothstep(1.02, 0.86, vPlan.x) * smoothstep(-1.02, -0.8, vPlan.x) * 0.5;
    float line = beam * (0.55 + 0.42 * max(1.0 - vPlan.x, 0.0)), width = 0.02 + 0.03 * max(1.0 - vPlan.x, 0.0);
    float bow = smoothstep(width, 0.0, abs(side2 - line)) * exp(-max(1.0 - vPlan.x, 0.0) * 0.95) * smoothstep(1.02, 0.9, vPlan.x) * 0.55;
    float far = smoothstep(0.55, 1.15, distance(vWorld, uFocus) / uReach);
    float a = (max(trail, hull) * grain + bow * (0.5 + 0.5 * grain)) * vInfo.y * 0.62 * (1.0 - vState.z) * (1.0 - far * 0.85);
    gl_FragColor = vec4(${shown(LIGHT.foam)} * a, a);
  #elif PART == 0
    float perPixel = length(fwidth(vPlan)) * 0.7, coarse = max(log2(perPixel * ${CELLS}), 0.0);
    float slope = 1.0 / length(vSun), steps = clamp(ceil(vInfo.y / slope / (perPixel * 3.0)), 7.0, 44.0), thick = 0.0;
    float rise = vInfo.y / steps, stride = log2(rise / slope * ${CELLS}) - 0.3;
    for (float i = 0.5; i < steps; i += 1.0) {
      // Measure how much of this step is filled, and look as wide as the step is long: counting points would leave ribs.
      float h = 0.015 + i * rise, t = i / steps, half2 = 0.5 * rise + (0.008 + 0.03 * t) * vInfo.y;
      vec4 m = plan(vPlan + vSun * h, max(max(coarse, stride), 0.9 + 2.0 * t));
      if (m.b < 0.004) continue;
      float high = m.r / m.b * vInfo.y, under = m.g / m.b * vInfo.y;
      thick += m.b * clamp((min(high, h + half2) - max(under, h - half2)) / (2.0 * half2), 0.0, 1.0);
    }
    // Thin things let light round them, thick things do not.
    float dark = 1.0 - exp(-thick / steps * vInfo.y / slope * 14.0);
    float foot = plan(vPlan, max(coarse, 3.2)).b * 0.5 + plan(vPlan, max(coarse, 1.8)).b * 0.35;
    dark = max(dark * 0.54, min(foot, 0.54)) * (1.0 - 0.75 * vState.z);
    if (dark < 0.004) discard;
    gl_FragColor = vec4(0.0, 0.0, 0.0, 1.0 - dark);
  #else
    float pool = plan(vPlan, 1.0).a, r = length(vPlan);
    float wide = smoothstep(1.0, 0.1, r / uHalf) * vInfo.w, far = smoothstep(0.55, 1.15, distance(vWorld, uFocus) / uReach);
    float light = (pool * (0.5 + 1.5 * pool) + wide * wide * 0.4) * vState.x * (1.0 - vState.z) * (1.0 - far * 0.85);
    gl_FragColor = vec4(${shown(LIGHT.lamp)} * light, 0.0);
  #endif
}`,
};

/** One pass over the whole picture: darkens each spot once, by the amount that was noted in alpha, and sets alpha back to 1. */
export const DARKEN = {
  vertexShader: "void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }",
  fragmentShader: "void main() { gl_FragColor = vec4(0.012, 0.020, 0.031, 1.0); }",
};

/** Lamp glows, flames, steam and beacons: soft pictures that always face the reader. */
export const GLOW = {
  vertexShader: /* glsl */ `${SHADING}${COPY}
uniform float uRatio, uMoving;
varying vec2 vAt;
flat varying vec4 vInfo;
flat varying float vRadius; // In pixels.

void main() {
  Copy copy = readCopy();
  int lamp = int((entry >> 24) & 0x3fu), form = int(entry >> 30);
  vec4 spot, about;
  if (form == 3) { spot = vec4(kindCell(copy.kind, 3).xyz, 0.34); about = vec4(1.0, 2.0, 0.0, 0.0); }
  else {
    int c = ${KIND_CELLS} + (form * ${LAMPS_PER_FORM} + lamp) * 2;
    spot = kindCell(copy.kind, c); about = kindCell(copy.kind, c + 1);
  }
  int what = int(about.y + 0.5);
  float km = copy.size * uUnit;
  vec3 world = place(copy, spot.xyz);
  vec4 view = viewMatrix * vec4(world, 1.0);
  view.z += 0.07 * km; // In front of the wall the lamp hangs on.
  vec4 clip = projectionMatrix * view;
  float perKm = projectionMatrix[1][1] * uCanvas.y * 0.5 / clip.w, natural = spot.w * km * perKm;
  float smallest = (what == 1 ? 2.3 : what == 2 ? 6.0 : what > 2 ? 0.5 : 2.9) * uRatio, largest = (what > 2 ? 400.0 : what == 1 ? 120.0 : 34.0) * uRatio;
  float radius = clamp(natural, smallest, largest);
  float strength = about.x * copy.grow * (1.0 - copy.state.z) * mix(1.0, natural / radius, natural < radius ? 0.75 : 0.0);
  vec2 corner = position.xy, stretch = vec2(1.0);
  if (what == 2) {
    float beat = fract(uTime * 0.5 + copy.seed * 0.2);
    strength *= copy.state.y * (uMoving > 0.5 ? smoothstep(0.0, 0.06, beat) * exp(-beat * 4.2) * 1.15 : 0.7);
  } else strength *= copy.state.x;
  if (what == 1) { stretch = vec2(0.95, 1.2); clip.xy += vec2(0.12, 0.82) * radius * 2.0 / uCanvas * clip.w; }
  if (what == 3) { stretch = vec2(1.0, 1.7); clip.xy += vec2(0.45, 1.45) * radius * 2.0 / uCanvas * clip.w; strength *= smoothstep(14.0, 40.0, natural / uRatio); }
  if (what == 4) { stretch = vec2(1.15, 0.85); strength *= smoothstep(80.0, 20.0, natural / uRatio); }
  clip.xy += corner * stretch * radius * 2.0 / uCanvas * clip.w;
  vAt = corner;
  float far = smoothstep(0.55, 1.15, distance(world.xy, uFocus) / uReach);
  vInfo = vec4(strength * (1.0 - far * 0.85), float(what), copy.seed + float(lamp) * 0.37, uMoving);
  vRadius = radius / uRatio;
  gl_Position = strength > 0.003 ? clip : vec4(2.0, 2.0, 2.0, 1.0);
}`,
  fragmentShader: /* glsl */ `${SHADING}
varying vec2 vAt;
flat varying vec4 vInfo;
flat varying float vRadius; // In pixels.

float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash2(i), hash2(i + vec2(1, 0)), f.x), mix(hash2(i + vec2(0, 1)), hash2(i + vec2(1, 1)), f.x), f.y);
}

void main() {
  int what = int(vInfo.y + 0.5);
  float d = length(vAt), power = vInfo.x;
  vec3 warm = ${shown(LIGHT.lamp)}, core = ${shown(LIGHT.core)};
  vec4 color = vec4(0.0);
  if (what == 0) {
    float halo = max(1.0 - d, 0.0), body = smoothstep(max(0.2, 1.05 / vRadius), 0.0, d);
    color.rgb = (warm * halo * halo * halo * 0.62 + core * body * 0.8) * power;
  } else if (what == 4) {
    float halo = max(1.0 - d * d, 0.0);
    color.rgb = warm * halo * halo * 0.2 * power;
  } else if (what == 1) {
    float t = uTime * 1.6 + vInfo.z * 9.0, y = vAt.y * 0.5 + 0.5;
    float lean = (noise(vec2(t, 1.7)) + 0.15) * 0.75 * y * y + 0.05 * y;
    float wide = 0.30 * sqrt(max(y, 0.0)) * (1.0 - y) * 2.2 * (0.85 + 0.3 * noise(vec2(vAt.y * 3.0 - t * 2.2, 4.0)));
    float body = smoothstep(wide, wide * 0.25, abs(vAt.x - lean)) * smoothstep(0.0, 0.08, y) * smoothstep(1.0, 0.7, y + 0.18 * noise(vec2(t * 1.3, 8.0)));
    float heart = smoothstep(wide * 0.6, 0.0, abs(vAt.x - lean)) * smoothstep(0.62, 0.1, y) * smoothstep(2.0, 9.0, vRadius);
    float halo = max(1.0 - length(vec2(vAt.x, vAt.y * 1.1 + 0.25)), 0.0);
    color.rgb = (${shown(LIGHT.flare)} * (body * 0.95 + halo * halo * halo * 0.5) + core * heart * body * 0.75) * power;
  } else if (what == 2) {
    float halo = max(1.0 - d, 0.0);
    color.rgb = ${shown(LIGHT.alarm)} * (halo * halo * halo * 0.8 + smoothstep(0.24, 0.05, d) * 1.5) * power + core * smoothstep(0.12, 0.0, d) * 0.4 * power;
  } else {
    float t = uTime * 0.22 + vInfo.z * 5.0, y = vAt.y * 0.5 + 0.5;
    float drift = (y * y - 0.35) * 0.55, wide = 0.10 + 0.42 * y;
    float puff = noise(vec2(vAt.x * 2.2 - drift * 2.0, y * 4.2 - t * 3.0)) * 0.6 + noise(vec2(vAt.x * 5.0, y * 8.0 - t * 5.0)) * 0.4;
    float body = smoothstep(wide, wide * 0.15, abs(vAt.x - drift)) * smoothstep(0.0, 0.1, y) * smoothstep(1.0, 0.25, y);
    float a = body * smoothstep(0.25, 0.85, puff + 0.2) * 0.30 * min(power, 1.0);
    color = vec4(mix(vec3(0.52, 0.55, 0.57) + warm * 0.12 * (1.0 - y), vec3(0.36, 0.42, 0.47), y) * a, a);
  }
  gl_FragColor = color;
}`,
};
