import type { Schema } from "../../api/client";
import { refineryKm, refinerySize } from "../engine/detail";
import { project, type XY } from "../engine/geo";

/** One entry of EIA's Refinery Capacity Report, as `/api/map/refineries` gives it. `closed` is the month in which a plant closed after that list, such as "2026-04". Older answers do not have it. */
export type Refinery = Omit<Schema<"Plant">, "closed"> & { closed?: string | null };

/**
 * Refining areas under the names that traders use. A plant belongs to the first area whose circle holds it, so a new
 * plant finds its place by itself. A plant outside every circle stands alone under its own name.
 */
interface Area { id: string; name: string; lon: number; lat: number; km: number }
export const AREAS: readonly Area[] = [
  // Gulf Coast, from the Mexican border to Mobile Bay
  { id: "corpus-christi", name: "Corpus Christi", lon: -97.47, lat: 27.82, km: 30 },
  { id: "san-antonio", name: "San Antonio and Three Rivers", lon: -98.15, lat: 29.0, km: 70 },
  // Sweeny lies outside the city, but the market counts it with Houston.
  { id: "houston", name: "Houston and Texas City", lon: -95.1, lat: 29.5, km: 85 },
  { id: "port-arthur", name: "Beaumont and Port Arthur", lon: -93.99, lat: 29.95, km: 58 },
  { id: "lake-charles", name: "Lake Charles", lon: -93.3, lat: 30.19, km: 30 },
  { id: "baton-rouge", name: "Baton Rouge", lon: -91.35, lat: 30.49, km: 50 },
  { id: "new-orleans", name: "New Orleans", lon: -90.25, lat: 30.0, km: 45 },
  { id: "pascagoula", name: "Pascagoula and Mobile", lon: -88.27, lat: 30.55, km: 42 },
  { id: "shreveport", name: "Shreveport", lon: -93.6, lat: 32.62, km: 35 },
  { id: "south-arkansas", name: "South Arkansas", lon: -92.69, lat: 33.28, km: 25 },
  { id: "panhandle", name: "Texas Panhandle", lon: -101.62, lat: 35.82, km: 40 },
  // Midwest
  { id: "chicago", name: "Chicago", lon: -87.85, lat: 41.57, km: 45 },
  { id: "toledo-detroit", name: "Toledo and Detroit", lon: -83.35, lat: 41.95, km: 50 },
  { id: "twin-cities", name: "Twin Cities", lon: -93.02, lat: 44.81, km: 25 },
  { id: "tulsa", name: "Tulsa", lon: -96.01, lat: 36.13, km: 20 },
  { id: "southern-oklahoma", name: "Ardmore and Wynnewood", lon: -97.13, lat: 34.42, km: 35 },
  // East Coast
  { id: "philadelphia", name: "Philadelphia and New Jersey", lon: -74.95, lat: 40.1, km: 95 },
  { id: "western-pennsylvania", name: "Western Pennsylvania", lon: -78.88, lat: 41.9, km: 35 },
  // Rocky Mountains
  { id: "billings", name: "Billings", lon: -108.58, lat: 45.74, km: 30 },
  { id: "salt-lake-city", name: "Salt Lake City", lon: -111.91, lat: 40.84, km: 25 },
  { id: "denver", name: "Denver", lon: -104.95, lat: 39.8, km: 25 },
  // West Coast and Alaska
  { id: "puget-sound", name: "Puget Sound", lon: -122.55, lat: 48.1, km: 105 },
  { id: "san-francisco-bay", name: "San Francisco Bay", lon: -122.25, lat: 38.0, km: 40 },
  { id: "los-angeles", name: "Los Angeles", lon: -118.28, lat: 33.85, km: 40 },
  { id: "bakersfield", name: "Bakersfield", lon: -119.15, lat: 35.28, km: 45 },
  { id: "north-slope", name: "North Slope", lon: -149.0, lat: 70.29, km: 45 },
];

/** One or more refineries that the map shows as one miniature from far away. */
export interface Centre {
  /** Starts with "centre:". A plant that stands alone keeps its own id. */
  id: string;
  name: string;
  /** Largest first. */
  members: Refinery[];
  /** Crude distillation capacity of all members together, in barrels a day. */
  capacity: number;
  idle: number;
  /** Middle of the capacity, on the map plane in km. */
  x: number;
  y: number;
}

export const CENTRE = "centre:";
export const isCentre = (id: string) => id.startsWith(CENTRE);

/** Distance in km. Good enough for the size of a city. */
function apart(lon: number, lat: number, to: { lon: number; lat: number }): number {
  const north = (to.lat - lat) * 111.2, east = (to.lon - lon) * 111.3 * Math.cos(((lat + to.lat) / 2) * (Math.PI / 180));
  return Math.hypot(north, east);
}

/** Every plant in exactly one centre, the largest centre first. `isLand` keeps the middle of a group out of a bay. */
export function centresOf(plants: readonly Refinery[], isLand: (x: number, y: number) => boolean = () => true): Centre[] {
  const groups = new Map<Area | Refinery, Refinery[]>(), names = new Map(shortNames(plants).map((name, i) => [plants[i]!, name]));
  for (const plant of plants) {
    const area = AREAS.find((a) => apart(plant.lon, plant.lat, a) <= a.km) ?? plant, group = groups.get(area);
    if (group) group.push(plant); else groups.set(area, [plant]);
  }
  return [...groups].map(([area, all]): Centre => {
    const members = [...all].sort((a, b) => b.capacity_bcd - a.capacity_bcd || (a.id < b.id ? -1 : 1)), alone = members.length === 1;
    const places = members.map(({ lon, lat }) => project(lon, lat)), weights = members.map((m) => m.capacity_bcd + 1), total = weights.reduce((sum, w) => sum + w, 0);
    let at: XY = [0, 1].map((k) => places.reduce((sum, p, i) => sum + p[k]! * weights[i]!, 0) / total) as XY;
    if (!isLand(...at)) at = places.reduce((best, p) => (Math.hypot(p[0] - at[0], p[1] - at[1]) < Math.hypot(best[0] - at[0], best[1] - at[1]) ? p : best));
    return {
      id: alone ? members[0]!.id : CENTRE + area.id, name: alone ? names.get(members[0]!)! : area.name, members,
      capacity: members.reduce((sum, m) => sum + m.capacity_bcd, 0), idle: members.reduce((sum, m) => sum + m.idle_bcd, 0), x: at[0], y: at[1],
    };
  }).sort((a, b) => b.capacity - a.capacity || (a.id < b.id ? -1 : 1));
}

/** Plants that distil crude oil. A few entries only have other units, and nobody in the market calls those refineries. */
export const distils = (plant: Refinery) => plant.capacity_bcd > 0;

/** Company names at the start of a plant's name. Traders say "Baytown", not "ExxonMobil Baytown". */
const COMPANIES = [
  "American Refining", "BP", "Big West", "Buckeye", "CHS", "CPI", "CVR", "Calcasieu", "Calumet", "Cenovus", "Chevron", "Citgo", "ConocoPhillips", "CountryMark",
  "Cross Oil", "Delek", "Enterprise", "Equistar", "Ergon", "Excel Paralubes", "ExxonMobil", "Flint Hills", "Foreland", "Goodway", "HF Sinclair", "Hartree", "Hilcorp",
  "Hunt", "Kern Oil", "Kinder Morgan", "Lazarus", "Magellan", "Marathon", "Monroe", "Motiva", "Next Wave", "PBF", "Par", "Pemex", "Petro Star", "Petromax",
  "Phillips 66", "Placid", "San Joaquin", "Shell", "Silver Eagle", "Suncor", "Talley Asphalt", "Targa", "Texas International Terminals", "TotalEnergies", "Trecora",
  "United", "Valero", "Vertex", "WRB", "World Oil",
];

/** Name without a note in brackets, and without the company. */
function place(name: string): string {
  const plain = name.replace(/ \(.*\)$/, ""), company = COMPANIES.find((c) => plain.startsWith(`${c} `));
  return company ? plain.slice(company.length + 1) : plain;
}

/** Names for the map: the place alone where that is clear, and with the company where two plants share it: "Valero Port Arthur". */
export function shortNames(all: readonly Refinery[]): string[] {
  const places = all.map((plant) => place(plant.name));
  return all.map((plant, i) => {
    const own = places[i]!, isShared = AREAS.some((a) => a.name === own) || places.some((other, k) => k !== i && (other.startsWith(own) || own.startsWith(other)));
    return isShared ? plant.name.replace(/ \(.*\)$/, "") : own;
  });
}

export interface CentreInfo {
  id: string;
  name: string;
  /** Largest first. */
  members: Refinery[];
  /** Box on the map plane, in km, for `camera.fit`. It leaves room for the miniatures, which are larger than life. */
  box: [number, number, number, number];
}

/** What the stage needs to fly to a centre that the reader clicked. Null when no such centre exists. */
export function centreOf(plants: readonly Refinery[], id: string): CentreInfo | null {
  const centre = centresOf(plants).find((c) => c.id === id);
  if (!centre) return null;
  const { name, members } = centre, places = members.map(({ lon, lat }) => project(lon, lat));
  const xs = places.map((p) => p[0]), ys = places.map((p) => p[1]);
  const box: CentreInfo["box"] = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  // The miniatures need this much ground when they stand side by side. They shrink as the map comes closer, so try a few times.
  const area = members.reduce((sum, m) => sum + refinerySize(m.capacity_bcd / 1000) ** 2, 0);
  let room = 60;
  for (let i = 0; i < 12; i++) room = (Math.sqrt(area / 0.6) * refineryKm(SCREEN / Math.max(box[2] - box[0] + room, box[3] - box[1] + room))) / 2;
  return { id, name, members, box: [box[0] - room, box[1] - room, box[2] + room, box[3] + room] };
}
/** Pixels that a centre may use when the reader flies to it. */
const SCREEN = 760;
