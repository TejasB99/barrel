import { Color, NotEqualStencilFunc, ReplaceStencilOp, Vector2, Vector3 } from "three";
import { EXTENT } from "./geo";

/**
 * One light for the whole world. Every material uses these uniforms and `shade()`, so tiles, trees, towers and ships
 * sit in the same evening light. Colours here are linear; end each fragment shader with `#include <colorspace_fragment>`.
 *
 * The objects are shared by reference: the engine sets `.value` once per frame and every material sees it.
 */
export const shared = {
  uTime: { value: 0 },
  /** Pixels per km at the centre. */
  uScale: { value: 1 },
  /** 0 = large hexagons, 1 = small hexagons. */
  uDetail: { value: 0 },
  /** 1 in Hex World. Falls to 0 in the flat modes, and multiplies every height. */
  uRelief: { value: 1 },
  /**
   * Low sun in the west, a little north. Of the two walls that a thing shows the reader, the left one is then lit and the
   * right one lies in shade. From farther north both would be dark, and towers, tiles and mountains would look like cut-outs.
   */
  uSun: { value: new Vector3(-0.745, 0.17, 0.645).normalize() },
  uSunColor: { value: new Color("#ffe0b8").multiplyScalar(1.75) },
  uSkyColor: { value: new Color("#8ca8c0").multiplyScalar(0.95) },
  uBounceColor: { value: new Color("#3a3f45").multiplyScalar(0.8) },
  uHazeColor: { value: new Color("#0a1119") },
  /** Centre of view on the ground, and the distance in km at which haze is complete. */
  uFocus: { value: new Vector2() },
  uReach: { value: 5000 },
  /** Canvas size in device pixels. */
  uCanvas: { value: new Vector2(1, 1) },
};

export const SHADING = /* glsl */ `
uniform float uTime, uScale, uDetail, uRelief, uReach;
uniform vec3 uSun, uSunColor, uSkyColor, uBounceColor, uHazeColor;
uniform vec2 uFocus, uCanvas;

/** Light a surface: sun, sky from above, bounce from below. \`ao\` darkens creases, 1 = open. \`lit\` is 0 in cast shadow. */
vec3 shade(vec3 albedo, vec3 normal, float ao, float lit) {
  float sun = max(dot(normal, uSun), 0.0) * lit;
  vec3 ambient = mix(uBounceColor, uSkyColor, 0.5 + 0.5 * normal.z);
  return albedo * (uSunColor * sun * mix(0.55, 1.0, ao) + ambient * ao);
}
vec3 shade(vec3 albedo, vec3 normal, float ao) { return shade(albedo, normal, ao, 1.0); }

/** Fade towards the edge of the view. \`world\` is the position on the map plane in km. */
vec3 haze(vec3 color, vec2 world) {
  float far = smoothstep(0.55, 1.15, distance(world, uFocus) / uReach);
  return mix(color, uHazeColor, far * 0.85);
}

/** Where the shadow of a point falls on flat ground at height \`ground\`. */
vec3 shadowAt(vec3 p, float ground) {
  float up = max(p.z - ground, 0.0);
  return vec3(p.xy - uSun.xy / uSun.z * up, ground);
}

float hash1(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
float hash2(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
`;

/** Beyond the map plane the flat map goes on for a while, then its land sinks into the sea. Goes after `SHADING`. */
export const SINKING = /* glsl */ `
/** Kilometres to the nearest side of the map plane, negative beyond it. */
float insidePlane(vec2 world) {
  vec2 near = min(world - vec2(${EXTENT.x0}.0, ${EXTENT.y0}.0), vec2(${EXTENT.x1}.0, ${EXTENT.y1}.0) - world);
  return min(near.x, near.y);
}
/** 1 on the map plane and close to it, 0 where the shapes of the land are cut off. */
float afloat(vec2 world) { return smoothstep(-1000.0, -300.0, insidePlane(world)); }
`;

/**
 * Settings for the material of a flat shadow: draw the shape again through `shadowAt()` in one dark, see-through colour.
 * Every layer marks the same stencil value, so a pixel is darkened once, however many shadows fall on it.
 */
export const SHADOW = {
  transparent: true, depthWrite: false,
  polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4,
  stencilWrite: true, stencilRef: 1, stencilFunc: NotEqualStencilFunc, stencilZPass: ReplaceStencilOp,
} as const;
/** How much of the light a shadow takes away where a thing meets the ground. It fades towards the tip. */
export const SHADOW_STRENGTH = 0.5;
