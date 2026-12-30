import {
  BufferAttribute, BufferGeometry, CustomBlending, LinearFilter, MaxEquation, Mesh, OneFactor, OrthographicCamera, Scene, ShaderMaterial,
  WebGLRenderTarget, type Texture, type WebGLRenderer,
} from "three";
import { EXTENT, type XY } from "../engine/geo";
import { compileFor } from "./patterns";
import type { Course } from "./rivers";

const WIDTH = 2048, HEIGHT = Math.round((WIDTH * (EXTENT.y1 - EXTENT.y0)) / (EXTENT.x1 - EXTENT.x0));
/** Distance in km up to which each kind of place is felt. A refinery counts in units of its own size. */
const RIVER = 9, SITE = 70, GROUP = 160;
/** From this rank on, a river is a small one. */
const SMALL_RANK = 5;

/** Ground under a refinery or another site, with its size against a refinery of 300,000 barrels a day at the present scale. */
export interface Site { at: XY; size: number }
/** What needs room. Only the kinds that changed are given, the others stay. A pipeline is cleared like a small river. */
export interface Room { rivers?: readonly Course[]; pipelines?: readonly (readonly XY[])[]; sites?: readonly Site[]; groups?: readonly XY[] }

/** One stroke of the picture: a piece of river, or a site as a piece without length. */
type Stroke = readonly [from: XY, to: XY, reach: number, channel: number];

/**
 * Where trees and mountains must make room: along rivers and the great pipelines, on the ground of refineries and other sites, and around the regional
 * tank groups. One picture of the map plane holds the distance to the nearest of each, so any shader can ask at any point.
 */
export class Clearings {
  private readonly target = new WebGLRenderTarget(WIDTH, HEIGHT, { minFilter: LinearFilter, magFilter: LinearFilter, generateMipmaps: false, depthBuffer: false });
  private readonly material = new ShaderMaterial({
    vertexShader: VERTEX, fragmentShader: FRAGMENT, depthTest: false, depthWrite: false, transparent: true,
    blending: CustomBlending, blendEquation: MaxEquation, blendSrc: OneFactor, blendDst: OneFactor,
  });
  private readonly scene = new Scene();
  private readonly camera = new OrthographicCamera();
  private readonly meshes = { rivers: this.mesh(), pipelines: this.mesh(), sites: this.mesh(), groups: this.mesh() };

  /** Settles when the picture can be drawn without holding up the page. */
  readonly ready: Promise<unknown>;

  constructor(private readonly renderer: WebGLRenderer) {
    this.ready = compileFor(this.target, renderer, this.scene);
  }

  get texture(): Texture { return this.target.texture; }

  /** Draw the picture again: when the map opens, when sites arrive or move, and when a product shows other tank groups. */
  draw({ rivers, pipelines, sites, groups }: Room) {
    if (rivers) this.put("rivers", rivers.flatMap(along));
    if (pipelines) this.put("pipelines", pipelines.flatMap((points) => along({ rank: SMALL_RANK, points })));
    if (sites) this.put("sites", sites.map(({ at, size }): Stroke => [at, at, SITE * size, 1]));
    if (groups) this.put("groups", groups.map((at): Stroke => [at, at, GROUP, 2]));
    const { renderer } = this, before = renderer.getRenderTarget(), alpha = renderer.getClearAlpha();
    renderer.setRenderTarget(this.target);
    renderer.setClearAlpha(0);
    renderer.clear();
    renderer.render(this.scene, this.camera);
    renderer.setClearAlpha(alpha);
    renderer.setRenderTarget(before);
  }

  dispose() {
    for (const { geometry } of Object.values(this.meshes)) geometry.dispose();
    this.target.dispose();
    this.material.dispose();
  }

  private mesh() {
    const mesh = new Mesh(new BufferGeometry(), this.material);
    mesh.frustumCulled = false;
    this.scene.add(mesh);
    return mesh;
  }

  private put(kind: keyof Room, strokes: readonly Stroke[]) {
    const mesh = this.meshes[kind], place = new Float32Array(strokes.length * 16), code = new Float32Array(strokes.length * 8), index = new Uint32Array(strokes.length * 6);
    strokes.forEach(([a, b, reach, channel], i) => {
      for (let k = 0; k < 4; k++) { place.set([a[0], a[1], b[0], b[1]], i * 16 + k * 4); code.set([reach, channel * 4 + k], i * 8 + k * 2); }
      index.set([0, 1, 2, 2, 1, 3].map((k) => i * 4 + k), i * 6);
    });
    mesh.geometry.dispose();
    mesh.geometry = new BufferGeometry();
    mesh.geometry.setAttribute("place", new BufferAttribute(place, 4));
    mesh.geometry.setAttribute("kind", new BufferAttribute(code, 2));
    mesh.geometry.setIndex(new BufferAttribute(index, 1));
    mesh.visible = strokes.length > 0;
  }
}

/** A river in pieces of a few km: shorter ones would not show in the picture. */
function along({ rank, points }: { rank: number; points: readonly XY[] }): Stroke[] {
  const strokes: Stroke[] = [], reach = RIVER * (rank < SMALL_RANK ? 1 : 0.72);
  let from = points[0]!;
  points.forEach((to, i) => {
    if (i === 0 || (i < points.length - 1 && Math.hypot(to[0] - from[0], to[1] - from[1]) < 3)) return;
    strokes.push([from, to, reach, 0]);
    from = to;
  });
  return strokes;
}

/** Reads the picture. Goes after `WORLD` and `ORIGIN`. */
export const CLEAR = /* glsl */ `
uniform sampler2D uClear;
uniform vec2 uSites;
/** What needs room near a point. x: a river or a great pipeline, 1 on it and 0 from ${RIVER} km on. y: a refinery or another site. z: a tank group. */
vec3 clearAt(vec2 world) { return textureLod(uClear, (world - ORIGIN) / WORLD, 0.0).rgb; }
/** 1 on the ground of a site or a tank group, 0 from \`times\` its radius on. \`margin\` widens it, in km. */
float siteIn(vec3 clear, float margin, float times) {
  vec2 km = (1.0 - clear.yz) * vec2(${SITE}.0, ${GROUP}.0), r = uSites + margin;
  vec2 on = (1.0 - smoothstep(r * 0.95, r * times, km)) * step(0.004, clear.yz);
  return max(on.x, on.y);
}
`;

const VERTEX = /* glsl */ `
attribute vec4 place;  // both ends of a piece of river, or twice the middle of a site
attribute vec2 kind;   // reach in km; channel * 4 + corner
varying vec2 vAt;
flat varying vec4 vPlace;
flat varying vec2 vKind;
void main() {
  int code = int(kind.y), corner = code & 3;
  vec2 along = place.zw - place.xy, way = length(along) > 0.0 ? normalize(along) : vec2(1.0, 0.0);
  vec2 end = (corner & 1) == 0 ? place.xy - way * kind.x : place.zw + way * kind.x;
  vAt = end + vec2(-way.y, way.x) * kind.x * ((corner & 2) == 0 ? -1.0 : 1.0);
  vPlace = place;
  vKind = vec2(kind.x, float(code >> 2));
  gl_Position = vec4((vAt - vec2(${EXTENT.x0}.0, ${EXTENT.y0}.0)) / vec2(${EXTENT.x1 - EXTENT.x0}.0, ${EXTENT.y1 - EXTENT.y0}.0) * 2.0 - 1.0, 0.0, 1.0);
}`;

const FRAGMENT = /* glsl */ `
varying vec2 vAt;
flat varying vec4 vPlace;
flat varying vec2 vKind;
void main() {
  vec2 ab = vPlace.zw - vPlace.xy, ap = vAt - vPlace.xy;
  float t = clamp(dot(ap, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0), near = max(1.0 - distance(ap, ab * t) / vKind.x, 0.0);
  gl_FragColor = vec4(vKind.y == 0.0 ? near : 0.0, vKind.y == 1.0 ? near : 0.0, vKind.y == 2.0 ? near : 0.0, 0.0);
}`;
