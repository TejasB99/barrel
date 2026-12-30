import { describe, expect, it } from "vitest";
import { projectMain, unproject } from "../engine/geo";
import { pathOf, type End, type Way } from "./lanes";

interface Book {
  places: { id: string; name: string; lat: number; lon: number }[];
  routes: { id: string; origin_place: string; destination_place: string; destination_region: string; mode: string; products: string[]; cost: { mid: number | null } }[];
}
const node = "node:fs", { readFileSync } = (await import(/* @vite-ignore */ node)) as { readFileSync(path: string, coding: string): string };
const book = JSON.parse(readFileSync("../data/reference/logistics.json", "utf8")) as Book, places = new Map(book.places.map((p) => [p.id, p]));
/** Every trip that can bring a product to one of the five regions. */
const trips = book.routes.filter((r) => /^P\d/.test(r.destination_region) && r.cost.mid !== null && r.products.some((p) => ["GASOLINE", "DISTILLATE", "JET"].includes(p)));
const pathFor = (r: Book["routes"][number]) => pathOf(places.get(r.origin_place) as End, places.get(r.destination_place) as End, r.mode as Way, /SUEZ|CAPE/.exec(r.id)?.[0].toLowerCase());
const km = (a: readonly number[], b: readonly number[]) => Math.hypot(a[0]! - b[0]!, a[1]! - b[1]!);

describe("paths of the trips", () => {
  it("covers every trip of the logistics book", () => {
    expect(trips.length).toBeGreaterThan(80);
    expect(trips.filter((r) => !pathFor(r).isKnown).map((r) => r.id)).toEqual([]);
  });

  it("starts at the port and ends at the market, within 25 km", () => {
    for (const r of trips) {
      const { legs, isFar } = pathFor(r), a = places.get(r.origin_place)!, b = places.get(r.destination_place)!;
      if (!isFar) expect(km(legs[0]![0]!, projectMain(a.lon, a.lat)), r.id).toBeLessThan(25);
      expect(km(legs.at(-1)!.at(-1)!, projectMain(b.lon, b.lat)), r.id).toBeLessThan(25);
    }
  });

  it("sends ships round Florida and through the canal, and a pipeline over land", () => {
    const find = (id: string) => pathFor(trips.find((r) => r.id === id)!);
    const south = find("P3-P1-SHIP-HOUSTON-NEWYORK-JA").legs.flat().map(([x, y]) => unproject(x, y)[1]!);
    expect(Math.min(...south)).toBeLessThan(24.3);
    expect(find("P3-P5-SHIP-HOUSTON-LOSANGELES-JA").legs).toHaveLength(2);
    const north = find("P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN").legs.flat().map(([x, y]) => unproject(x, y)[1]!);
    expect(Math.min(...north)).toBeGreaterThan(29.5);
  });

  it("keeps the two ways from the Gulf to New York apart", () => {
    const suez = pathFor(trips.find((r) => r.id === "ME-P1-SHIP-JUBAIL-NEWYORK-SUEZ")!), cape = pathFor(trips.find((r) => r.id === "ME-P1-SHIP-JUBAIL-NEWYORK-CAPE")!);
    expect(km(suez.legs[0]![0]!, cape.legs[0]![0]!)).toBeGreaterThan(300);
  });

  it("draws an arc for a trip that nobody has drawn", () => {
    const { legs, isKnown } = pathOf({ id: "here", lat: 40, lon: -100 }, { id: "there", lat: 35, lon: -90 }, "rail");
    expect(isKnown).toBe(false);
    expect(legs[0]!.length).toBeGreaterThan(20);
  });
});
