import type { AreaLayer } from "../areas";
import { FROM } from "../engine/detail";
import { INSETS, project, projectMain, type XY } from "../engine/geo";
import { PRIORITY } from "../engine/labels";
import type { Frame, Label, Layer } from "../engine/types";
import type { Level, World } from "../engine/world";
import type { ScenarioLayer } from "../storage/scenario";
import type { StorageLayer } from "../storage/storage";
import type { Atlas } from "./atlas";
import type { MeasureLayer } from "./measure";
import { FINEST, REGIONS, paddOf } from "./regions";
import { linesOf, load, ringOf, toEdge, type Lake, type Shape } from "./shapes";

const listed = (text: string) => text.split(",").map((s) => s.trim().replace(/\s+/g, " "));
/** The few cities a trader needs on a map of the whole country: the pricing points and the great refining centres. */
const FIRST = listed("Houston TX, New York NY, Chicago IL, Los Angeles CA, San Francisco CA, New Orleans LA, Cushing OK, Seattle WA");
/** Then the cities near refineries, ports and pipeline hubs, with the large cities that give a region its bearings. */
const THEN = listed(`Boston MA, Philadelphia PA, Corpus Christi TX, Port Arthur TX, Lake Charles LA, Baton Rouge LA, Dallas TX, Atlanta GA, Miami FL, Detroit MI,
  Minneapolis MN, St. Louis MO, Kansas City MO, Salt Lake City UT, Portland OR, San Diego CA, Phoenix AZ, Tulsa OK, Oklahoma City OK, Washington DC,
  Tampa FL, Pittsburgh PA, Memphis TN, Honolulu HI, Anchorage AK, Billings MT, El Paso TX, San Antonio TX, Midland TX, Denver CO, Buffalo NY, Cleveland OH,
  Norfolk VA, Charleston SC, Savannah GA, Jacksonville FL, Mobile AL, Albuquerque NM, Las Vegas NV, Bakersfield CA, Boise ID, Spokane WA, Omaha NE,
  Toledo OH, Nashville TN, Charlotte NC, Portland ME, Bismarck ND, Casper WY, Louisville KY, Edmonton Alberta, Calgary Alberta, Toronto Ontario,
  Montréal Québec, Vancouver British Columbia, Monterrey Nuevo León`);
/** Smaller places that matter because of a plant, a terminal or a port. */
const TOWNS = listed(`Newark NJ, Perth Amboy NJ, Linden NJ, Beaumont TX, Pasadena TX, Baytown TX, Galveston TX, Wilmington DE, Baltimore MD, Long Beach CA, Richmond CA,
  Tacoma WA, Bellingham WA, Joliet IL, Lima OH, Canton OH, Evansville IN, Tyler TX, Victoria TX, Greensboro NC, Spartanburg SC, New Haven CT, Providence RI, Albany NY,
  Cheyenne WY, Great Falls MT, Farmington NM, Odessa TX, Tuscaloosa AL, Houma LA, Fort Lauderdale FL`);

/** Seas, bays and straits: name, longitude, latitude, and the scales between which the name belongs on the map. */
export const WATERS: [name: string, lon: number, lat: number, from: number, to: number, second?: string][] = [
  ["Pacific Ocean", -129.2, 41.2, 0, 2.2], ["Atlantic Ocean", -74.6, 32.2, 0, 2.2],
  // Both names are in use. EIA's reports have said Gulf of America since 2025. The two places keep clear of the lanes out of Houston.
  ["Gulf of Mexico", -93, 23.9, 0, 0.7, "Gulf of America in EIA reports"], ["Gulf of Mexico", -93.7, 27.3, 0.7, 4, "Gulf of America in EIA reports"],
  ["Gulf of California", -111.2, 27.4, 0.35, 3], ["Gulf of Maine", -68.4, 43.1, 0.9, 6], ["Straits of Florida", -80.9, 24.1, 0.7, 6],
  ["Gulf of St. Lawrence", -62.2, 48.1, 0.35, 3], ["Gulf of Alaska", -146.5, 58.2, 0.5, 6], ["Bering Sea", -168.6, 58.2, 0.7, 6],
  ["Beaufort Sea", -146, 71.2, 2, 8], ["Cook Inlet", -152.1, 59.95, 2.6, 30], ["Prince William Sound", -147.2, 60.45, 3, 30],
  ["Chesapeake Bay", -76.2, 37.9, 1.6, 14], ["Delaware Bay", -75.15, 39.1, 2.2, 20], ["Long Island Sound", -72.9, 41.1, 2.2, 20],
  ["Cape Cod Bay", -70.3, 41.88, 3, 20], ["Galveston Bay", -94.83, 29.5, 3, 40], ["Matagorda Bay", -96.2, 28.55, 4, 30], ["Mobile Bay", -88, 30.45, 3.4, 30],
  ["Lake Pontchartrain", -90.1, 30.19, 2.2, 30], ["Corpus Christi Bay", -97.28, 27.78, 5, 42], ["Houston Ship Channel", -95.126, 29.734, 6, 42],
  ["Puget Sound", -122.45, 47.72, 3, 30], ["Strait of Juan de Fuca", -123.9, 48.25, 2.2, 24], ["San Francisco Bay", -122.28, 37.68, 5, 40],
  ["San Pablo Bay", -122.4, 38.06, 9, 42], ["Upper New York Bay", -74.045, 40.665, 9, 42], ["Newark Bay", -74.129, 40.681, 12, 42], ["Arthur Kill", -74.2, 40.607, 9, 42],
  ["Raritan Bay", -74.16, 40.475, 7, 42], ["Sabine Lake", -93.854, 29.86, 6, 42], ["Santa Barbara Channel", -119.8, 34.23, 2.6, 24], ["Tampa Bay", -82.6, 27.72, 3.4, 30],
  // Straits, bays and reaches with refineries, tank farms and docks. Only close views show their water.
  ["Lower New York Bay", -74.04, 40.53, 7, 42], ["Kill Van Kull", -74.105, 40.646, 14, 42], ["East River", -73.968, 40.732, 13, 42], ["Boston Harbor", -70.944, 42.314, 8, 42],
  ["Narragansett Bay", -71.35, 41.6, 5, 40], ["Hampton Roads", -76.34, 36.97, 6, 42], ["Trinity Bay", -94.75, 29.68, 5, 42], ["San Pedro Bay", -118.16, 33.71, 8, 42],
  ["Carquinez Strait", -122.179, 38.056, 9, 42], ["Suisun Bay", -122.055, 38.067, 9, 42], ["Calcasieu Lake", -93.29, 29.93, 5, 42], ["Neches River", -94.008, 30.022, 10, 42],
  ["Lake Borgne", -89.63, 30.04, 5, 40], ["Barataria Bay", -89.93, 29.36, 5, 40], ["Mississippi Sound", -88.8, 30.27, 3.6, 30], ["Saginaw Bay", -83.45, 43.85, 2.4, 20], ["Green Bay", -87.75, 44.85, 2.4, 20],
];

/** Every name of the base map. The board compares lists by identity, so each state of the map keeps its own list. */
export async function createNames(atlas: Atlas, measure: MeasureLayer): Promise<Layer> {
  const regions = FINEST.map((code): Label => {
    const { name, at: [x, y] } = REGIONS[code];
    return { id: code, kind: "region", text: `${paddOf(code)}\n${name}`, x, y, priority: PRIORITY.region, to: 1.3 };
  });
  const places: Label[] = [
    ...atlas.states.flatMap(stateLabels),
    ...WATERS.map(([name, lon, lat, from, to, detail]): Label => {
      const [x, y] = project(lon, lat);
      const isGreat = from < 0.3 || detail !== undefined;
      return { id: `${name} ${from}`, kind: "water", text: name, detail, x, y, from, to, spread: name.endsWith("Ocean") ? 1 : isGreat ? 0.6 : 0, priority: PRIORITY.water + (isGreat ? 80 : 0) };
    }),
    // On the lower edge of the frame, where both insets show open sea. There it fits at every size, and no reader takes Alaska for smaller than Texas.
    ...INSETS.map(({ id, rect: [x0, y0, x1], scale }): Label => ({
      id: `inset ${id}`, kind: "note", text: `${id === "AK" ? "Alaska" : "Hawaii"} at ${Math.round(scale * 100)}% scale`,
      x: x0 + 0.57 * (x1 - x0), y: y0, priority: PRIORITY.region, to: 2.4,
    })),
    country("Canada", -106.5, 52.6), country("Mexico", -103.6, 24.2), country("Cuba", -78.7, 21.6),
  ];
  // One list for the true coast, and one for the coast of each size of hexagon.
  const inLife = await cities(), { coarse, fine } = atlas.world, towns = [inLife, inLife.map((city) => ashore(city, coarse)), inLife.map((city) => ashore(city, fine))] as const;
  let lakes: Label[] = [], rivers: Label[] = [];
  const lists = new Map<string, Label[]>();
  const addRest = async () => {
    const [rest, courses] = await Promise.all([atlas.rest(), load<RiverFields>("rivers.geojson")]);
    lakes = rest.lakes.filter(({ name, rank, great }) => name && (great || rank < 4)).map(lakeLabel);
    rivers = apart(courses.flatMap(({ properties: { name, rank }, geometry }) =>
      name ? linesOf({ properties: null, geometry }).flatMap((line) => unbroken(ringOf(line))).flatMap((course) => riverLabels(course, name, rank, atlas.world)) : []));
    lists.clear();
    atlas.engine.invalidate();
  };
  atlas.whenCalm(() => void addRest());
  return {
    id: "names", update() {}, dispose() {},
    labels(frame: Frame) {
      // A region that carries its figure has its name there already. River names need their rivers.
      const hasAreas = Boolean(atlas.engine.get<AreaLayer>("areas")?.isWritten(frame));
      const isTold = hasAreas || measure.isWritten(frame) || Boolean(atlas.engine.get<StorageLayer>("storage")?.isWritten(frame));
      const told: readonly string[] = isTold ? FINEST : atlas.engine.get<ScenarioLayer>("scenario")?.names(frame) ?? [];
      const withRivers = frame.shown("rivers") > 0.35 && atlas.engine.get("rivers") !== undefined, hidden: (string | null)[] = (["stateNames", "cityNames", "waterNames"] as const).filter((id) => !frame.shown(id) || (hasAreas && id === "stateNames")), covered = atlas.engine.get<AreaLayer>("areas")?.covered() ?? "";
      const coast = frame.mix.hex + frame.mix.fundamentals < 0.5 ? 0 : frame.detail < 0.5 ? 1 : 2, key = `${told},${withRivers},${hidden},${covered},${coast}`;
      const isDry = (label: Label) => coast > 0 && label.kind === "water" && !label.id.startsWith("river ") && !CHANNEL.test(label.text) && !isAfloat(label, coast === 1 ? coarse : fine, coarse);
      if (!lists.has(key)) lists.set(key, [...regions.filter(({ id }) => !told.includes(id)), ...[...places, ...towns[coast], ...lakes, ...(withRivers ? rivers : [])].filter((label) => !hidden.includes(switchOf(label)) && !covered.split(",").includes(label.id) && !isDry(label))]);
      return lists.get(key)!;
    },
  };
}

/** The switch of a name in the layer panel. Names of countries and the captions of the insets have none: without them the picture would puzzle. */
const switchOf = ({ id, kind }: Label) => (kind === "city" ? "cityNames" : kind === "water" ? "waterNames" : id.startsWith("state ") ? "stateNames" : null);

const country = (name: string, lon: number, lat: number): Label => {
  const [x, y] = projectMain(lon, lat);
  return { id: `country ${name}`, kind: "state", text: name, x, y, spread: 0.7, priority: PRIORITY.state + 60, to: 1.4 };
};

/** Sizes of the name of a state: its spread, the pixels it needs for each letter, and the scale before which it would compete with the regions. */
const SIZES = [{ spread: 0, letter: 9.5, from: FROM.stateNames }, { spread: 0.5, letter: 12.2, from: 0.62 }, { spread: 1, letter: 16.2, from: 1 }] as const;

/**
 * Small states are named only where the name fits inside them. Closer up the name grows with its state, as in an atlas,
 * but it never spans more than about half of it. Each size is a label of its own, so one fades over to the next.
 */
export function stateLabels({ code, name, label: [x, y], box, polygons }: Shape): Label[] {
  const room = Math.min(box[2] - box[0], 1.6 * (box[3] - box[1])), reach = toEdge({ polygons }, x, y), least = (name.length * SIZES[0].letter * 0.95) / room;
  const starts = SIZES.map(({ letter, from }, i) => Math.max(from, least, i ? (name.length * letter) / (0.55 * room) : 0));
  return SIZES.flatMap(({ spread }, i): Label[] => {
    const from = starts[i]!, to = Math.min(starts[i + 1] ?? 5, 5);
    return from < to ? [{ id: `state ${code} ${i}`, kind: "state", text: name, x, y, spread, from, to, reach, priority: PRIORITY.state + Math.min(room / 40, 30) }] : [];
  });
}

const lakeLabel = ({ name, rank, great, label: [x, y] }: Lake): Label =>
  ({ id: `lake ${name}`, kind: "water", text: name, x, y, from: great ? (rank ? 2.2 : 0.3) : 0.9 * 1.5 ** (rank - 1), to: 12, priority: PRIORITY.water + 40 - rank * 10 });

interface CityFields { name: string; state: string; country: string; population: number; market: boolean; min_zoom: number }
async function cities(): Promise<Label[]> {
  return (await load<CityFields>("cities.geojson")).map(({ properties: { name, state, population, min_zoom }, geometry }) => {
    const [lon, lat] = geometry.coordinates as [number, number], [x, y] = project(lon, lat), id = `${name} ${state}`;
    const isFirst = FIRST.includes(id), isNext = THEN.includes(id), isTown = TOWNS.includes(id);
    // The file gives web-map zoom levels. The other cities follow it, two levels later than on an ordinary map.
    const usual = 0.0162 * 2 ** (min_zoom + 1), small = min_zoom > 6.5 && population < 50_000 ? 9 : 1.5;
    const from = isFirst ? 0 : isNext ? 0.42 : isTown ? Math.min(Math.max(usual, 1.1), 2.6) : Math.max(usual, small);
    const rank = isFirst ? PRIORITY.city + 60 : isNext ? PRIORITY.city : isTown ? PRIORITY.minor + 60 : PRIORITY.minor;
    return { id, kind: "city", text: name, x, y, from, priority: rank + Math.min(39, Math.log2(Math.max(population, 1000) / 1000) * 3) };
  });
}

/** Names of waters that a trader looks for on the hexagons too, although these are too large to show the water. */
const CHANNEL = /Ship Channel|River/;
type Sheet = Pick<Level, "at" | "isWater" | "grid">;
/**
 * Hexagons leave out small lakes and narrow waters. The name of such a water would stand on dry land, so it is written only where
 * a hexagon of water lies at its place or right beside it. Where small hexagons end, the large ones decide.
 */
export function isAfloat({ x, y }: Pick<Label, "x" | "y">, level: Sheet, coarse: Sheet = level): boolean {
  const isWet = (px: number, py: number) => { const i = level.at(px, py), a = i < 0 ? coarse.at(px, py) : -1; return i >= 0 ? level.isWater(i) : a < 0 || coarse.isWater(a); };
  return isWet(x, y) || [0.7, 1.3].some((far) => Array.from({ length: 12 }, (_, k) => (k * Math.PI) / 6).some((a) => isWet(x + far * level.grid.radius * Math.cos(a), y + far * level.grid.radius * Math.sin(a))));
}

/** Hexagons round the coast off. A city whose place falls into their water steps ashore, by the shortest way. */
export function ashore(city: Label, level: Sheet): Label {
  const { radius } = level.grid, isWet = (x: number, y: number) => { const i = level.at(x, y); return i < 0 || level.isWater(i); };
  if (level.at(city.x, city.y) < 0 || !isWet(city.x, city.y)) return city;
  for (let far = radius / 8; far < 2 * radius; far += radius / 8) for (let k = 0; k < 24; k++) {
    const east = Math.cos((k * Math.PI) / 12), north = Math.sin((k * Math.PI) / 12);
    if (!isWet(city.x + far * east, city.y + far * north)) return { ...city, x: city.x + (far + radius / 5) * east, y: city.y + (far + radius / 5) * north };
  }
  return city;
}

// Rivers

interface RiverFields { name: string | null; rank: number }
/** Scale from which a river has a name, by its rank in the source. The great ones come first. */
const RIVER_FROM = [0, 0.5, 0.5, 0.6, 0.6, 0.75, 0.95, 1.3, 2.2, 3];
/** A name sits on its river while the course under it bends less than this, in pixels. */
const BEND = 6;
/** Pixels between two names of one river. Closer together they would tell of two rivers. */
const RIVER_GAP = 420;

/** Rivers of the Yukon leave the frame of Alaska and go on in Canada, far away on this map. Cut a course where it jumps. */
function unbroken(course: readonly XY[]): XY[][] {
  const parts: XY[][] = [[]];
  course.forEach((p, i) => {
    if (i && Math.hypot(p[0] - course[i - 1]![0], p[1] - course[i - 1]![1]) > 150) parts.push([]);
    parts.at(-1)!.push(p);
  });
  return parts.filter((part) => part.length > 1);
}

/** Leave out names of a river that stand too close to a more important one, at any scale that shows both. */
export function apart(labels: readonly Label[]): Label[] {
  const kept = new Map<string, Label[]>();
  for (const label of [...labels].sort((a, b) => b.priority - a.priority)) {
    const { text, x, y, from = 0, to = Infinity } = label, own = kept.get(text) ?? [];
    kept.set(text, own);
    if (!own.some((k) => k.from! < to && k.to! > from && Math.hypot(k.x - x, k.y - y) * Math.max(k.from!, from) < RIVER_GAP)) own.push(label);
  }
  return [...kept.values()].flat();
}

/**
 * Names along a river: one in the middle, then more between them as the map comes closer. Each fits its own stretch of
 * the course over one doubling of the scale, so a name always runs with the water beside it.
 */
function riverLabels(course: readonly XY[], name: string, rank: number, world: World): Label[] {
  const text = /river|fork|branch|bayou|creek|\br\.|^r[ií]o\b/i.test(name) ? name : `${name} River`, needs = text.length * 7.2 + 14;
  const at = [0];
  for (let i = 1; i < course.length; i++) at.push(at[i - 1]! + Math.hypot(course[i]![0] - course[i - 1]![0], course[i]![1] - course[i - 1]![1]));
  const length = at.at(-1)!, out: Label[] = [], first = RIVER_FROM[Math.min(rank, 9)]!;
  const point = (km: number): XY => {
    let i = 1;
    while (i < at.length - 1 && at[i]! < km) i++;
    const a = course[i - 1]!, b = course[i]!, t = (km - at[i - 1]!) / Math.max(at[i]! - at[i - 1]!, 1e-6);
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  };
  for (let level = 0; length / 2 ** level > 70; level++) for (let i = 0; i < 2 ** level; i++) {
    const middle = (length * (2 * i + 1)) / 2 ** (level + 1), [x, y] = point(middle);
    if (!world.regionAt(x, y)) continue;
    for (let from = first * 2 ** level; from < 24; from *= 2) {
      const half = needs / from / 2;
      if (middle < half || middle + half > length) continue;
      const a = point(middle - half), b = point(middle + half), dx = b[0] - a[0], dy = b[1] - a[1], span = Math.hypot(dx, dy);
      if (span < half * 1.6) continue;
      let bend = 0;
      for (let k = 1; k < 12; k++) {
        const p = point(middle - half + (half * k) / 6);
        bend = Math.max(bend, Math.abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / span);
      }
      if (bend * from > BEND) continue;
      out.push({ id: `river ${name} ${level} ${i} ${from.toFixed(2)}`, kind: "water", text, x, y, along: (Math.atan2(dy, dx) * 180) / Math.PI, lift: 5, from, to: from * 2, priority: PRIORITY.minor + 80 - rank * 4 - level });
    }
  }
  return out;
}
