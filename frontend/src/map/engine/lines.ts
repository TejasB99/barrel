import {
  BufferAttribute, Color, CustomBlending, DataTexture, FloatType, Group, InstancedBufferGeometry, InstancedInterleavedBuffer,
  InterleavedBufferAttribute, Mesh, OneFactor, OneMinusSrcAlphaFactor, RGBAFormat, ShaderMaterial, Vector2, Vector3, type Texture,
} from "three";
import { EXTENT, LARGE, SMALL, type HexGrid, type XY } from "./geo";
import { SHADING, SINKING, shared } from "./shading";
import type { Evidence, Frame, Ground } from "./types";

/**
 * Lines on the map: borders, rivers, pipelines, movements and sea lanes.
 *
 *   const rivers = new LineSet([{ id: "ohio", points, color: "#3b6f86", width: 1.5 }], { world });
 *   group.add(rivers.object);
 *   update(frame) { return rivers.update(frame, frame.shown("rivers")); }
 *
 * Give it points on the map plane. It leaves out detail too small to see, lays the line over the hexagons, draws only
 * what is in view, and finds the line nearest to the pointer. Changing a style is cheap: it does not touch the points.
 */

/** Anything that knows the ground height. `World` does; a trial page can bring its own. */
export interface Grounded { ground(x: number, y: number): Ground }

export interface LineStyle {
  color: string;
  /** Pixels. */
  width: number;
  /** Width in km, for a line that grows with the map. It is then never thinner than `width`. */
  km?: number;
  /** 0 to 1. A line at 0 costs almost nothing. */
  opacity?: number;
  /** Observed is solid, estimated has long dashes, illustrative has dots. */
  evidence?: Evidence;
  /** Speed of the light marks in pixels a second, about 14 for calm movement. Below 0 they run against the points. */
  flow?: number;
  /** Pixels over which the line fades in and out: one number for both ends, or start and end. */
  fade?: number | readonly [number, number];
  /** Pixels of soft dark edge on each side, which lifts a line off busy ground. */
  casing?: number;
  /** Pixels of soft light around the line, in its own colour. */
  glow?: number;
  /** Height in km at which the line lies in Fundamentals, where whole regions rise as plates. Without it: the ground. */
  plate?: number;
}

export interface Line extends LineStyle {
  id: string;
  /** Map plane, in km. A ring repeats its first point at the end. */
  points: readonly XY[];
}

export interface LineOptions {
  /** Lay the lines over this ground. Without it they lie flat at sea level. */
  world?: Grounded | null;
  /** How far lines shine through higher ground in front of them, in pixels. */
  bias?: number;
  /** 0 keeps the width equal on screen in every direction, best for thin lines. 1 lays a wide ribbon on the ground. */
  lie?: number;
  /** Place among the other things in the same layer; higher lies on top. */
  order?: number;
  /** Fade the lines out far beyond the map plane, together with the land there. Shapes are cut off a little farther out. */
  sinks?: boolean;
  /** On a flat map the lines keep their least width, however wide they are in km. A river is then a fine line, as on a chart. */
  thin?: boolean;
  /** Shade the lines like water in a bed: the bank towards the low sun leaves them in shade, and the far side catches light. */
  carved?: boolean;
  /** Shade the lines like pipes that lie on the ground: bright towards the low sun, dark on the far side. It shows from a few pixels of width on. */
  round?: boolean;
  /** On the flat map, fade the lines out in some squares where something finer is drawn: one pixel for each square of `size` km. */
  gaps?: { picture: Texture; size: number };
  /**
   * Leave out this many times more detail than usual, and islands too narrow to see as an area. A bright outline then
   * reads as one calm line, where a fine coast would turn into beads.
   */
  coarse?: number;
}

/** The nearest point of the nearest line. */
export interface LineHit { id: string; distance: number; x: number; y: number }

// Geometry

const NEAR = 1e-3; // One metre: points closer than this are one point.

/** Shares of the way from a to b, between 0 and 1, at which a straight piece crosses hexagon edges. */
function crossings(a: XY, b: XY, grid: HexGrid, found: number[]) {
  const dx = b[0] - a[0], dy = b[1] - a[1], apothem = grid.width / 2;
  // Walk from hexagon to hexagon. Only the centre matters, so this also works beyond the edge of the grid.
  const start = grid.cellAt(a[0], a[1]);
  if (start < 0) return;
  let [cx, cy] = grid.center(start), t = 0;
  for (let guard = 0; guard < 4000; guard++) {
    let exit = Infinity, ex = 0, ey = 0;
    for (let k = 0; k < 6; k++) {
      const nx = EDGE_X[k]!, ny = EDGE_Y[k]!, speed = dx * nx + dy * ny;
      if (speed <= 1e-12) continue;
      const at = (apothem - (a[0] - cx) * nx - (a[1] - cy) * ny) / speed;
      if (at < exit) { exit = at; ex = nx; ey = ny; }
    }
    if (exit >= 1) return;
    t = Math.max(t, exit);
    if (t > 0) found.push(t);
    cx += ex * grid.width;
    cy += ey * grid.width;
  }
}
const EDGE_X = [0, 1, 2, 3, 4, 5].map((k) => Math.cos((k * Math.PI) / 3));
const EDGE_Y = [0, 1, 2, 3, 4, 5].map((k) => Math.sin((k * Math.PI) / 3));

/**
 * Lay a line over the hexagons: cut it wherever it crosses an edge, so each piece lies on one tile at either level.
 *
 * Returns x, y, z0, z1 for each point. The heights belong to the piece that **starts** at the point, because the ground
 * steps up or down exactly there. The last point repeats the heights of the last piece. Without a world the line is flat
 * and gets no cuts. `fine` adds the cuts of the small hexagons.
 */
export function drape(points: readonly XY[], world: Grounded | null, fine = true): Float32Array {
  const out: number[] = [];
  const add = (x: number, y: number, z0: number, z1: number) => out.push(x, y, z0, z1);
  let last: Ground = { z0: 0, z1: 0 }, end: XY | null = null;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1]!, b = points[i]!, length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (length < NEAR) continue;
    const cuts = [0];
    if (world) {
      const found: number[] = [];
      crossings(a, b, LARGE, found);
      if (fine) crossings(a, b, SMALL, found);
      found.sort((p, q) => p - q);
      for (const t of found) if ((t - cuts.at(-1)!) * length > NEAR && (1 - t) * length > NEAR) cuts.push(t);
    }
    cuts.forEach((t, k) => {
      const middle = (t + (cuts[k + 1] ?? 1)) / 2;
      if (world) last = world.ground(a[0] + (b[0] - a[0]) * middle, a[1] + (b[1] - a[1]) * middle);
      add(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, last.z0, last.z1);
    });
    end = b;
  }
  if (end) add(end[0], end[1], last.z0, last.z1);
  return new Float32Array(out);
}

/** Leave out points that lie closer than `tolerance` km to the line without them (Douglas and Peucker, 1973). */
export function simplify(points: readonly XY[], tolerance: number): readonly XY[] {
  if (tolerance <= 0 || points.length < 3) return points;
  const keep = new Uint8Array(points.length), stack: [number, number][] = [];
  keep[0] = keep[points.length - 1] = 1;
  const ring = isRing(points), half = points.length >> 1;
  // The two ends of a ring are one point, which would hide every bend. Start from two opposite points instead.
  if (ring) { keep[half] = 1; stack.push([0, half], [half, points.length - 1]); } else stack.push([0, points.length - 1]);
  while (stack.length) {
    const [i, j] = stack.pop()!, a = points[i]!, b = points[j]!;
    const dx = b[0] - a[0], dy = b[1] - a[1], square = dx * dx + dy * dy;
    let far = tolerance * tolerance, at = -1;
    for (let k = i + 1; k < j; k++) {
      const px = points[k]![0] - a[0], py = points[k]![1] - a[1];
      const t = square ? Math.min(1, Math.max(0, (px * dx + py * dy) / square)) : 0;
      const gap = (px - dx * t) ** 2 + (py - dy * t) ** 2;
      if (gap > far) { far = gap; at = k; }
    }
    if (at < 0) continue;
    keep[at] = 1;
    stack.push([i, at], [at, j]);
  }
  return points.filter((_, i) => keep[i]);
}

/** A smooth line through a few points, for corridors and lanes (Catmull and Rom, 1974, without loops at close points). */
export function curve(points: readonly XY[], step = 8): XY[] {
  if (points.length < 3) return [...points];
  const out: XY[] = [points[0]!];
  const mirror = (a: XY, b: XY): XY => [2 * a[0] - b[0], 2 * a[1] - b[1]];
  const through = [mirror(points[0]!, points[1]!), ...points, mirror(points.at(-1)!, points.at(-2)!)];
  for (let i = 1; i + 2 < through.length; i++) {
    const [p0, p1, p2, p3] = [through[i - 1]!, through[i]!, through[i + 1]!, through[i + 2]!];
    const knot = (a: XY, b: XY) => Math.max(Math.hypot(b[0] - a[0], b[1] - a[1]) ** 0.5, 1e-4);
    const t1 = knot(p0, p1), t2 = t1 + knot(p1, p2), t3 = t2 + knot(p2, p3);
    const pieces = Math.max(1, Math.ceil(Math.hypot(p2[0] - p1[0], p2[1] - p1[1]) / step));
    for (let k = 1; k <= pieces; k++) {
      const t = t1 + ((t2 - t1) * k) / pieces;
      const mix = (a: XY, b: XY, ta: number, tb: number): XY => {
        const u = (t - ta) / (tb - ta);
        return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u];
      };
      const a = mix(p0, p1, 0, t1), b = mix(p1, p2, t1, t2), c = mix(p2, p3, t2, t3);
      out.push(k === pieces ? p2 : mix(mix(a, b, 0, t2), mix(b, c, t1, t3), t1, t2));
    }
  }
  return out;
}

/** A place along a draped line, for a ship or a mark that travels on it. */
export interface Stop { x: number; y: number; z0: number; z1: number; /** Direction of travel in radians, anticlockwise from east. */ angle: number }

/** Length of a draped line in km. */
export function lengthOf(line: Float32Array): number {
  let sum = 0;
  for (let i = 4; i < line.length; i += 4) sum += Math.hypot(line[i]! - line[i - 4]!, line[i + 1]! - line[i - 3]!);
  return sum;
}

/** The place `km` along a draped line. */
export function pointAt(line: Float32Array, km: number): Stop {
  let left = Math.max(km, 0);
  for (let i = 4; ; i += 4) {
    const dx = line[i]! - line[i - 4]!, dy = line[i + 1]! - line[i - 3]!, length = Math.hypot(dx, dy);
    if (left <= length || i + 4 >= line.length) {
      const t = Math.min(left / Math.max(length, NEAR), 1);
      return { x: line[i - 4]! + dx * t, y: line[i - 3]! + dy * t, z0: line[i - 2]!, z1: line[i - 1]!, angle: Math.atan2(dy, dx) };
    }
    left -= length;
  }
}

/** Mean width of a closed shape in km: 2 for a long strip two kilometres wide. */
function widthOf(ring: readonly XY[]): number {
  let area = 0, around = 0;
  for (let i = 1; i < ring.length; i++) {
    const [ax, ay] = ring[i - 1]!, [bx, by] = ring[i]!;
    area += ax * by - bx * ay;
    around += Math.hypot(bx - ax, by - ay);
  }
  return Math.abs(area) / Math.max(around, NEAR);
}

const isRing = (points: readonly XY[]) =>
  points.length > 3 && Math.hypot(points[0]![0] - points.at(-1)![0], points[0]![1] - points.at(-1)![1]) < NEAR;

// Drawing

/** Numbers for each stored point: x, y, z0, z1, km along the line (below 0: only there to shape the join), line number. */
const STRIDE = 6;
/** Four texels hold the style of one line, and 256 lines share a row. */
const TEXELS = 4, COLUMNS = 256;
const STYLES: Record<Evidence, number> = { observed: 0, estimated: 1, illustrative: 2 };

/**
 * Up to each scale, points this close to the line (in km) are left out. That is less than half a pixel, so nobody sees it.
 * Close up, most of a long coast is out of view. A large set is then cut into chunks of this many km, and only those in
 * view are drawn.
 */
const TIERS = [
  { upTo: 0.4, tolerance: 1.1, chunk: 0 }, { upTo: 0.75, tolerance: 0.6, chunk: 0 }, { upTo: 1.4, tolerance: 0.32, chunk: 1200 },
  { upTo: 2.6, tolerance: 0.17, chunk: 600 }, { upTo: Infinity, tolerance: 0, chunk: 300 },
] as const;
/** Below this scale a step between two hexagons is less than a pixel high on the plains, and one or two among mountains. */
const STEPS_FROM = 0.9;
/** Smaller sets than this, in points, are not worth cutting. */
const CHUNK_FROM = 6000;

/** Canvas size in CSS pixels, shared by every set of lines. */
const canvas = { value: new Vector2(1, 1) };

/**
 * The scale that sets the length of dashes: last one, present one, and how far the change between them has come. It moves
 * in steps of two with a short cross-fade, so a pattern stays fixed to the ground instead of sliding while the map zooms.
 */
const beat = { value: new Vector3(1, 1, 1) };
const BEAT_MS = 220;
let step = Number.NaN, stepped = 0;

function keepBeat({ scale, animate }: Frame): boolean {
  const level = Math.log2(scale), now = performance.now();
  if (!(Math.abs(level - step) < 0.56)) {
    beat.value.x = 2 ** (Number.isNaN(step) ? Math.round(level) : step);
    step = Math.round(level);
    beat.value.y = 2 ** step;
    stepped = now;
  }
  beat.value.z = animate ? Math.min((now - stepped) / BEAT_MS, 1) : 1;
  return beat.value.z < 1;
}

const VERTEX = /* glsl */ `
${SHADING}
attribute vec3 corner;        // x: 0 start, 1 end. y: side. z: 0 the piece itself, 1 the step of the ground before it.
attribute vec4 p0, p1, p2;    // Point before, start, end: x, y and the ground height at both levels.
attribute vec2 p3, q1, q2;    // Point after; km along and line number at start and end.
uniform sampler2D uLines;
uniform vec2 uCss;
uniform vec3 uBeat;
uniform float uLie, uBias, uShown, uPlates, uThin;

varying vec2 vAt, vWorld;
flat varying vec4 vColor, vShape, vRun, vTurn, vStep, vOver, vMove, vJoinA, vJoinB, vHigh;
flat varying vec2 vWide;

vec4 style(int k) { int n = int(q1.y + 0.5); return texelFetch(uLines, ivec2((n % ${COLUMNS}) * ${TEXELS} + k, n / ${COLUMNS}), 0); }
vec2 unit(vec2 v) { float l = length(v); return l > 1e-5 ? v / l : vec2(0.0); }
vec2 pixel(vec2 at, float z) { vec4 c = projectionMatrix * (viewMatrix * vec4(at, z, 1.0)); return (c.xy / c.w * 0.5 + 0.5) * uCanvas; }
/** Direction across the line that halves a bend, on screen. Zero at an open end, or where a line turns back on itself. */
vec2 halving(vec2 a, vec2 b, float ratio) {
  if (a == vec2(0.0) || b == vec2(0.0) || dot(a, b) < -0.94) return vec2(0.0);
  vec2 t = a + b;
  return vec2(t.x * ratio, t.y);
}

void main() {
  vAt = vWorld = vec2(0.0);
  vColor = vShape = vRun = vTurn = vStep = vOver = vMove = vJoinA = vJoinB = vHigh = vec4(0.0);
  vWide = vec2(0.0);
  gl_Position = vec4(0.0, 0.0, 2.0, 1.0); // Behind everything: nothing is drawn.
  if (q1.x < 0.0 || q2.x < 0.0) return;
  vColor = style(0);
  vColor.a *= uShown;
  if (vColor.a < 0.004) return;
  vec4 size = style(1), edge = style(3);
  vMove = style(2);

  // Work in pixels on the ground, with the axes turned to the screen. Tilt shortens the second axis on screen, so a
  // line that keeps its width there is measured in shortened units, and a ribbon that lies on the ground is not.
  vec2 east = vec2(viewMatrix[0][0], viewMatrix[1][0]), north = vec2(-east.y, east.x);
  float tilt = viewMatrix[2][2], squash = mix(tilt, 1.0, uLie);
  mat2 toPlane = mat2(east.x, north.x * squash, east.y, north.y * squash);
  float len = length(toPlane * (p2.xy - p1.xy));
  if (len < 1e-6) return;
  vec2 before = unit(toPlane * (p1.xy - p0.xy)), dir = unit(toPlane * (p2.xy - p1.xy)), after = unit(toPlane * (p3 - p2.xy));

  vec3 rises = mix(vec3(p0.z, p1.z, p2.z), vec3(p0.w, p1.w, p2.w), uDetail);
  rises = mix(rises, edge.zzz, edge.w * uPlates) * uRelief;
  float was = rises.x, z = rises.y, next = rises.z;
  float focal = projectionMatrix[1][1] * uCss.y * 0.5;
  bool step = corner.z > 0.5;
  vec3 world = vec3(step || corner.x < 0.5 ? p1.xy : p2.xy, z);
  float k = focal / -(viewMatrix * vec4(world, 1.0)).z;
  float middle = focal / -(viewMatrix * vec4((p1.xy + p2.xy) * 0.5, z, 1.0)).z;
  float broad = size.y * mix(1.0, uRelief, uThin); // Width in km.
  float wide = max(size.x, broad * k) * 0.5;
  float reach = max(wide, 1.2) + 1.5 + max(edge.x, edge.y * 2.0);
  vShape = vec4(wide, edge.x, edge.y, size.z);
  vRun = vec4(q1.x, q2.x, len * middle, 0.0);
  vWide = max(vec2(size.x), broad * uBeat.xy);
  vMove.w = size.w;

  // Pieces meet on the line that halves the bend, so no pixel is drawn twice and a see-through line has an even tone.
  // Both pieces work that line out from the same numbers in the same way: they never disagree about a pixel.
  vJoinA = vec4(pixel(p1.xy, z), halving(before, dir, tilt / squash));
  vJoinB = vec4(pixel(p2.xy, z), halving(dir, after, tilt / squash));
  vHigh = uRelief > 0.0 ? vec4(pixel(p1.xy, was), pixel(p2.xy, next)) : vec4(vJoinA.xy, vJoinB.xy);

  vec2 shift = vec2(0.0);
  if (step) {
    // The ground steps here, so the line runs up or down the side of the tile.
    float drop = abs(z - was) * viewMatrix[2][1] * k;
    if (drop < 0.3) return;
    bool top = corner.x < 0.5;
    world.z = top ? max(z, was) : min(z, was);
    vAt = vec2(corner.y * reach, top ? reach : -drop - reach);
    shift = vec2(vAt.x, top ? reach : -reach) / (0.5 * uCss);
    vStep = vec4(drop, z > was ? 1.0 : -1.0, tilt / squash, smoothstep(0.3, 1.1, drop));
    vTurn = vec4(dir, before);
  } else {
    vec2 side = vec2(-dir.y, dir.x), bend = corner.x < 0.5 ? before : after;
    vTurn = vec4(dot(before, dir), dot(before, side), dot(after, dir), dot(after, side));
    // Room for the round join, which is smaller than the full round end of an open line.
    float extra = (corner.x < 0.5 ? vJoinA.zw : vJoinB.zw) == vec2(0.0) ? reach
      : min(reach, reach * abs(dot(bend, side)) / (1.0 + dot(bend, dir)) + 1.0);
    float along = corner.x < 0.5 ? -extra : extra;
    // Where a neighbour lies on higher ground, it covers part of this piece on screen. The fragment shader leaves that out.
    float rise = viewMatrix[2][1] * middle * squash / tilt;
    vOver = vec4(vec2(dir.y, side.y) * max(was - z, 0.0) * rise, vec2(dir.y, side.y) * max(next - z, 0.0) * rise);
    vAt = vec2(corner.x * vRun.z + along, corner.y * reach);
    vec2 move = (dir * along + side * vAt.y) / k;
    world.xy += east * move.x + north * move.y / squash;
  }
  vWorld = world.xy;
  vec4 eye = viewMatrix * vec4(world, 1.0);
  gl_Position = projectionMatrix * eye;
  // Move the depth, and only the depth, a little towards the reader, so the line never flickers against its tile. The
  // slight tilt across the line keeps it from lying level with the top of a neighbouring tile.
  float close = eye.z + (uBias + 0.1 * vAt.y) / k;
  gl_Position.z = (projectionMatrix[2][2] * close + projectionMatrix[3][2]) / -close * gl_Position.w;
  gl_Position.xy += shift * gl_Position.w;
}`;

const FRAGMENT = /* glsl */ `
${SHADING}
${SINKING}
uniform bool uSinks;
uniform float uCarved; // 1 for a bed, -1 for a pipe, 0 for a flat line.
uniform sampler2D uGaps;
uniform float uGapSize; // 0 without gaps.
uniform vec3 uCasing;
uniform vec3 uBeat;
varying vec2 vAt, vWorld;
flat varying vec4 vColor, vShape, vRun, vTurn, vStep, vOver, vMove, vJoinA, vJoinB, vHigh;
flat varying vec2 vWide;

/** Distance from a point to a half line that starts at the origin. */
float ray(vec2 p, vec2 dir) { return length(p - dir * max(dot(p, dir), 0.0)); }

/** Share of a pixel inside the line, in its dark edge and in its glow, at a distance from the middle of the line. */
vec3 cover(float far, float body, float aa) {
  float out_ = max(far - body, 0.0);
  return vec3(clamp((body - far) / aa + 0.5, 0.0, 1.0), vShape.y > 0.0 ? 1.0 - smoothstep(0.0, vShape.y, out_) : 0.0,
    vShape.z > 0.0 ? exp(-out_ / vShape.z * 1.6) : 0.0);
}

/** Coverage of one dash or dot. \`rate\` is pixels per km along the line, \`each\` the length of the pattern in km. */
float dash(float km, float across, float each, float body, float rate, float aa) {
  float u = (fract(km / each) - 0.5) * each * rate;
  float gap = vShape.w < 1.5 ? abs(u) - 0.32 * each * rate : length(vec2(u, across)) - max(body, 0.8);
  return clamp(0.5 - gap / aa, 0.0, 1.0);
}

/** A light mark: a clear front and a tail that fades out behind it. */
float mark(float km, float each, float rate, float cycles) {
  float ahead = fract(km / each - cycles) * each * rate, behind = each * rate - ahead;
  return exp(-behind / 13.0) + 1.0 - smoothstep(0.0, 2.0, ahead);
}

void main() {
  vec2 dx = dFdx(vAt), dy = dFdy(vAt), here = gl_FragCoord.xy;
  float far, across, km = vRun.x, wide = vShape.x, hidden = 1e6; // \`hidden\`: distance to a piece that already covers this one.
  vec2 slope; // Direction in which the distance grows. It gives one screen pixel its size, whatever the tilt.
  if (vStep.x > 0.0) {
    vec2 p = vec2(vAt.x, (vAt.y > 0.0 ? vAt.y : min(vAt.y + vStep.x, 0.0)) / vStep.z);
    far = length(p);
    slope = far > 0.0 ? p / far * vec2(1.0, 1.0 / vStep.z) : vec2(1.0, 0.0);
    across = vAt.x;
    vec2 up = vec2(vAt.x, vAt.y / vStep.z), low = vec2(vAt.x, (vAt.y + vStep.x) / vStep.z);
    bool rising = vStep.y > 0.0;
    if (dot(here - vJoinA.xy, vJoinA.zw) >= 0.0) hidden = ray(rising ? up : low, vTurn.xy);
    if (dot(here - vHigh.xy, vJoinA.zw) < 0.0) hidden = min(hidden, ray(rising ? low : up, -vTurn.zw));
  } else {
    bool joinA = vJoinA.zw != vec2(0.0), joinB = vJoinB.zw != vec2(0.0);
    if ((joinA && dot(here - vJoinA.xy, vJoinA.zw) < 0.0) || (joinB && dot(here - vJoinB.xy, vJoinB.zw) >= 0.0)) discard;
    if (joinA && vOver.xy != vec2(0.0) && dot(here - vHigh.xy, vJoinA.zw) < 0.0) hidden = ray(vAt - vOver.xy, -vTurn.xy);
    if (joinB && vOver.zw != vec2(0.0) && dot(here - vHigh.zw, vJoinB.zw) >= 0.0)
      hidden = min(hidden, ray(vAt - vec2(vRun.z, 0.0) - vOver.zw, vTurn.zw));
    float along = clamp(vAt.x, 0.0, vRun.z);
    vec2 p = vAt - vec2(along, 0.0);
    far = length(p);
    slope = far > 0.0 ? p / far : vec2(0.0, 1.0);
    across = vAt.y;
    km = mix(vRun.x, vRun.y, along / vRun.z);
  }
  float aa = max(length(vec2(dot(dx, slope), dot(dy, slope))), 1e-4);

  // A line thinner than one pixel is drawn one pixel wide and fainter, which looks the same and does not break up.
  float least = 0.5 * aa, body = max(wide, least);
  vec3 shape = cover(far, body, aa);
  shape.x *= min(wide / least, 1.0);

  float rate = vRun.y > vRun.x ? vRun.z / (vRun.y - vRun.x) : uScale;
  if (vShape.w > 0.5) {
    vec2 each = (vShape.w < 1.5 ? max(vec2(20.0), 5.0 * vWide) : max(vec2(7.0), 2.6 * vWide)) / uBeat.xy;
    float on = dash(km, across, each.y, body, rate, aa);
    if (uBeat.z < 1.0) on = mix(dash(km, across, each.x, body, rate, aa), on, uBeat.z);
    shape *= on;
  }
  float light = 0.0;
  if (vMove.w != 0.0) {
    vec2 nominal = max(vec2(110.0), 9.0 * vWide), each = nominal / uBeat.xy, cycles = uTime * abs(vMove.w) / nominal + hash1(vMove.z);
    float way = km * sign(vMove.w);
    light = mark(way, each.y, rate, cycles.y);
    if (uBeat.z < 1.0) light = mix(mark(way, each.x, rate, cycles.x), light, uBeat.z);
    float spread = max(wide * 0.6, 1.1);
    light *= clamp((spread - far) / max(aa, spread * 0.5) + 0.5, 0.0, 1.0);
  }

  float alpha = vColor.a * (vStep.x > 0.0 ? vStep.w : 1.0);
  if (vMove.x > 0.0) alpha *= smoothstep(0.0, vMove.x, km * uScale);
  if (vMove.y > 0.0) alpha *= smoothstep(0.0, vMove.y, (vMove.z - km) * uScale);
  if (uSinks) alpha *= afloat(vWorld);
  // Over hexagons the lines stay. The finer ones belong to the flat map, and nobody clears the picture while that is hidden.
  if (uGapSize > 0.0 && uRelief < 1.0) alpha *= 1.0 - (1.0 - uRelief) * texelFetch(uGaps, ivec2((vWorld - vec2(${EXTENT.x0}.0, ${EXTENT.y0}.0)) / uGapSize), 0).r;
  if (hidden < 1e5) {
    vec3 above = cover(hidden, body, aa);
    alpha *= 1.0 - above.x;
    shape.yz = max(shape.yz - above.yz, 0.0);
  }

  vec3 paint = mix(vColor.rgb, haze(vColor.rgb, vWorld), uRelief);
  if (uCarved != 0.0 && vStep.x <= 0.0) {
    // Which way the line faces the sun: how \`vAt.y\` grows on the map plane, from its growth on the screen.
    vec2 ex = dFdx(vWorld), ey = dFdy(vWorld), grow = vec2(dx.y * ey.y - dy.y * ex.y, dy.y * ex.x - dx.y * ey.x) * sign(ex.x * ey.y - ex.y * ey.x);
    float sunny = clamp(dot(normalize(grow + 1e-9), normalize(uSun.xy)) * across / max(wide, 1e-3), -1.0, 1.0);
    if (uCarved > 0.0) paint *= 1.0 - (sunny > 0.0 ? 0.6 : 0.3) * sunny * smoothstep(1.0, 2.5, wide) * uRelief;
    else paint *= 1.0 + (0.62 * sunny + 0.5 * exp(-12.0 * (sunny - 0.4) * (sunny - 0.4)) - 0.12) * smoothstep(0.7, 1.6, wide) * uRelief;
  }
  vec3 bright = mix(paint, vec3(1.0), 0.72);
  float a = max(shape.x, light * 0.9) * alpha, dark = (1.0 - a) * shape.y * 0.62 * alpha, shine = (1.0 - a) * shape.z * 0.34 * alpha;
  if (a + dark + shine < 0.003) discard;
  // Colours are mixed here and blended as they are: light adds to the ground, the dark edge covers it.
  vec4 front = linearToOutputTexel(vec4(mix(paint, bright, min(light, 1.0)), 1.0));
  vec4 under = linearToOutputTexel(vec4(uCasing, 1.0)), around = linearToOutputTexel(vec4(paint, 1.0));
  gl_FragColor = vec4(front.rgb * a + under.rgb * dark + around.rgb * shine, a + dark + shine * 0.35);
}`;

const tint = new Color();

interface Piece { mesh: Mesh; data: Float32Array; count: number; box: [number, number, number, number] }

/** Collects points for one chunk of the map. */
class Packer {
  readonly values: number[] = [];
  open = false;
  add(line: Float32Array, i: number, km: number, number: number) {
    this.values.push(line[i * 4]!, line[i * 4 + 1]!, line[i * 4 + 2]!, line[i * 4 + 3]!, km, number);
  }
}

const quad = (() => {
  // The piece itself first, then the step before it. Drawing order inside one copy follows the index.
  const corners = [0, 1].flatMap((z) => [[0, -1, z], [1, -1, z], [1, 1, z], [0, 1, z]]).flat();
  return { corner: new BufferAttribute(new Float32Array(corners), 3), index: new BufferAttribute(new Uint16Array([0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7]), 1) };
})();

export class LineSet {
  readonly object = new Group();
  private readonly lines: Line[];
  private readonly at = new Map<string, number>();
  private readonly world: Grounded | null;
  private readonly order: number;
  private readonly coarse: number;
  private readonly tiers: (Piece[] | null)[] = TIERS.map(() => null);
  private tier = -1;
  private readonly table: DataTexture;
  private readonly styles: Float32Array;
  private readonly material: ShaderMaterial;
  /** Length of each line in km. */
  private readonly lengths: Float64Array;
  private moves = false;
  private dashed = false;
  /** False while every line has opacity 0, as an outline has until its region is marked. */
  private isThere = true;
  private isStyled = false;
  private strength = 1;

  constructor(lines: readonly Line[], { world = null, bias = 3, lie = 0, order = 0, coarse = 1, sinks = false, thin = false, carved = false, round = false, gaps }: LineOptions = {}) {
    this.order = order;
    this.coarse = coarse;
    this.lines = lines.filter(({ points }) => points.length > 1).map((line) => ({ ...line }));
    this.world = world;
    this.lines.forEach(({ id }, i) => this.at.set(id, i));
    const rows = Math.max(1, Math.ceil(this.lines.length / COLUMNS));
    this.styles = new Float32Array(COLUMNS * TEXELS * 4 * rows);
    this.table = new DataTexture(this.styles, COLUMNS * TEXELS, rows, RGBAFormat, FloatType);
    this.lengths = Float64Array.from(this.lines, ({ points }) => {
      let sum = 0;
      for (let k = 1; k < points.length; k++) sum += Math.hypot(points[k]![0] - points[k - 1]![0], points[k]![1] - points[k - 1]![1]);
      return sum;
    });
    this.lines.forEach((_, i) => this.write(i));
    this.material = new ShaderMaterial({
      uniforms: {
        ...shared, uCss: canvas, uBeat: beat, uLines: { value: this.table }, uLie: { value: lie }, uBias: { value: bias },
        uShown: { value: 1 }, uPlates: { value: 0 }, uCasing: { value: new Color("#05080b") }, uSinks: { value: sinks },
        uThin: { value: thin ? 1 : 0 }, uCarved: { value: carved ? 1 : round ? -1 : 0 }, uGaps: { value: gaps?.picture ?? null }, uGapSize: { value: gaps?.size ?? 0 },
      },
      vertexShader: VERTEX, fragmentShader: FRAGMENT, transparent: true, depthWrite: false,
      blending: CustomBlending, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor,
    });
  }

  get ids() { return this.lines.map(({ id }) => id); }

  /** How far the lines shine through higher ground in front of them, in pixels. */
  set bias(pixels: number) { this.material.uniforms.uBias!.value = pixels; }

  /** Choose what to draw in this frame. `shown` fades the whole set. Returns true while something in view moves. */
  update(frame: Frame, shown = 1): boolean {
    this.strength = shown;
    // three.js sorts by the innermost group, so a set inside a layer's group has to repeat the order of that group.
    const { parent } = this.object;
    if (parent && (parent as Group).isGroup) this.object.renderOrder = parent.renderOrder;
    if (this.isStyled) {
      this.isStyled = false;
      this.isThere = this.lines.some(({ opacity = 1 }) => opacity > 0.004);
      this.moves = this.lines.some(({ flow, opacity = 1 }) => flow && opacity > 0.004);
      this.dashed = this.lines.some(({ evidence = "observed" }) => evidence !== "observed");
    }
    this.object.visible = shown > 0 && this.isThere;
    if (!this.object.visible) return false;
    canvas.value.set(frame.camera.width, frame.camera.height);
    this.material.uniforms.uShown!.value = shown;
    this.material.uniforms.uPlates!.value = frame.mix.fundamentals / Math.max(frame.mix.hex + frame.mix.fundamentals, 1e-6);
    const changing = keepBeat(frame);
    // Small hexagons need the finest cut, also while they shrink away.
    const tier = frame.detail > 0 ? TIERS.length - 1 : TIERS.findIndex(({ upTo }) => frame.scale <= upTo);
    if (tier !== this.tier) {
      this.pieces(this.tier).forEach(({ mesh }) => { mesh.visible = false; });
      this.tier = tier;
      this.tiers[tier] ??= this.build(tier);
    }
    const [x0, y0, x1, y1] = frame.bounds;
    // On a flat map no line has to climb a step, and from far away no step can be seen. That halves the work.
    const corners = this.world && shared.uRelief.value > 0 && frame.scale > STEPS_FROM ? quad.index.count : quad.index.count / 2;
    let seen = false;
    for (const { mesh, box } of this.pieces(tier)) {
      mesh.geometry.setDrawRange(0, corners);
      mesh.visible = box[0] < x1 && box[2] > x0 && box[1] < y1 && box[3] > y0;
      seen ||= mesh.visible;
    }
    return seen && (this.moves || (changing && this.dashed));
  }

  /**
   * Build one range of scales that has not been needed yet, so the first zoom into it does not stop the map. Call it in a
   * quiet moment, and again while it returns true.
   */
  prepare(): boolean {
    const next = this.tiers.findIndex((tier) => !tier);
    if (next < 0 || !this.lines.length) return false;
    this.tiers[next] = this.build(next);
    if (next !== this.tier) for (const { mesh } of this.tiers[next]) mesh.visible = false;
    return this.tiers.some((tier) => !tier);
  }

  /** Change the look of one line. The points stay as they are. */
  style(id: string, change: Partial<LineStyle>) {
    const i = this.at.get(id);
    if (i === undefined) return;
    Object.assign(this.lines[i]!, change);
    this.write(i);
  }

  /** The line nearest to a pixel, no farther than `reach` pixels from its edge. */
  pick(px: number, py: number, frame: Frame, reach = 7): LineHit | null {
    if (!this.object.visible || this.strength < 0.3) return null;
    const { width, height, three } = frame.camera, e = three.projectionMatrix.clone().multiply(three.matrixWorldInverse).elements;
    const relief = shared.uRelief.value, half = [width / 2, height / 2] as const;
    let best: LineHit | null = null;
    for (const { mesh, data, count } of this.pieces(this.tier)) {
      if (!mesh.visible) continue;
      for (let i = 1; i < count - 2; i++) {
        const o = i * STRIDE, km = data[o + 4]!, next = o + STRIDE;
        if (km < 0 || data[next + 4]! < 0) continue;
        const line = this.lines[data[o + 5]!]!, opacity = line.opacity ?? 1;
        if (opacity < 0.05) continue;
        const z = (data[o + 2]! + (data[o + 3]! - data[o + 2]!) * frame.detail) * relief;
        const ax = data[o]!, ay = data[o + 1]!, bx = data[next]!, by = data[next + 1]!;
        const aw = e[3]! * ax + e[7]! * ay + e[11]! * z + e[15]!, bw = e[3]! * bx + e[7]! * by + e[11]! * z + e[15]!;
        if (aw <= 0 || bw <= 0) continue;
        const sx = half[0] * (1 + (e[0]! * ax + e[4]! * ay + e[8]! * z + e[12]!) / aw) - px;
        const sy = half[1] * (1 - (e[1]! * ax + e[5]! * ay + e[9]! * z + e[13]!) / aw) - py;
        const dx = half[0] * (1 + (e[0]! * bx + e[4]! * by + e[8]! * z + e[12]!) / bw) - px - sx;
        const dy = half[1] * (1 - (e[1]! * bx + e[5]! * by + e[9]! * z + e[13]!) / bw) - py - sy;
        const t = Math.min(1, Math.max(0, -(sx * dx + sy * dy) / Math.max(dx * dx + dy * dy, 1e-9)));
        const wide = Math.max(line.width, (line.km ?? 0) * frame.scale) / 2;
        const distance = Math.max(Math.hypot(sx + dx * t, sy + dy * t) - wide, 0);
        if (distance > reach || (best && distance >= best.distance)) continue;
        best = { id: line.id, distance, x: ax + (bx - ax) * t, y: ay + (by - ay) * t };
      }
    }
    return best;
  }

  dispose() {
    for (const { mesh: { geometry } } of this.tiers.flatMap((t) => t ?? [])) {
      // Every set draws with the same corners. Let go of them first, or three.js deletes them for all other lines too.
      geometry.deleteAttribute("corner");
      geometry.setIndex(null);
      geometry.dispose();
    }
    this.material.dispose();
    this.table.dispose();
    this.object.clear();
  }

  private pieces(tier: number): Piece[] { return this.tiers[tier] ?? []; }

  private write(i: number) {
    const { color, width, km = 0, opacity = 1, evidence = "observed", flow = 0, fade = 0, casing = 0, glow = 0, plate } = this.lines[i]!;
    const { r, g, b } = tint.set(color), [start, end] = typeof fade === "number" ? [fade, fade] : fade;
    this.styles.set([r, g, b, opacity, width, km, STYLES[evidence], flow, start, end, this.lengths[i]!, 0, casing, glow, plate ?? 0, plate === undefined ? 0 : 1], i * TEXELS * 4);
    this.table.needsUpdate = this.isStyled = true;
  }

  /** Cut, simplify and pack every line for one range of scales. */
  private build(tier: number): Piece[] {
    const chunks = new Map<string, Packer>(), { chunk } = TIERS[tier]!, tolerance = TIERS[tier]!.tolerance * this.coarse, fine = tier === TIERS.length - 1;
    const many = chunk > 0 && this.lines.reduce((sum, { points }) => sum + points.length, 0) > CHUNK_FROM;
    this.lines.forEach(({ points }, number) => {
      const ring = isRing(points);
      if (ring && this.coarse > 1 && widthOf(points) < 3 * tolerance) return;
      const line = drape(simplify(points, tolerance), this.world, fine), n = line.length / 4;
      if (n < 2) return;
      const along = new Float64Array(n);
      for (let i = 1; i < n; i++) along[i] = along[i - 1]! + Math.hypot(line[i * 4]! - line[i * 4 - 4]!, line[i * 4 + 1]! - line[i * 4 - 3]!);
      // Dashes keep their place when the detail changes, so distances always refer to the full line.
      const stretch = this.styles[number * TEXELS * 4 + 10]! / Math.max(along[n - 1]!, NEAR);
      let run: Packer | null = null;
      for (let i = 0; i < n - 1; i++) {
        const o = i * 4;
        const key = many ? `${Math.floor((line[o]! + line[o + 4]!) / 2 / chunk)},${Math.floor((line[o + 1]! + line[o + 5]!) / 2 / chunk)}` : "";
        let box = chunks.get(key);
        if (!box) chunks.set(key, (box = new Packer()));
        if (box !== run) {
          if (run) { run.add(line, i, along[i]! * stretch, number); run.add(line, i + 1, -1, number); }
          box.add(line, i > 0 ? i - 1 : ring ? n - 2 : 0, -1, number);
          run = box;
        }
        box.add(line, i, along[i]! * stretch, number);
      }
      run!.add(line, n - 1, along[n - 1]! * stretch, number);
      run!.add(line, ring ? 1 : n - 1, -1, number);
    });
    return [...chunks.values()].map(({ values }) => this.piece(new Float32Array(values)));
  }

  private piece(data: Float32Array): Piece {
    const count = data.length / STRIDE, buffer = new InstancedInterleavedBuffer(data, STRIDE, 1), g = new InstancedBufferGeometry();
    g.setAttribute("corner", quad.corner);
    g.setIndex(quad.index);
    // One list of points serves four roles: copy i reads the points i to i + 3.
    const role = (name: string, point: number, first: number, size: number) =>
      g.setAttribute(name, new InterleavedBufferAttribute(buffer, size, point * STRIDE + first));
    role("p0", 0, 0, 4); role("p1", 1, 0, 4); role("p2", 2, 0, 4); role("p3", 3, 0, 2); role("q1", 1, 4, 2); role("q2", 2, 4, 2);
    g.instanceCount = Math.max(count - 3, 0);
    const box: Piece["box"] = [Infinity, Infinity, -Infinity, -Infinity];
    for (let o = 0; o < data.length; o += STRIDE) {
      box[0] = Math.min(box[0], data[o]!); box[1] = Math.min(box[1], data[o + 1]!);
      box[2] = Math.max(box[2], data[o]!); box[3] = Math.max(box[3], data[o + 1]!);
    }
    const mesh = new Mesh(g, this.material);
    mesh.frustumCulled = false;
    mesh.renderOrder = this.order;
    this.object.add(mesh);
    return { mesh, data, count, box };
  }
}
