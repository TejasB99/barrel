import type { View } from "./camera";
import { project } from "./geo";

interface Place { name: string; lon: number; lat: number; scale: number; pitch?: number; bearing?: number }

/** Views with a name: bookmarks in the interface, and the standard pictures every review compares. */
export const PLACES = {
  gulf: { name: "Gulf Coast", lon: -92.6, lat: 29.9, scale: 1.25 },
  houston: { name: "Houston Ship Channel", lon: -95.05, lat: 29.68, scale: 11, pitch: 46 },
  nyh: { name: "New York Harbor", lon: -74.35, lat: 40.45, scale: 6, pitch: 44 },
  midwest: { name: "Midwest and Cushing", lon: -93.5, lat: 38.6, scale: 0.85 },
  chicago: { name: "Chicago", lon: -87.6, lat: 41.6, scale: 7 },
  rockies: { name: "Rocky Mountains", lon: -107.6, lat: 40.6, scale: 1.1, pitch: 48 },
  california: { name: "Southern California", lon: -118.6, lat: 34.3, scale: 2.4, pitch: 46 },
  puget: { name: "Puget Sound", lon: -122.4, lat: 48.0, scale: 5, pitch: 46 },
  permian: { name: "Permian Basin", lon: -102.4, lat: 31.8, scale: 2.2 },
  offshore: { name: "Gulf offshore", lon: -90.3, lat: 28.4, scale: 2.6, pitch: 48 },
  appalachia: { name: "Appalachia", lon: -80.4, lat: 39.4, scale: 1.7, pitch: 46 },
  insets: { name: "Alaska and Hawaii", lon: -153.5, lat: 58.4, scale: 1.0 },
} satisfies Record<string, Place>;

export type PlaceId = keyof typeof PLACES;

export function viewOf(id: PlaceId): View {
  const { lon, lat, scale, pitch = 40, bearing = 0 }: Place = PLACES[id];
  const [x, y] = project(lon, lat);
  return { x, y, scale, pitch, bearing };
}
