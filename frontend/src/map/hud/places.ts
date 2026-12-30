import { mapFile } from "@/api/files";
import { get, type Schema } from "@/api/client";
import type { RegionMeta } from "@/app/meta";
import type { Option } from "@/ui";
import { filterOptions } from "@/ui/Select";
import { EXTENT, project, type XY } from "../engine/geo";
import type { Hit, HitKind } from "../engine/types";
import { load, pointOf, type Feature } from "../sites/files";
import { barrels, portName, whole } from "../sites/names";
import { systemsFrom } from "../sites/pipelines";
import { joinTerminals, terminalName } from "../sites/terminals";
import { busiest, loadStretches } from "../waterways";
import { STATES } from "./states";

export type Box = readonly [number, number, number, number];

/** What the lower 48 states of each reporting region cover, in km on the map plane. */
export const REGION_BOX: Record<string, Box> = {
  P1: [797, 274, 2258, 3013], P1A: [1767, 2216, 2258, 3013], P1B: [1268, 1838, 1991, 2659], P1C: [797, 274, 1833, 2064],
  P2: [-671, 1173, 1293, 2931], P3: [-1234, 311, 1045, 1629], P4: [-1716, 1567, -505, 3060], P5: [-2356, 1002, -1146, 3173],
};

/** Somewhere to fly to. */
export interface Place extends Option {
  at?: XY;
  /** Pixels per km on arrival. */
  scale?: number;
  box?: Box;
  region?: string;
  /** The kind of thing that stands there, so its facts can open on arrival. */
  kind?: HitKind;
  /** Its id on the map, where its source gives one. */
  id?: string;
}

interface City { name: string; state: string; population: number; market: boolean }

const REGIONS = "Regions", REFINERIES = "Refineries", STATE = "States", PORTS = "Ports", TERMINALS = "Terminals", PIPELINES = "Pipelines", WATERS = "Waterways", CITIES = "Cities and markets";
const CARRIES = { products: "refined products", crude: "crude oil", hgl: "gas liquids NGL propane" };

const cityFile = async (): Promise<Feature<City>[]> => {
  const reply = await mapFile("base/cities.geojson");
  if (!reply.ok) throw new Error(`The list of cities did not load (${reply.status}).`);
  return ((await reply.json()) as { features: Feature<City>[] }).features;
};

const at = (f: Feature<unknown>): XY => { const [lon, lat] = pointOf(f); return project(lon!, lat!); };

/** Every market hub in the picture. Without them the search still has all other places. */
async function loadHubs(): Promise<Place[]> {
  const answers = await Promise.all(["DISTILLATE", "CRUDE"].map((product) => get("/api/map/hubs", { product }))).catch(() => []);
  const found = new Map(answers.flatMap((a) => a.hubs).map((h) => [h.id, { ...h, at: project(h.lon, h.lat) }]));
  return [...found.values()].filter(({ at: [x, y] }) => x > EXTENT.x0 && x < EXTENT.x1 && y > EXTENT.y0 && y < EXTENT.y1).map(({ id, name, at }): Place => ({ value: `hub/${id}`, label: name, group: CITIES, hint: "market hub", words: "price location spot", at, scale: 3, kind: "hub", id }));
}

/** Ports, terminals, pipelines, market hubs and cities. Each file is read once, when somebody opens the search. */
export async function loadPlaces(): Promise<Place[]> {
  const [ports, products, crude, reserve, hubs, waters, cities, ...lines] = await Promise.all([load("ports"), load("productTerminals"), load("crudeTerminals"), load("reserve"), loadHubs(), loadStretches(), cityFile(), load("productLines"), load("crudeLines"), load("hglLines")]);
  // The map joins the two lists of terminals and calls each one what the market calls it. The search has to know the same names.
  const states = new Map([...products, ...crude].map((f) => [at(f).join(), f.properties.state])), terminals = joinTerminals(products, crude).sort((a, b) => (b.bbl ?? 0) - (a.bbl ?? 0));
  return [
    ...ports.filter((f) => f.properties.petroleum_channel_mst || f.properties.petroleum_docks).map((f, i): Place => ({
      value: `port/${i}`, label: portName(f.properties.name), group: PORTS, hint: f.properties.total_mst ? `${whole(f.properties.total_mst)} million short tons` : undefined, words: `${f.properties.state} port`, at: at(f), scale: 4.5, kind: "port",
    })),
    // A city that is a hub stands in the list once, as the hub: that one has the price.
    ...hubs, ...cities.filter((f) => !hubs.some((h) => h.label === `${f.properties.name}, ${f.properties.state}`)).map((f, i): Place => ({
      value: `city/${i}`, label: `${f.properties.name}, ${f.properties.state}`, group: CITIES, words: f.properties.market ? "oil market" : undefined, at: at(f), scale: f.properties.population > 400_000 ? 3 : 4.5,
    })),
    ...reserve.map((f, i): Place => ({
      value: `reserve/${i}`, label: f.properties.name, group: TERMINALS, hint: `SPR, ${whole(f.properties.capacity_mmbbl)} million bbl`, words: `Strategic Petroleum Reserve ${f.properties.place}`, at: at(f), scale: 7, kind: "terminal",
    })),
    ...terminals.map(({ x, y, name, operator, town, bbl }, i): Place => ({
      value: `terminal/${i}`, label: `${terminalName(name, operator)}, ${states.get([x, y].join())}`, group: TERMINALS, hint: bbl ? barrels(bbl) : undefined, words: `${operator} ${town} terminal`, at: [x, y], scale: 7, kind: "terminal",
    })),
    ...busiest(waters).map(({ id, name, oil, box }): Place => ({ value: `water/${id}`, label: name, group: WATERS, hint: `${whole(oil)} million tons`, words: "waterway river channel barge", box, kind: "waterway", id })),
    ...systemsFrom(lines.flat()).systems.sort((a, b) => b.miles - a.miles).map(({ id, name, operator, goods, miles, box }): Place => ({
      value: `pipeline/${id}`, label: `${name} pipeline`, group: PIPELINES, hint: `${whole(miles)} miles`, words: `${operator} ${CARRIES[goods]}`, box, kind: "pipeline", id,
    })),
  ];
}

export function knownPlaces(regions: readonly RegionMeta[], plants: Schema<"Plants"> | null): Place[] {
  const large = [...(plants?.refineries ?? [])].sort((a, b) => b.capacity_bcd - a.capacity_bcd);
  return [
    ...regions.flatMap((r): Place[] => (REGION_BOX[r.id] ? [{ value: `region/${r.id}`, label: r.name, group: REGIONS, words: `${r.short} ${r.id} ${r.states.join(" ")}`, box: REGION_BOX[r.id], region: r.id }] : [])),
    ...large.map((r): Place => ({
      value: `refinery/${r.id}`, label: r.name, group: REFINERIES, hint: r.capacity_bcd > 0 ? `${whole(r.capacity_bcd)} b/d` : "no crude unit", words: `${r.operator} ${r.site} ${r.state}`, at: project(r.lon, r.lat), scale: 9, kind: "refinery", id: r.id,
    })),
    ...Object.entries(STATES).map(([code, [name, ...box]]): Place => ({ value: `state/${code}`, label: name, group: STATE, hint: regions.find((r) => r.states.includes(code))?.short, words: code, box })),
  ];
}

/** The name alone, without the state, the PADD or the word "pipeline" that the list adds to it. */
const bare = (label: string) => label.toLowerCase().replace(/ pipeline$|, [a-z]{2}$| \([^)]*\)$/, "");

/**
 * Places that match what the reader typed. Somebody who types a whole name means the thing with that name: "Texas" is the
 * state, before the plants in Texas City. Its group comes first with it, because the list shows each group once.
 */
export function findPlaces(all: Place[], query: string): Place[] {
  const found = filterOptions(all, query), name = query.trim().toLowerCase().replace(/\s+/g, " "), isIt = (p: Place) => bare(p.label) === name;
  const first = [...new Set(found.filter(isIt).map((p) => p.group))];
  return first.length ? [...first.flatMap((group) => { const own = found.filter((p) => p.group === group); return [...own.filter(isIt), ...own.filter((p) => !isIt(p))]; }), ...found.filter((p) => !first.includes(p.group))] : found;
}

/** The thing with an id or, where the file has none, the one of a kind that stands nearest to a place, within three km. */
export function nearest(all: readonly { hit: Hit }[], kind: HitKind, [x, y]: XY, id?: string): Hit | null {
  if (id) return all.find(({ hit }) => hit.kind === kind && hit.id === id)?.hit ?? null;
  let best: Hit | null = null, least = 3;
  for (const { hit } of all) {
    if (hit.kind !== kind) continue;
    // A drawing may stand beside its place, for example a port at the shore of the hexagons. The real place counts.
    const [hx, hy] = hit.real ?? [hit.x, hit.y], gap = Math.hypot(hx - x, hy - y);
    if (gap < least) { least = gap; best = hit; }
  }
  return best;
}
