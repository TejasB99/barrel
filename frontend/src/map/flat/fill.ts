import { BufferAttribute, BufferGeometry, DataTexture, LinearFilter, Mesh, NoColorSpace, RedFormat, ShaderMaterial, Sphere, TextureLoader, type IUniform, type Texture } from "three";
import { mapUrl } from "@/api/files";
import { EXTENT } from "../engine/geo";
import { SHADING, SINKING, shared } from "../engine/shading";
import type { Triangles } from "./shapes";
import { FINE, SQUARE, takeover } from "./squares";

/** Hillshade over the whole map plane. Middle grey until the picture has loaded, and if it never does. */
const plain = new DataTexture(new Uint8Array([128]), 1, 1, RedFormat);
plain.needsUpdate = true;
export const hills: IUniform<Texture> = { value: plain };

export function loadHills(done: () => void) {
  new TextureLoader().load(mapUrl("hex/relief.webp"), (picture) => {
    picture.format = RedFormat;
    picture.colorSpace = NoColorSpace;
    picture.magFilter = LinearFilter;
    picture.anisotropy = 4;
    hills.value = picture;
    done();
  }, undefined, () => undefined);
}

const HEAD = /* glsl */ `
${SHADING}
${SINKING}
uniform sampler2D uHills, uTakeover;
uniform float uShown;
varying vec2 vWorld;
flat varying float vTag;

/** The tag of a piece of land. Fine land for close views carries the same tag, only ${FINE} higher. */
float tagOf() { return vTag > ${FINE}.0 - 0.5 ? vTag - ${FINE}.0 : vTag; }
float shareAt(vec2 world) { return texelFetch(uTakeover, ivec2((world - vec2(${EXTENT.x0}.0, ${EXTENT.y0}.0)) / ${SQUARE}.0), 0).r; }
/** How far fine land has taken over here, 0 to 1. A pixel on the side of a square still belongs to the usual land, or a seam would show. */
float takenOver() {
  if (uScale < 3.0) return 0.0; // Fine land is only there for close views.
  vec2 pixel = fwidth(vWorld);
  return min(min(shareAt(vWorld + vec2(pixel.x, 0.0)), shareAt(vWorld - vec2(pixel.x, 0.0))), min(shareAt(vWorld + vec2(0.0, pixel.y)), shareAt(vWorld - vec2(0.0, pixel.y))));
}
/** Fine land fades in over the usual one, and then the usual one goes. So no sea shines through. */
float handover() {
  if (vTag < 0.5) return 1.0;
  return vTag > ${FINE}.0 - 0.5 ? min(2.0 * shareAt(vWorld), 1.0) : 1.0 - max(2.0 * takenOver() - 1.0, 0.0);
}

/** Place on a picture that covers the whole map plane. */
vec2 onPlane() { return (vWorld - vec2(${EXTENT.x0}.0, ${EXTENT.y0}.0)) / vec2(${EXTENT.x1 - EXTENT.x0}.0, ${EXTENT.y1 - EXTENT.y0}.0); }

/** Light and shade of the hills: 0 on flat ground, up to 1 on slopes that face the sun and down to -1 on those that do not. */
float hill() {
  vec2 at = onPlane();
  if (any(lessThan(at, vec2(0.0))) || any(greaterThan(at, vec2(1.0)))) return 0.0;
  // The sea is black in this picture. Without the last step its colour would run into the coast.
  float tone = texture(uHills, at).r;
  // One pixel of the picture is two kilometres. Close up that is only a smudge, so the hills step back.
  return (tone * 2.0 - 1.0) * smoothstep(0.12, 0.34, tone) * mix(1.0, 0.3, smoothstep(2.0, 8.0, uScale));
}
`;

/**
 * A flat area. It lies a hair in front of the sheet it covers and behind everything that stands on the ground.
 * `body` sets `gl_FragColor` in linear colour, not yet multiplied by its opacity. `uLift` raises the area, in km.
 */
export function fill(area: Triangles, body: string, uniforms: Record<string, IUniform> = {}, order = 0): Mesh<BufferGeometry, ShaderMaterial> {
  const material = new ShaderMaterial({
    uniforms: { ...shared, uHills: hills, uTakeover: { value: takeover }, uShown: { value: 1 }, uLift: { value: 0 }, ...uniforms },
    vertexShader: /* glsl */ `
      ${SHADING}
      attribute float tag;
      uniform float uLift;
      varying vec2 vWorld;
      flat varying float vTag;
      void main() {
        vWorld = position.xy;
        vTag = tag;
        gl_Position = projectionMatrix * viewMatrix * vec4(position.xy, uLift, 1.0);
        // Move the depth a little towards the reader. One amount for the whole picture: some corners lie behind the
        // camera, and an amount for each corner would bend the area there.
        float away = (viewMatrix * vec4(uFocus, 0.0, 1.0)).z;
        gl_Position.z += 1.5 / uScale * projectionMatrix[3][2] / (away * away) * gl_Position.w;
      }`,
    fragmentShader: `${HEAD}${body}`,
    transparent: true, depthWrite: false,
  });
  const mesh = new Mesh(shapeOf(area), material);
  mesh.frustumCulled = false;
  mesh.renderOrder = order;
  return mesh;
}

/** Triangles in the form that these areas draw. */
export function shapeOf({ points, tags, index }: Triangles): BufferGeometry {
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(points, 2));
  g.setAttribute("tag", new BufferAttribute(tags, 1));
  g.setIndex(new BufferAttribute(index, 1));
  g.boundingSphere = new Sphere(); // three.js would look for a height that these points do not have.
  return g;
}

/** One rectangle, for the sheet of water under the land. */
export const sheet = (x0: number, y0: number, x1: number, y1: number): Triangles => ({
  points: new Float32Array([x0, y0, x1, y0, x1, y1, x0, y1]), tags: new Float32Array(4), index: new Uint32Array([0, 1, 2, 0, 2, 3]),
});
