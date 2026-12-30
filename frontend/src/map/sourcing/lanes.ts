import { curve } from "../engine/lines";
import { projectMain, type XY } from "../engine/geo";

/**
 * How a trip runs from its origin to its destination.
 *
 * Nobody publishes the track of a cargo that has not sailed, so every path here is illustrative. A ship keeps to the usual
 * lanes along the coast and over the ocean, a barge to the rivers, and a pipeline to the towns that it passes on public maps.
 *
 * Each text is a chain of points, "longitude,latitude" with a space between them. `name@` in front gives a point a name, and
 * the bare name in another chain joins the two. A trip takes the shortest way through the chains of its kind. The names of
 * towns and ports are the ids of `data/reference/logistics.json`.
 */
const WATER = [
  // Houston, past the Keys and Cape Hatteras, to New York.
  "houston@-95.39,29.79 -94.65,29.25 gulf@-93.75,28.75 off_texas@-92.9,27.9 mid_gulf@-90.6,26.5 -87.6,25.2 -84.7,24.2 -82.5,23.95 -81.0,24.25 -79.85,24.85 florida@-79.4,26.15 bahamas@-79.3,27.4 -79.75,29.2 off_georgia@-79.9,30.4 -78.9,32.2 -77.2,33.5 -75.0,35.3 -74.65,37.0 delaware@-74.3,38.4 jersey@-73.75,39.3 ambrose@-73.75,40.3 new_york_harbor@-74.02,40.7",
  "port_arthur@-93.89,29.9 -93.8,29.35 gulf",
  "off_texas -88.5,27.6 -84.3,27.3 -82.9,27.5 tampa@-82.48,27.97",
  "florida port_everglades@-80.15,26.14",
  "off_georgia -81.2,30.4 jacksonville@-81.66,30.34",
  "delaware -75.1,38.85 -75.55,39.45 philadelphia@-75.13,40.01",
  "ambrose -73.0,40.2 -71.5,40.5 -69.6,40.6 cape_cod@-69.2,41.6 -69.9,42.2 boston@-71.05,42.37",
  "cape_cod -67.6,43.2 -66.4,44.5 saint_john@-66.07,45.27",
  "new_york_harbor -73.95,41.0 -73.95,41.9 albany@-73.8,42.67",
  "tuxpan@-97.37,20.94 -96.6,21.4 -94.4,23.0 -90.5,24.6 -87.6,25.2",
  // Lanes over the Atlantic and the Caribbean. They end at the edge of the map.
  "europe_north@-57.4,43.4 europe_bank@-63.4,41.8 -68.0,40.3 -70.5,39.9 -72.6,40.05 ambrose",
  "europe_bank -67.0,41.9 -69.5,42.35 boston",
  "europe_south@-57.9,41.2 -61.6,39.9 -66.6,37.8 -71.8,34.9 -75.8,31.9 -78.5,29.0 bahamas",
  "gibraltar_north@-58.9,39.1 -67.6,39.1 -72.2,39.5 ambrose",
  "gibraltar_south@-60.8,35.8 -65.4,34.7 -74.3,31.4 -78.5,28.95 bahamas",
  "suez@-59.3,37.4 -67.6,37.9 -72.2,39.1 ambrose",
  "cape_north@-61.3,33.2 -67.9,35.9 -72.4,38.7 ambrose",
  "cape_south@-63.5,29.0 -72.4,29.6 -77.8,29.45 bahamas",
  "mona@-67.9,18.0 -68.3,20.6 -70.0,26.5 -72.0,33.0 -73.0,38.1 jersey",
  "windward@-74.8,18.2 -74.0,20.6 -73.5,25.5 -73.4,32.0 -73.6,37.0 jersey",
  "freeport_bahamas@-78.73,26.54 -79.2,26.1 -79.6,24.9 -79.0,23.6 -77.0,22.6 -75.3,21.0 windward",
  "caribbean@-79.6,17.0 -83.1,19.1 -84.7,20.1 yucatan@-85.75,21.6 -86.5,22.3 -88.4,23.6 mid_gulf",
  "colombia@-81.8,17.6 -83.6,18.9 -84.9,20.0 yucatan",
  "canal_east@-83.4,17.7 -84.4,19.0 -85.2,20.2 yucatan",
  // The Pacific, and the coast from Los Angeles to Puget Sound.
  "canal_west@-108.8,17.7 -111.4,20.9 -114.3,24.6 -116.8,28.3 -118.2,31.5 catalina@-118.1,33.2 los_angeles@-118.41,34.02",
  "korea_south@-132.9,39.0 -126.2,36.3 -122.4,33.75 -120.2,32.7 catalina",
  "singapore_south@-131.6,36.3 -126.2,35.0 -122.5,33.3 -120.2,32.45 catalina",
  "india_west@-130.9,34.9 -126.2,34.1 -122.6,32.95 -120.2,32.3 catalina",
  "gulf_west@-130.2,33.5 -126.2,33.2 -122.7,32.6 -120.2,32.15 catalina",
  "catalina -119.3,33.6 -121.0,34.4 -122.2,36.0 golden_gate@-123.0,37.65 -124.2,39.4 -124.9,42.0 -124.9,46.0 flattery@-124.95,48.42 juan_de_fuca@-123.4,48.25 -122.75,48.15 -122.45,47.9 seattle@-122.35,47.62",
  "golden_gate san_francisco@-122.4,37.81",
  "korea_middle@-132.9,41.0 -126.5,38.9 golden_gate",
  "singapore_north@-132.5,49.2 -127.5,48.9 flattery",
  "juan_de_fuca -123.2,48.5 -123.5,49.0 vancouver_bc@-123.07,49.3",
  // Barges on the Mississippi, the Illinois and the Ohio.
  "new_orleans@-90.06,29.95 baton_rouge@-91.13,30.44 -91.55,31.1 -91.1,31.9 -90.95,32.6 -91.1,33.5 -90.7,34.45 memphis@-89.97,35.11 -89.65,36.1 cairo@-89.15,36.98 -89.45,37.3 -89.75,37.75 -90.2,38.3 wood_river@-90.08,38.86 -90.5,38.95 -90.65,39.7 -90.2,40.2 -89.6,40.7 -89.1,41.3 -88.1,41.5 chicago@-87.68,41.84",
  "cairo -88.5,37.1 -88.0,37.75 -87.2,37.85 -86.4,38.05 -85.75,38.25 -85.2,38.7 cincinnati@-84.51,39.14 -83.7,38.68 catlettsburg@-82.6,38.42 -82.05,38.85 -81.55,39.3 -80.85,39.7 -80.65,40.25 pittsburgh@-80.16,40.51",
];

const LAND = [
  // Colonial, Plantation and Products (SE), then Buckeye and Laurel.
  "houston@-95.39,29.79 beaumont@-94.15,30.08 -93.3,30.62 louisiana@-91.6,30.85 -89.6,31.65 -88.6,32.4 -87.4,33.05 -85.9,33.6 atlanta@-84.42,33.76 -83.2,34.25 -81.9,34.85 -80.9,35.4 greensboro@-79.82,36.09 -78.5,37.4 -77.7,38.55 baltimore@-76.61,39.3 philadelphia@-75.13,40.01 linden@-74.24,40.63",
  "baton_rouge@-91.13,30.44 louisiana",
  "atlanta -85.3,35.05 nashville@-86.78,36.17",
  "philadelphia sinking_spring@-76.02,40.32 -77.0,40.3 -78.4,40.42 pittsburgh@-80.16,40.51 -80.7,40.9 -82.2,41.1 toledo@-83.58,41.66",
  "linden -75.4,40.6 sinking_spring", "linden -75.2,41.2 -76.0,42.1 -76.2,42.95 -77.6,43.05 buffalo@-78.86,42.89",
  // Explorer to Chicago, ONEOK to the north and the west, TE Products, and the lines to the Rockies.
  "houston -96.15,31.8 dallas@-96.77,32.79 -96.4,34.4 tulsa@-95.9,36.13 -94.2,37.05 -92.4,38.0 -90.3,38.75 -89.2,40.1 -88.2,41.2 hammond@-87.49,41.62",
  "beaumont -93.7,32.4 little_rock@-92.36,34.73 -91.0,35.9 -89.6,37.2 -87.9,38.5 -87.3,39.8 griffith@-87.42,41.53",
  "tulsa -94.4,35.4 little_rock", "tulsa kansas_city@-94.74,39.12 -93.6,41.6 -93.3,43.6 minneapolis@-93.27,44.96",
  "el_dorado@-96.86,37.82 -98.6,37.95 -100.4,38.45 -102.4,39.1 denver@-104.88,39.76",
  "mckee@-101.82,36.02 -102.9,37.8 -103.9,38.85 denver", "mckee -101.85,35.2 -104.0,33.4 el_paso@-106.43,31.85",
  "houston -98.2,31.35 -100.3,32.0 odessa@-102.4,31.95 -104.6,31.75 el_paso -107.9,32.25 -109.3,32.2 -110.9,32.2 phoenix@-112.09,33.57",
  "odessa -104.5,33.3 -106.9,35.2 -108.2,36.7 -109.5,38.6 -110.8,39.6 salt_lake_city@-111.93,40.78",
  "casper@-106.32,42.84 -104.9,43.4 rapid_city@-103.22,44.07", "billings@-108.55,45.79 -105.8,46.4 -102.8,46.9 -100.8,46.8 fargo@-96.83,46.86",
  "billings -112.0,46.6 -114.0,46.9 -115.9,47.5 spokane@-117.43,47.67", "salt_lake_city -112.4,42.9 -114.5,42.6 -116.2,43.6 -118.4,45.3 -119.1,46.2 spokane",
  "salt_lake_city -112.6,39.6 -113.1,37.7 las_vegas@-115.26,36.23",
  "los_angeles@-118.41,34.02 colton@-117.3,34.05 -115.5,33.2 -114.6,32.75 -113.0,33.0 phoenix", "colton -117.0,34.9 las_vegas",
  "san_francisco@-122.4,37.81 -121.4,38.6 -120.3,39.3 reno@-119.85,39.55",
  // The railway and the road from Canada.
  "regina@-104.62,50.45 -102.6,49.2 -101.3,48.2 -99.0,47.6 fargo", "calgary@-114.08,51.08 -112.8,49.7 -111.9,49.0 -111.3,47.5 -109.4,47.05 billings",
];

/** Where the lane from a port beyond the map comes onto it. A trip takes the one that gives it the shortest way from there. */
const BEYOND: Record<string, readonly string[]> = {
  rotterdam: ["europe_north", "europe_south"], augusta: ["gibraltar_north", "gibraltar_south"], yanbu: ["suez"],
  "jubail suez": ["suez"], "jamnagar suez": ["suez"], jubail: ["cape_north", "cape_south", "gulf_west"], jamnagar: ["cape_north", "cape_south", "india_west"],
  willemstad: ["mona", "caribbean"], cartagena: ["windward", "colombia"], ulsan: ["korea_south", "korea_middle"], singapore: ["singapore_south", "singapore_north"],
};
/** The Panama Canal lies off the map. The two ends count as this many km apart, so nothing goes that way without need. */
const CANAL_KM = 6000, CANAL = [["canal_east", "canal_west"], ["windward", "canal_west"]] as const;
/** Far ports whose way to the other coast leads through the canal: they come onto the map at its far end. */
const BY_CANAL: Record<string, string> = { rotterdam: "canal_west", ulsan: "canal_east" };

export type Way = "pipeline" | "marine" | "rail" | "truck";
export interface End { id: string; lat: number; lon: number }

export interface Path {
  /** Unbroken pieces in the direction of travel, in km on the map plane. The canal lies between two of them. */
  legs: XY[][];
  /** True when the trip starts beyond the map. */
  isFar: boolean;
  /** False for a trip that no chain covers: it then gets a plain arc. */
  isKnown: boolean;
}

interface Net { at: Map<string, XY>; links: Map<string, [to: string, km: number, isGap: boolean][]> }

const net = (chains: readonly string[], gaps: readonly (readonly [string, string])[] = []): Net => {
  const at: Net["at"] = new Map(), links: Net["links"] = new Map();
  const join = (a: string, b: string, km: number, isGap = false) => { for (const [p, q] of [[a, b], [b, a]] as const) links.set(p, [...(links.get(p) ?? []), [q, km, isGap]]); };
  for (const chain of chains) {
    let last: string | null = null;
    for (const word of chain.split(" ")) {
      const [name, place] = word.includes("@") ? word.split("@") as [string, string] : [word, word.includes(",") ? word : ""];
      if (place) at.set(name, projectMain(...(place.split(",").map(Number) as [number, number])));
      if (!at.has(name)) throw new Error(`The chain "${chain.slice(0, 40)}" uses "${name}" before it has a place.`);
      if (last) join(last, name, Math.hypot(at.get(name)![0] - at.get(last)![0], at.get(name)![1] - at.get(last)![1]));
      last = name;
    }
  }
  for (const [a, b] of gaps) join(a, b, CANAL_KM, true);
  return { at, links };
};

let nets: { water: Net; land: Net } | null = null;
const built = new Map<string, Path>();

/** The path of a trip. `by` names the canal or the cape where the same two ports have more than one way. */
export function pathOf(from: End, to: End, way: Way, by = ""): Path {
  const key = `${from.id} ${by}>${to.id} ${way}`;
  let path = built.get(key);
  if (!path) built.set(key, (path = find(from, to, way, by)));
  return path;
}

function find(from: End, to: End, way: Way, by: string): Path {
  nets ??= { water: net(WATER, CANAL), land: net(LAND) };
  const { at, links } = way === "marine" ? nets.water : nets.land, far = BEYOND[`${from.id} ${by}`] ?? BEYOND[from.id];
  const starts = new Map<string, number>(way === "marine" && far ? [...far.map((id) => [id, 0] as const), ...(BY_CANAL[from.id] ? [[BY_CANAL[from.id]!, CANAL_KM / 2] as const] : [])] : [[from.id, 0]]);
  // Dijkstra, 1959. The network has some two hundred points, so a plain search for the nearest one is quick enough.
  const best = new Map<string, number>(), before = new Map<string, [string, boolean]>(), open = new Map([...starts].filter(([id]) => at.has(id)));
  while (open.size) {
    const [here, km] = [...open].reduce((a, b) => (b[1] < a[1] ? b : a));
    open.delete(here);
    best.set(here, km);
    if (here === to.id) break;
    for (const [next, more, isGap] of links.get(here) ?? []) {
      if (best.has(next) || km + more >= (open.get(next) ?? Infinity)) continue;
      open.set(next, km + more);
      before.set(next, [here, isGap]);
    }
  }
  if (!best.has(to.id)) return { legs: [arc(projectMain(from.lon, from.lat), projectMain(to.lon, to.lat))], isFar: false, isKnown: false };
  const legs: XY[][] = [[]];
  for (let here: string | undefined = to.id; here; ) {
    legs[0]!.unshift(at.get(here)!);
    const step = before.get(here);
    if (step?.[1]) legs.unshift([]);
    here = step?.[0];
  }
  return { legs: legs.filter((leg) => leg.length > 1).map((leg) => curve(leg, 10)), isFar: !!far && way === "marine", isKnown: true };
}

/** A gentle bow between two places, for a trip that nobody has drawn yet. */
function arc(a: XY, b: XY): XY[] {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  return Array.from({ length: 41 }, (_, i): XY => { const t = i / 40, rise = 0.16 * 4 * t * (1 - t); return [a[0] + dx * t - dy * rise, a[1] + dy * t + dx * rise]; });
}
