import { Earcut } from "three/src/extras/Earcut.js";
import { mapFile } from "@/api/files";
import { INSETS, project, projectMain, type Inset, type XY } from "../engine/geo";
import { regionOfState, type FineRegion } from "./regions";

/**
 * True shapes on the map plane: states, neighbouring countries, lakes and counties.
 *
 * The files share exact points along every common edge. So an edge that only one shape owns is a coast, an edge between
 * two states is a border, and no second file has to describe either.
 */

export type Ring = XY[];
export type Box = [number, number, number, number];
export interface Shape {
  /** "TX" for a state, "CA-ON" for a neighbour. */
  code: string;
  name: string;
  /** The reporting region of a state. Empty outside the country. */
  region: FineRegion | "";
  /** Each polygon is its outline, then its holes. */
  polygons: Ring[][];
  box: Box;
  /** Where its name stands. */
  label: XY;
}

type Position = readonly number[];
export interface Feature<P> {
  properties: P;
  geometry: { type: string; coordinates: unknown };
}

export async function load<P>(file: string): Promise<Feature<P>[]> {
  const answer = await mapFile(`base/${file}`);
  if (!answer.ok) throw new Error(`Could not load the map file ${file} (${answer.status}).`);
  return ((await answer.json()) as { features: Feature<P>[] }).features;
}

// Reading

const polygonsOf = ({ geometry: { type, coordinates } }: Feature<unknown>) =>
  (type === "Polygon" ? [coordinates] : type === "MultiPolygon" ? coordinates : []) as Position[][][];
export const linesOf = ({ geometry: { type, coordinates } }: Feature<unknown>) =>
  (type === "LineString" ? [coordinates] : type === "MultiLineString" ? coordinates : []) as Position[][];

type Projection = (lon: number, lat: number) => XY;
export const ringOf = (points: readonly Position[], to: Projection = project): Ring => points.map((p) => to(p[0]!, p[1]!));

export function boxOf(rings: Iterable<readonly XY[]>): Box {
  const box: Box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const ring of rings) for (const [x, y] of ring) {
    if (x < box[0]) box[0] = x;
    if (y < box[1]) box[1] = y;
    if (x > box[2]) box[2] = x;
    if (y > box[3]) box[3] = y;
  }
  return box;
}

const shape = (code: string, name: string, region: Shape["region"], polygons: Ring[][], label: XY): Shape =>
  ({ code, name, region, polygons, label, box: boxOf(polygons.map((p) => p[0]!)) });

interface StateFields { postal: string; name: string; padd: string; label_lon: number; label_lat: number }
export const statesFrom = (features: readonly Feature<StateFields>[]): Shape[] => features.map((f) => {
  const { postal, name, padd, label_lon, label_lat } = f.properties, polygons = polygonsOf(f).map((p) => p.map((r) => ringOf(r)));
  // The Aleutian Islands run on far past the frame of Alaska.
  const frame = INSETS.find(({ id }) => id === postal)?.rect;
  return shape(postal, name, regionOfState(postal, padd), frame ? cutAll(polygons, frame) : polygons, project(label_lon, label_lat));
});
export const loadStates = async () => statesFrom(await load<StateFields>("us_states.geojson"));

/** Cut a ring to a box (Sutherland and Hodgman, 1974). Pieces may stay joined along the side of the box, where no line is drawn. */
export function cutToBox(ring: readonly XY[], [x0, y0, x1, y1]: Readonly<Box>): Ring {
  let points = ring as Ring;
  const sides: [0 | 1, number, 1 | -1][] = [[0, x0, 1], [0, x1, -1], [1, y0, 1], [1, y1, -1]];
  for (const [axis, limit, sign] of sides) {
    const from = points;
    points = [];
    for (let i = 0; i < from.length; i++) {
      const a = from[(i + from.length - 1) % from.length]!, b = from[i]!;
      const isInA = (a[axis] - limit) * sign >= 0, isInB = (b[axis] - limit) * sign >= 0;
      if (isInA !== isInB) {
        const t = (limit - a[axis]) / (b[axis] - a[axis]), other = a[1 - axis]! + (b[1 - axis]! - a[1 - axis]!) * t;
        points.push(axis === 0 ? [limit, other] : [other, limit]);
      }
      if (isInB) points.push(b);
    }
  }
  if (points.length > 2) points.push(points[0]!);
  return points.length > 3 ? points : [];
}

function cutAll(polygons: Ring[][], box: Readonly<Box>): Ring[][] {
  return polygons.map((p) => p.map((r) => cutToBox(r, box)).filter((r) => r.length)).filter((p) => p.length);
}

const intoInset = ({ rect, source, scale, projection }: Inset): Projection => (lon, lat) => {
  const [x, y] = projection.forward(lon, lat);
  return [(rect[0] + rect[2]) / 2 + (x - source[0]) * scale, (rect[1] + rect[3]) / 2 + (y - source[1]) * scale];
};

/** What the camera can ever show, with room for a tilted view. */
const WORLD: Box = [-4200, -1500, 4200, 4700];

/** Place a foreign shape on the main map, and once more in the Alaska inset if it reaches there. */
function abroad(code: string, name: string, feature: Feature<unknown>, label: XY): Shape[] {
  const polygons = polygonsOf(feature), [alaska] = INSETS as [Inset];
  const main = cutAll(polygons.map((p) => p.map((r) => ringOf(r, projectMain))), WORLD);
  const shapes = main.length ? [shape(code, name, "", main, label)] : [];
  if (["CA-BC", "CA-YT", "CA-NT"].includes(code)) {
    const near = cutAll(polygons.map((p) => p.map((r) => ringOf(r, intoInset(alaska)))), alaska.rect);
    if (near.length) shapes.push(shape(`${code}*`, "", "", near, label));
  }
  return shapes;
}

interface NeighbourFields { code: string; name: string; label_lon: number; label_lat: number }
export const loadNeighbours = async () => (await load<NeighbourFields>("neighbors.geojson")).flatMap((f) =>
  abroad(f.properties.code, f.properties.name, f, projectMain(f.properties.label_lon, f.properties.label_lat)));

interface LandFields { name: string; iso_a3: string; label_lon: number; label_lat: number }
/** Cuba, the Bahamas and the other countries at the southern edge of the map. */
export const loadIslands = async () => (await load<LandFields>("world_land.geojson")).filter(({ properties: { iso_a3, label_lon, label_lat } }) =>
  !["USA", "CAN", "MEX"].includes(iso_a3) && label_lon > -98 && label_lon < -58 && label_lat > 8 && label_lat < 34)
  .flatMap((f) => abroad(f.properties.iso_a3, f.properties.name, f, projectMain(f.properties.label_lon, f.properties.label_lat)));

export interface Lake { name: string; rank: number; great: boolean; polygons: Ring[][]; box: Box; label: XY }
interface LakeFields { name?: string; kind: string; rank: number; label_lon: number; label_lat: number }
export const loadLakes = async (): Promise<Lake[]> => (await load<LakeFields>("lakes.geojson")).flatMap((f) => {
  const { name = "", kind, rank, label_lon, label_lat } = f.properties;
  // Lakes of Yukon and British Columbia belong to the main map, lakes of Alaska to its inset.
  const to = label_lat > 50 && label_lon > -141 ? projectMain : project;
  const polygons = cutAll(polygonsOf(f).map((p) => p.map((r) => ringOf(r, to))), WORLD);
  return polygons.length ? [{ name, rank, great: kind === "great_lake", polygons, box: boxOf(polygons.map((p) => p[0]!)), label: to(label_lon, label_lat) }] : [];
});

// Filling

export interface Triangles { points: Float32Array; tags: Float32Array; index: Uint32Array }

/** Cut polygons into triangles. `tag` is a number stored with every corner, for example the region. */
export function triangles(items: readonly { polygons: readonly Ring[][]; tag: number }[]): Triangles {
  const points: number[] = [], tags: number[] = [], index: number[] = [];
  for (const { polygons, tag } of items) for (const polygon of polygons) {
    const flat: number[] = [], holes: number[] = [], base = points.length / 2;
    polygon.forEach((ring, i) => {
      if (i) holes.push(flat.length / 2);
      for (let k = 0; k < ring.length - 1; k++) flat.push(ring[k]![0], ring[k]![1]);
    });
    for (const i of Earcut.triangulate(flat, holes)) index.push(base + i);
    for (let k = 0; k < flat.length; k++) points.push(flat[k]!);
    for (let k = 0; k < flat.length / 2; k++) tags.push(tag);
  }
  return { points: new Float32Array(points), tags: new Float32Array(tags), index: new Uint32Array(index) };
}

// Finding

/** True when the point lies inside the shape. Holes and islands need no care: every ring crossed switches the side. */
export function holds({ box, polygons }: Pick<Shape, "box" | "polygons">, x: number, y: number): boolean {
  if (x < box[0] || x > box[2] || y < box[1] || y > box[3]) return false;
  let inside = false;
  for (const polygon of polygons) for (const ring of polygon) {
    for (let i = 1; i < ring.length; i++) {
      const a = ring[i - 1]!, b = ring[i]!;
      if (a[1] > y !== b[1] > y && x < a[0] + ((y - a[1]) / (b[1] - a[1])) * (b[0] - a[0])) inside = !inside;
    }
  }
  return inside;
}

/** From a point to the nearest edge of a shape, in km. */
export function toEdge({ polygons }: Pick<Shape, "polygons">, x: number, y: number): number {
  let nearest = Infinity;
  for (const polygon of polygons) for (const ring of polygon) for (let i = 1; i < ring.length; i++) {
    const [ax, ay] = ring[i - 1]!, dx = ring[i]![0] - ax, dy = ring[i]![1] - ay;
    const t = Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
    nearest = Math.min(nearest, Math.hypot(ax + t * dx - x, ay + t * dy - y));
  }
  return nearest;
}

/** The state at a point, by its true shape. */
export const stateAt = (states: readonly Shape[], x: number, y: number) => states.find((s) => holds(s, x, y)) ?? null;

// Borders

/**
 * Sort every edge by what lies on its two sides, and join the edges of each kind to lines. `kind` gets the shape on
 * either side, or null where there is none, and returns a name or null to leave the edge out.
 */
export function seams(shapes: readonly Pick<Shape, "polygons">[], kind: (a: number, b: number | null) => string | null): Map<string, Ring[]> {
  const points: XY[] = [], numbers = new Map<number, number>(), sides = new Map<number, number>();
  const SPAN = 1e6, OWNERS = 8192;
  const numberOf = (p: XY) => {
    const key = Math.round((p[0] + 6000) * 500) * 1e7 + Math.round((p[1] + 6000) * 500);
    let n = numbers.get(key);
    if (n === undefined) { n = points.push(p) - 1; numbers.set(key, n); }
    return n;
  };
  shapes.forEach(({ polygons }, owner) => {
    for (const polygon of polygons) for (const ring of polygon) {
      let last = numberOf(ring[0]!);
      for (let i = 1; i < ring.length; i++) {
        const n = numberOf(ring[i]!);
        if (n === last) continue;
        const key = Math.min(n, last) * SPAN + Math.max(n, last), first = sides.get(key);
        sides.set(key, first === undefined ? owner : first + (owner + 1) * OWNERS);
        last = n;
      }
    }
  });
  const kinds = new Map<string, [number, number][]>();
  for (const [key, owners] of sides) {
    const other = Math.floor(owners / OWNERS) - 1, name = kind(owners % OWNERS, other < 0 ? null : other);
    if (!name) continue;
    const list = kinds.get(name) ?? [];
    kinds.set(name, list);
    list.push([Math.floor(key / SPAN), key % SPAN]);
  }
  return new Map([...kinds].map(([name, edges]) => [name, chain(edges, points)]));
}

/** Join loose edges to lines. */
export function joined(edges: readonly (readonly [XY, XY])[]): Ring[] {
  const points: XY[] = [], numbers = new Map<string, number>();
  const numberOf = (p: XY) => {
    const key = `${Math.round(p[0] * 100)},${Math.round(p[1] * 100)}`;
    let n = numbers.get(key);
    if (n === undefined) { n = points.push(p) - 1; numbers.set(key, n); }
    return n;
  };
  return chain(edges.map(([a, b]) => [numberOf(a), numberOf(b)]), points);
}

/** Join edges end to end. Lines stop where three or more meet. */
function chain(edges: readonly [number, number][], points: readonly XY[]): Ring[] {
  const next = new Map<number, number[]>();
  const link = (a: number, b: number) => { const list = next.get(a); if (list) list.push(b); else next.set(a, [b]); };
  for (const [a, b] of edges) { link(a, b); link(b, a); }
  const isPassing = new Set<number>();
  for (const [n, list] of next) if (list.length === 2) isPassing.add(n);
  const out: Ring[] = [];
  const cut = (a: number, b: number) => { const list = next.get(a)!; list.splice(list.indexOf(b), 1); };
  const walk = (from: number) => {
    const line = [points[from]!];
    for (let at = from; ;) {
      const to = next.get(at)!.at(-1)!;
      cut(at, to);
      cut(to, at);
      line.push(points[to]!);
      at = to;
      if (!isPassing.has(at) || !next.get(at)!.length) break;
    }
    out.push(line);
  };
  for (const [n, list] of next) if (!isPassing.has(n)) while (list.length) walk(n);
  for (const [n, list] of next) while (list.length) walk(n);
  return out;
}
