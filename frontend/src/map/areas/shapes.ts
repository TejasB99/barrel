import type { XY } from "../engine/geo";
import { boxOf, holds, load, ringOf, seams, toEdge, triangles, type Box, type Feature, type Ring, type Triangles } from "../flat/shapes";

/** One county by its true shape, on the map plane. */
export interface County { fips: string; state: string; polygons: Ring[][]; box: Box }

/** Every county, and the whole country cut into triangles. The tag of a triangle is the place of its county in the list. */
export interface Counties { list: County[]; at: Map<string, number>; area: Triangles }

export interface CountyFields { fips: string; state: string }

const breath = () => new Promise<void>((done) => setTimeout(done));

export const countyFrom = ({ properties: { fips, state }, geometry: { type, coordinates } }: Feature<CountyFields>): County => {
  const polygons = ((type === "Polygon" ? [coordinates] : coordinates) as XY[][][]).map((p) => p.map((r) => ringOf(r)));
  return { fips, state, polygons, box: boxOf(polygons.map((p) => p[0]!)) };
};

/** A hundred thousand points. One state at a time, so the map keeps moving meanwhile. */
export async function loadCounties(): Promise<Counties> {
  const features = await load<CountyFields>("us_counties.geojson"), byState = new Map<string, Feature<CountyFields>[]>();
  for (const f of features) byState.set(f.properties.state, [...(byState.get(f.properties.state) ?? []), f]);
  const list: County[] = [], parts: Triangles[] = [];
  for (const own of byState.values()) {
    const counties = own.map(countyFrom);
    parts.push(triangles(counties.map(({ polygons }, i) => ({ polygons, tag: list.length + i }))));
    list.push(...counties);
    await breath();
  }
  return { list, at: new Map(list.map(({ fips }, i) => [fips, i])), area: together(parts) };
}

function together(parts: readonly Triangles[]): Triangles {
  const size = (pick: (t: Triangles) => { length: number }) => parts.reduce((sum, t) => sum + pick(t).length, 0);
  const points = new Float32Array(size((t) => t.points)), tags = new Float32Array(size((t) => t.tags)), index = new Uint32Array(size((t) => t.index));
  let corner = 0, next = 0;
  for (const part of parts) {
    points.set(part.points, corner * 2);
    tags.set(part.tags, corner);
    for (const i of part.index) index[next++] = i + corner;
    corner += part.tags.length;
  }
  return { points, tags, index };
}

/** The outer edge of a group of counties. Lines between two counties of the group are not part of it. */
export const outlineOf = (group: readonly Pick<County, "polygons">[]): Ring[] => seams(group, (_, other) => (other === null ? "edge" : null)).get("edge") ?? [];

/**
 * Where a name has the most room in a group of counties, and how far it is from there to the edge. The middle of the
 * group is often no such place: it may lie in a bay, or in a neighbouring area that the group surrounds.
 */
export function roomiest(group: readonly County[], edge: readonly Ring[]): { at: XY; reach: number } {
  const spots = group.map(({ box }): [XY, number] => [[(box[0] + box[2]) / 2, (box[1] + box[3]) / 2], (box[2] - box[0]) * (box[3] - box[1])]);
  const total = spots.reduce((sum, [, size]) => sum + size, 0) || 1, middle = [0, 1].map((k) => spots.reduce((sum, [at, size]) => sum + at[k]! * size, 0) / total) as XY;
  const inside = [middle, ...spots.map(([at]) => at)].filter(([x, y]) => group.some((county) => holds(county, x, y)));
  let best = { at: spots[0]?.[0] ?? middle, reach: 0 }, most = -Infinity;
  for (const at of inside) {
    const reach = toEdge({ polygons: [edge as Ring[]] }, ...at), score = reach - 0.2 * Math.hypot(at[0] - middle[0], at[1] - middle[1]);
    if (score > most) { most = score; best = { at, reach }; }
  }
  return best;
}
