import { describe, expect, it } from "vitest";
import { MODELS } from "../miniatures/models";
import type { SitePart } from "./points";
import { farm, farmSize } from "./tanks";

const IDS = Array.from({ length: 40 }, (_, i) => `farm-${i}`), BARRELS = [20e3, 200e3, 700e3, 1.5e6, 4e6, 8e6, 20e6], TANKS = ["tank", "coneTank", "domeTank", "sphere"];
const each = (run: (parts: SitePart[], what: string) => void) => { for (const id of IDS) for (const bbl of BARRELS) for (const gases of [false, true]) run(farm(id, bbl, "products", gases), `${id}, ${bbl} bbl`); };
/** What stands there while the farm is so many pixels wide. */
const shownAt = (parts: readonly SitePart[], pixels: number) => parts.filter(({ between: [least, most] = [0, 1e9] }) => pixels >= least && pixels < most);
const tanksOf = (parts: readonly SitePart[]) => parts.filter((p) => TANKS.includes(p.model));

describe("a tank farm", () => {
  it("covers ground in proportion to its capacity, between two limits", () => {
    expect((farmSize(6e6) / farmSize(1.5e6)) ** 2).toBeCloseTo(4, 5);
    expect(farmSize(undefined)).toBe(farmSize(1000));
    expect(farmSize(1e9)).toBeLessThan(1);
  });

  it("stays inside its circle", () => {
    const out: string[] = [];
    each((parts, what) => {
      for (const { model, x, y, size, stretch = 1, turn = 0 } of parts) {
        const [a, b] = MODELS[model].plot, c = Math.cos(turn), s = Math.sin(turn);
        for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]] as const) { const px = sx * a * size * stretch, py = sy * b * size; if (Math.hypot(x + px * c - py * s, y + px * s + py * c) > 1.03) out.push(`${model} of ${what}`); }
      }
    });
    expect(out).toEqual([]);
  });

  it("never sets one tank in another", () => {
    const bad: string[] = [];
    each((parts, what) => {
      for (const pixels of [20, 1000]) {
        const tanks = tanksOf(shownAt(parts, pixels));
        tanks.forEach((a, i) => { for (const b of tanks.slice(i + 1)) if (Math.hypot(a.x - b.x, a.y - b.y) < 0.6 * (a.size + b.size)) bad.push(`${what} at ${pixels}`); });
      }
    });
    expect(bad).toEqual([]);
  });

  it("has more tanks when it holds more", () => {
    const counts = BARRELS.map((bbl) => IDS.reduce((sum, id) => sum + tanksOf(shownAt(farm(id, bbl, "crude"), 1000)).length, 0) / IDS.length);
    expect([...counts].sort((a, b) => a - b)).toEqual(counts);
    expect(counts[0]).toBe(2);
    expect(counts.at(-1)).toBeGreaterThan(16);
    expect(counts.at(-1)).toBeLessThan(28);
  });

  it("shows one beacon at every width, and one tank where no capacity is known", () => {
    each((parts, what) => { for (const pixels of [8, 20, 25, 45, 90, 400]) expect(shownAt(parts, pixels).filter((p) => p.beacon), `${what} at ${pixels}`).toHaveLength(1); });
    expect(tanksOf(farm("a", undefined, "products"))).toHaveLength(1);
  });

  it("is the same farm each time", () => expect(farm("a", 8e6, "crude")).toEqual(farm("a", 8e6, "crude")));
});
