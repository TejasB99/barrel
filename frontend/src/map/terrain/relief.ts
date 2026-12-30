import { Color, Float32BufferAttribute, Group, InstancedBufferGeometry, Mesh, ShaderMaterial, Uint16BufferAttribute } from "three";
import { shared } from "../engine/shading";
import type { Layer } from "../engine/types";
import { ROCK } from "../palette";
import { TERRAIN, tables } from "./glsl";
import type { Stage } from "./index";
import { LARGE_UNTIL, LIE, NETS, facets } from "./lie";
import { PATTERN } from "./patterns";
import { InView, blocksOf } from "./view";
import { WATER, waterUniforms } from "./water";

/** Set in the number of a large hexagon that small ones replace close up. */
const COVERED = 1 << 24, CELL = COVERED - 1;

/**
 * Mountains and hills. Every hexagon with relief carries a sheet of facets, lifted by the real heights of the land
 * (`lie.ts`). So ranges stand where they stand in life and run on from tile to tile, while the flat top of each tile shows
 * between them as a valley floor. Towards a flat neighbour the sheet sinks into its tile, so a range ends in a foot.
 */
export function createRelief(stage: Stage): Layer {
  const { cells, lie, sight } = stage;
  const object = new Group(), early = new Group();
  // Drawn before the tiles, so the chip skips the parts of a tile that a mountain hides.
  early.renderOrder = 1.5;
  object.add(early);
  const uniforms = {
    ...shared, ...tables(cells), ...waterUniforms(stage), ...lie.uniforms,
    uSlate: { value: new Color(ROCK.slate) }, uSandstone: { value: new Color(ROCK.sandstone) }, uSnow: { value: new Color(ROCK.snow) },
  };
  const levels = ([cells.large, cells.small] as const).map((level, number) => {
    const { grid } = level, ids: number[] = [];
    for (let c = 0; c < grid.size; c++) if (level.has[c] && level.isRugged(c)) ids.push(number === 0 && cells.covered[c] ? c | COVERED : c);
    const list = new InView(blocksOf(ids, (id) => grid.center(id & CELL), number ? 64 : 200, grid.radius, 46), ids.length);
    const own = { uSplit: { value: 1 }, uSide: { value: 1 } };
    const material = new ShaderMaterial({ uniforms: { ...uniforms, ...own }, defines: { LEVEL: number }, extensions: { clipCullDistance: true, multiDraw: false }, vertexShader: VERTEX, fragmentShader: FRAGMENT });
    const meshes = NETS.map((n) => {
      const { corner, toward, index } = net(n), g = new InstancedBufferGeometry();
      g.setAttribute("corner", new Float32BufferAttribute(corner, 2));
      g.setAttribute("toward", new Float32BufferAttribute(toward, 2));
      g.setAttribute("aId", list.ids);
      g.setIndex(new Uint16BufferAttribute(index, 1));
      const mesh = new Mesh(g, material);
      mesh.frustumCulled = false;
      early.add(mesh);
      return { n, mesh, g };
    });
    return { grid, list, own, material, meshes };
  });
  const uncovered = (id: number, out: Uint32Array, n: number) => { if (!(id & COVERED)) out[n++] = id; return n; };

  return {
    id: "relief", object,
    update(frame) {
      const { scale, detail } = frame, view = sight(frame);
      levels.forEach(({ grid, list, own, meshes }, number) => {
        const count = number ? (detail > 0 ? list.update(view) : 0) : detail < 1 ? list.update(view) : list.update(view, 1, uncovered);
        const { n, split } = facets(number ? scale : Math.min(scale, LARGE_UNTIL), grid.radius);
        own.uSplit.value = split;
        own.uSide.value = grid.radius / n;
        for (const m of meshes) { m.mesh.visible = m.n === n && count > 0; m.g.instanceCount = count; }
      });
    },
    dispose() { for (const { material, meshes } of levels) { material.dispose(); for (const { g } of meshes) g.dispose(); } },
  };
}

/**
 * A hexagon of radius 1 made of equal triangles, `n` along each side. The corners of all hexagons fall on one lattice, so
 * sheets of neighbours meet without a gap. `toward` leads from a corner to one of the two it lies between in the net of half
 * the size; the other lies opposite. It is zero for corners that both nets have.
 */
export function net(n: number): { corner: number[]; toward: number[]; index: number[] } {
  const corner: number[] = [], toward: number[] = [], index: number[] = [], number = new Map<string, number>();
  const at = (a: number, b: number): [number, number] => [(a * Math.sqrt(3)) / 2 / n, (a / 2 + b) / n];
  for (let a = -n; a <= n; a++) {
    for (let b = -n; b <= n; b++) {
      if (Math.abs(a + b) > n) continue;
      number.set(`${a},${b}`, corner.length / 2);
      corner.push(...at(a, b));
      toward.push(...(a & 1 ? (b & 1 ? at(1, -1) : at(1, 0)) : b & 1 ? at(0, 1) : [0, 0]));
    }
  }
  for (let a = -n; a < n; a++) {
    for (let b = -n; b <= n; b++) {
      for (const three of [[[a, b], [a + 1, b], [a, b + 1]], [[a + 1, b], [a + 1, b + 1], [a, b + 1]]] as const) {
        const found = three.map(([x, y]) => number.get(`${x},${y}`));
        if (found.every((i) => i !== undefined)) index.push(...(found as number[]));
      }
    }
  }
  return { corner, toward, index };
}

const SIZES = /* glsl */ `
#if LEVEL == 1
  #define RADIUS SMALL_R
  #define SIZE SMALL_SIZE
  #define TABLE uSmall
  #define SIDE uFacets.y
#else
  #define RADIUS LARGE_R
  #define SIZE LARGE_SIZE
  #define TABLE uLarge
  #define SIDE uFacets.x
#endif
`;

const VERTEX = /* glsl */ `
${TERRAIN}
${LIE}
${SIZES}
attribute vec2 corner;  // on a hexagon of radius 1
attribute vec2 toward;
attribute uint aId;
uniform float uSplit, uSide;
varying vec3 vWorld;
varying float vAbove;   // km above the flat top of the tile
varying float vAround;  // real height in km of the country around
varying float vReal;    // real height in km here
varying vec4 vLie;
#ifdef GL_ANGLE_clip_cull_distance
  out highp float gl_CullDistance[1];
#endif

/** Where a corner of the net stands. \`loose\` is how far it may stray from the lattice, in km. */
vec3 place(vec2 corner_, vec2 middle, uint ends, float ground, float loose) {
  vec2 at = corner_ * RADIUS, world = middle + at;
  uvec2 lattice = uvec2((world - ORIGIN) / (RADIUS * vec2(0.8660254, 0.5) / 16.0) + 64.5);
  world += loose * (vec2(random(lattice, 31u), random(lattice, 32u)) - 0.5);
  return vec3(world, sheetAt(world, at, RADIUS, ends, ground, SIDE));
}

void main() {
  int c = int(aId & ${CELL}u);
  ivec2 hex = ivec2(c % SIZE.x, c / SIZE.x);
  uvec4 cell = texelFetch(TABLE, hex, 0);
  uint ends = endsOf(cell);
  vec2 middle = hexCenter(hex, RADIUS);
  float ground = topOf(cell), loose = 0.55 * uSide, wide = loose * (2.0 - uSplit);
  // A corner that is new in this net starts halfway between its two neighbours in the net before. This is one loop because the
  // compiler takes far longer over three copies of the same work.
  bool isShared = toward == vec2(0.0), isMoving = !isShared && uSplit < 1.0;
  vec3 world = vec3(0.0);
  for (int i = 0; i < (isMoving ? 3 : 1); i++) {
    vec3 at = place(corner + float(i == 0 ? 0 : 3 - 2 * i) * toward, middle, ends, ground, i > 0 || isShared ? wide : loose);
    world += at * (isMoving ? (i == 0 ? uSplit : 0.5 - 0.5 * uSplit) : 1.0);
  }
  vAbove = world.z - ground;
  vAround = realAt(world.xy, 4.6);
  vReal = realAt(world.xy, max(log2(uSide / 2.0), 0.0));
  vLie = lieAt(world.xy);
  #ifdef GL_ANGLE_clip_cull_distance
    // The chip drops a facet when all three corners lie under the flat top of the tile. In many ranges that is every third one.
    gl_CullDistance[0] = uDetail > 0.0 && uDetail < 1.0 ? 1.0 : vAbove + 0.2;
  #endif
  // Both sizes of hexagon draw the same mountains. While they change places, the new sheet grows under the old one, they
  // change over halfway, and the old one sinks away. So nothing pops where only one of them has a mountain.
  #if LEVEL == 1
    world.z = mix(SEA_Z - 1.0, world.z, smoothstep(0.0, 0.5, uDetail)) - 2.5 * (1.0 - uDetail);
  #else
    if ((aId & ${COVERED}u) != 0u) world.z = mix(world.z, SEA_Z - 1.0, smoothstep(0.5, 1.0, uDetail)) - 2.5 * uDetail;
  #endif
  world.z *= uRelief;
  vWorld = world;
  gl_Position = projectionMatrix * viewMatrix * vec4(world, 1.0);
}`;

const FRAGMENT = /* glsl */ `
${TERRAIN}
${LIE}
${WATER}
${SIZES}
uniform vec3 uSlate, uSandstone, uSnow;
varying vec3 vWorld;
varying float vAbove, vAround, vReal;
varying vec4 vLie;

/**
 * 1 in the red rock country, from southern Nevada to the bend of the Rio Grande, and 0 in the north and the east. High ranges
 * are grey everywhere. It belongs to the place and not to the tile, so a mountain has one kind of stone.
 */
float dryAt(vec2 p, float height) {
  p -= vec2(-1270.0, 1270.0);
  return (1.0 - smoothstep(0.68, 1.15, length(vec2(dot(p, vec2(0.63, -0.78)) / 900.0, dot(p, vec2(0.78, 0.63)) / 560.0)))) * (1.0 - smoothstep(2.3, 3.0, height));
}

vec4 clothOf(uvec4 cell) { return vec4(toneOf(cell), treesOf(cell)); }
/** Tone of the soil and share of trees at a place, between the middles of the three hexagons around it. */
vec4 clothAt(ivec2 hex, uvec4 cell, vec2 at, float radius) {
  float one = 0.5 * at.y - 0.8660254 * at.x, two = -0.5 * at.y - 0.8660254 * at.x;
  int k = at.y >= 0.0 ? (one < 0.0 ? 0 : two < 0.0 ? 1 : 2) : (one > 0.0 ? 3 : two > 0.0 ? 4 : 5);
  vec2 way = (k % 3 == 0 ? D0 : k % 3 == 1 ? D1 : D2) * (k < 3 ? 1.0 : -1.0);
  float v = (way.x * at.y - way.y * at.x) / (1.5 * radius), u = dot(way, at) / (1.7320508 * radius) - 0.5 * v;
  vec3 share = vec3(1.0 - u - v, u, v);
  // Most of each hexagon keeps its own look.
  share *= share;
  vec4 own = clothOf(cell), sum = own * share.x;
  for (int i = 0; i < 2; i++) {
    ivec2 c = hexNext(hex, (k + i) % 6);
    uvec4 beside = radius == LARGE_R ? largeCell(c) : smallCell(c);
    sum += (exists(beside) && !isWater(beside) && isForeign(beside) == isForeign(cell) ? clothOf(beside) : own) * (i == 0 ? share.y : share.z);
  }
  return sum / (share.x + share.y + share.z);
}

void main() {
  vec2 p = vWorld.xy;
  float px = 1.0 / uScale, near = closeUp(), radius = LARGE_R;
  ivec2 hex = hexAt(p, LARGE_R);
  uvec4 cell = uvec4(0u);
  #if LEVEL == 1
    ivec2 small = hexAt(p, SMALL_R);
    cell = smallCell(small);
    if (exists(cell)) { hex = small; radius = SMALL_R; }
  #endif
  if (radius == LARGE_R) cell = largeCell(hex);
  vec2 at = p - hexCenter(hex, radius);

  // Facets give the crisp planes. The real slope adds what is too small for a facet, most of all from far away. Close up, facets
  // are as fine as the pictures of light and height, so what their corners know is enough.
  vec3 facet = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
  facet *= sign(facet.z);
  vec4 lie = vLie;
  float real = vReal;
  if (near < 1.0) {
    lie = mix(lieOf(textureLod(uLie, (p - ORIGIN) / WORLD, max(log2(px / 3.03), 0.0))), lie, near);
    real = mix(realAt(p, max(log2(px), 0.0)), real, near);
  }
  int cover = coverOf(cell);
  bool isAbroad = isForeign(cell);
  // Close up, trees and soil change gradually from one hexagon to the next. Else a mountain would look patched together from
  // hexagons. From farther away nobody sees that, and the work would cost more than a millisecond.
  vec4 cloth = clothOf(cell);
  if (uScale > 2.0) cloth = mix(cloth, clothAt(hex, cell, at, radius), smoothstep(2.0, 2.8, uScale));
  float trees = cloth.a, woods = smoothstep(0.10, 0.45, trees);
  // Under trees all slopes are green, so their light has to tell more.
  vec3 soft = normalize(vec3(-lie.xy * 8.0 * (1.0 + uTaller) * mix(1.0, 2.2, woods) * uRelief, 1.0));
  vec3 normal = normalize(mix(facet, soft, mix(0.42, 0.16, smoothstep(0.35, 1.3, uScale))));

  // The patterns lie on the slopes at the size they have on the tiles: rock, and whatever grows on the tile itself.
  float rise = real - vAround, snow = snowLine(p);
  vec4 stone = vec4(0.5);
  if (woods < 1.0 || real > snow - 0.9) stone = pattern((p + vWorld.z * vec2(0.35, 0.6)) / (1.8 * RADIUS), ${PATTERN.rock}, 1.8 * RADIUS, px);
  vec4 skin = pattern(p / (2.0 * RADIUS), woods > 0.5 ? ${PATTERN.canopy} : COVER_PATTERN[cover], 2.0 * RADIUS, cover == 6 ? 2.0 * px : px);
  float grain = stone.r - 0.5;

  vec3 low = cloth.rgb * (0.74 + 0.52 * skin.r) * (1.0 + 0.12 * grain);
  // Broken faces, and thin beds of stone where a slope is steep. Beds fade out before they get finer than two pixels.
  float beds = sin(vWorld.z * 5.2 + 5.0 * grain) * smoothstep(0.5, 0.16, px) * smoothstep(0.86, 0.6, facet.z);
  vec3 rock = mix(uSlate, uSandstone, isAbroad ? 0.0 : dryAt(p, real)) * (1.0 + 0.36 * grain + 0.07 * beds);
  if (isAbroad) rock *= 0.42;
  // Snow ends in a crisp edge, as on a painted model. Rock comes through the soil gradually, or the slopes would look patched.
  float blur = clamp(0.12 * px, 0.015, 0.17), slow = max(blur, 0.12);
  // Rock shows on crests and steep sides. Under the tree line a wooded mountain stays green almost to the top.
  // Above the trees level ground is a stony meadow with a clear edge. As bare rock with a soft one it would look like a bank of fog.
  float edge = clamp(6.0 * fwidth(real), blur, slow), high = smoothstep(-edge, edge, real - snow + 0.41 + 0.3 * grain);
  float above = high * (1.0 - 0.8 * smoothstep(0.72, 0.92, normal.z));
  // Hills have soil to the top, and so have the low coast ranges for the most part.
  float crest = smoothstep(-slow, slow, rise - 0.21 + 0.3 * grain) * (reliefOf(cell) > 1 ? mix(0.35, 1.0, smoothstep(0.7, 1.9, real)) : 0.2), steep = smoothstep(0.80, 0.50, normal.z);
  float bare = clamp(crest * mix(0.85, 0.06, woods) + steep * mix(0.6, 0.14, woods) + above, 0.0, 1.0);
  low *= (1.0 + 0.10 * crest * woods) * mix(floorLight(trees), 1.0, high);
  float white = smoothstep(-blur, blur, real - snow - 0.13 + 0.42 * grain + 0.35 * (normal.z - 0.7)) * (isAbroad ? 0.22 : 1.0);
  vec3 tone = mix(mix(low, rock, bare), uSnow, white);

  vec2 rough = mix((skin.gb * 2.0 - 1.0) * 0.42, (stone.gb * 2.0 - 1.0) * 0.2, bare) * (1.0 - 0.7 * white);
  normal = normalize(vec3(normal.xy + rough, normal.z));
  // A steep side is dark where it meets the ground. A gentle one is not, or a low hill would look like a stain.
  float open = mix(0.58, 1.12, lie.w) * mix(mix(1.0, 0.6, smoothstep(0.02, 0.22, 1.0 - facet.z)), 1.0, smoothstep(0.0, 1.3, vAbove));
  vec3 color = shade(tone, normal, open, mix(0.2, 1.0, lie.z));
  // The joint between tiles runs on over a mountain, but there it is only a hint.
  color *= 1.0 - mix(0.5, 0.2, smoothstep(0.5, 4.0, vAbove)) * fineLine(edgeAt(at, radius), 0.026 * radius, px);
  gl_FragColor = vec4(fadeOut(haze(color, p), p), 1.0);
  #include <colorspace_fragment>
}`;
