import {
  DataTexture, FloatType, LinearFilter, LinearMipmapLinearFilter, Mesh, NearestFilter, OrthographicCamera, PlaneGeometry, RepeatWrapping, Scene,
  ShaderMaterial, WebGLArrayRenderTarget, WebGLRenderTarget, type Texture, type WebGLRenderer,
} from "three";
import { random } from "./cells";

/** One layer for each kind of ground. */
export const PATTERN = { crop: 0, grass: 1, shrub: 2, desert: 3, canopy: 4, wetland: 5, urban: 6, ice: 7, rock: 8, water: 9, pivot: 10 } as const;
const NAMES = Object.keys(PATTERN);
/** Pixels along one side of a picture. */
export const SIZE = 512;
const NOISE = 256;

const P = PATTERN;
/** Reads the patterns in a fragment shader. */
export const SURFACE = /* glsl */ `
uniform highp sampler2DArray uPatterns;
/** The pattern of each cover, in the order of \`COVER\`. */
const int COVER_PATTERN[15] = int[15](${[P.rock, P.water, P.water, P.water, P.crop, P.grass, P.shrub, P.desert, P.canopy, P.canopy, P.canopy, P.wetland, P.urban, P.ice, P.rock].join(", ")});

/** One kind of ground. \`wide\` is the width in km that the picture covers there, \`px\` is km per pixel. */
vec4 pattern(vec2 uv, int layer, float wide, float px) { return textureLod(uPatterns, vec3(uv, layer), log2(px * ${SIZE}.0 / wide) - 0.2); }
`;

/**
 * Quiet surface patterns, drawn by the graphics chip once when the map loads.
 *
 * Each layer repeats without a seam. Red is tone (0.5 = no change), green and blue are the slope of the surface, alpha is
 * a mask: lamps in a city, open water in a marsh. A texture beats working the pattern out in every frame: it costs one
 * lookup, and the smaller copies the chip keeps of it fade fine lines out before they get thinner than a pixel, so
 * nothing shimmers while the map moves.
 *
 * Every layer has its own small program. One program for all of them takes the compiler on Windows a minute.
 */
export function drawPatterns(renderer: WebGLRenderer): Picture {
  const target = new WebGLArrayRenderTarget(SIZE, SIZE, NAMES.length, {
    minFilter: LinearMipmapLinearFilter, magFilter: LinearFilter, wrapS: RepeatWrapping, wrapT: RepeatWrapping,
    generateMipmaps: true, depthBuffer: false,
  });
  return { texture: target.texture, ready: draw(renderer, target), dispose: () => target.dispose() };
}

/** A picture that the graphics chip draws while the map loads. Shaders may point at it before it is ready. */
export interface Picture { readonly texture: Texture; readonly ready: Promise<void>; dispose(): void }

/**
 * Build the programs that will draw into a picture, without holding up the page. three.js has other programs for pictures
 * than for the screen. If the picture is not set first, it builds the wrong ones now and the right ones while the page waits.
 */
export function compileFor(picture: WebGLRenderTarget, renderer: WebGLRenderer, scene: Scene): Promise<unknown> {
  const before = renderer.getRenderTarget();
  renderer.setRenderTarget(picture);
  const ready = renderer.compileAsync(scene, new OrthographicCamera());
  renderer.setRenderTarget(before);
  return ready;
}

async function draw(renderer: WebGLRenderer, target: WebGLArrayRenderTarget) {
  const shape = new WebGLRenderTarget(SIZE, SIZE, { type: FloatType, minFilter: NearestFilter, magFilter: NearestFilter, depthBuffer: false });
  const dice = new Uint8Array(NOISE * NOISE * 4);
  for (let i = 0; i < dice.length; i++) dice[i] = random(i, 7) * 256;
  const noise = new DataTexture(dice, NOISE, NOISE);
  noise.needsUpdate = true;
  const flat = { vertexShader: VERTEX, depthTest: false, depthWrite: false } as const;
  const plane = new PlaneGeometry(2, 2), camera = new OrthographicCamera();
  const picture = (material: ShaderMaterial) => {
    const scene = new Scene(), mesh = new Mesh(plane, material);
    mesh.frustumCulled = false;
    return scene.add(mesh);
  };
  const shapes = NAMES.map((name) => picture(new ShaderMaterial({
    ...flat, uniforms: { uDice: { value: noise } }, fragmentShader: `${TOOLS}\n${SHAPES[name as keyof typeof SHAPES]}\nvoid main() { gl_FragColor = vec4(pattern(vUv), 1.0); }`,
  })));
  const finish = picture(new ShaderMaterial({ ...flat, uniforms: { uShape: { value: shape.texture } }, fragmentShader: FINISH }));

  const everything = new Scene();
  shapes.forEach((s) => everything.add(s.children[0]!.clone()));
  everything.add(finish.children[0]!.clone());
  await compileFor(shape, renderer, everything);

  const before = renderer.getRenderTarget();
  shapes.forEach((scene, layer) => {
    renderer.setRenderTarget(shape);
    renderer.render(scene, camera);
    // The smaller copies are made after the last layer; until then each layer would redo them all.
    target.texture.generateMipmaps = layer === NAMES.length - 1;
    renderer.setRenderTarget(target, layer);
    renderer.render(finish, camera);
  });
  renderer.setRenderTarget(before);
  for (const scene of [...shapes, finish]) ((scene.children[0] as Mesh).material as ShaderMaterial).dispose();
  plane.dispose();
  shape.dispose();
  noise.dispose();
}

const VERTEX = /* glsl */ `varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

/** Turns heights into slopes. */
const FINISH = /* glsl */ `
uniform sampler2D uShape;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy);
  vec3 here = texelFetch(uShape, p, 0).rgb;
  float right = texelFetch(uShape, (p + ivec2(1, 0)) & ${SIZE - 1}, 0).r, up = texelFetch(uShape, (p + ivec2(0, 1)) & ${SIZE - 1}, 0).r;
  vec2 slope = clamp(vec2(here.r - right, here.r - up) * ${SIZE}.0, -1.0, 1.0);
  gl_FragColor = vec4(0.5 + 0.5 * clamp(here.g, -1.0, 1.0), 0.5 + 0.5 * slope, here.b);
}`;

const TOOLS = /* glsl */ `
uniform sampler2D uDice;
varying vec2 vUv;

/** Four numbers from 0 to 1 for one cell of a grid that repeats after n cells. */
vec4 dice(vec2 cell, vec2 n, int seed) {
  ivec2 c = ivec2(cell - n * floor(cell / n));
  return texelFetch(uDice, (c + seed * ivec2(37, 101)) & ${NOISE - 1}, 0);
}

/** Smooth noise from 0 to 1 with n cells across; it repeats at the edge. */
float noise(vec2 uv, vec2 n, int seed) {
  vec2 p = uv * n, i = floor(p), f = p - i;
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(dice(i, n, seed).r, dice(i + vec2(1.0, 0.0), n, seed).r, f.x), mix(dice(i + vec2(0.0, 1.0), n, seed).r, dice(i + 1.0, n, seed).r, f.x), f.y);
}
float cloud(vec2 uv, float n, int seed) {
  return 0.52 * noise(uv, vec2(n), seed) + 0.29 * noise(uv, vec2(2.0 * n), seed + 1) + 0.19 * noise(uv, vec2(4.0 * n), seed + 2);
}

/** Scattered points, n by n: distance to the nearest and to the second, in cells, and a number for the nearest. */
vec3 points(vec2 uv, float n, int seed) {
  vec2 p = uv * n, i = floor(p);
  vec3 best = vec3(9.0, 9.0, 0.0);
  for (int k = 0; k < 9; k++) {
    vec2 c = i + vec2(k % 3 - 1, k / 3 - 1);
    vec4 r = dice(c, vec2(n), seed);
    float d = distance(p, c + 0.12 + 0.76 * r.xy);
    best = d < best.x ? vec3(d, best.x, r.z) : vec3(best.x, min(best.y, d), best.z);
  }
  return best;
}
float dome(float d, float r) { return sqrt(max(1.0 - d * d / (r * r), 0.0)) * r; }
`;

/**
 * Each pattern returns height, tone from -1 to 1, and the mask. Heights are in shares of the texture's width, which covers
 * two tile radii.
 */
const SHAPES: Record<keyof typeof PATTERN, string> = {
  /** Fields of different crops, ploughed along or across. */
  crop: /* glsl */ `
/** Start of strip i out of n, moved a little so that fields differ in width. */
float cut(float i, float n, float row, int seed) { return (i + 0.5 * (dice(vec2(i, row), vec2(n, 64.0), seed).r - 0.5)) / n; }
/** Which strip holds x, and the distance to its nearer edge. */
vec2 strip(float x, float n, float row, int seed) {
  float i = floor(x * n);
  i += x < cut(i, n, row, seed) ? -1.0 : x >= cut(i + 1.0, n, row, seed) ? 1.0 : 0.0;
  return vec2(i, min(x - cut(i, n, row, seed), cut(i + 1.0, n, row, seed) - x));
}
vec3 pattern(vec2 uv) {
  vec2 column = strip(uv.x, 4.0, 0.0, 11);
  float c = mod(column.x, 4.0);
  vec2 row = strip(uv.y, 5.0, c, 21);
  vec4 field = dice(vec2(c, row.x), vec2(4.0, 5.0), 31);
  float kind = field.x, way = field.y, edge = min(column.y, row.y);
  vec2 across = way < 0.42 ? vec2(1.0, 0.0) : way < 0.86 ? vec2(0.0, 1.0) : way < 0.93 ? vec2(0.707) : vec2(0.707, -0.707);
  float at = dot(uv, across), wide = kind < 0.5 ? 20.0 : 26.0;
  float furrow = abs(fract(at * wide) - 0.5) * 2.0, fine = abs(fract(at * wide * 4.0) - 0.5) * 2.0;
  float inside = smoothstep(0.002, 0.008, edge);
  float tone = kind < 0.16 ? 0.62 : kind < 0.36 ? 0.2 : kind < 0.62 ? -0.08 : kind < 0.84 ? -0.34 : -0.62;
  tone += 0.16 * (furrow - 0.5) + 0.12 * (fine - 0.5) + 0.3 * (cloud(uv, 5.0, 41) - 0.5);
  float hedge = field.z < 0.35 && row.y < column.y ? smoothstep(0.012, 0.006, row.y) : 0.0;
  return vec3(inside * (0.0035 + 0.0035 * field.w + 0.0014 * furrow + 0.0004 * fine) + 0.006 * hedge, mix(-0.75, tone, inside) - 0.5 * hedge, 0.0);
}`,

  /** Irrigated fields of the High Plains: round, because the sprinklers walk around a well in the middle. */
  pivot: /* glsl */ `
vec3 pattern(vec2 uv) {
  vec2 p = uv * 5.0, cell = floor(p), at = p - cell - 0.5;
  vec4 field = dice(cell, vec2(5.0), 301), more = dice(cell, vec2(5.0), 311);
  float r = length(at), isRound = step(field.x, 0.78), size = 0.40 + 0.07 * field.y;
  float inside = mix(smoothstep(0.485, 0.470, max(abs(at.x), abs(at.y))), smoothstep(size, size - 0.02, r), isRound);
  // Two crops in one circle, on either side of a line through the well.
  float side = step(0.72, more.x) * step(0.0, dot(at, vec2(cos(6.28 * more.y), sin(6.28 * more.y))));
  float tone = 1.25 * (fract(field.z + 0.41 * side) - 0.5), ring = abs(fract(mix(at.x, r, isRound) * 26.0) - 0.5) * 2.0;
  float soil = 0.5 * (cloud(uv, 5.0, 321) - 0.5) - 0.18;
  return vec3(inside * (0.003 + 0.0012 * ring) + 0.004 * cloud(uv, 7.0, 331), mix(soil, tone + 0.12 * (ring - 0.5) + 0.2 * (cloud(uv, 6.0, 341) - 0.5), inside), 0.0);
}`,

  /** Prairie: long soft swells and short strokes of grass. */
  grass: /* glsl */ `
vec3 pattern(vec2 uv) {
  float swell = cloud(uv, 4.0, 51), stroke = noise(uv + 0.02 * swell, vec2(26.0, 84.0), 61), blade = noise(uv, vec2(64.0, 150.0), 62);
  return vec3(0.016 * swell + 0.0022 * stroke + 0.001 * blade, 1.1 * (swell - 0.5) + 0.34 * (stroke - 0.5) + 0.3 * (blade - 0.5), 0.0);
}`,

  /** Dry open ground with scattered low bushes. */
  shrub: /* glsl */ `
vec3 pattern(vec2 uv) {
  float ground = cloud(uv, 5.0, 71);
  vec3 big = points(uv, 11.0, 81), little = points(uv, 24.0, 91);
  float a = big.z < 0.62 ? dome(big.x, 0.24 + 0.2 * big.z) / 11.0 : 0.0, b = little.z < 0.5 ? dome(little.x, 0.3) / 24.0 : 0.0;
  float bush = max(smoothstep(0.0, 0.006, a), smoothstep(0.0, 0.004, b));
  return vec3(0.012 * ground + 0.75 * max(a, b), mix(0.7 * (ground - 0.45), -0.55, bush), bush);
}`,

  /** Dunes: long crests, steep on one side, that rise and die away. */
  desert: /* glsl */ `
vec3 pattern(vec2 uv) {
  float bend = 0.10 * noise(uv, vec2(3.0), 101) + 0.05 * noise(uv, vec2(7.0), 102) + 0.012 * noise(uv, vec2(19.0), 103);
  float at = fract((uv.y + bend) * 9.0), ridge = at < 0.72 ? at / 0.72 : (1.0 - at) / 0.28;
  float small = fract((uv.y + bend * 1.3) * 45.0), wave = small < 0.65 ? small / 0.65 : (1.0 - small) / 0.35;
  float strong = smoothstep(0.32, 0.68, noise(uv, vec2(4.0), 111)), pale = cloud(uv, 4.0, 112);
  return vec3(0.018 * ridge * ridge * strong + 0.0017 * wave * (1.0 - 0.6 * strong), 0.65 * (pale - 0.5) + 0.36 * (ridge - 0.5) * strong + 0.12 * (wave - 0.5), 0.0);
}`,

  /** Tree tops from above: large crowns built from smaller ones, so there is something to see at every distance. */
  canopy: /* glsl */ `
vec3 pattern(vec2 uv) {
  vec2 q = uv + 0.012 * vec2(noise(uv, vec2(12.0), 121), noise(uv, vec2(12.0), 122));
  vec3 a = points(q, 4.0, 131), b = points(q, 10.0, 141), c = points(q, 24.0, 151);
  float h = 0.30 * dome(a.x, 1.05) / 4.0 + 0.42 * dome(b.x, 0.92) / 10.0 + 0.5 * dome(c.x, 0.85) / 24.0;
  float gap = smoothstep(0.0, 0.22, b.y - b.x);
  return vec3(h, 0.5 * (a.z - 0.5) + 0.6 * (b.z - 0.5) + 0.4 * (c.z - 0.5) - 0.55 * (1.0 - gap), gap);
}`,

  /** Marsh: reeds, creeks and open pools. */
  wetland: /* glsl */ `
vec3 pattern(vec2 uv) {
  vec2 q = uv + 0.05 * vec2(noise(uv, vec2(5.0), 161), noise(uv, vec2(5.0), 162));
  float low = cloud(q, 3.0, 171), creek = abs(noise(q, vec2(3.0), 172) - 0.5);
  float water = max(smoothstep(0.43, 0.385, low), smoothstep(0.035, 0.016, creek));
  float reed = noise(uv, vec2(110.0, 40.0), 181), tuft = points(uv, 26.0, 191).x;
  return vec3((1.0 - water) * (0.010 + 0.003 * reed + 0.006 * (1.0 - tuft)), mix(0.9 * (low - 0.55) + 0.5 * (reed - 0.5) - 0.3 * tuft, 0.0, water), water);
}`,

  /** A town at dusk: blocks between streets, busy and quiet quarters, and lamps along the avenues of the busy ones. */
  urban: /* glsl */ `
vec3 pattern(vec2 uv) {
  vec2 broad = uv * 5.0, minor = uv * 25.0, m = abs(fract(broad) - 0.5), s = abs(fract(minor) - 0.5);
  vec4 block = dice(floor(minor), vec2(25.0), 201), corner = dice(floor(minor * 2.0), vec2(50.0), 211);
  float busy = smoothstep(0.42, 0.66, cloud(uv, 3.0, 215)), avenue = smoothstep(0.462, 0.482, max(m.x, m.y)), street = smoothstep(0.38, 0.44, max(s.x, s.y));
  float park = step(block.x, 0.2 - 0.12 * busy), height = park > 0.5 ? 0.0 : block.x * block.x * (0.35 + busy), road = max(avenue, 0.75 * street);
  // Lamps: a loose chain along the avenues, and a few windows in the busy quarters.
  vec2 at = fract(minor * 2.0) - 0.3 - 0.4 * corner.yz;
  float chain = max(step(0.44, m.x), step(0.44, m.y)), lamp = smoothstep(0.17, 0.04, length(at));
  float lit = lamp * corner.w * max(chain * step(0.45, corner.x), step(0.9, corner.x) * (1.0 - park)) * mix(0.25, 1.0, busy);
  return vec3((1.0 - road) * (0.002 + 0.014 * height), mix(0.9 * (block.x - 0.45) + 0.35 * busy - 0.4 * park, -0.5, road), lit);
}`,

  /** Snowfields: smooth drifts and a few cracks. */
  ice: /* glsl */ `
vec3 pattern(vec2 uv) {
  vec3 crack = points(uv + 0.02 * cloud(uv, 6.0, 221), 5.0, 231);
  float drift = cloud(uv, 3.0, 241), line = smoothstep(0.035, 0.0, crack.y - crack.x) * step(0.55, noise(uv, vec2(4.0), 242));
  return vec3(0.03 * drift - 0.004 * line, 0.5 * (drift - 0.5) - 0.5 * line, 0.0);
}`,

  /** Bare broken rock in flat faces. */
  rock: /* glsl */ `
vec3 pattern(vec2 uv) {
  vec3 a = points(uv, 5.0, 251), b = points(uv + 0.02 * a.z, 13.0, 261);
  return vec3(0.05 * (1.0 - a.x) / 2.0 + 0.045 * (1.0 - b.x) / 4.0, 0.5 * (a.z - 0.5) + 0.45 * (b.z - 0.5) + 0.3 * (cloud(uv, 8.0, 271) - 0.5), 0.0);
}`,

  /** Calm sea: short broken crests over slow, wide changes of tone. */
  water: /* glsl */ `
vec3 pattern(vec2 uv) {
  vec2 q = uv + 0.035 * vec2(noise(uv, vec2(5.0), 281), noise(uv, vec2(5.0), 282));
  float long_ = noise(q, vec2(9.0, 25.0), 291), short_ = noise(q, vec2(22.0, 58.0), 292), calm = cloud(uv, 3.0, 293);
  float crest = pow(1.0 - abs(2.0 * long_ - 1.0), 3.0), chop = pow(1.0 - abs(2.0 * short_ - 1.0), 4.0), strong = smoothstep(0.35, 0.7, calm);
  return vec3(0.006 * crest * strong + 0.0022 * chop, 0.9 * (calm - 0.5) + 0.3 * (crest - 0.4) * strong + 0.16 * (chop - 0.3), 0.0);
}`,
};
