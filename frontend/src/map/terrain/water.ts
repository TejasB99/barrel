import { Color, type Texture } from "three";
import { SEA } from "../palette";
import { PATTERN, SIZE, SURFACE } from "./patterns";

/** Uniforms for `WATER`, shared by the sea and the lakes. */
export const waterUniforms = ({ patterns, depth }: { patterns: Texture; depth: Texture }) => ({
  uPatterns: { value: patterns }, uDepth: { value: depth },
  uDeep: { value: new Color(SEA.deep) }, uShelf: { value: new Color(SEA.shelf) }, uShallow: { value: new Color(SEA.shallow) },
  uFoam: { value: new Color(SEA.foam) }, uLake: { value: new Color(SEA.lake) },
});

/** Goes after `TERRAIN` in a fragment shader. */
export const WATER = /* glsl */ `
${SURFACE}
uniform sampler2D uDepth;
uniform vec3 uDeep, uShelf, uShallow, uFoam, uLake;

/** Depth of the water, 0 to 1, and how close land is, 0 to 1. */
vec2 floorAt(vec2 world) { return texture(uDepth, (world - ORIGIN) / (ORIGIN_FAR - ORIGIN)).rg; }

/** Distance in km from a point in a water hexagon to the nearest land hexagon beside it. \`at\` starts at the middle. */
float shoreAt(vec2 at, uint shore, float radius) {
  if (shore == 0u) return 1e3;
  vec3 out_ = vec3(dot(at, D0), dot(at, D1), dot(at, D2)), apothem = vec3(radius * 0.8660254);
  vec3 past = max(abs(vec3(at.y, dot(at, vec2(-D1.y, D1.x)), dot(at, vec2(-D2.y, D2.x)))) - radius * 0.5, 0.0);
  vec3 a = mix(vec3(1e3), sqrt((apothem - out_) * (apothem - out_) + past * past), flagsOf(shore));
  vec3 b = mix(vec3(1e3), sqrt((apothem + out_) * (apothem + out_) + past * past), flagsOf(shore >> 3));
  a = min(a, b);
  return min(a.x, min(a.y, a.z));
}

/** Distance in km to the edge of the hexagon that holds the point. */
float edgeAt(vec2 at, float radius) {
  vec3 p = abs(vec3(dot(at, D0), dot(at, D1), dot(at, D2)));
  return radius * 0.8660254 - max(p.x, max(p.y, p.z));
}

/** A line \`wide\` km across that never gets thinner than a pixel, only fainter. \`px\` is km per pixel. */
float fineLine(float distance_, float wide, float px) {
  float least = 1.1 * px, w = max(wide, least);
  return (1.0 - smoothstep(0.5 * w - 0.5 * px, 0.5 * w + 0.5 * px, abs(distance_))) * min(1.0, 0.35 + 0.65 * wide / w);
}

/** Slope and tone of the surface. Waves keep their size on the screen, so the sea looks the same at every scale. */
vec3 waves(vec2 world) {
  float e = log2(420.0 / uScale), whole = floor(e), far = smoothstep(0.25, 0.75, e - whole), size = exp2(whole);
  // The copy of the picture that suits the tilt of the usual view. At most scales one of the two sizes is enough.
  float copy_ = log2(${SIZE}.0 / (size * uScale)) + 0.4;
  vec2 drift = uTime * vec2(0.006, 0.0035);
  vec3 a = vec3(0.0), b = vec3(0.0);
  if (far < 1.0) a = textureLod(uPatterns, vec3(world / size + drift, ${PATTERN.water}), copy_).rgb;
  if (far > 0.0) b = textureLod(uPatterns, vec3(world / (2.0 * size) + drift * 0.5, ${PATTERN.water}), copy_ - 1.0).rgb;
  return mix(a, b, far) * 2.0 - 1.0;
}

/**
 * Water next to land: a pale shallow rim, a fine line of foam on the shore and a broken one a little way out.
 * \`shore\` is the distance to the shore in km, \`size\` the radius of the hexagons there.
 */
vec3 rim(vec3 color, vec2 world, float shore, float size, float px, float strength) {
  if (shore > size) return color;
  float breath = sin(uTime * 0.32 + 0.11 * (world.x + world.y) / size * 3.0);
  color = mix(color, uShallow, strength * (1.0 - shore / size) * (0.55 * exp(-shore / (0.16 * size)) + 0.26 * exp(-shore / (0.55 * size))));
  // Close up, foam stays a line of two pixels. Any wider, it would be an outline.
  float line = fineLine(shore, min(0.05 * size, 1.9 * px), px) * 0.46;
  float broken = texture(uPatterns, vec3(world / (5.0 * size), ${PATTERN.grass})).r;
  float second = fineLine(shore - size * (0.165 + 0.018 * breath), min(0.022 * size, 1.3 * px), px) * smoothstep(0.48, 0.62, broken) * 0.24;
  second *= smoothstep(0.05, 0.02, px / size);
  return mix(color, uFoam, strength * max(line, second));
}
`;
