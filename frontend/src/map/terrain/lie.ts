import {
  LinearFilter, LinearMipmapLinearFilter, Mesh, NoColorSpace, OrthographicCamera, PlaneGeometry, RedFormat, Scene, ShaderMaterial, Texture, Vector2,
  WebGLRenderTarget, type WebGLRenderer,
} from "three";
import { mapPicture } from "@/api/files";
import { FROM, appear, groupKm, refineryKm } from "../engine/detail";
import { EXTENT, LARGE, SMALL } from "../engine/geo";
import { shared } from "../engine/shading";
import type { Frame } from "../engine/types";
import { ease } from "./cells";
import { CLEAR, type Clearings } from "./clearings";
import { real } from "./glsl";
import { compileFor } from "./patterns";

/** White in `heights.webp`, in km. The same number as `TOP` in `tools/hexworld/heights.py`. */
const TOP = 4.4;
/** Steepest real slope the light picture tells apart. */
const STEEP = 0.36;
/** How tall the ranges are drawn when their shadows are worked out. The sun is low, so this sets the length of the shadows. */
const TALL = 13;
const WIDTH = 2048, HEIGHT = Math.round((WIDTH * (EXTENT.y1 - EXTENT.y0)) / (EXTENT.x1 - EXTENT.x0));

/** Facets along one side of a hexagon of mountains. Each net splits every facet of the one before into four. */
export const NETS = [2, 4, 8, 16] as const;
/** A facet splits when its side grows past this many pixels. Close up facets may be larger: there they are small on the ground anyway. */
const facetPixels = (scale: number) => 10.5 * (1 + 1.1 * ease(Math.min(Math.max(Math.log(scale / 3) / Math.log(3.4), 0), 1)));

/** The net for a scale, and how far its facets have split from those of the net before: 0 looks exactly like that one. */
export function facets(scale: number, radius: number): { n: (typeof NETS)[number]; split: number } {
  const most = facetPixels(scale), n = NETS.find((sides) => (scale * radius) / sides < most) ?? NETS.at(-1)!;
  if (n === NETS[0]) return { n, split: 1 };
  return { n, split: ease(Math.min(Math.max(((scale * radius) / n / most - 0.5) / 0.25, 0), 1)) };
}

/** Large hexagons keep the net of this scale when the reader comes closer. By then they only remain abroad. */
export const LARGE_UNTIL = 4;

/** Ranges stand taller still when seen from far away, or they would be a pixel high. Close up they are lower than the scale of heights asks for, or every slope would be a cliff. */
export const taller = (scale: number) => 0.15 + 0.7 / scale - 0.4 * ease(Math.min(Math.max(Math.log(scale / 1.2) / Math.log(4), 0), 1));

/**
 * What low ranges such as the Appalachians get on top of that, or nobody would see them from far away. Close up it falls: the
 * narrow desert ranges would else stand up like thumbs.
 */
export const lowRanges = (scale: number) => 2.5 - 1.5 * ease(Math.min(Math.max(Math.log(scale / 0.8) / Math.log(4), 0), 1));

/** The real shape of the land, for every shader that draws ground or stands something on it. */
export interface Lie {
  /** Goes with `LIE`. */
  readonly uniforms: ReturnType<typeof uniformsOf>;
  /** Settles when the pictures behind the uniforms are there. */
  readonly ready: Promise<void>;
  update(frame: Frame): void;
  dispose(): void;
}

const uniformsOf = (heights: Texture, light: Texture, clear: Texture) => ({
  uHeights: { value: heights }, uLie: { value: light }, uClear: { value: clear },
  uTaller: { value: 1 },
  uLow: { value: 2.5 },
  /** Side of a facet in km, on large and on small hexagons. */
  uFacets: { value: new Vector2(6, 2) },
  /** How far the mountains stand, 0 to 1. */
  uRanges: { value: 1 },
  /** How far the trees have grown, 0 to 1. The ground under them then lies in their shade. */
  uTrees: { value: 0 },
  /** Radius in km of a refinery with 300,000 barrels a day, and of a regional tank group. */
  uSites: { value: new Vector2() },
});

/** Fill `heights` with the picture that `tools/hexworld/heights.py` makes. */
async function load(heights: Texture) {
  const answer = await mapPicture("hex/heights.webp");
  if (!answer.ok) throw new Error(`Could not load the heights of the mountains (${answer.status}).`);
  heights.image = await createImageBitmap(await answer.blob(), { imageOrientation: "flipY", colorSpaceConversion: "none", premultiplyAlpha: "none" });
  heights.needsUpdate = true;
}

/**
 * Works out once, on the graphics chip, how the evening light falls on the land: the slope of the ground, the shadow that
 * a range throws, and how open the sky is. So a view of a thousand mountains needs no shadow map.
 */
async function light(renderer: WebGLRenderer, heights: Texture, target: WebGLRenderTarget) {
  const material = new ShaderMaterial({ uniforms: { uHeights: { value: heights }, uSun: shared.uSun }, vertexShader: VERTEX, fragmentShader: LIGHT, depthTest: false, depthWrite: false });
  const plane = new PlaneGeometry(2, 2), mesh = new Mesh(plane, material), scene = new Scene().add(mesh), camera = new OrthographicCamera();
  mesh.frustumCulled = false;
  await Promise.all([load(heights), compileFor(target, renderer, scene)]);
  const before = renderer.getRenderTarget();
  renderer.setRenderTarget(target);
  renderer.render(scene, camera);
  renderer.setRenderTarget(before);
  plane.dispose();
  material.dispose();
}

export function createLie(renderer: WebGLRenderer, clearings: Clearings): Lie {
  const target = new WebGLRenderTarget(WIDTH, HEIGHT, { minFilter: LinearMipmapLinearFilter, magFilter: LinearFilter, generateMipmaps: true, depthBuffer: false });
  const heights = new Texture();
  heights.format = RedFormat;
  heights.colorSpace = NoColorSpace;
  heights.flipY = false;
  heights.minFilter = LinearMipmapLinearFilter;
  heights.magFilter = LinearFilter;
  const uniforms = uniformsOf(heights, target.texture, clearings.texture);
  const side = (scale: number, { radius }: { radius: number }) => { const { n, split } = facets(scale, radius); return (radius / n) * (2 - split); };
  return {
    uniforms, ready: light(renderer, heights, target),
    update({ scale, shown }) {
      uniforms.uTaller.value = taller(scale);
      uniforms.uLow.value = lowRanges(scale);
      uniforms.uFacets.value.set(side(Math.min(scale, LARGE_UNTIL), LARGE), side(scale, SMALL));
      uniforms.uRanges.value = shown("relief");
      uniforms.uTrees.value = shown("plants") * appear(scale, FROM.trees);
      uniforms.uSites.value.set(refineryKm(scale) / 2, groupKm(scale) / 2);
    },
    dispose() { heights.dispose(); target.dispose(); },
  };
}

const HEIGHTS = /* glsl */ `
uniform sampler2D uHeights;
const vec2 WORLD = vec2(${real(EXTENT.x1 - EXTENT.x0)}, ${real(EXTENT.y1 - EXTENT.y0)});
/** Real height in km, \`p\` counted from the south-west corner. Each step of \`lod\` averages twice as wide, from 2 km on. */
float height(vec2 p, float lod) { return textureLod(uHeights, p / WORLD, lod).r * ${real(TOP)}; }
`;

/** Close up, single pixels of the pictures would show as squares on the ground. */
const SMOOTH = /* glsl */ `
/** A smooth mean of sixteen pixels, from four reads between them (a cubic B-spline). */
vec4 smoothly(sampler2D picture, vec2 uv) {
  vec2 size = vec2(textureSize(picture, 0)), p = uv * size - 0.5, f = fract(p), g = 1.0 - f;
  vec2 a = g * g * g / 6.0, b = (4.0 - 6.0 * f * f + 3.0 * f * f * f) / 6.0, d = f * f * f / 6.0, low = a + b, high = 1.0 - low;
  vec2 one = (p - f - 0.5 + b / low) / size, two = (p - f + 1.5 + d / high) / size;
  return low.y * (low.x * textureLod(picture, one, 0.0) + high.x * textureLod(picture, vec2(two.x, one.y), 0.0))
    + high.y * (low.x * textureLod(picture, vec2(one.x, two.y), 0.0) + high.x * textureLod(picture, two, 0.0));
}
`;

/** Goes after `TERRAIN` in a shader. */
export const LIE = /* glsl */ `
${HEIGHTS}
${SMOOTH}
${CLEAR}
uniform sampler2D uLie;
uniform float uTaller, uLow, uRanges, uTrees;
uniform vec2 uFacets;
float realAt(vec2 world, float lod) { return height(world - ORIGIN, lod); }
/** Light that is left on the ground of a wood. \`trees\` is the share of ground under trees. */
float floorLight(float trees) { return 1.0 - 0.42 * uTrees * smoothstep(0.12, 0.62, trees); }

/** Real slope to the east and to the north, share of the sun that arrives (0 in the shadow of a range), openness to the sky. */
vec4 lieOf(vec4 v) { return vec4((v.xy * 2.0 - 1.0) * ${real(STEEP)}, mix(1.0, v.z, uRanges), v.w); }
/** For corners: one quick read. */
vec4 lieAt(vec2 world) { return lieOf(textureLod(uLie, (world - ORIGIN) / WORLD, 0.0)); }
/** 1 from the scale on at which a pixel of the light picture covers several on the screen. */
float closeUp() { return smoothstep(1.6, 2.4, uScale); }
/** For a flat surface: the mean over a pixel from far away, and without squares close up. */
vec4 lieSeen(vec2 world) {
  vec2 uv = (world - ORIGIN) / WORLD;
  float near = closeUp();
  vec4 v = near < 1.0 ? texture(uLie, uv) : vec4(0.0);
  return lieOf(near > 0.0 ? mix(v, smoothly(uLie, uv), near) : v);
}

/**
 * Spurs and gullies that run down a slope: 1 on a spur, 0 in a gully. The heights in the picture are too coarse for them.
 * Every cell of a net draws its own stripes along the slope, and neighbours blend. \`wide\` is the way between two spurs in km.
 */
float spursAt(vec2 p, vec2 slope, float wide) {
  vec2 side = vec2(-slope.y, slope.x) / max(length(slope), 1e-4), q = p / (1.4 * wide), cell = floor(q), sum = vec2(1e-5, 0.0);
  for (int k = 0; k < 9; k++) {
    vec2 c = cell + vec2(k % 3 - 1, k / 3 - 1);
    uvec2 id = uvec2(ivec2(c) + 8192);
    vec2 d = q - c - vec2(random(id, 61u), random(id, 62u));
    float a = 8.7964594 * dot(d, side);
    sum += exp(-2.5 * dot(d, d)) * vec2(cos(a), sin(a));
  }
  return 1.0 - abs(atan(sum.y, sum.x)) / 3.1415927;
}

/**
 * Height in km of the mountains on one tile. What stands above the land around it is drawn taller. The mountain sinks into
 * its tile towards the sides where the range ends, along rivers and around sites. \`at\` is the place from the middle of
 * the tile, \`ground\` the height of its flat top, \`facet\` the side of a facet in km.
 */
float sheetAt(vec2 world, vec2 at, float radius, uint ends, float ground, float facet) {
  float lod = max(log2(facet / 2.0) - 0.4, 0.0), near = smoothstep(3.0, 2.0, facet), low = ground - 0.6, around = realAt(world, 5.0), h = realAt(world, lod), broad = realAt(world, lod + 1.7);
  // A mountain that stands alone is lower and rounder than one in a range, or it would be a pillar. It meets the range beside it at one height.
  vec3 out_ = vec3(dot(at, D0), dot(at, D1), dot(at, D2)) / (radius * 0.8660254), endA = flagsOf(ends), endB = flagsOf(ends >> 3);
  vec3 a = smoothstep(0.0, 0.7, 1.0 - out_), b = smoothstep(0.0, 0.7, 1.0 + out_), joinA = mix(a, vec3(1.0), endA), joinB = mix(b, vec3(1.0), endB);
  float alone = smoothstep(2.0, 6.0, dot(endA + endB, vec3(1.0))) * joinA.x * joinA.y * joinA.z * joinB.x * joinB.y * joinB.z;
  // The picture holds heights in steps of 17 m. On low hills these would show as terraces, so there the smooth mean counts.
  float even = max(near, smoothstep(9.0, 5.0, facet) * smoothstep(0.55, 0.2, abs(h - around)));
  if (even > 0.0) h = mix(h, smoothly(uHeights, (world - ORIGIN) / WORLD).r * ${real(TOP)}, even);
  // Ridges and valleys get more edge than the picture keeps, so a range has spurs and not only a back. A lone summit gets no
  // more than a ridge, or it would be a needle.
  h += clamp(0.65 * (h - broad), -0.17, 0.17);
  if (near > 0.0) {
    // Large spurs first. Close up, small ones run down their sides.
    vec2 slope = lieAt(world).xy;
    float steep = smoothstep(0.015, 0.14, length(slope));
    for (int i = 0; i < (facet < 1.3 ? 2 : 1); i++) {
      float wide = i == 0 ? 6.0 : 2.6;
      h += steep * 0.043 * wide * (1.0 - smoothstep(0.25 * wide, 0.5 * wide, facet)) * (spursAt(world + 311.0 * float(i), slope, wide) - 0.5);
    }
  }
  h = mix(h, broad, 0.85 * alone);
  // Low ranges get a larger share than high ones.
  // The first half km stays in the tile: a hill that hardly rises would only be a stain on it.
  float rise = h - around, z = 8.0 * (h + rise * (uTaller + uLow * exp(-rise * rise / 0.13))) - 0.5;
  a = mix(vec3(1.0), a, endA);
  b = mix(vec3(1.0), b, endB);
  vec3 clear = clearAt(world);
  float high = max(z - low, 0.0), stands = a.x * a.y * a.z * b.x * b.y * b.z * uRanges * (1.0 - siteIn(clear, 0.0, 1.9)) * (1.0 - 0.9 * smoothstep(0.35, 0.9, clear.x));
  return low + high / (1.0 + alone * high / 2.6) * stands + min(z - low, 0.0);
}
`;

const VERTEX = /* glsl */ `varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

const LIGHT = /* glsl */ `
${HEIGHTS}
uniform vec3 uSun;
varying vec2 vUv;
void main() {
  vec2 p = vUv * WORLD;
  float h = height(p, 0.4);
  // The picture holds heights in steps of 17 m. Measured over a ring, the slope does not show them.
  vec2 slope = vec2(0.0);
  for (int i = 0; i < 8; i++) {
    vec2 way = vec2(cos(0.7853982 * float(i)), sin(0.7853982 * float(i)));
    slope += way * height(p + way * 2.8, 0.7) / (4.0 * 2.8);
  }
  // Walk towards the sun. Whatever stands above the ray hides it; far ridges have a softer edge.
  vec2 way = normalize(uSun.xy);
  float climb = uSun.z / length(uSun.xy) / ${real(TALL)}, lit = 1.0;
  for (int i = 1; i <= 26; i++) {
    float d = 1.5 * float(i) * (1.0 + 0.035 * float(i));
    float over = height(p + way * d, 0.4 + 0.05 * float(i)) - h - d * climb;
    lit = min(lit, 1.0 - clamp(over / (0.03 + 0.010 * d), 0.0, 1.0));
  }
  // A valley is darker than the ridges beside it. A low hill near a high range is not in a valley.
  float open = 0.5 + 1.1 * (h - height(p, 3.2)) + 0.7 * max(h - height(p, 5.0), -0.12);
  gl_FragColor = vec4(0.5 + 0.5 * clamp(slope / ${real(STEEP)}, -1.0, 1.0), lit, clamp(open, 0.0, 1.0));
}`;
