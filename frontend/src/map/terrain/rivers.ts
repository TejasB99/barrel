import { Group } from "three";
import { mapFile } from "@/api/files";
import { FROM, appear } from "../engine/detail";
import { project, projectMain, type XY } from "../engine/geo";
import { LineSet, simplify, type Line } from "../engine/lines";
import type { Layer } from "../engine/types";
import type { World } from "../engine/world";
import { GAPS } from "../flat/squares";
import { SEA } from "../palette";

/** One river, or one arm of it, from its source to its mouth where the source file says so. */
export interface Course { name: string; /** 1 is the Mississippi, 9 the smallest. */ rank: number; points: XY[] }

interface RiverFile { features: { properties: { name?: string; rank: number }; geometry: { type: string; coordinates: XY[] | XY[][] } }[] }

export async function loadRivers(): Promise<Course[]> {
  const answer = await mapFile("base/rivers.geojson");
  if (!answer.ok) throw new Error(`Could not load the rivers (${answer.status}).`);
  const { features } = (await answer.json()) as RiverFile;
  return features.flatMap(({ properties: { name = "", rank }, geometry: { type, coordinates } }) =>
    ((type === "LineString" ? [coordinates] : coordinates) as XY[][]).map((line) => ({ name, rank, points: [...simplify(smooth(onPlane(line)), 0.12)] })));
}

/** Alaska has its own frame. A river that leaves the frame would tear across the map, so each line stays in one projection. */
function onPlane(line: readonly XY[]): XY[] {
  const [lon, lat] = line[Math.floor(line.length / 2)]!, isInset = lat > 50 && lon < -141;
  return line.map(([x, y]) => (isInset ? project(x, y) : projectMain(x, y)));
}

/** Rounds the corners of a line: each round cuts every corner into two flatter ones. Both ends stay. */
export function smooth(points: readonly XY[], rounds = 2): XY[] {
  let line = [...points];
  for (let r = 0; r < rounds && line.length > 2; r++) {
    const next: XY[] = [line[0]!];
    for (let i = 1; i < line.length; i++) {
      const [ax, ay] = line[i - 1]!, [bx, by] = line[i]!;
      if (i > 1) next.push([ax * 0.75 + bx * 0.25, ay * 0.75 + by * 0.25]);
      if (i < line.length - 1) next.push([ax * 0.25 + bx * 0.75, ay * 0.25 + by * 0.75]);
    }
    next.push(line.at(-1)!);
    line = next;
  }
  return line;
}

/** Width in km near the source and at the mouth, by rank. Real rivers would be too thin to see. */
const SPAN: readonly (readonly [number, number])[] =
  [[0.5, 1.7], [0.42, 1.25], [0.36, 1.05], [0.32, 0.85], [0.28, 0.66], [0.22, 0.5], [0.18, 0.4], [0.15, 0.3], [0.12, 0.22]];
/** Widths grow in steps of this factor, and each step is a line of its own. */
const WIDER = 1.16;
/** The largest rivers, which show from any distance. */
const MAIN_RANK = 5;
/** Banks of small rivers are less than a pixel wide below this scale. */
const BANKS_FROM = 2.4;

export interface RiversLayer extends Layer {
  /** Cut the rivers for one more range of scales. Call it in a quiet moment, and again while it returns true. */
  prepare(): boolean;
}

/** Rivers as thin water in dark banks, set into the tiles. They follow the ground and widen towards the sea. */
export function createRivers(world: World, rivers: readonly Course[]): RiversLayer {
  const object = new Group(), pieces = rivers.flatMap((course) => aground(course, world)), widths = spans(pieces, world);
  const sets = [true, false].map((isMain) => {
    const own = pieces.flatMap((course, i) => (course.rank <= MAIN_RANK === isMain ? sections(course, widths[i]!, i) : []));
    // Banks lie under all the water, so no dark ring shows where two pieces of one river meet.
    const banks = new LineSet(own.map((line) => ({ ...line, color: SEA.bank, width: line.width + 1.3, km: line.km! * 1.5 })), { world, order: 0, lie: 1, coarse: 3 });
    // Close views of the flat map bring rivers with their true banks. These lines step back there.
    const water = new LineSet(own, { world, order: 1, lie: 1, coarse: 3, thin: true, carved: true, gaps: GAPS });
    object.add(banks.object, water.object);
    return { isMain, banks, water };
  });
  return {
    id: "rivers", object,
    update(frame) {
      const shown = frame.shown("rivers"), near = appear(frame.scale, FROM.smallRivers);
      for (const { isMain, banks, water } of sets) {
        // Banks belong to the model. On a flat map a river is only a line.
        banks.update(frame, shown * (isMain ? 1 : appear(frame.scale, BANKS_FROM)) * (frame.mix.hex + frame.mix.fundamentals) * 0.8);
        water.update(frame, shown * (isMain ? 1 : near));
      }
    },
    prepare: () => sets.some(({ banks, water }) => water.prepare() || banks.prepare()),
    dispose() { for (const { banks, water } of sets) { banks.dispose(); water.dispose(); } },
  };
}

/** The parts of a river that run over land. Lakes and the sea already show water. */
function aground(course: Course, world: World): Course[] {
  const isWet = ([x, y]: XY) => {
    const a = world.coarse.at(x, y), b = world.fine.at(x, y);
    return (a < 0 || world.coarse.isWater(a)) && (b < 0 || world.fine.isWater(b));
  };
  const parts: XY[][] = [[]];
  course.points.forEach((point, i) => {
    const part = parts.at(-1)!;
    if (!isWet(point)) part.push(point);
    else if (part.length) {
      part.push(course.points[i]!); // One step into the water, so the river reaches the shore.
      parts.push([]);
    }
  });
  return parts.filter((points) => points.length > 1).map((points) => ({ ...course, points }));
}

/** Width at each point. A river is widest at its lowest point; that needs no knowledge of how its parts join. */
function spans(courses: readonly Course[], world: World): number[][] {
  const heights = courses.map(({ points }) => points.map(([x, y]) => world.ground(x, y).z0)), ends = new Map<string, [number, number]>();
  const key = (i: number) => courses[i]!.name || String(i);
  heights.forEach((list, i) => {
    const [low, high] = ends.get(key(i)) ?? [Infinity, -Infinity];
    ends.set(key(i), [Math.min(low, ...list), Math.max(high, ...list)]);
  });
  return heights.map((list, i) => {
    const [low, high] = ends.get(key(i))!, [source, mouth] = SPAN[Math.min(courses[i]!.rank, SPAN.length) - 1]!;
    return list.map((z) => source + (mouth - source) * (high - low < 0.4 ? 0.6 : ((high - z) / (high - low)) ** 1.6));
  });
}

/** Cut a river into lines of one width each. */
export function sections({ points }: Pick<Course, "points">, widths: readonly number[], number: number): Line[] {
  const lines: Line[] = [], step = (i: number) => Math.round(Math.log(widths[i]!) / Math.log(WIDER));
  let start = 0;
  for (let i = 1; i < points.length; i++) {
    if (i < points.length - 1 && step(i) === step(start)) continue;
    const km = WIDER ** step(start);
    lines.push({ id: `${number}/${start}`, points: points.slice(start, i + 1), color: SEA.river, width: 0.8 + 0.42 * km, km });
    start = i;
  }
  return lines;
}
