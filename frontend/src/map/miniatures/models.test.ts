import { describe, expect, it } from "vitest";
import { bake, PLAN_SIZE } from "./bake";
import { Kit, MOVE, type Form } from "./kit";
import { MODELS, type ModelId } from "./models";
import { field } from "./models/field";
import { marine } from "./models/marine";
import { FOUNDATION, process } from "./models/process";
import { storage } from "./models/storage";

const BUDGET = [2500, 500, 90];
/** Other layers add models with rules of their own, for example the stock group, which a map shows ten times at most. */
const OWN = Object.keys({ ...process, ...storage, ...marine, ...field }) as ModelId[];

describe("miniatures", () => {
  for (const id of OWN) it(`${id} keeps its budget and its circle in all three forms`, () => {
    const counts = ([0, 1, 2] as Form[]).map((form) => {
      const kit = new Kit(form);
      MODELS[id].build(kit);
      let reach = 0, low = 0;
      for (let i = 0; i < kit.position.length; i += 3) {
        const [x, y, z] = kit.position.slice(i, i + 3) as [number, number, number], moves = kit.extra[(i / 3) * 4 + 1]!;
        expect(Number.isFinite(x + y + z)).toBe(true);
        reach = Math.max(reach, Math.hypot(x, y));
        if (moves !== MOVE.tick && moves !== MOVE.roof) low = Math.min(low, z); // The shader lifts those two to their level.
      }
      expect(reach, `${id} form ${form} reaches ${reach.toFixed(3)}`).toBeLessThanOrEqual(1.02);
      expect(low).toBeGreaterThanOrEqual(id === "yard" || id === "apron" ? -FOUNDATION : -0.02);
      return kit.triangles;
    });
    counts.forEach((n, form) => expect(n, `${id} form ${form}`).toBeLessThanOrEqual(BUDGET[form]!));
  });

  it("bakes shade, light and a plan", () => {
    const kit = new Kit(1), plan = new Uint8Array(PLAN_SIZE * PLAN_SIZE * 4);
    MODELS.crude.build(kit);
    const shape = bake(kit, 2.1, plan);
    expect(shape.normal.length).toBe(shape.aux.length);
    const shades = shape.aux.filter((_, i) => i % 4 === 0);
    expect(Math.min(...shades)).toBeLessThan(120);
    expect(Math.max(...shades)).toBe(255);
    expect(plan.some((v, i) => i % 4 === 2 && v === 255)).toBe(true);
    expect(plan.some((v, i) => i % 4 === 3 && v > 60)).toBe(true);
  });
});
