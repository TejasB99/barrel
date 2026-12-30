import {
  BufferAttribute, BufferGeometry, Color, CustomBlending, DataTexture, FloatType, Group, Mesh, NearestFilter, OneFactor, OneMinusSrcAlphaFactor,
  RGBAFormat, ShaderMaterial, Vector3,
} from "three";
import { SEA_Z } from "../engine/geo";
import { SHADING, shared } from "../engine/shading";
import { appear, FROM, unitKm } from "../engine/detail";
import type { Evidence, Frame } from "../engine/types";
import { CARPET, type Carpet } from "./carpet";
import type { Leg } from "./corridors";
import { KNOTS, headingAt } from "./layout";

/**
 * Draws ribbons of moving product: a strip of glass with a clear edge, in which soft light travels the way the product goes.
 *
 * The strips are built once. Everything that changes (width, place in the bundle, colour, fades) sits in a small table
 * that the graphics chip reads, so a new month or a zoom touches no geometry.
 */
export interface Strip {
  leg: Leg;
  /** Ribbons at sea lie on the water. On land they lie over the tiles. */
  isAtSea: boolean;
}

export interface StripLook {
  /** sRGB, such as "#35d0e6". */
  color: string;
  /** 0 to 1. A strip at 0 costs almost nothing. */
  opacity: number;
  /** Thousand barrels a day. */
  width: number;
  /** Observed is solid, estimated has long dashes, illustrative has dots. */
  evidence: Evidence;
  /** 0.2 dimmed, 1 normal, 2 highlighted. */
  tone: number;
  /** 1 = an empty outline: no data. */
  blank: number;
  /** For each gate: km along the strip, and offset to the left in thousand barrels a day. */
  knots: readonly number[];
}

/** Numbers for each corner: x, y, direction to the left (x, y), km along, side (-1 to 1), row in the table. */
const STRIDE = 7;
const TEXELS = 3 + KNOTS / 2;
const STYLES: Record<Evidence, number> = { observed: 0, estimated: 1, illustrative: 2 };
/** At sea a strip has a section only where it bends (in km from a straight line), or after this distance. */
const SEA_BEND = 0.12, SEA_KM = 60;

/** Dashes and light marks keep their place on the ground while the map zooms, and change size in steps of two. */
const beat = { value: new Vector3(1, 1, 1) };
const BEAT_MS = 260;
let step = Number.NaN, stepped = 0;
function keepBeat({ scale, animate }: Frame) {
  const level = Math.log2(scale), now = performance.now();
  if (!(Math.abs(level - step) < 0.56)) {
    beat.value.x = 2 ** (Number.isNaN(step) ? Math.round(level) : step);
    step = Math.round(level);
    beat.value.y = 2 ** step;
    stepped = now;
  }
  beat.value.z = animate ? Math.min((now - stepped) / BEAT_MS, 1) : 1;
}

const SHAPE = /* glsl */ `
/** Length and half width of the arrow head that closes a ribbon of this half width, in pixels. */
vec2 headOf(float wide) { return vec2(clamp(wide * 2.3, 6.5, 46.0), max(wide * 1.5, 3.1)); }
`;

const VERTEX = /* glsl */ `
${SHADING}
${SHAPE}
attribute vec2 spot, left;
attribute vec3 place;
uniform sampler2D uLanes, uCarpet;
uniform float uPerKbd, uShown, uLift, uSpare;

varying vec2 vAt, vWorld;            // km along and pixels to the left of the middle; position on the map
flat varying vec4 vInk, vForm, vMore;

vec4 lane(int k) { return texelFetch(uLanes, ivec2(k, int(place.z + 0.5)), 0); }

/** Offset to the left at a distance along the strip. \`offsetAt\` in layout.ts has the same steps. */
float offsetAt(float km) {
  vec2 a = lane(3).xy;
  if (km <= a.x) return a.y;
  for (int i = 1; i < ${KNOTS}; i++) {
    vec4 two = lane(3 + i / 2);
    vec2 b = (i & 1) == 1 ? two.zw : two.xy;
    if (km <= b.x) { float t = (km - a.x) / max(b.x - a.x, 1e-3); return mix(a.y, b.y, t * t * (3.0 - 2.0 * t)); }
    a = b;
  }
  return a.y;
}

void main() {
  vInk = lane(0); vForm = lane(1); vMore = lane(2);
  vInk.a *= uShown;
  vAt = vWorld = vec2(0.0);
  gl_Position = vec4(0.0, 0.0, 2.0, 1.0); // Behind everything: nothing is drawn.
  if (vInk.a < 0.004) return;

  // Only the arrow head needs more room than the ribbon itself. Everywhere else the strip is narrow, which saves many pixels.
  float wide = 0.5 * vForm.x * uPerKbd, toEnd = vForm.y - max(vMore.w * uSpare, 0.0) - place.x;
  vec2 head = headOf(wide);
  float reach = (toEnd - ${SEA_KM.toFixed(1)}) * uScale < head.x ? max(wide, head.y) + EDGE : wide + EDGE;
  vForm.x = wide;
  vAt = vec2(place.x, place.y * reach);
  vec2 at = spot + left * (offsetAt(place.x) * uPerKbd + vAt.y) / uScale;
  bool isAtSea = vMore.z > 3.5;
  vec2 cloth = texture(uCarpet, (at - vec2(${CARPET.x0.toFixed(1)}, ${CARPET.y0.toFixed(1)})) / vec2(${CARPET.wide.toFixed(1)}, ${CARPET.high.toFixed(1)})).rg;
  float ground = (isAtSea ? ${SEA_Z.toFixed(2)} : mix(cloth.x, cloth.y, uDetail)) * uRelief, lift = (isAtSea ? 0.22 : 1.0) * uLift * uRelief;
  vec3 world = vec3(at, ground + lift);
  #ifdef IS_SHADOW
    world = shadowAt(world, ground);
  #endif
  vWorld = world.xy;
  vec4 eye = viewMatrix * vec4(world, 1.0);
  gl_Position = projectionMatrix * eye;
  // Move the depth, and only the depth, a little towards the reader, so the ribbon never flickers against the ground.
  // Over land it is enough for the tree tops under the ribbon. The sea is flat, so little is enough there, and hulls can ride on top.
  float close = eye.z + (isAtSea ? 0.6 : BIAS) * -eye.z / (projectionMatrix[1][1] * uCanvas.y * 0.5);
  gl_Position.z = (projectionMatrix[2][2] * close + projectionMatrix[3][2]) / -close * gl_Position.w;
}`;

const FRAGMENT = /* glsl */ `
${SHADING}
${SHAPE}
uniform vec3 uBeat;
uniform float uGap;                  // half the space between two ribbons, in pixels
uniform float uSpare;                // 1 while refining centres cover the ends of some ways
uniform vec4 uModes;                 // share of Hex World, Terminal, Fundamentals and Flows in this picture
varying vec2 vAt, vWorld;
flat varying vec4 vInk, vForm, vMore;

const float THIN = 0.6;              // Half width in pixels below which a ribbon gets fainter instead of thinner.

/** Distance to the edge of the ribbon in pixels, below 0 inside, with its arrow head where the way ends. */
float edgeOf(float across, float toEnd, float body, bool isClosed) {
  if (!isClosed) return max(across - body, -toEnd);
  vec2 head = headOf(body);
  float slope = head.x / length(head);
  return min(max(across - body, 0.7 * head.x - toEnd), max((across - head.y * toEnd / head.x) * slope, toEnd - head.x));
}

/** Coverage of one dash or dot of the pattern. */
float dashes(float km, float across, float body, float each, float rate, float aa) {
  float u = (fract(km / each) - 0.5) * each * rate;
  float gap = vForm.z < 1.5 ? abs(u) - 0.31 * each * rate : length(vec2(u, across)) - max(body, 0.9);
  return clamp(0.5 - gap / aa, 0.0, 1.0);
}

/** Light that travels the way the product goes: a soft front, and a long tail that is gone before the next front. */
float pulse(float km, float each, float rate, float cycles, float soft, float tail) {
  float ago = 1.0 - fract(km / each - cycles), behind = ago * each * rate;
  return exp(-behind / tail) * (1.0 - ago) * smoothstep(0.0, soft, behind);
}

void main() {
  vec2 slope = vec2(dFdx(vAt.y), dFdy(vAt.y));
  float aa = max(length(slope), 1e-3), across = abs(vAt.y);
  float km = vAt.x, spare = vMore.w * uSpare, start = (km + min(spare, 0.0)) * uScale, toEnd = (vForm.y - max(spare, 0.0) - km) * uScale;
  float wide = vForm.x, body = max(wide, THIN), faint = mix(0.4, 1.0, min(wide / THIN, 1.0));
  float open = mod(vMore.z, 4.0), tone = vMore.x, seed = vMore.y, blank = vForm.w;
  bool startsOpen = open == 1.0 || open == 3.0, endsOpen = open > 1.5;
  float far = edgeOf(across, toEnd, body, !endsOpen);

  float rest = min(startsOpen ? start : 1e5, endsOpen ? toEnd : 1e5); // Pixels to an open end, where the way leaves the map.
  float fade = smoothstep(0.0, 80.0, rest) * (startsOpen ? 1.0 : mix(0.4, 1.0, smoothstep(0.0, 60.0 + 5.0 * body, start)) * smoothstep(-1.0, 1.0, start));

  #ifdef IS_SHADOW
    float soft = 2.0 + 2.0 * uRelief;
    float dark = (1.0 - smoothstep(-soft * 0.6, soft, far)) * mix(0.30, 0.42, uRelief) * faint * (1.0 - 0.8 * blank);
    gl_FragColor = vec4(0.0, 0.0, 0.0, dark * vInk.a * fade * min(tone, 1.0));
    if (gl_FragColor.a < 0.004) discard;
  #else
    // A closed end begins with a bar across, like a quay. Ribbons that start side by side share one.
    float quay = startsOpen ? 0.0 : clamp(2.3 - start, 0.0, 1.0) * clamp(0.5 - (across - body - uGap) / aa, 0.0, 1.0);
    float inside = clamp(0.5 - far / aa, 0.0, 1.0), strong = clamp(tone - 1.0, 0.0, 1.0), flows = uModes.w, whole = vInk.a * max(fade, quay) * min(tone, 1.0);
    vec3 paint = mix(mix(vInk.rgb, haze(vInk.rgb, vWorld), uRelief), vec3(0.24, 0.29, 0.32), blank);
    float around = exp(-max(far, 0.0) / 3.2) * (1.0 - smoothstep(0.4 * EDGE, EDGE, far)) * (1.0 - inside) * (0.10 + 0.16 * strong + 0.06 * flows) * (1.0 - blank) * min(body / 2.0, 1.0) * whole;
    // Half of all pixels lie beside the ribbon. There is only its faint light, so the rest of the work can be left out.
    if (inside + quay <= 0.0) {
      if (around < 0.004) discard;
      gl_FragColor = vec4(linearToOutputTexel(vec4(paint, 1.0)).rgb * around, around * 0.3);
      return;
    }
    vec2 beats = uBeat.xy, patternKm;

    // What a source reported is solid. Long dashes are model output, dots are only there to help the reader.
    if (vForm.z > 0.5) {
      patternKm = (vForm.z < 1.5 ? max(26.0, 3.4 * body) : max(6.5, 5.2 * body)) / beats;
      float on = dashes(km, vAt.y, body, patternKm.y, uScale, aa);
      if (uBeat.z < 1.0) on = mix(dashes(km, vAt.y, body, patternKm.x, uScale, aa), on, uBeat.z);
      // An empty outline already says that there is no figure, so it needs no pattern.
      inside *= mix(on, 1.0, blank);
    }
    // Beyond the map the path is only a hint, so a ribbon ends in rows of dots that get smaller.
    if (rest < 170.0) {
      float cell = 2.0 * body / max(floor(body / 3.0 + 0.5), 1.0), pace = max(cell, 4.5);
      vec2 at = vec2((fract(rest / pace) - 0.5) * pace, (fract((vAt.y + body) / cell) - 0.5) * cell);
      float dotted = clamp(0.5 - (length(at) - cell * mix(0.16, 0.6, smoothstep(0.0, 150.0, rest))) / aa, 0.0, 1.0);
      inside *= mix(dotted, 1.0, smoothstep(120.0, 170.0, rest));
    }

    // A thin ribbon is one clean line. Only a wide one has room for an edge, a sheen and glass in between.
    float bend = min(across / body, 1.0), room = smoothstep(1.3, 3.4, body), rim = inside * clamp((far + 0.9) / aa + 0.5, 0.0, 1.0);
    // Only the side towards the low sun catches its light. Ribbons side by side stay apart, and do not look like rails.
    float facing = dot(normalize(slope + 1e-5), vec2(-0.7, 0.7)), sunny = 0.5 + 0.5 * clamp(facing * sign(vAt.y) * 1.6, -1.0, 1.0);
    float sheen = (vAt.y / body - 0.5 * facing) / 0.26;
    sheen = exp(-sheen * sheen) * smoothstep(3.0, 9.0, body) * mix(0.35, 1.0, uRelief) * (1.0 - blank);

    // The light fills the ribbon. Its middle runs ahead and its sides lag, as in a pipe, so nobody takes it for paint on a road.
    // The space between two lights is fixed for each ribbon. If it followed the width, every zoom would make the lights race.
    float stout = min(body, 20.0), each = 300.0 + 140.0 * fract(seed * 7.31), soft = 10.0 + 3.4 * stout, tail = 54.0 + 6.5 * stout;
    float reach = km + 0.8 * body * bend * bend / uScale, cycles = uTime * 15.0 / each + hash1(seed * 41.0);
    float lit = pulse(reach, each / beats.y, uScale, cycles, soft, tail);
    if (uBeat.z < 1.0) lit = mix(pulse(reach, each / beats.x, uScale, cycles, soft, tail), lit, uBeat.z);
    float light = lit * (1.0 - 0.45 * bend * bend) * (1.0 - blank) * mix(0.76, 0.62, flows);

    float glass = mix(0.80, (mix(0.44, 0.58, max(flows, uModes.y)) + 0.16 * strong) * (0.90 + 0.22 * bend * bend), room);
    float alpha = mix(glass + 0.12 * sheen, max(mix(0.80, mix(0.46, 0.92, sunny), room), glass), rim);
    // No data: two quiet lines with nothing between them.
    alpha = mix(alpha, mix(0.05, 0.44, rim), blank);
    alpha = max(mix(alpha, 0.96, light) * inside * faint, quay * mix(0.55, 0.9, faint)) * whole;
    paint *= mix(1.0, mix(0.62, 1.08, sunny), rim * room * (1.0 - blank));
    // White light turns copper pink, so copper glows in a warmer tone.
    vec3 pale = pow(vInk.rgb / max(vInk.r, max(vInk.g, vInk.b)), vec3(mix(0.2, 0.4, step(vInk.b, vInk.r))));
    vec3 bright = mix(paint, pale, clamp(light + 0.13 * sheen + quay * 0.25 + rim * sunny * (0.05 + 0.25 * strong), 0.0, 0.85));

    if (alpha + around < 0.004) discard;
    // Colours are mixed here and blended as they are: glass covers the ground, the faint light around it only adds.
    vec4 front = linearToOutputTexel(vec4(bright, 1.0)), halo = linearToOutputTexel(vec4(paint, 1.0));
    gl_FragColor = vec4(front.rgb * alpha + halo.rgb * around, alpha + around * 0.3);
  #endif
}`;

export class Ribbons {
  readonly object = new Group();
  private readonly uniforms;
  private readonly body: ShaderMaterial;
  private readonly shadow: ShaderMaterial;
  private meshes: Mesh[] = [];
  private table = new DataTexture(new Float32Array(TEXELS * 4), TEXELS, 1, RGBAFormat, FloatType);
  private strips: readonly Strip[] = [];

  constructor(carpet: Carpet) {
    this.uniforms = {
      ...shared, uBeat: beat, uLanes: { value: this.table }, uCarpet: { value: carpet.texture },
      uPerKbd: { value: 0.01 }, uShown: { value: 1 }, uLift: { value: 1 }, uGap: { value: 0 }, uSpare: { value: 0 }, uModes: { value: [1, 0, 0, 0] },
    };
    const common = { uniforms: this.uniforms, vertexShader: VERTEX, fragmentShader: FRAGMENT, transparent: true, depthWrite: false, side: 2 as const };
    this.shadow = new ShaderMaterial({ ...common, defines: { IS_SHADOW: 1, EDGE: "5.0", BIAS: "1.6" } });
    this.body = new ShaderMaterial({ ...common, defines: { EDGE: "7.0", BIAS: "min(12.0 + 2.0 * uScale, 26.0)" }, blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor });
  }

  /** Build the strips for a new set of movements. */
  set(strips: readonly Strip[]) {
    this.strips = strips;
    for (const mesh of this.meshes) mesh.geometry.dispose();
    this.object.clear();
    this.meshes = [];
    if (!strips.length) return;
    this.table.dispose();
    this.table = new DataTexture(new Float32Array(TEXELS * 4 * strips.length), TEXELS, strips.length, RGBAFormat, FloatType);
    this.table.minFilter = this.table.magFilter = NearestFilter;
    this.uniforms.uLanes.value = this.table;
    const geometry = build(strips);
    // All shadows lie under all ribbons, so none falls on the ribbon beside it.
    this.meshes = [this.shadow, this.body].map((material, i) => {
      const mesh = new Mesh(geometry, material);
      mesh.frustumCulled = false;
      mesh.renderOrder = i;
      this.object.add(mesh);
      return mesh;
    });
  }

  /** Change the look of one strip. The geometry stays as it is. */
  style(row: number, look: StripLook) {
    const { leg, isAtSea } = this.strips[row]!, data = this.table.image.data as Float32Array, { r, g, b } = colorOf(look.color);
    const o = row * TEXELS * 4, last = look.knots.at(-1) ?? 0;
    data.set([r, g, b, look.opacity, look.width, leg.length, STYLES[look.evidence], look.blank, look.tone, (row * 0.618) % 1, Number(leg.open[0]) + 2 * Number(leg.open[1]) + 4 * Number(isAtSea), leg.spare], o);
    for (let k = 0; k < KNOTS; k++) data.set([look.knots[k * 2] ?? 1e9, look.knots[k * 2 + 1] ?? last], o + 12 + k * 2);
    this.table.needsUpdate = true;
  }

  /** `perKbd` is the width of one thousand barrels a day in pixels, `gap` the space between ribbons in thousand barrels a day. */
  update(frame: Frame, shown: number, perKbd: number, gap: number) {
    keepBeat(frame);
    const { uniforms: u } = this, { hex, terminal, fundamentals, flows } = frame.mix;
    u.uShown.value = shown;
    u.uPerKbd.value = perKbd;
    u.uGap.value = (gap * perKbd) / 2;
    u.uSpare.value = (1 - appear(frame.scale, FROM.largeRefineries)) * hex;
    // High enough for the trees, which shrink on the ground as the reader comes closer.
    u.uLift.value = unitKm(frame.scale) * 0.05;
    u.uModes.value = [hex, terminal, fundamentals, flows];
    if (this.meshes[0]) this.meshes[0].visible = frame.quality !== "low";
    // three.js sorts by the innermost group, so a group inside a layer's group has to repeat its order.
    const { parent } = this.object;
    if (parent && (parent as Group).isGroup) this.object.renderOrder = parent.renderOrder;
  }

  dispose() {
    for (const mesh of this.meshes) mesh.geometry.dispose();
    this.body.dispose();
    this.shadow.dispose();
    this.table.dispose();
    this.object.clear();
  }
}

const colors = new Map<string, Color>();
const colorOf = (hex: string) => { let c = colors.get(hex); if (!c) colors.set(hex, (c = new Color(hex))); return c; };

/** Positions along a leg where the strip has a section. */
function sections({ points, along }: Leg, isAtSea: boolean): number[] {
  if (!isAtSea) return points.map((_, i) => i);
  // Go on while the straight piece from the last section stays close to every point it leaves out.
  const kept = [0];
  for (let i = 2; i < points.length; i++) {
    const from = kept.at(-1)!, a = points[from]!, b = points[i]!, long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    let off = 0;
    for (let k = from + 1; k < i; k++) off = Math.max(off, Math.abs((points[k]![0] - a[0]) * (b[1] - a[1]) - (points[k]![1] - a[1]) * (b[0] - a[0])) / long);
    if (off > SEA_BEND || along[i]! - along[from]! > SEA_KM) kept.push(i - 1);
  }
  return [...kept, points.length - 1];
}

function build(strips: readonly Strip[]): BufferGeometry {
  const values: number[] = [], index: number[] = [];
  strips.forEach(({ leg, isAtSea }, row) => {
    // On land the ground bends under a wide ribbon, so its middle gets a corner of its own.
    const sides = isAtSea ? [1, -1] : [1, 0, -1], rows = sections(leg, isAtSea), first = values.length / STRIDE;
    rows.forEach((i, r) => {
      const [x, y] = leg.points[i]!, [dx, dy] = headingAt(leg.points, i);
      for (const side of sides) values.push(x, y, -dy, dx, leg.along[i]!, side, row);
      if (r === 0) return;
      for (let s = 0; s < sides.length - 1; s++) {
        const d = first + r * sides.length + s, a = d - sides.length;
        index.push(a, a + 1, d + 1, a, d + 1, d);
      }
    });
  });
  const g = new BufferGeometry(), data = new Float32Array(values), count = values.length / STRIDE;
  const part = (from: number, size: number) => {
    const out = new Float32Array(count * size);
    for (let i = 0; i < count; i++) for (let k = 0; k < size; k++) out[i * size + k] = data[i * STRIDE + from + k]!;
    return new BufferAttribute(out, size);
  };
  g.setAttribute("spot", part(0, 2));
  g.setAttribute("left", part(2, 2));
  g.setAttribute("place", part(4, 3));
  g.setIndex(count > 65535 ? new BufferAttribute(new Uint32Array(index), 1) : new BufferAttribute(new Uint16Array(index), 1));
  return g;
}
