import {
  BufferAttribute, Color, CustomBlending, DstColorFactor, DynamicDrawUsage, InstancedBufferGeometry, InstancedInterleavedBuffer, InterleavedBufferAttribute, Mesh,
  Group, OneFactor, ShaderMaterial, Vector2, ZeroFactor,
} from "three";
import { appear } from "../engine/detail";
import { LAYERS } from "../engine/layers";
import { SHADING, shared } from "../engine/shading";
import type { Frame, Ground } from "../engine/types";

/** x, y and both ground heights, then radius in km, strength, the share of the radius that the plant itself covers, and the height of its plates in km. */
const STRIDE = 8;
/** A little deeper than the lamps: light loses its yellow on dark soil. */
const WARM = "#ffa84c";
/** Shine of the land and of the air: around a plant, on plates that it stands on, and under a thing without plates. */
const LAND = { power: 1.5, plates: 0.34, under: 0.2 }, AIR = { power: 0.4, plates: 0.06, under: 0.2 };
/** Share of this light that is left close up. There the lamps themselves are to be seen, and the plant must stay brighter than the land beside it. */
const CLOSE = 0.55;

/** Light at a distance from the plant, from 1 in the middle to 0 at the edge. Falls off fast at first and then slowly, so nobody sees where it ends. */
export const fall = (d: number) => (d >= 1 ? 0 : (0.62 * Math.exp(-d * d * 9) + 0.38 * Math.exp(-d * d * 2.6)) * (1 - d * d) ** 2);
/** The part of the radius outside which a light of this strength is too weak to see. Leaving that out saves a third of the pixels. */
export const seen = (strength: number) => Math.min(1, Math.max(0.3, 0.89 + 0.08 * Math.log(strength)));

const VERTEX = /* glsl */ `
${SHADING}
attribute vec2 corner;
attribute vec4 aAt, aLight;
uniform vec2 uCss, uInside;
uniform float uShown;
varying vec2 vAt;
flat varying vec4 vLight; // strength, share that the plant covers, light inside it, 1 for a plant on plates

void main() {
  float far = smoothstep(0.55, 1.15, distance(aAt.xy, uFocus) / uReach);
  vLight = vec4(aLight.y * uShown * (1.0 - far * 0.85), aLight.z, aLight.w > 0.0 ? uInside.x : uInside.y, step(1e-6, aLight.w));
  vAt = corner * clamp(0.89 + 0.08 * log(max(vLight.x, 1e-3)), 0.3, 1.0); // The same rule as in \`seen\`.
  vec3 world = vec3(aAt.xy + vAt * aLight.x, (mix(aAt.z, aAt.w, uDetail) + aLight.w) * uRelief);
  vec4 eye = viewMatrix * vec4(world, 1.0);
  gl_Position = projectionMatrix * eye;
  // A few pixels nearer, in depth only: steps between tiles do not cut the light, mountains do. Raised to the plates it needs
  // less of that, and must have less: it would else lie on the roofs of the tanks.
  float perKm = projectionMatrix[1][1] * uCss.y * 0.5 / -eye.z, close = eye.z + max(5.0 - aLight.w * perKm, 1.2) / perKm;
  gl_Position.z = (projectionMatrix[2][2] * close + projectionMatrix[3][2]) / -close * gl_Position.w;
  if (vLight.x < 0.004) gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
}`;

const FRAGMENT = /* glsl */ `
${SHADING}
uniform vec3 uWarm;
uniform float uPower, uClose;
varying vec2 vAt;
flat varying vec4 vLight;

void main() {
  float r = length(vAt), d = r * r;
  if (d > 1.0) discard;
  float light = (0.62 * exp(-d * 9.0) + 0.38 * exp(-d * 2.6)) * (1.0 - d) * (1.0 - d) * vLight.x;
  // The plant has lamps of its own, so most of this light starts at its edge. Around plates it rises slowly, or a bright ring would show.
  light *= mix(vLight.z, 1.0 - 0.05 * vLight.w, smoothstep((0.4 + 0.15 * vLight.w) * vLight.y, (1.1 + 0.3 * vLight.w) * vLight.y, r));
  // A little grain hides the steps between dark tones.
  gl_FragColor = vec4(uWarm * light * uPower * uClose + (hash2(gl_FragCoord.xy) - 0.5) * 0.006 * step(0.004, light), 1.0);
}`;

/**
 * Light that the plants throw on the land around them, on their own plates, and into the air above. From far away it joins
 * into the glow of the industrial coasts. Two draw calls for the whole country.
 */
export class Glow {
  readonly object = new Group();
  private readonly data: Float32Array;
  private readonly buffer: InstancedInterleavedBuffer;
  private readonly geometry = new InstancedBufferGeometry();
  private readonly uniforms = { ...shared, uCss: { value: new Vector2(1, 1) }, uShown: { value: 1 }, uClose: { value: 1 }, uWarm: { value: new Color().setStyle(WARM, "srgb-linear") } };
  private readonly materials: ShaderMaterial[];
  private used = 0;
  private isStale = true;

  constructor(readonly capacity: number) {
    // The light lies on the land and under the pipelines: their colour names a product, so it must stay what it is.
    this.object.renderOrder = Object.keys(LAYERS).indexOf("pipelines") - 0.4;
    this.data = new Float32Array(Math.max(capacity, 1) * STRIDE);
    this.buffer = new InstancedInterleavedBuffer(this.data, STRIDE, 1).setUsage(DynamicDrawUsage);
    const { geometry, uniforms } = this;
    geometry.setAttribute("corner", new BufferAttribute(new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), 2));
    geometry.setIndex(new BufferAttribute(new Uint16Array([0, 1, 2, 0, 2, 3]), 1));
    geometry.setAttribute("aAt", new InterleavedBufferAttribute(this.buffer, 4, 0));
    geometry.setAttribute("aLight", new InterleavedBufferAttribute(this.buffer, 4, 4));
    // The first pass multiplies, so fields and streets show in the light. The second adds the shine of the air.
    this.materials = [{ ...LAND, src: DstColorFactor }, { ...AIR, src: OneFactor }].map(({ power, plates, under, src }) => new ShaderMaterial({
      uniforms: { ...uniforms, uPower: { value: power }, uInside: { value: new Vector2(plates, under) } }, vertexShader: VERTEX, fragmentShader: FRAGMENT, transparent: true, depthWrite: false,
      blending: CustomBlending, blendSrc: src, blendDst: OneFactor, blendSrcAlpha: ZeroFactor, blendDstAlpha: OneFactor,
    }));
    this.materials.forEach((material, i) => {
      const mesh = new Mesh(geometry, material);
      mesh.frustumCulled = false;
      mesh.renderOrder = i;
      this.object.add(mesh);
    });
  }

  /** Begin a new set of lights. */
  start() { this.used = 0; this.isStale = true; }

  /**
   * `covered` is the half-width of the plant, in km like `radius`. `rise` is the height of the plates that it stands on: they
   * are then lit as well, and the plant looks lit from within. Without it the light stays on the land around a thing.
   */
  add(x: number, y: number, { z0, z1 }: Ground, radius: number, strength: number, covered: number, rise = 0) {
    if (this.used >= this.capacity || strength <= 0) return;
    const { data } = this, at = this.used++ * STRIDE;
    data[at] = x; data[at + 1] = y; data[at + 2] = z0; data[at + 3] = z1; data[at + 4] = radius; data[at + 5] = strength; data[at + 6] = covered / radius; data[at + 7] = rise;
  }

  /** Where plants stand close together their lights would add up to a blaze. Each one gives way to what its neighbours already give: `by` says how much. */
  finish(by = 2.6) {
    const { data, used } = this, given = new Float32Array(used);
    for (let i = 0; i < used; i++) for (let j = 0; j < used; j++) {
      if (i === j) continue;
      const a = i * STRIDE, b = j * STRIDE, dx = data[a]! - data[b]!, dy = data[a + 1]! - data[b + 1]!, reach = data[b + 4]!, square = dx * dx + dy * dy;
      if (square < reach * reach) given[i]! += data[b + 5]! * fall(Math.sqrt(square) / reach);
    }
    for (let i = 0; i < used; i++) data[i * STRIDE + 5]! /= 1 + by * given[i]!;
  }

  update({ camera, scale }: Frame, shown: number) {
    this.object.visible = shown > 0.004 && this.used > 0;
    if (!this.object.visible) return;
    this.uniforms.uCss.value.set(camera.width, camera.height);
    this.uniforms.uShown.value = shown;
    this.uniforms.uClose.value = 1 - (1 - CLOSE) * appear(scale, 6);
    if (!this.isStale) return;
    this.isStale = false;
    this.geometry.instanceCount = this.used;
    this.buffer.clearUpdateRanges();
    this.buffer.addUpdateRange(0, this.used * STRIDE);
    this.buffer.needsUpdate = true;
  }

  dispose() {
    this.geometry.dispose();
    this.materials.forEach((m) => m.dispose());
  }
}
