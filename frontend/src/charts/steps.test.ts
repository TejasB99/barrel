import { describe, expect, it } from "vitest";
import { foldSteps, leastHeight, levelsOf, OTHERS, type WaterfallStep } from "./steps";

const step = (id: string, value: number | null, type: WaterfallStep["type"] = "step"): WaterfallStep => ({ id, label: id, value, type });
const steps = [step("before", -135, "total"), step("exports", 96.8), step("receipts", 19), step("output", -18.8), step("imports", 11.9), step("demand", 10.7), step("ethanol", 0.4), step("now", -14.6, "total")];
const names = (most: number) => foldSteps(steps, most, "kb/d").map((x) => x.id);

describe("a waterfall with little room", () => {
  it("leaves the steps alone while they fit", () => expect(foldSteps(steps, 8, "kb/d")).toBe(steps));
  it("keeps the largest steps in their order and puts the others together before the last level", () => {
    expect(names(6)).toEqual(["before", "exports", "receipts", "output", OTHERS, "now"]);
  });
  it("never hides a step that matters, because two large ones can cancel out", () => {
    expect(names(2)).toEqual(["before", "exports", "receipts", "output", OTHERS, "now"]);
    const crude = [step("before", -335, "total"), step("inputs", 284), step("receipts", 207), step("imports", -144), step("transfers", 138), step("exports", -81.5), step("field", -33.3), step("adjust", -14.4), step("now", 20.6, "total")];
    expect(foldSteps(crude, 5, "kb/d").map((x) => x.id)).toEqual(["before", "inputs", "receipts", "imports", "transfers", "exports", OTHERS, "now"]);
    expect([leastHeight(crude), leastHeight(crude, 100)]).toEqual([8 * 14 + 8, 6 * 14 + 8]);
  });
  it("still adds up, and names what stands together", () => {
    const folded = foldSteps(steps, 6, "kb/d"), others = folded.find((x) => x.id === OTHERS)!, sum = (list: WaterfallStep[]) => list.filter((x) => x.type !== "total").reduce((n, x) => n + x.value!, 0);
    expect(sum(folded)).toBeCloseTo(sum(steps), 9);
    expect([others.label, others.details?.map((d) => `${d.name} ${d.text}`)]).toEqual(["3 smaller lines", ["imports +11.9", "demand +10.7", "ethanol +0.4"]]);
  });
  it("never puts a single step under a name that says less than its own", () => expect(names(7)).toEqual(["before", "exports", "receipts", "output", "imports", OTHERS, "now"]));
  it("starts each bar where the one before it ends", () => {
    expect(levelsOf(steps).map((x) => [Math.round(x.from), Math.round(x.to)])).toEqual([[0, -135], [-135, -38], [-38, -19], [-19, -38], [-38, -26], [-26, -15], [-15, -15], [0, -15]]);
    expect(levelsOf([step("open", 5, "total"), step("gap", null), step("in", 2)]).map((x) => x.to)).toEqual([5, 5, 7]);
  });
});
