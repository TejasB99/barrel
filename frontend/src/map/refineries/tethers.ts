import { BufferAttribute, Color, CustomBlending, DynamicDrawUsage, InstancedBufferGeometry, InstancedInterleavedBuffer, InterleavedBufferAttribute, Mesh, OneFactor, OneMinusSrcAlphaFactor, ShaderMaterial, Vector2 } from "three";
import { SHADING, shared } from "../engine/shading";
import type { Frame, Ground } from "../engine/types";

/** x, y and both ground heights at each end, then strength and the share of the way that the miniature covers. */
const STRIDE = 10;

const VERTEX = /* glsl */ `
${SHADING}
attribute vec2 corner;
attribute vec4 aFrom, aTo;
attribute vec2 aLook;
uniform vec2 uCss;
uniform float uShown;
varying vec2 vAt, vWorld;
flat varying float vLong, vAlpha;

void main() {
  vAt = vWorld = vec2(0.0); vLong = 0.0; vAlpha = aLook.x * uShown;
  gl_Position = vec4(0.0, 0.0, 2.0, 1.0);
  if (vAlpha < 0.004) return;
  vec4 a = viewMatrix * vec4(aFrom.xy, mix(aFrom.z, aFrom.w, uDetail) * uRelief, 1.0), b = viewMatrix * vec4(aTo.xy, mix(aTo.z, aTo.w, uDetail) * uRelief, 1.0);
  vec4 p = projectionMatrix * a, q = projectionMatrix * b;
  vec2 half_ = 0.5 * uCss, from = p.xy / p.w * half_, to = q.xy / q.w * half_, way = to - from;
  float full = length(way), left = aLook.y * full;
  if (full < left + 3.0) return;
  vec2 dir = way / full, side = vec2(-dir.y, dir.x);
  // From the edge of the miniature to the true position, with room for the dot there.
  vLong = full - left;
  vAt = vec2(mix(-1.5, vLong + 4.0, corner.x), corner.y * 4.0);
  vec2 at = from + dir * (left + vAt.x) + side * vAt.y;
  vec4 eye = mix(a, b, clamp((left + vAt.x) / full, 0.0, 1.0));
  vWorld = mix(aFrom.xy, aTo.xy, corner.x);
  float perKm = projectionMatrix[1][1] * uCss.y * 0.5 / -eye.z, near = eye.z + 6.0 / perKm;
  vec4 clip = projectionMatrix * eye;
  gl_Position = vec4(at / half_ * clip.w, (projectionMatrix[2][2] * near + projectionMatrix[3][2]) / -near * clip.w, clip.w);
}`;

const FRAGMENT = /* glsl */ `
${SHADING}
uniform vec3 uInk, uDark;
uniform vec2 uCss;
varying vec2 vAt, vWorld;
flat varying float vLong, vAlpha;

void main() {
  float sharp = uCanvas.x / uCss.x, end = length(vAt - vec2(vLong, 0.0));
  float along = vAt.x >= 0.0 && vAt.x <= vLong ? 1.0 : 0.0;
  float line = clamp(0.5 - (abs(vAt.y) - 0.45) * sharp, 0.0, 1.0) * along * 0.55, dot_ = clamp(0.5 - (end - 1.4) * sharp, 0.0, 1.0) * 0.85;
  float dark = max((1.0 - smoothstep(0.4, 2.2, abs(vAt.y))) * along * 0.5, (1.0 - smoothstep(1.3, 3.2, end)) * 0.6);
  float ink = max(line, dot_), a = (ink + (1.0 - ink) * dark) * vAlpha;
  if (a < 0.004) discard;
  vec4 light = linearToOutputTexel(vec4(mix(uInk, haze(uInk, vWorld), uRelief), 1.0)), shade_ = linearToOutputTexel(vec4(uDark, 1.0));
  gl_FragColor = vec4((light.rgb * ink + shade_.rgb * (1.0 - ink) * dark) * vAlpha, a);
}`;

/**
 * Fine lines from miniatures that had to step aside to the places where the real plants stand, marked by a dot. They are
 * quieter than the lines of the names, so nobody takes one for the other.
 */
export class Tethers {
  readonly object: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  private readonly data: Float32Array;
  private readonly buffer: InstancedInterleavedBuffer;
  private used = 0;
  private isStale = true;

  constructor(readonly capacity: number, order = 0) {
    this.data = new Float32Array(Math.max(capacity, 1) * STRIDE);
    this.buffer = new InstancedInterleavedBuffer(this.data, STRIDE, 1).setUsage(DynamicDrawUsage);
    const geometry = new InstancedBufferGeometry();
    geometry.setAttribute("corner", new BufferAttribute(new Float32Array([0, -1, 1, -1, 1, 1, 0, 1]), 2));
    geometry.setIndex(new BufferAttribute(new Uint16Array([0, 1, 2, 0, 2, 3]), 1));
    geometry.setAttribute("aFrom", new InterleavedBufferAttribute(this.buffer, 4, 0));
    geometry.setAttribute("aTo", new InterleavedBufferAttribute(this.buffer, 4, 4));
    geometry.setAttribute("aLook", new InterleavedBufferAttribute(this.buffer, 2, 8));
    this.object = new Mesh(geometry, new ShaderMaterial({
      uniforms: { ...shared, uCss: { value: new Vector2(1, 1) }, uShown: { value: 1 }, uInk: { value: new Color("#b4bcc2") }, uDark: { value: new Color("#05080b") } },
      vertexShader: VERTEX, fragmentShader: FRAGMENT, transparent: true, depthWrite: false, blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor,
    }));
    this.object.frustumCulled = false;
    this.object.renderOrder = order;
  }

  /** Begin a new set of lines. */
  start() { this.used = 0; this.isStale = true; }

  /** `covered` is the share of the way, from the first end, that lies under the miniature. */
  add(x: number, y: number, ground: Ground, tx: number, ty: number, trueGround: Ground, strength: number, covered: number) {
    if (this.used >= this.capacity) return;
    const { data } = this, at = this.used++ * STRIDE;
    data[at] = x; data[at + 1] = y; data[at + 2] = ground.z0; data[at + 3] = ground.z1;
    data[at + 4] = tx; data[at + 5] = ty; data[at + 6] = trueGround.z0; data[at + 7] = trueGround.z1;
    data[at + 8] = strength; data[at + 9] = covered;
  }

  update({ camera }: Frame, shown: number) {
    const { object } = this, { uniforms } = object.material;
    object.visible = shown > 0.004 && this.used > 0;
    if (!object.visible) return;
    uniforms.uCss!.value.set(camera.width, camera.height);
    uniforms.uShown!.value = shown;
    if (!this.isStale) return;
    this.isStale = false;
    object.geometry.instanceCount = this.used;
    this.buffer.clearUpdateRanges();
    this.buffer.addUpdateRange(0, this.used * STRIDE);
    this.buffer.needsUpdate = true;
  }

  dispose() {
    this.object.geometry.dispose();
    this.object.material.dispose();
  }
}
