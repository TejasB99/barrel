import { Color, Float32BufferAttribute, Group, InstancedBufferGeometry, Mesh, ShaderMaterial, Uint16BufferAttribute } from "three";
import { MAX_PITCH } from "../engine/camera";
import { hexCorner } from "../engine/geo";
import { shared } from "../engine/shading";
import type { Frame, Hit, Layer } from "../engine/types";
import { GLOW, ROCK } from "../palette";
import type { Cells } from "./cells";
import { TERRAIN, tables } from "./glsl";
import type { Stage } from "./index";
import { LIE } from "./lie";
import { PATTERN } from "./patterns";
import { InView, blocksOf } from "./view";
import { WATER, waterUniforms } from "./water";

/** One reporting region in Fundamentals: every hexagon of it rises to `height` km and takes one colour. */
export interface Plate { color: string; height: number }

export interface TilesLayer extends Layer {
  /**
   * Colour and height of each region for Fundamentals, by region code ("P1A" to "P5"). A region that is missing stays low
   * and grey, which means "no data". Changes ease in. Call it whenever the measure, product or date changes.
   */
  setPlates(plates: ReadonlyMap<string, Plate>): void;
  /** Mark the region under the pointer and the selected region, in Hex World and in Fundamentals. Null clears a mark. */
  mark(hovered: string | null, selected: string | null): void;
  /** Height in km of the ground as it is drawn now, plates included. */
  heightAt(x: number, y: number, frame: Frame): number;
}

/** Height and colour of a region without data, and of everything outside the United States. */
const NO_DATA: Plate = { color: "#23282d", height: 3 };
const OUTSIDE: Plate = { color: "#171b1f", height: 0.4 };
const PLATES = 16, EASE_SECONDS = 0.12;


/** Solid hexagons: a top face of four triangles and three walls. The shader puts the walls on the sides that face the reader. */
function prism(hasWalls: boolean): InstancedBufferGeometry {
  const corner: number[] = [], side: number[] = [], index: number[] = [];
  for (let k = 0; k < 6; k++) { corner.push(k, 1); side.push(-1); }
  index.push(0, 1, 2, 0, 2, 3, 0, 3, 4, 0, 4, 5);
  for (let k = 0; k < (hasWalls ? 3 : 0); k++) {
    const n = side.length;
    corner.push(0, 1, 0, 0, 1, 0, 1, 1);
    side.push(k, k, k, k);
    index.push(n, n + 1, n + 2, n, n + 2, n + 3);
  }
  const g = new InstancedBufferGeometry();
  g.setAttribute("corner", new Float32BufferAttribute(corner, 2));
  g.setAttribute("side", new Float32BufferAttribute(side, 1));
  g.setIndex(new Uint16BufferAttribute(index, 1));
  return g;
}

interface Drawn { list: InView; geometry: InstancedBufferGeometry; show(count: number): void }
/** One size of hexagon: the tiles with their walls, and those that are only a top face. */
interface Size { material: ShaderMaterial; whole: Drawn; tops: Drawn | null }

/** Walls lower than this many pixels are left out. From far away that is most of them, and nobody can see that they are missing. */
const LOW_WALL = 0.5;
/** Factor between two scales for which the tiles are sorted anew into those with and those without walls. */
const STEP = 1.5;

/** Km by which each large hexagon stands above the lowest of its neighbours. The coast always has its edge, and so have the ends of the world. */
function drops(level: Cells): Float32Array {
  return level.top.map((top, c) => {
    if (level.isShore(c)) return Infinity;
    let drop = 0;
    for (let k = 0; k < 6; k++) { const n = level.near(c, k); drop = Math.max(drop, n < 0 || !level.has[n] ? Infinity : top - level.top[n]!); }
    return drop;
  });
}

export function createTiles(stage: Stage): TilesLayer {
  const { engine, world, cells, lie, sight } = stage;
  const object = new Group();
  const now = new Float32Array(PLATES * 4), goal = new Float32Array(PLATES * 4), marks = [0, 0, 0, 0], markGoal = [0, 0];
  const uniforms = {
    ...shared, ...tables(cells), ...waterUniforms(stage), ...lie.uniforms,
    uSlate: { value: new Color(ROCK.slate) }, uLamp: { value: new Color(GLOW.lamp) },
    uPlate: { value: now }, uPlates: { value: 0 },
    /** Hovered region, its strength, selected region, its strength. */
    uMark: { value: marks }, uShown: { value: 1 },
  };
  const [big, little] = ([cells.large, cells.small] as const).map((level, number) => {
    const { grid } = level, ids: number[] = [];
    for (let c = 0; c < grid.size; c++) if (level.has[c] && (!level.isWater(c) || level.cover[c] === 3)) ids.push(c);
    const blocks = blocksOf(ids, (c) => grid.center(c), number ? 64 : 200, grid.radius, 32);
    const material = new ShaderMaterial({ uniforms, defines: { LEVEL: number }, vertexShader: VERTEX, fragmentShader: FRAGMENT });
    const drawn = (hasWalls: boolean) => {
      const geometry = prism(hasWalls), list = new InView(blocks, ids.length), mesh = new Mesh(geometry, material);
      geometry.setAttribute("aId", list.ids);
      mesh.frustumCulled = false;
      object.add(mesh);
      return { list, geometry, show(count: number) { geometry.instanceCount = count; mesh.visible = count > 0; } };
    };
    // Small hexagons only show close up, where walls can be seen.
    return { material, whole: drawn(true), tops: number ? null : drawn(false) };
  }) as [Size, Size];
  const drop = drops(cells.large);
  let limit = 0, isClose = false;
  // Small hexagons replace the large ones as soon as the change begins: they start as its exact copy.
  const choose = (hasWalls: boolean) => (id: number, out: Uint32Array, n: number) => { if (drop[id]! >= limit === hasWalls && !(isClose && cells.covered[id])) out[n++] = id; return n; };
  const withWalls = choose(true), withoutWalls = choose(false);

  const codes = world.manifest.regions, linear = new Color();
  const setPlates = (plates: ReadonlyMap<string, Plate>) => {
    for (let r = 0; r < PLATES; r++) {
      const { color, height } = r === 0 ? OUTSIDE : plates.get(codes[r] ?? "") ?? NO_DATA;
      linear.set(color);
      goal.set([linear.r, linear.g, linear.b, height], r * 4);
    }
    engine.invalidate();
  };
  setPlates(new Map());
  now.set(goal);

  /** Move colours, heights and marks towards their goals. */
  const ease = (dt: number) => {
    const t = 1 - Math.exp(-dt / EASE_SECONDS);
    let busy = false;
    const step = (from: number, to: number) => {
      if (from === to) return to;
      if (Math.abs(to - from) < 1e-3) return to;
      busy = true;
      return from + (to - from) * t;
    };
    for (let i = 0; i < now.length; i++) now[i] = step(now[i]!, goal[i]!);
    for (const m of [0, 1]) marks[m * 2 + 1] = step(marks[m * 2 + 1]!, markGoal[m]!);
    return busy;
  };

  const heightAt = (x: number, y: number, frame: Frame) => {
    const share = frame.mix.fundamentals / Math.max(frame.mix.hex + frame.mix.fundamentals, 1e-6);
    const { z0, z1 } = world.ground(x, y), z = z0 + (z1 - z0) * frame.detail, relief = shared.uRelief.value;
    if (!share) return z * relief;
    const code = world.regionAt(x, y), plate = now[Math.max(codes.indexOf(code ?? ""), 0) * 4 + 3]!;
    return (z + ((z <= -1 && !code ? z : plate) - z) * share) * relief;
  };

  return {
    id: "tiles", object,
    update(frame) {
      const { hex, fundamentals } = frame.mix, view = sight(frame);
      uniforms.uPlates.value = fundamentals / Math.max(hex + fundamentals, 1e-6);
      uniforms.uShown.value = frame.shown("tiles");
      const step = Math.ceil(Math.log(frame.scale) / Math.log(STEP));
      isClose = frame.detail > 0;
      // Plates rise far above their neighbours, so in Fundamentals every tile keeps its walls. Else the most tilted view decides.
      limit = fundamentals > 0 ? 0 : LOW_WALL / (STEP ** step * Math.sin((MAX_PITCH * Math.PI) / 180));
      const rule = (fundamentals > 0 ? 0 : step + 64) * 2 + Number(isClose);
      big.whole.show(big.whole.list.update(view, rule, withWalls));
      big.tops!.show(limit > 0 ? big.tops!.list.update(view, rule, withoutWalls) : 0);
      little.whole.show(isClose ? little.whole.list.update(view) : 0);
      if (ease(frame.animate || frame.mode === "fundamentals" ? frame.dt || 0.016 : 10)) engine.invalidate();
    },
    setPlates,
    mark(hovered, selected) {
      [hovered, selected].forEach((code, m) => {
        const r = code ? codes.indexOf(code) : -1;
        markGoal[m] = r > 0 ? 1 : 0;
        if (r > 0) marks[m * 2] = r;
      });
      engine.invalidate();
    },
    heightAt,
    /** Only the raised plates of Fundamentals. Everywhere else the true shapes of the states decide (`flat/picking.ts`). */
    pick(px, py, frame): Hit | null {
      if (frame.mix.fundamentals <= 0.5) return null;
      // Follow the line of sight down to the plates: each step corrects the height of the last.
      let z = frame.camera.groundZ, at = frame.camera.groundAt(px, py, z);
      for (let i = 0; i < 6 && at; i++) {
        const next = heightAt(at[0], at[1], frame);
        if (Math.abs(next - z) < 0.05) break;
        z += (next - z) * 0.7;
        at = frame.camera.groundAt(px, py, z);
      }
      const id = at ? world.regionAt(at[0], at[1]) : null;
      // Behind everything else that can be clicked.
      return at && id ? { kind: "region", layer: "tiles", id, x: at[0], y: at[1], distance: 1e6 } : null;
    },
    dispose() { for (const { material, whole, tops } of [big, little]) { material.dispose(); whole.geometry.dispose(); tops?.geometry.dispose(); } },
  };
}

const LOOKUP = /* glsl */ `
uniform vec4 uPlate[${PLATES}];
uniform float uPlates, uShown;
uniform float uMark[4];

/** Turn and shift of the pattern on one tile, so no two tiles look the same. Fields and streets keep to four directions. */
vec4 turnOf(uvec2 c, uvec4 cell) {
  float a = random(c, 11u), b = random(c, 12u);
  int cover = coverOf(cell);
  bool square = cover == 4 || cover == 12;
  float angle = square ? 1.5707963 * floor(a * 4.0) + 0.34 * (b - 0.5) : cover == 7 ? 0.5 + 0.7 * (a - 0.5) + 3.1415927 * step(0.8, b) : 6.2831853 * a;
  return vec4(cos(angle), sin(angle), random(c, 13u), random(c, 14u));
}`;

const VERTEX = /* glsl */ `
${TERRAIN}
${LOOKUP}
attribute vec2 corner;  // x: corner of the top face, or 0 and 1 for the ends of a wall. y: 1 at the top, 0 at the foot
attribute float side;   // -1 on the top face, else 0 to 2 for the walls
attribute uint aId;
flat varying uvec4 vCell;
flat varying ivec2 vHex;
flat varying vec4 vTurn;
flat varying vec3 vRiseA, vRiseB;
flat varying float vSide;  // -1 on the top face, else the neighbour that the wall faces
varying vec2 vAt;
varying vec3 vWorld;
varying vec2 vWall;  // km below the top and above the foot
const vec2 CORNER[6] = vec2[6](${[0, 1, 2, 3, 4, 5].map((k) => `vec2(${hexCorner(k).map((v) => v.toFixed(7)).join(", ")})`).join(", ")});

#if LEVEL == 1
  #define RADIUS SMALL_R
  #define SIZE SMALL_SIZE
  #define TABLE uSmall
#else
  #define RADIUS LARGE_R
  #define SIZE LARGE_SIZE
  #define TABLE uLarge
#endif

/** Height of a tile now, while hexagons change size and while regions rise. */
float heightOf(ivec2 c, uvec4 cell) {
  #if LEVEL == 1
    float top = smallTop(c, cell);
  #else
    float top = topOf(cell);
  #endif
  if (uPlates > 0.0 && !isWater(cell)) top = mix(top, uPlate[regionOf(cell)].w, uPlates);
  return top * uRelief;
}

void main() {
  vHex = ivec2(int(aId) % SIZE.x, int(aId) / SIZE.x);
  vCell = texelFetch(TABLE, vHex, 0);
  vec2 middle = hexCenter(vHex, RADIUS), towards = cameraPosition.xy - middle + 1e-3;
  int number = int(corner.x), wall = -1;
  if (side >= 0.0) {
    // Of the six sides only three can face the reader: the one closest to his direction, and one on each side of it.
    wall = (int(floor(atan(towards.y, towards.x) / 1.0471976 + 0.5)) + 5 + int(side)) % 6;
    number = (wall + number) % 6;
  }
  vSide = float(wall);
  vTurn = turnOf(uvec2(vHex), vCell);
  vRiseA = risesOf(vCell.z) * uRelief;
  vRiseB = risesOf(vCell.z >> 12) * uRelief;
  float top = heightOf(vHex, vCell), foot = top;
  if (wall >= 0) {
    ivec2 n = hexNext(vHex, wall);
    uvec4 other = inGrid(n, SIZE) ? texelFetch(TABLE, n, 0) : uvec4(0u);
    foot = exists(other) ? min(top, heightOf(n, other)) : (SEA_Z - 1.0) * uRelief;
  } else if (uPlates > 0.0) {
    // Regions rise together, so only their outer edges throw shade.
    vec3 a = vec3(0.0), b = vec3(0.0);
    for (int k = 0; k < 6; k++) {
      ivec2 n = hexNext(vHex, k);
      uvec4 other = inGrid(n, SIZE) ? texelFetch(TABLE, n, 0) : uvec4(0u);
      float rise = exists(other) ? max(heightOf(n, other) - top, 0.0) : 0.0;
      if (k < 3) a[k] = rise; else b[k - 3] = rise;
    }
    vRiseA = a; vRiseB = b;
  }
  float z = corner.y > 0.5 ? top : foot;
  vWall = vec2(top - z, z - foot);
  vAt = CORNER[number] * RADIUS;
  vWorld = vec3(middle + vAt, z);
  gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
}`;

const FRAGMENT = /* glsl */ `
${TERRAIN}
${WATER}
${LIE}
${LOOKUP}
uniform vec3 uSlate, uLamp;
flat varying uvec4 vCell;
flat varying ivec2 vHex;
flat varying vec4 vTurn;
flat varying vec3 vRiseA, vRiseB;
flat varying float vSide;
varying vec2 vAt;
varying vec3 vWorld;
varying vec2 vWall;

#if LEVEL == 1
  #define RADIUS SMALL_R
#else
  #define RADIUS LARGE_R
#endif

// By cover, in the order of \`COVER\`: strength of the tone of its pattern, and of its relief.
const float TONE[15] = float[15](0.2, 0.0, 0.0, 0.0, 0.62, 0.58, 0.55, 0.5, 0.62, 0.62, 0.62, 0.6, 0.55, 0.3, 0.3);
const float BUMP[15] = float[15](0.4, 0.0, 0.0, 0.0, 0.75, 0.8, 0.95, 0.9, 0.95, 0.95, 0.95, 0.8, 0.8, 0.8, 0.5);

/** Colour of a lake. */
vec3 lake(uvec4 cell, vec2 at, float radius, float px) {
  vec3 wave = waves(vWorld.xy);
  // The middle of a large lake is as dark as the sea.
  vec3 tone = rim(mix(mix(uDeep, uShelf, 0.6), uLake, smoothstep(0.25, 0.85, floorAt(vWorld.xy).y)) * (1.0 + 0.16 * wave.x), vWorld.xy, shoreAt(at, shoreOf(cell), radius), radius, px, 0.55 * uRelief);
  tone *= 1.0 - 0.3 * fineLine(edgeAt(at, radius), 0.02 * radius, px);
  return shade(tone, normalize(vec3(wave.yz * 0.5, 1.0)), 1.0);
}

/** The dry High Plains, from Nebraska to the Texas Panhandle, water their fields from wells. East of them rain is enough. \`middle\` is that of the tile. */
bool isIrrigated(vec2 middle, uvec2 id) { return abs(middle.x + 470.0) < 190.0 + 90.0 * random(id, 23u) && abs(middle.y - 1700.0) < 560.0 + 90.0 * random(id, 24u); }

/** Colour of a top face in the evening light. \`at\` is the place on the tile in km from its middle, \`range\` the sun that mountains leave. */
vec3 ground(uvec2 id, uvec4 cell, vec4 turn, vec3 riseA, vec3 riseB, vec2 at, float radius, float px, float range) {
  int cover = coverOf(cell);
  vec3 tone = toneOf(cell), glow = vec3(0.0), normal = vec3(0.0, 0.0, 1.0);
  float edge = edgeAt(at, radius);

  // Surface
  float plain = 1.0 - uPlates;
  vec2 uv = mat2(turn.x, turn.y, -turn.y, turn.x) * at / (2.0 * radius) + turn.zw;
  // Bushes would be specks before they blend, so they blend earlier.
  vec4 look = pattern(uv, cover == 4 && isIrrigated(vWorld.xy - at, id) ? ${PATTERN.pivot} : COVER_PATTERN[cover], 2.0 * radius, cover == 6 ? 2.0 * px : px);
  float value = (look.r * 2.0 - 1.0) * TONE[cover] * plain;
  tone *= value > 0.0 ? 1.0 + 0.9 * value : 1.0 / (1.0 - 1.1 * value);
  tone *= mix(1.0, floorLight(treesOf(cell)), plain);
  normal.xy = mat2(turn.x, -turn.y, turn.y, turn.x) * (look.gb * 2.0 - 1.0) * BUMP[cover] * plain;
  if (cover == 11) {
    tone = mix(tone, uLake * 0.8, look.a * 0.85 * plain);
    normal.xy *= 1.0 - look.a;
  } else if (cover == 12) {
    // From far away single lamps melt together. They then count more, so a town keeps its glow.
    glow = uLamp * look.a * (0.35 + 1.5 * townOf(cell)) * mix(3.6, 1.15, smoothstep(1.5, 9.0, uScale)) * plain;
  }
  tone = mix(tone, uPlate[regionOf(cell)].rgb * (0.985 + 0.03 * random(id, 21u)), uPlates);

  // Edges: how far away each of the six is, in km
  vec3 out_ = vec3(dot(at, D0), dot(at, D1), dot(at, D2)), apothem = vec3(radius * 0.8660254);
  vec3 toA = apothem - out_, toB = apothem + out_;

  // A fine bevel. It is only light on the surface: no triangles, and it can never flicker.
  float wide = 0.05 * radius, least = 1.3 * px, bevel = (1.0 - smoothstep(0.0, max(wide, least), edge)) * min(1.0, wide / least);
  vec3 size = abs(out_);
  vec2 outward = size.x >= max(size.y, size.z) ? D0 * sign(out_.x) : size.y >= size.z ? D1 * sign(out_.y) : D2 * sign(out_.z);
  normal.xy += outward * bevel * 0.75;

  // Shade in the corner under a higher neighbour, and the shadow that neighbour throws when it stands towards the sun.
  // From far away a small step throws no shade that anybody could see, and on the plains there is no other.
  float ao = 1.0, lit = 1.0;
  vec3 rises = max(riseA, riseB);
  if (max(rises.x, max(rises.y, rises.z)) > mix(0.25, 0.0, smoothstep(1.5, 3.0, uScale))) {
    vec3 reach = vec3(0.30 * radius);
    vec3 closeA = (1.0 - exp(-riseA / 2.2)) * exp(-toA / reach), closeB = (1.0 - exp(-riseB / 2.2)) * exp(-toB / reach);
    ao = 1.0 - 0.62 * min(1.0, dot(closeA, vec3(1.0)) + dot(closeB, vec3(1.0)));
    vec2 towards = normalize(uSun.xy);
    vec3 speed = vec3(dot(towards, D0), dot(towards, D1), dot(towards, D2)), side = step(0.0, speed);
    vec3 way = mix(toB, toA, side) / max(abs(speed), 1e-3), rise = mix(riseB, riseA, side);
    float far = min(way.x, min(way.y, way.z)), high = way.x <= far ? rise.x : way.y <= far ? rise.y : rise.z;
    float shadow = high * length(uSun.xy) / uSun.z;
    if (high > 0.02) lit = smoothstep(shadow * 0.8 - px, shadow * 1.05 + px, far);
  }
  // And the long shadow of a mountain range.
  lit = min(lit, mix(1.0, range, plain * uRelief));

  vec3 color = shade(tone, normalize(normal), ao, mix(0.18, 1.0, lit)) + glow;

  // Dark joint between tiles
  float joint = fineLine(edge, 0.026 * radius, px);
  color *= 1.0 - joint * mix(0.62, 0.34, uPlates);

  // Borders of a marked region
  int region = regionOf(cell);
  if (region > 0 && uMark[1] + uMark[3] > 0.0) {
    vec3 a = mix(vec3(1e3), toA, flagsOf(bordersOf(cell))), b = mix(vec3(1e3), toB, flagsOf(bordersOf(cell) >> 3));
    a = min(a, b);
    float border = min(a.x, min(a.y, a.z));
    float hot = float(int(uMark[0]) == region) * uMark[1], held = float(int(uMark[2]) == region) * uMark[3], on = max(hot * 0.55, held);
    color *= 1.0 + 0.16 * hot + 0.12 * held;
    color += on * vec3(0.55, 0.62, 0.66) * (0.8 * fineLine(border - 0.05 * radius, 0.06 * radius, px * 1.3) + 0.10 * exp(-border / (0.4 * radius)));
  }
  return color;
}

vec3 face(uvec2 id, uvec4 cell, vec4 turn, vec3 riseA, vec3 riseB, vec2 at, float radius, float px, float range) {
  vec3 color;
  if (isWater(cell)) color = lake(cell, at, radius, px);
  else color = ground(id, cell, turn, riseA, riseB, at, radius, px, range);
  return color;
}

/** The side of a tile: cut ground, darker towards the foot. */
vec3 wall(uvec4 cell, float px) {
  int k = int(vSide);
  vec2 out_ = (k % 3 == 0 ? D0 : k % 3 == 1 ? D1 : D2) * (k < 3 ? 1.0 : -1.0);
  vec3 tone = mix(mix(toneOf(cell), uSlate, 0.25), uPlate[regionOf(cell)].rgb, uPlates);
  float band = sin(vWorld.z * 5.1 + 0.4 * sin(vWorld.x * 0.21) + 0.4 * sin(vWorld.y * 0.17)) * smoothstep(0.35, 0.08, px);
  tone *= (0.92 + 0.10 * band * (1.0 - uPlates));
  float lip = 1.0 - smoothstep(0.0, max(0.035 * RADIUS, px), vWall.x), foot = smoothstep(0.0, 0.16 * RADIUS + 0.5 * (vWall.x + vWall.y), vWall.y);
  return shade(tone * (1.0 + 0.55 * lip), vec3(out_, 0.0), mix(0.55, 1.0, foot));
}

void main() {
  float px = length(vec2(length(dFdx(vWorld)), length(dFdy(vWorld)))) * 0.72; // km for each pixel
  vec3 color;
  if (vSide >= 0.0) color = wall(vCell, px);
  else {
    float range = lieSeen(vWorld.xy).z;
    color = face(uvec2(vHex), vCell, vTurn, vRiseA, vRiseB, vAt, RADIUS, px, range);
    #if LEVEL == 1
      if (uDetail < 1.0) {
        // Start as the exact copy of the large tile under this point, joints included.
        ivec2 l = hexAt(vWorld.xy, LARGE_R);
        uvec4 cell = largeCell(l);
        if (isWater(cell) == isWater(vCell)) {
          vec3 before = face(uvec2(l), cell, turnOf(uvec2(l), cell), risesOf(cell.z) * uRelief * (1.0 - uPlates), risesOf(cell.z >> 12) * uRelief * (1.0 - uPlates),
            vWorld.xy - hexCenter(l, LARGE_R), LARGE_R, px, range);
          color = mix(before, color, settle(random(uvec2(vHex), 3u)));
        }
      }
    #endif
  }
  gl_FragColor = vec4(fadeOut(haze(color, vWorld.xy), vWorld.xy), uShown);
  #include <colorspace_fragment>
}`;
