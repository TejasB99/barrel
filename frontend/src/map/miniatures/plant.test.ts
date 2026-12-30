import { describe, expect, it } from "vitest";
import { MODELS, type ModelId } from "./models";
import { compose, plant, type Part, type Units } from "./plant";
import fixture from "./plant.fixture.json";

/** Every refinery in the EIA capacity report of January 2026. */
const real = fixture as unknown as Units[];

/** Ground that a part needs, as x0, y0, x1, y1. Plans turn their parts by quarter turns only. */
function plot({ model, x, y, size, turn = 0, stretch = 1 }: Part) {
  const [w, d] = MODELS[model].plot, c = Math.abs(Math.cos(turn)), s = Math.abs(Math.sin(turn)), wide = w * size * stretch, deep = d * size;
  return [x - wide * c - deep * s, y - wide * s - deep * c, x + wide * c + deep * s, y + wide * s + deep * c] as const;
}
const overlap = (a: Part, b: Part) => {
  const p = plot(a), q = plot(b);
  return Math.min(Math.min(p[2], q[2]) - Math.max(p[0], q[0]), Math.min(p[3], q[3]) - Math.max(p[1], q[1]));
};
/** The two pictures of a plan: all parts, and the few large ones for small sizes. */
const pictures = (parts: readonly Part[]) => [parts.filter((p) => p.between![0] > 0), parts.filter((p) => p.between![0] === 0)];
const areaOf = (parts: readonly Part[], unit: string) => parts.filter((p) => p.unit === unit).reduce((sum, p) => { const [x0, y0, x1, y1] = plot(p); return sum + (x1 - x0) * (y1 - y0); }, 0);
const sample = (change: Partial<Units> = {}): Units => ({
  id: "sample", capacity_bcd: 200000, units_bsd: { vacuum: 90000, catalytic_cracking: 60000, desulfurization: 120000, reforming: 40000, alkylation: 15000 }, ...change,
});

describe("plant", () => {
  it("lays out every real refinery without overlaps, inside its circle", () => {
    for (const units of real) for (const parts of pictures(plant(units).parts)) {
      expect(parts.length).toBeGreaterThan(4);
      const flat = (p: Part) => p.model === "yard" || p.model === "apron", standing = parts.filter((p) => !flat(p)), plates = parts.filter(flat);
      const clashes = [standing, plates].flatMap((group) => group.flatMap((a, i) => group.slice(0, i).filter((b) => overlap(a, b) > 1e-6).map((b) => `${a.model} and ${b.model}`)));
      const outside = parts.filter((p) => { const [x0, y0, x1, y1] = plot(p); return Math.hypot(Math.max(-x0, x1), Math.max(-y0, y1)) > 1; }).map((p) => p.model);
      expect({ clashes, outside }, units.id).toEqual({ clashes: [], outside: [] });
    }
  });

  it("draws the units that are reported, and no others", () => {
    for (const units of real) {
      const { parts } = plant(units), drawn = new Set(parts.map((p) => p.unit).filter(Boolean));
      const wanted = new Set(Object.keys(units.units_bsd).filter((k) => units.units_bsd[k]! > 0));
      if (units.capacity_bcd > 0) wanted.add("crude");
      if (units.hydrogen_mmcfd) wanted.add("hydrogen");
      if (units.sulfur_std) wanted.add("sulfur");
      expect(drawn, units.id).toEqual(wanted);
      const models = new Set<ModelId>(parts.map((p) => p.model));
      expect(models.has("coker"), units.id).toBe((units.units_bsd.coking ?? 0) > 0);
      expect(models.has("cracker"), units.id).toBe((units.units_bsd.catalytic_cracking ?? 0) > 0);
      expect(models.has("crude"), units.id).toBe(units.capacity_bcd > 0);
    }
  });

  it("puts one yard for stores on spare ground, and never passes it off as a unit", () => {
    for (const units of real) {
      const { parts } = plant(units), yards = parts.filter((p) => p.model === "stores"), kinds = new Set(parts.map((p) => p.unit).filter(Boolean));
      expect(yards.length, units.id).toBeLessThanOrEqual(1);
      if (kinds.size === 1) expect(yards, units.id).toHaveLength(1); // One unit alone would stand in an empty lot.
      expect(yards.some((p) => p.unit), units.id).toBe(false);
    }
  });

  it("gives the same plan for the same refinery, and another one for its neighbour", () => {
    expect(plant(sample())).toEqual(plant(sample()));
    expect(plant(sample({ id: "neighbour" })).parts).not.toEqual(plant(sample()).parts);
  });

  it("gives larger capacity more ground", () => {
    expect(plant(sample({ capacity_bcd: 400000 })).size).toBeGreaterThan(plant(sample()).size);
    const grown = sample();
    const before = areaOf(plant(grown).parts, "catalytic_cracking");
    const after = areaOf(plant({ ...grown, units_bsd: { ...grown.units_bsd, catalytic_cracking: 100000 } }).parts, "catalytic_cracking");
    expect(after).toBeGreaterThan(before);
    const drums = (coking: number) => plant(sample({ units_bsd: { coking } })).parts.filter((p) => p.unit === "coking").length;
    expect([drums(20000), drums(60000), drums(178000)]).toEqual([1, 2, 4]);
  });

  it("keeps one beacon in each picture", () => {
    for (const units of real) for (const parts of pictures(plant(units).parts)) expect(parts.filter((p) => p.beacon)).toHaveLength(1);
  });
});

describe("compose", () => {
  const place = { x: 10, y: 20, ground: { z0: 0, z1: 0 }, size: 0.5 };

  it("turns and scales parts about the centre of the plan", () => {
    const [one] = compose([{ model: "tank", x: 1, y: 0, size: 0.2, turn: 0.1 }], { ...place, turn: Math.PI / 2 });
    expect(one!.copy).toMatchObject({ x: 10, y: 20, whole: 0.5 });
    expect(one!.copy.size).toBeCloseTo(0.1);
    expect(one!.copy.turn).toBeCloseTo(Math.PI / 2 + 0.1);
    expect(one!.copy.shift![0]).toBeCloseTo(0);
    expect(one!.copy.shift![1]).toBeCloseTo(0.5);
  });

  it("shares the state, and puts the alarm on one part only", () => {
    const parts: Part[] = [{ model: "crude", x: 0, y: 0, size: 0.4, beacon: true }, { model: "tank", x: 0.5, y: 0, size: 0.2 }];
    const copies = compose(parts, { ...place, lamps: 0, alarm: 1, ghost: 0.5 }).map((p) => p.copy);
    expect(copies.map((c) => c.alarm)).toEqual([1, 0]);
    expect(copies.every((c) => c.lamps === 0 && c.ghost === 0.5)).toBe(true);
  });
});
