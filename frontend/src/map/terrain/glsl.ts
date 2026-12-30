import { EXTENT, LARGE, SEA_Z, SMALL } from "../engine/geo";
import { SHADING } from "../engine/shading";
import { RISE_MAX, type Tables } from "./cells";

/** A number as GLSL wants it: always with a decimal point. */
export const real = (n: number) => (Number.isInteger(n) ? `${n}.0` : String(n));

/** Uniforms that hold the hexagon tables of `cells.ts`. */
export const tables = ({ large, small }: Tables) =>
  ({ uLarge: { value: large.texture }, uSmall: { value: small.texture } });

/** Light, hexagon arithmetic and the hexagon tables: the head of every terrain shader. `LEVEL` 0 is large, 1 is small. */
export const TERRAIN = /* glsl */ `
${SHADING}
uniform highp usampler2D uLarge, uSmall;

const vec2 ORIGIN = vec2(${real(EXTENT.x0)}, ${real(EXTENT.y0)});
const vec2 ORIGIN_FAR = vec2(${real(EXTENT.x1)}, ${real(EXTENT.y1)});
const float SEA_Z = ${real(SEA_Z)};
const float LARGE_R = ${real(LARGE.radius)}, SMALL_R = ${real(SMALL.radius)};
const ivec2 LARGE_SIZE = ivec2(${LARGE.cols}, ${LARGE.rows}), SMALL_SIZE = ivec2(${SMALL.cols}, ${SMALL.rows});
/** Directions towards neighbours 0, 1 and 2. Neighbours 3, 4 and 5 lie opposite. */
const vec2 D0 = vec2(1.0, 0.0), D1 = vec2(0.5, 0.8660254), D2 = vec2(-0.5, 0.8660254);

/** Column and row of the hexagon under a point. The same steps as \`HexGrid.cellAt\`. */
ivec2 hexAt(vec2 p, float radius) {
  p -= ORIGIN;
  vec3 c = vec3(0.57735027 * p.x - p.y / 3.0, 0.0, p.y * 2.0 / 3.0) / radius;
  c.y = -c.x - c.z;
  vec3 r = floor(c + 0.5), d = abs(r - c);
  if (d.x > d.y && d.x > d.z) r.x = -r.y - r.z;
  else if (d.y <= d.z) r.z = -r.x - r.y;
  int row = int(r.z);
  return ivec2(int(r.x) + (row - (row & 1)) / 2, row);
}

vec2 hexCenter(ivec2 c, float radius) {
  return ORIGIN + radius * vec2(1.7320508 * (float(c.x) + 0.5 * float(c.y & 1)), 1.5 * float(c.y));
}

/** Column and row of neighbour k, anticlockwise from the east. */
ivec2 hexNext(ivec2 c, int k) {
  int odd = c.y & 1;
  int x = k == 0 ? 1 : k == 3 ? -1 : (k == 1 || k == 5) ? odd : odd - 1;
  int y = (k == 0 || k == 3) ? 0 : k < 3 ? 1 : -1;
  return c + ivec2(x, y);
}

bool inGrid(ivec2 c, ivec2 size) { return c.x >= 0 && c.y >= 0 && c.x < size.x && c.y < size.y; }
uvec4 largeCell(ivec2 c) { return inGrid(c, LARGE_SIZE) ? texelFetch(uLarge, c, 0) : uvec4(0u); }
uvec4 smallCell(ivec2 c) { return inGrid(c, SMALL_SIZE) ? texelFetch(uSmall, c, 0) : uvec4(0u); }
/** Height and tone of the large hexagon under the middle of a small one. */
uvec4 underSmall(ivec2 c) { return texelFetch(uSmall, c + ivec2(0, SMALL_SIZE.y), 0); }

// Reading one texel. \`cells.ts\` describes the layout.
bool exists(uvec4 cell) { return (cell.z >> 30 & 1u) == 1u; }
float topOf(uvec4 cell) { return uintBitsToFloat(cell.x); }
vec3 toneOf(uvec4 cell) { vec3 c = vec3(uvec3(cell.y, cell.y >> 8, cell.y >> 16) & 255u) / 255.0; return c * c; }
int coverOf(uvec4 cell) { return int(cell.y >> 24 & 15u); }
int reliefOf(uvec4 cell) { return int(cell.y >> 28 & 3u); }
bool isWater(uvec4 cell) { return (cell.y >> 30 & 1u) == 1u; }
bool isForeign(uvec4 cell) { return (cell.y >> 31) == 1u; }
int regionOf(uvec4 cell) { return int(cell.w & 15u); }
uint bordersOf(uvec4 cell) { return cell.w >> 4 & 63u; }
uint shoreOf(uvec4 cell) { return cell.w >> 10 & 63u; }
/** For a large tile of sea: its shore along land that stays large, because it is abroad. */
uint largeShoreOf(uvec4 cell) { return cell.w >> 26; }
/** Edges on which the neighbour has no hills, so a range ends there. */
uint endsOf(uvec4 cell) { return cell.z >> 24 & 63u; }
float treesOf(uvec4 cell) { return float(cell.w >> 16 & 31u) / 31.0; }
float townOf(uvec4 cell) { return float(cell.w >> 21 & 31u) / 31.0; }
/** How far neighbours 0 to 2, or 3 to 5, stand above this tile, in km. */
vec3 risesOf(uint bits) { vec3 q = vec3(uvec3(bits, bits >> 4, bits >> 8) & 15u) / 15.0; return q * q * ${real(RISE_MAX)}; }
vec3 flagsOf(uint bits) { return vec3(uvec3(bits, bits >> 1, bits >> 2) & 1u); }

/** The step from large to small hexagons, eased. Small tiles start one after another, by \`seed\`. */
float settle(float seed) {
  float t = clamp(uDetail * 1.35 - seed * 0.35, 0.0, 1.0);
  return t * t * (3.0 - 2.0 * t);
}

float random(uvec2 c, uint use);
/** Top of a small tile now, while hexagons change size: it starts at the height of the large one. */
float smallTop(ivec2 c, uvec4 cell) {
  return uDetail < 1.0 ? mix(topOf(underSmall(c)), topOf(cell), settle(random(uvec2(c), 3u))) : topOf(cell);
}

/** Real height in km where thin snow begins. It falls towards the north. Alaska and Hawaii have frames of their own. */
float snowLine(vec2 p) {
  if (p.x < -2270.0 && p.y < 880.0) return p.y > 220.0 ? 1.5 : 3.9;
  float latitude = 23.0 + (p.y - p.x * p.x / 13200.0) / 111.0;
  return 3.78 - 0.105 * (latitude - 37.0);
}

/**
 * The model has no hard edge: its outermost strip fades into the dark. In the west there is only sea, which runs on.
 * On the way to a flat mode high land still stands above the flat map. It fades as fast as the two sheets of that map,
 * water and land, cover the plains.
 */
vec3 fadeOut(vec3 color, vec2 world) {
  vec2 far = ORIGIN_FAR - world;
  return mix(uHazeColor, color, smoothstep(-60.0, 330.0, min(far.x + 120.0, min(far.y, world.y - ORIGIN.y))) * uRelief * uRelief);
}

float random(uvec2 c, uint use) {
  uint h = (c.x * 0x9e3779b1u) ^ (c.y * 0x85ebca6bu) ^ (use * 0xc2b2ae35u);
  h = (h ^ (h >> 15)) * 0x2c1b3c6du;
  h = (h ^ (h >> 12)) * 0x297a2d39u;
  return float(h ^ (h >> 15)) / 4294967295.0;
}
`;
