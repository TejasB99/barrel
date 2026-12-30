import { describe, expect, it } from "vitest";
import { columnsOf, gapFor, moveNames } from "./sankeyLayout";

const link = (from: string, to: string, value = 1) => ({ from, to, value }), nodes = (...ids: string[]) => ids.map((id) => ({ id }));

describe("the columns of a diagram", () => {
  it("counts from the sources and puts every end in the last column", () => {
    const at = columnsOf(nodes("made", "in", "p1", "p3", "use1", "use3", "demand", "lost"), [link("made", "p1"), link("in", "p3"), link("p1", "use3"), link("p3", "use1"), link("use1", "demand"), link("use3", "demand"), link("p1", "lost")]);
    expect([at.get("made"), at.get("p3"), at.get("use1"), at.get("demand"), at.get("lost")]).toEqual([0, 1, 2, 3, 3]);
  });
  it("stands a node after the last of its sources", () => {
    const at = columnsOf(nodes("country", "hub", "made", "p1", "use"), [link("country", "hub"), link("hub", "p1"), link("made", "p1"), link("p1", "use")]);
    expect([at.get("country"), at.get("made"), at.get("hub"), at.get("p1"), at.get("use")]).toEqual([0, 0, 1, 2, 3]);
  });
});

describe("the names beside thin nodes", () => {
  const left = [{ id: "a", value: 100 }], right = [{ id: "demand", value: 95 }, ...["b", "c", "d", "e", "f"].map((id) => ({ id, value: 1 }))];
  const place = (height: number) => {
    const gap = gapFor(right.length, height), scale = (height - (right.length - 1) * gap) / 100, moved = moveNames(right, [left, right], gap, height, [6, height - 4]);
    let y = 0;
    return right.map((n, i) => { const size = n.value * scale, middle = y + size / 2; y += size + gap; return middle + moved[i]!; });
  };
  it.each([110, 180, 260, 400, 900])("never touch in a plot of %i px", (height) => {
    const at = place(height);
    for (let i = 1; i < at.length; i++) expect(at[i]! - at[i - 1]!).toBeGreaterThanOrEqual(12.99);
    expect(at.at(-1)!).toBeLessThanOrEqual(height - 4 + 0.01);
  });
  it("stay beside their node where there is room", () => {
    expect(moveNames(right, [left, right], 16, 900, [6, 896]).every((d) => Math.abs(d) < 4)).toBe(true);
    expect(moveNames(left, [left, right], 16, 900, [6, 896])).toEqual([0]);
  });
  it("leave at least two fifths of the height to the flows", () => {
    for (const count of [2, 8, 15, 25]) expect((count - 1) * gapFor(count, 300)).toBeLessThanOrEqual(0.6 * 300 + 0.01);
  });
  it("stay in the plot, closer together, when there are too many for a line each", () => {
    const many = Array.from({ length: 30 }, (_, i) => ({ id: String(i), value: 1 })), gap = gapFor(30, 200), scale = (200 - 29 * gap) / 30, moved = moveNames(many, [many], gap, 200, [0, 200]);
    const at = moved.map((d, i) => i * (scale + gap) + scale / 2 + d);
    expect(Math.min(...at)).toBeGreaterThanOrEqual(-0.01);
    expect(Math.max(...at)).toBeLessThanOrEqual(200.01);
  });
});
